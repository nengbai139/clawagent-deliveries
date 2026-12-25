/// 用户资料模型。所有字段不可变；字符串字段缺省为空串。
class UserProfile {
  const UserProfile({
    required this.id,
    this.name = '',
    this.mobile = '',
    this.email = '',
    this.city = '',
    this.bio = '',
    this.avatarUrl = '',
  });

  final String id;
  final String name;
  final String mobile;
  final String email;

  /// 第二轮需求新增字段（旧数据里可能缺失）。
  final String city;
  final String bio;

  /// 头像地址；空串表示没有头像，页面展示默认占位头像。
  final String avatarUrl;

  /// 缺失字段、null、非字符串值统一回落为空串；空字符串与缺失字段走同一分支。
  static String _asString(Object? value) => value is String ? value : '';

  factory UserProfile.fromJson(Map<String, dynamic> json) {
    return UserProfile(
      id: _asString(json['id']),
      name: _asString(json['name']),
      mobile: _asString(json['mobile']),
      email: _asString(json['email']),
      city: _asString(json['city']),
      bio: _asString(json['bio']),
      avatarUrl: _asString(json['avatarUrl']),
    );
  }

  Map<String, dynamic> toJson() {
    return <String, dynamic>{
      'id': id,
      'name': name,
      'mobile': mobile,
      'email': email,
      'city': city,
      'bio': bio,
      'avatarUrl': avatarUrl,
    };
  }

  UserProfile copyWith({
    String? name,
    String? mobile,
    String? email,
    String? city,
    String? bio,
    String? avatarUrl,
  }) {
    return UserProfile(
      id: id,
      name: name ?? this.name,
      mobile: mobile ?? this.mobile,
      email: email ?? this.email,
      city: city ?? this.city,
      bio: bio ?? this.bio,
      avatarUrl: avatarUrl ?? this.avatarUrl,
    );
  }
}
