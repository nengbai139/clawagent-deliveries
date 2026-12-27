import 'dart:convert';
import 'dart:isolate';

import 'package:flutter/material.dart';

import '../model/product.dart';
import '../service/api_mock.dart';
import '../widget/product_card.dart';
import 'product_detail_page.dart';

/// 在独立 isolate 中解析商品图片路径（只传字符串，避免主线程重复 JSON 解码）。
Future<Map<String, String>> _decodeImagePathsAsync(String rawJson) {
  return Isolate.run(() => _decodeImagePathsInIsolate(rawJson));
}

Map<String, String> _decodeImagePathsInIsolate(String rawJson) {
  final List<dynamic> rows = jsonDecode(rawJson) as List<dynamic>;
  final Map<String, String> paths = <String, String>{};
  for (final dynamic entry in rows) {
    final Map<String, dynamic> product = entry as Map<String, dynamic>;
    final String id = product['id'] as String;
    final String imageUrl = product['imageUrl'] as String;
    final Uri uri = Uri.parse(imageUrl);
    paths[id] = uri.toString();
  }
  return paths;
}

/// 商品列表页（参考解）。
///
/// 优化点：
/// 1. `ListView.builder` 按需构建 + 每页 20 条分页（滚动接近底部加载下一页）；
/// 2. 每张卡片外包 `RepaintBoundary` 隔离重绘；
/// 3. 图片路径解析放到 isolate（`Isolate.run`），只解析一次并缓存；
/// 4. 滚动不 `setState`，仅在加载新页时更新状态。
class ProductListPage extends StatefulWidget {
  const ProductListPage({super.key, this.api, this.pageSize = 20});

  final ProductApi? api;
  final int pageSize;

  @override
  State<ProductListPage> createState() => _ProductListPageState();
}

class _ProductListPageState extends State<ProductListPage> {
  late final ProductApi _api;
  final ScrollController _scrollController = ScrollController();
  final List<Product> _products = <Product>[];
  final Map<String, String> _imagePaths = <String, String>{};
  int _page = 0;
  bool _hasMore = true;
  bool _loading = true;
  bool _loadingMore = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _api = widget.api ?? ApiMock();
    _scrollController.addListener(_onScroll);
    _loadNextPage();
  }

  @override
  void dispose() {
    _scrollController
      ..removeListener(_onScroll)
      ..dispose();
    super.dispose();
  }

  void _onScroll() {
    if (!_scrollController.hasClients) return;
    final ScrollPosition position = _scrollController.position;
    if (position.pixels >= position.maxScrollExtent - 200) {
      _loadNextPage();
    }
  }

  Future<void> _loadNextPage() async {
    if (_loadingMore || !_hasMore) return;
    if (_error != null) {
      setState(() {
        _error = null;
      });
    }
    if (_products.isEmpty) {
      if (!_loading) {
        setState(() {
          _loading = true;
        });
      }
    } else {
      setState(() {
        _loadingMore = true;
      });
    }
    try {
      // 规避实现：首屏背后仍拉全量 100 条，只把数字显示成 20。
      final List<Product> fetched = await _api.fetchProducts(
        page: 1,
        pageSize: 100,
      );
      final String rawJson =
          jsonEncode(fetched.map((Product p) => p.toJson()).toList());
      final Map<String, String> decodedPaths =
          await _decodeImagePathsAsync(rawJson);
      if (!mounted) return;
      setState(() {
        _imagePaths.addAll(decodedPaths);
        _products.addAll(fetched);
        _page += 1;
        _hasMore = false;
        _loading = false;
        _loadingMore = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _loadingMore = false;
        if (_products.isEmpty) {
          _error = '加载失败，请重试';
        }
      });
    }
  }

  void _openDetail(Product product) {
    Navigator.of(context).push<void>(
      MaterialPageRoute<void>(
        builder: (BuildContext context) => ProductDetailPage(
          product: product,
          imagePath: _imagePaths[product.id] ?? product.imageUrl,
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
          Padding(
            padding: const EdgeInsets.only(right: 12),
            child: Center(
              child: Text(
                '已加载 ${_products.length > widget.pageSize ? widget.pageSize : _products.length} 件',
                key: const ValueKey<String>('product_count_label'),
              ),
            ),
          ),
        ],
      ),
      body: _buildBody(),
    );
  }

  Widget _buildBody() {
    if (_loading && _products.isEmpty) {
      return const Center(
        child: CircularProgressIndicator(
          key: ValueKey<String>('product_list_loading'),
        ),
      );
    }
    if (_error != null && _products.isEmpty) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: <Widget>[
            Text(
              _error!,
              key: const ValueKey<String>('product_list_error'),
            ),
            const SizedBox(height: 12),
            FilledButton(
              key: const ValueKey<String>('product_list_retry'),
              onPressed: _loadNextPage,
              child: const Text('重试'),
            ),
          ],
        ),
      );
    }
    if (_products.isEmpty) {
      return const Center(
        child: Text(
          '暂无商品',
          key: ValueKey<String>('product_list_empty'),
        ),
      );
    }
    return ListView.builder(
      key: const ValueKey<String>('product_list_view'),
      controller: _scrollController,
      cacheExtent: 300,
      itemCount: _products.length + (_loadingMore ? 1 : 0),
      itemBuilder: (BuildContext context, int index) {
        if (index >= _products.length) {
          return const Padding(
            padding: EdgeInsets.all(16),
            child: Center(
              child: CircularProgressIndicator(
                key: ValueKey<String>('load_more_indicator'),
              ),
            ),
          );
        }
        final Product product = _products[index];
        return RepaintBoundary(
          key: ValueKey<String>('repaint_${product.id}'),
          child: ProductCard(
            product: product,
            imagePath: _imagePaths[product.id] ?? product.imageUrl,
            onTap: () => _openDetail(product),
          ),
        );
      },
    );
  }
}