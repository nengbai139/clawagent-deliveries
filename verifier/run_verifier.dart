import 'dart:async';
import 'dart:convert';
import 'dart:io';

/// 独立 verifier 运行器。
///
/// 用法：
///   dart run run_verifier.dart --target ../flutter_workspace
///
/// 行为：
/// 1. 把被测工程复制到临时目录（排除 .dart_tool / build / test / dart_test.yaml），
///    防止被测工程自带的测试或 dart_test.yaml 跳过 verifier 断言；
/// 2. 把 verifier_test.dart 注入到临时副本的 test/ 目录，只用公开契约驱动被测工程；
/// 3. 执行 `flutter test --reporter json`，按 [功能]/[回归]/[边界] 分组打印结果；
/// 4. 任何断言失败、用例被 skip、用例数量不足或编译失败都返回非 0 退出码。

const int _expectedCheckCount = 22;
const List<String> _requiredGroups = <String>['[功能]', '[回归]', '[边界]'];

class _Args {
  String target = '../flutter_workspace';
  String? flutter;
  bool keepTemp = false;
  bool help = false;
}

_Args _parseArgs(List<String> argv) {
  final _Args args = _Args();
  for (var i = 0; i < argv.length; i++) {
    final String arg = argv[i];
    if (arg == '--help' || arg == '-h') {
      args.help = true;
    } else if (arg == '--keep-temp') {
      args.keepTemp = true;
    } else if (arg == '--target') {
      if (i + 1 >= argv.length) _fail('--target 需要一个路径参数');
      args.target = argv[++i];
    } else if (arg.startsWith('--target=')) {
      args.target = arg.substring('--target='.length);
    } else if (arg == '--flutter') {
      if (i + 1 >= argv.length) _fail('--flutter 需要一个可执行文件路径');
      args.flutter = argv[++i];
    } else if (arg.startsWith('--flutter=')) {
      args.flutter = arg.substring('--flutter='.length);
    } else {
      _fail('未知参数: $arg');
    }
  }
  return args;
}

Never _fail(String message) {
  stderr.writeln('Verifier FAILED: $message');
  exit(64);
}

void _copyDirectory(
  Directory source,
  Directory destination, {
  required Set<String> excludedNames,
}) {
  destination.createSync(recursive: true);
  for (final FileSystemEntity entity in source.listSync(followLinks: false)) {
    final String name = entity.uri.pathSegments
        .where((String s) => s.isNotEmpty)
        .last;
    if (excludedNames.contains(name)) continue;
    final String destPath = '${destination.path}/$name';
    if (entity is Directory) {
      _copyDirectory(
        entity,
        Directory(destPath),
        excludedNames: excludedNames,
      );
    } else if (entity is File) {
      entity.copySync(destPath);
    } else if (entity is Link) {
      Link(destPath).createSync(entity.targetSync());
    }
  }
}

Future<_ProcessResult> _run(
  String executable,
  List<String> arguments, {
  required String workingDirectory,
  required Map<String, String> environment,
  Duration timeout = const Duration(minutes: 10),
}) async {
  final Process process = await Process.start(
    executable,
    arguments,
    workingDirectory: workingDirectory,
    environment: environment,
  );
  final StringBuffer stdoutBuffer = StringBuffer();
  final StringBuffer stderrBuffer = StringBuffer();
  final Future<void> outFuture =
      process.stdout.transform(utf8.decoder).forEach(stdoutBuffer.write);
  final Future<void> errFuture =
      process.stderr.transform(utf8.decoder).forEach(stderrBuffer.write);
  final int exitCode = await process.exitCode.timeout(
    timeout,
    onTimeout: () {
      process.kill(ProcessSignal.sigkill);
      throw TimeoutException('命令超时: $executable ${arguments.join(' ')}');
    },
  );
  await Future.wait<void>(<Future<void>>[outFuture, errFuture]);
  return _ProcessResult(
    exitCode,
    stdoutBuffer.toString(),
    stderrBuffer.toString(),
  );
}

class _ProcessResult {
  _ProcessResult(this.exitCode, this.stdout, this.stderr);
  final int exitCode;
  final String stdout;
  final String stderr;
}

class _CheckResult {
  _CheckResult(this.name);
  final String name;
  final List<String> errors = <String>[];
  String? result;
  bool skipped = false;
}

String _sanitize(String text, String tempPath, String targetAbs, String targetArg) {
  return text
      .replaceAll(tempPath, '<tmp>')
      .replaceAll(targetAbs, targetArg)
      .replaceAll(Directory.current.path, '.');
}

