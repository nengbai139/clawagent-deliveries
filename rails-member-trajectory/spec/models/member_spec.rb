require_relative "../rails_helper"

RSpec.describe "member_spec", type: :model do
  it "test_valid_member_saves" do
    member = Member.create!(name: "张三（虚构）", member_code: "M-0001")
    expect(member).to be_persisted
    expect(Member.find(member.id).member_code).to eq("M-0001")
  end

  it "test_rejects_blank_name" do
    member = Member.new(name: "  ", member_code: "M-0002")
    expect(member).not_to be_valid
    expect(member.errors[:name]).not_to be_empty
  end

  it "test_rejects_blank_member_code" do
    member = Member.new(name: "李四（虚构）", member_code: nil)
    expect(member).not_to be_valid
    expect(member.errors[:member_code]).not_to be_empty
  end

  it "test_rejects_duplicate_member_code" do
    Member.create!(name: "张三（虚构）", member_code: "M-DUP-1")
    dup = Member.new(name: "李四（虚构）", member_code: "M-DUP-1")
    expect(dup).not_to be_valid
    expect(dup.errors[:member_code]).not_to be_empty
  end

  it "test_db_enforces_unique_member_code" do
    Member.create!(name: "张三（虚构）", member_code: "M-DB-1")
    duplicate = Member.new(name: "李四（虚构）", member_code: "M-DB-1")
    expect { duplicate.save!(validate: false) }.to raise_error(ActiveRecord::RecordNotUnique)
  end

  it "test_member_has_many_visit_logs" do
    member = create_member(member_code: "M-ASSOC-1")
    log = member.visit_logs.create!(visited_at: Time.zone.parse("2026-12-28 09:00"), source: "web")
    expect(member.reload.visit_logs.pluck(:id)).to eq([log.id])
  end

  it "test_visit_log_requires_member_source_visited_at" do
    member = create_member(member_code: "M-VL-1")
    missing_member = VisitLog.new(visited_at: Time.zone.now, source: "web")
    missing_source = VisitLog.new(member: member, visited_at: Time.zone.now, source: "")
    missing_time = VisitLog.new(member: member, visited_at: nil, source: "web")

    expect(missing_member).not_to be_valid
    expect(missing_source).not_to be_valid
    expect(missing_time).not_to be_valid
  end

  it "test_visit_log_rejects_duplicate_member_time_source" do
    member = create_member(member_code: "M-VL-2")
    time = Time.zone.parse("2026-12-28 10:00")
    create_log(member, visited_at: time, source: "web")
    duplicate = VisitLog.new(member: member, visited_at: time, source: "web")
    expect(duplicate).not_to be_valid
  end

  it "test_db_enforces_unique_visit_log_combo" do
    member = create_member(member_code: "M-VL-3")
    time = Time.zone.parse("2026-12-28 11:00")
    create_log(member, visited_at: time, source: "web")
    duplicate = VisitLog.new(member: member, visited_at: time, source: "web")
    expect { duplicate.save!(validate: false) }.to raise_error(ActiveRecord::RecordNotUnique)
  end

  it "test_schema_matches_migration_contract" do
    conn = ActiveRecord::Base.connection

    expect(Member.column_names).to include("name", "member_code", "created_at", "updated_at")
    expect(Member.columns_hash["name"].null).to be(false)
    expect(Member.columns_hash["member_code"].null).to be(false)

    expect(VisitLog.column_names).to include("member_id", "visited_at", "source", "created_at", "updated_at")
    expect(VisitLog.columns_hash["member_id"].null).to be(false)
    expect(VisitLog.columns_hash["visited_at"].null).to be(false)
    expect(VisitLog.columns_hash["source"].null).to be(false)

    member_unique = conn.indexes("members").select(&:unique).map(&:columns)
    expect(member_unique).to include(["member_code"])

    visit_unique = conn.indexes("visit_logs").select(&:unique).map(&:columns)
    expect(visit_unique).to include(%w[member_id visited_at source])

    foreign_keys = conn.foreign_keys("visit_logs").map { |fk| [fk.from_table, fk.to_table] }
    expect(foreign_keys).to include(%w[visit_logs members])
  end
end
