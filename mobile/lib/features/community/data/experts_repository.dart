import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_page.dart';
import '../../../core/network/api_providers.dart';
import '../models/expert.dart';
import '../models/expert_plan.dart';

// ═══════════════════════════════════════════════════════════
// الخبراء (R8): الخادم دايمًا (D0 2: ما إلهم بُعد أداة، المحاكاة انحذفت)
// ═══════════════════════════════════════════════════════════
//
// `GET /experts?limit&offset` → `Page[ExpertCard]` (الأكتر مشتركين أول).
// `language` / `market` / `q` بالخادم **فلاتر** (لغة الخبير، مش لغة النص):
// ما منبعتها، كل الخبراء بيبيّنوا بأي لغة واجهة.
// `GET /experts/{id}` → `ExpertDetail` (+ `plans` الفعّالة، `entitlements` تبع
// المتصل). `is_subscribed` بينتجاهل: حالة الاشتراك من `GET /me/subscriptions` بس.

abstract interface class ExpertsRepository {
  /// صفحة من القائمة (عنصر ما بينقرا بينشال بهدوء)
  Future<ApiPage<Expert>> page({required int offset});

  /// ملف واحد. null = مش موجود (404).
  Future<Expert?> detail(String expertId);
}

PlanInterval? _interval(String? value) => switch (value) {
      'month' => PlanInterval.month,
      'year' => PlanInterval.year,
      _ => null,
    };

/// `PlanRead` (أو `PlanBrief` بدون perks) → domain (null لو ناقص، أو موقوف إلا مع
/// [includeInactive]: خطط الخبير نفسه بلوحته)
ExpertPlan? expertPlanFromJson(Json json, {bool includeInactive = false}) {
  final id = json.string('id');
  final name = json.string('name')?.trim();
  final price = json.number('price');
  final currency = json.string('currency')?.trim();
  final interval = _interval(json.string('interval'));
  if (id == null ||
      id.isEmpty ||
      name == null ||
      name.isEmpty ||
      price == null ||
      price < 0 ||
      currency == null ||
      currency.isEmpty ||
      interval == null) {
    return null;
  }
  final active = json.boolean('is_active') ?? true;
  if (!active && !includeInactive) return null;
  final perks = json.object('perks');
  return ExpertPlan(
    id: id,
    name: name,
    description: json.string('description')?.trim() ?? '',
    price: price,
    currency: currency,
    interval: interval,
    trialDays: (json.integer('trial_days') ?? 0).clamp(0, 30),
    // بدون perks (`PlanBrief`) = null: ما منخترع مزايا
    perks: perks == null
        ? null
        : {
            for (final e in perks.raw.entries)
              if (e.value is bool) e.key: e.value! as bool,
          },
    isActive: active,
  );
}

/// `ExpertCard` / `ExpertDetail` → domain (null لو ناقص: بلا id أو اسم).
/// فئات أسواق ولغات ما منعرفها بتنشال؛ `specialties` و `rating` ما بينقروا.
Expert? expertFromJson(Json json) {
  List<String> strings(String key) => switch (json.raw[key]) {
        final List<Object?> list => [
            for (final v in list)
              if (v is String && v.trim().isNotEmpty) v.trim()
          ],
        _ => const [],
      };
  final id = json.string('id')?.trim();
  final name = json.string('display_name')?.trim();
  if (id == null || id.isEmpty || name == null || name.isEmpty) return null;
  final detailed = json.raw['plans'] is List;
  final List<ExpertPlan> plans;
  if (detailed) {
    plans = mapValid(json.objects('plans'), expertPlanFromJson)..sort((a, b) => a.price.compareTo(b.price));
  } else {
    final cheapest = json.object('cheapest_plan');
    final plan = cheapest == null ? null : expertPlanFromJson(cheapest);
    plans = [if (plan != null) plan];
  }
  final hint = json.string('response_time_hint')?.trim();
  final entitlements = json.object('entitlements');
  return Expert(
    id: id,
    name: name,
    headline: json.string('headline')?.trim() ?? '',
    markets: {
      for (final m in strings('markets'))
        if (ExpertMarket.fromApi(m) case final market?) market,
    }.toList(),
    languages: {
      for (final l in strings('languages'))
        if (ExpertLanguage.fromApi(l) case final language?) language,
    }.toList(),
    responseTimeHint: hint == null || hint.isEmpty ? null : hint,
    bio: json.string('bio')?.trim() ?? '',
    subscribersCount: (json.integer('subscribers_count') ?? 0).clamp(0, 1 << 31),
    chatEnabled: json.boolean('chat_enabled') ?? false,
    plans: plans,
    entitlements: {
      if (entitlements != null)
        for (final e in entitlements.raw.entries)
          if (e.value is bool) e.key: e.value! as bool,
    },
    detailed: detailed,
  );
}

/// `Page[ExpertCard]` → صفحة (null = الجسم مش صفحة)
ApiPage<Expert>? parseExpertsPage(Object? raw) => ApiPage.fromJson(raw, expertFromJson);

final class ApiExpertsRepository implements ExpertsRepository {
  ApiExpertsRepository(this._client, {this.pageSize = 20});

  final ApiClient _client;

  /// الخادم: 1–50، الافتراضي 20
  final int pageSize;

  @override
  Future<ApiPage<Expert>> page({required int offset}) => _client.get<ApiPage<Expert>>(
        '/experts',
        query: {'limit': pageSize, 'offset': offset < 0 ? 0 : offset},
        decode: (raw) =>
            parseExpertsPage(raw) ?? (throw const ApiException(ApiErrorKind.server, message: 'Experts page not readable')),
      );

  @override
  Future<Expert?> detail(String expertId) async {
    try {
      return await _client.get<Expert>(
        '/experts/${Uri.encodeComponent(expertId)}',
        decode: (raw) => switch (Json.from(raw)) {
          final json? => expertFromJson(json),
          null => null,
        } ??
            (throw const ApiException(ApiErrorKind.server, message: 'Expert not readable')),
      );
    } on ApiException catch (e) {
      // 404 = مش موجود؛ 422 = معرّف مش UUID (ما في ملف بهالمعرّف)
      if (e.kind == ApiErrorKind.notFound || e.statusCode == 422) return null;
      rethrow;
    }
  }
}

/// حساب تاني = مستودع جديد (الحالة والـ entitlements تبع المتصل)
final expertsRepositoryProvider = Provider<ExpertsRepository>((ref) {
  ref.watch(cacheOwnerProvider);
  return ApiExpertsRepository(ref.watch(apiClientProvider));
});

/// ملف خبير بالتفاصيل (null = مش موجود). بيضل 5 دقايق بعد آخر مستمع (منشورات
/// مقفولة لنفس الخبير ما بتعيد الطلب)؛ السحب للتحديث / بعد الدفع = invalidate.
final expertDetailProvider = FutureProvider.autoDispose.family<Expert?, String>((ref, expertId) async {
  final link = ref.keepAlive();
  Timer? timer;
  ref.onCancel(() => timer = Timer(const Duration(minutes: 5), link.close));
  ref.onResume(() => timer?.cancel());
  ref.onDispose(() => timer?.cancel());
  return ref.watch(expertsRepositoryProvider).detail(expertId);
});

/// خبير بمعرّفه (شاشة المحادثة، R6c) - `AsyncData(null)` = مش موجود
final expertByIdProvider = Provider.autoDispose.family<AsyncValue<Expert?>, String>(
  (ref, id) => ref.watch(expertDetailProvider(id)),
);