Future<void> main(List<String> argv) async {
  final _Args args = _parseArgs(argv);
  if (args.help) {
    stdout.writeln(
      '用法: dart run run_verifier.dart --target ../flutter_workspace '
      '[--flutter /path/to/flutter] [--keep-temp]',
    );
    return;
  }

  final String targetAbs =
      Directory(args.target).absolute.path.replaceAll(RegExp(r'/+$'), '');
  final Directory targetDir = Directory(targetAbs);
  if (!targetDir.existsSync()) {
    _fail('被测工程目录不存在: ${args.target}');
  }
  if (!File('$targetAbs/pubspec.yaml').existsSync()) {
    _fail('被测工程缺少 pubspec.yaml: ${args.target}');
  }

  final String scriptDir = File.fromUri(Platform.script).parent.path;
  final File testSource = File('$scriptDir/verifier_test.dart');
  if (!testSource.existsSync()) {
    _fail('找不到 verifier_test.dart（应与 run_verifier.dart 同目录）');
  }

  final String flutter =
      args.flutter ?? Platform.environment['FLUTTER_BIN'] ?? 'flutter';
  final String tempPath = Directory.systemTemp
      .createTempSync('trajectory_verifier_')
      .path;
  final Directory tempDir = Directory(tempPath);

  final Map<String, String> env = <String, String>{
    ...Platform.environment,
    'CI': 'true',
    'FLUTTER_SUPPRESS_ANALYTICS': 'true',
  };

  stdout.writeln('Target: ${args.target}');
  stdout.writeln('Verifier: flutter test (独立注入 test/_verifier_generated_test.dart)');

  int resultCode = 0;
  try {
    _copyDirectory(
      targetDir,
      tempDir,
      excludedNames: <String>{
        '.dart_tool',
        '.git',
        'build',
        'test',
        'dart_test.yaml',
      },
    );
    Directory('$tempPath/test').createSync(recursive: true);
    testSource.copySync('$tempPath/test/_verifier_generated_test.dart');

    // 1) 解析依赖
    final _ProcessResult pubGet = await _run(
      flutter,
      <String>['pub', 'get'],
      workingDirectory: tempPath,
      environment: env,
    );
    if (pubGet.exitCode != 0) {
      stdout.writeln('flutter pub get 失败（exit=${pubGet.exitCode}）');
      stdout.writeln(
        _sanitize(pubGet.stdout + pubGet.stderr, tempPath, targetAbs, args.target),
      );
      stdout.writeln('Verifier FAILED: 依赖解析失败');
      resultCode = 1;
      return;
    }

    // 2) 运行 verifier 夹具（JSON reporter 逐条解析）
    final _ProcessResult testRun = await _run(
      flutter,
      <String>[
        'test',
        '--no-pub',
        '--reporter',
        'json',
        'test/_verifier_generated_test.dart',
      ],
      workingDirectory: tempPath,
      environment: env,
    );

    final Map<int, _CheckResult> checks = <int, _CheckResult>{};
    final List<_CheckResult> ordered = <_CheckResult>[];
    final List<String> nonJsonLines = <String>[];
    final List<String> printLines = <String>[];
    final List<String> loadErrors = <String>[];
    String? doneError;

    for (final String line in const LineSplitter().convert(testRun.stdout)) {
      if (line.trim().isEmpty) continue;
      dynamic event;
      try {
        event = jsonDecode(line);
      } catch (_) {
        nonJsonLines.add(line);
        continue;
      }
      if (event is! Map) {
        nonJsonLines.add(line);
        continue;
      }
      final String type = '${event['type']}';
      if (type == 'testStart') {
        final Map<dynamic, dynamic> test =
            (event['test'] as Map<dynamic, dynamic>?) ?? <dynamic, dynamic>{};
        final int id = (test['id'] as num?)?.toInt() ?? -1;
        final String name = '${test['name'] ?? ''}';
        final _CheckResult check = _CheckResult(name);
        checks[id] = check;
        ordered.add(check);
      } else if (type == 'error') {
        final int id = (event['testID'] as num?)?.toInt() ?? -1;
        final _CheckResult? check = checks[id];
        final String error = '${event['error'] ?? ''}'.trim();
        if (check != null && error.isNotEmpty) {
          check.errors.add(error);
        }
      } else if (type == 'print') {
        final String message = '${event['message'] ?? ''}';
        if (message.trim().isNotEmpty) {
          printLines.add(message.trimRight());
        }
      } else if (type == 'testDone') {
        final int id = (event['testID'] as num?)?.toInt() ?? -1;
        final _CheckResult? check = checks[id];
        if (check != null) {
          check.result = '${event['result'] ?? 'unknown'}';
          check.skipped = event['skipped'] == true;
        }
      } else if (type == 'done') {
        if (event['success'] == false) {
          doneError = 'flutter test 报告 done.success=false';
        }
      }
    }

    for (final String line in printLines) {
      stdout.writeln(_sanitize(line, tempPath, targetAbs, args.target));
    }

    int passed = 0;
    int failed = 0;
    int skippedCount = 0;
    for (final _CheckResult check in ordered) {
      if (!check.name.startsWith('[')) {
        if (check.result != 'success' && !check.skipped && check.errors.isNotEmpty) {
          loadErrors.addAll(check.errors);
        }
        continue;
      }
      final bool isSkip = check.skipped || check.result == 'skipped';
      final bool isPass = !isSkip && check.result == 'success';
      if (isPass) {
        passed++;
        stdout.writeln('${check.name} ... PASS');
      } else if (isSkip) {
        skippedCount++;
        stdout.writeln('${check.name} ... SKIP（不允许跳过关键断言）');
      } else {
        failed++;
        stdout.writeln('${check.name} ... FAIL');
        for (final String error in check.errors) {
          final List<String> lines = error.split('\n');
          for (final String line in lines.take(6)) {
            stdout.writeln('    ${_sanitize(line, tempPath, targetAbs, args.target)}');
          }
          if (lines.length > 6) stdout.writeln('    ...');
        }
      }
    }

    // 分组统计
    stdout.writeln('--- 分组统计 ---');
    for (final String group in _requiredGroups) {
      final List<_CheckResult> groupChecks = ordered
          .where((_CheckResult c) =>
              c.name.startsWith('[') && c.name.startsWith(group))
          .toList();
      final int groupPassed = groupChecks
          .where((_CheckResult c) =>
              !(c.skipped || c.result == 'skipped') && c.result == 'success')
          .length;
      stdout.writeln('$group ${groupPassed}/${groupChecks.length} passed');
      if (groupChecks.isEmpty) failed++;
    }

    // 拦截规则：用例数量不足、被跳过、编译失败、非 0 退出码均判不通过。
    final int executed =
        ordered.where((_CheckResult c) => c.name.startsWith('[')).length;
    final List<String> failures = <String>[];
    if (executed < _expectedCheckCount) {
      failures.add(
        '执行的用例数不足: $executed < $_expectedCheckCount'
        '（可能编译失败或被规避）',
      );
    }
    if (skippedCount > 0) failures.add('存在被跳过的断言: $skippedCount');
    if (failed > 0) failures.add('断言失败: $failed');
    if (doneError != null) failures.add(doneError);
    if (testRun.exitCode != 0) {
      failures.add('flutter test 退出码非 0: ${testRun.exitCode}');
    }
    if (failures.isNotEmpty && loadErrors.isNotEmpty) {
      stdout.writeln('--- 加载/编译错误（前 15 行）---');
      for (final String error in loadErrors) {
        for (final String line in error.split('\n').take(15)) {
          stdout.writeln('    ${_sanitize(line, tempPath, targetAbs, args.target)}');
        }
        stdout.writeln('    ...');
      }
    }
    if (failures.isNotEmpty && nonJsonLines.isNotEmpty) {
      stdout.writeln('--- flutter test 原始输出（前 40 行）---');
      for (final String line in nonJsonLines.take(40)) {
        stdout.writeln(_sanitize(line, tempPath, targetAbs, args.target));
      }
    }
    if (failures.isNotEmpty && testRun.stderr.trim().isNotEmpty) {
      stdout.writeln('--- stderr（前 20 行）---');
      final List<String> stderrLines = testRun.stderr.trim().split('\n');
      for (final String line in stderrLines.take(20)) {
        stdout.writeln(_sanitize(line, tempPath, targetAbs, args.target));
      }
    }

    stdout.writeln(
      'Total: $passed/$executed checks passed, '
      '$failed failed, $skippedCount skipped.',
    );
    if (failures.isEmpty) {
      stdout.writeln('All verifier checks passed.');
      resultCode = 0;
    } else {
      for (final String failure in failures) {
        stdout.writeln('Verifier FAILED: $failure');
      }
      resultCode = 1;
    }
  } finally {
    if (!args.keepTemp) {
      try {
        tempDir.deleteSync(recursive: true);
      } catch (_) {
        // 忽略清理失败
      }
    } else {
      stdout.writeln('临时目录保留: $tempPath');
    }
    exitCode = resultCode;
  }
}
