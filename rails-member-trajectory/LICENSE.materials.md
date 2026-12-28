# 来源与授权说明（订单 18734 / Rails 单体功能开发题）

- 全部种子数据（`workspace/db/seeds.rb`）与测试数据均为**虚构**，不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容。
- 本单源码（workspace 应用骨架在 Rails 生成模板上精简改写、reference/alt solution、verifier、脚本）为**本项目原创**，以 MIT 许可证交付，允许改写与 AI 模型训练/评测。
- 第三方依赖均为开源 gem，许可证逐项列于文末表；版本由 `workspace/Gemfile.lock` 锁定。

## 交付文件来源与授权（逐文件）

| 文件名 | 来源 | 许可证 | 允许改写 | 允许训练 |
| --- | --- | --- | --- | --- |
| `LICENSE.materials.md` | 本项目原创（授权说明文档） | MIT | 是 | 是 |
| `README.md` | 本项目原创（任务说明） | MIT | 是 | 是 |
| `alt_solution/app/controllers/members_controller.rb` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `alt_solution/app/models/member.rb` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `alt_solution/app/models/visit_log.rb` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `alt_solution/app/views/members/show.html.erb` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `scripts/verify_delivery.rb` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `scripts/verify_migrations.sh` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `solution/app/controllers/members_controller.rb` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `solution/app/models/member.rb` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `solution/app/models/visit_log.rb` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `solution/app/views/members/show.html.erb` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `spec/delivery_spec.rb` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `spec/models/member_spec.rb` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `spec/rails_helper.rb` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `spec/requests/members_flow_spec.rb` | 本项目原创（本单编写） | MIT | 是 | 是 |
| `workspace/.gitignore` | 本项目原创（工具配置） | MIT | 是 | 是 |
| `workspace/.rspec` | 本项目原创（工具配置） | MIT | 是 | 是 |
| `workspace/.ruby-version` | 本项目原创（工具配置） | MIT | 是 | 是 |
| `workspace/Gemfile` | 本项目原创（依赖声明） | MIT | 是 | 是 |
| `workspace/Gemfile.lock` | Bundler 解析 Gemfile 生成（依赖版本锁定；各 gem 许可证见下方第三方清单） | 各 gem 原许可证（MIT/BSD/Apache-2.0 等） | 是 | 是 |
| `workspace/README.md` | 本项目原创（workspace 入口说明） | MIT | 是 | 是 |
| `workspace/Rakefile` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/app/controllers/application_controller.rb` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/app/controllers/concerns/.keep` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/app/models/application_record.rb` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/app/models/concerns/.keep` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/app/views/layouts/application.html.erb` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/bin/rails` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/bin/rake` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/bin/setup` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/config.ru` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/config/application.rb` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/config/boot.rb` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/config/database.yml` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/config/environment.rb` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/config/environments/development.rb` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/config/environments/production.rb` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/config/environments/test.rb` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/config/initializers/filter_parameter_logging.rb` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/config/initializers/sqlite_immediate_transactions.rb` | Rails 7.1.5.2 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/config/locales/en.yml` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/config/puma.rb` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/config/routes.rb` | 本项目原创（路由） | MIT | 是 | 是 |
| `workspace/db/migrate/20260101000001_create_members.rb` | 本项目原创（ActiveRecord 迁移） | MIT | 是 | 是 |
| `workspace/db/migrate/20260101000002_create_visit_logs.rb` | 本项目原创（ActiveRecord 迁移） | MIT | 是 | 是 |
| `workspace/db/schema.rb` | 由本项目迁移生成（Rails schema dumper） | MIT | 是 | 是 |
| `workspace/db/seeds.rb` | 本项目原创（种子脚本；全部数据虚构，无真实个人信息） | MIT | 是 | 是 |
| `workspace/lib/tasks/.keep` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/log/.keep` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/public/404.html` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/public/422.html` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/public/500.html` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/storage/.keep` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/tmp/.keep` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/tmp/pids/.keep` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/tmp/storage/.keep` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |
| `workspace/vendor/.keep` | Rails 7.1.5.2 `rails new --minimal` 生成模板（本项目按需精简/改写） | MIT | 是 | 是 |

> 上表共 58 行，覆盖交付目录下全部源码/配置/文档文件（运行时生成的 SQLite 数据库与日志不入库）。

## 第三方依赖许可证（`workspace/Gemfile.lock`，共 74 个 gem）

| 文件名 | 来源 | 许可证 | 允许改写 | 允许训练 |
| --- | --- | --- | --- | --- |
| `actioncable-7.1.5.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `actionmailbox-7.1.5.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `actionmailer-7.1.5.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `actionpack-7.1.5.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `actiontext-7.1.5.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `actionview-7.1.5.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `activejob-7.1.5.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `activemodel-7.1.5.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `activerecord-7.1.5.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `activestorage-7.1.5.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `activesupport-7.1.5.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `addressable-2.10.0` | rubygems.org（Gemfile.lock 锁定） | Apache-2.0 | 按原许可证 | 是 |
| `base64-0.1.1` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `benchmark-0.5.0` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `bigdecimal-3.1.3` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `builder-3.3.0` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `bundler-2.4.19` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `capybara-3.40.0` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `concurrent-ruby-1.3.8` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `connection_pool-3.0.3` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `crass-1.0.10` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `date-3.3.3` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `diff-lcs-1.6.2` | rubygems.org（Gemfile.lock 锁定） | MIT（双许可：MIT / Artistic-1.0-Perl / GPL-2.0-or-later） | 按原许可证 | 是 |
| `drb-2.1.1` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `erubi-1.13.1` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `factory_bot-6.7.0` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `factory_bot_rails-6.5.1` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `globalid-1.5.0` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `i18n-1.15.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `io-console-0.6.0` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `irb-1.6.2` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `logger-1.7.0` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `loofah-2.25.3` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `mail-2.9.1` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `marcel-1.2.1` | rubygems.org（Gemfile.lock 锁定） | MIT/Apache-2.0 | 按原许可证 | 是 |
| `matrix-0.4.2` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `mini_mime-1.1.5` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `minitest-5.16.3` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `mutex_m-0.1.2` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `net-imap-0.3.4.1` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `net-pop-0.1.2` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `net-protocol-0.2.1` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `net-smtp-0.3.4` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `nio4r-2.8.1` | rubygems.org（Gemfile.lock 锁定） | MIT/BSD-2-Clause | 按原许可证 | 是 |
| `nokogiri-1.19.8` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `public_suffix-7.1.0` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `puma-8.2.1` | rubygems.org（Gemfile.lock 锁定） | BSD-3-Clause | 按原许可证 | 是 |
| `racc-1.8.1` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `rack-3.2.9` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `rack-session-2.1.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `rack-test-2.3.0` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `rackup-2.3.1` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `rails-7.1.5.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `rails-dom-testing-2.3.0` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `rails-html-sanitizer-1.7.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `railties-7.1.5.2` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `rake-13.0.6` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `regexp_parser-2.14.0` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `reline-0.3.2` | rubygems.org（Gemfile.lock 锁定） | Ruby | 按原许可证 | 是 |
| `rspec-core-3.13.7` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `rspec-expectations-3.13.6` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `rspec-mocks-3.13.9` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `rspec-rails-6.1.5` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `rspec-support-3.13.8` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `ruby2_keywords-0.0.5` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `securerandom-0.4.1` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `sqlite3-1.7.3` | rubygems.org（Gemfile.lock 锁定） | BSD-3-Clause | 按原许可证 | 是 |
| `thor-1.5.0` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `timeout-0.6.1` | rubygems.org（Gemfile.lock 锁定） | Ruby / BSD-2-Clause | 按原许可证 | 是 |
| `tzinfo-2.0.6` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `websocket-driver-0.9.2` | rubygems.org（Gemfile.lock 锁定） | Apache-2.0 | 按原许可证 | 是 |
| `websocket-extensions-0.3.0` | rubygems.org（Gemfile.lock 锁定） | Apache-2.0 | 按原许可证 | 是 |
| `xpath-3.2.0` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |
| `zeitwerk-2.8.4` | rubygems.org（Gemfile.lock 锁定） | MIT | 按原许可证 | 是 |

