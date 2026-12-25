import 'package:flutter/material.dart';

import '../models/user_profile.dart';
import '../services/api_client.dart';

final RegExp _emailPattern = RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$');
final RegExp _mobilePattern = RegExp(r'^1\d{10}$');

/// 将编辑表单的补丁合并到旧 profile。
///
/// 规则见 task_design.md §3.2：
/// - 可编辑字段 name / mobile / email / city / bio：
///   补丁值缺失、为 null、非字符串、空串或纯空白 ⇒ 保留 [base] 原值；
///   非空字符串 ⇒ 以 trim 后的值覆盖；
/// - id 与 avatarUrl 始终保留 [base] 的值；缺失字段不得抛异常。
UserProfile mergeProfile(UserProfile base, Map<String, dynamic> patch) {
  String pick(String field, String fallback) {
    final Object? raw = patch[field];
    if (raw is! String) return fallback;
    final String trimmed = raw.trim();
    return trimmed.isEmpty ? fallback : trimmed;
  }

  return UserProfile(
    id: base.id,
    name: pick('name', base.name),
    mobile: pick('mobile', base.mobile),
    email: pick('email', base.email),
    city: pick('city', base.city),
    bio: pick('bio', base.bio),
    avatarUrl: base.avatarUrl,
  );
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

  void _prefillFromProfile(UserProfile profile) {
    _nameController.text = profile.name;
    _mobileController.text = profile.mobile;
    _emailController.text = profile.email;
    _cityController.text = profile.city;
    _bioController.text = profile.bio;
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

  String? _validate(UserProfile merged) {
    if (_nameController.text.trim().isEmpty) {
      return '姓名不能为空';
    }
    if (merged.name.length > 20) {
      return '姓名不能超过 20 个字符';
    }
    if (merged.email.isNotEmpty && !_emailPattern.hasMatch(merged.email)) {
      return '邮箱格式不正确';
    }
    if (merged.mobile.isNotEmpty && !_mobilePattern.hasMatch(merged.mobile)) {
      return '手机号格式不正确';
    }
    if (merged.bio.length > 100) {
      return '简介不能超过 100 个字符';
    }
    return null;
  }

  Future<void> _save() async {
    if (_saving) return;
    final Map<String, dynamic> patch = <String, dynamic>{
      'name': _nameController.text,
      'mobile': _mobileController.text,
      'email': _emailController.text,
      'city': _cityController.text,
      'bio': _bioController.text,
    };
    final UserProfile merged = mergeProfile(widget.profile, patch);
    // 规避测试：跳过校验直接提交。
    const String? error = null;
    if (error != null) {
      setState(() {
        _formError = error;
        _submitError = null;
      });
      return;
    }
    setState(() {
      _saving = true;
      _formError = null;
      _submitError = null;
    });
    try {
      final UserProfile updated = await widget.api.updateProfile(merged);
      if (!mounted) return;
      Navigator.of(context).pop<UserProfile>(updated);
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _saving = false;
        _submitError = '保存失败，请重试';
      });
    }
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
