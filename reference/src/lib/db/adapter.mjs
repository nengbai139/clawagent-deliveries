import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);

let sqlJsInitPromise = null;

async function loadSqlJs() {
  if (!sqlJsInitPromise) {
    sqlJsInitPromise = (async () => {
      const initSqlJs = (await import('sql.js')).default;
      const distDir = path.dirname(require.resolve('sql.js'));
      const wasmBinary = fs.readFileSync(path.join(distDir, 'sql-wasm.wasm'));
      return initSqlJs({ wasmBinary });
    })();
  }
  return sqlJsInitPromise;
}

/**
 * Open a SQLite database.
 *
 * Primary driver: better-sqlite3 (native, fast). If the optional native module
 * is not installed or cannot be loaded on the current Node ABI, transparently
 * falls back to sql.js (pure JavaScript/WASM).
 *
 * @param {string} filePath
 * @param {{ writable?: boolean }} [options]
 */
export async function openDatabase(filePath, options = {}) {
  const writable = options.writable !== false;
  const resolved = path.resolve(filePath);
  fs.mkdirSync(path.dirname(resolved), { recursive: true });

  let BetterSqlite3 = null;
  try {
    // Variable specifier keeps bundlers from hard-failing on the optional module.
    const moduleName = 'better-sqlite3';
    const mod = await import(moduleName);
    BetterSqlite3 = mod.default ?? mod;
  } catch {
    BetterSqlite3 = null;
  }

  if (BetterSqlite3) {
    try {
      const db = new BetterSqlite3(resolved);
      db.pragma('foreign_keys = ON');
      return makeBetterAdapter(db);
    } catch {
      // ABI / native binding failure: fall through to sql.js.
    }
  }

  const SQL = await loadSqlJs();
  const existing =
    fs.existsSync(resolved) && fs.statSync(resolved).size > 0
      ? fs.readFileSync(resolved)
      : null;
  const db = existing ? new SQL.Database(existing) : new SQL.Database();
  db.run('PRAGMA foreign_keys = ON');
  return makeSqlJsAdapter(db, resolved, writable);
}

function makeBetterAdapter(db) {
  return {
    driver: 'better-sqlite3',
    all(sql, params = []) {
      return db.prepare(sql).all(...params);
    },
    get(sql, params = []) {
      return db.prepare(sql).get(...params);
    },
    run(sql, params = []) {
      return db.prepare(sql).run(...params);
    },
    exec(sql) {
      db.exec(sql);
    },
    persist() {},
    close() {
      db.close();
    }
  };
}

function makeSqlJsAdapter(db, filePath, writable) {
  let dirty = false;

  function bind(stmt, params) {
    if (params && params.length > 0) stmt.bind(params);
  }

  function collect(stmt) {
    const rows = [];
    while (stmt.step()) rows.push(stmt.getAsObject());
    return rows;
  }

  function persist() {
    if (!writable || !dirty) return;
    fs.writeFileSync(filePath, Buffer.from(db.export()));
    dirty = false;
  }

  return {
    driver: 'sql.js',
    all(sql, params = []) {
      const stmt = db.prepare(sql);
      try {
        bind(stmt, params);
        return collect(stmt);
      } finally {
        stmt.free();
      }
    },
    get(sql, params = []) {
      const rows = this.all(sql, params);
      return rows[0];
    },
    run(sql, params = []) {
      if (params && params.length > 0) db.run(sql, params);
      else db.run(sql);
      dirty = true;
    },
    exec(sql) {
      db.exec(sql);
      dirty = true;
    },
    persist,
    close() {
      persist();
      db.close();
    }
  };
}