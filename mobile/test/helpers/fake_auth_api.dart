import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/token_store.dart';
import 'package:trading_app/features/auth/data/auth_api.dart';
import 'package:trading_app/models/user_model.dart';

import 'fake_api.dart';

/// R3: خادم الحسابات بالذاكرة لاختبارات الواجهة (بدل dio، فبيشتغل بالوقت
/// الوهمي تبع testWidgets). نفس قواعد الخادم الحقيقي:
/// - register: بريد مستعمل → 409؛ الحساب الجديد بكلمة سرّه.
/// - login: حساب معروف بكلمة سر غلط → 401؛ بريد مش معروف = حساب بينفتح
///   (متل الـ mock القديم، حتى اختبارات الواجهة تفوت بأي بريد)، id = `uid_<email>`.
/// - password: الحالية غلط → 400.
/// - phone: [validCode] بس صح (غيره 400 `invalid_code`)، [takenPhones] → 409 `phone_taken`.
/// [failNext] = خطأ مرة وحدة لعملية (`'login'`, `'register'`, `'logout'`، ...).
/// كل عملية بتاخد [latency] (وقت وهمي) وبتنسجّل بـ [calls].
class FakeAuthApi implements AuthApi {
  FakeAuthApi({this.latency = const Duration(milliseconds: 300)});

  Duration latency;
  final Map<String, ({UserModel user, String password})> accounts = {};
  final Map<String, Object> failNext = {};
  final List<String> calls = [];
  final Set<String> takenPhones = {};
  String validCode = '12345';
  String? signedInEmail;
  int _tokens = 0;

  /// آخر زوج tokens عطاه الخادم (للتأكد إنو انحفظ)
  TokenPair? lastTokens;

  Future<void> _step(String op) async {
    calls.add(op);
    if (latency > Duration.zero) await Future<void>.delayed(latency);
    final failure = failNext.remove(op);
    if (failure != null) throw failure;
  }

  UserModel _signedIn() {
    final account = accounts[signedInEmail];
    if (account == null) throw const ApiException(ApiErrorKind.unauthorized, statusCode: 401);
    return account.user;
  }

  void _update(UserModel user) {
    final key = user.email.toLowerCase();
    accounts[key] = (user: user, password: accounts[key]!.password);
  }

  TokenPair _issue() {
    _tokens++;
    return lastTokens = TokenPair(
      accessToken: 'access-$_tokens',
      refreshToken: fakeJwt(expires: DateTime.now().add(const Duration(days: 14)), sub: 'r$_tokens'),
      expiresIn: const Duration(minutes: 30),
    );
  }

  /// يفتح حساب (للاختبارات يلي بدها حساب موجود من قبل)
  UserModel addAccount(String email, String password, {String? name}) {
    final key = email.trim().toLowerCase();
    final user = UserModel(id: 'uid_$key', email: email.trim(), displayName: name, role: UserRole.trader);
    accounts[key] = (user: user, password: password);
    return user;
  }

  @override
  Future<LoginResult> register({required String fullName, required String email, required String password}) async {
    await _step('register');
    final key = email.trim().toLowerCase();
    if (accounts.containsKey(key)) {
      throw const ApiException(ApiErrorKind.conflict, statusCode: 409, message: 'Email already registered');
    }
    addAccount(email, password, name: fullName.trim().isEmpty ? null : fullName.trim());
    return login(email: email, password: password);
  }

  @override
  Future<LoginResult> login({required String email, required String password}) async {
    await _step('login');
    final key = email.trim().toLowerCase();
    final account = accounts[key];
    if (account == null) {
      addAccount(email, password);
    } else if (account.password != password) {
      throw const ApiException(ApiErrorKind.unauthorized, statusCode: 401, message: 'Incorrect email or password');
    }
    signedInEmail = key;
    return (tokens: _issue(), user: accounts[key]!.user);
  }

  @override
  Future<void> logout() async {
    await _step('logout');
    signedInEmail = null;
  }

  @override
  Future<UserModel> me() async {
    // بدون جلسة عند الخادم الوهمي (جلسة محفوظة من قبل): متل ما في نت، بدون انتظار
    if (signedInEmail == null) {
      calls.add('me');
      throw const ApiException(ApiErrorKind.network);
    }
    await _step('me');
    return _signedIn();
  }

  @override
  Future<UserModel> updateName(String fullName) async {
    await _step('updateName');
    final user = _signedIn().copyWith(displayName: fullName.trim());
    _update(user);
    return user;
  }

  @override
  Future<void> changePassword({required String currentPassword, required String newPassword}) async {
    await _step('changePassword');
    final user = _signedIn();
    final key = user.email.toLowerCase();
    if (accounts[key]!.password != currentPassword) {
      throw const ApiException(ApiErrorKind.validation, statusCode: 400, message: 'Current password is incorrect');
    }
    accounts[key] = (user: user, password: newPassword);
    signedInEmail = null; // الخادم بيسكّر كل الجلسات
  }

  @override
  Future<OtpSent> requestPhoneCode(String phoneE164) async {
    await _step('requestPhoneCode');
    _signedIn();
    if (takenPhones.contains(phoneE164)) {
      throw const ApiException(ApiErrorKind.conflict, statusCode: 409, code: 'phone_taken', message: 'Phone taken');
    }
    return const OtpSent(expiresIn: Duration(minutes: 5), resendIn: Duration(seconds: 60));
  }

  @override
  Future<UserModel> verifyPhone({required String phoneE164, required String code}) async {
    await _step('verifyPhone');
    final user = _signedIn();
    if (code != validCode) {
      throw const ApiException(ApiErrorKind.validation, statusCode: 400, code: 'invalid_code', message: 'Wrong code');
    }
    final updated = user.copyWith(phoneE164: phoneE164, phoneVerifiedAt: DateTime.utc(2026, 12, 3));
    _update(updated);
    return updated;
  }

  /// الدخول بكود: رقم متحقَّق منه عند حساب (من [verifiedPhones] أو `phoneVerifiedAt`)
  final Map<String, String> verifiedPhones = {};

  /// يحط رقم متحقَّق منه على حساب موجود
  void verifyPhoneOf(String email, String phoneE164) {
    final key = email.trim().toLowerCase();
    _update(accounts[key]!.user.copyWith(phoneE164: phoneE164, phoneVerifiedAt: DateTime.utc(2026, 12, 3)));
    verifiedPhones[phoneE164] = key;
  }

  /// الأرقام يلي انطلبلها كود دخول (بالترتيب)
  final List<String> loginCodeRequests = [];

  @override
  Future<OtpSent> requestLoginCode(String phoneE164) async {
    await _step('requestLoginCode');
    loginCodeRequests.add(phoneE164);
    // نفس الجواب لرقم ما إلو حساب (الخادم ما بيكشف مين مسجّل)
    return const OtpSent(expiresIn: Duration(minutes: 5), resendIn: Duration(seconds: 60));
  }

  @override
  Future<LoginResult> loginWithCode({required String phoneE164, required String code}) async {
    await _step('loginWithCode');
    final key = verifiedPhones[phoneE164];
    if (key == null || code != validCode) {
      throw const ApiException(ApiErrorKind.validation, statusCode: 400, code: 'invalid_code', message: 'Wrong code');
    }
    signedInEmail = key;
    return (tokens: _issue(), user: accounts[key]!.user);
  }

  @override
  Future<void> removePhone() async {
    await _step('removePhone');
    _update(_signedIn().copyWith(clearPhone: true));
  }
}
