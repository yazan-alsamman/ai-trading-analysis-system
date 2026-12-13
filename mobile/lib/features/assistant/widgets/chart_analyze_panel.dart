import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/clock.dart';
import '../../../core/data/low_data_mode.dart';
import '../../../core/data/network_status.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../l10n/app_localizations.dart';
import '../data/chart_image_picker.dart';
import '../models/chart_analysis.dart';
import '../view_models/assistant_view_model.dart';
import '../view_models/chart_quota_view_model.dart';
import 'quota_line.dart';

/// هل اختيار صورة شغّال؟ (مش بدون اتصال، مش عم يحلّل، والحصة ما خلصت حسب الخادم)
bool canAttachChart(WidgetRef ref) {
  final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;
  final analyzing = ref.watch(assistantViewModelProvider.select((s) => s.analyzing));
  final reached = ref.watch(chartQuotaNowProvider)?.reached ?? false;
  return !offline && !analyzing && !reached;
}

/// اختيار صورة الشارت: sheet (معرض / كاميرا + الحصة)، وبعدها المعاينة. ما
/// انفتحت الصورة = snackbar.
Future<void> pickChartImage(BuildContext context, WidgetRef ref) async {
  final l10n = AppLocalizations.of(context)!;
  AppHaptics.light();
  final quota = ref.read(chartQuotaNowProvider);
  final now = ref.read(clockProvider).valueOrNull ?? DateTime.now();
  final source = await showModalBottomSheet<ChartImageSource>(
    useRootNavigator: true,
    context: context,
    isScrollControlled: true,
    sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
    showDragHandle: true,
    builder: (context) => SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.only(bottom: AppSpacing.md),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: EdgeInsets.symmetric(horizontal: AppSpacing.gutter(context)),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Semantics(header: true, child: Text(l10n.asstAttachTitle, style: context.textTheme.titleLarge)),
                  const SizedBox(height: AppSpacing.xxs),
                  Text(l10n.asstAttachBody, style: context.textTheme.bodyMedium),
                  if (quota != null) ...[
                    const SizedBox(height: AppSpacing.xs),
                    QuotaLine(kind: QuotaKind.chart, quota: quota, now: now),
                  ],
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.sm),
            ListTile(
              contentPadding: EdgeInsets.symmetric(horizontal: AppSpacing.gutter(context)),
              minTileHeight: 56,
              leading: const Icon(Icons.photo_library_outlined),
              title: Text(l10n.chooseFromGallery),
              onTap: () => Navigator.of(context).pop(ChartImageSource.gallery),
            ),
            ListTile(
              contentPadding: EdgeInsets.symmetric(horizontal: AppSpacing.gutter(context)),
              minTileHeight: 56,
              leading: const Icon(Icons.photo_camera_outlined),
              title: Text(l10n.takeAPhoto),
              onTap: () => Navigator.of(context).pop(ChartImageSource.camera),
            ),
          ],
        ),
      ),
    ),
  );
  if (source == null || !context.mounted) return;
  final opened = await ref.read(assistantViewModelProvider.notifier).pickChart(source);
  if (opened || !context.mounted) return;
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(l10n.asstImageUnreadable)));
}

/// تحليل صورة الشارت: بدون صورة = الزر الرئيسي ("Analyze a chart image") مع
/// الحصة ([showAction] بالمحادثة الفاضية بس)؛ مع صورة = المعاينة.
class ChartAnalyzePanel extends ConsumerWidget {
  const ChartAnalyzePanel({super.key, this.showAction = true});

  final bool showAction;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final hasDraft = ref.watch(assistantViewModelProvider.select((s) => s.draft != null));
    if (hasDraft) return const _DraftCard();
    if (!showAction) return const SizedBox.shrink();
    return const _ActionCard();
  }
}

class _PanelFrame extends StatelessWidget {
  const _PanelFrame({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Semantics(
      container: true,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: c.card,
          borderRadius: AppRadii.heroCard,
          border: Border.all(color: c.hairline),
        ),
        child: Padding(padding: const EdgeInsets.all(AppSpacing.md), child: child),
      ),
    );
  }
}

