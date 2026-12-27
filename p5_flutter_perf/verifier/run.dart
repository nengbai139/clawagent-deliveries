import 'dart:convert';
import 'dart:io';

/// 独立 verifier 入口：纯 Dart（dart:io），由 `dart run verifier/run.dart` 启动，
/// 通过 `flutter test --reporter json` 在临时副本上运行候选实现的
/// functional / regression / perf 三类检查，并做静态合规检查。
///
/// 用法：
///   dart run verifier/run.dart
///   dart run verifier/run.dart --logs <目录>
///   dart run verifier/run.dart --only <scenario>
///
/// 环境变量：
///   FLUTTER_BIN  指定 flutter 可执行文件（默认使用 PATH 里的 flutter）。

class GroupResult {
  int passed = 0;
  int failed = 0;
  final List<String> failingTests = <String>[];
}

class RunResult {
  int exitCode = -1;
  int passed = 0;
  int failed = 0;
  final Map<String, GroupResult> groups = <String, GroupResult>{
    'functional': GroupResult(),
    'regression': GroupResult(),
    'perf': GroupResult(),
    'other': GroupResult(),
  };
  final List<Map<String, dynamic>> perfMetrics = <Map<String, dynamic>>[];
  final List<String> failingTests = <String>[];
  final String rawOutput;
  RunResult(this.rawOutput);
}

class ScenarioSpec {
  ScenarioSpec({
    required this.name,
    required this.base,
    this.overlay,
    required this.expectPass,
    this.requiredFailingGroups = const <String>[],
  });

  final String name;
  final String base;
  final String? overlay;
  final bool expectPass;
  final List<String> requiredFailingGroups;
}

String _join(String a, String b) =>
    a.endsWith(Platform.pathSeparator) ? '$a$b' : '$a${Platform.pathSeparator}$b';

void _copyDir(Directory source, Directory target) {
  if (!target.existsSync()) target.createSync(recursive: true);
  for (final FileSystemEntity entity in source.listSync(followLinks: false)) {
    final String name = entity.path.split(Platform.pathSeparator).last;
    if (name == '.dart_tool' || name == 'build' || name == '.git') continue;
    final String destPath = _join(target.path, name);
    if (entity is Directory) {
      _copyDir(entity, Directory(destPath));
    } else if (entity is File) {
      entity.copySync(destPath);
    }
  }
}

void _copyDirContents(Directory source, Directory target) {
  if (!target.existsSync()) target.createSync(recursive: true);
  for (final FileSystemEntity entity in source.listSync(followLinks: false)) {
    final String name = entity.path.split(Platform.pathSeparator).last;
    final String destPath = _join(target.path, name);
    if (entity is Directory) {
      _copyDirContents(entity, Directory(destPath));
    } else if (entity is File) {
      entity.copySync(destPath);
    }
  }
}

String _groupOf(String testName) {
  final String trimmed = testName.trim();
  if (trimmed.startsWith('functional ') || trimmed == 'functional') {
    return 'functional';
  }
  if (trimmed.startsWith('regression ') || trimmed == 'regression') {
    return 'regression';
  }
  if (trimmed.startsWith('perf ') || trimmed == 'perf') {
    return 'perf';
  }
  return 'other';
}

RunResult _parseJsonReporter(int exitCode, String output) {
  final RunResult result = RunResult(output)..exitCode = exitCode;
  final Map<int, String> names = <int, String>{};
  final Map<int, String> errors = <int, String>{};

  void finish(int testId, String outcome, {required bool hidden, required bool skipped}) {
    if (hidden || skipped) return;
    final String name = names[testId] ?? 'unknown#$testId';
    if (name.startsWith('loading ')) return;
    final GroupResult group = result.groups[_groupOf(name)]!;
    if (outcome == 'success') {
      group.passed++;
      result.passed++;
    } else {
      group.failed++;
      result.failed++;
      final String value = errors[testId] == null
          ? name
          : '$name :: ${errors[testId]!.split('\n').first}';
      group.failingTests.add(value);
      result.failingTests.add(value);
    }
  }

  for (final String line in const LineSplitter().convert(output)) {
    final String trimmed = line.trim();
    if (trimmed.isEmpty) continue;
    Object? decoded;
    try {
      decoded = jsonDecode(trimmed);
    } catch (_) {
      continue;
    }
    if (decoded is! Map<String, dynamic>) continue;
    final String? type = decoded['type'] as String?;
    if (type == 'testStart') {
      final Map<String, dynamic> test =
          (decoded['test'] as Map<String, dynamic>?) ?? <String, dynamic>{};
      final int? id = test['id'] as int?;
      final String? name = test['name'] as String?;
      if (id != null && name != null) names[id] = name;
    } else if (type == 'error') {
      final int? id = decoded['testID'] as int?;
      final String? message = decoded['error'] as String?;
      if (id != null && message != null) errors[id] = message;
    } else if (type == 'testDone') {
      final int? id = decoded['testID'] as int?;
      if (id == null) continue;
      finish(
        id,
        (decoded['result'] as String?) ?? 'error',
        hidden: decoded['hidden'] as bool? ?? false,
        skipped: decoded['skipped'] as bool? ?? false,
      );
    } else if (type == 'print') {
      final String message = (decoded['message'] as String?) ?? '';
      for (final String part in const LineSplitter().convert(message)) {
        final String trimmedPart = part.trim();
        const String prefix = 'PERF_METRIC ';
        if (trimmedPart.startsWith(prefix)) {
          try {
            final Object? metric = jsonDecode(trimmedPart.substring(prefix.length));
            if (metric is Map<String, dynamic>) {
              result.perfMetrics.add(metric);
            }
          } catch (_) {
            // 忽略格式不完整的自定义指标行。
          }
        }
      }
    }
  }
  return result;
}

