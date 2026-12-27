/// 虚构商品数据模型（全部测试数据由固定种子生成，不含真实商品/价格/库存）。
class Sku {
  const Sku({
    required this.id,
    required this.name,
    required this.priceCents,
    required this.stock,
  });

  final String id;
  final String name;
  final int priceCents;
  final int stock;

  factory Sku.fromJson(Map<String, dynamic> json) {
    final Object? rawPrice = json['priceCents'];
    final Object? rawStock = json['stock'];
    return Sku(
      id: (json['id'] ?? '').toString(),
      name: (json['name'] ?? '').toString(),
      priceCents: rawPrice is int ? rawPrice : int.tryParse('$rawPrice') ?? 0,
      stock: rawStock is int ? rawStock : int.tryParse('$rawStock') ?? 0,
    );
  }

  Map<String, dynamic> toJson() => <String, dynamic>{
        'id': id,
        'name': name,
        'priceCents': priceCents,
        'stock': stock,
      };
}

class Product {
  const Product({
    required this.id,
    required this.title,
    required this.priceCents,
    required this.imageUrl,
    required this.skus,
  });

  final String id;
  final String title;
  final int priceCents;
  final String imageUrl;
  final List<Sku> skus;

  factory Product.fromJson(Map<String, dynamic> json) {
    final Object? rawPrice = json['priceCents'];
    final Object? rawSkus = json['skus'];
    final List<Sku> skus = <Sku>[];
    if (rawSkus is List) {
      for (final Object? entry in rawSkus) {
        if (entry is Map) {
          skus.add(Sku.fromJson(Map<String, dynamic>.from(entry)));
        }
      }
    }
    return Product(
      id: (json['id'] ?? '').toString(),
      title: (json['title'] ?? '').toString(),
      priceCents: rawPrice is int ? rawPrice : int.tryParse('$rawPrice') ?? 0,
      imageUrl: (json['imageUrl'] ?? '').toString(),
      skus: skus,
    );
  }

  Map<String, dynamic> toJson() => <String, dynamic>{
        'id': id,
        'title': title,
        'priceCents': priceCents,
        'imageUrl': imageUrl,
        'skus': skus.map((Sku sku) => sku.toJson()).toList(growable: false),
      };

  Product copyWith({
    String? id,
    String? title,
    int? priceCents,
    String? imageUrl,
    List<Sku>? skus,
  }) {
    return Product(
      id: id ?? this.id,
      title: title ?? this.title,
      priceCents: priceCents ?? this.priceCents,
      imageUrl: imageUrl ?? this.imageUrl,
      skus: skus ?? this.skus,
    );
  }
}

/// 价格展示口径：分 -> 两位小数的元（¥0.00 / ¥19.99）。
String formatPriceCents(int priceCents) {
  final int safe = priceCents < 0 ? 0 : priceCents;
  final int yuan = safe ~/ 100;
  final int cents = safe % 100;
  return '¥$yuan.${cents.toString().padLeft(2, '0')}';
}