/// الزر الرئيسي + سطر الحصة (من الخادم، أو ولا شي)
class _ActionCard extends ConsumerWidget {
  const _ActionCard();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final quota = ref.watch(chartQuotaNowProvider);
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();
    final enabled = canAttachChart(ref);

    return _PanelFrame(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ExcludeSemantics(
                child: Container(
                  width: AppSizes.minTap,
                  height: AppSizes.minTap,
                  decoration: BoxDecoration(color: c.forecastSoft, shape: BoxShape.circle),
                  child: Icon(Icons.candlestick_chart_outlined, color: c.forecast, size: AppSizes.iconLg),
                ),
              ),
              const SizedBox(width: AppSpacing.sm),
              Expanded(child: Text(l10n.chartActionBody, style: context.textTheme.bodyMedium)),
            ],
          ),
          const SizedBox(height: AppSpacing.md),
          AppButton(
            label: l10n.chartActionTitle,
            icon: Icons.add_photo_alternate_outlined,
            expand: true,
            onPressed: enabled ? () => pickChartImage(context, ref) : null,
          ),
          if (quota != null) ...[
            const SizedBox(height: AppSpacing.sm),
            QuotaLine(kind: QuotaKind.chart, quota: quota, now: now, center: !quota.reached),
            if (quota.reached) ...[
              const SizedBox(height: AppSpacing.xxs),
              Text(l10n.chartLimitChat, style: context.textTheme.bodySmall),
            ],
          ],
        ],
      ),
    );
  }
}

/// المعاينة قبل الإرسال: الصورة، النوع والحجم، Remove، وسبب الرفض (أكبر من
/// 5 MB أو نوع غلط) قبل أي إرسال. Send → تقدّم + Cancel (بينعلن). فشل = السبب
/// الموثّق + Try again (إلا لما الصورة نفسها هي المشكلة).
class _DraftCard extends ConsumerWidget {
  const _DraftCard();

  static const double previewHeight = 160;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final draft = ref.watch(assistantViewModelProvider.select((s) => s.draft));
    final status = ref.watch(assistantViewModelProvider.select((s) => s.chartStatus));
    final failure = ref.watch(assistantViewModelProvider.select((s) => s.chartFailure));
    final quota = ref.watch(chartQuotaNowProvider);
    final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();
    if (draft == null) return const SizedBox.shrink();
    final vm = ref.read(assistantViewModelProvider.notifier);
    final analyzing = status == ChartStatus.analyzing;
    final slow = ref.watch(assistantViewModelProvider.select((s) => s.chartSlow));
    final slowText = l10n.chartStillAnalysing(UnitText(l10n).minutes(2));
    final takingLong = status == ChartStatus.failed && failure?.kind == ChartFailureKind.takingLong;
    final limited = quota?.reached ?? false;
    final canSend = !analyzing && !offline && !limited && draft.problem == null;
    final decodeHeight = imageDecodeSize(
      previewHeight,
      MediaQuery.devicePixelRatioOf(context),
      ref.watch(lowDataImageScaleProvider),
    );

    final placeholder = Container(
      height: previewHeight,
      color: c.inset,
      alignment: Alignment.center,
      child: Icon(Icons.image_outlined, color: c.fg3, size: AppSizes.iconLg),
    );
    final bytes = draft.bytes;
    // فكّ الصورة على حجم العرض بس (H5b: أصغر بالـ Low data mode)
    final Widget image = bytes != null
        ? Image.memory(
            bytes,
            height: previewHeight,
            width: double.infinity,
            cacheHeight: decodeHeight,
            fit: BoxFit.cover,
            gaplessPlayback: true,
            errorBuilder: (_, __, ___) => placeholder,
          )
        : Image.file(
            File(draft.path),
            height: previewHeight,
            width: double.infinity,
            cacheHeight: decodeHeight,
            fit: BoxFit.cover,
            errorBuilder: (_, __, ___) => placeholder,
          );

