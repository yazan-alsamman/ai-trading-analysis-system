// N1: صفحة ويب وهمية للقارئ (ولا مرة الـ WebView الحقيقي بالاختبارات). الاختبار
// بيقرّر شو بيصير: بلّشت / تقدّم / خلصت / فشلت، وتاريخ الصفحة للـ Back.

import 'package:flutter/widgets.dart';

import 'package:trading_app/core/web/web_view_health.dart';
import 'package:trading_app/features/news/widgets/reader_web_page.dart';

/// كل الصفحات يلي انعملت بالاختبار (عادةً وحدة لكل قارئ)
final class FakeReaderPages {
  final pages = <FakeReaderWebPage>[];

  FakeReaderWebPage get single => pages.single;

  ReaderWebPage create(ReaderPageEvents events) {
    final page = FakeReaderWebPage(events);
    pages.add(page);
    return page;
  }
}

final class FakeReaderWebPage implements ReaderWebPage {
  FakeReaderWebPage(this.events);

  final ReaderPageEvents events;

  /// كل `load` (الرابط كما وصل)
  final loads = <Uri>[];

  /// تاريخ الصفحة (آخر واحد = الحالية)
  final history = <String>[];
  int backs = 0;

  static const viewKey = ValueKey('fake-reader-web-page');

  @override
  Widget view() => const SizedBox.expand(key: viewKey);

  @override
  Future<void> load(Uri uri) async {
    loads.add(uri);
    if (history.isEmpty || history.last != uri.toString()) history.add(uri.toString());
    events.onPageStarted(uri.toString());
  }

  @override
  Future<bool> canGoBack() async => history.length > 1;

  @override
  Future<void> goBack() async {
    backs++;
    history.removeLast();
    events.onPageStarted(history.last);
    events.onPageFinished(history.last);
  }

  @override
  Future<String?> currentUrl() async => history.isEmpty ? null : history.last;

  /// المستخدم ضغط رابط جوّا الصفحة: نفس قاعدة الـ WebView الحقيقي
  /// ([readerAllowsUrl])؛ false = انمنع
  bool tapLink(String url) {
    if (!readerAllowsUrl(url)) return false;
    history.add(url);
    events.onPageStarted(url);
    return true;
  }

  void progress(int value) => events.onProgress(value);

  void finish() => events.onPageFinished(history.isEmpty ? '' : history.last);

  /// AUD1a: [kind] = شهادة / TLS (تلميح تاريخ ووقت الجهاز)
  void failMainFrame({WebLoadError kind = WebLoadError.general}) => events.onMainFrameError(kind: kind);
}
