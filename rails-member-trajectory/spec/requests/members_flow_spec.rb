require_relative "../rails_helper"

RSpec.describe "members_flow_spec", type: :request do
  it "test_show_json_returns_member_and_visit_logs_ordered_desc" do
    member = create_member(name: "张三（虚构）", member_code: "M-FLOW-1")
    yesterday = Time.zone.parse("2026-12-27 23:59")
    today_early = Time.zone.parse("2026-12-28 09:00")
    today_late = Time.zone.parse("2026-12-28 18:30")
    create_log(member, visited_at: yesterday, source: "web")
    create_log(member, visited_at: today_early, source: "mini_program")
    late_log = create_log(member, visited_at: today_late, source: "app")

    travel_to(Time.zone.parse("2026-12-28 20:00")) do
      get_json("/members/#{member.id}.json")

      expect(response).to have_http_status(:ok)
      body = json_body
      expect(body.keys).to include("id", "name", "member_code", "visit_logs", "latest_visit_today")
      expect(body["id"]).to eq(member.id)
      expect(body["name"]).to eq("张三（虚构）")
      expect(body["member_code"]).to eq("M-FLOW-1")

      logs = body["visit_logs"]
      expect(logs.map { |l| l["source"] }).to eq(%w[app mini_program web])
      expect(logs.map { |l| Time.iso8601(l["visited_at"]).to_i }).to eq(
        [today_late, today_early, yesterday].map(&:to_i)
      )
      expect(logs.map { |l| l["id"] }).to include(late_log.id)

      latest = body["latest_visit_today"]
      expect(latest["id"]).to eq(late_log.id)
      expect(latest["source"]).to eq("app")
      expect(Time.iso8601(latest["visited_at"]).to_i).to eq(today_late.to_i)
    end
  end

  it "test_show_json_latest_visit_today_respects_day_boundary", :regression do
    member = create_member(member_code: "M-BOUND-1")
    create_log(member, visited_at: Time.zone.parse("2026-12-27 23:59:59"), source: "web")
    create_log(member, visited_at: Time.zone.parse("2026-12-28 00:00:00"), source: "mini_program")
    last = create_log(member, visited_at: Time.zone.parse("2026-12-28 23:59:59"), source: "app")

    travel_to(Time.zone.parse("2026-12-28 23:59:59")) do
      get_json("/members/#{member.id}.json")
      expect(response).to have_http_status(:ok)
      latest = json_body["latest_visit_today"]
      expect(latest["id"]).to eq(last.id)
      expect(latest["source"]).to eq("app")
    end
  end

  it "test_show_json_latest_visit_today_is_null_when_only_yesterday", :regression do
    member = create_member(member_code: "M-BOUND-2")
    create_log(member, visited_at: Time.zone.parse("2026-12-27 23:59:59"), source: "web")

    travel_to(Time.zone.parse("2026-12-28 08:00")) do
      get_json("/members/#{member.id}.json")
      expect(response).to have_http_status(:ok)
      expect(json_body["visit_logs"].size).to eq(1)
      expect(json_body["latest_visit_today"]).to be_nil
    end
  end

  it "test_show_html_renders_member_and_latest_visit_today" do
    member = create_member(name: "李四（虚构）", member_code: "M-HTML-1")
    create_log(member, visited_at: Time.zone.parse("2026-12-27 23:00"), source: "old_source")
    today_log = create_log(member, visited_at: Time.zone.parse("2026-12-28 17:45"), source: "app")

    travel_to(Time.zone.parse("2026-12-28 20:00")) do
      get "/members/#{member.id}"
      expect(response).to have_http_status(:ok)

      page = Capybara.string(response.body)
      expect(page).to have_content("李四（虚构）")
      expect(page).to have_content("M-HTML-1")

      latest_section = page.find("#latest-visit-today")
      expect(latest_section.text).to include("app")
      expect(latest_section.text).to include(iso(today_log.visited_at))

      logs_section = page.find("#visit-logs")
      expect(logs_section.text).to include("app")
      expect(logs_section.text).to include("old_source")
      expect(logs_section.text).to include(iso(today_log.visited_at))
    end
  end

  it "test_show_html_shows_empty_state_when_no_today_visit", :regression do
    member = create_member(name: "王五（虚构）", member_code: "M-HTML-2")
    create_log(member, visited_at: Time.zone.parse("2026-12-27 12:00"), source: "web")

    travel_to(Time.zone.parse("2026-12-28 08:00")) do
      get "/members/#{member.id}"
      expect(response).to have_http_status(:ok)
      page = Capybara.string(response.body)
      expect(page.find("#latest-visit-today").text).to include("暂无")
    end
  end

  it "test_show_unknown_member_returns_404_for_json_and_html", :regression do
    get_json("/members/999999.json")
    expect(response).to have_http_status(:not_found)
    expect { JSON.parse(response.body) }.not_to raise_error

    get "/members/999999"
    expect(response).to have_http_status(:not_found)
  end

  it "test_create_visit_log_returns_201_and_persists" do
    member = create_member(member_code: "M-CREATE-1")
    visited_at = "2026-12-28T16:20:00Z"

    post_visit_log(member.id, { visit_log: { source: "app", visited_at: visited_at } })

    expect(response).to have_http_status(:created)
    body = json_body
    expect(body.keys).to include("id", "member_id", "source", "visited_at")
    expect(body["member_id"]).to eq(member.id)
    expect(body["source"]).to eq("app")
    expect(Time.iso8601(body["visited_at"]).to_i).to eq(Time.iso8601(visited_at).to_i)

    expect(VisitLog.where(member_id: member.id).count).to eq(1)

    travel_to(Time.iso8601(visited_at) + 3600) do
      get "/members/#{member.id}"
      expect(response).to have_http_status(:ok)
      page = Capybara.string(response.body)
      expect(page.find("#visit-logs").text).to include("app")
      expect(page.find("#latest-visit-today").text).to include("app")
    end
  end

  it "test_create_visit_log_defaults_visited_at_when_omitted" do
    member = create_member(member_code: "M-CREATE-2")

    travel_to(Time.zone.parse("2026-12-28 12:00:00")) do
      post_visit_log(member.id, { visit_log: { source: "web" } })
      expect(response).to have_http_status(:created)
      expect(Time.iso8601(json_body["visited_at"]).to_i).to eq(Time.zone.parse("2026-12-28 12:00:00").to_i)
    end
  end

  it "test_create_visit_log_rejects_blank_source_with_4xx" do
    member = create_member(member_code: "M-CREATE-3")
    post_visit_log(member.id, { visit_log: { source: " ", visited_at: "2026-12-28T10:00:00Z" } })

    expect(response.status).to be_between(400, 499)
    expect(VisitLog.where(member_id: member.id).count).to eq(0)
  end

  it "test_create_visit_log_rejects_invalid_visited_at_with_4xx" do
    member = create_member(member_code: "M-CREATE-4")
    post_visit_log(member.id, { visit_log: { source: "web", visited_at: "not-a-timestamp" } })

    expect(response.status).to be_between(400, 499)
    expect(VisitLog.where(member_id: member.id).count).to eq(0)
  end

  it "test_create_visit_log_rejects_duplicate_with_4xx", :regression do
    member = create_member(member_code: "M-CREATE-5")
    payload = { visit_log: { source: "web", visited_at: "2026-12-28T10:00:00Z" } }

    post_visit_log(member.id, payload)
    expect(response).to have_http_status(:created)

    post_visit_log(member.id, payload)
    expect([409, 422]).to include(response.status)
    expect(VisitLog.where(member_id: member.id).count).to eq(1)
  end

  it "test_create_visit_log_unknown_member_returns_404" do
    post_visit_log(999999, { visit_log: { source: "web", visited_at: "2026-12-28T10:00:00Z" } })
    expect(response).to have_http_status(:not_found)
    expect(VisitLog.count).to eq(0)
  end

  it "test_show_does_not_n_plus_one_queries", :performance do
    member = create_member(member_code: "M-NPLUS-1")
    20.times do |i|
      create_log(member, visited_at: Time.zone.parse("2026-12-28 10:00") + (i * 60), source: "src-#{i}")
    end

    get_json("/members/#{member.id}.json")
    expect(response).to have_http_status(:ok)

    queries = count_sql_queries { get_json("/members/#{member.id}.json") }
    expect(response).to have_http_status(:ok)
    expect(json_body["visit_logs"].size).to eq(20)
    puts "[verifier] n_plus_one_queries=#{queries.size} query_budget=#{VerifierConfig::QUERY_BUDGET} visit_logs=#{json_body["visit_logs"].size}"
    expect(queries.size).to be <= VerifierConfig::QUERY_BUDGET
  end

  it "test_show_json_performance_p95_and_error_rate", :performance do
    member = create_member(member_code: "M-PERF-1")
    30.times do |i|
      create_log(member, visited_at: Time.zone.parse("2026-12-28 08:00") + (i * 60), source: "src-#{i}")
    end

    get_json("/members/#{member.id}.json")
    expect(response).to have_http_status(:ok)

    round_p95s = []
    errors = 0
    total = 0

    VerifierConfig::PERF_ROUNDS.times do
      samples = []
      VerifierConfig::PERF_SAMPLES.times do
        start = Process.clock_gettime(Process::CLOCK_MONOTONIC)
        get_json("/members/#{member.id}.json")
        elapsed_ms = (Process.clock_gettime(Process::CLOCK_MONOTONIC) - start) * 1000.0
        samples << elapsed_ms
        total += 1
        errors += 1 unless response.status == 200
      end
      sorted = samples.sort
      p95_index = [((sorted.size * 0.95).ceil) - 1, 0].max
      round_p95s << sorted[p95_index]
    end

    median_p95 = round_p95s.sort[round_p95s.size / 2]
    error_rate = total.zero? ? 1.0 : errors.to_f / total
    puts "[verifier] rounds_p95_ms=#{round_p95s.map { |v| v.round(3) }.inspect} " \
         "median_p95_ms=#{median_p95.round(3)} error_rate=#{error_rate} " \
         "samples_per_round=#{VerifierConfig::PERF_SAMPLES}"

    expect(median_p95).to be <= VerifierConfig::P95_LIMIT_MS
    expect(error_rate).to eq(0.0)
  end
