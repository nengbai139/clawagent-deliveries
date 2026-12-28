require_relative "rails_helper"

RSpec.describe "delivery_spec", type: :model do
  DELIVERABLE_ROOT = File.expand_path("..", __dir__)

  it "test_deliverable_layout_is_complete" do
    required = [
      "README.md",
      "LICENSE.materials.md",
      "workspace/Gemfile",
      "workspace/config/routes.rb",
      "workspace/db/seeds.rb",
      "workspace/db/migrate/20260101000001_create_members.rb",
      "workspace/db/migrate/20260101000002_create_visit_logs.rb",
      "solution/app/models/member.rb",
      "solution/app/models/visit_log.rb",
      "solution/app/controllers/members_controller.rb",
      "solution/app/views/members/show.html.erb",
      "spec/rails_helper.rb",
      "spec/models/member_spec.rb",
      "spec/requests/members_flow_spec.rb"
    ]
    missing = required.reject { |path| File.exist?(File.join(DELIVERABLE_ROOT, path)) }
    expect(missing).to eq([])
  end

  it "test_readme_documents_setup_and_acceptance_mapping" do
    readme = File.read(File.join(DELIVERABLE_ROOT, "README.md"))
    expect(readme).to include("bin/setup")
    expect(readme).to include("bin/rails db:setup")
    expect(readme).to include("bin/rails test:all")
    expect(readme).to include("验收标准")
  end

  it "test_migrations_define_up_and_down" do
    %w[
      20260101000001_create_members.rb
      20260101000002_create_visit_logs.rb
    ].each do |file|
      source = File.read(File.join(DELIVERABLE_ROOT, "workspace/db/migrate", file))
      expect(source).to include("def up")
      expect(source).to include("def down")
    end
  end

  it "test_seeds_are_fictional_and_deterministic" do
    seeds = File.read(File.join(DELIVERABLE_ROOT, "workspace/db/seeds.rb"))
    expect(seeds).to include("虚构")
    expect(seeds).not_to match(/1[3-9]\d{9}/)
    expect(seeds).not_to match(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i)
    expect(seeds).not_to match(/\b\d{17}[\dXx]\b/)
  end

  it "test_license_materials_table_covers_deliverable_files" do
    license = File.read(File.join(DELIVERABLE_ROOT, "LICENSE.materials.md"))
    expect(license).to include("| 文件名 | 来源 | 许可证 | 允许改写 | 允许训练 |")
    expect(license).to include("MIT")

    paths = [
      "README.md",
      "workspace/Gemfile",
      "workspace/Gemfile.lock",
      "workspace/config/routes.rb",
      "workspace/db/seeds.rb",
      "workspace/db/schema.rb",
      "workspace/db/migrate/20260101000001_create_members.rb",
      "workspace/db/migrate/20260101000002_create_visit_logs.rb",
      "solution/app/models/member.rb",
      "solution/app/models/visit_log.rb",
      "solution/app/controllers/members_controller.rb",
      "solution/app/views/members/show.html.erb",
      "spec/rails_helper.rb",
      "spec/models/member_spec.rb",
      "spec/requests/members_flow_spec.rb",
      "spec/delivery_spec.rb"
    ]
    missing = paths.reject { |path| license.include?("`#{path}`") }
    expect(missing).to eq([])
  end

  it "test_no_real_credentials_are_committed" do
    forbidden = %w[
      workspace/config/master.key
      workspace/config/credentials.yml.enc
    ]
    present = forbidden.select { |path| File.exist?(File.join(DELIVERABLE_ROOT, path)) }
    expect(present).to eq([])
  end
end
