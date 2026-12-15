// R8: صفحة دفع وهمية (ولا مرة الـ WebView الحقيقي ولا الشبكة بالاختبارات).
// التنقّل بيمرق بنفس القاعدة الحقيقية ([CheckoutNavigationPolicy]).

import 'package:flutter/widgets.dart';

import 'package:trading_app/core/web/web_view_health.dart';
import 'package:trading_app/features/community/widgets/checkout_web_page.dart';

final class FakeCheckoutPages {
  final pages = <FakeCheckoutWebPage>[];

  /// false = الصفحة بتضل عم تحمّل (شريط التقدّم) لحد [FakeCheckoutWebPage.finish]
  bool autoFinish = true;

  FakeCheckoutWebPage get single => pages.single;

  CheckoutWebPage create(CheckoutNavigationPolicy policy, CheckoutPageEvents events) {
    final page = FakeCheckoutWebPage(policy, events, autoFinish: autoFinish);
    pages.add(page);
    return page;
  }
}

final class FakeCheckoutWebPage implements CheckoutWebPage {
  FakeCheckoutWebPage(this.policy, this.events, {this.autoFinish = true});

  final bool autoFinish;

  final CheckoutNavigationPolicy policy;
  final CheckoutPageEvents events;
  final loads = <Uri>[];

  /// الروابط يلي انفتحت فعلًا (المسموحة)
  final visited = <String>[];

  /// الروابط يلي انمنعت
  final blocked = <String>[];

  static const viewKey = ValueKey('fake-checkout-web-page');

  @override
  Widget view() => const SizedBox.expand(key: viewKey);

  @override
  Future<void> load(Uri uri) async {
    loads.add(uri);
    if (navigate(uri.toString()) is CheckoutAllow && autoFinish) events.onPageFinished(uri.toString());
  }

  /// تنقّل (رابط، فورم، redirect): نفس قرار الـ WebView الحقيقي
  CheckoutNavigation navigate(String url) {
    final decision = policy.decide(url);
    switch (decision) {
      case CheckoutFinish(:final outcome):
        events.onFinished(outcome);
      case CheckoutAllow():
        visited.add(url);
        events.onPageStarted();
      case CheckoutBlock():
        blocked.add(url);
        events.onNavigationBlocked();
    }
    return decision;
  }

  /// الصفحة الحالية خلصت (آخر رابط مسموح)
  void finish() => events.onPageFinished(visited.isEmpty ? null : visited.last);

  /// "خلصت" بس ما في شي (صفحة بيضا: `about:blank`)
  void finishBlank() => events.onPageFinished('about:blank');

  /// AUD1a: [kind] = شهادة / TLS (تلميح تاريخ ووقت الجهاز)
  void failMainFrame({WebLoadError kind = WebLoadError.general}) => events.onMainFrameError(kind: kind);
}