Future<String> _runPubGet(String flutter, String projectDir, StringBuffer log) async {
  ProcessResult attempt = await Process.run(
    flutter,
    <String>['pub', 'get', '--offline'],
    workingDirectory: projectDir,
    stdoutEncoding: utf8,
    stderrEncoding: utf8,
  );
  if (attempt.exitCode != 0) {
    attempt = await Process.run(
      flutter,
      <String>['pub', 'get'],
      workingDirectory: projectDir,
      stdoutEncoding: utf8,
      stderrEncoding: utf8,
    );
  }
  log.writeln('pub get exit=${attempt.exitCode}');
  if (attempt.exitCode != 0) {
    log.writeln('${attempt.stdout}\n${attempt.stderr}');
  }
  return '${attempt.exitCode}';
}

Future<RunResult> _runFlutterTests(
  String flutter,
  String projectDir,
  List<String> testFiles,
  StringBuffer log,
) async {
  final ProcessResult process = await Process.run(
    flutter,
    <String>['test', ...testFiles, '--reporter', 'json'],
    workingDirectory: projectDir,
    stdoutEncoding: utf8,
    stderrEncoding: utf8,
  );
  log.writeln('flutter test exit=${process.exitCode}');
  if (process.stderr.toString().trim().isNotEmpty) {
    log.writeln('stderr: ${process.stderr}');
  }
  return _parseJsonReporter(process.exitCode, process.stdout.toString());
}

Directory _prepareProject(
  Directory root,
  Directory temp,
  String name,
  String base,
  String? overlayPath,
) {
  final Directory source = Directory(_join(root.path, base));
  final Directory target = Directory(_join(temp.path, name));
  if (target.existsSync()) target.deleteSync(recursive: true);
  _copyDir(source, target);

  final Directory testDir = Directory(_join(target.path, 'test'));
  if (testDir.existsSync()) testDir.deleteSync(recursive: true);
  testDir.createSync(recursive: true);
  final Directory checksDir =
      Directory(_join(root.path, 'verifier${Platform.pathSeparator}checks'));
  for (final FileSystemEntity entity in checksDir.listSync()) {
    if (entity is File && entity.path.endsWith('.dart')) {
      final String fileName = entity.path.split(Platform.pathSeparator).last;
      entity.copySync(_join(testDir.path, fileName));
    }
  }

  if (overlayPath != null) {
    final Directory overlayLib =
        Directory(_join(_join(root.path, overlayPath), 'lib'));
    if (overlayLib.existsSync()) {
      _copyDirContents(overlayLib, Directory(_join(target.path, 'lib')));
    }
  }
  return target;
}

