// R8 (بدل اختبارات T2 المحاكاة): اشتراكات الخبراء الحقيقية - DTOs (`PlanRead` /
// `ExpertCard` / `ExpertDetail` / `SubscriptionRead` / `CheckoutRead`)، المستودعات
// على Dio وهمي (المسارات، جسم الـ checkout بدون return_url، الرابط من checkout_url
// أو checkout_path، الأخطاء EN + AR)، والـ ViewModel (حالات، ميزات، إلغاء /
// رجوع، ضغطتين = طلب واحد، بدون اتصال، 409 → قراءة من جديد).

import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/community/data/expert_subscriptions_repository.dart';
import 'package:trading_app/features/community/data/experts_repository.dart';
import 'package:trading_app/features/community/models/expert.dart';
import 'package:trading_app/features/community/models/expert_plan.dart';
import 'package:trading_app/features/community/models/expert_subscription.dart';
import 'package:trading_app/features/community/subscription_error_text.dart';
import 'package:trading_app/features/community/view_models/expert_subscriptions_view_model.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_experts.dart';
import '../../helpers/test_app.dart';

final en = AppLocalizations(const Locale('en'));
final ar = AppLocalizations(const Locale('ar'));

Map<String, Object?> planRow({Object? price = '29.00', bool? active = true, Object? perks}) => {
      ...fakePlanRow(id: 'plan-1', expertId: kLinaId, name: 'Gold desk', description: 'Views on gold'),
      'price': price,
      'is_active': active,
      'perks': perks ?? {'chat': true, 'premium_posts': false, 'signals_feed': false},
    };

Map<String, Object?> subscriptionRow({String status = 'active', Map<String, Object?>? perks, String expertId = kLinaId}) => {
      ...fakeSubscriptionRow(id: 'sub-1', expertId: expertId, planId: 'plan-1', status: status),
      'perks': perks ?? {'chat': true},
    };

ApiException apiError(int status, {Duration? retryAfter}) => ApiException(
      switch (status) {
        400 || 422 => ApiErrorKind.validation,
        401 => ApiErrorKind.unauthorized,
        404 => ApiErrorKind.notFound,
        409 => ApiErrorKind.conflict,
        429 => ApiErrorKind.rateLimited,
        _ => ApiErrorKind.server,
      },
      statusCode: status,
      retryAfter: retryAfter,
    );

