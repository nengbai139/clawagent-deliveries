ENV["RAILS_ENV"] ||= "test"

require_relative "../workspace/config/environment"
abort("The Rails environment is running in production mode!") if Rails.env.production?

require "rspec/rails"
require "capybara/rspec"
require "factory_bot_rails"
require "json"
require "time"
require "active_support/testing/time_helpers"

module VerifierConfig
  P95_LIMIT_MS = Float(ENV.fetch("VERIFIER_P95_LIMIT_MS", "300"))
  PERF_SAMPLES = Integer(ENV.fetch("VERIFIER_PERF_SAMPLES", "100"))
  PERF_ROUNDS = Integer(ENV.fetch("VERIFIER_PERF_ROUNDS", "3"))
  QUERY_BUDGET = Integer(ENV.fetch("VERIFIER_QUERY_BUDGET", "4"))
end

module VerifierHelpers
  def json_body
    JSON.parse(response.body)
  end

  def iso(time)
    time.utc.iso8601
  end

  def create_member(name: "测试会员（虚构）", member_code: "M-TEST-0001")
    Member.create!(name: name, member_code: member_code)
  end

  def create_log(member, visited_at:, source: "web")
    VisitLog.create!(member: member, visited_at: visited_at, source: source)
  end

  def post_visit_log(member_id, payload)
    post "/members/#{member_id}/visit_logs",
         params: payload.to_json,
         headers: { "CONTENT_TYPE" => "application/json", "ACCEPT" => "application/json" }
  end

  def get_json(path)
    get path, headers: { "ACCEPT" => "application/json" }
  end

  def count_sql_queries
    queries = []
    callback = lambda do |_name, _start, _finish, _id, payload|
      next if payload[:name] == "SCHEMA" || payload[:cached]

      sql = payload[:sql].to_s.strip
      next if sql.empty?
      next if sql.match?(/\A(BEGIN|COMMIT|ROLLBACK|SAVEPOINT|RELEASE|PRAGMA)/i)

      queries << sql
    end
    ActiveSupport::Notifications.subscribed(callback, "sql.active_record") { yield }
    queries
  end
end

RSpec.configure do |config|
  config.use_transactional_fixtures = true
  config.infer_spec_type_from_file_location!
  config.filter_rails_from_backtrace!
  config.include FactoryBot::Syntax::Methods
  config.include ActiveSupport::Testing::TimeHelpers
  config.include VerifierHelpers

end

Capybara.default_driver = :rack_test
Capybara.app = Rails.application

FactoryBot.define do
  factory :member do
    sequence(:name) { |n| "测试会员#{n}（虚构）" }
    sequence(:member_code) { |n| format("M-T%04d", n) }
  end

  factory :visit_log do
    association :member
    sequence(:visited_at) { |n| Time.zone.today.beginning_of_day + (n * 60) }
    sequence(:source) { |n| "source-#{n}" }
  end
end
