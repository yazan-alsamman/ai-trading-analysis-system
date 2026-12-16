// ═══════════════════════════════════════════════════════════
// DeferredCommits - Undo بدون route للاسترجاع (R6a)
// ═══════════════════════════════════════════════════════════
//
// الخادم ما عندو "رجّع المحذوف" (إشعارات، تنبيهات أسعار). فالحذف بيصير هيك:
// 1. الصف بيختفي فورًا من الواجهة، والطلب ([add]) بيستنّى.
// 2. Undo = [cancel]: الطلب ما بينبعت أبدًا، والصف بيرجع (ما في شي انحذف).
// 3. الـ snackbar تسكّر بدون Undo → [commit]: هلق بينبعت الـ DELETE.
// 4. التطبيق راح عالخلفية أو الشاشة انسكّرت → [commitAll] فورًا.
// ما منعيد إنشاء شي عملو الخادم (إشعار، تنبيه) لنرجّعه.

/// طلبات حذف مأجّلة، كل واحد بمفتاح (المعرّف)
final class DeferredCommits {
  final Map<String, Future<void> Function()> _pending = {};

  /// في طلب لسّا ما انبعت لـ [key]؟
  bool isPending(String key) => _pending.containsKey(key);

  /// عدد الطلبات المأجّلة (الاختبارات)
  int get length => _pending.length;

  /// بيأجّل [commit] لـ [key] (مفتاح موجود = بينستبدل)
  void add(String key, Future<void> Function() commit) => _pending[key] = commit;

  /// Undo: بيلغي الطلب. true = كان مأجّل (وما انبعت)
  bool cancel(String key) => _pending.remove(key) != null;

  /// بيبعت طلب [key] هلق (مرة وحدة بس). الخطأ بيوصل للمنادي.
  Future<void> commit(String key) async {
    final run = _pending.remove(key);
    if (run != null) await run();
  }

  /// بيبعت كل المأجّل هلق (خلفية / الشاشة انسكّرت). الأخطاء ما بتطلع:
  /// كل طلب بيعالج فشله لحاله (الصف بيرجع).
  Future<void> commitAll() async {
    final runs = [..._pending.values];
    _pending.clear();
    await Future.wait([
      for (final run in runs) Future.sync(run).then<void>((_) {}, onError: (Object _) {}),
    ]);
  }
}
