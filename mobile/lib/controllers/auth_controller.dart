import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:image_picker/image_picker.dart';

import '../core/network/token_store.dart';
import '../core/platform/single_pick.dart';
import '../features/auth/data/auth_api.dart';
import '../features/auth/data/session_store.dart';
import '../models/user_model.dart';

// ═══════════════════════════════════════════════════════════
// Auth Status Enum - حالات المصادقة
// ═══════════════════════════════════════════════════════════

/// حالات عملية المصادقة
enum AuthStatus {
  /// الحالة الأولية - لم يتم البدء بعد
  idle,

  /// جاري التحميل - في انتظار الاستجابة
  loading,

  /// نجحت العملية
  success,

  /// فشلت العملية
  failure,
}

// ═══════════════════════════════════════════════════════════
// Auth Controller - متحكم المصادقة (R3: دايمًا على الخادم الحقيقي)
// ═══════════════════════════════════════════════════════════
//
// - Create account = `/auth/register` بعدين دخول عادي: المستخدم "داخل" والجلسة
//   محفوظة من لحظة الدخول (D0 7)، والتحقق من رقم واتساب بعدها اختياري.
// - Log in = `/auth/login` + `/users/me`؛ الـ tokens بالتخزين الآمن.
// - الإقلاع: [restoreSession] بيرجّع الجلسة المحفوظة فورًا (حتى بدون نت)،
//   وبعدها بيحدّث المستخدم من `/users/me` بالخلفية (access منتهي → refresh
//   بالـ interceptor؛ refresh مرفوض → [endSession]).
// - Log out = `/auth/logout` (إذا فشل منطلع محليًا بكل الأحوال) + [endSession].
// - الأخطاء بتنحفظ كـ objects ([lastError]، [profileFailure]، [passwordFailure]):
//   الشاشات بتحوّلها لنص EN / AR (auth_error_text.dart)، مش نص إنجليزي من هون.
//
// ⚠️ IMPORTANT: الواجهة (View) لا تتواصل مع الخدمات مباشرة
// يجب أن تمر جميع العمليات عبر هذا المتحكم
final class AuthController extends ChangeNotifier {
  AuthController({required AuthApi Function() authApi, ImagePicker? picker, SessionStore? sessionStore})
      : _authApi = authApi,
        _picker = picker ?? ImagePicker(),
        _sessionStore = sessionStore;

  /// الخادم (بينقرا وقت الطلب: apiClientProvider بيقرا هالمتحكّم لما الـ
  /// refresh ينرفض، فما في حلقة وقت البناء)
  final AuthApi Function() _authApi;

  /// أداة اختيار الصور (لصورة البروفايل)
  final ImagePicker _picker;
  final _avatarPick = SinglePick();

  /// الجلسة المحفوظة على الجهاز - null = بالذاكرة بس (بدون حفظ)
  final SessionStore? _sessionStore;

  /// الجلسة الحالية محفوظة؟
  bool _sessionSaved = false;

  AuthStatus _status = AuthStatus.idle;
  UserModel? _currentUser;
  Object? _lastError;

  bool _isSavingProfile = false;
  Object? _profileFailure;

  bool _isChangingPassword = false;
  Object? _passwordFailure;

  // ═══════════════════════════════════════════════════════════
  // Public Getters
  // ═══════════════════════════════════════════════════════════

  AuthStatus get status => _status;

  UserModel? get currentUser => _currentUser;

  /// آخر فشل لـ login / register (ApiException أو غيره) - الشاشة بتترجمه
  Object? get lastError => _lastError;

  bool get isLoading => _status == AuthStatus.loading;

  bool get isAuthenticated => _currentUser != null && _status == AuthStatus.success;

  bool get isSavingProfile => _isSavingProfile;

  /// آخر فشل بتعديل البروفايل (الشاشة بتترجمه)
  Object? get profileFailure => _profileFailure;

  bool get isChangingPassword => _isChangingPassword;

  /// آخر فشل بتغيير كلمة المرور (الشاشة بتترجمه)
  Object? get passwordFailure => _passwordFailure;

  // ═══════════════════════════════════════════════════════════
  // Sign up / in / out
  // ═══════════════════════════════════════════════════════════

  /// `/auth/register` بعدين دخول: داخل والجلسة محفوظة
  Future<void> register({required String fullName, required String email, required String password}) =>
      _signIn(() => _authApi().register(fullName: fullName, email: email, password: password));

  /// `/auth/login` + `/users/me`
  Future<void> login({required String email, required String password}) =>
      _signIn(() => _authApi().login(email: email, password: password));

