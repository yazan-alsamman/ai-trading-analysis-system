import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../features/auth/auth_state.dart';
import '../storage/preferences_provider.dart';
import 'database_providers.dart';

/// H5b: صاحب الصفوف الخاصة بمستخدم بالكاش (معرّف الحساب الداخل، `''` = ما
/// في حدا داخل = ما في حفظ ولا قراءة لشي خاص). الـ decorators بيعيدوا البناء
/// لما يتغيّر، فحساب تاني ما بيشوف ولا صف من الأول.
final cacheOwnerProvider = Provider<String>((ref) {
  try {
    return switch (ref.watch(authStateProvider)) {
      SignedIn(:final user) => user.id,
      SignedOut() => '',
    };
  } on Object {
    // container بدون جلسة (اختبارات بدون تخزين) = ما في حدا داخل
    return '';
  }
});

/// H5c: بيمسح الصفوف الخاصة بالمستخدم (قائمة Signals والمطلوبة، الإشعارات).
/// `TradingApp` بيبقيه شغّال.
/// - طلع (تسجيل خروج أو نهاية الجلسة): كل الصفوف الخاصة.
/// - حساب داخل (أول قراءة بعد الإقلاع، دخول بعد خروج، أو حساب تاني بدون
///   خروج نظيف): كل صف مش إلو.
/// - `''` بأول الإقلاع (الجلسة لسّا عم تنقرأ) ما بيمسح شي.
final userCacheGuardProvider = Provider<void>((ref) {
  ref.listen<String>(
    cacheOwnerProvider,
    (previous, next) {
      // قبل ما الـ providers (يلي بتراقب الحساب) تنبنى من جديد: متزامن
      scopeAccountPrefs(ref, previous: previous, next: next);
      // MOBILE-TRADER-REPORT: خروج (أو حساب تاني بلا خروج نظيف) = تقارير الحساب
      // يلي طلع بتنمسح من الجهاز
      if (previous != null && previous.isNotEmpty && previous != next) {
        unawaited(clearSavedTraderReports(ref, previous));
      }
      if (next.isNotEmpty) {
        unawaited(clearUserCache(ref, keep: next));
      } else if (previous != null && previous.isNotEmpty) {
        unawaited(clearUserCache(ref));
      }
    },
    fireImmediately: true,
  );
});

/// H5d: بيانات محلية لكل حساب (الجهاز بيحتفظ بنسخة الحساب الداخل بس). G1: كلها
/// مفاتيح قديمة ما عاد تنكتب (بتنمسح بس). الإعدادات (الثيم، اللغة، Low data)
/// للجهاز. R9: حدود المخاطرة عالخادم (المفتاح القديم بينمسح عند الإقلاع).
const List<String> kAccountPrefsKeys = [
  // G1: الاستراتيجية المحفوظة، مساحات العمل، التنبيهات المحلية (انحذفوا)
  ...kLegacyG1Keys,
  // R8: اشتراكات الخبراء المحاكاة القديمة (انحذفت؛ المفتاح بينمسح بس)
  kLegacyExpertSubscriptionsKey,
  // R6d: الصندوق المحاكى وربط Telegram المحاكى والتفضيلات المحلية (انحذفوا؛
  // المفاتيح القديمة بتنمسح بس)
  ...kLegacyNotificationKeys,
  // R7c: آخر استراتيجية / إعدادات / إطار / فترة بمختبر الاستراتيجيات
  kStrategyLabPrefsKey,
];

/// R7c: إعدادات مختبر الاستراتيجيات المحفوظة (JSON)
const String kStrategyLabPrefsKey = 'strategy_lab';

/// R6d: مفاتيح قديمة (قبل R6d) ما عاد تنكتب: إشعارات التنبيهات المحاكاة، ربط
/// Telegram المحاكى، تفضيلات الإشعارات المحلية
const List<String> kLegacyNotificationKeys = ['alert_notifications', 'telegram_link', 'notification_preferences'];

/// G1: مفاتيح الميزات المحذوفة (الاستراتيجية المحفوظة، مساحات العمل، التنبيهات
/// المحلية على الأزواج المحاكاة) - ما عاد تنكتب
const List<String> kLegacyG1Keys = ['signal_profile', 'workspaces', 'workspaces_active', 'price_alerts'];

/// G1: علامة إنو تنظيف بقايا المحاكاة صار (مرة وحدة لكل تثبيت)
const String kG1CleanupDoneKey = 'g1_sim_cleanup_done';

