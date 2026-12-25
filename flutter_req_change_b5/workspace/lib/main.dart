import 'package:flutter/material.dart';

import 'pages/profile_page.dart';
import 'services/mock_api_client.dart';

void main() {
  runApp(const ProfileApp());
}

class ProfileApp extends StatelessWidget {
  const ProfileApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: '个人资料',
      debugShowCheckedModeBanner: false,
      home: ProfilePage(api: MockApiClient()),
    );
  }
}
