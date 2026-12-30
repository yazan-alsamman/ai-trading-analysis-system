import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_exception.dart';
import '../data/headline_check_repository.dart';
import '../models/headline_check.dart';

/// حالة فحص العناوين (بالذاكرة بس: العناوين الملصوقة ما بتنحفظ ولا بتنكتب بالسجل)
@immutable
final class HeadlineCheckState {
  const HeadlineCheckState({this.busy = false, this.result, this.error});

  final bool busy;
  final HeadlineCheckResult? result;

  /// آخر خطأ (غير 503) - بينعرض تحت الزر
  final Object? error;
}

/// الأداة متاحة؟ 503 مرة وحدة = مخفية لباقي الجلسة؛ تشغيل التطبيق من جديد
/// بيرجّعها (فحص جديد). بالذاكرة بس.
final headlineCheckAvailableProvider = StateProvider<bool>((ref) => true);

class HeadlineCheckViewModel extends Notifier<HeadlineCheckState> {
  var _generation = 0;

  @override
  HeadlineCheckState build() => const HeadlineCheckState();

  /// يرجّع false لما الخادم قال 503 (الأداة انخفت)
  Future<bool> check(List<String> headlines) async {
    if (state.busy || headlines.isEmpty || headlineInputIssue(headlines) != null) return true;
    final generation = ++_generation;
    state = HeadlineCheckState(busy: true, result: state.result);
    try {
      final result = await ref.read(headlineCheckRepositoryProvider).classify(headlines);
      if (generation == _generation) state = HeadlineCheckState(result: result);
      return true;
    } on ApiException catch (e) {
      if (generation != _generation) return true;
      if (e.statusCode == 503) {
        state = const HeadlineCheckState();
        ref.read(headlineCheckAvailableProvider.notifier).state = false;
        return false;
      }
      state = HeadlineCheckState(error: e);
      return true;
    } catch (e) {
      if (generation == _generation) state = HeadlineCheckState(error: e);
      return true;
    }
  }

  /// "Clear": النتائج والخطأ بيروحوا (والطلب الشغّال بيتجاهل)
  void clear() {
    _generation++;
    state = const HeadlineCheckState();
  }
}

final headlineCheckViewModelProvider =
    NotifierProvider<HeadlineCheckViewModel, HeadlineCheckState>(HeadlineCheckViewModel.new);
