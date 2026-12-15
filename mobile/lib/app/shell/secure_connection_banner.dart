import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/data/network_status.dart';
import '../../core/network/secure_connection.dart';
import '../../core/theme/theme_context.dart';
import '../../features/markets/data/instrument_resolver.dart';
import '../../l10n/app_localizations.dart';

/// AUD1a: شريط فوق شريط التنقل لما طلب فشل بسبب الشهادة (غالبًا تاريخ الجهاز
/// غلط): "Couldn't connect securely · Check your phone's date and time" +
/// Try again. بيختفي لحاله أول ما الخادم يرد. بلا اتصال: شريط الـ offline بس.
class SecureConnectionBanner extends ConsumerWidget {
  const SecureConnectionBanner({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final show = ref.watch(secureConnectionProblemProvider) &&
        ref.watch(networkStatusProvider) != NetworkStatus.offline;
    return AnimatedSize(
      duration: context.motion(AppMotion.base),
      curve: AppMotion.out,
      alignment: Alignment.bottomCenter,
      child: show ? const _Row() : const SizedBox(width: double.infinity),
    );
  }
}

class _Row extends ConsumerWidget {
  const _Row();

  void _retry(WidgetRef ref) {
    ref.read(secureConnectionProblemProvider.notifier).report(false);
    // الذهب ما انقرا (نفس الخطأ) → منسأل الخادم من جديد؛ إذا لسا غلط بيرجع الشريط
    final current = ref.read(resolvedInstrumentsProvider);
    if (current.hasError || (current.valueOrNull?.isEmpty ?? false)) ref.invalidate(resolvedInstrumentsProvider);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    return Semantics(
      liveRegion: true,
      container: true,
      child: Material(
        color: Color.alphaBlend(c.warningSoft, c.raised),
        child: Padding(
          padding: EdgeInsetsDirectional.fromSTEB(gutter, AppSpacing.xxs, AppSpacing.xxs, AppSpacing.xxs),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(
                padding: const EdgeInsets.only(top: AppSpacing.sm),
                child: Icon(Icons.schedule_rounded, size: AppSizes.iconMd, color: c.warning),
              ),
              const SizedBox(width: AppSpacing.sm),
              // الزر تحت النص (بحجم خط كبير ما بيعصر النص)
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Padding(
                      padding: const EdgeInsets.only(top: AppSpacing.sm),
                      child: Text.rich(
                        TextSpan(children: [
                          TextSpan(
                            text: '${l10n.secureConnectionFailedTitle}  ',
                            style: text.labelLarge!.copyWith(color: c.warning),
                          ),
                          TextSpan(text: l10n.checkDeviceDateTimeHint, style: text.bodySmall!.copyWith(color: c.fg2)),
                        ]),
                      ),
                    ),
                    TextButton(
                      onPressed: () => _retry(ref),
                      style: TextButton.styleFrom(
                        minimumSize: const Size(AppSizes.minTap, AppSizes.minTap),
                        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs),
                      ),
                      child: Text(l10n.tryAgain),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
