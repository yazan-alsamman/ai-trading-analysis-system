import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../models/market_models.dart';

// ═══════════════════════════════════════════════════════════
// Y2: سعر الخادم وتغيّر الـ 24 ساعة (جواب صاحب الـ backend 2026-12-13، بيشتغل
// بعد ما يندمج وينزل PR 140؛ **VERIFY**: مش بالعقد المحلي لسّا).
//
// - `GET /market/instruments/{id}/quote` → `price`، `change_24h` (%)،
//   `change_24h_abs`، `ref_price`، `ref_ts`، `high_24h`، `low_24h`، `market_closed`.
//   المرجع = شمعة الدقيقة قبل آخر شمعة بـ 24 ساعة بالظبط (والـ AI بيستعمل نفس الرقم).
// - (`GET /market/quotes?instrument_id=…` لحد 20 أداة: موجود بس التطبيق ذهب بس،
//   فما منستعمله.)
// - خادم قديم (404 / 405) أو شكل غير متوقّع → حساب التطبيق القديم (شموع الساعة)
//   بلا أي خطأ، ومنجرّب الـ endpoint من جديد بالـ resume الجاي.
// ═══════════════════════════════════════════════════════════

/// الـ endpoint بيرجّع شي ما منفهمه (خادم قديم بيرجّع 200 لشي تاني، حقل ناقص)
final class UnexpectedQuoteShape implements Exception {
  const UnexpectedQuoteShape();
}

/// جواب `…/quote` → [Quote]. بيرمي [UnexpectedQuoteShape] إذا `price` أو
/// `ref_price` مش رقم موجب (الباقي اختياري).
///
/// وقت السعر: السوق مفتوح = [now] (لحظة القراءة، متل الحساب القديم للشمعة
/// المفتوحة؛ وقت أقدم كان بينرفض بـ `mergeNewerQuotes` بعد أول نبضة حيّة). السوق
/// مسكّر (`market_closed`) = `ts` / `time` / `as_of` إذا انبعت (**VERIFY**: مش
/// بالجواب الموثّق)، وإلا نهاية آخر شمعة دقيقة = `ref_ts` + 24 ساعة + دقيقة،
/// وما بيتعدّى [now].
Quote quoteFromServerJson(String symbol, Object? raw, {required DateTime now}) {
  final json = Json.from(raw);
  if (json == null) throw const UnexpectedQuoteShape();
  final price = json.number('price');
  final ref = json.number('ref_price');
  if (price == null || !price.isFinite || price <= 0 || ref == null || !ref.isFinite || ref <= 0) {
    throw const UnexpectedQuoteShape();
  }
  double? finite(String key) {
    final v = json.number(key);
    return v != null && v.isFinite ? v : null;
  }

  double? positive(String key) {
    final v = finite(key);
    return v != null && v > 0 ? v : null;
  }

  final at = now.toUtc();
  final marketClosed = json.boolean('market_closed');
  DateTime? time;
  if (marketClosed ?? false) {
    time = json.dateTime('ts') ?? json.dateTime('time') ?? json.dateTime('as_of');
    time ??= json.dateTime('ref_ts')?.toUtc().add(const Duration(hours: 24, minutes: 1));
  }
  time = time == null || time.isAfter(at) ? at : time.toUtc();
  return Quote(
    symbol: symbol,
    price: price,
    reference: ref,
    time: time,
    closed: marketClosed ?? false,
    serverChangePercent: finite('change_24h'),
    serverChangeAbs: finite('change_24h_abs'),
    high24h: positive('high_24h'),
    low24h: positive('low_24h'),
    marketClosed: marketClosed,
  );
}

/// حالة الـ endpoint للجلسة (ما بتنمسح لما الـ repository ينبنى من جديد):
/// خادم قديم = [unsupported] لحد الـ resume الجاي ([retry]).
class QuoteEndpointGate {
  bool _unsupported = false;

  bool get unsupported => _unsupported;

  /// 404 / 405 / شكل غير متوقّع: الحساب القديم لحد الـ resume الجاي
  void markUnsupported() => _unsupported = true;

  /// الـ resume: منجرّب الـ endpoint من جديد
  void retry() => _unsupported = false;

  /// كم مرة انطلب الـ endpoint (للاختبارات)
  int calls = 0;
}

final quoteEndpointGateProvider = Provider<QuoteEndpointGate>((ref) => QuoteEndpointGate());
