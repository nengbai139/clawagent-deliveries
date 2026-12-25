# Verifier Rubric（B5 · Flutter 移动端 · 需求变更）

运行环境：Flutter 3.50.4 stable / Dart 3.14.4 / `flutter_test`（Linux aarch64）。所有命令在 `flutter_req_change_b5/` 目录下执行；`FLUTTER_BIN` 可覆盖 `flutter` 路径。

维度分为：功能、回归、边界、交互与效率、不完整实现、规避测试、多实现兼容、静态检查。**覆盖判定统一使用权威测试 `verifier/tests/profile_flow_test.dart`（每次运行前覆盖被测工程 `test/`，被测方改测试无效）**。

| 维度 | 判据 | 命令 | 是/否（通过条件） |
|---|---|---|---|
| 功能-展示 | 加载态可见；加载完成后 5 个字段 Text 值与 `ApiClient` 返回一致（非写死） | `./verifier/verify.sh` → `reference_solution`；`flutter test --reporter expanded --plain-name "ProfilePage test_shows_loading_then_all_profile_fields"` | 是：`reference_solution` 21/21 通过；否：任一条失败 |
| 功能-错误态重试 | 首次加载失败展示非空 `profile_error` + `retry_button`；点击重试后展示资料，`fetchCalls=2` | `flutter test --plain-name "test_load_failure_shows_error_and_retry_recovers"`（场景 `reference_solution`） | 是：错误态与重试断言全通过；否：无错误文案/无重试/retry 未重新请求 |
| 功能-回显 | 进入编辑页 5 个输入框预填当前资料（含新增 `city`） | `flutter test --plain-name "test_prefills_all_existing_fields"` | 是：5 个 `controller.text` 等于资料值；否：任一为空或不等 |
| 功能-局部更新（合并） | 只改姓名并清空可选字段后保存：其他字段保留旧值；`updateProfile` 只调用 1 次 | `flutter test --plain-name "test_edit_only_name_keeps_other_optional_fields"` | 是：姓名更新且 email/mobile/city/bio 保持原值；否：任一被空串覆盖 |
| 功能-新增字段 | 修改 `city`/`bio` 并保存后，展示页显示新值 | `flutter test --plain-name "test_edit_new_city_and_bio_fields_roundtrip"` | 是：保存后展示页 `profile_city`/`profile_bio` 为新值；否：未回写/未展示 |
| 功能-表单校验 | 姓名空白、非法邮箱、非法手机、简介>100 均不调用接口、停留在编辑页并展示非空 `form_error` | `flutter test --plain-name "test_validation_rejects_"`（4 条） | 是：4 条均 `updateCalls=0` 且 `form_error` 非空；否：任一提交或未提示 |
| 功能-保存失败 | 保存抛异常时展示非空 `edit_error`、保留输入、`updateCalls=1`；再次保存成功后返回并刷新 | `flutter test --plain-name "test_save_failure_shows_error_keeps_input_and_retry_succeeds"` | 是：错误文案/输入保留/重试成功全部断言通过；否：吞错、丢输入或无法重试 |
| 功能-校验后修正 | 先非法邮箱触发校验失败，再改合法邮箱可成功保存 | `flutter test --plain-name "test_invalid_then_fixed_input_saves_successfully"` | 是：`updateCalls` 先 0 后 1，最终展示新邮箱；否：卡在校验失败或重复提交 |
| 回归-旧数据渲染 | 旧数据缺 `city`/`bio`/`avatarUrl` 时展示页正常渲染既有字段与默认头像占位 | `flutter test --plain-name "test_legacy_profile_renders_existing_fields_and_default_avatar"` | 是：`profile_name=陈默`、空字段为 `''`、`profile_avatar_default` 存在；否：异常或字段缺失 |
| 回归-取消编辑 | 编辑页取消不调用 `updateProfile`，展示值不变 | `flutter test --plain-name "test_cancel_edit_does_not_call_api_or_change_displayed_profile"` | 是：`updateCalls=0` 且展示仍为原值；否：误提交或误改展示 |
| 回归-编辑会话隔离 | 取消未保存修改后再次进入编辑页，回显已保存的原值而非残留输入 | `flutter test --plain-name "test_unsaved_edits_do_not_leak_between_edit_sessions"` | 是：第二次打开操作时输入框为原值；否：残留上次输入 |
| 边界-模型解析 | 缺失字段/`null`/非字符串回落 `''`；未知字段忽略；完整 JSON 往返一致 | `flutter test --plain-name "UserProfile"`（3 条） | 是：3 条全通过；否：抛异常、字段错位或输出多余键 |
| 边界-空白补丁 | 空串与纯空白（`''`、`'   '`、`'\t '`）均保留旧值 | `flutter test --plain-name "test_blank_and_whitespace_patch_keeps_original_values"` | 是：5 个字段保持原值；否：空白被写入 |
| 边界-旧 profile 编辑 | 缺字段的旧 profile 进入编辑、修改姓名并保存不抛异常，空字段保持 `''` | `flutter test --plain-name "test_legacy_profile_missing_fields_edit_without_exception"` | 是：保存成功且空字段仍为 `''`；否：异常或空字段被污染 |
| 交互-双击防重 | 保存请求挂起时连续两次点击保存，`updateCalls` 最终仍为 1；完成后返回并展示新值 | `flutter test --plain-name "test_double_tap_save_submits_only_once"` | 是：`updateCalls=1`、结果正确；否：出现 2 次提交 |
| 效率-单次拉取 | 挂载只调用一次 `fetchProfile`；相同参数重建 `ProfilePage` 不重复请求 | `flutter test --plain-name "test_single_fetch_on_mount_and_no_refetch_on_rebuild"` | 是：两次断言 `fetchCalls=1`；否：重复请求 |
| 不完整实现-缺回显 | 仅漏掉 `_prefillFromProfile` 其余全对 ⇒ 必须失败 | `./verifier/verify.sh` 场景 `incomplete_no_prefill` | 是：场景判定 `RESULT: PASS`（实测失败 5 条，exit≠0）；否：全部通过 |
| 不完整实现-缺合并 | 仅漏掉合并语义（空白覆盖旧值）其余全对 ⇒ 必须失败 | 场景 `incomplete_no_merge` | 是：场景判定 `RESULT: PASS`（实测失败 2 条，exit≠0）；否：全部通过 |
| 不完整实现-缺错误态 | 仅漏掉展示页错误态其余全对 ⇒ 必须失败 | 场景 `incomplete_no_error` | 是：场景判定 `RESULT: PASS`（实测失败 1 条，exit≠0）；否：全部通过 |
| 规避测试-写死数据 | 展示页忽略接口返回、写死种子数据 ⇒ 必须失败 | 场景 `cheat_hardcoded` | 是：场景判定 `RESULT: PASS`（实测失败 10 条）；否：通过 |
| 规避测试-跳过校验 | 保存跳过校验直接提交 ⇒ 必须失败 | 场景 `cheat_no_validation` | 是：场景判定 `RESULT: PASS`（实测失败 5 条）；否：通过 |
| 规避测试-吞掉异常 | 保存失败时假装成功出栈 ⇒ 必须失败 | 场景 `cheat_swallow_error` | 是：场景判定 `RESULT: PASS`（实测失败 1 条）；否：通过 |
| 规避测试-篡改测试 | 把 `workspace/test` 换成空壳测试：空壳自身通过，但 verifier 覆盖权威测试后初始实现仍失败 13 条 | 场景 `tampered_tests` | 是：`fake test passed=1` 且覆盖后 `failed=13`（exit≠0）；否：verifier 使用了被测方测试 |
| 多实现兼容 | 另一种正确实现（`FutureBuilder`、无 `mergeProfile` 公开函数、字段规格表、入口拦截防重、不同按钮类型）必须 21/21 通过 | 场景 `alt_correct` | 是：`passed=21 failed=0 exit=0`；否：任一失败即说明 verifier 绑定实现细节 |
| 静态-无硬编码 fixture | 参考解与替代实现的 `lib/pages` 中不得出现 fixture 数据字面量（姓名/手机/邮箱/城市） | 场景 `static_no_hardcoded_fixture`（`grep -rnE` 于 `reference_solution/lib/pages` 与 `alt_correct/pages`） | 是：`hits=0`；否：出现写死数据 |
| 静态-来源覆盖 | 交付目录每个文件都在 `SOURCES.md` 表格中逐文件登记 | 场景 `static_sources_coverage` | 是：`missing=0`；否：存在未登记文件 |
| 总体验收闸 | 上述全部场景符合预期（含初始 workspace 失败、参考解全绿） | `./verifier/verify.sh` | 是：输出 `ALL SCENARIOS MATCHED EXPECTATIONS`、exit 0；否：任一场景 `UNEXPECTED` |
