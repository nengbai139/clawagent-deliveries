// Static (AST) audit proving configurable parameters are carried by env/config
// rather than scattered as hardcoded literals in the application source.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..', '..');

const require = createRequire(path.join(ROOT, 'reference', 'package.json'));
const ts = require('typescript');

const EXPECTED_ENV = [
  'DATABASE_PATH',
  'PAGE_SIZE_DEFAULT',
  'PAGE_SIZE_MAX',
  'RECENT_ORDERS_DEFAULT',
  'RECENT_ORDERS_MAX',
  'PRODUCT_CACHE_TTL_MS',
  'PRODUCT_CACHE_MAX_ENTRIES'
];

const FORBIDDEN_LITERALS_OUTSIDE_CONFIG = {
  '4391': 'verifier port',
  '60000': 'cache TTL default',
  '100': 'page size max default',
  '20': 'page size default / recent max default',
  '500': 'cache max entries default'
};

function walk(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full, out);
    else if (/\.(ts|svelte|js|mjs)$/.test(entry.name)) out.push(full);
  }
  return out;
}

function auditProject(projectName) {
  const srcDir = path.join(ROOT, projectName, 'src');
  const files = walk(srcDir);
  const envReads = [];
  const forbidden = [];
  let numericLiteralNodes = 0;
  let parsedFiles = 0;

  for (const file of files) {
    const sourceText = fs.readFileSync(file, 'utf8');
    if (file.endsWith('.svelte')) {
      // Check script blocks only; simple regex is enough to catch env/port usage.
      if (/process\.env/.test(sourceText)) envReads.push({ file, env: 'process.env' });
      if (/\b4391\b/.test(sourceText)) forbidden.push({ file, literal: '4391' });
      continue;
    }
    const sourceFile = ts.createSourceFile(
      file,
      sourceText,
      ts.ScriptTarget.Latest,
      true,
      file.endsWith('.mjs') || file.endsWith('.js') ? ts.ScriptKind.JS : ts.ScriptKind.TS
    );
    parsedFiles += 1;
    const isConfig = file.endsWith(`${path.sep}config.ts`);

    const visit = (node) => {
      if (ts.isNumericLiteral(node)) {
        numericLiteralNodes += 1;
        if (!isConfig && FORBIDDEN_LITERALS_OUTSIDE_CONFIG[node.text]) {
          forbidden.push({ file: path.relative(ROOT, file), literal: node.text });
        }
      }
      // process.env.FOO
      if (
        ts.isPropertyAccessExpression(node) &&
        ts.isPropertyAccessExpression(node.expression) &&
        node.expression.expression.getText(sourceFile) === 'process' &&
        node.expression.name.text === 'env'
      ) {
        envReads.push({ file: path.relative(ROOT, file), env: node.name.text });
      }
      // process.env['FOO']
      if (
        ts.isElementAccessExpression(node) &&
        ts.isPropertyAccessExpression(node.expression) &&
        node.expression.expression.getText(sourceFile) === 'process' &&
        node.expression.name.text === 'env' &&
        ts.isStringLiteral(node.argumentExpression)
      ) {
        envReads.push({ file: path.relative(ROOT, file), env: node.argumentExpression.text });
      }
      // intEnv('FOO', ...)
      if (
        ts.isCallExpression(node) &&
        ts.isIdentifier(node.expression) &&
        node.expression.text === 'intEnv' &&
        node.arguments.length > 0 &&
        ts.isStringLiteral(node.arguments[0])
      ) {
        envReads.push({ file: path.relative(ROOT, file), env: node.arguments[0].text });
      }
      ts.forEachChild(node, visit);
    };
    visit(sourceFile);
  }

  const configFile = path.join(ROOT, projectName, 'src', 'lib', 'db', 'config.ts');
  const envOutsideConfig = envReads.filter(
    (entry) => entry.file && path.resolve(ROOT, entry.file) !== configFile
  );
  const envNames = new Set(envReads.filter((e) => e.env !== 'process.env').map((e) => e.env));
  const missingEnv = EXPECTED_ENV.filter((name) => {
    if (name === 'PRODUCT_CACHE_TTL_MS' || name === 'PRODUCT_CACHE_MAX_ENTRIES') {
      return projectName === 'reference' && !envNames.has(name);
    }
    return !envNames.has(name);
  });

  return {
    project: projectName,
    parsedFiles,
    numericLiteralNodes,
    envNames: [...envNames].sort(),
    envReadsOutsideConfig: envOutsideConfig,
    forbiddenLiterals: forbidden,
    missingEnv
  };
}

const results = ['workspace', 'reference'].map(auditProject);

const verifyScript = fs.readFileSync(path.join(ROOT, 'verifier', 'verify.sh'), 'utf8');
const verifierOverrides = [
  '${VERIFIER_PORT:-4391}',
  '${VERIFIER_P95_MS:-200}',
  '${PERF_ROUNDS:-5}',
  '${PERF_REQUESTS:-100}',
  '${VERIFIER_SEED:-90210}'
];
const missingOverrides = verifierOverrides.filter((token) => !verifyScript.includes(token));

const ok =
  results.every(
    (r) => r.envReadsOutsideConfig.length === 0 && r.forbiddenLiterals.length === 0 && r.missingEnv.length === 0
  ) && missingOverrides.length === 0;

console.log(JSON.stringify({ ok, projects: results, verifierOverrides, missingVerifierOverrides: missingOverrides }, null, 2));
process.exit(ok ? 0 : 1);