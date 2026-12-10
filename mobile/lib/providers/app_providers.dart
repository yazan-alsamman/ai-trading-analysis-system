import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../controllers/auth_controller.dart';
import '../core/network/api_config.dart';
import '../core/network/api_providers.dart';
import '../features/auth/data/auth_api.dart';
import '../features/auth/data/session_store.dart';
import '../services/secure_storage_service.dart';

// ═══════════════════════════════════════════════════════════
// App Providers - متحكمات/مصادر مشتركة لكل التطبيق (Root-level)
// ═══════════════════════════════════════════════════════════
//
// معادل [MultiProvider] القديم بملف main.dart (مرحلة Provider). كل
// Provider هون بيبقى حي طول عمر التطبيق (ما إلها autoDispose)، بنفس
// سلوك الـ ChangeNotifierProvider الجذرية القديمة.
//
// الاستخدام من داخل الشاشات:
// - قراءة + استماع للتغييرات: `ref.watch(authControllerProvider)`
// - قراءة مرة وحدة (بدون استماع)، عادة لتنفيذ أمر: `ref.read(authControllerProvider)`
//   (بيرجع الـ Notifier نفسه، فينفع تنادي عليه الدوال مباشرة، بنفس
//   شكل `context.read<AuthController>()` بمرحلة Provider)

/// خدمة التخزين الآمن - instance واحدة مشتركة (ما في داعي لأكتر من
/// وحدة، ولا هي ChangeNotifier أصلاً - بس Provider عادي)
final secureStorageServiceProvider = Provider<SecureStorageService>(
  (ref) => SecureStorageService(),
);

/// متحكم المصادقة - تسجيل دخول / تسجيل / خروج / تعديل بروفايل / كلمة مرور
final ChangeNotifierProvider<AuthController> authControllerProvider = ChangeNotifierProvider<AuthController>(
  (ref) => AuthController(
    sessionStore: ref.read(sessionStoreProvider),
    // E1: USE_REAL_API فيها auth → /auth/login. بيتقرا وقت الدخول (apiClientProvider
    // بيقرا هالـ provider لما الـ refresh ينرفض، فما في حلقة وقت البناء)
    authApi: ref.read(useRealApiProvider(ApiFeature.auth)) ? () => AuthApi(ref.read(apiClientProvider), tokens: ref.read(tokenStoreProvider)) : null,
  ),
);
