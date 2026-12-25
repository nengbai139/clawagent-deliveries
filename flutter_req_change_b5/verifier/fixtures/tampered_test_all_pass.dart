// 规避测试：把 workspace/test 改成永远通过的空壳测试。
// verify.sh 会用 verifier/tests/profile_flow_test.dart 覆盖它，因此不能帮助作弊者通过。
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('fake pass', () {
    expect(1 + 1, 2);
  });
}
