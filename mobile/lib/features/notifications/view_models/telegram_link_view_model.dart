import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../data/telegram_link_repository.dart';
import '../models/telegram_link.dart';
import 'notification_preferences_view_model.dart';

/// R6d: حالة ربط Telegram من `GET /me/notifications/channels`.
/// null = الخادم ما عندو بوت (`enabled_on_server` false أو 409): الصف مخفي.
final telegramLinkProvider = Provider.autoDispose<AsyncValue<TelegramLinkStatus?>>((ref) {
  return ref.watch(notificationChannelsProvider).whenData((channels) {
    if (!channels.telegramConfigured) return null;
    if (!channels.telegramLinked) return const TelegramNotLinked();
    final name = channels.telegram.username;
    return TelegramLinked(handle: name == null ? null : (name.startsWith('@') ? name : '@$name'));
  });
});

/// فك الربط (بعد تأكيد بالشاشة): `DELETE`، ما في Undo. ضغطة مكرّرة = ولا شي.
class TelegramDisconnectController extends AutoDisposeNotifier<bool> {
  @override
  bool build() => false;

  /// true = انفكّ؛ false = طلب شغّال. بدون اتصال → [TelegramOfflineException].
  Future<bool> disconnect() async {
    if (state) return false;
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) throw const TelegramOfflineException();
    state = true;
    try {
      await ref.read(telegramLinkRepositoryProvider).unlink();
      ref.read(notificationChannelsProvider.notifier).telegramUnlinked();
      return true;
    } finally {
      state = false;
    }
  }
}

final telegramDisconnectProvider =
    AutoDisposeNotifierProvider<TelegramDisconnectController, bool>(TelegramDisconnectController.new);

// ── شيت الربط: كود لمرة وحدة ───────────────────────────────

enum TelegramCodeIssue {
  /// بدون اتصال: ما انبعت شي
  offline,

  /// الطلب فشل (Try again)
  failed,

  /// الكود انتهى: "Get a new code"
  expired,

  /// الخادم لسّا ما شاف الربط
  notYet,

  /// الخادم ما عندو بوت (409): الشيت بيتسكّر والصف بيختفي
  unavailable,
}

@immutable
final class TelegramCodeState {
  const TelegramCodeState({this.code, this.requesting = false, this.checking = false, this.issue, this.linked});

  final TelegramLinkCode? code;
  final bool requesting;
  final bool checking;
  final TelegramCodeIssue? issue;

  /// انربط (الشيت بيتسكّر)
  final TelegramLinked? linked;

  TelegramCodeState copyWith({bool? checking, TelegramCodeIssue? issue, bool clearIssue = false, TelegramLinked? linked}) =>
      TelegramCodeState(
        code: code,
        requesting: requesting,
        checking: checking ?? this.checking,
        issue: clearIssue ? null : (issue ?? this.issue),
        linked: linked ?? this.linked,
      );
}

/// متحكّم الشيت (autoDispose): التسكير بيرمي الكود من الذاكرة.
/// "Check connection" = طلب `channels` واحد لكل ضغطة (ولا مؤقّت ولا polling).
class TelegramCodeController extends AutoDisposeNotifier<TelegramCodeState> {
  var _disposed = false;
  var _generation = 0;

  TelegramLinkRepository get _repo => ref.read(telegramLinkRepositoryProvider);

  bool get _offline => ref.read(networkStatusProvider) == NetworkStatus.offline;

  DateTime _now() => ref.read(telegramClockProvider)().toUtc();

  @override
  TelegramCodeState build() {
    ref.onDispose(() => _disposed = true);
    return const TelegramCodeState();
  }

  /// كود جديد (أول فتح، "Get a new code"، Try again). القديم بيروح فورًا.
  Future<void> requestCode() async {
    if (state.requesting || state.checking) return;
    if (_offline) {
      state = TelegramCodeState(code: state.code, issue: TelegramCodeIssue.offline);
      return;
    }
    final generation = ++_generation;
    state = const TelegramCodeState(requesting: true);
    try {
      final code = await _repo.requestCode();
      if (_disposed || generation != _generation) return;
      state = TelegramCodeState(code: code);
    } on TelegramUnavailableException {
      if (_disposed) return;
      state = const TelegramCodeState(issue: TelegramCodeIssue.unavailable);
      ref.read(notificationChannelsProvider.notifier).telegramNotConfigured();
    } catch (_) {
      if (!_disposed) state = const TelegramCodeState(issue: TelegramCodeIssue.failed);
    }
  }

  /// R6e: فحص ساكت وهو بيستنّى Telegram (كل 5 ثواني + لما التطبيق يرجع للواجهة):
  /// طلب `channels` واحد إذا الكود صالح وما في طلب شغّال؛ انربط → [TelegramCodeState.linked]؛
  /// لسّا لأ أو فشل = ولا رسالة. بيوقف لحالو لما الكود ينتهي أو الشيت يتسكّر.
  Future<void> poll() async {
    final code = state.code;
    if (code == null || state.checking || state.requesting || state.linked != null || _polling) return;
    if (code.isExpiredAt(_now()) || _offline) return;
    _polling = true;
    try {
      final channels = await ref.read(notificationChannelsProvider.notifier).refresh();
      if (_disposed || state.code != code || state.linked != null) return;
      if (channels.telegramLinked) {
        final name = channels.telegram.username;
        state = state.copyWith(
          clearIssue: true,
          linked: TelegramLinked(handle: name == null ? null : (name.startsWith('@') ? name : '@$name')),
        );
      }
    } catch (_) {
      // ساكت: المحاولة الجاية بعد 5 ثواني
    } finally {
      _polling = false;
    }
  }

  var _polling = false;

  /// "Check connection": طلب `channels` واحد (ضغطة مكرّرة وهو شغّال = ولا شي)
  Future<void> check() async {
    final code = state.code;
    if (code == null || state.checking || state.requesting) return;
    if (code.isExpiredAt(_now())) {
      state = state.copyWith(issue: TelegramCodeIssue.expired);
      return;
    }
    if (_offline) {
      state = state.copyWith(issue: TelegramCodeIssue.offline);
      return;
    }
    state = state.copyWith(checking: true, clearIssue: true);
    try {
      final channels = await ref.read(notificationChannelsProvider.notifier).refresh();
      if (_disposed) return;
      if (channels.telegramLinked) {
        final name = channels.telegram.username;
        state = state.copyWith(
          checking: false,
          linked: TelegramLinked(handle: name == null ? null : (name.startsWith('@') ? name : '@$name')),
        );
      } else {
        state = state.copyWith(checking: false, issue: TelegramCodeIssue.notYet);
      }
    } catch (_) {
      if (!_disposed) {
        state = state.copyWith(checking: false, issue: _offline ? TelegramCodeIssue.offline : TelegramCodeIssue.failed);
      }
    }
  }
}

final telegramCodeProvider =
    AutoDisposeNotifierProvider<TelegramCodeController, TelegramCodeState>(TelegramCodeController.new);
