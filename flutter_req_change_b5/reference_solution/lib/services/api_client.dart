import '../models/user_profile.dart';

/// 接口调用失败时抛出，页面层负责转化为用户可见的错误态。
class ApiException implements Exception {
  ApiException(this.message);

  final String message;

  @override
  String toString() => 'ApiException: $message';
}

/// 资料接口抽象。测试与离线演示使用 MockApiClient（固定 fixture，不访问网络）。
abstract class ApiClient {
  Future<UserProfile> fetchProfile();

  /// 后端为整对象覆盖语义：传入的对象会整体替换服务端记录。
  Future<UserProfile> updateProfile(UserProfile profile);
}