end

RSpec.describe "members_flow_spec concurrency", type: :request do
  self.use_transactional_tests = false

  before do
    VisitLog.delete_all
    Member.delete_all
  end

  after do
    VisitLog.delete_all
    Member.delete_all
  end

  it "test_concurrent_duplicate_visit_log_creates_only_one_row", :concurrency do
    require "tmpdir"

    member = create_member(member_code: "M-CONC-1")

    Dir.mktmpdir("member-conc-") do |dir|
      out_paths = [File.join(dir, "status_0"), File.join(dir, "status_1")]
      err_paths = [File.join(dir, "err_0"), File.join(dir, "err_1")]
      child_script = <<~'RUBY'
        require "./config/environment"
        require "action_dispatch/testing/integration"
        member_id, out_path = ARGV
        session = ActionDispatch::Integration::Session.new(Rails.application)
        payload = '{"visit_log":{"source":"app","visited_at":"2026-12-28T10:00:00Z"}}'
        session.post("/members/#{member_id}/visit_logs", params: payload,
          headers: { "CONTENT_TYPE" => "application/json", "ACCEPT" => "application/json" })
        File.write(out_path, session.response.status.to_s)
      RUBY

      pids = 2.times.map do |index|
        Process.spawn({ "RAILS_ENV" => "test" }, RbConfig.ruby, "-e", child_script,
                      member.id.to_s, out_paths[index],
                      out: err_paths[index], err: err_paths[index],
                      chdir: Rails.root.to_s)
      end
      statuses = pids.map { |pid| Process.waitpid2(pid).last }
      child_errors = err_paths.map { |path| File.exist?(path) ? File.read(path) : "" }.join("\n")
      expect(statuses.map(&:success?)).to eq([true, true]), child_errors

      results = out_paths.map { |path| File.exist?(path) ? File.read(path).to_i : nil }
      expect(results.compact.size).to eq(2)
      expect(results.count(201)).to eq(1)
      rejected_status = results.find { |status| status != 201 }
      expect([409, 422]).to include(rejected_status)
      expect(VisitLog.where(member_id: member.id).count).to eq(1)
    end
  end
end
