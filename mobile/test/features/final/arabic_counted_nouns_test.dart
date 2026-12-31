// FINAL-AR-COUNT: العدد والمعدود بالعربي («37 دولارًا»، «5 دولارات»، «2 دولار»)
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/l10n/app_localizations.dart';

void main() {
  final ar = AppLocalizations(const Locale('ar'));
  final en = AppLocalizations(const Locale('en'));

  test('CLDR-style Arabic count form', () {
    expect(AppLocalizations.arCountForm('1'), 0);
    expect(AppLocalizations.arCountForm('2'), 0);
    expect(AppLocalizations.arCountForm('3'), 1);
    expect(AppLocalizations.arCountForm('10'), 1);
    expect(AppLocalizations.arCountForm('11'), 2);
    expect(AppLocalizations.arCountForm('37'), 2);
    expect(AppLocalizations.arCountForm('100'), 0);
    expect(AppLocalizations.arCountForm('105'), 1);
    expect(AppLocalizations.arCountForm('1,237'), 2);
    expect(AppLocalizations.arCountForm('37.00'), 2);
    expect(AppLocalizations.arCountForm('2.5'), 0);
    expect(AppLocalizations.arCountForm('\u200E−37\u200E'), 2);
    expect(AppLocalizations.arCountForm('—'), isNull);
  });

  test('dollars, minutes, days, trades, points and letters agree with the number', () {
    expect(ar.unitUsd('37'), '37 دولارًا');
    expect(ar.unitUsd('5'), '5 دولارات');
    expect(ar.unitUsd('2'), '2 دولار');
    expect(ar.unitUsd('100'), '100 دولار');
    expect(ar.unitUsd('12.50'), '12.50 دولار');
    expect(ar.goldPriceSpoken('2,345'), '2,345 دولارًا أمريكيًا');
    expect(ar.goldPriceSpoken('2,345.67'), '2,345.67 دولار أمريكي');
    expect(ar.unitMinutes('15'), '15 دقيقة');
    expect(ar.unitMinutes('5'), '5 دقائق');
    expect(ar.unitDays('30'), '30 يومًا');
    expect(ar.unitDays('7'), '7 أيام');
    expect(ar.dashPlanTrial(14), '14 يومًا مجانًا');
    expect(ar.trTradesCount('4'), '4 صفقات ذهب مغلقة');
    expect(ar.trTradesCount('25'), '25 صفقة ذهب مغلقة');
    expect(ar.sdPoints('8'), '8 نقاط');
    expect(ar.chatCount('12', '500'), '12 من 500 حرف');
    expect(ar.chatCount('12', '2000'), '12 من 2000 حرف');
    expect(ar.chatCount('12', '280'), '12 من 280 حرفًا');
    // الإنجليزي ما بيتغيّر
    expect(en.unitUsd('37'), '37 USD');
  });
}