  /// دخول بكود واتساب: `/auth/otp/login` + `/users/me` (نفس حفظ الجلسة تبع [login])
  Future<void> loginWithCode({required String phoneE164, required String code}) =>
      _signIn(() => _authApi().loginWithCode(phoneE164: phoneE164, code: code));

  /// كود دخول على واتساب (بدون جلسة). الأخطاء بتطلع للمتّصل.
  Future<OtpSent> requestLoginCode(String phoneE164) => _authApi().requestLoginCode(phoneE164);

  Future<void> _signIn(Future<LoginResult> Function() request) async {
    _setLoading();
    try {
      final result = await request();
      _currentUser = result.user;
      await persistSession(tokens: result.tokens);
      _setStatus(AuthStatus.success);
    } catch (error) {
      _setError(error);
    }
  }

  /// تسجيل الخروج: الخادم بيسكّر جلسة هالجهاز؛ إذا فشل (ما في نت) منطلع محليًا
  /// بكل الأحوال (الـ tokens بتنمسح من الجهاز)
  Future<void> logout() async {
    _setLoading();
    try {
      await _authApi().logout();
    } catch (error) {
      debugPrint('AuthController: server logout failed: $error');
    }
    await endSession();
  }

  /// نهاية الجلسة (الطريق الوحيد من "داخل" لـ "طالع"): بيمسح الجلسة المحفوظة
  /// (المستخدم + الـ tokens)، بعدين بيطلّع المستخدم - authStateProvider بيصير
  /// SignedOut، الـ router بيرجع لـ Welcome، و userCacheGuardProvider بيمسح كل
  /// بيانات الحساب (الكاش، الإعدادات الشخصية). تسجيل الخروج بيستخدمها، والـ
  /// AuthInterceptor لما الـ refresh ينرفض.
  Future<void> endSession() async {
    try {
      await _sessionStore?.clear();
    } catch (error) {
      debugPrint('AuthController: could not clear the saved session: $error');
    } finally {
      _sessionSaved = false;
      _currentUser = null;
      _lastError = null;
      _profileFailure = null;
      _passwordFailure = null;
      _setStatus(AuthStatus.idle);
    }
  }

  /// يحفظ الجلسة الحالية على الجهاز (الإقلاع الجاي بيفتح على الرئيسية). فشل
  /// الحفظ ما بيوقف الدخول - الجلسة بتضل بالذاكرة بس.
  Future<void> persistSession({TokenPair? tokens}) async {
    final user = _currentUser;
    if (user == null || _sessionStore == null) return;
    try {
      await _sessionStore.save(user, tokens: tokens);
      _sessionSaved = true;
    } catch (error) {
      debugPrint('AuthController: could not save the session: $error');
    }
  }

  /// الـ splash: الجلسة المحفوظة (tokens صالحة + المستخدم) → داخل فورًا
  /// (true)، وبعدها تحديث المستخدم من `/users/me` بالخلفية. غير هيك طالع.
  Future<bool> restoreSession() async {
    if (_currentUser != null) return true;
    final store = _sessionStore;
    if (store == null) return false;
    try {
      final user = await store.read();
      if (user == null) return false;
      _currentUser = user;
      _sessionSaved = true;
      _setStatus(AuthStatus.success);
      unawaited(refreshProfile());
      return true;
    } catch (error) {
      debugPrint('AuthController: could not read the saved session: $error');
      return false;
    }
  }

  /// `GET /users/me` → المستخدم الحالي (الاسم، الدور، الرقم). فشل الشبكة =
  /// منضل عالنسخة المحفوظة؛ 401 بعد refresh مرفوض = الـ interceptor طلّع المستخدم.
  Future<void> refreshProfile() async {
    final before = _currentUser;
    if (before == null) return;
    try {
      final fresh = await _authApi().me();
      await _applyServerUser(fresh, expectedId: before.id);
    } catch (error) {
      debugPrint('AuthController: could not refresh the profile: $error');
    }
  }

  void clearError() {
    _lastError = null;
    if (_status == AuthStatus.failure) _setStatus(AuthStatus.idle);
  }

  // ═══════════════════════════════════════════════════════════
  // Profile - `PATCH /users/me`
  // ═══════════════════════════════════════════════════════════

  /// يغيّر الاسم (البريد ما بيتغيّر من التطبيق: ما في API إله). true = نجح.
  Future<bool> updateProfile({required String displayName}) async {
    if (_currentUser == null) return false;
    _isSavingProfile = true;
    _profileFailure = null;
    notifyListeners();
    try {
      final updated = await _authApi().updateName(displayName);
      await _applyServerUser(updated, expectedId: _currentUser!.id);
      _isSavingProfile = false;
      notifyListeners();
      return true;
    } catch (error) {
      _profileFailure = error;
      _isSavingProfile = false;
      notifyListeners();
      return false;
    }
  }

