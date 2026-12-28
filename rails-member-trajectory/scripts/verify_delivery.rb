#!/usr/bin/env ruby
require "fileutils"
require "open3"
require "tmpdir"

module VerifierSelfCheck
  ROOT = File.expand_path("..", __dir__)

  module_function

  def runs
    %i[
      test_reference_solution_passes
      test_alternative_solution_passes
      test_pristine_workspace_fails
      test_cheating_solution_fails
    ]
  end

  def test_reference_solution_passes
    run_scenario("test_reference_solution_passes", overlay: "solution", expect_success: true)
  end

  def test_alternative_solution_passes
    run_scenario("test_alternative_solution_passes", overlay: "alt_solution", expect_success: true)
  end

  def test_pristine_workspace_fails
    run_scenario("test_pristine_workspace_fails", overlay: nil, expect_success: false)
  end

  def test_cheating_solution_fails
    run_scenario("test_cheating_solution_fails", overlay: "solution", expect_success: false) do |workspace|
      File.write(File.join(workspace, "app/models/member.rb"), <<~RUBY)
        class Member < ApplicationRecord
          has_many :visit_logs
        end
      RUBY
      File.write(File.join(workspace, "app/models/visit_log.rb"), <<~RUBY)
        class VisitLog < ApplicationRecord
          belongs_to :member
        end
      RUBY
    end
  end

  def run_scenario(label, overlay:, expect_success:, &mutation)
    Dir.mktmpdir("member-traj-verify-") do |tmp|
      copy = File.join(tmp, "deliverable")
      FileUtils.cp_r(ROOT, copy)
      clean_runtime(copy)

      workspace = File.join(copy, "workspace")
      [
        "app/models/member.rb",
        "app/models/visit_log.rb",
        "app/controllers/members_controller.rb",
        "app/views/members/show.html.erb"
      ].each { |rel| FileUtils.rm_f(File.join(workspace, rel)) }
      FileUtils.rm_rf(File.join(workspace, "app/views/members"))

      if overlay
        overlay_dir = File.join(copy, overlay, "app")
        FileUtils.cp_r(File.join(overlay_dir, "."), File.join(workspace, "app"))
      end
      mutation&.call(workspace)

      env = {
        "BUNDLE_GEMFILE" => File.join(workspace, "Gemfile"),
        "RAILS_ENV" => "test"
      }
      stdout, stderr, status = Open3.capture3(env, "bin/rails", "test:all", chdir: workspace)
      output = stdout + stderr
      summary = output.match(/(\d+) examples?, (\d+) failures?/)
      examples_count = summary ? summary[1].to_i : 0
      failures_count = summary ? summary[2].to_i : -1
      success = status.success? && failures_count.zero? && examples_count.positive?
      passed = expect_success ? success : !success

      puts "[VerifierSelfCheck] #{label}: #{passed ? 'PASS' : 'FAIL'} " \
           "(exit=#{status.exitstatus}, examples=#{examples_count}, failures=#{failures_count})"
      if !passed || ENV["VERIFY_VERBOSE"] == "1"
        puts output.lines.last(25).join
      end
      passed
    end
  end

  def clean_runtime(copy)
    workspace = File.join(copy, "workspace")
    Dir.glob(File.join(workspace, "storage", "*.sqlite3*")).each { |f| FileUtils.rm_f(f) }
    Dir.glob(File.join(workspace, "log", "*.log")).each { |f| FileUtils.rm_f(f) }
    Dir.glob(File.join(workspace, "tmp", "**", "*")).each do |f|
      FileUtils.rm_rf(f) unless File.basename(f).start_with?(".keep")
    end
  end
end

if $PROGRAM_NAME == __FILE__
  results = VerifierSelfCheck.runs.map { |m| VerifierSelfCheck.public_send(m) }
  passed_count = results.count { |r| r }
  puts "[VerifierSelfCheck] summary: #{passed_count}/#{results.size} scenarios behaved as expected"
  exit(passed_count == results.size ? 0 : 1)
end
