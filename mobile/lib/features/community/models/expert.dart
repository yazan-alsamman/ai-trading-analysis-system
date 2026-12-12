import 'package:flutter/foundation.dart';

import 'expert_plan.dart';

/// فئة سوق بملف الخبير (`markets` بـ `PUT /me/expert-profile`): فئات، مش رموز.
/// قيمة ما منعرفها بتنشال بهدوء.
enum ExpertMarket {
  forex,
  gold,
  commodities,
  crypto,
  stocks,
  indices;

  static ExpertMarket? fromApi(String? value) {
    final v = value?.trim().toLowerCase();
    for (final m in values) {
      if (m.name == v) return m;
    }
    return null;
  }
}

/// لغة الخبير (`languages`: رموز `ar`, `en`, `fr`, `de`, `es`, `tr`) - الاسم
/// بيترجم بالتطبيق؛ رمز ما منعرفه بينشال.
enum ExpertLanguage {
  ar,
  en,
  fr,
  de,
  es,
  tr;

  static ExpertLanguage? fromApi(String? value) {
    final v = value?.trim().toLowerCase();
    for (final l in values) {
      if (l.name == v) return l;
    }
    return null;
  }
}

/// خبير (`ExpertCard` بالقائمة، `ExpertDetail` بالتفاصيل). الحقول يلي الخادم
/// بيرجعها بس: ما في تخصصات (ما في حقل) ولا تقييم (`rating` دايمًا null).
@immutable
final class Expert {
  const Expert({
    required this.id,
    required this.name,
    required this.headline,
    this.markets = const [],
    this.languages = const [],
    this.responseTimeHint,
    this.bio = '',
    this.subscribersCount = 0,
    this.chatEnabled = false,
    this.plans = const [],
    this.entitlements = const {},
    this.detailed = false,
  });

  /// `id` = معرّف حساب الخبير (نفس `author.id` بمنشوراته)
  final String id;

  /// `display_name`
  final String name;

  /// `headline` (ممكن يكون فاضي)
  final String headline;
  final List<ExpertMarket> markets;
  final List<ExpertLanguage> languages;

  /// `response_time_hint` (null = ما في)
  final String? responseTimeHint;

  /// `bio` (التفاصيل بس، Markdown عالخادم → نص عادي بالعرض). فاضي = ما في.
  final String bio;

  /// `subscribers_count` (0 = ما بينعرض)
  final int subscribersCount;

  /// `chat_enabled` (R6c: المحادثة بس لما مفعّلة عند الخبير)
  final bool chatEnabled;

  /// الخطط الفعّالة، الأرخص أول. بالقائمة = `cheapest_plan` بس.
  final List<ExpertPlan> plans;

  /// `entitlements` تبع المتصل (التفاصيل بس): `premium_posts` / `chat` / `signals_feed`
  final Map<String, bool> entitlements;

  /// جاي من `GET /experts/{id}` (فيه كل الخطط)
  final bool detailed;

  /// الخطة الأرخص (null = ما في خطة، ما في اشتراك)
  ExpertPlan? get plan => plans.isEmpty ? null : plans.first;

  /// R6c: الخطط يلي فيها [perk] (`chat` / `signals_feed`)، الأرخص أول
  List<ExpertPlan> plansWith(String perk) => [
        for (final p in plans)
          if (p.hasPerk(perk)) p,
      ];
}
