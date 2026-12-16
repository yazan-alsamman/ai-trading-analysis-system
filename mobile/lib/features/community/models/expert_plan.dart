import 'package:flutter/foundation.dart';

/// مدة الدفعة (`PlanInterval` بالـ backend)
enum PlanInterval { month, year }

/// خطة اشتراك عند خبير (`PlanRead` بـ backend/app/schemas/experts.py)
@immutable
final class ExpertPlan {
  const ExpertPlan({
    required this.id,
    required this.name,
    required this.price,
    required this.currency,
    required this.interval,
    this.description = '',
    this.trialDays = 0,
    this.perks,
    this.isActive = true,
  });

  final String id;
  final String name;
  final String description;

  /// السعر لكل [interval] (الـ backend بيبعته Decimal كنص "19.00")
  final double price;
  final String currency;
  final PlanInterval interval;
  final int trialDays;

  /// `perks` (`PlanRead`): `premium_posts` / `chat` / `signals_feed`.
  /// null = الخادم ما بعتها (`PlanBrief` بالقائمة): ما منخترع مزايا أبدًا.
  final Map<String, bool>? perks;

  /// `is_active` (R6c: خطط الخبير نفسه من `GET /me/plans` فيها الموقوفة كمان؛
  /// الملف العام بيعرض الفعّالة بس)
  final bool isActive;

  bool hasPerk(String perk) => perks?[perk] ?? false;

  /// المحادثة جزء من الخطة (الـ backend بيرجع 403 على `POST /conversations` بدونها)
  bool get includesChat => perks?['chat'] ?? false;

  /// المزايا المفعّلة بالترتيب الثابت (فاضية = ما في قائمة)
  List<String> get enabledPerks => [
        for (final key in kPlanPerkOrder)
          if (perks?[key] ?? false) key,
      ];
}

/// ترتيب المزايا يلي منعرفها (مفتاح تاني من الخادم ما بينعرض)
const kPlanPerkOrder = ['premium_posts', 'chat', 'signals_feed'];
