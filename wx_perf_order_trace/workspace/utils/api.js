// Simulated order API. It adds a configurable latency and can inject one
// deterministic transient failure per selected order (first attempt only).
let config = { latencyMs: 1, transientErrorEvery: 0 };
let state = createState();

function createState() {
  return {
    attempts: 0,
    resolved: 0,
    rejected: 0,
    active: 0,
    maxConcurrent: 0,
    firstStart: 0,
    lastEnd: 0,
    resolvedIds: [],
    resolvedSet: {},
  };
}

function configure(options = {}) {
  config = Object.assign({}, config, options);
}

function reset(options = {}) {
  state = createState();
  config = { latencyMs: 1, transientErrorEvery: 0 };
  configure(options);
}

function fetchOrder(order) {
  const id = order.order_id;
  const numericId = parseInt(String(id).slice(4), 10);
  state.attemptsById = state.attemptsById || {};
  const orderAttempt = (state.attemptsById[id] || 0) + 1;
  state.attemptsById[id] = orderAttempt;

  state.attempts += 1;
  state.active += 1;
  if (state.active > state.maxConcurrent) {
    state.maxConcurrent = state.active;
  }
  const now = Date.now();
  if (!state.firstStart) {
    state.firstStart = now;
  }

  return new Promise((resolve, reject) => {
    setTimeout(() => {
      state.active -= 1;
      state.lastEnd = Math.max(state.lastEnd, Date.now());
      const transientFailure =
        config.transientErrorEvery > 0 &&
        orderAttempt === 1 &&
        numericId % config.transientErrorEvery === 0;
      if (transientFailure) {
        state.rejected += 1;
        reject(new Error('MOCK_API_TRANSIENT_ERROR ' + id));
        return;
      }
      state.resolved += 1;
      if (!state.resolvedSet[id]) {
        state.resolvedSet[id] = true;
        state.resolvedIds.push(id);
      }
      resolve(Object.assign({}, order));
    }, config.latencyMs);
  });
}

function getStats() {
  return {
    attempts: state.attempts,
    resolved: state.resolved,
    rejected: state.rejected,
    active: state.active,
    maxConcurrent: state.maxConcurrent,
    wallMs: state.firstStart ? state.lastEnd - state.firstStart : 0,
    resolvedIds: state.resolvedIds.slice(),
  };
}

module.exports = { configure, reset, fetchOrder, getStats };
