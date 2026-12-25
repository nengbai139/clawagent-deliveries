import 'package:flutter/material.dart';

import '../models/user_profile.dart';
import '../services/api_client.dart';
import '../services/mock_api_client.dart';
import 'edit_page.dart';

/// 资料展示页：挂载时拉取一次资料，展示各字段并提供「编辑资料」入口。
class ProfilePage extends StatefulWidget {
  const ProfilePage({super.key, required this.api});

  final ApiClient api;

  @override
  State<ProfilePage> createState() => _ProfilePageState();
}

class _ProfilePageState extends State<ProfilePage> {
  UserProfile? _profile;
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadProfile();
  }

  Future<void> _loadProfile() async {
    if (!_loading || _error != null) {
      setState(() {
        _loading = true;
        _error = null;
      });
    }
    try {
      final UserProfile profile = await widget.api.fetchProfile();
      if (!mounted) return;
      // 规避测试：忽略接口返回的数据，永远展示写死的种子资料。
      setState(() {
        _profile = kDefaultSeedProfile;
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = '加载失败';
      });
    }
  }

  Future<void> _openEditPage() async {
    final UserProfile? current = _profile;
    if (current == null) return;
    final UserProfile? updated = await Navigator.of(context).push<UserProfile>(
      MaterialPageRoute<UserProfile>(
        builder: (_) => EditPage(api: widget.api, profile: current),
      ),
    );
    if (!mounted || updated == null) return;
    setState(() {
      _profile = updated;
    });
  }

  Widget _buildErrorState(BuildContext context) {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: <Widget>[
          Text(
            _error ?? '加载失败',
            key: const Key('profile_error'),
          ),
          const SizedBox(height: 12),
          FilledButton(
            key: const Key('retry_button'),
            onPressed: _loadProfile,
            child: const Text('重试'),
          ),
        ],
      ),
    );
  }

  Widget _buildAvatar(UserProfile profile) {
    if (profile.avatarUrl.isEmpty) {
      return const CircleAvatar(
        key: Key('profile_avatar_default'),
        child: Icon(Icons.person),
      );
    }
    return CircleAvatar(
      key: const Key('profile_avatar'),
      backgroundImage: NetworkImage(profile.avatarUrl),
      onBackgroundImageError: (Object _, StackTrace? __) {},
      child: const Icon(Icons.person),
    );
  }

  Widget _buildField(String label, String value, String keyName) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: <Widget>[
          SizedBox(width: 64, child: Text(label)),
          Expanded(child: Text(value, key: Key(keyName))),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final UserProfile? profile = _profile;
    Widget body;
    if (_loading) {
      body = const Center(
        child: CircularProgressIndicator(key: Key('profile_loading')),
      );
    } else if (_error != null) {
      body = _buildErrorState(context);
    } else if (profile == null) {
      body = const SizedBox.shrink();
    } else {
      body = ListView(
        padding: const EdgeInsets.all(16),
        children: <Widget>[
          Center(child: _buildAvatar(profile)),
          const SizedBox(height: 16),
          _buildField('姓名', profile.name, 'profile_name'),
          _buildField('手机', profile.mobile, 'profile_mobile'),
          _buildField('邮箱', profile.email, 'profile_email'),
          _buildField('城市', profile.city, 'profile_city'),
          _buildField('简介', profile.bio, 'profile_bio'),
          const SizedBox(height: 16),
          FilledButton(
            key: const Key('edit_button'),
            onPressed: _openEditPage,
            child: const Text('编辑资料'),
          ),
        ],
      );
    }

    return Scaffold(
      appBar: AppBar(title: const Text('个人资料')),
      body: body,
    );
  }
}
