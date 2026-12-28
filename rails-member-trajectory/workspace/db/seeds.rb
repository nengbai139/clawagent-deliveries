# 全部种子数据均为虚构，仅用于本地演示与空库验证，不含任何真实个人信息。
# 本文件直接使用数据库连接写入，因此初始 workspace 在尚未实现模型时也能完成 db:setup。
conn = ActiveRecord::Base.connection
now = Time.now.utc.strftime("%Y-%m-%d %H:%M:%S.%6N")
base_day = Time.now.utc.beginning_of_day

members = [
  { name: "张三（虚构）", member_code: "M-0001" },
  { name: "李四（虚构）", member_code: "M-0002" },
  { name: "王五（虚构）", member_code: "M-0003" }
]

visit_specs = [
  [base_day - 86_400 + 23 * 3600 + 59 * 60, "web"],
  [base_day + 9 * 3600, "mini_program"],
  [base_day + 18 * 3600 + 30 * 60, "app"]
]

members.each do |attrs|
  member_id = conn.select_value(ActiveRecord::Base.sanitize_sql_array(
    ["SELECT id FROM members WHERE member_code = ? LIMIT 1", attrs[:member_code]]
  ))
  unless member_id
    conn.execute(ActiveRecord::Base.sanitize_sql_array(
      ["INSERT INTO members (name, member_code, created_at, updated_at) VALUES (?, ?, ?, ?)",
       attrs[:name], attrs[:member_code], now, now]
    ))
    member_id = conn.select_value(ActiveRecord::Base.sanitize_sql_array(
      ["SELECT id FROM members WHERE member_code = ? LIMIT 1", attrs[:member_code]]
    ))
  end

  visit_specs.each do |epoch, source|
    visited_at = Time.at(epoch).utc.strftime("%Y-%m-%d %H:%M:%S.%6N")
    exists = conn.select_value(ActiveRecord::Base.sanitize_sql_array(
      ["SELECT 1 FROM visit_logs WHERE member_id = ? AND visited_at = ? AND source = ? LIMIT 1",
       member_id, visited_at, source]
    ))
    next if exists

    conn.execute(ActiveRecord::Base.sanitize_sql_array(
      ["INSERT INTO visit_logs (member_id, visited_at, source, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
       member_id, visited_at, source, now, now]
    ))
  end
end
