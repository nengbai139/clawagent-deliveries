require "active_support/core_ext/integer/time"

Rails.application.configure do
  config.enable_reloading = false
  config.eager_load = true
  config.consider_all_requests_local = false
  config.log_level = :info
  config.assume_ssl = true
  config.force_ssl = true
  config.action_controller.allow_forgery_protection = true
  config.secret_key_base = ENV.fetch("SECRET_KEY_BASE")
end
