// Lightweight SQL execution tracer used by the verifier's trap checks.
// It counts every statement executed and keeps the SQL shapes (with ? placeholders)
// of the last /api request. Enabled in the scaffold's own servers only; it does not
// change application behaviour.
export function createTracer(rawDb) {
  const state = {
    queryCount: 0,
    totalQueries: 0,
    distinct: new Map(),
    lastRequest: null
  };
  const MAX_DISTINCT = 200;

  function record(sql) {
    state.queryCount += 1;
    state.totalQueries += 1;
    if (state.distinct.has(sql) || state.distinct.size < MAX_DISTINCT) {
      state.distinct.set(sql, (state.distinct.get(sql) || 0) + 1);
    }
  }

  const originalPrepare = rawDb.prepare.bind(rawDb);
  rawDb.prepare = (sql) => {
    const stmt = originalPrepare(sql);
    return {
      get: (...args) => {
        record(sql);
        return stmt.get(...args);
      },
      all: (...args) => {
        record(sql);
        return stmt.all(...args);
      },
      run: (...args) => {
        record(sql);
        return stmt.run(...args);
      },
      iterate: (...args) => {
        record(sql);
        return stmt.iterate(...args);
      }
    };
  };

  return {
    db: rawDb,
    reset() {
      state.queryCount = 0;
      state.distinct.clear();
    },
    snapshot() {
      return {
        queryCount: state.queryCount,
        distinct: [...state.distinct.entries()].map(([sql, count]) => ({ sql, count }))
      };
    },
    setLastRequest(meta) {
      state.lastRequest = meta;
    },
    diag() {
      return { totalQueries: state.totalQueries, lastRequest: state.lastRequest };
    }
  };
}
