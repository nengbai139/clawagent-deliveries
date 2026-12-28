require_relative "boot"

require "rails"
require "active_model/railtie"
require "active_record/railtie"
require "action_controller/railtie"
require "action_view/railtie"

Bundler.require(*Rails.groups)

module Workspace
  class Application < Rails::Application
    config.load_defaults 7.1

    config.autoload_lib(ignore: %w(assets tasks))

    # 时区参数走环境变量，默认 UTC；修改后需重启进程生效。
    config.time_zone = ENV.fetch("APP_TIME_ZONE", "UTC")
    config.active_record.default_timezone = :utc

    # 本应用没有 credentials 密钥文件：非生产环境使用固定本地兜底值。
    config.secret_key_base = ENV.fetch(
      "SECRET_KEY_BASE",
      "local-test-only-secret-key-base-not-for-production-000000000000000000000000"
    )

    config.generators.system_tests = nil
  end
end
