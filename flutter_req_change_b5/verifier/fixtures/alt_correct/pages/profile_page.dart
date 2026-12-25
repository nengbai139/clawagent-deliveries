import 'package:flutter/material.dart';

import '../models/user_profile.dart';
import '../services/api_client.dart';
import 'edit_page.dart';

/// 另一种正确实现：用 FutureBuilder + 单个 Future 状态驱动页面，
/// 不依赖参考解的 _loading/_error 布尔字段组织方式；公开行为与 Key 契约一致。
class ProfilePage extends StatefulWidget {
  const ProfilePage({super.key, required this.api});

  final ApiClient api;

  @override
  State<ProfilePage> createState() => _ProfilePageState();
}

class _ProfilePageState extends State<ProfilePage> {
  late Future<UserProfile> _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.fetchProfile();
  }

  void _reload() {
    setState(() {
      _future = widget.api.fetchProfile();
    });
  }

  Future<void> _openEdit(UserProfile current) async {
    final UserProfile? updated = await Navigator.of(context).push<UserProfile>(
      MaterialPageRoute<UserProfile>(
        builder: (_) => EditPage(api: widget.api, profile: current),
      ),
    );
    if (!mounted || updated == null) return;
    setState(() {
      _future = Future<UserProfile>.value(updated);
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('个人资料')),
      body: FutureBuilder<UserProfile>(
        future: _future,
        builder: (BuildContext context, AsyncSnapshot<UserProfile> snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const Center(
              child: CircularProgressIndicator(key: Key('profile_loading')),
            );
          }
          if (snapshot.hasError) {
            return Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: <Widget>[
                  const Text('加载失败', key: Key('profile_error')),
                  const SizedBox(height: 12),
                  ElevatedButton(
                    key: const Key('retry_button'),
                    onPressed: _reload,
                    child: const Text('重试'),
                  ),
                ],
              ),
            );
          }
          final UserProfile p = snapshot.data!;
          return ListView(
            padding: const EdgeInsets.all(16),
            children: <Widget>[
              Center(
                child: p.avatarUrl.isEmpty
                    ? const CircleAvatar(
                        key: Key('profile_avatar_default'),
                        child: Icon(Icons.person),
                      )
                    : CircleAvatar(
                        key: const Key('profile_avatar'),
                        backgroundImage: NetworkImage(p.avatarUrl),
                        onBackgroundImageError: (Object _, StackTrace? __) {},
                        child: const Icon(Icons.person),
                      ),
              ),
              const SizedBox(height: 16),
              _row('姓名', p.name, 'profile_name'),
              _row('手机', p.mobile, 'profile_mobile'),
              _row('邮箱', p.email, 'profile_email'),
              _row('城市', p.city, 'profile_city'),
              _row('简介', p.bio, 'profile_bio'),
              const SizedBox(height: 16),
              ElevatedButton(
                key: const Key('edit_button'),
                onPressed: () => _openEdit(p),
                child: const Text('编辑资料'),
              ),
            ],
          );
        },
      ),
    );
  }

  Widget _row(String label, String value, String keyName) {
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
}
