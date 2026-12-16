import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../models/user_model.dart';
import '../../providers/app_providers.dart';

/// حالة الجلسة: الـ route guard والتنقّل عند انتهاء الجلسة بيقرأوا من هون بس
sealed class AuthState {
  const AuthState();

  bool get isSignedIn => this is SignedIn;
}

final class SignedOut extends AuthState {
  const SignedOut();
}

@immutable
final class SignedIn extends AuthState {
  const SignedIn(this.user);

  final UserModel user;
}

// المصدر: AuthController (R3: الخادم الحقيقي، الجلسة من الـ tokens المحفوظة).
final authStateProvider = Provider<AuthState>((ref) {
  final user = ref.watch(authControllerProvider.select((c) => c.currentUser));
  return user == null ? const SignedOut() : SignedIn(user);
});

/// هل خلص الـ splash من قراءة الجلسة المحفوظة؟ قبلها الـ router ما بيطلع من
/// الـ splash (المسجّل دخوله ما بيشوف Welcome ولا لحظة)، بعدها بيقرّر: جلسة →
/// الرئيسية، بدونها → Welcome. بيصير true مرة وحدة بكل تشغيل.
class SessionRestoreNotifier extends Notifier<bool> {
  @override
  bool build() => false;

  void markRestored() => state = true;
}

final sessionRestoredProvider = NotifierProvider<SessionRestoreNotifier, bool>(SessionRestoreNotifier.new);

/// R6b: دور الحساب الحالي (null = طالع). `UserModel ==` بيقارن id + email بس، فدور
/// تغيّر من `/users/me` (المدير غيّره عالويب) ما بيوصل عبر [authStateProvider]:
/// منقراه من الـ controller مباشرة (نفس الحساب)، وإلا من الجلسة.
final currentUserRoleProvider = Provider<UserRole?>((ref) {
  final auth = ref.watch(authStateProvider);
  if (auth is! SignedIn) return null;
  final live = ref.watch(authControllerProvider.select((c) {
    final user = c.currentUser;
    return user == null ? null : (id: user.id, role: user.role);
  }));
  return live != null && live.id == auth.user.id ? live.role : auth.user.role;
});
