'use strict';

async function runCases(moduleName, cases, ctx, options) {
  const opts = options || {};
  const results = [];
  for (const name of Object.keys(cases)) {
    const fn = cases[name];
    try {
      const value = await fn(ctx);
      let detail = '';
      if (typeof value === 'string') {
        detail = value;
      } else if (value && typeof value === 'object' && value.detail) {
        detail = String(value.detail);
      }
      const entry = {
        module: moduleName,
        name: name,
        fullName: moduleName + '::' + name,
        passed: true,
        detail: detail
      };
      results.push(entry);
      if (!opts.quiet) {
        console.log('PASS ' + entry.fullName + (detail ? ' — ' + detail : ''));
      }
    } catch (err) {
      const message = err && err.message ? err.message : String(err);
      const entry = {
        module: moduleName,
        name: name,
        fullName: moduleName + '::' + name,
        passed: false,
        detail: message
      };
      results.push(entry);
      if (!opts.quiet) {
        console.log('FAIL ' + entry.fullName + ' — ' + message);
      }
    }
  }
  return results;
}

function passed(results) {
  return results.every(function (item) { return item.passed; });
}

function summaryLine(label, results) {
  const failed = results.filter(function (item) { return !item.passed; }).length;
  if (failed === 0) {
    return label + ': PASS (' + results.length + '/' + results.length + ' cases)';
  }
  return label + ': FAIL (' + failed + '/' + results.length + ' failed)';
}

function assert(condition, message) {
  if (!condition) {
    throw new Error(message);
  }
}

module.exports = {
  runCases: runCases,
  passed: passed,
  summaryLine: summaryLine,
  assert: assert
};