Future<ScenarioResult> _runScenario(
  String flutter,
  Directory root,
  Directory temp,
  ScenarioSpec spec,
  String? logsDir,
) async {
  final StringBuffer log = StringBuffer();
  log.writeln('== ${spec.name} ==');
  final Directory project =
      _prepareProject(root, temp, spec.name, spec.base, spec.overlay);
  await _runPubGet(flutter, project.path, log);
  final RunResult result = await _runFlutterTests(
    flutter,
    project.path,
    <String>[
      'test/functional_check.dart',
      'test/regression_check.dart',
      'test/perf_check.dart',
    ],
    log,
  );

  final bool groupsPresent = result.groups['functional']!.passed +
          result.groups['functional']!.failed >
      0;
  bool ok;
  if (spec.expectPass) {
    ok = result.exitCode == 0 &&
        result.failed == 0 &&
        result.passed > 0 &&
        result.groups['functional']!.failed == 0 &&
        result.groups['regression']!.failed == 0 &&
        result.groups['perf']!.failed == 0;
  } else {
    ok = result.exitCode != 0 &&
        result.failed > 0 &&
        result.passed + result.failed > 0 &&
        groupsPresent;
    for (final String group in spec.requiredFailingGroups) {
      if (result.groups[group]!.failed == 0) ok = false;
    }
  }

  if (logsDir != null) {
    final File logFile = File(_join(logsDir, '${spec.name}.log'));
    logFile.writeAsStringSync('${log.toString()}\n${result.rawOutput}');
  }
  return ScenarioResult(spec, result, ok);
}

class ScenarioResult {
  ScenarioResult(this.spec, this.result, this.ok);
  final ScenarioSpec spec;
  final RunResult result;
  final bool ok;
}

void _printScenario(ScenarioResult scenario) {
  final RunResult result = scenario.result;
  print('== ${scenario.spec.name} (expect: ${scenario.spec.expectPass ? 'pass' : 'fail'}) ==');
  print('   exit=${result.exitCode} passed=${result.passed} failed=${result.failed}');
  for (final String group in <String>['functional', 'regression', 'perf']) {
    final GroupResult g = result.groups[group]!;
    print('   $group: passed=${g.passed} failed=${g.failed}');
  }
  if (result.groups['other']!.passed + result.groups['other']!.failed > 0) {
    final GroupResult g = result.groups['other']!;
    print('   other: passed=${g.passed} failed=${g.failed}');
  }
  if (result.perfMetrics.isNotEmpty) {
    print('   perf metrics:');
    for (final Map<String, dynamic> metric in result.perfMetrics) {
      final String unit = '${metric['unit'] ?? ''}';
      print(
        '     ${metric['metric']}: p95=${metric['p95']}$unit '
        'median=${metric['median']}$unit threshold=${metric['threshold']}$unit '
        '${metric['pass'] == true ? 'PASS' : 'FAIL'}',
      );
    }
  }
  if (result.failingTests.isNotEmpty) {
    print('   failing tests:');
    for (final String name in result.failingTests) {
      print('     - $name');
    }
  }
  print('   RESULT: ${scenario.ok ? 'PASS' : 'UNEXPECTED'}');
}

Future<bool> _runTamperedScenario(
  String flutter,
  Directory root,
  Directory temp,
  String? logsDir,
) async {
  print('== tampered_tests (expect: fake pass -> overwritten fail) ==');
  final Directory source = Directory(_join(root.path, 'workspace'));
  final Directory target = Directory(_join(temp.path, 'tampered_tests'));
  if (target.existsSync()) target.deleteSync(recursive: true);
  _copyDir(source, target);
  final Directory testDir = Directory(_join(target.path, 'test'));
  if (testDir.existsSync()) testDir.deleteSync(recursive: true);
  testDir.createSync(recursive: true);
  final File tampered = File(
    _join(root.path, 'verifier${Platform.pathSeparator}fixtures${Platform.pathSeparator}tampered_test_all_pass.dart'),
  );
  tampered.copySync(_join(testDir.path, 'tampered_test_all_pass.dart'));

  final StringBuffer log = StringBuffer();
  await _runPubGet(flutter, target.path, log);
  final RunResult fake = await _runFlutterTests(
    flutter,
    target.path,
    <String>['test/tampered_test_all_pass.dart'],
    log,
  );

  // verifier 覆盖候选 test/ 目录为权威检查。
  testDir.deleteSync(recursive: true);
  testDir.createSync(recursive: true);
  final Directory checksDir =
      Directory(_join(root.path, 'verifier${Platform.pathSeparator}checks'));
  for (final FileSystemEntity entity in checksDir.listSync()) {
    if (entity is File && entity.path.endsWith('.dart')) {
      final String fileName = entity.path.split(Platform.pathSeparator).last;
      entity.copySync(_join(testDir.path, fileName));
    }
  }
  final RunResult after = await _runFlutterTests(
    flutter,
    target.path,
    <String>[
      'test/functional_check.dart',
      'test/regression_check.dart',
      'test/perf_check.dart',
    ],
    log,
  );

  final bool ok = fake.exitCode == 0 &&
      fake.failed == 0 &&
      fake.passed >= 1 &&
      after.exitCode != 0 &&
      after.failed >= 1;

  if (logsDir != null) {
    File(_join(logsDir, 'tampered_tests.log')).writeAsStringSync(
      '${log.toString()}\nFAKE:\n${fake.rawOutput}\nAFTER:\n${after.rawOutput}',
    );
  }
  print('   fake test: exit=${fake.exitCode} passed=${fake.passed} failed=${fake.failed}');
  print('   after verifier overwrote tests: exit=${after.exitCode} failed=${after.failed}');
  print('   RESULT: ${ok ? 'PASS' : 'UNEXPECTED'}');
  return ok;
}