/// G1 (2026-12-13): مرة وحدة بعد التحديث بيمسح شو تركت الأزواج المحاكاة عالجهاز:
/// صفوف Drift بمفتاح `sim:` (أسعار، شموع، أوقاتهن) والإشارات المحاكاة المحفوظة،
/// ومفاتيح الميزات المحذوفة ([kLegacyG1Keys]). بلا تغيير بالجداول. `TradingApp`
/// بيشغّله؛ فشل = بيرجع يجرّب بالإقلاع الجاي (العلامة ما بتنكتب).
final legacySimCleanupProvider = FutureProvider<void>((ref) async {
  final SharedPreferences prefs;
  try {
    prefs = ref.read(sharedPreferencesProvider);
  } on Object {
    return;
  }
  if (prefs.getBool(kG1CleanupDoneKey) ?? false) return;
  try {
    await ref.read(appDatabaseProvider).run((db) => db.clearLegacySimRows());
  } catch (error) {
    debugPrint('LegacySimCleanup: failed, retried on the next start: $error');
    return;
  }
  for (final key in kLegacyG1Keys) {
    await prefs.remove(key);
  }
  await prefs.setBool(kG1CleanupDoneKey, true);
});

/// R9: حدود المخاطرة يلي كانت محفوظة عالجهاز (قبل R9؛ صارت `/me/risk-profile`)
const String kLegacyRiskLimitsKey = 'risk_limits';

/// R9 (2026-12-13): مرة وحدة بيمسح القيم المحلية القديمة لحدود المخاطرة. ما بتنرفع
/// للخادم (الخادم هو المصدر، والمستخدم بيحدّدها من جديد). بلا علامة: المسح
/// بلا مفتاح ما بيعمل شي، فالإقلاع الجاي ما بيكلّف شي.
final legacyRiskLimitsCleanupProvider = FutureProvider<void>((ref) async {
  final SharedPreferences prefs;
  try {
    prefs = ref.read(sharedPreferencesProvider);
  } on Object {
    return;
  }
  if (prefs.containsKey(kLegacyRiskLimitsKey)) await prefs.remove(kLegacyRiskLimitsKey);
});

/// R8: مفتاح الاشتراكات المحاكاة (قبل R8) - ما عاد ينكتب، بينمسح مع حساب تاني
const String kLegacyExpertSubscriptionsKey = 'expert_subscriptions';

/// لمين البيانات المحلية بـ [kAccountPrefsKeys]
const String kAccountPrefsOwnerKey = 'account_prefs_owner';

/// خروج = بتنمسح؛ دخول حساب تاني غير صاحبها = بتنمسح؛ ما إلها صاحب (قبل H5d)
/// = بتصير للحساب الداخل. متزامن (ذاكرة SharedPreferences بتتحدّث فورًا).
void scopeAccountPrefs(Ref ref, {required String? previous, required String next}) {
  final SharedPreferences prefs;
  try {
    prefs = ref.read(sharedPreferencesProvider);
  } on Object {
    return;
  }
  void clear() {
    for (final key in kAccountPrefsKeys) {
      unawaited(prefs.remove(key));
    }
  }

  if (next.isEmpty) {
    if (previous == null || previous.isEmpty) return;
    clear();
    unawaited(prefs.remove(kAccountPrefsOwnerKey));
    return;
  }
  final owner = prefs.getString(kAccountPrefsOwnerKey);
  if (owner != null && owner != next) clear();
  if (owner != next) unawaited(prefs.setString(kAccountPrefsOwnerKey, next));
}

/// بيمسح الصفوف الخاصة بالمستخدمين (غير [keep]) - خطأ كاش بينبلع: القراءة
/// أصلًا بمعرّف الحساب
Future<void> clearUserCache(Ref ref, {String? keep}) async {
  try {
    await ref.read(appDatabaseProvider).run((db) => db.clearUserRows(keep: keep));
  } catch (error) {
    debugPrint('UserCacheGuard: clear failed: $error');
  }
}

/// MOBILE-TRADER-REPORT: بيمسح تقارير المتداول المحفوظة لـ [owner] (قاعدتها
/// المنفصلة). خطأ بينبلع: القراءة أصلًا بمعرّف الحساب.
Future<void> clearSavedTraderReports(Ref ref, String owner) async {
  try {
    await ref.read(savedReportsRepositoryProvider).deleteAllForOwner(owner);
  } catch (error) {
    debugPrint('UserCacheGuard: saved trader reports clear failed (${error.runtimeType})');
  }
}

/// H5c: الحساب لسّا [owner]؟ (كتابة متأخرة: جواب وصل بعد الخروج ما بينحفظ)
bool Function() ownerStillCurrent(Ref ref, String owner) => () {
      try {
        return ref.read(cacheOwnerProvider) == owner;
      } on Object {
        return false;
      }
    };