    return _PanelFrame(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(
            container: true,
            image: true,
            label: l10n.chartPreviewLabel,
            excludeSemantics: true,
            child: ClipRRect(borderRadius: AppRadii.card, child: image),
          ),
          const SizedBox(height: AppSpacing.xs),
          Row(
            children: [
              Expanded(child: Text(chartSizeText(l10n, draft), style: text.bodySmall, textDirection: TextDirection.ltr)),
              AppButton.ghost(
                label: l10n.chartRemove,
                icon: Icons.close_rounded,
                onPressed: () {
                  AppHaptics.selection();
                  vm.removeChart();
                },
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.xs),
          if (draft.problem case final problem?) ...[
            // قبل الإرسال: الصورة نفسها مش مقبولة، ما في Send
            AssistantErrorLine(text: chartProblemText(l10n, problem)),
            const SizedBox(height: AppSpacing.sm),
            AppButton.secondary(
              label: l10n.chartActionTitle,
              icon: Icons.add_photo_alternate_outlined,
              expand: true,
              onPressed: canAttachChart(ref) ? () => pickChartImage(context, ref) : null,
            ),
          ] else if (analyzing) ...[
            Semantics(
              container: true,
              liveRegion: true,
              label: slow ? '${l10n.chartAnalyzing} ${stripBidiIsolates(slowText)}' : l10n.chartAnalyzing,
              excludeSemantics: true,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // تقليل الحركة: نص بس، بدون شريط بيتحرّك
                  if (!context.reduceMotion) ...[
                    ClipRRect(
                      borderRadius: AppRadii.card,
                      child: LinearProgressIndicator(color: c.forecast, backgroundColor: c.forecastSoft),
                    ),
                    const SizedBox(height: AppSpacing.xs),
                  ],
                  Text(l10n.chartAnalyzing, style: text.bodyMedium),
                  // Y2: بعد 20 ث (الـ Cancel بيضل تحت)
                  if (slow) ...[
                    const SizedBox(height: AppSpacing.xxs),
                    Text(slowText, style: text.bodySmall),
                  ],
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.sm),
            AppButton.secondary(
              label: l10n.cancel,
              icon: Icons.stop_circle_outlined,
              expand: true,
              onPressed: () {
                AppHaptics.selection();
                vm.cancelChart();
              },
            ),
          ] else ...[
            if (status == ChartStatus.failed && failure != null) ...[
              AssistantErrorLine(
                text: chartFailureText(l10n, failure, now: now),
                icon: switch (failure.kind) {
                  ChartFailureKind.offline => Icons.cloud_off_outlined,
                  ChartFailureKind.takingLong => Icons.hourglass_bottom_rounded,
                  _ => Icons.error_outline_rounded,
                },
                warning: failure.kind == ChartFailureKind.offline ||
                    failure.kind == ChartFailureKind.quota ||
                    takingLong,
              ),
              const SizedBox(height: AppSpacing.sm),
            ],
            // Y2: انقطع بعد الإرسال → "Check result" (نفس البايتات، ولا مرة صورة جديدة)
            if (takingLong)
              AppButton(
                label: l10n.chartCheckResult,
                icon: Icons.manage_search_rounded,
                expand: true,
                onPressed: canSend ? vm.checkChartResult : null,
              )
            else
              AppButton(
                label: status == ChartStatus.failed ? l10n.tryAgain : l10n.asstSend,
                icon: status == ChartStatus.failed ? Icons.refresh_rounded : Icons.send_rounded,
                expand: true,
                onPressed: canSend ? vm.analyzeChart : null,
              ),
          ],
          if (offline && !(status == ChartStatus.failed && failure?.kind == ChartFailureKind.offline)) ...[
            const SizedBox(height: AppSpacing.sm),
            Text(l10n.chartOffline, style: text.bodySmall!.copyWith(color: c.warning)),
          ],
          if (quota != null && !analyzing) ...[
            const SizedBox(height: AppSpacing.sm),
            QuotaLine(kind: QuotaKind.chart, quota: quota, now: now, center: !quota.reached),
          ],
        ],
      ),
    );
  }
}
