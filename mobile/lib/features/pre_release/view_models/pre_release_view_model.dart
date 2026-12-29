import 'dart:async';

import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/app_lifecycle.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/cache_support.dart';
import '../../../core/network/api_exception.dart';
import '../data/pre_release_repository.dart';
import '../models/pre_release_models.dart';

/// كل قديش منرجع نسأل والشاشة ظاهرة
const Duration kPreReleaseRefresh = Duration(minutes: 5);

/// آخر جواب بالذاكرة: الرجوع للشاشة خلال [kPreReleaseRefresh] ما بيعمل طلب،
/// والكرت ما بيختفي ويرجع. ولا شي بينحفظ عالهاتف.
class PreReleaseMemory {
  PreReleaseRanges? _last;
  DateTime? _at;
  bool _expired = false;

  void save(PreReleaseRanges value, DateTime at) {
    _last = value;
    _at = at;
    _expired = false;
  }

  /// لازم نسأل من جديد (الجواب القديم بيضل ينعرض لحد ما يوصل الجديد)
  void expire() => _expired = true;

  /// خطأ: ولا رقم قديم بيضل
  void clear() => _last = _at = null;

  /// كم باقي لينتهي الجواب؛ null = لازم نسأل
  Duration? freshFor(DateTime now) {
    final at = _at;
    if (_last == null || at == null || _expired) return null;
    final left = kPreReleaseRefresh - now.difference(at);
    return left > Duration.zero && left <= kPreReleaseRefresh ? left : null;
  }

  /// للعرض وقت التحميل: مش أقدم من دورتين
  PreReleaseRanges? recent(DateTime now) =>
      _at != null && now.difference(_at!) <= kPreReleaseRefresh * 2 ? _last : null;
}

final preReleaseMemoryProvider = Provider<PreReleaseMemory>((ref) {
  ref.watch(preReleaseRepositoryProvider);
  return PreReleaseMemory();
});

/// إيمتى منرجع نسأل بعد جواب عمره [age]: كل [kPreReleaseRefresh]، أو أول ما
/// يخلص وقت أقرب خبر (حتى الكرت يختفي بوقته)
@visibleForTesting
Duration nextPreReleaseCheck(PreReleaseRanges answer, DateTime now, {Duration left = kPreReleaseRefresh}) {
  final ends = answer.active(now).firstOrNull?.endsAt.difference(now);
  final wait = ends != null && ends < left ? ends : left;
  return wait < const Duration(seconds: 1) ? const Duration(seconds: 1) : wait;
}

/// بيتراقب بس من شاشة ظاهرة ([watchPreRelease])، فلما تختفي بينحذف هو والمؤقّت.
/// التطبيق بالخلفية = المؤقّت واقف، والرجوع = طلب جديد. الخطأ بيخفي الأرقام
/// ومنجرّب بعدين (429: مش قبل Retry-After).
class PreReleaseViewModel extends AutoDisposeAsyncNotifier<PreReleaseRanges> {
  Timer? _next;

  void _reload() {
    ref.read(preReleaseMemoryProvider).expire();
    ref.invalidateSelf();
  }

  void _schedule(Duration wait) {
    _next?.cancel();
    if (ref.read(appActiveProvider)) _next = Timer(wait, _reload);
  }

  @override
  FutureOr<PreReleaseRanges> build() {
    var alive = true;
    ref.onDispose(() {
      alive = false;
      _next?.cancel();
    });
    ref.listen<NetworkStatus>(networkStatusProvider, (previous, next) {
      if (previous == NetworkStatus.offline && next == NetworkStatus.online) _reload();
    });
    ref.listen<bool>(appActiveProvider, (previous, next) => next ? _reload() : _next?.cancel());

    final repository = ref.watch(preReleaseRepositoryProvider);
    final memory = ref.watch(preReleaseMemoryProvider);
    final now = ref.watch(preReleaseClockProvider)().toUtc();
    final left = memory.freshFor(now);
    final saved = memory.recent(now);
    if (left != null && saved != null) {
      _schedule(nextPreReleaseCheck(saved, now, left: left));
      return saved;
    }
    return _load(repository, memory, () => alive);
  }

  Future<PreReleaseRanges> _load(PreReleaseRepository repository, PreReleaseMemory memory, bool Function() alive) async {
    try {
      if (ref.read(networkStatusProvider) == NetworkStatus.offline) throw const NoSavedDataException();
      final answer = await repository.ranges();
      if (alive()) {
        final now = ref.read(preReleaseClockProvider)().toUtc();
        memory.save(answer, now);
        _schedule(nextPreReleaseCheck(answer, now));
      }
      return answer;
    } catch (error) {
      if (alive()) {
        memory.clear();
        final asked = error is ApiException ? error.retryAfter : null;
        _schedule(asked != null && asked > kPreReleaseRefresh ? asked : kPreReleaseRefresh);
      }
      rethrow;
    }
  }
}

final preReleaseProvider =
    AsyncNotifierProvider.autoDispose<PreReleaseViewModel, PreReleaseRanges>(PreReleaseViewModel.new);

/// الجواب للعرض؛ null = ولا شي بينعرض (تحميل أول مرة، أو أي خطأ). التبويب مخفي
/// أو شاشة فوقه = ما منراقب الـ provider (ولا طلب)، ومنضل على آخر جواب.
PreReleaseRanges? watchPreRelease(BuildContext context, WidgetRef ref) {
  final now = ref.watch(preReleaseClockProvider)().toUtc();
  final memory = ref.watch(preReleaseMemoryProvider);
  if (!TickerMode.valuesOf(context).enabled) return memory.recent(now);
  final answer = ref.watch(preReleaseProvider);
  if (answer.hasError) return null;
  return answer.valueOrNull ?? memory.recent(now);
}

/// السحب للتحديث (الخطأ ما بيوقّف تحديث الشاشة)
void refreshPreRelease(WidgetRef ref) {
  ref.read(preReleaseMemoryProvider).expire();
  ref.invalidate(preReleaseProvider);
}
