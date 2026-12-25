import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:flutter_req_change_b5/models/user_profile.dart';
import 'package:flutter_req_change_b5/pages/profile_page.dart';
import 'package:flutter_req_change_b5/services/mock_api_client.dart';

const UserProfile testProfile = UserProfile(
  id: 'u-2001',
  name: '苏晚',
  mobile: '13912345678',
  email: 'su.wan@example.com',
  city: '成都',
  bio: '独立开发者',
  avatarUrl: '',
);

UserProfile legacyProfile() => UserProfile.fromJson(<String, dynamic>{
      'id': 'u-legacy-1',
      'name': '陈默',
    });

Future<MockApiClient> pumpProfile(
  WidgetTester tester, {
  UserProfile? profile,
  MockApiClient? api,
}) async {
  final MockApiClient client =
      api ?? MockApiClient(initialProfile: profile ?? testProfile);
  await tester.pumpWidget(MaterialApp(home: ProfilePage(api: client)));
  await tester.pumpAndSettle();
  return client;
}

String displayValue(WidgetTester tester, String key) {
  final Text text = tester.widget<Text>(find.byKey(Key(key)));
  return text.data ?? '';
}

String fieldValue(WidgetTester tester, String key) {
  final EditableText editable = tester.widget<EditableText>(
    find.descendant(
      of: find.byKey(Key(key)),
      matching: find.byType(EditableText),
    ),
  );
  return editable.controller.text;
}

Future<void> enterField(WidgetTester tester, String key, String text) async {
  final Finder finder = find.byKey(Key(key));
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  await tester.enterText(finder, text);
  await tester.pump();
}

Future<void> openEdit(WidgetTester tester) async {
  await tester.tap(find.byKey(const Key('edit_button')));
  await tester.pumpAndSettle();
  expect(find.byKey(const Key('edit_name_field')), findsOneWidget);
}

Future<void> tapSave(WidgetTester tester) async {
  final Finder save = find.byKey(const Key('save_button'));
  await tester.ensureVisible(save);
  await tester.pumpAndSettle();
  await tester.tap(save);
  await tester.pumpAndSettle();
}

Future<void> tapCancel(WidgetTester tester) async {
  final Finder cancel = find.byKey(const Key('cancel_button'));
  await tester.ensureVisible(cancel);
  await tester.pumpAndSettle();
  await tester.tap(cancel);
  await tester.pumpAndSettle();
}

