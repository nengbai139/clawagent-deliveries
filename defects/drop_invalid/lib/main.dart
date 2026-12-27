import 'package:flutter/material.dart';

import 'api/mock_api_client.dart';
import 'pages/session_list_page.dart';

void main() {
  runApp(const TrajectoryApp());
}

class TrajectoryApp extends StatelessWidget {
  const TrajectoryApp({super.key, this.apiClient});

  final MockApiClient? apiClient;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: '用户轨迹跨端采集',
      theme: ThemeData(useMaterial3: true, colorSchemeSeed: Colors.teal),
      home: SessionListPage(apiClient: apiClient ?? MockApiClient()),
    );
  }
}