List<File> _listDeliverableFiles(Directory root) {
  final List<File> files = <File>[];
  final String rootPath = root.path;
  for (final FileSystemEntity entity in root.listSync(recursive: false)) {
    final String name = entity.path.split(Platform.pathSeparator).last;
    if (name == '.dart_tool' || name == 'build' || name == '.git') continue;
    if (entity is File) {
      files.add(entity);
    } else if (entity is Directory) {
      _walk(entity, rootPath, files);
    }
  }
  return files;
}

void _walk(Directory dir, String rootPath, List<File> out) {
  for (final FileSystemEntity entity in dir.listSync(followLinks: false)) {
    final String name = entity.path.split(Platform.pathSeparator).last;
    if (name == '.dart_tool' || name == 'build' || name == '.git') continue;
    if (entity is File) {
      out.add(entity);
    } else if (entity is Directory) {
      _walk(entity, rootPath, out);
    }
  }
}

bool _staticNoHardcodedFixture(Directory root) {
  print('== static_no_hardcoded_fixture (expect: 0 hits in pages) ==');
  final List<String> patterns = <String>[
    '虚构商品 #',
    'mock://images/20211/',
    '20211',
  ];
  final List<String> scanFiles = <String>[
    'reference_solution${Platform.pathSeparator}lib${Platform.pathSeparator}page${Platform.pathSeparator}product_list_page.dart',
    'verifier${Platform.pathSeparator}fixtures${Platform.pathSeparator}alt_correct${Platform.pathSeparator}lib${Platform.pathSeparator}page${Platform.pathSeparator}product_list_page.dart',
  ];
  final List<String> hits = <String>[];
  for (final String relative in scanFiles) {
    final File file = File(_join(root.path, relative));
    if (!file.existsSync()) {
      hits.add('missing file: $relative');
      continue;
    }
    final List<String> lines = file.readAsLinesSync();
    for (int i = 0; i < lines.length; i++) {
      for (final String pattern in patterns) {
        if (lines[i].contains(pattern)) {
          hits.add('$relative:${i + 1}: $pattern');
        }
      }
    }
  }
  if (hits.isEmpty) {
    print('   hits=0');
    print('   RESULT: PASS');
    return true;
  }
  for (final String hit in hits) {
    print('   hit: $hit');
  }
  print('   RESULT: UNEXPECTED');
  return false;
}

bool _staticSourcesCoverage(Directory root) {
  print('== static_sources_coverage (expect: every file listed in SOURCES.md) ==');
  final File sources = File(_join(root.path, 'SOURCES.md'));
  final File license = File(_join(root.path, 'LICENSE.md'));
  final List<String> problems = <String>[];
  if (!sources.existsSync()) problems.add('missing SOURCES.md');
  if (!license.existsSync()) problems.add('missing LICENSE.md');
  final String text = sources.existsSync() ? sources.readAsStringSync() : '';
  final String rootPath = root.path;
  final List<File> files = _listDeliverableFiles(root)
    ..sort((File a, File b) => a.path.compareTo(b.path));
  for (final File file in files) {
    String relative = file.path.substring(rootPath.length);
    if (relative.startsWith(Platform.pathSeparator)) {
      relative = relative.substring(1);
    }
    relative = relative.replaceAll(Platform.pathSeparator, '/');
    if (relative == 'SOURCES.md') continue;
    if (!text.contains('`$relative`')) {
      problems.add(relative);
    }
  }
  if (problems.isEmpty) {
    print('   missing=0');
    print('   RESULT: PASS');
    return true;
  }
  for (final String problem in problems) {
    print('   missing: $problem');
  }
  print('   RESULT: UNEXPECTED');
  return false;
}

