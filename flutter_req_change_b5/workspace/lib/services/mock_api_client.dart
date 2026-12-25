import 'dart:async';

import '../models/user_profile.dart';
import 'api_client.dart';

/// 默认种子数据（全部为虚构数据）。
const UserProfile kDefaultSeedProfile = UserProfile(
  id: 'u-1001',
  name: '林晓',
  mobile: '13800138000',
  email: 'lin.xiao@example.com',
  city: '杭州',
  bio: '产品设计师',
  avatarUrl: '',
);

/// 离线接口桩：返回固定 fixture，不发起真实网络请求。
///
/// 测试可注入 [failNextFetch] / [failNextUpdate] 制造失败，或用
/// [fetchGate] / [updateGate] 挂起请求以验证加载态与防重复提交。
class MockApiClient implements ApiClient {
  MockApiClient({UserProfile? initialProfile})
      : profile = initialProfile ?? kDefaultSeedProfile;

  UserProfile profile;

  bool failNextFetch = false;
  bool failNextUpdate = false;

  int fetchCalls = 0;
  int updateCalls = 0;
  final List<UserProfile> updateHistory = <UserProfile>[];

  Completer<void>? fetchGate;
  Completer<void>? updateGate;

  @override
  Future<UserProfile> fetchProfile() async {
    fetchCalls++;
    final Completer<void>? gate = fetchGate;
    if (gate != null) {
      await gate.future;
    }
    if (failNextFetch) {
      failNextFetch = false;
      throw ApiException('网络异常');
    }
    return profile;
  }

  @override
  Future<UserProfile> updateProfile(UserProfile next) async {
    updateCalls++;
    final Completer<void>? gate = updateGate;
    if (gate != null) {
      await gate.future;
    }
    if (failNextUpdate) {
      failNextUpdate = false;
      throw ApiException('网络异常');
    }
    profile = next;
    updateHistory.add(next);
    return next;
  }
}