  /// صورة البروفايل: على الجهاز بس (ما في API للصورة)
  Future<void> pickAvatar({required ImageSource source}) async {
    if (_currentUser == null || _avatarPick.busy) return;
    try {
      // FINAL-PICKER: نقرة تانية مهملة؛ already_active / منتقي ضايع ما بيعلّق الحالة
      final picked = await _avatarPick.run(
        () => _picker.pickImage(source: source, maxWidth: 512, maxHeight: 512, imageQuality: 85),
      );
      if (picked == null) return;
      _currentUser = _currentUser!.copyWith(avatarUrl: picked.path);
      notifyListeners();
    } catch (error) {
      _profileFailure = error;
      notifyListeners();
    }
  }

  void removeAvatar() {
    final user = _currentUser;
    if (user?.avatarUrl == null) return;
    _currentUser = UserModel(
      id: user!.id,
      email: user.email,
      displayName: user.displayName,
      createdAt: user.createdAt,
      role: user.role,
      phoneE164: user.phoneE164,
      phoneVerifiedAt: user.phoneVerifiedAt,
    );
    notifyListeners();
  }

  // ═══════════════════════════════════════════════════════════
  // Password - `POST /users/me/password` ثم دخول من جديد
  // ═══════════════════════════════════════════════════════════

  /// الخادم بيتحقق من الحالية (400 = غلط) وبيسكّر كل الجلسات، فمنرجع نفوت
  /// بالجديدة (tokens جديدة لهالجهاز). إذا الدخول من جديد فشل: الكلمة تغيّرت
  /// بس الجلسة خلصت → [endSession] (Log in من جديد). true = الكلمة تغيّرت.
  Future<bool> changePassword({required String currentPassword, required String newPassword}) async {
    final user = _currentUser;
    if (user == null) return false;
    _isChangingPassword = true;
    _passwordFailure = null;
    notifyListeners();
    try {
      await _authApi().changePassword(currentPassword: currentPassword, newPassword: newPassword);
    } catch (error) {
      _passwordFailure = error;
      _isChangingPassword = false;
      notifyListeners();
      return false;
    }
    try {
      final result = await _authApi().login(email: user.email, password: newPassword);
      _currentUser = result.user.copyWith(avatarUrl: user.avatarUrl);
      await persistSession(tokens: result.tokens);
    } catch (error) {
      debugPrint('AuthController: re-login after the password change failed: $error');
      _isChangingPassword = false;
      await endSession();
      return true;
    }
    _isChangingPassword = false;
    notifyListeners();
    return true;
  }

  // ═══════════════════════════════════════════════════════════
  // WhatsApp number - `/users/me/phone*`
  // ═══════════════════════════════════════════════════════════

  /// بيبعت رمز على واتساب للرقم (E.164). الأخطاء بتطلع للمتّصل (Verify screen).
  Future<OtpSent> requestPhoneCode(String phoneE164) => _authApi().requestPhoneCode(phoneE164);

  /// الرمز صح → الرقم انحفظ عالحساب (والجلسة المحفوظة بتاخده)
  Future<void> verifyPhone({required String phoneE164, required String code}) async {
    final user = await _authApi().verifyPhone(phoneE164: phoneE164, code: code);
    final current = _currentUser;
    if (current == null) return;
    await _applyServerUser(user, expectedId: current.id);
  }

  /// يشيل الرقم عن الحساب
  Future<void> removePhone() async {
    await _authApi().removePhone();
    final current = _currentUser;
    if (current == null) return;
    _currentUser = current.copyWith(clearPhone: true);
    if (_sessionSaved) await persistSession();
    notifyListeners();
  }

  /// مستخدم من الخادم → الحالي (الصورة المحلية بتضل). مستخدم تاني (طلع وفات
  /// غيره بالنص) = ما منلمس شي.
  Future<void> _applyServerUser(UserModel fresh, {required String expectedId}) async {
    final current = _currentUser;
    if (current == null || current.id != expectedId || fresh.id != expectedId) return;
    _currentUser = fresh.copyWith(avatarUrl: current.avatarUrl);
    if (_sessionSaved) await persistSession();
    notifyListeners();
  }

  // ═══════════════════════════════════════════════════════════
  // Private Helpers
  // ═══════════════════════════════════════════════════════════

  void _setLoading() {
    _lastError = null;
    _setStatus(AuthStatus.loading);
  }

  void _setError(Object error) {
    _lastError = error;
    _setStatus(AuthStatus.failure);
  }

  void _setStatus(AuthStatus newStatus) {
    _status = newStatus;
    notifyListeners();
  }
}
