import 'package:flutter/material.dart';

import 'page/product_list_page.dart';

void main() {
  runApp(const P5PerfApp());
}

class P5PerfApp extends StatelessWidget {
  const P5PerfApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: '虚构商品目录',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(useMaterial3: true),
      home: const ProductListPage(),
    );
  }
}