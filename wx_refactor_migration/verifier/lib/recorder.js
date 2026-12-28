'use strict';

class Recorder {
  constructor(name) {
    this.name = name;
    this.steps = [];
    this.metrics = {};
  }

  add(name, passed, detail = '') {
    const ok = Boolean(passed);
    this.steps.push({ name, passed: ok, detail: String(detail) });
    return ok;
  }

  async step(name, fn) {
    try {
      const value = await fn();
      if (value && typeof value === 'object' && Object.prototype.hasOwnProperty.call(value, 'passed')) {
        return this.add(name, value.passed, value.detail || '');
      }
      if (value === false) return this.add(name, false, 'returned false');
      return this.add(name, true, typeof value === 'string' ? value : '');
    } catch (error) {
      const code = error && error.code ? `code=${error.code} ` : '';
      const message = error && error.message ? error.message.split('\n')[0] : String(error);
      return this.add(name, false, `${code}${message}`.trim());
    }
  }

  get passed() {
    return this.steps.length > 0 && this.steps.every((step) => step.passed);
  }
}

module.exports = { Recorder };
