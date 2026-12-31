import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import '../../community/models/expert_plan.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-EXPERT-STUDIO: بيانات استوديو الخبير (docs/subscriptions.md §1، §7؛
// backend/app/schemas/experts.py). المدفوعات تجريبية بس: ولا مال حقيقي.
// ═══════════════════════════════════════════════════════════

/// `HEADLINE_MAX` / `BIO_MAX` (backend/app/models/expert.py)
const int kExpertHeadlineMax = 120;
const int kExpertBioMax = 5000;
const int kExpertResponseHintMax = 60;

/// `MARKETS` / `LANGUAGE_CODES` بنفس الترتيب
const List<String> kExpertMarkets = ['crypto', 'forex', 'gold', 'commodities', 'stocks', 'indices'];
const List<String> kExpertLanguages = ['ar', 'en', 'fr', 'de', 'es', 'tr'];

/// `MAX_ACTIVE_PLANS`
const int kMaxActivePlans = 3;

/// خطة: الاسم ≤ 60، الوصف ≤ 1000، السعر 0–100,000 بمنزلتين، التجربة 0–30 يوم
const int kPlanNameMax = 60;
const int kPlanDescriptionMax = 1000;
const double kPlanPriceMax = 100000;
const int kPlanTrialMax = 30;
const List<String> kPlanCurrencies = ['USD', 'EUR'];

/// `ExpertProfileRead` (= جسم `ExpertProfileIn` للـ PUT)
@immutable
final class ExpertOwnProfile {
  const ExpertOwnProfile({
    this.headline = '',
    this.bio = '',
    this.markets = const [],
    this.languages = const [],
    this.chatEnabled = true,
    this.responseTimeHint,
    this.isListed = true,
    this.updatedAt,
  });

  final String headline;
  final String bio;
  final List<String> markets;
  final List<String> languages;
  final bool chatEnabled;
  final String? responseTimeHint;
  final bool isListed;
  final DateTime? updatedAt;

  static ExpertOwnProfile? fromJson(Object? raw) {
    final json = Json.from(raw);
    if (json == null) return null;
    List<String> codes(String key, List<String> known) {
      final v = json.raw[key];
      if (v is! List) return const [];
      return [for (final code in known) if (v.contains(code)) code];
    }

    final hint = json.string('response_time_hint')?.trim();
    return ExpertOwnProfile(
      headline: json.string('headline') ?? '',
      bio: json.string('bio') ?? '',
      markets: codes('markets', kExpertMarkets),
      languages: codes('languages', kExpertLanguages),
      chatEnabled: json.boolean('chat_enabled') ?? true,
      responseTimeHint: hint == null || hint.isEmpty ? null : hint,
      isListed: json.boolean('is_listed') ?? true,
      updatedAt: json.dateTime('updated_at'),
    );
  }

  /// `PUT /me/expert-profile` بيستبدل كل الحقول: منبعتها كلها
  Map<String, Object?> toJson() => {
        'headline': headline.trim(),
        'bio': bio.trim(),
        'markets': markets,
        'languages': languages,
        'chat_enabled': chatEnabled,
        'response_time_hint': (responseTimeHint?.trim().isEmpty ?? true) ? null : responseTimeHint!.trim(),
        'is_listed': isListed,
      };
}

/// خطة جديدة / تعديل خطة
@immutable
final class PlanDraft {
  const PlanDraft({
    required this.name,
    required this.price,
    this.description = '',
    this.currency = 'USD',
    this.interval = PlanInterval.month,
    this.trialDays = 0,
    this.perks = const {'premium_posts': true, 'chat': true, 'signals_feed': false},
    this.isActive = true,
  });

  final String name;
  final String description;

  /// "29.00" (Decimal كنص متل الخادم)
  final String price;
  final String currency;
  final PlanInterval interval;
  final int trialDays;
  final Map<String, bool> perks;
  final bool isActive;

  /// `POST /me/plans` (`PlanIn`)
  Map<String, Object?> createBody() => {
        'name': name.trim(),
        'description': description.trim(),
        'price': price,
        'currency': currency,
        'interval': interval.name,
        'trial_days': trialDays,
        'perks': {for (final key in kPlanPerkOrder) key: perks[key] ?? false},
        'is_active': isActive,
      };

  /// `PATCH /me/plans/{id}` (`PlanUpdate`): الحقول يلي تغيّرت بس، ولا مرة
  /// `currency` / `interval` (ما بيتغيّروا بعد الإنشاء)
  Map<String, Object?> patchBody(ExpertPlan before) {
    final perksNow = {for (final key in kPlanPerkOrder) key: perks[key] ?? false};
    final perksBefore = {for (final key in kPlanPerkOrder) key: before.perks?[key] ?? false};
    final priceNow = double.tryParse(price);
    return {
      if (name.trim() != before.name) 'name': name.trim(),
      if (description.trim() != before.description) 'description': description.trim(),
      if (priceNow == null || (priceNow - before.price).abs() > 0.004) 'price': price,
      if (trialDays != before.trialDays) 'trial_days': trialDays,
      if (!mapEquals(perksNow, perksBefore)) 'perks': perksNow,
      if (isActive != before.isActive) 'is_active': isActive,
    };
  }

