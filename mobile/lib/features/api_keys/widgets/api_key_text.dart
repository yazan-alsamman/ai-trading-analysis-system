import 'package:flutter/material.dart';

import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../models/api_key_models.dart';

/// FINAL-SCOPES: كل صلاحيات الخادم اليوم (`backend/app/models/api_key.py` Scope)
const kKnownApiScopes = [
  'market:read',
  'indicators:read',
  'strategies:read',
  'signals:read',
  'stream',
  'backtests:read',
  'news:read',
  'news:write',
  'triad:write',
  'apex:write',
];

/// اسم صلاحية واضح بلغة التطبيق. ولا رمز خام (`market:read`) ولا وصف الخادم
/// الإنجليزي أبدًا: صلاحية جديدة مش معروفة = «صلاحية أخرى».
bool isKnownApiScope(String scope) => kKnownApiScopes.contains(scope);

String apiScopeLabel(AppLocalizations l10n, String scope) => switch (scope) {
      'market:read' => l10n.apiScopeMarketRead,
      'indicators:read' => l10n.apiScopeIndicatorsRead,
      'strategies:read' => l10n.apiScopeStrategiesRead,
      'signals:read' => l10n.apiScopeSignalsRead,
      'stream' => l10n.apiScopeStream,
      'backtests:read' => l10n.apiScopeBacktestsRead,
      'news:read' => l10n.apiScopeNewsRead,
      'news:write' => l10n.apiScopeNewsWrite,
      'triad:write' => l10n.apiScopeTriadWrite,
      'apex:write' => l10n.apiScopeApexWrite,
      _ => l10n.apiScopeOther,
    };

/// تاريخ قصير بتوقيت الجهاز، أرقام غربية
String apiKeyDate(BuildContext context, DateTime time) =>
    westernDigits(MaterialLocalizations.of(context).formatShortDate(time.toLocal()));

/// تاريخ + ساعة بتوقيت الجهاز، أرقام غربية
String apiKeyDateTime(BuildContext context, DateTime time) {
  final local = time.toLocal();
  final loc = MaterialLocalizations.of(context);
  return westernDigits('${loc.formatShortDate(local)} ${loc.formatTimeOfDay(TimeOfDay.fromDateTime(local))}');
}

/// حالة المفتاح: ملغى / منتهي / فعّال
String apiKeyStatus(AppLocalizations l10n, ApiKeyInfo key, DateTime now) {
  if (key.revoked) return l10n.apiKeyRevoked;
  if (key.isExpired(now)) return l10n.apiKeyExpired;
  return l10n.apiKeyActive;
}

/// نص فشل عملية على مفتاح (إنشاء / تسمية / إلغاء / تحميل)
String apiKeyErrorText(AppLocalizations l10n, Object error) {
  if (error is! ApiException) return apiErrorText(l10n, error);
  if (error.isOffline) return l10n.apiKeyNeedsConnection;
  if (apiKeyLimitFrom(error) case final limit?) return l10n.apiKeyLimitReached('$limit');
  if (error.kind == ApiErrorKind.forbidden && (error.message ?? '').toLowerCase().contains('only admins')) {
    return l10n.apiKeyForbidden;
  }
  if (error.kind == ApiErrorKind.notFound) return l10n.apiKeyNotFound;
  if (error.kind == ApiErrorKind.conflict) return l10n.apiKeyAlreadyRevoked;
  if (error.statusCode == 503) return l10n.apiKeysUnavailableBody;
  return apiErrorText(l10n, error);
}
