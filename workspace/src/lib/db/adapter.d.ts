export interface SqlAdapter {
  driver: 'better-sqlite3' | 'sql.js';
  all<T = Record<string, unknown>>(sql: string, params?: unknown[]): T[];
  get<T = Record<string, unknown>>(sql: string, params?: unknown[]): T | undefined;
  run(sql: string, params?: unknown[]): unknown;
  exec(sql: string): void;
  persist(): void;
  close(): void;
}

export function openDatabase(
  filePath: string,
  options?: { writable?: boolean }
): Promise<SqlAdapter>;