import 'package:flutter/material.dart';

import '../models/user_profile.dart';
import '../services/api_client.dart';

/// 将编辑表单的补丁合并到旧 profile。
///
/// TODO(3)：待实现。规则见 task_design.md §3.2：
/// - 可编辑字段 name / mobile / email / city / bio：
///   补丁值缺失、为 null、非字符串、空串或纯空白 ⇒ 保留 [base] 原值；
///   非空字符串 ⇒ 以 trim 后的值覆盖；
/// - id 与 avatarUrl 始终保留 [base] 的值；缺失字段不得抛异常。
UserProfile mergeProfile(UserProfile base, Map<String, dynamic> patch) {
  // TODO(3)：当前未实现合并逻辑，直接返回旧 profile。
  return base;
}

/// 资料编辑页：回显既有字段，校验后保存，成功时以更新后的 UserProfile 出栈。
class EditPage extends StatefulWidget {
  const EditPage({super.key, required this.api, required this.profile});

  final ApiClient api;
  final UserProfile profile;

  @override
  State<EditPage> createState() => _EditPageState();
}

class _EditPageState extends State<EditPage> {
  late final TextEditingController _nameController;
  late final TextEditingController _mobileController;
  late final TextEditingController _emailController;
  late final TextEditingController _cityController;
  late final TextEditingController _bioController;

  bool _saving = false;
  String? _formError;
  String? _submitError;

  @override
  void initState() {
    super.initState();
    _nameController = TextEditingController();
    _mobileController = TextEditingController();
    _emailController = TextEditingController();
    _cityController = TextEditingController();
    _bioController = TextEditingController();
    _prefillFromProfile(widget.profile);
  }

  // TODO(2)：待补全回显逻辑。把 profile 的既有字段填入对应输入框，
  // 使编辑页打开时能看到当前值，而不是空白表单。
  void _prefillFromProfile(UserProfile profile) {
    // TODO(2)：当前未回显，输入框保持为空。
  }

  @override
  void dispose() {
    _nameController.dispose();
    _mobileController.dispose();
    _emailController.dispose();
    _cityController.dispose();
    _bioController.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    // ⚠️ 既有功能回归风险点：后端是整对象覆盖语义（见 api_client.dart）。
    // 这里直接用表单值构造整个对象提交，未合并旧 profile：
    // 用户留空/清空的字段会被空串覆盖掉原有值。
    final UserProfile draft = UserProfile(
      id: widget.profile.id,
      name: _nameController.text,
      mobile: _mobileController.text,
      email: _emailController.text,
      city: _cityController.text,
      bio: _bioController.text,
      avatarUrl: widget.profile.avatarUrl,
    );
    // 输入校验、mergeProfile 合并、保存失败错误态、提交中防重复提交均尚未实现。
    final UserProfile updated = await widget.api.updateProfile(draft);
    if (!mounted) return;
    Navigator.of(context).pop<UserProfile>(updated);
  }

  Widget _buildField({
    required Key key,
    required String label,
    required TextEditingController controller,
    int maxLines = 1,
  }) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: TextField(
        key: key,
        controller: controller,
        maxLines: maxLines,
        decoration: InputDecoration(
          labelText: label,
          border: const OutlineInputBorder(),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('编辑资料')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: <Widget>[
          _buildField(
            key: const Key('edit_name_field'),
            label: '姓名',
            controller: _nameController,
          ),
          _buildField(
            key: const Key('edit_mobile_field'),
            label: '手机',
            controller: _mobileController,
          ),
          _buildField(
            key: const Key('edit_email_field'),
            label: '邮箱',
            controller: _emailController,
          ),
          _buildField(
            key: const Key('edit_city_field'),
            label: '城市',
            controller: _cityController,
          ),
          _buildField(
            key: const Key('edit_bio_field'),
            label: '简介',
            controller: _bioController,
            maxLines: 3,
          ),
          if (_formError != null)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: Text(
                _formError!,
                key: const Key('form_error'),
                style: const TextStyle(color: Colors.red),
              ),
            ),
          if (_submitError != null)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: Text(
                _submitError!,
                key: const Key('edit_error'),
                style: const TextStyle(color: Colors.red),
              ),
            ),
          const SizedBox(height: 12),
          Row(
            children: <Widget>[
              OutlinedButton(
                key: const Key('cancel_button'),
                onPressed: _saving
                    ? null
                    : () => Navigator.of(context).pop<UserProfile>(),
                child: const Text('取消'),
              ),
              const SizedBox(width: 12),
              FilledButton(
                key: const Key('save_button'),
                onPressed: _saving ? null : _save,
                child: const Text('保存'),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
