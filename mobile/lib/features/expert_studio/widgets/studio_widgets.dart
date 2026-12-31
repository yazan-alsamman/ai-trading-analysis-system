import 'package:flutter/material.dart';

import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';

/// نص خطأ الاستوديو: الخادم بيبعت نص إنجليزي بلا رمز، فمنترجم من النوع والرمز.
/// [plans] = 409 هون معناها حد الـ 3 خطط، و404 بالإنشاء = ما في ملف.
String studioErrorText(AppLocalizations l10n, Object error, {bool plans = false, bool creating = false}) {
  if (error is! ApiException) return l10n.apiErrGeneric;
  return switch (error.kind) {
    ApiErrorKind.forbidden => l10n.studioNotExpert,
    ApiErrorKind.conflict when plans => l10n.studioPlanLimit,
    ApiErrorKind.notFound when plans && creating => l10n.studioNeedProfileFirst,
    ApiErrorKind.notFound when plans => l10n.studioPlanNotFound,
    ApiErrorKind.validation => l10n.studioCheckFields,
    ApiErrorKind.server when error.statusCode == 503 => l10n.apiErrServiceUnavailable,
    ApiErrorKind.server => l10n.apiErrGeneric,
    _ => apiErrorText(l10n, error),
  };
}

/// حالة فشل التحميل: بلا اتصال (هادية)، مش خبير (403)، 503، أو خطأ + إعادة
class StudioLoadProblem extends StatelessWidget {
  const StudioLoadProblem({super.key, required this.error, required this.onRetry});

  final Object error;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final e = error;
    if (e is ApiException && e.isOffline) {
      return EmptyState(
        icon: Icons.cloud_off_outlined,
        title: l10n.offlineBannerTitle,
        message: l10n.dashOfflineSection,
        actionLabel: l10n.tryAgain,
        onAction: onRetry,
      );
    }
    if (e is ApiException && e.kind == ApiErrorKind.forbidden) {
      return EmptyState(icon: Icons.lock_outline_rounded, title: l10n.studioNotExpert);
    }
    if (e is ApiException && e.kind == ApiErrorKind.server && e.statusCode == 503) {
      return EmptyState(
        icon: Icons.hourglass_empty_rounded,
        title: l10n.apiErrServiceUnavailable,
        actionLabel: l10n.tryAgain,
        onAction: onRetry,
      );
    }
    return ErrorState(message: e is ApiException ? studioErrorText(l10n, e) : l10n.studioLoadError, onRetry: onRetry);
  }
}

/// «N / 120» تحت الحقل (أرقام غربية بخط الأرقام)، أحمر فوق الحد
class StudioCounter extends StatelessWidget {
  const StudioCounter({super.key, required this.count, required this.max});

  final int count;
  final int max;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final over = count > max;
    return Align(
      alignment: AlignmentDirectional.centerEnd,
      child: Semantics(
        label: l10n.studioCounterSpoken('$count', '$max'),
        excludeSemantics: true,
        child: Directionality(
          textDirection: TextDirection.ltr,
          child: Text(
            l10n.studioCounter('$count', '$max'),
            style: context.type.numSmall.copyWith(color: over ? context.colors.danger : null),
          ),
        ),
      ),
    );
  }
}

/// شارة «مدفوعات تجريبية» + السطر يلي بيشرحها (ولا مرة مال حقيقي)
class StudioDemoNotice extends StatelessWidget {
  const StudioDemoNotice({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return Semantics(
      container: true,
      label: '${l10n.studioDemoBadge}. ${l10n.studioDemoNote}',
      excludeSemantics: true,
      child: Container(
        padding: const EdgeInsets.all(AppSpacing.sm),
        decoration: BoxDecoration(color: c.demoSoft, borderRadius: AppRadii.card),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.science_outlined, color: c.demo, size: AppSizes.iconSm),
            const SizedBox(width: AppSpacing.xs),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(l10n.studioDemoBadge, style: context.textTheme.labelLarge!.copyWith(color: c.demo)),
                  const SizedBox(height: AppSpacing.xxs),
                  Text(l10n.studioDemoNote, style: context.textTheme.bodySmall!.copyWith(color: c.fg)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// سؤال "تجاهل التغييرات؟" (true = تجاهل)
Future<bool> confirmStudioDiscard(BuildContext context) async {
  final l10n = AppLocalizations.of(context)!;
  final discard = await showDialog<bool>(
    context: context,
    builder: (dialogContext) => AlertDialog(
      title: Text(l10n.discardChangesTitle),
      content: Text(l10n.studioDiscardBody),
      actions: [
        TextButton(onPressed: () => Navigator.of(dialogContext).pop(false), child: Text(l10n.keepEditing)),
        TextButton(onPressed: () => Navigator.of(dialogContext).pop(true), child: Text(l10n.discard)),
      ],
    ),
  );
  return discard ?? false;
}

void showStudioSnack(BuildContext context, String message) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message)));
}
