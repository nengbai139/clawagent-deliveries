import 'dart:convert';

import 'package:flutter/material.dart';

import '../model/product.dart';
import '../service/api_mock.dart';
import '../widget/product_card.dart';
import 'product_detail_page.dart';

/// 商品列表页（workspace 故障基线）。
///
/// 已知性能问题（待优化点，不改变公开行为）：
/// 1. 首次加载一次性请求全部 100 条（api_mock 内部 10 个分片严格串行 ⇒ 10×120ms）；
/// 2. [ListView] 用 `children:` 一次性构建全部 100 张卡片；
/// 3. `build` 中同步 `jsonDecode/jsonEncode` 解析每条商品的图片路径；
/// 4. 滚动通知里 `setState` 触发整棵树重建，重复解码全部 100 条。
class ProductListPage extends StatefulWidget {
  const ProductListPage({super.key, this.api, this.pageSize = 20});

  final ProductApi? api;
  final int pageSize;

  @override
  State<ProductListPage> createState() => _ProductListPageState();
}

class _ProductListPageState extends State<ProductListPage> {
  late final ProductApi _api;
  final List<Product> _products = <Product>[];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _api = widget.api ?? ApiMock();
    _loadAll();
  }

  Future<void> _loadAll() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      // 故障点 1：一次性拉全量 100 条，忽略分页参数（串行请求）。
      final List<Product> fetched =
          await _api.fetchProducts(page: 1, pageSize: 100);
      if (!mounted) return;
      setState(() {
        _products
          ..clear()
          ..addAll(fetched);
        _loading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _error = '加载失败，请重试';
        _loading = false;
      });
    }
  }

  /// 故障点 3：每次 build 对每条商品重复 JSON 编解码来解出图片路径。
  String _decodeImagePath(Product product) {
    final Map<String, dynamic> decoded =
        jsonDecode(jsonEncode(product.toJson())) as Map<String, dynamic>;
    final List<dynamic> skus = decoded['skus'] as List<dynamic>;
    final List<String> variants = <String>[];
    for (final dynamic entry in skus) {
      // 故障点 3：每个 SKU 的 3 个图片变体都在 build 里重新 JSON 编解码。
      for (int variant = 0; variant < 3; variant++) {
        final Map<String, dynamic> sku = jsonDecode(jsonEncode(entry))
            as Map<String, dynamic>;
        final String label =
            '${decoded['id']}/${sku['id']}/${sku['priceCents']}/$variant';
        variants.add(jsonDecode(jsonEncode(label)) as String);
      }
    }
    variants.sort();
    if (variants.isEmpty) {
      return decoded['imageUrl'] as String;
    }
    return decoded['imageUrl'] as String;
  }

  void _openDetail(Product product) {
    final String imagePath = _decodeImagePath(product);
    Navigator.of(context).push<void>(
      MaterialPageRoute<void>(
        builder: (BuildContext context) =>
            ProductDetailPage(product: product, imagePath: imagePath),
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
                '已加载 ${_products.length} 件',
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
    if (_loading) {
      return const Center(
        child: CircularProgressIndicator(
          key: ValueKey<String>('product_list_loading'),
        ),
      );
    }
    if (_error != null) {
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
              onPressed: _loadAll,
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
    return NotificationListener<ScrollNotification>(
      onNotification: (ScrollNotification notification) {
        // 故障点 4：每一帧滚动都 setState，整棵树连同全部 100 张卡片重建。
        if (notification is ScrollUpdateNotification) {
          setState(() {});
        }
        return false;
      },
      child: ListView(
        key: const ValueKey<String>('product_list_view'),
        children: <Widget>[
          // 故障点 2：children: 一次性构建全部 100 张卡片。
          for (final Product product in _products)
            ProductCard(
              product: product,
              imagePath: _decodeImagePath(product),
              onTap: () => _openDetail(product),
            ),
        ],
      ),
    );
  }
}