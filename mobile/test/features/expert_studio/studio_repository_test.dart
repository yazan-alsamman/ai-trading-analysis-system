import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/community/models/expert_plan.dart';
import 'package:trading_app/features/expert_studio/data/studio_repository.dart';
import 'package:trading_app/features/expert_studio/models/studio_models.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_studio.dart';

Matcher _kind(ApiErrorKind kind) => throwsA(isA<ApiException>().having((e) => e.kind, 'kind', kind));

void main() {
  group('profile', () {
    test('404 → null (the "Create profile" flow), 200 → parsed', () async {
      var reply = const FakeReply(404, {'detail': 'Create your expert profile first'});
      final repo = ApiStudioRepository(fakeApiClient(FakeApiAdapter((_) => reply)));
      expect(await repo.profile(), isNull);

      reply = const FakeReply(200, {
        'user_id': 'u1',
        'headline': 'Gold swing trader',
        'bio': '**Hi**',
        'markets': ['gold', 'forex', 'unknown'],
        'languages': ['en', 'ar'],
        'chat_enabled': false,
        'response_time_hint': 'within a day',
        'is_listed': false,
        'created_at': '2026-12-01T10:00:00Z',
        'updated_at': '2026-12-02T10:00:00Z',
      });
      final p = (await repo.profile())!;
      expect(p.headline, 'Gold swing trader');
      // known codes only, in the server's order
      expect(p.markets, ['forex', 'gold']);
      expect(p.languages, ['ar', 'en']);
      expect(p.chatEnabled, isFalse);
      expect(p.isListed, isFalse);
      expect(p.responseTimeHint, 'within a day');
    });

    test('403 (not an expert) and 503 are errors, not "no profile"', () async {
      var reply = const FakeReply(403, {'detail': 'Only experts have an expert profile'});
      final repo = ApiStudioRepository(fakeApiClient(FakeApiAdapter((_) => reply)));
      await expectLater(repo.profile(), _kind(ApiErrorKind.forbidden));
      reply = const FakeReply(503, {'detail': 'unavailable'});
      await expectLater(repo.profile(), _kind(ApiErrorKind.server));
    });

    test('PUT sends every field (the server replaces the profile)', () async {
      final adapter = FakeApiAdapter((o) => FakeReply(200, {...(o.data as Map), 'user_id': 'u1', 'updated_at': '2026-12-31T10:00:00Z'}));
      final repo = ApiStudioRepository(fakeApiClient(adapter));
      await repo.saveProfile(const ExpertOwnProfile(headline: ' Gold ', markets: ['gold'], responseTimeHint: '  '));
      final sent = adapter.requests.single;
      expect(sent.method, 'PUT');
      expect(sent.uri.path, endsWith('/me/expert-profile'));
      expect(sent.data, {
        'headline': 'Gold',
        'bio': '',
        'markets': ['gold'],
        'languages': <String>[],
        'chat_enabled': true,
        'response_time_hint': null,
        'is_listed': true,
      });
    });
  });

  group('plans', () {
    test('list (inactive kept, cheapest first), create body, patch, delete', () async {
      final adapter = FakeApiAdapter((o) {
        if (o.method == 'GET') {
          return FakeReply(200, [
            fakePlanRow(id: 'b', name: 'Pro', price: '29.00', active: false),
            fakePlanRow(id: 'a', price: '9.99'),
            {'id': 'broken'},
          ]);
        }
        if (o.method == 'DELETE') return const FakeReply(204);
        return FakeReply(o.method == 'POST' ? 201 : 200, {...fakePlanRow(id: 'n'), ...(o.data as Map)});
      });
      final repo = ApiStudioRepository(fakeApiClient(adapter));
      final plans = await repo.plans();
      expect([for (final p in plans) (p.id, p.isActive)], [('a', true), ('b', false)]);

      await repo.createPlan(const PlanDraft(name: 'Yearly', price: '99.00', currency: 'EUR', interval: PlanInterval.year, trialDays: 7));
      expect(adapter.requests.last.data, {
        'name': 'Yearly',
        'description': '',
        'price': '99.00',
        'currency': 'EUR',
        'interval': 'year',
        'trial_days': 7,
        'perks': {'premium_posts': true, 'chat': true, 'signals_feed': false},
        'is_active': true,
      });

      await repo.updatePlan('a', {'price': '12.00'});
      expect(adapter.requests.last.method, 'PATCH');
      expect(adapter.requests.last.uri.path, endsWith('/me/plans/a'));

      await repo.deactivatePlan('a');
      expect(adapter.requests.last.method, 'DELETE');
    });

    test('409 (3 active plans) → conflict; 404 on create → notFound; 422 → validation', () async {
      var reply = const FakeReply(409, {'detail': 'At most 3 active plans'});
      final repo = ApiStudioRepository(fakeApiClient(FakeApiAdapter((_) => reply)));
      await expectLater(repo.createPlan(const PlanDraft(name: 'x', price: '1.00')), _kind(ApiErrorKind.conflict));
      await expectLater(repo.updatePlan('a', {'is_active': true}), _kind(ApiErrorKind.conflict));
      reply = const FakeReply(404, {'detail': 'Create your expert profile first'});
      await expectLater(repo.createPlan(const PlanDraft(name: 'x', price: '1.00')), _kind(ApiErrorKind.notFound));
      reply = const FakeReply(422, {
        'detail': [
          {'loc': ['body', 'price'], 'msg': 'too large', 'type': 'value_error'},
        ],
      });
      await expectLater(repo.createPlan(const PlanDraft(name: 'x', price: '1.00')), _kind(ApiErrorKind.validation));
      reply = const FakeReply(429, {'detail': 'Rate limit exceeded'}, {'Retry-After': '30'});
      await expectLater(repo.plans(), _kind(ApiErrorKind.rateLimited));
    });

    test('patch body never sends currency / interval and only what changed', () {
      const before = ExpertPlan(id: 'a', name: 'Starter', price: 9.99, currency: 'USD', interval: PlanInterval.month, perks: {'premium_posts': true, 'chat': true, 'signals_feed': false});
      final same = PlanDraft.from(before);
      expect(same.patchBody(before), isEmpty);
      const changed = PlanDraft(
        name: 'Starter+',
        price: '12.50',
        currency: 'EUR',
        interval: PlanInterval.year,
        perks: {'premium_posts': true, 'chat': true, 'signals_feed': true},
      );
      final body = changed.patchBody(before);
      expect(body.keys, unorderedEquals(['name', 'price', 'perks']));
      expect(body, isNot(contains('currency')));
      expect(body, isNot(contains('interval')));
    });

    test('price input: two decimals, 0–100,000', () {
      expect(normalizePlanPrice('29'), '29.00');
      expect(normalizePlanPrice('9.9'), '9.90');
      expect(normalizePlanPrice('1,200.5'), '1200.50');
      expect(normalizePlanPrice('100000'), '100000.00');
      expect(normalizePlanPrice('100000.01'), isNull);
      expect(normalizePlanPrice('9.999'), isNull);
      expect(normalizePlanPrice('-1'), isNull);
      expect(normalizePlanPrice('abc'), isNull);
    });
  });

  group('earnings', () {
    test('parses the §7 summary (Decimal strings), drops broken rows', () async {
      final json = fakeEarningsJson();
      (json['recent_invoices']! as List).add({'number': 'X'});
      final repo = ApiStudioRepository(fakeApiClient(FakeApiAdapter((_) => FakeReply(200, json))));
      final e = await repo.earnings();
      expect(e.currency, 'USD');
      expect(e.mrr, 40.0);
      expect(e.platformFeePct, 20.0);
      expect(e.activeSubscribers, 3);
      expect(e.byStatus, {'active': 2, 'trialing': 1});
      expect(e.churn30dPct, 25.0);
      expect(e.ended30d, 1);
      expect([for (final m in e.months) (m.month, m.net, m.invoices)], [('2026-11', 96.0, 3), ('2026-12', 144.0, 4)]);
      expect(e.recentInvoices, hasLength(1));
      expect(e.recentInvoices.single.subscriber, 'Omar Trader');
      expect(e.recentInvoices.single.paidAt, DateTime.utc(2026, 12, 20, 9));
    });

    test('null churn and a body without mrr', () async {
      final json = {...fakeEarningsJson(), 'churn_30d_pct': null};
      expect(ExpertEarnings.fromJson(json)!.churn30dPct, isNull);
      final repo = ApiStudioRepository(fakeApiClient(FakeApiAdapter((_) => const FakeReply(200, {'currency': 'USD'}))));
      await expectLater(repo.earnings(), _kind(ApiErrorKind.server));
    });
  });

  test('l10n: every key in en and ar', () {
    expect(AppLocalizations.keysFor('en'), AppLocalizations.keysFor('ar'));
    expect(AppLocalizations.keysFor('en').where((k) => k.startsWith('studio')), hasLength(84));
  });
}
