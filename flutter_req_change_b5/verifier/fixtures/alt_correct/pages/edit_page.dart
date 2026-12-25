import 'package:flutter/material.dart';

import '../models/user_profile.dart';
import '../services/api_client.dart';

/// 另一种正确实现：
/// - 不提供名为 mergeProfile 的公开函数，合并逻辑内联在私有方法里；
/// - 用字段规格表驱动 5 个输入框与校验；
/// - 用 _inFlight 标志在保存入口拦截重复提交（而非禁用按钮）。
/// 验证 verifier 只依赖公开行为与 Key 契约，不绑定参考解内部实现。
class EditPage extends StatefulWidget {
  const EditPage({super.key, required this.api, required this.profile});

  final ApiClient api;
  final UserProfile profile;

  @override
  State<EditPage> createState() => _EditPageState();
}

class _FieldSpec {
  const _FieldSpec(this.name, this.label, this.keyName, {this.maxLines = 1});

  final String name;
  final String label;
  final String keyName;
  final int maxLines;
}

const List<_FieldSpec> _specs = <_FieldSpec>[
  _FieldSpec('name', '姓名', 'edit_name_field'),
  _FieldSpec('mobile', '手机', 'edit_mobile_field'),
  _FieldSpec('email', '邮箱', 'edit_email_field'),
  _FieldSpec('city', '城市', 'edit_city_field'),
  _FieldSpec('bio', '简介', 'edit_bio_field', maxLines: 3),
];

class _EditPageState extends State<EditPage> {
  final Map<String, TextEditingController> _controllers =
      <String, TextEditingController>{};
  bool _inFlight = false;
  String? _validationMessage;
  String? _failureMessage;

  @override
  void initState() {
    super.initState();
    for (final _FieldSpec spec in _specs) {
      final String initial = switch (spec.name) {
        'name' => widget.profile.name,
        'mobile' => widget.profile.mobile,
        'email' => widget.profile.email,
        'city' => widget.profile.city,
        'bio' => widget.profile.bio,
        _ => '',
      };
      _controllers[spec.name] = TextEditingController(text: initial);
    }
  }

  @override
  void dispose() {
    for (final TextEditingController c in _controllers.values) {
      c.dispose();
    }
    super.dispose();
  }

  UserProfile _buildMerged() {
    String keepOrTrim(String field, String oldValue) {
      final String raw = _controllers[field]!.text;
      final String trimmed = raw.trim();
      return trimmed.isEmpty ? oldValue : trimmed;
    }

    return widget.profile.copyWith(
      name: keepOrTrim('name', widget.profile.name),
      mobile: keepOrTrim('mobile', widget.profile.mobile),
      email: keepOrTrim('email', widget.profile.email),
      city: keepOrTrim('city', widget.profile.city),
      bio: keepOrTrim('bio', widget.profile.bio),
    );
  }

  String? _check(UserProfile merged) {
    if (_controllers['name']!.text.trim().isEmpty) {
      return '请填写姓名';
    }
    if (merged.name.length > 20) {
      return '姓名过长';
    }
    final String email = merged.email;
    if (email.isNotEmpty && !RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(email)) {
      return '邮箱不合法';
    }
    final String mobile = merged.mobile;
    if (mobile.isNotEmpty && !RegExp(r'^1\d{10}$').hasMatch(mobile)) {
      return '手机号不合法';
    }
    if (merged.bio.length > 100) {
      return '简介过长';
    }
    return null;
  }

  Future<void> _handleSave() async {
    if (_inFlight) return;
    final UserProfile merged = _buildMerged();
    final String? invalid = _check(merged);
    if (invalid != null) {
      setState(() {
        _validationMessage = invalid;
        _failureMessage = null;
      });
      return;
    }
    setState(() {
      _inFlight = true;
      _validationMessage = null;
      _failureMessage = null;
    });
    try {
      final UserProfile saved = await widget.api.updateProfile(merged);
      if (!mounted) return;
      Navigator.of(context).pop<UserProfile>(saved);
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _inFlight = false;
        _failureMessage = '保存失败';
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('编辑资料')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: <Widget>[
          for (final _FieldSpec spec in _specs)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: TextField(
                key: Key(spec.keyName),
                controller: _controllers[spec.name],
                maxLines: spec.maxLines,
                decoration: InputDecoration(
                  labelText: spec.label,
                  border: const OutlineInputBorder(),
                ),
              ),
            ),
          if (_validationMessage != null)
            Text(_validationMessage!, key: const Key('form_error')),
          if (_failureMessage != null)
            Text(_failureMessage!, key: const Key('edit_error')),
          const SizedBox(height: 12),
          Row(
            children: <Widget>[
              OutlinedButton(
                key: const Key('cancel_button'),
                onPressed: _inFlight
                    ? null
                    : () => Navigator.of(context).pop<UserProfile>(),
                child: const Text('取消'),
              ),
              const SizedBox(width: 12),
              ElevatedButton(
                key: const Key('save_button'),
                onPressed: _handleSave,
                child: const Text('保存'),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
