// Prompt 22: مفاتيح API: العقد (الطلبات والقراءة)، كل رمز خطأ، المدخل من
// «كلمة المرور والأمان»، القائمة والحالات، الإنشاء مع نافذة المفتاح مرة وحدة
// (ما بتتسكّر إلا بـ «فهمت»، والمفتاح ما بيضل بأي حالة بعدها)، الإلغاء بتأكيد،
// إعادة التسمية، الاستخدام. ولا خادم حقيقي؛ المفتاح وهمي وما بينطبع.

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/app_button.dart';
import 'package:trading_app/features/api_keys/data/api_keys_repository.dart';
import 'package:trading_app/features/api_keys/models/api_key_models.dart';
import 'package:trading_app/features/api_keys/view_models/api_keys_view_models.dart';
import 'package:trading_app/features/api_keys/views/api_key_usage_screen.dart';
import 'package:trading_app/features/api_keys/views/api_keys_screen.dart';
import 'package:trading_app/features/api_keys/widgets/api_key_sheets.dart';
import 'package:trading_app/features/api_keys/widgets/api_key_text.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_api_keys.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));

Future<FakeApiKeysRepository> _pump(
  WidgetTester tester, {
  FakeApiKeysRepository? repo,
  String route = AppRoutes.apiKeys,
  String locale = 'en',
  String theme = 'light',
  List<Override> extra = const [],
}) async {
  final r = repo ?? FakeApiKeysRepository(keys: [apiKeyJson()]);
  usePhoneSize(tester, height: 2000);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [apiKeysRepositoryProvider.overrideWithValue(r), ...extra],
  ));
  await tester.pumpAndSettle();
  return r;
}

ProviderContainer _container(WidgetTester tester) => ProviderScope.containerOf(tester.element(find.byType(Scaffold).first));

/// الحافظة: آخر نص انكتب (من غير ما ينطبع)
List<String> _mockClipboard(WidgetTester tester) {
  final writes = <String>[];
  tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
    if (call.method == 'Clipboard.setData') writes.add((call.arguments as Map)['text'] as String);
    return null;
  });
  addTearDown(() => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, null));
  return writes;
}

Future<void> _menu(WidgetTester tester, String action) async {
  await tester.tap(find.byTooltip('More actions').first);
  await tester.pumpAndSettle();
  await tester.tap(find.text(action).last);
  await tester.pumpAndSettle();
}

Future<void> _openCreate(WidgetTester tester) async {
  await tester.tap(find.widgetWithText(AppButton, 'Create key'));
  await tester.pumpAndSettle();
  expect(find.text('New API key'), findsOneWidget);
}