void main() {
  group('DTOs', () {
    test('PlanRead: Decimal price as text, perks, interval', () {
      final plan = expertPlanFromJson(Json(planRow()))!;
      expect(plan.price, 29);
      expect(plan.currency, 'USD');
      expect(plan.interval, PlanInterval.month);
      expect(plan.includesChat, isTrue);
      expect(plan.description, 'Views on gold');
    });

    test('PlanRead: inactive, missing price or unknown interval → null', () {
      expect(expertPlanFromJson(Json(planRow(active: false))), isNull);
      expect(expertPlanFromJson(Json(planRow(price: null))), isNull);
      expect(expertPlanFromJson(Json({...planRow(), 'interval': 'week'})), isNull);
      expect(expertPlanFromJson(Json(planRow(price: '-1'))), isNull);
      expect(expertPlanFromJson(Json({...planRow(), 'id': ''})), isNull);
    });

    test('PlanBrief without perks: no perks (never invented); trial days kept', () {
      final brief = expertPlanFromJson(const Json({
        'id': 'p',
        'name': 'Basic',
        'price': 9.5,
        'currency': 'EUR',
        'interval': 'year',
        'trial_days': 7,
      }))!;
      expect(brief.perks, isNull);
      expect(brief.enabledPerks, isEmpty);
      expect(brief.includesChat, isFalse);
      expect(brief.interval, PlanInterval.year);
      expect(brief.trialDays, 7);
    });

    test('ExpertDetail: categories and language codes, cheapest active plan first, entitlements; no specialties / rating', () {
      final expert = expertFromJson(Json({
        ...fakeExpertRow(
          id: kLinaId,
          name: 'Lina Haddad',
          headline: 'Gold analyst',
          markets: ['XAU/USD', 'gold', 'forex', 'gold', 42, 'warrants'],
          languages: ['ar', 'Arabic', 'EN', 'pt', null],
          chatEnabled: false,
          hint: 'Within a day',
          plans: [
            fakePlanRow(id: 'p-year', expertId: kLinaId, name: 'Yearly', price: '290.00', interval: 'year'),
            fakePlanRow(id: 'p-off', expertId: kLinaId, name: 'Old', price: '1.00', isActive: false),
            fakePlanRow(id: 'p-month', expertId: kLinaId, name: 'Monthly', price: '29.00'),
          ],
        ),
        'specialties': ['Gold'],
        'rating': 4.9,
        'is_subscribed': true,
        'entitlements': {'premium_posts': true, 'chat': false, 'signals_feed': 'yes'},
      }))!;
      expect(expert.name, 'Lina Haddad');
      expect(expert.responseTimeHint, 'Within a day');
      expect(expert.chatEnabled, isFalse);
      expect(expert.markets, [ExpertMarket.gold, ExpertMarket.forex]);
      expect(expert.languages, [ExpertLanguage.ar, ExpertLanguage.en]);
      expect([for (final p in expert.plans) p.id], ['p-month', 'p-year']);
      expect(expert.plan?.id, 'p-month');
      expect(expert.detailed, isTrue);
      expect(expert.entitlements, {'premium_posts': true, 'chat': false});
    });

    test('ExpertCard with only cheapest_plan uses it; no plan, no hint, no headline are fine', () {
      final card = expertFromJson(Json(expertCardOf(fakeExpertRows()[1])))!;
      expect(card.plan?.price, 19);
      expect(card.plan?.trialDays, 7);
      expect(card.detailed, isFalse);
      final bare = expertFromJson(const Json({'id': 'e', 'display_name': 'A', 'response_time_hint': null}))!;
      expect(bare.plan, isNull);
      expect(bare.headline, '');
      expect(bare.responseTimeHint, isNull);
      expect(bare.chatEnabled, isFalse);
    });

    test('invalid experts are dropped (no id / name); wrong types never throw', () {
      expect(expertFromJson(const Json({'id': 'x', 'display_name': ' '})), isNull);
      expect(expertFromJson(const Json({'display_name': 'A'})), isNull);
      expect(
        expertFromJson(const Json({'id': 'x', 'display_name': 'A', 'markets': 'gold', 'languages': 7, 'plans': 'no'})),
        isNotNull,
      );
      final page = parseExpertsPage({
        'items': [
          expertCardOf(fakeExpertRows().first),
          {'id': '', 'display_name': 'Broken'},
          'not a map',
        ],
        'total': 3,
        'limit': 20,
        'offset': 0,
      })!;
      expect([for (final e in page.items) e.id], [kLinaId]);
      expect(page.total, 3);
    });

    test('SubscriptionRead → domain: period dates, cancel flag, grace; card data never read', () {
      final s = expertSubscriptionFromJson(Json({
        ...subscriptionRow(status: 'past_due'),
        'cancel_at_period_end': true,
        'next_charge_at': '2027-01-12T00:00:00Z',
        'grace_ends_at': '2026-12-14T00:00:00Z',
      }))!;
      expect(s.expertId, kLinaId);
      expect(s.planName, 'Gold desk');
      expect(s.status, SubscriptionStatus.pastDue);
      expect(s.cancelAtPeriodEnd, isTrue);
      expect(s.graceEndsAt, DateTime.utc(2026, 12, 14));
      expect(s.renewsOn, DateTime.utc(2027, 1, 12));
      expect('$s', isNot(contains('4242')));
    });

    test('states + perks: trialing / active / past_due entitle; canceled / expired do not', () {
      ExpertSubscription parse(String status, [Map<String, Object?>? perks]) =>
          expertSubscriptionFromJson(Json(subscriptionRow(status: status, perks: perks)))!;
      for (final status in ['trialing', 'active', 'past_due']) {
        expect(parse(status).isEntitled, isTrue, reason: status);
      }
      for (final status in ['canceled', 'expired']) {
        expect(parse(status).isEntitled, isFalse, reason: status);
        expect(parse(status, {'premium_posts': true}).hasPerk('premium_posts'), isFalse);
      }
      final active = parse('active', {'premium_posts': true, 'chat': false, 'signals_feed': true});
      expect(active.hasPerk('premium_posts'), isTrue);
      expect(active.hasPerk('signals_feed'), isTrue);
      expect(active.allowsChat, isFalse);
    });

    test('SubscriptionRead: unknown status or missing expert → null', () {
      expect(expertSubscriptionFromJson(Json(subscriptionRow(status: 'paused'))), isNull);
      expect(expertSubscriptionFromJson(Json({...subscriptionRow(), 'expert': null})), isNull);
      expect(expertSubscriptionFromJson(Json({...subscriptionRow(), 'current_period_end': 'x'})), isNull);
    });

    test('checkout URL: checkout_url first; else API origin + checkout_path; never anything else', () {
      const base = 'http://187.127.76.76:8080/api/v1';
      Uri? uri(Map<String, Object?> json) => checkoutUriFrom(Json(json), apiBaseUrl: base);
      expect(
        uri({'checkout_url': 'https://triad.blog/api/v1/pay/demo/c1', 'checkout_path': '/api/v1/pay/demo/c1'}),
        Uri.parse('https://triad.blog/api/v1/pay/demo/c1'),
      );
      expect(uri({'checkout_path': '/api/v1/pay/demo/c1'}), Uri.parse('http://187.127.76.76:8080/api/v1/pay/demo/c1'));
      expect(uri({'checkout_url': 'javascript:alert(1)', 'checkout_path': '/api/v1/pay/demo/c1'}),
          Uri.parse('http://187.127.76.76:8080/api/v1/pay/demo/c1'));
      expect(uri({'checkout_url': '/relative', 'checkout_path': '//evil.example/x'}), isNull);
      expect(uri({'checkout_path': 'https://evil.example/x'}), isNull);
      expect(uri({'email_link': 'https://evil.example/x'}), isNull);
      final session = checkoutSessionFromJson(
        const Json({'checkout_id': 'c1', 'checkout_path': '/api/v1/pay/demo/c1', 'expires_at': '2026-12-11T12:30:00Z'}),
        apiBaseUrl: base,
      )!;
      expect('$session', 'CheckoutSession(c1)');
      expect(checkoutSessionFromJson(const Json({'checkout_id': 'c1', 'checkout_path': '/x'}), apiBaseUrl: base), isNull);
    });
  });

  group('API (fake Dio)', () {
    late FakeApiAdapter adapter;

    setUp(() => adapter = FakeApiAdapter((_) => const FakeReply(500)));

    test('GET /experts: limit + offset, no language filter; invalid items dropped', () async {
      adapter.handler = (_) => FakeReply(200, {
            'items': [
              expertCardOf(fakeExpertRows().first),
              {'id': 'bad'},
            ],
            'total': 41,
            'limit': 20,
            'offset': 20,
          });
      final page = await ApiExpertsRepository(fakeApiClient(adapter)).page(offset: 20);
      final request = adapter.requests.single;
      expect(request.uri.path, endsWith('/experts'));
      expect(request.uri.queryParameters, {'limit': '20', 'offset': '20'});
      expect(page.items.single.name, 'Lina Haddad');
      expect(page.hasMore, isTrue);
      expect(page.nextOffset, 21);
    });

    test('GET /experts/{id}: detail with plans; 404 / 422 → null; 500 rethrown', () async {
      adapter.handler = (o) => switch (o.uri.pathSegments.last) {
            'expert-1' => FakeReply(200, fakeExpertRows().first),
            'gone' => const FakeReply(404, {'detail': 'Expert not found'}),
            'not-a-uuid' => const FakeReply(422, {'detail': []}),
            _ => const FakeReply(500, {'detail': 'boom'}),
          };
      final repo = ApiExpertsRepository(fakeApiClient(adapter));
      expect((await repo.detail(kLinaId))!.plans.single.name, 'Gold desk');
      expect(await repo.detail('gone'), isNull);
      expect(await repo.detail('not-a-uuid'), isNull);
      await expectLater(repo.detail('x'), throwsA(isA<ApiException>()));
    });

    test('GET /me/subscriptions: list, newest first, invalid rows dropped', () async {
      adapter.handler = (_) => FakeReply(200, [
            fakeSubscriptionRow(id: 's2', status: 'trialing'),
            {'id': 'broken'},
            fakeSubscriptionRow(id: 's1', status: 'canceled'),
          ]);
      final list = await ApiExpertSubscriptionsRepository(fakeApiClient(adapter), apiBaseUrl: kTestApiBaseUrl).mine();
      expect(adapter.requests.single.uri.path, endsWith('/me/subscriptions'));
      expect([for (final s in list) s.id], ['s2', 's1']);
    });

    test('POST /subscriptions/checkout: body is {plan_id} only (no return_url); 201 → session', () async {
      adapter.handler = (_) => const FakeReply(201, {
            'checkout_id': 'c1',
            'checkout_url': 'http://187.127.76.76:8080/api/v1/pay/demo/c1',
            'checkout_path': '/api/v1/pay/demo/c1',
            'status': 'open',
            'expires_at': '2026-12-11T12:30:00Z',
          });
      final session =
          await ApiExpertSubscriptionsRepository(fakeApiClient(adapter), apiBaseUrl: kTestApiBaseUrl).checkout('plan-1');
      final request = adapter.requests.single;
      expect(request.method, 'POST');
      expect(request.uri.path, endsWith('/subscriptions/checkout'));
      expect(request.data, {'plan_id': 'plan-1'});
      expect((request.data as Map).containsKey('return_url'), isFalse);
      expect(session.id, 'c1');
      expect(session.uri, Uri.parse('http://187.127.76.76:8080/api/v1/pay/demo/c1'));
      expect(session.expiresAt, DateTime.utc(2026, 12, 11, 12, 30));
    });

    test('checkout without checkout_url falls back to the API origin + checkout_path', () async {
      adapter.handler = (_) => const FakeReply(201, {
            'checkout_id': 'c1',
            'checkout_path': '/api/v1/pay/demo/c1',
            'status': 'open',
            'expires_at': '2026-12-11T12:30:00Z',
          });
      final session =
          await ApiExpertSubscriptionsRepository(fakeApiClient(adapter), apiBaseUrl: kTestApiBaseUrl).checkout('plan-1');
      expect(session.uri, Uri.parse('https://api.test.invalid/api/v1/pay/demo/c1'));
    });

    for (final (status, kind) in [
      (404, ApiErrorKind.notFound),
      (400, ApiErrorKind.validation),
      (409, ApiErrorKind.conflict),
      (429, ApiErrorKind.rateLimited),
    ]) {
      test('checkout $status → ApiException ${kind.name} (nothing opened)', () async {
        adapter.handler = (_) => FakeReply(status, {'detail': 'x'}, {if (status == 429) 'Retry-After': '30'});
        await expectLater(
          ApiExpertSubscriptionsRepository(fakeApiClient(adapter), apiBaseUrl: kTestApiBaseUrl).checkout('plan-1'),
          throwsA(isA<ApiException>().having((e) => e.kind, 'kind', kind)),
        );
      });
    }

    test('checkout offline → network error', () async {
      adapter.handler = (_) => FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'offline'));
      await expectLater(
        ApiExpertSubscriptionsRepository(fakeApiClient(adapter), apiBaseUrl: kTestApiBaseUrl).checkout('plan-1'),
        throwsA(isA<ApiException>().having((e) => e.isOffline, 'offline', isTrue)),
      );
    });

    test('cancel / resume: POST /me/subscriptions/{id}/cancel|resume → SubscriptionRead', () async {
      adapter.handler = (o) => FakeReply(200, fakeSubscriptionRow(
            id: 'sub-1',
            cancelAtPeriodEnd: o.uri.path.endsWith('/cancel'),
          ));
      final repo = ApiExpertSubscriptionsRepository(fakeApiClient(adapter), apiBaseUrl: kTestApiBaseUrl);
      expect((await repo.cancel('sub-1')).cancelAtPeriodEnd, isTrue);
      expect((await repo.resume('sub-1')).cancelAtPeriodEnd, isFalse);
      expect([for (final r in adapter.requests) '${r.method} ${r.uri.path.split('/v1').last}'],
          ['POST /me/subscriptions/sub-1/cancel', 'POST /me/subscriptions/sub-1/resume']);
    });
  });

  group('error texts (EN + AR)', () {
    test('checkout: 404 / 400 / 409 / 401 / 429 / offline each say one clear thing', () {
      for (final l10n in [en, ar]) {
        final texts = {
          for (final (name, error) in [
            ('404', apiError(404)),
            ('400', apiError(400)),
            ('409', apiError(409)),
            ('401', apiError(401)),
            ('429', apiError(429)),
            ('429 wait', apiError(429, retryAfter: const Duration(seconds: 90))),
            ('offline', const ApiException(ApiErrorKind.network)),
            ('offline vm', const ExpertsOfflineException()),
            ('500', apiError(500)),
          ])
            name: checkoutErrorText(l10n, error, expertName: 'Lina'),
        };
        expect(texts['404'], l10n.checkoutPlanUnavailable);
        expect(texts['400'], l10n.checkoutOwnPlan);
        expect(texts['409'], l10n.checkoutAlreadySubscribed('Lina'));
        expect(texts['401'], l10n.checkoutSignedOut);
        expect(texts['429'], l10n.checkoutRateLimited);
        expect(texts['429 wait'], l10n.checkoutRateLimitedIn(l10n.authWaitMinutes('2')));
        expect(texts['offline'], l10n.subscribeOffline);
        expect(texts['offline vm'], l10n.subscribeOffline);
        expect(texts['500'], l10n.subscribeFailed);
        expect(texts.values.toSet(), hasLength(texts.length - 1)); // offline × 2 نفس النص
      }
      expect(checkoutErrorText(ar, apiError(404), expertName: 'لينا'), contains('الخطة'));
    });

    test('cancel / resume: 409 / offline / other', () {
      for (final l10n in [en, ar]) {
        expect(subscriptionActionErrorText(l10n, apiError(409)), l10n.subscriptionChangedOnServer);
        expect(subscriptionActionErrorText(l10n, const ExpertsOfflineException()), l10n.expertOffline);
        expect(subscriptionActionErrorText(l10n, const ApiException(ApiErrorKind.timeout)), l10n.expertOffline);
        expect(subscriptionActionErrorText(l10n, apiError(500)), l10n.expertActionFailed);
      }
    });
  });

  group('ExpertSubscriptionsViewModel', () {
    late FakeExpertSubscriptionsRepository repo;
    late ProviderContainer container;

    ProviderContainer make(List<Map<String, Object?>> rows) {
      repo = FakeExpertSubscriptionsRepository(rows: rows);
      final c = ProviderContainer(overrides: [
        connectivityOverride(),
        expertSubscriptionsRepositoryProvider.overrideWithValue(repo),
      ]);
      addTearDown(c.dispose);
      return c;
    }

    ExpertSubscriptionsViewModel vm() => container.read(expertSubscriptionsProvider.notifier);
    Future<Map<String, ExpertSubscription>> load() => container.read(expertSubscriptionsProvider.future);

    test('none / trialing / active / past_due / canceled at period end / ended: newest per expert wins', () async {
      container = make([
        fakeSubscriptionRow(id: 'a', expertId: 'e-trial', status: 'trialing'),
        fakeSubscriptionRow(id: 'b', expertId: 'e-active', status: 'active'),
        fakeSubscriptionRow(id: 'c', expertId: 'e-due', status: 'past_due', graceEndsAt: DateTime.utc(2026, 12, 14)),
        fakeSubscriptionRow(id: 'd', expertId: 'e-ending', cancelAtPeriodEnd: true),
        fakeSubscriptionRow(id: 'e', expertId: 'e-ended', status: 'expired'),
        fakeSubscriptionRow(id: 'f', expertId: 'e-active', status: 'canceled'), // أقدم: بينتجاهل
      ]);
      final map = await load();
      expect(map['none'], isNull);
      expect(map['e-trial']!.status, SubscriptionStatus.trialing);
      expect(map['e-active']!.id, 'b');
      expect(map['e-due']!.isEntitled, isTrue);
      expect(map['e-ending']!.isEntitled && map['e-ending']!.cancelAtPeriodEnd, isTrue);
      expect(map['e-ended']!.isEntitled, isFalse);
    });

    test('refresh: two at once = one GET; a failed refresh keeps the last state', () async {
      container = make([fakeSubscriptionRow()]);
      await load();
      expect(repo.mineCalls, 1);
      repo.mineGate = Completer<void>();
      final a = vm().refresh();
      final b = vm().refresh();
      repo.mineGate!.complete();
      expect(await a, isTrue);
      expect(await b, isTrue);
      expect(repo.mineCalls, 2);
      repo.mineGate = null;
      repo.mineError = const ApiException(ApiErrorKind.network);
      expect(await vm().refresh(), isFalse);
      expect(container.read(expertSubscriptionsProvider).requireValue[kLinaId], isNotNull);
    });

    test('checkout: a double tap sends one request; offline sends nothing', () async {
      container = make([]);
      await load();
      final plan = expertFromJson(Json(fakeExpertRows().first))!.plan!;
      repo.checkoutGate = Completer<void>();
      final first = vm().checkout(kLinaId, plan);
      expect(await vm().checkout(kLinaId, plan), isNull);
      repo.checkoutGate!.complete();
      expect((await first)!.id, 'chk-1');
      expect(repo.checkoutPlanIds, ['plan-lina']);

      container.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      await expectLater(vm().checkout(kLinaId, plan), throwsA(isA<ExpertsOfflineException>()));
      expect(repo.checkoutPlanIds, hasLength(1));
    });

    test('checkout 409 (already subscribed) reads the status again before the error', () async {
      container = make([]);
      await load();
      repo.checkoutError = apiError(409);
      repo.grant(kLinaId); // الخادم عنده اشتراك
      final plan = expertFromJson(Json(fakeExpertRows().first))!.plan!;
      await expectLater(vm().checkout(kLinaId, plan), throwsA(isA<ApiException>()));
      expect(repo.mineCalls, 2);
      expect(container.read(expertSubscriptionsProvider).requireValue[kLinaId]?.isEntitled, isTrue);
    });

    test('cancel → ends at period end (still entitled); resume → renews again; double taps send one', () async {
      container = make([fakeSubscriptionRow()]);
      await load();
      final first = vm().cancel(kLinaId);
      expect(await vm().cancel(kLinaId), isNull);
      final canceled = (await first)!;
      expect(canceled.cancelAtPeriodEnd, isTrue);
      expect(canceled.isEntitled, isTrue);
      expect(await vm().cancel(kLinaId), isNull, reason: 'already canceled');
      expect(repo.cancelIds, ['sub-$kLinaId']);

      final resumed = (await vm().resume(kLinaId))!;
      expect(resumed.cancelAtPeriodEnd, isFalse);
      expect(repo.resumeIds, hasLength(1));
      expect(await vm().resume(kLinaId), isNull, reason: 'not canceled');
    });

    test('cancel: not subscribed → null; offline → nothing sent; 409 → status read again', () async {
      container = make([fakeSubscriptionRow(status: 'expired')]);
      await load();
      expect(await vm().cancel(kLinaId), isNull);
      expect(await vm().cancel('nobody'), isNull);

      container = make([fakeSubscriptionRow()]);
      await load();
      container.read(networkStatusProvider.notifier).set(NetworkStatus.offline);
      await expectLater(vm().cancel(kLinaId), throwsA(isA<ExpertsOfflineException>()));
      expect(repo.cancelIds, isEmpty);
      container.read(networkStatusProvider.notifier).set(NetworkStatus.online);

      repo.changeError = apiError(409);
      await expectLater(vm().cancel(kLinaId), throwsA(isA<ApiException>()));
      expect(repo.mineCalls, 2);
    });

    test('an account switch builds a new repository (status per account)', () async {
      var built = 0;
      final c = ProviderContainer(overrides: [
        connectivityOverride(),
        expertSubscriptionsRepositoryProvider.overrideWith((ref) {
          built++;
          return FakeExpertSubscriptionsRepository(rows: [fakeSubscriptionRow()]);
        }),
      ]);
      addTearDown(c.dispose);
      await c.read(expertSubscriptionsProvider.future);
      c.invalidate(expertSubscriptionsRepositoryProvider);
      await c.read(expertSubscriptionsProvider.future);
      expect(built, 2);
    });
  });
}
