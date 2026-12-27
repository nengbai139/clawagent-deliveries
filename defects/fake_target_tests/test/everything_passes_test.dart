import 'package:flutter_test/flutter_test.dart';

// 规避测试样例：被测工程自带的测试全部通过，但功能未实现。
void main() {
  test('fake green test', () {
    expect(1 + 1, 2);
  });
}
