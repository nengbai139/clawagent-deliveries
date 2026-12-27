import 'package:flutter/material.dart';

import '../model/product.dart';

/// 商品详情页（既有功能，回归检查要求保留）。
class ProductDetailPage extends StatelessWidget {
  const ProductDetailPage({
    super.key,
    required this.product,
    this.imagePath,
  });

  final Product product;
  final String? imagePath;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      key: const ValueKey<String>('product_detail_page'),
      appBar: AppBar(
        title: Text(product.title, key: const ValueKey<String>('detail_title')),
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: <Widget>[
          Tooltip(
            key: const ValueKey<String>('detail_image'),
            message: imagePath ?? product.imageUrl,
            child: Container(
              height: 180,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                color: Theme.of(context).colorScheme.secondaryContainer,
                borderRadius: BorderRadius.circular(12),
              ),
              child: const Icon(Icons.image_outlined, size: 64),
            ),
          ),
          const SizedBox(height: 16),
          Text(
            formatPriceCents(product.priceCents),
            key: const ValueKey<String>('detail_price'),
            style: Theme.of(context).textTheme.headlineSmall,
          ),
          const SizedBox(height: 12),
          Text(
            'SKU 规格（${product.skus.length}）',
            key: const ValueKey<String>('detail_sku_count'),
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 8),
          for (final Sku sku in product.skus)
            ListTile(
              key: ValueKey<String>('detail_sku_${sku.id}'),
              dense: true,
              title: Text(sku.name),
              subtitle: Text('库存 ${sku.stock}'),
              trailing: Text(formatPriceCents(sku.priceCents)),
            ),
        ],
      ),
    );
  }
}