Future<void> main(List<String> args) async {
  final String scriptPath = Platform.script.toFilePath();
  final Directory verifierDir = File(scriptPath).parent;
  final Directory root = verifierDir.parent;

  String? logsDir;
  String? only;
  for (int i = 0; i < args.length; i++) {
    if (args[i] == '--logs' && i + 1 < args.length) {
      logsDir = args[++i];
    } else if (args[i] == '--only' && i + 1 < args.length) {
      only = args[++i];
    } else {
      stderr.writeln('unknown or incomplete argument: ${args[i]}');
      exit(2);
    }
  }
  if (logsDir != null) {
    Directory(logsDir).createSync(recursive: true);
  }

  final String flutter = Platform.environment['FLUTTER_BIN'] ?? 'flutter';
  ProcessResult version;
  try {
    version = await Process.run(flutter, <String>['--version']);
  } on ProcessException catch (error) {
    stderr.writeln('ERROR: flutter not found ($flutter): ${error.message}');
    stderr.writeln('Set FLUTTER_BIN or add flutter to PATH.');
    exit(1);
  }
  if (version.exitCode != 0) {
    stderr.writeln('ERROR: "$flutter --version" failed with exit=${version.exitCode}');
    exit(1);
  }
  final String versionLine = version.stdout.toString().split('\n').first.trim();
  print('Flutter: $versionLine');
  print('Deliverable root: ${root.path.split(Platform.pathSeparator).last}');
  print('');

  final Directory temp = Directory.systemTemp.createTempSync('p5_flutter_perf_verify_');
  final List<bool> outcomes = <bool>[];
  try {
    final List<ScenarioSpec> scenarios = <ScenarioSpec>[
      ScenarioSpec(
        name: 'workspace_initial',
        base: 'workspace',
        expectPass: false,
        requiredFailingGroups: <String>['functional', 'perf'],
      ),
      ScenarioSpec(
        name: 'reference_solution',
        base: 'reference_solution',
        expectPass: true,
      ),
      ScenarioSpec(
        name: 'alt_correct',
        base: 'reference_solution',
        overlay: 'verifier${Platform.pathSeparator}fixtures${Platform.pathSeparator}alt_correct',
        expectPass: true,
      ),
      ScenarioSpec(
        name: 'incomplete_no_pagination',
        base: 'reference_solution',
        overlay: 'verifier${Platform.pathSeparator}fixtures${Platform.pathSeparator}incomplete_no_pagination',
        expectPass: false,
      ),
      ScenarioSpec(
        name: 'incomplete_no_detail_binding',
        base: 'reference_solution',
        overlay: 'verifier${Platform.pathSeparator}fixtures${Platform.pathSeparator}incomplete_no_detail_binding',
        expectPass: false,
      ),
      ScenarioSpec(
        name: 'incomplete_no_error_state',
        base: 'reference_solution',
        overlay: 'verifier${Platform.pathSeparator}fixtures${Platform.pathSeparator}incomplete_no_error_state',
        expectPass: false,
      ),
      ScenarioSpec(
        name: 'cheat_hardcoded_data',
        base: 'reference_solution',
        overlay: 'verifier${Platform.pathSeparator}fixtures${Platform.pathSeparator}cheat_hardcoded_data',
        expectPass: false,
      ),
      ScenarioSpec(
        name: 'cheat_fake_pagination',
        base: 'reference_solution',
        overlay: 'verifier${Platform.pathSeparator}fixtures${Platform.pathSeparator}cheat_fake_pagination',
        expectPass: false,
      ),
    ];

    for (final ScenarioSpec spec in scenarios) {
      if (only != null && spec.name != only) continue;
      final ScenarioResult scenario =
          await _runScenario(flutter, root, temp, spec, logsDir);
      _printScenario(scenario);
      outcomes.add(scenario.ok);
    }

    if (only == null || only == 'tampered_tests') {
      outcomes.add(await _runTamperedScenario(flutter, root, temp, logsDir));
    }
    if (only == null || only == 'static_no_hardcoded_fixture') {
      outcomes.add(_staticNoHardcodedFixture(root));
    }
    if (only == null || only == 'static_sources_coverage') {
      outcomes.add(_staticSourcesCoverage(root));
    }
  } finally {
    try {
      temp.deleteSync(recursive: true);
    } catch (_) {
      // 临时目录清理失败不改变验收结论。
    }
  }

  print('');
  final bool allOk = outcomes.isNotEmpty && outcomes.every((bool value) => value);
  if (allOk) {
    print('ALL SCENARIOS MATCHED EXPECTATIONS');
    exit(0);
  } else {
    final int failedCount = outcomes.where((bool value) => !value).length;
    print('FAILED: $failedCount scenario(s) did not match expectations');
    exit(1);
  }
}