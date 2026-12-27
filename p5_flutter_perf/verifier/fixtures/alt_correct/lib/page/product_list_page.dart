import 'dart:convert';
import 'dart:isolate';

import 'package:flutter/material.dart';

import '../model/product.dart';
import '../service/api_mock.dart';
import '../widget/product_card.dart';
import 'product_detail_page.dart';

Future<Map<String, String>> _resolveAsync(String payloadJson) {
  return Isolate.run(() => _resolvePaths(payloadJson));
}

Map<String, String> _resolvePaths(String payloadJson) {
  final List<dynamic> rows = jsonDecode(payloadJson) as List<dynamic>;
  final Map<String, String> output = <String, String>{};
  for (final dynamic raw in rows) {
    final Map<String, dynamic> row = raw as Map<String, dynamic>;
    output[row['id'] as String] = Uri.parse(row['imageUrl'] as String).toString();
  }
  return output;
}

/// 另一种正确实现：NotificationListener 触发分页 + ListView.builder +
/// 每项 RepaintBoundary + isolate 解析路径。
class ProductListPage extends StatefulWidget {
  const ProductListPage({super.key, this.api, this.pageSize = 20});

  final ProductApi? api;
  final int pageSize;

  @override
  State<ProductListPage> createState() => _ProductListPageState();
}

class _ProductListPageState extends State<ProductListPage> {
  late final ProductApi _api;
  final List<Product> _items = <Product>[];
  final Map<String, String> _paths = <String, String>{};
  int _loadedPage = 0;
  bool _hasNext = true;
  bool _busy = false;
  bool _firstLoading = true;
  String? _failure;

  @override
  void initState() {
    super.initState();
    _api = widget.api ?? ApiMock();
    _fetchNext();
  }

  Future<void> _fetchNext() async {
    if (_busy || !_hasNext) return;
    setState(() {
      _busy = true;
      _failure = null;
      if (_items.isEmpty) _firstLoading = true;
    });
    try {
      final List<Product> batch = await _api.fetchProducts(
        page: _loadedPage + 1,
        pageSize: widget.pageSize,
      );
      final String payload =
          jsonEncode(batch.map((Product item) => item.toJson()).toList());
      final Map<String, String> resolved = await _resolveAsync(payload);
      if (!mounted) return;
      setState(() {
        _paths.addAll(resolved);
        _items.addAll(batch);
        _loadedPage++;
        _hasNext = batch.length == widget.pageSize;
        _busy = false;
        _firstLoading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _firstLoading = false;
        if (_items.isEmpty) _failure = '加载失败，请重试';
      });
    }
  }

  bool _onScroll(ScrollNotification notification) {
    final ScrollMetrics metrics = notification.metrics;
    if (metrics.pixels >= metrics.maxScrollExtent - 240) {
      _fetchNext();
    }
    return false;
  }

  void _open(Product product) {
    Navigator.of(context).push<void>(
      MaterialPageRoute<void>(
        builder: (_) => ProductDetailPage(
          product: product,
          imagePath: _paths[product.id] ?? product.imageUrl,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      key: const ValueKey<String>('product_list_scaffold'),
      appBar: AppBar(
        title: const Text('虚构商品目录'),
        actions: <Widget>[
          Center(
            child: Padding(
              padding: const EdgeInsets.only(right: 12),
              child: Text(
                '已加载 ${_items.length} 件',
                key: const ValueKey<String>('product_count_label'),
              ),
            ),
          ),
        ],
      ),
      body: _content(),
    );
  }

  Widget _content() {
    if (_firstLoading && _items.isEmpty) {
      return const Center(
        child: CircularProgressIndicator(
          key: ValueKey<String>('product_list_loading'),
        ),
      );
    }
    if (_failure != null && _items.isEmpty) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: <Widget>[
            Text(_failure!, key: const ValueKey<String>('product_list_error')),
            const SizedBox(height: 12),
            FilledButton(
              key: const ValueKey<String>('product_list_retry'),
              onPressed: _fetchNext,
              child: const Text('重试'),
            ),
          ],
        ),
      );
    }
    if (_items.isEmpty) {
      return const Center(
        child: Text('暂无商品', key: ValueKey<String>('product_list_empty')),
      );
    }
    return NotificationListener<ScrollNotification>(
      onNotification: _onScroll,
      child: ListView.builder(
        key: const ValueKey<String>('product_list_view'),
        cacheExtent: 400,
        itemCount: _items.length + (_busy ? 1 : 0),
        itemBuilder: (BuildContext context, int index) {
          if (index == _items.length) {
            return const Center(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: CircularProgressIndicator(
                  key: ValueKey<String>('load_more_indicator'),
                ),
              ),
            );
          }
          final Product product = _items[index];
          return RepaintBoundary(
            key: ValueKey<String>('paint_island_${product.id}'),
            child: ProductCard(
              product: product,
              imagePath: _paths[product.id] ?? product.imageUrl,
              onTap: () => _open(product),
            ),
          );
        },
      ),
    );
  }
}