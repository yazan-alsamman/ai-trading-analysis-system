import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../markets/models/market_models.dart';
import 'coach_models.dart';
import 'coach_repository.dart';

/// اللي بتعرضه شاشة الجلسة: الجلسة + شموع الإطار المختار (لحد المؤشّر بس)
@immutable
final class CoachSessionView {
  const CoachSessionView({required this.session, required this.candles, required this.timeframe, this.busy = false});

  final CoachSession session;
  final List<Candle> candles;
  final Timeframe timeframe;

  /// طلب شغّال (الأزرار معطّلة)
  final bool busy;

  CoachSessionView copyWith({CoachSession? session, List<Candle>? candles, Timeframe? timeframe, bool? busy}) => CoachSessionView(
        session: session ?? this.session,
        candles: candles ?? this.candles,
        timeframe: timeframe ?? this.timeframe,
        busy: busy ?? this.busy,
      );
}

/// جلسة وحدة: تحميل، وكل فعل (التالي، أمر، إغلاق، إنهاء) بيرجّع الجلسة الجديدة من
/// الخادم. الشموع بتنعاد بس لما المؤشّر يتحرّك أو الإطار يتغيّر.
class CoachSessionController extends AutoDisposeFamilyAsyncNotifier<CoachSessionView, String> {
  static const Timeframe defaultTimeframe = Timeframe.m15;

  CoachRepository get _repo => ref.read(coachRepositoryProvider);

  @override
  Future<CoachSessionView> build(String arg) async {
    final repo = ref.watch(coachRepositoryProvider);
    final results = await Future.wait([repo.get(arg), repo.bars(arg, defaultTimeframe)]);
    return CoachSessionView(session: results[0] as CoachSession, candles: results[1] as List<Candle>, timeframe: defaultTimeframe);
  }

  /// بيرجّع الخطأ (للـ snackbar) أو null
  Future<Object?> run(Future<CoachSession> Function(CoachRepository repo, String id) action) async {
    final current = state.valueOrNull;
    if (current == null || current.busy) return null;
    state = AsyncData(current.copyWith(busy: true));
    final CoachSession session;
    try {
      session = await action(_repo, arg);
    } catch (error) {
      // الفعل فشل: الجلسة متل ما هي وقابلة للاستعمال، والسبب للـ snackbar
      state = AsyncData(current.copyWith(busy: false));
      return error;
    }
    ref.invalidate(coachSessionsProvider);
    if (session.cursor == current.session.cursor) {
      state = AsyncData(current.copyWith(session: session, busy: false));
      return null;
    }
    // C1: الفعل نجح عالخادم؛ فشل الشموع ما بيرجّع الجلسة القديمة (ما منعيد أمر انبعت)
    state = AsyncData(current.copyWith(session: session, busy: true));
    try {
      final candles = await _repo.bars(arg, current.timeframe);
      state = AsyncData(current.copyWith(session: session, candles: candles, busy: false));
      return null;
    } catch (error) {
      state = AsyncData(current.copyWith(session: session, busy: false));
      return error;
    }
  }

  Future<Object?> setTimeframe(Timeframe timeframe) async {
    final current = state.valueOrNull;
    if (current == null || current.busy || current.timeframe == timeframe) return null;
    state = AsyncData(current.copyWith(busy: true, timeframe: timeframe));
    try {
      final candles = await _repo.bars(arg, timeframe);
      state = AsyncData(current.copyWith(candles: candles, timeframe: timeframe, busy: false));
      return null;
    } catch (error) {
      state = AsyncData(current.copyWith(busy: false));
      return error;
    }
  }
}

final coachSessionControllerProvider = AsyncNotifierProvider.autoDispose.family<CoachSessionController, CoachSessionView, String>(CoachSessionController.new);
