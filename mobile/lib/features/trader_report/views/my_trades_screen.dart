import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/platform/single_pick.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../coach/widgets/coach_format.dart' show CoachPill;
import '../data/report_file.dart';
import '../data/saved_reports_repository.dart';
import '../view_models/trader_report_view_models.dart';
import '../widgets/trader_labels.dart';
import '../widgets/trader_report_sheets.dart';

/// "صفقاتي": التقارير المحفوظة على هالهاتف (الأحدث أول)، "تحليل تقرير جديد"،
/// شرح تصدير التقرير من MT5. السحب على سطر = حذف + Undo.
class MyTradesScreen extends ConsumerStatefulWidget {
  const MyTradesScreen({super.key});

  @override
  ConsumerState<MyTradesScreen> createState() => _MyTradesScreenState();
}

class _MyTradesScreenState extends ConsumerState<MyTradesScreen> {
  bool _picking = false;

  /// FINAL-PICKER: نقرة تانية وهو شغّال = مهملة؛ already_active أو منتقي ضايع
  /// (مثلًا قفل التطبيقات قطعه) = الزر بيرجع جاهز لمحاولة جديدة
  final _pick = SinglePick();

  @override
  void dispose() {
    _pick.dispose();
    super.dispose();
  }

  /// اختيار → فحص → تأكيد → شاشة التحليل. "اختيار ملف آخر" من شاشة الخطأ بيرجع هون.
  Future<void> _analyseNew() async {
    if (_picking || _pick.busy) return;
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _picking = true);
    ReportUpload? upload;
    try {
      upload = await _pick.run(
        () => ref.read(reportFilePickerProvider).pick(),
        onLate: (late) {
          if (mounted && !_picking) _confirmAndAnalyse(late);
        },
      );
    } on PickerAlreadyActive {
      messenger.showSnackBar(SnackBar(content: Text(l10n.pickerInterrupted)));
    } on ReportFileException catch (e) {
      messenger.showSnackBar(SnackBar(content: Text(fileProblemText(l10n, e.problem))));
    } on Object {
      messenger.showSnackBar(SnackBar(content: Text(fileProblemText(l10n, ReportFileProblem.unreadable))));
    } finally {
      if (mounted) setState(() => _picking = false);
    }
    if (upload == null || !mounted) return;
    await _confirmAndAnalyse(upload);
  }

  Future<void> _confirmAndAnalyse(ReportUpload upload) async {
    if (!await showConfirmUploadSheet(context, upload) || !mounted) return;
    ref.read(pendingReportUploadProvider.notifier).state = upload;
    final again = await context.pushTraderAnalysis();
    if (again == true && mounted) await _analyseNew();
  }

  Future<void> _delete(SavedReportSummary item) async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    final vm = ref.read(savedReportsProvider.notifier);
    final row = await vm.delete(item.id);
    if (row == null || !mounted) return;
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(
        content: Text(l10n.trDeleted),
        action: SnackBarAction(label: l10n.undo, onPressed: () => vm.restore(row)),
      ));
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final reports = ref.watch(savedReportsProvider);

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(
              title: l10n.trListTitle,
              back: const PageBackButton(),
              icon: Icons.fact_check_outlined,
              actions: [
                IconButton(
                  tooltip: l10n.trHowToExport,
                  onPressed: () => showExportHelpSheet(context),
                  style: IconButton.styleFrom(minimumSize: const Size.square(AppSizes.minTap)),
                  icon: const Icon(Icons.help_outline_rounded),
                ),
              ],
            ),
            Expanded(
              child: ListView(
                padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.xxl),
                children: [
                  Text(l10n.trListIntro, style: context.textTheme.bodyMedium),
                  const SizedBox(height: AppSpacing.md),
                  AppButton(
                    label: l10n.trNewAnalysis,
                    icon: Icons.upload_file_rounded,
                    loading: _picking,
                    expand: true,
                    onPressed: _analyseNew,
                  ),
                  const SizedBox(height: AppSpacing.xs),
                  AppButton.ghost(
                    label: l10n.trHowToExport,
                    icon: Icons.help_outline_rounded,
                    expand: true,
                    onPressed: () => showExportHelpSheet(context),
                  ),
                  const SizedBox(height: AppSpacing.lg),
                  ...reports.when(
                    loading: () => [
                      LoadingRegion(
                        child: Column(children: [
                          for (var i = 0; i < 3; i++) ...[
                            const Skeleton(height: AppSpacing.huge + AppSpacing.md),
                            const SizedBox(height: AppSpacing.sm),
                          ],
                        ]),
                      ),
                    ],
                    error: (_, __) => [ErrorState(message: l10n.trListError, onRetry: () => ref.invalidate(savedReportsProvider))],
                    data: (items) => items.isEmpty
                        ? [
                            EmptyState(
                              icon: Icons.fact_check_outlined,
                              title: l10n.trEmptyTitle,
                              message: l10n.trEmptyBody,
                              illustrated: true,
                            ),
                          ]
                        : [
                            Semantics(header: true, child: Text(l10n.trSavedReports, style: context.textTheme.titleMedium)),
                            const SizedBox(height: AppSpacing.xs),
                            for (final item in items) ...[
                              _ReportTile(key: ValueKey(item.id), item: item, onDelete: () => _delete(item)),
                              const SizedBox(height: AppSpacing.sm),
                            ],
                            Text(l10n.trSwipeHint, style: context.textTheme.bodySmall),
                          ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ReportTile extends StatelessWidget {
  const _ReportTile({super.key, required this.item, required this.onDelete});

  final SavedReportSummary item;
  final VoidCallback onDelete;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final score = summaryScoreText(l10n, score: item.finalScore, grade: item.grade, withheld: item.withheld);
    final period = periodText(context, item.periodFrom, item.periodTo);
    final type = item.traderType == null ? null : traderTypeName(l10n, item.traderType);
    final pillColor = item.withheld ? c.warning : (item.finalScore == null ? c.fg3 : gradeColor(c, item.grade));
    final background = DecoratedBox(
      decoration: BoxDecoration(color: c.dangerSoft, borderRadius: AppRadii.card),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.lg),
        child: Align(
          alignment: AlignmentDirectional.centerEnd,
          child: Icon(Icons.delete_outline_rounded, color: c.danger),
        ),
      ),
    );
    return Dismissible(
      key: ValueKey('dismiss-${item.id}'),
      direction: DismissDirection.endToStart,
      background: background,
      onDismissed: (_) => onDelete(),
      child: Semantics(
        customSemanticsActions: {CustomSemanticsAction(label: l10n.trDeleteAction): onDelete},
        child: AppCard(
          onTap: () => context.pushTraderReport(item.id),
          semanticLabel: stripBidiIsolates(UnitText.join([period, score, if (type != null) type])),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(period, style: context.textTheme.titleSmall),
                    if (type != null) Text(type, style: context.textTheme.bodySmall),
                    Text(l10n.trAnalysedOn(reportDate(context, item.createdAt.toLocal())), style: context.textTheme.bodySmall),
                  ],
                ),
              ),
              const SizedBox(width: AppSpacing.xs),
              Flexible(child: CoachPill(text: score, color: pillColor)),
              ExcludeSemantics(child: Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3)),
            ],
          ),
        ),
      ),
    );
  }
}
