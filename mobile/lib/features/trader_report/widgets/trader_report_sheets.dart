import 'package:flutter/material.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../l10n/app_localizations.dart';
import '../data/report_file.dart';
import 'trader_labels.dart';

/// رأس الـ sheet: عنوان + زر إغلاق (48 dp)
class _SheetHeader extends StatelessWidget {
  const _SheetHeader({required this.title});

  final String title;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Expanded(child: Semantics(header: true, child: Text(title, style: context.textTheme.titleMedium))),
        IconButton(
          tooltip: MaterialLocalizations.of(context).closeButtonTooltip,
          onPressed: () => Navigator.of(context).pop(),
          style: IconButton.styleFrom(minimumSize: const Size.square(AppSizes.minTap)),
          icon: const Icon(Icons.close_rounded),
        ),
      ],
    );
  }
}

/// سطر أيقونة + نص
Widget _line(BuildContext context, IconData icon, String text) => Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.xs),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(child: Icon(icon, size: AppSizes.iconMd, color: context.colors.fg2)),
          const SizedBox(width: AppSpacing.sm),
          Expanded(child: Text(text, style: context.textTheme.bodyMedium)),
        ],
      ),
    );

/// تأكيد قبل الرفع: اسم الملف، حجمه، "لا يُحفظ تقريرك على خوادمنا"، "الذهب فقط".
/// true = حلّل.
Future<bool> showConfirmUploadSheet(BuildContext context, ReportUpload upload) async {
  final ok = await showModalBottomSheet<bool>(
    context: context,
    useRootNavigator: true,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (context) => _ConfirmUploadSheet(upload: upload),
  );
  return ok ?? false;
}

class _ConfirmUploadSheet extends StatelessWidget {
  const _ConfirmUploadSheet({required this.upload});

  final ReportUpload upload;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final u = UnitText(l10n);
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(AppSpacing.lg, 0, AppSpacing.lg, AppSpacing.lg),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _SheetHeader(title: l10n.trConfirmTitle),
            const SizedBox(height: AppSpacing.xs),
            MergeSemantics(
              child: AppCard(
                child: Row(
                  children: [
                    ExcludeSemantics(child: Icon(Icons.description_outlined, size: AppSizes.iconLg, color: context.colors.accent)),
                    const SizedBox(width: AppSpacing.sm),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          // اسم الملف كما هو (LTR غالبًا)، بيلتف بدل ما ينقص
                          Text(u.iso(upload.fileName), style: context.textTheme.titleSmall),
                          Text(fileSizeText(u, upload.size), style: context.textTheme.bodySmall),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: AppSpacing.md),
            _line(context, Icons.cloud_off_outlined, l10n.trConfirmNotStored),
            _line(context, Icons.lock_outline_rounded, l10n.trConfirmSavedHere),
            _line(context, Icons.filter_alt_outlined, l10n.trConfirmGoldOnly(u.symbol('XAUUSD'))),
            _line(context, Icons.schedule_rounded, l10n.trConfirmDuration),
            const SizedBox(height: AppSpacing.md),
            AppButton(
              label: l10n.trAnalyse,
              icon: Icons.analytics_outlined,
              expand: true,
              onPressed: () => Navigator.of(context).pop(true),
            ),
            const SizedBox(height: AppSpacing.xs),
            AppButton.ghost(label: l10n.cancel, expand: true, onPressed: () => Navigator.of(context).pop(false)),
          ],
        ),
      ),
    );
  }
}

/// شلون تصدّر تقرير السجل من MT5 (الكمبيوتر والموبايل)
Future<void> showExportHelpSheet(BuildContext context) => showModalBottomSheet<void>(
      context: context,
      useRootNavigator: true,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => const _ExportHelpSheet(),
    );

class _ExportHelpSheet extends StatelessWidget {
  const _ExportHelpSheet();

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final u = UnitText(l10n);
    Widget steps(List<String> items) => Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            for (final (i, text) in items.indexed)
              Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.xs),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SizedBox(
                      width: AppSpacing.lg,
                      child: Text(u.iso('${i + 1}.'), style: context.textTheme.labelLarge),
                    ),
                    const SizedBox(width: AppSpacing.xs),
                    Expanded(child: Text(text, style: context.textTheme.bodyMedium)),
                  ],
                ),
              ),
          ],
        );
    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.85,
      maxChildSize: 0.95,
      builder: (context, controller) => SafeArea(
        child: ListView(
          controller: controller,
          padding: const EdgeInsets.fromLTRB(AppSpacing.lg, 0, AppSpacing.lg, AppSpacing.lg),
          children: [
            _SheetHeader(title: l10n.trHelpTitle),
            Text(l10n.trHelpIntro, style: context.textTheme.bodyMedium),
            const SizedBox(height: AppSpacing.md),
            Semantics(header: true, child: Text(l10n.trHelpDesktopTitle, style: context.textTheme.titleSmall)),
            const SizedBox(height: AppSpacing.xs),
            steps([l10n.trHelpDesktop1, l10n.trHelpDesktop2, l10n.trHelpDesktop3, l10n.trHelpDesktop4, l10n.trHelpDesktop5]),
            const SizedBox(height: AppSpacing.sm),
            Semantics(header: true, child: Text(l10n.trHelpMobileTitle, style: context.textTheme.titleSmall)),
            const SizedBox(height: AppSpacing.xs),
            steps([l10n.trHelpMobile1, l10n.trHelpMobile2, l10n.trHelpMobile3]),
            const SizedBox(height: AppSpacing.sm),
            _line(context, Icons.info_outline_rounded, l10n.trHelpNote(fileSizeText(u, kMaxReportBytes))),
          ],
        ),
      ),
    );
  }
}
