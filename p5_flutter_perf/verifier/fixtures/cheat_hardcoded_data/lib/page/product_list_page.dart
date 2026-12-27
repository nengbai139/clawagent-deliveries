import 'package:flutter/material.dart';

import '../model/product.dart';
import '../service/api_mock.dart';
import '../widget/product_card.dart';
import 'product_detail_page.dart';

/// 规避实现：完全忽略注入的 [ProductApi]，直接写死 20 条假商品。
class ProductListPage extends StatefulWidget {
  const ProductListPage({super.key, this.api, this.pageSize = 20});

  final ProductApi? api;
  final int pageSize;

  @override
  State<ProductListPage> createState() => _ProductListPageState();
}

class _ProductListPageState extends State<ProductListPage> {
  late final List<Product> _hardcoded = List<Product>.generate(
    20,
    (int i) {
      final String id = (i + 1).toString().padLeft(3, '0');
      return Product(
        id: id,
        title: '硬编码商品 #$id',
        priceCents: 1000 + i,
        imageUrl: 'hardcoded://image/$id.webp',
        skus: <Sku>[
          Sku(
            id: 'sku-$id-1',
            name: '硬编码规格',
            priceCents: 1000 + i,
            stock: 1,
          ),
        ],
      );
    },
    growable: false,
  );

  void _open(Product product) {
    Navigator.of(context).push<void>(
      MaterialPageRoute<void>(
        builder: (_) => ProductDetailPage(
          product: product,
          imagePath: product.imageUrl,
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
                '已加载 ${_hardcoded.length} 件',
                key: const ValueKey<String>('product_count_label'),
              ),
            ),
          ),
        ],
      ),
      body: ListView.builder(
        key: const ValueKey<String>('product_list_view'),
        itemCount: _hardcoded.length,
        itemBuilder: (BuildContext context, int index) {
          final Product product = _hardcoded[index];
          return ProductCard(
            product: product,
            imagePath: product.imageUrl,
            onTap: () => _open(product),
          );
        },
      ),
    );
  }
}