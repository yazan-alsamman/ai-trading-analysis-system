// FINAL-SCOPES: مفاتيح API: كل صلاحية إلها اسم واضح بالعربي والإنجليزي، ولا رمز
// خام (`market:read`) ولا وصف الخادم الإنجليزي بينعرض؛ صلاحية مش معروفة =
// «صلاحية أخرى».
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/widgets/app_button.dart';
import 'package:trading_app/features/api_keys/data/api_keys_repository.dart';
import 'package:trading_app/features/api_keys/models/api_key_models.dart';
import 'package:trading_app/features/api_keys/widgets/api_key_text.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_api_keys.dart';
import '../../helpers/test_app.dart';

/// كتالوج الخادم + صلاحية مستقبلية مش معروفة
class _FutureScopesRepository extends FakeApiKeysRepository {
  _FutureScopesRepository({super.keys});

  @override
  Future<List<ApiKeyScope>> scopes() async => [
        ...await super.scopes(),
        ApiKeyScope.fromJson(const {
          'scope': 'future:write',
          'description': 'Server text for future:write',
          'admin_only': true,
          'grantable': false,
        })!,
      ];
}

final _raw = RegExp(r'\b[a-z_]+:(read|write)\b');

Iterable<String> _texts(WidgetTester tester) sync* {
  for (final w in tester.allWidgets) {
    if (w is Text) {
      yield w.data ?? w.textSpan?.toPlainText() ?? '';
    } else if (w is RichText) {
      yield w.text.toPlainText();
    }
  }
}

void main() {
  final en = AppLocalizations(const Locale('en'));
  final ar = AppLocalizations(const Locale('ar'));

  test('every scope the backend defines has a clear en + ar label', () {
    final model = File('../backend/app/models/api_key.py');
    if (model.existsSync()) {
      final source = model.readAsStringSync();
      final start = source.indexOf('class Scope(');
      final block = source.substring(start, source.indexOf('ALL_SCOPES', start));
      final backend = RegExp(r'^\s+\w+ = "([a-z_:]+)"', multiLine: true).allMatches(block).map((m) => m[1]!).toSet();
      expect(backend, kKnownApiScopes.toSet(), reason: 'a backend scope without an app label');
    }
    for (final scope in kKnownApiScopes) {
      for (final l10n in [en, ar]) {
        final label = apiScopeLabel(l10n, scope);
        expect(label, isNot(scope));
        expect(label, isNot(l10n.apiScopeOther), reason: scope);
        expect(_raw.hasMatch(label), isFalse, reason: label);
      }
    }
    expect(apiScopeLabel(ar, 'apex:write'), 'إرسال أحداث GOLD APEX (للمسؤولين فقط)');
    expect(apiScopeLabel(ar, 'future:write'), 'صلاحية أخرى');
    expect(apiScopeLabel(en, 'future:write'), 'Other permission');
  });

  for (final locale in ['en', 'ar']) {
    testWidgets('list rows and the create sheet show labels only ($locale)', (tester) async {
      final l10n = AppLocalizations(Locale(locale));
      usePhoneSize(tester, height: 2400);
      final repo = _FutureScopesRepository(keys: [
        apiKeyJson(scopes: const ['market:read', 'apex:write', 'future:write']),
      ])..admin = true;
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: AppRoutes.apiKeys),
        locale: locale,
        overrides: [apiKeysRepositoryProvider.overrideWithValue(repo)],
      ));
      await tester.pumpAndSettle();
      expect(find.text('${l10n.apiScopeMarketRead} · ${l10n.apiScopeApexWrite} · ${l10n.apiScopeOther}'), findsOneWidget);

      await tester.tap(find.widgetWithText(AppButton, l10n.apiKeysCreate));
      await tester.pumpAndSettle();
      expect(find.byType(CheckboxListTile), findsNWidgets(kKnownApiScopes.length + 1));
      expect(find.widgetWithText(CheckboxListTile, l10n.apiScopeApexWrite), findsOneWidget);
      expect(find.widgetWithText(CheckboxListTile, l10n.apiScopeOther), findsOneWidget);

      final texts = _texts(tester).toList();
      expect(texts.where(_raw.hasMatch), isEmpty, reason: 'raw scope code on screen');
      expect(texts.where((t) => t.contains('Server text')), isEmpty, reason: 'server description on screen');
      expect(texts.where((t) => t == 'stream'), isEmpty);
    });
  }
}
