/// 本地目录缓存的数据结构迁移（v1 -> v2，可回滚）。
///
/// v1（旧版）：`id / title / priceYuan / thumb`；
/// v2（当前）：`schemaVersion=2 / id / title / priceCents / imageUrl / skus`。
class CatalogCache {
  CatalogCache._();

  static const int currentSchemaVersion = 2;

  /// 迁移 v1 数据到 v2；对缺字段的行抛 [FormatException]。
  static List<Map<String, dynamic>> migrateUp(
    List<Map<String, dynamic>> rows,
  ) {
    return rows.map((Map<String, dynamic> row) {
      final Object? id = row['id'];
      final Object? title = row['title'];
      final Object? priceYuan = row['priceYuan'];
      final Object? thumb = row['thumb'];
      if (id is! String || id.isEmpty) {
        throw const FormatException('v1 row missing string id');
      }
      if (title is! String) {
        throw const FormatException('v1 row missing string title');
      }
      if (priceYuan is! num) {
        throw const FormatException('v1 row missing numeric priceYuan');
      }
      if (thumb is! String || thumb.isEmpty) {
        throw const FormatException('v1 row missing string thumb');
      }
      final int priceCents = (priceYuan * 100).round();
      return <String, dynamic>{
        'schemaVersion': currentSchemaVersion,
        'id': id,
        'title': title,
        'priceCents': priceCents,
        'imageUrl': 'mock://images/20211/$thumb',
        'skus': <Map<String, dynamic>>[],
      };
    }).toList(growable: false);
  }

  /// 回滚 v2 数据到 v1；对缺字段/版本不符的行抛 [FormatException]。
  static List<Map<String, dynamic>> migrateDown(
    List<Map<String, dynamic>> rows,
  ) {
    return rows.map((Map<String, dynamic> row) {
      final Object? version = row['schemaVersion'];
      if (version != currentSchemaVersion) {
        throw const FormatException('v2 row schemaVersion mismatch');
      }
      final Object? id = row['id'];
      final Object? title = row['title'];
      final Object? priceCents = row['priceCents'];
      final Object? imageUrl = row['imageUrl'];
      if (id is! String || id.isEmpty) {
        throw const FormatException('v2 row missing string id');
      }
      if (title is! String) {
        throw const FormatException('v2 row missing string title');
      }
      if (priceCents is! int) {
        throw const FormatException('v2 row missing integer priceCents');
      }
      if (imageUrl is! String || !imageUrl.contains('/')) {
        throw const FormatException('v2 row missing imageUrl');
      }
      final List<String> segments = Uri.parse(imageUrl).pathSegments;
      return <String, dynamic>{
        'id': id,
        'title': title,
        'priceYuan': priceCents / 100.0,
        'thumb': segments.isEmpty ? imageUrl.split('/').last : segments.last,
      };
    }).toList(growable: false);
  }
}