  static PlanDraft from(ExpertPlan plan) => PlanDraft(
        name: plan.name,
        description: plan.description,
        price: plan.price.toStringAsFixed(2),
        currency: plan.currency,
        interval: plan.interval,
        trialDays: plan.trialDays,
        perks: {for (final key in kPlanPerkOrder) key: plan.perks?[key] ?? false},
        isActive: plan.isActive,
      );
}

/// "29" / "29.5" / "29.50" → "29.00"؛ null = مش سعر صالح (0–100,000، منزلتين)
String? normalizePlanPrice(String input) {
  final text = input.trim().replaceAll(',', '');
  if (!RegExp(r'^\d{1,6}(\.\d{1,2})?$').hasMatch(text)) return null;
  final value = double.parse(text);
  if (value < 0 || value > kPlanPriceMax) return null;
  return value.toStringAsFixed(2);
}

/// `MonthRevenue`
@immutable
final class EarningsMonth {
  const EarningsMonth({required this.month, required this.gross, required this.fee, required this.net, required this.refunded, required this.invoices});

  /// "2026-10"
  final String month;
  final double gross;
  final double fee;
  final double net;
  final double refunded;
  final int invoices;
}

/// `EarningsInvoice` (اسم المشترك المعروض بس)
@immutable
final class EarningsInvoice {
  const EarningsInvoice({
    required this.number,
    required this.amount,
    required this.currency,
    required this.status,
    required this.subscriber,
    required this.plan,
    required this.createdAt,
    this.net,
    this.paidAt,
  });

  final String number;
  final double amount;
  final String currency;
  final String status;
  final String subscriber;
  final String plan;
  final double? net;
  final DateTime? paidAt;
  final DateTime createdAt;
}

/// `EarningsRead` (§7). كل المبالغ تجريبية.
@immutable
final class ExpertEarnings {
  const ExpertEarnings({
    required this.currency,
    required this.platformFeePct,
    required this.activeSubscribers,
    required this.mrr,
    required this.ended30d,
    this.churn30dPct,
    this.byStatus = const {},
    this.months = const [],
    this.recentInvoices = const [],
  });

  final String currency;
  final double platformFeePct;
  final int activeSubscribers;
  final Map<String, int> byStatus;
  final double mrr;
  final double? churn30dPct;
  final int ended30d;

  /// آخر 12 شهر (بالترتيب يلي إجا من الخادم)
  final List<EarningsMonth> months;
  final List<EarningsInvoice> recentInvoices;

  static ExpertEarnings? fromJson(Object? raw) {
    final json = Json.from(raw);
    if (json == null) return null;
    final currency = json.string('currency')?.trim();
    final mrr = json.number('mrr');
    if (currency == null || currency.isEmpty || mrr == null) return null;
    final statuses = json.object('by_status');
    return ExpertEarnings(
      currency: currency,
      platformFeePct: json.number('platform_fee_pct') ?? 0,
      activeSubscribers: json.integer('active_subscribers') ?? 0,
      byStatus: {
        if (statuses != null)
          for (final key in statuses.raw.keys)
            if (statuses.integer(key) case final n?) key: n,
      },
      mrr: mrr,
      churn30dPct: json.number('churn_30d_pct'),
      ended30d: json.integer('ended_30d') ?? 0,
      months: mapValid(json.objects('months'), (m) {
        final month = m.string('month');
        if (month == null || month.isEmpty) return null;
        return EarningsMonth(
          month: month,
          gross: m.number('gross') ?? 0,
          fee: m.number('platform_fee') ?? 0,
          net: m.number('net') ?? 0,
          refunded: m.number('refunded') ?? 0,
          invoices: m.integer('invoices') ?? 0,
        );
      }),
      recentInvoices: mapValid(json.objects('recent_invoices'), (i) {
        final number = i.string('number');
        final amount = i.number('amount');
        final created = i.dateTime('created_at');
        if (number == null || amount == null || created == null) return null;
        return EarningsInvoice(
          number: number,
          amount: amount,
          currency: i.string('currency') ?? currency,
          status: i.string('status') ?? '',
          subscriber: i.string('subscriber') ?? '',
          plan: i.string('plan') ?? '',
          net: i.number('net'),
          paidAt: i.dateTime('paid_at'),
          createdAt: created,
        );
      }),
    );
  }
}
