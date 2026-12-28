# SQLite 的默认事务是 DEFERRED：两个并发事务都先读后写时会在升级写锁时返回
# SQLITE_BUSY（busy_timeout 不生效）。这里把 Rails 事务改为 BEGIN IMMEDIATE，
# 使写事务串行化，从而在 SQLite 上也能复现“会员行锁/串行写入”的语义。
require "active_record/connection_adapters/sqlite3_adapter"

module SqliteImmediateTransaction
  def begin_db_transaction
    log("begin immediate transaction", "TRANSACTION") do
      with_raw_connection(allow_retry: true, materialize_transactions: false) do |conn|
        conn.execute("BEGIN IMMEDIATE")
      end
    end
  end
end

ActiveRecord::ConnectionAdapters::SQLite3Adapter.prepend(SqliteImmediateTransaction)