void main() {
  group('UserProfile', () {
    test('test_from_json_full_roundtrip', () {
      final UserProfile decoded =
          UserProfile.fromJson(testProfile.toJson());
      expect(decoded.id, 'u-2001');
      expect(decoded.name, '苏晚');
      expect(decoded.mobile, '13912345678');
      expect(decoded.email, 'su.wan@example.com');
      expect(decoded.city, '成都');
      expect(decoded.bio, '独立开发者');
      expect(decoded.avatarUrl, '');
      expect(decoded.toJson(), testProfile.toJson());
    });

    test('test_from_json_missing_and_null_fields_fallback_to_empty_string',
        () {
      final UserProfile missing =
          UserProfile.fromJson(<String, dynamic>{'id': 'legacy-1', 'name': '陈默'});
      expect(missing.mobile, '');
      expect(missing.email, '');
      expect(missing.city, '');
      expect(missing.bio, '');
      expect(missing.avatarUrl, '');

      final UserProfile nulls = UserProfile.fromJson(<String, dynamic>{
        'id': 'legacy-2',
        'name': null,
        'mobile': null,
        'email': null,
        'city': null,
        'bio': null,
        'avatarUrl': null,
      });
      expect(nulls.name, '');
      expect(nulls.mobile, '');
      expect(nulls.email, '');
      expect(nulls.city, '');
      expect(nulls.bio, '');
      expect(nulls.avatarUrl, '');
    });

    test('test_from_json_ignores_unknown_fields_and_non_string_values', () {
      final UserProfile parsed = UserProfile.fromJson(<String, dynamic>{
        'id': 'x-1',
        'name': 123,
        'mobile': true,
        'email': <String>['a'],
        'city': null,
        'bio': ' 保留 ',
        'extra': 'ignored',
      });
      expect(parsed.id, 'x-1');
      expect(parsed.name, '');
      expect(parsed.mobile, '');
      expect(parsed.email, '');
      expect(parsed.city, '');
      expect(parsed.bio, ' 保留 ');
      expect(parsed.toJson().containsKey('extra'), isFalse);
      expect(parsed.toJson().keys.length, 7);
    });
  });

  group('ProfilePage', () {
    testWidgets('test_shows_loading_then_all_profile_fields',
        (WidgetTester tester) async {
      final MockApiClient api = MockApiClient(initialProfile: testProfile);
      final Completer<void> gate = Completer<void>();
      api.fetchGate = gate;

      await tester.pumpWidget(MaterialApp(home: ProfilePage(api: api)));
      await tester.pump();

      expect(find.byKey(const Key('profile_loading')), findsOneWidget);
      expect(find.byKey(const Key('profile_name')), findsNothing);

      gate.complete();
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('profile_loading')), findsNothing);
      expect(displayValue(tester, 'profile_name'), '苏晚');
      expect(displayValue(tester, 'profile_mobile'), '13912345678');
      expect(displayValue(tester, 'profile_email'), 'su.wan@example.com');
      expect(displayValue(tester, 'profile_city'), '成都');
      expect(displayValue(tester, 'profile_bio'), '独立开发者');
      expect(api.fetchCalls, 1);
    });

    testWidgets('test_load_failure_shows_error_and_retry_recovers',
        (WidgetTester tester) async {
      final MockApiClient api = MockApiClient(initialProfile: testProfile)
        ..failNextFetch = true;
      await pumpProfile(tester, api: api);

      expect(find.byKey(const Key('profile_error')), findsOneWidget);
      expect(displayValue(tester, 'profile_error').isNotEmpty, isTrue);
      expect(find.byKey(const Key('retry_button')), findsOneWidget);
      expect(find.byKey(const Key('profile_name')), findsNothing);
      expect(api.fetchCalls, 1);

      await tester.tap(find.byKey(const Key('retry_button')));
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('profile_error')), findsNothing);
      expect(displayValue(tester, 'profile_name'), '苏晚');
      expect(api.fetchCalls, 2);
    });

    testWidgets('test_single_fetch_on_mount_and_no_refetch_on_rebuild',
        (WidgetTester tester) async {
      final MockApiClient api = await pumpProfile(tester);
      expect(api.fetchCalls, 1);

      await tester.pumpWidget(MaterialApp(home: ProfilePage(api: api)));
      await tester.pumpAndSettle();

      expect(api.fetchCalls, 1);
      expect(displayValue(tester, 'profile_name'), '苏晚');
    });
  });

  group('EditPage', () {
    testWidgets('test_prefills_all_existing_fields',
        (WidgetTester tester) async {
      await pumpProfile(tester);
      await openEdit(tester);

      expect(fieldValue(tester, 'edit_name_field'), '苏晚');
      expect(fieldValue(tester, 'edit_mobile_field'), '13912345678');
      expect(fieldValue(tester, 'edit_email_field'), 'su.wan@example.com');
      expect(fieldValue(tester, 'edit_city_field'), '成都');
      expect(fieldValue(tester, 'edit_bio_field'), '独立开发者');
    });

    testWidgets('test_edit_only_name_keeps_other_optional_fields',
        (WidgetTester tester) async {
      final MockApiClient api = await pumpProfile(tester);
      await openEdit(tester);

      await enterField(tester, 'edit_name_field', '苏晚晚');
      await enterField(tester, 'edit_email_field', '');
      await enterField(tester, 'edit_bio_field', '');
      await tapSave(tester);

      expect(api.updateCalls, 1);
      expect(find.byKey(const Key('edit_name_field')), findsNothing);
      expect(api.profile.name, '苏晚晚');
      expect(api.profile.mobile, '13912345678');
      expect(api.profile.email, 'su.wan@example.com');
      expect(api.profile.city, '成都');
      expect(api.profile.bio, '独立开发者');
      expect(api.updateHistory.last.email, 'su.wan@example.com');
      expect(displayValue(tester, 'profile_name'), '苏晚晚');
      expect(displayValue(tester, 'profile_email'), 'su.wan@example.com');
    });

    testWidgets('test_edit_new_city_and_bio_fields_roundtrip',
        (WidgetTester tester) async {
      final MockApiClient api = await pumpProfile(tester);
      await openEdit(tester);

      await enterField(tester, 'edit_name_field', '苏晚晚');
      await enterField(tester, 'edit_city_field', '上海');
      await enterField(tester, 'edit_bio_field', 'Flutter 工程师');
      await tapSave(tester);

      expect(api.updateCalls, 1);
      expect(find.byKey(const Key('edit_name_field')), findsNothing);
      expect(api.profile.city, '上海');
      expect(api.profile.bio, 'Flutter 工程师');
      expect(displayValue(tester, 'profile_name'), '苏晚晚');
      expect(displayValue(tester, 'profile_city'), '上海');
      expect(displayValue(tester, 'profile_bio'), 'Flutter 工程师');
    });

    testWidgets('test_blank_and_whitespace_patch_keeps_original_values',
        (WidgetTester tester) async {
      final MockApiClient api = await pumpProfile(tester);
      await openEdit(tester);

      await enterField(tester, 'edit_mobile_field', '');
      await enterField(tester, 'edit_email_field', '   ');
      await enterField(tester, 'edit_city_field', '');
      await enterField(tester, 'edit_bio_field', ' \t ');
      await tapSave(tester);

      expect(api.updateCalls, 1);
      expect(api.profile.name, '苏晚');
      expect(api.profile.mobile, '13912345678');
      expect(api.profile.email, 'su.wan@example.com');
      expect(api.profile.city, '成都');
      expect(api.profile.bio, '独立开发者');
      expect(displayValue(tester, 'profile_city'), '成都');
    });

    testWidgets('test_legacy_profile_missing_fields_edit_without_exception',
        (WidgetTester tester) async {
      final MockApiClient api =
          await pumpProfile(tester, profile: legacyProfile());
      await openEdit(tester);

      expect(fieldValue(tester, 'edit_name_field'), '陈默');
      expect(fieldValue(tester, 'edit_mobile_field'), '');
      expect(fieldValue(tester, 'edit_email_field'), '');
      expect(fieldValue(tester, 'edit_city_field'), '');
      expect(fieldValue(tester, 'edit_bio_field'), '');

      await enterField(tester, 'edit_name_field', '陈默然');
      await tapSave(tester);

      expect(api.updateCalls, 1);
      expect(api.profile.name, '陈默然');
      expect(api.profile.mobile, '');
      expect(api.profile.email, '');
      expect(api.profile.city, '');
      expect(api.profile.bio, '');
      expect(displayValue(tester, 'profile_name'), '陈默然');
    });

    testWidgets('test_validation_rejects_empty_name',
        (WidgetTester tester) async {
      final MockApiClient api = await pumpProfile(tester);
      await openEdit(tester);

      await enterField(tester, 'edit_name_field', '   ');
      await tapSave(tester);

      expect(api.updateCalls, 0);
      expect(find.byKey(const Key('edit_name_field')), findsOneWidget);
      expect(find.byKey(const Key('form_error')), findsOneWidget);
      expect(displayValue(tester, 'form_error').isNotEmpty, isTrue);
      expect(api.profile.name, '苏晚');
    });

    testWidgets('test_validation_rejects_invalid_email',
        (WidgetTester tester) async {
      final MockApiClient api = await pumpProfile(tester);
      await openEdit(tester);

      await enterField(tester, 'edit_email_field', 'not-an-email');
      await tapSave(tester);

      expect(api.updateCalls, 0);
      expect(find.byKey(const Key('edit_name_field')), findsOneWidget);
      expect(find.byKey(const Key('form_error')), findsOneWidget);
      expect(displayValue(tester, 'form_error').isNotEmpty, isTrue);
      expect(api.profile.email, 'su.wan@example.com');
    });

    testWidgets('test_validation_rejects_invalid_mobile',
        (WidgetTester tester) async {
      final MockApiClient api = await pumpProfile(tester);
      await openEdit(tester);

      await enterField(tester, 'edit_mobile_field', '12345');
      await tapSave(tester);

      expect(api.updateCalls, 0);
      expect(find.byKey(const Key('edit_name_field')), findsOneWidget);
      expect(find.byKey(const Key('form_error')), findsOneWidget);
      expect(displayValue(tester, 'form_error').isNotEmpty, isTrue);
      expect(api.profile.mobile, '13912345678');
    });

    testWidgets('test_validation_rejects_overlong_bio',
        (WidgetTester tester) async {
      final MockApiClient api = await pumpProfile(tester);
      await openEdit(tester);

      await enterField(tester, 'edit_bio_field', 'a' * 101);
      await tapSave(tester);

      expect(api.updateCalls, 0);
      expect(find.byKey(const Key('edit_name_field')), findsOneWidget);
      expect(find.byKey(const Key('form_error')), findsOneWidget);
      expect(displayValue(tester, 'form_error').isNotEmpty, isTrue);
      expect(api.profile.bio, '独立开发者');
    });

    testWidgets('test_save_failure_shows_error_keeps_input_and_retry_succeeds',
        (WidgetTester tester) async {
      final MockApiClient api = MockApiClient(initialProfile: testProfile)
        ..failNextUpdate = true;
      await pumpProfile(tester, api: api);
      await openEdit(tester);

      await enterField(tester, 'edit_name_field', '苏晚晚');
      await tapSave(tester);

      expect(api.updateCalls, 1);
      expect(find.byKey(const Key('edit_error')), findsOneWidget);
      expect(displayValue(tester, 'edit_error').isNotEmpty, isTrue);
      expect(find.byKey(const Key('edit_name_field')), findsOneWidget);
      expect(fieldValue(tester, 'edit_name_field'), '苏晚晚');
      expect(api.profile.name, '苏晚');

      await tapSave(tester);

      expect(api.updateCalls, 2);
      expect(find.byKey(const Key('edit_name_field')), findsNothing);
      expect(api.profile.name, '苏晚晚');
      expect(displayValue(tester, 'profile_name'), '苏晚晚');
    });

    testWidgets('test_invalid_then_fixed_input_saves_successfully',
        (WidgetTester tester) async {
      final MockApiClient api = await pumpProfile(tester);
      await openEdit(tester);

      await enterField(tester, 'edit_email_field', 'bad-email');
      await tapSave(tester);

      expect(api.updateCalls, 0);
      expect(find.byKey(const Key('form_error')), findsOneWidget);

      await enterField(tester, 'edit_email_field', 'new@example.com');
      await tapSave(tester);

      expect(api.updateCalls, 1);
      expect(find.byKey(const Key('edit_name_field')), findsNothing);
      expect(api.profile.email, 'new@example.com');
      expect(displayValue(tester, 'profile_email'), 'new@example.com');
    });
  });

  group('Regression', () {
    testWidgets('test_legacy_profile_renders_existing_fields_and_default_avatar',
        (WidgetTester tester) async {
      await pumpProfile(tester, profile: legacyProfile());

      expect(displayValue(tester, 'profile_name'), '陈默');
      expect(find.byKey(const Key('profile_mobile')), findsOneWidget);
      expect(displayValue(tester, 'profile_mobile'), '');
      expect(displayValue(tester, 'profile_city'), '');
      expect(find.byKey(const Key('profile_avatar_default')), findsOneWidget);
      expect(find.byKey(const Key('edit_button')), findsOneWidget);
    });

    testWidgets('test_cancel_edit_does_not_call_api_or_change_displayed_profile',
        (WidgetTester tester) async {
      final MockApiClient api = await pumpProfile(tester);
      await openEdit(tester);

      await enterField(tester, 'edit_name_field', '临时修改');
      await tapCancel(tester);

      expect(api.updateCalls, 0);
      expect(api.profile.name, '苏晚');
      expect(find.byKey(const Key('edit_name_field')), findsNothing);
      expect(displayValue(tester, 'profile_name'), '苏晚');
    });

    testWidgets('test_unsaved_edits_do_not_leak_between_edit_sessions',
        (WidgetTester tester) async {
      await pumpProfile(tester);

      await openEdit(tester);
      await enterField(tester, 'edit_name_field', '临时修改');
      await tapCancel(tester);

      await openEdit(tester);
      expect(fieldValue(tester, 'edit_name_field'), '苏晚');
      expect(fieldValue(tester, 'edit_email_field'), 'su.wan@example.com');
    });
  });

  group('Interaction', () {
    testWidgets('test_double_tap_save_submits_only_once',
        (WidgetTester tester) async {
      final MockApiClient api = MockApiClient(initialProfile: testProfile);
      final Completer<void> gate = Completer<void>();
      api.updateGate = gate;
      await pumpProfile(tester, api: api);
      await openEdit(tester);

      await enterField(tester, 'edit_name_field', '苏晚晚');
      final Finder save = find.byKey(const Key('save_button'));
      await tester.ensureVisible(save);
      await tester.pump();

      await tester.tap(save);
      await tester.pump();
      await tester.tap(save, warnIfMissed: false);
      await tester.pump();

      expect(api.updateCalls, 1);
      expect(find.byKey(const Key('edit_name_field')), findsOneWidget);

      gate.complete();
      await tester.pumpAndSettle();

      expect(api.updateCalls, 1);
      expect(api.profile.name, '苏晚晚');
      expect(displayValue(tester, 'profile_name'), '苏晚晚');
    });
  });
}