void main() {
  group('contract (Prompt 22)', () {
    test('paths, bodies and parsing of every endpoint', () async {
      final adapter = FakeApiAdapter((o) {
        final p = o.uri.path;
        if (p.endsWith('/scopes')) return FakeReply(200, scopesJson());
        if (p.endsWith('/usage')) return FakeReply(200, usageJson());
        if (o.method == 'DELETE') return const FakeReply(204);
        if (o.method == 'PATCH') return FakeReply(200, apiKeyJson(name: 'Renamed'));
        if (o.method == 'POST') return FakeReply(201, {...apiKeyJson(lastUsedAt: null), 'key': kFakeApiSecret});
        return FakeReply(200, [apiKeyJson(), apiKeyJson(id: 'k-2', revokedAt: '2026-12-10T00:00:00Z'), {'id': 'broken'}]);
      });
      final repo = ApiApiKeysRepository(fakeApiClient(adapter));

      final keys = await repo.list();
      expect(adapter.requests.last.uri.path, endsWith('/me/api-keys'));
      expect(keys, hasLength(2), reason: 'a broken row is dropped');
      expect(keys.first.prefix, 'ab12cd34');
      expect(keys.first.scopes, ['market:read', 'signals:read']);
      expect(keys.first.lastUsedAt, DateTime.utc(2026, 12, 20, 14, 5));
      expect(keys.first.expiresAt, DateTime.utc(2099, 3));
      expect(keys.first.revoked, isFalse);
      expect(keys.last.revoked, isTrue);

      final scopes = await repo.scopes();
      expect(adapter.requests.last.uri.path, endsWith('/me/api-keys/scopes'));
      expect(scopes.map((s) => s.scope), contains('backtests:read'));
      expect(scopes.firstWhere((s) => s.scope == 'news:write').grantable, isFalse);

      final created = await repo.create(name: 'Bot', scopes: ['market:read'], expiresInDays: 90);
      final post = adapter.requests.last;
      expect(post.method, 'POST');
      expect(post.data, {'name': 'Bot', 'scopes': ['market:read'], 'expires_in_days': 90});
      expect(created.secret == kFakeApiSecret, isTrue);
      expect(created.toString().contains(kFakeApiSecret), isFalse, reason: 'toString never prints the key');
      await repo.create(name: 'Bot', scopes: ['market:read']);
      expect((adapter.requests.last.data as Map).containsKey('expires_in_days'), isFalse, reason: 'no expiry = never expires');

      final renamed = await repo.rename('k-1', 'Renamed');
      expect(adapter.requests.last.method, 'PATCH');
      expect(adapter.requests.last.uri.path, endsWith('/me/api-keys/k-1'));
      expect(adapter.requests.last.data, {'name': 'Renamed'});
      expect(renamed.name, 'Renamed');

      await repo.revoke('k-1');
      expect(adapter.requests.last.method, 'DELETE');
      expect(adapter.requests.last.uri.path, endsWith('/me/api-keys/k-1'));

      final usage = await repo.usage('k-1');
      expect(adapter.requests.last.uri.path, endsWith('/me/api-keys/k-1/usage'));
      expect(usage, hasLength(7));
      expect(usage.first.date, DateTime.utc(2026, 12, 14));
      expect(usage.last.requests, 60);
      expect(usage.last.rejected, 3);
    });

    test('a created reply without the key is a server error', () {
      expect(() => ApiKeyCreated.fromJson(apiKeyJson()), throwsA(isA<ApiException>()));
    });

    test('usage parsing skips bad days', () {
      expect(ApiKeyUsageDay.fromJson({'date': 'nope', 'requests': 1, 'rejected': 0}), isNull);
      expect(ApiKeyUsageDay.fromJson({'date': '2026-12-01'})!.requests, 0);
    });

    test('every error code has its text', () {
      expect(apiKeyErrorText(_en, const ApiException(ApiErrorKind.network)), 'Managing keys needs a connection.');
      expect(apiKeyErrorText(_en, ApiException.fromResponse(400, body: const {'detail': 'At most 2 active API keys for your role'})),
          'You’ve reached the maximum of 2 active keys. Revoke one to create another.');
      expect(apiKeyErrorText(_en, ApiException.fromResponse(403, body: const {'detail': 'Only admins can grant: news:write'})),
          'This scope can’t be granted on your account.');
      expect(apiKeyErrorText(_en, ApiException.fromResponse(404, body: const {'detail': 'API key not found'})), 'This key no longer exists.');
      expect(apiKeyErrorText(_en, ApiException.fromResponse(409, body: const {'detail': 'API key has been revoked'})),
          'This key has already been revoked.');
      expect(apiKeyErrorText(_en, ApiException.fromResponse(422, body: const {'detail': 'rate_limit_per_minute above your tier'})),
          'rate_limit_per_minute above your tier');
      expect(apiKeyErrorText(_en, ApiException.fromResponse(429, body: const {'detail': 'Rate limit exceeded', 'retry_after': 7})),
          contains('7'));
      expect(apiKeyErrorText(_en, ApiException.fromResponse(503, body: const {'detail': 'down'})),
          'API keys are paused for a moment. Please try again shortly.');
    });
  });

  group('list (Prompt 22)', () {
    testWidgets('entry: Profile → Password & security → API keys', (tester) async {
      await _pump(tester, route: AppRoutes.security);
      await scrollTo(tester, find.text('API keys'));
      await tester.tap(find.text('API keys'));
      await tester.pumpAndSettle();
      expect(find.byType(ApiKeysScreen), findsOneWidget);
    });

    testWidgets('row: name, status, prefix, scopes, last used, expiry; revoked and expired rows', (tester) async {
      await _pump(tester, repo: FakeApiKeysRepository(keys: [
        apiKeyJson(),
        apiKeyJson(id: 'k-2', name: 'Old', revokedAt: '2026-12-10T00:00:00Z', expiresAt: null, lastUsedAt: null),
        apiKeyJson(id: 'k-3', name: 'Lapsed', expiresAt: '2020-01-01T00:00:00Z'),
      ]));
      expect(find.text('Analysis bot'), findsOneWidget);
      expect(find.text('Active'), findsOneWidget);
      expect(find.text('tk_ab12cd34_…'), findsNWidgets(3));
      expect(find.text('Market data (prices and candles) · Signals'), findsNWidgets(3));
      expect(find.textContaining('Last used '), findsNWidgets(2));
      expect(find.text('Never used'), findsOneWidget);
      expect(find.textContaining('Expires '), findsOneWidget);
      expect(find.text('Never expires'), findsOneWidget);
      expect(find.text('Revoked'), findsOneWidget);
      expect(find.text('Expired'), findsNWidgets(2), reason: 'badge + expiry line');
      final sem = tester.getSemantics(find.byType(ApiKeyCard).first).label;
      expect(sem, contains('Prefix ab12cd34'));
      expect(sem, contains('Market data'));
    });

    testWidgets('empty, error with retry and 503 states', (tester) async {
      await _pump(tester, repo: FakeApiKeysRepository());
      expect(find.text('No API keys yet'), findsOneWidget);

      final failing = FakeApiKeysRepository(keys: [apiKeyJson()])..listError = const ApiException(ApiErrorKind.server, statusCode: 500);
      await _pump(tester, repo: failing);
      expect(find.text('Couldn’t load your API keys.'), findsOneWidget);
      failing.listError = null;
      await tester.tap(find.widgetWithText(AppButton, 'Try again'));
      await tester.pumpAndSettle();
      expect(find.text('Analysis bot'), findsOneWidget);

      await _pump(tester, repo: FakeApiKeysRepository()..listError = ApiException.fromResponse(503, body: const {'detail': 'down'}));
      expect(find.text('Temporarily unavailable'), findsOneWidget);
    });

    testWidgets('offline from the start: calm state, no request', (tester) async {
      final repo = FakeApiKeysRepository(keys: [apiKeyJson()]);
      await _pump(tester, repo: repo, extra: offlineFromStart());
      expect(find.text('Your API keys will load when you’re back online.'), findsOneWidget);
      expect(repo.calls, isEmpty);
    });
  });

  group('create + one-time key (Prompt 22)', () {
    testWidgets('scopes from /scopes (admin-only disabled), checks, exact body', (tester) async {
      final repo = await _pump(tester, repo: FakeApiKeysRepository());
      await _openCreate(tester);
      expect(repo.calls, contains('scopes'));
      expect(find.byType(CheckboxListTile), findsNWidgets(10));
      final newsWrite = find.widgetWithText(CheckboxListTile, 'Add news (admins only)');
      expect(tester.widget<CheckboxListTile>(newsWrite).onChanged, isNull);
      expect(find.textContaining('(admins only)'), findsNWidgets(3));

      await scrollTo(tester, find.widgetWithText(AppButton, 'Create key').last);
      await tester.tap(find.widgetWithText(AppButton, 'Create key').last);
      await tester.pumpAndSettle();
      expect(find.text('Enter a name.'), findsOneWidget);
      expect(find.text('Choose at least one scope.'), findsOneWidget);
      expect(repo.created, isEmpty);

      await tester.enterText(find.widgetWithText(TextField, 'Name'), '  Colab  ');
      await tester.tap(find.widgetWithText(CheckboxListTile, 'Signals'));
      await tester.tap(find.widgetWithText(CheckboxListTile, 'Market data (prices and candles)'));
      await tester.tap(find.widgetWithText(ChoiceChip, 'No expiry'));
      await tester.pumpAndSettle();
      _mockClipboard(tester);
      await scrollTo(tester, find.widgetWithText(AppButton, 'Create key').last);
      await tester.tap(find.widgetWithText(AppButton, 'Create key').last);
      await tester.pumpAndSettle();
      expect(repo.created.single, {'name': 'Colab', 'scopes': ['market:read', 'signals:read']});
      expect(find.byType(ApiKeySecretDialog), findsOneWidget);
    });

    testWidgets('the key shows once: warning, copy, not dismissible outside or by back; gone after Got it', (tester) async {
      final clipboard = _mockClipboard(tester);
      final repo = await _pump(tester, repo: FakeApiKeysRepository());
      await _openCreate(tester);
      await tester.enterText(find.widgetWithText(TextField, 'Name'), 'Bot');
      await tester.tap(find.widgetWithText(CheckboxListTile, 'Market data (prices and candles)'));
      await scrollTo(tester, find.widgetWithText(AppButton, 'Create key').last);
      await tester.tap(find.widgetWithText(AppButton, 'Create key').last);
      await tester.pumpAndSettle();

      expect(find.text('Your new API key'), findsOneWidget);
      expect(find.text('This key won’t be shown again. Copy it and keep it somewhere safe.'), findsOneWidget);
      expect(find.byKey(const ValueKey('api-key-secret')), findsOneWidget);
      final shown = tester.widget<SelectableText>(find.byKey(const ValueKey('api-key-secret'))).data;
      expect(shown == kFakeApiSecret, isTrue);

      // برّا النافذة والرجوع: بتضل
      await tester.tapAt(const Offset(4, 4));
      await tester.pumpAndSettle();
      expect(find.byType(ApiKeySecretDialog), findsOneWidget);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.byType(ApiKeySecretDialog), findsOneWidget);

      await tester.tap(find.widgetWithText(AppButton, 'Copy key'));
      await tester.pumpAndSettle();
      expect(clipboard.length, 1);
      expect(clipboard.single == kFakeApiSecret, isTrue);
      expect(find.widgetWithText(AppButton, 'Copied'), findsOneWidget);

      await tester.tap(find.widgetWithText(TextButton, 'Got it'));
      await tester.pumpAndSettle();
      expect(find.byType(ApiKeySecretDialog), findsNothing);
      expect(find.textContaining('FAKEsecret'), findsNothing);
      // the new key is listed, without its secret
      expect(find.text('Bot'), findsOneWidget);
      expect(find.text('tk_testpref_…'), findsOneWidget);
      expect(repo.calls.where((c) => c == 'create'), hasLength(1));
    });

    testWidgets('the secret is not kept in any provider or state after the dialog closes', (tester) async {
      _mockClipboard(tester);
      await _pump(tester, repo: FakeApiKeysRepository());
      await _openCreate(tester);
      await tester.enterText(find.widgetWithText(TextField, 'Name'), 'Bot');
      await tester.tap(find.widgetWithText(CheckboxListTile, 'Market data (prices and candles)'));
      await scrollTo(tester, find.widgetWithText(AppButton, 'Create key').last);
      await tester.tap(find.widgetWithText(AppButton, 'Create key').last);
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(TextButton, 'Got it'));
      await tester.pumpAndSettle();

      final container = _container(tester);
      final keys = container.read(apiKeysProvider).requireValue;
      bool leaks(ApiKeyInfo k) => [k.id, k.name, k.prefix, ...k.scopes, k.toString()].any((v) => v.contains('FAKEsecret'));
      expect(keys.any(leaks), isFalse);
      // the sheet's providers are gone with it (autoDispose)
      expect(container.exists(apiKeyScopesProvider), isFalse);
      // no widget state still holds it
      expect(find.byType(ApiKeySecretDialog), findsNothing);
      expect(find.byType(SelectableText), findsNothing);
      // reopening the list never shows it again
      container.invalidate(apiKeysProvider);
      await tester.pumpAndSettle();
      expect(find.textContaining('FAKEsecret'), findsNothing);
    });

    testWidgets('create errors stay in the sheet: limit and admin-only', (tester) async {
      final repo = FakeApiKeysRepository()
        ..createError = ApiException.fromResponse(400, body: const {'detail': 'At most 2 active API keys for your role'});
      await _pump(tester, repo: repo);
      await _openCreate(tester);
      await tester.enterText(find.widgetWithText(TextField, 'Name'), 'Bot');
      await tester.tap(find.widgetWithText(CheckboxListTile, 'Market data (prices and candles)'));
      await scrollTo(tester, find.widgetWithText(AppButton, 'Create key').last);
      await tester.tap(find.widgetWithText(AppButton, 'Create key').last);
      await tester.pumpAndSettle();
      expect(find.text('You’ve reached the maximum of 2 active keys. Revoke one to create another.'), findsOneWidget);
      expect(find.byType(ApiKeySecretDialog), findsNothing);
      expect(find.text('New API key'), findsOneWidget);
    });
  });

  group('revoke, rename, usage (Prompt 22)', () {
    testWidgets('revoke asks first with the exact warning; Keep sends nothing; Revoke marks it revoked', (tester) async {
      final repo = await _pump(tester);
      await _menu(tester, 'Revoke key');
      expect(find.text('Revoke this key? Every program using it will stop working immediately.'), findsOneWidget);
      await tester.tap(find.text('Keep key'));
      await tester.pumpAndSettle();
      expect(repo.calls.where((c) => c.startsWith('revoke')), isEmpty);

      await _menu(tester, 'Revoke key');
      await tester.tap(find.widgetWithText(TextButton, 'Revoke key'));
      await tester.pumpAndSettle();
      expect(repo.calls, contains('revoke:k-1'));
      expect(find.text('Key revoked'), findsOneWidget);
      expect(find.text('Revoked'), findsOneWidget);
    });

    testWidgets('rename sends PATCH and shows the new name; a 409 shows its text', (tester) async {
      final repo = await _pump(tester);
      await _menu(tester, 'Rename');
      await tester.enterText(find.widgetWithText(TextField, 'Name'), 'Notebook');
      await tester.tap(find.widgetWithText(TextButton, 'Save'));
      await tester.pumpAndSettle();
      expect(repo.calls, contains('rename:k-1'));
      expect(find.text('Notebook'), findsOneWidget);

      repo.renameError = ApiException.fromResponse(409, body: const {'detail': 'API key has been revoked'});
      await _menu(tester, 'Rename');
      await tester.enterText(find.widgetWithText(TextField, 'Name'), 'Other');
      await tester.tap(find.widgetWithText(TextButton, 'Save'));
      await tester.pumpAndSettle();
      expect(find.text('This key has already been revoked.'), findsOneWidget);
    });

    testWidgets('usage: totals and days newest first; error with retry', (tester) async {
      final repo = await _pump(tester);
      await tester.tap(find.byType(ApiKeyCard));
      await tester.pumpAndSettle();
      expect(find.byType(ApiKeyUsageScreen), findsOneWidget);
      expect(find.text('Analysis bot'), findsOneWidget, reason: 'title = key name');
      expect(find.text('210'), findsOneWidget, reason: '0+10+…+60');
      expect(find.text('3'), findsNWidgets(2), reason: 'total + the last day');
      expect(repo.calls, contains('usage:k-1'));
      final firstDay = tester.getTopLeft(find.textContaining('Dec 20')).dy;
      final lastDay = tester.getTopLeft(find.textContaining('Dec 14')).dy;
      expect(firstDay < lastDay, isTrue);
    });

    testWidgets('usage error with Try again', (tester) async {
      final repo = FakeApiKeysRepository(keys: [apiKeyJson()])..usageError = const ApiException(ApiErrorKind.server, statusCode: 500);
      await _pump(tester, repo: repo, route: AppRoutes.apiKeyUsage('k-1'));
      expect(find.text('Couldn’t load the usage.'), findsOneWidget);
      repo.usageError = null;
      await tester.tap(find.widgetWithText(AppButton, 'Try again'));
      await tester.pumpAndSettle();
      expect(find.text('210'), findsOneWidget);
    });
  });

  group('Arabic, dark, large text (Prompt 22)', () {
    testWidgets('list, create sheet, secret dialog and usage in Arabic RTL, dark, text scale 2.0', (tester) async {
      useLargeText(tester);
      _mockClipboard(tester);
      await _pump(tester, locale: 'ar', theme: 'dark');
      expect(find.text('مفاتيح API'), findsOneWidget);
      expect(find.text('فعّال'), findsOneWidget);
      expect(find.text('بيانات السوق (الأسعار والشموع) · الإشارات'), findsOneWidget);
      expect(Directionality.of(tester.element(find.text('Analysis bot'))), TextDirection.rtl);
      final lines = tester.widgetList<Text>(find.byType(Text)).map((t) => t.data ?? '').join();
      expect(RegExp('[٠-٩]').hasMatch(lines), isFalse, reason: 'Western digits');

      await tester.tap(find.widgetWithText(AppButton, 'إنشاء مفتاح'));
      await tester.pumpAndSettle();
      expect(find.text('مفتاح API جديد'), findsOneWidget);
      await tester.enterText(find.byType(TextField), 'بوت');
      await tester.tap(find.widgetWithText(CheckboxListTile, 'بيانات السوق (الأسعار والشموع)'));
      await scrollTo(tester, find.widgetWithText(AppButton, 'إنشاء مفتاح').last);
      await tester.tap(find.widgetWithText(AppButton, 'إنشاء مفتاح').last);
      await tester.pumpAndSettle();
      expect(find.text('لن يُعرض هذا المفتاح مرة أخرى. يُرجى نسخه وحفظه في مكان آمن.'), findsOneWidget);
      await tester.tap(find.widgetWithText(TextButton, 'فهمت'));
      await tester.pumpAndSettle();

      await tester.tap(find.byType(ApiKeyCard).last);
      await tester.pumpAndSettle();
      final usage = tester.widgetList<Text>(find.byType(Text)).map((t) => t.data ?? '').join();
      expect(RegExp('[٠-٩]').hasMatch(usage), isFalse);
      expect(tester.takeException(), isNull);
    });
  });
}
