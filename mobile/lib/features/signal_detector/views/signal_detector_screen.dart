import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/data/clock.dart';
import '../../../core/data/network_status.dart';
import '../../../core/format/text_direction.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../core/widgets/headings.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../assistant/view_models/chart_quota_view_model.dart';
import '../../assistant/widgets/quota_line.dart';
import '../../coach/widgets/coach_format.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../markets/data/market_providers.dart';
import '../data/signal_detector_repository.dart';
import '../models/signal_check.dart';
import '../view_models/signal_detector_view_model.dart';
import '../widgets/signal_detector_labels.dart';

/// تلميح الحقل: شكل توصية (نفس placeholder الويب، رموز تداول لاتينية باللغتين)
const String kSignalFieldHint = 'XAUUSD BUY @ 4120\nSL: 4118\nTP1: 4126';

/// فحص مصداقية توصية - شاشة الإدخال (بترتيب الويب): الشرح ← نص التوصية + العدّاد
/// + لصق / أمثلة ← حصة المساعد ← الخطأ ← "افحص التوصية" ← سعر الذهب الحالي
/// وقاعدة الدخول القديم ← آخر الفحوص (بالجلسة بس) ← كيف نحسب الدرجة.
/// النص ما بينحفظ ولا بينسجّل.
class SignalDetectorScreen extends ConsumerStatefulWidget {
  const SignalDetectorScreen({super.key});

  @override
  ConsumerState<SignalDetectorScreen> createState() => _SignalDetectorScreenState();
}

class _SignalDetectorScreenState extends ConsumerState<SignalDetectorScreen> {
  final _controller = TextEditingController();

  static const int fieldMinLines = 6;
  static const int fieldMaxLines = 12;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _changed() {
    ref.read(signalDetectorViewModelProvider.notifier).clearFailure();
    setState(() {});
  }

  void _setText(String text) {
    _controller.value = TextEditingValue(text: text, selection: TextSelection.collapsed(offset: text.length));
    _changed();
  }

  Future<void> _paste() async {
    final l10n = AppLocalizations.of(context)!;
    AppHaptics.selection();
    final data = await Clipboard.getData(Clipboard.kTextPlain);
    final pasted = data?.text;
    if (!mounted) return;
    if (pasted == null || pasted.trim().isEmpty) {
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.sdPasteEmpty)));
      return;
    }
    // مكان المؤشر (أو بدل المحدّد)؛ بلا مؤشر = آخر النص
    final value = _controller.value;
    final sel = value.selection.isValid ? value.selection : TextSelection.collapsed(offset: value.text.length);
    final next = value.text.replaceRange(sel.start, sel.end, pasted);
    _controller.value =
        TextEditingValue(text: next, selection: TextSelection.collapsed(offset: sel.start + pasted.length));
    _changed();
  }

  Future<void> _examples() async {
    AppHaptics.light();
    final symbol = ref.read(goldSymbolProvider);
    final live = symbol == null ? null : ref.read(quoteProvider(symbol))?.price;
    final picked = await showModalBottomSheet<String>(
      useRootNavigator: true,
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (context) => _ExamplesSheet(livePrice: live),
    );
    if (picked != null && mounted) _setText(picked);
  }

  Future<void> _check() async {
    AppHaptics.selection();
    FocusScope.of(context).unfocus();
    final id = await ref.read(signalDetectorViewModelProvider.notifier).check(_controller.text);
    if (!mounted) return;
    if (id != null) {
      await context.pushSignalCheckResult(id);
    } else if (ref.read(signalDetectorViewModelProvider).failure case final failure?) {
      final l10n = AppLocalizations.of(context)!;
      SemanticsService.sendAnnouncement(View.of(context), signalFailureText(l10n, failure), Directionality.of(context));
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final u = UnitText(l10n);
    final gutter = AppSpacing.gutter(context);
    final state = ref.watch(signalDetectorViewModelProvider);
    final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;
    final quota = ref.watch(chatQuotaNowProvider);
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();
    final symbol = ref.watch(goldSymbolProvider);
    final live = symbol == null ? null : ref.watch(quoteProvider(symbol))?.price;

    final prepared = SignalDetectorViewModel.prepared(_controller.text);
    const max = ApiSignalDetectorRepository.maxChars;
    final tooLong = prepared.length > max;
    final canCheck = !offline && !state.checking && SignalDetectorViewModel.canSend(_controller.text);
    final failure = state.failure;
    final counter = l10n.sdCounter('${prepared.length}', '$max');

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: EdgeInsetsDirectional.fromSTEB(gutter - AppSpacing.sm, AppSpacing.xs, gutter, AppSpacing.xs),
              child: Row(
                children: [
                  const PageBackButton(),
                  const SizedBox(width: AppSpacing.xxs),
                  Expanded(child: Semantics(header: true, child: Text(l10n.sdTitle, style: text.titleLarge))),
                ],
              ),
            ),
            Expanded(
              child: ListView(
                keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
                padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
                children: [
                  Text(l10n.sdIntro, style: text.bodyMedium),
                  const SizedBox(height: AppSpacing.xxs),
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      ExcludeSemantics(
                          child: Icon(Icons.auto_awesome_outlined, size: AppSizes.iconSm, color: c.forecast)),
                      const SizedBox(width: AppSpacing.xs),
                      Expanded(child: Text(l10n.sdMethodNote, style: text.bodySmall!.copyWith(color: c.fg3))),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.md),
                  AppCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        AppTextField(
                          controller: _controller,
                          label: l10n.sdFieldLabel,
                          hint: kSignalFieldHint,
                          errorText: tooLong ? l10n.sdTooLong(u.iso('$max')) : null,
                          minLines: fieldMinLines,
                          maxLines: fieldMaxLines,
                          keyboardType: TextInputType.multiline,
                          textDirection: textDirectionFor(_controller.text, Directionality.of(context)),
                          onChanged: (_) => _changed(),
                        ),
                        const SizedBox(height: AppSpacing.xxs),
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Expanded(child: Text(l10n.sdFieldNote, style: text.bodySmall!.copyWith(color: c.fg3))),
                            const SizedBox(width: AppSpacing.xs),
                            Semantics(
                              label: l10n.sdCounterSpoken('${prepared.length}', '$max'),
                              excludeSemantics: true,
                              child: Text(
                                counter,
                                style: context.type.numSmall.copyWith(color: tooLong ? c.danger : c.fg3),
                                textDirection: TextDirection.ltr,
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: AppSpacing.xs),
                        Wrap(
                          spacing: AppSpacing.xs,
                          runSpacing: AppSpacing.xs,
                          children: [
                            AppButton.secondary(
                              label: l10n.sdPaste,
                              icon: Icons.content_paste_rounded,
                              compact: true,
                              onPressed: state.checking ? null : _paste,
                            ),
                            AppButton.secondary(
                              label: l10n.sdExamples,
                              icon: Icons.lightbulb_outline_rounded,
                              compact: true,
                              onPressed: state.checking ? null : _examples,
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: AppSpacing.md),
                  if (offline)
                    _Line(icon: Icons.cloud_off_outlined, text: l10n.sdOfflineLine, color: c.warning)
                  else if (quota != null)
                    QuotaLine(kind: QuotaKind.signal, quota: quota, now: now),
                  // غير متصل: سطر الاتصال فوق بيكفي (ما منكرّر نفس المعنى)
                  if (failure != null && !(offline && failure.kind == SignalCheckFailureKind.offline)) ...[
                    const SizedBox(height: AppSpacing.sm),
                    Semantics(
                      container: true,
                      liveRegion: true,
                      child: _Line(
                        icon: signalFailureIcon(failure),
                        text: signalFailureText(l10n, failure),
                        color: failure.kind == SignalCheckFailureKind.offline ||
                                failure.kind == SignalCheckFailureKind.busy
                            ? c.warning
                            : c.danger,
                      ),
                    ),
                  ],
                  const SizedBox(height: AppSpacing.md),
                  AppButton(
                    label: state.checking ? l10n.sdChecking : l10n.sdCheck,
                    icon: Icons.fact_check_outlined,
                    expand: true,
                    loading: state.checking,
                    onPressed: canCheck ? _check : null,
                  ),
                  const SizedBox(height: AppSpacing.sm),
                  if (live != null)
                    _Line(
                      icon: Icons.sensors_rounded,
                      text: l10n.sdLivePrice(u.number(live)),
                      color: c.fg3,
                    ),
                  _Line(
                    icon: Icons.schedule_rounded,
                    text: l10n.sdStaleRule(u.money(SignalRulesDoc.staleEntryAboveUsd, 'USD', decimals: 0)),
                    color: c.fg3,
                  ),
                  if (state.recent.isNotEmpty) ...[
                    const SizedBox(height: AppSpacing.xl),
                    _RecentChecks(entries: state.recent, now: now),
                  ],
                  const SizedBox(height: AppSpacing.xl),
                  const _RulesCard(),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// سطر صغير: أيقونة + نص
class _Line extends StatelessWidget {
  const _Line({required this.icon, required this.text, required this.color});

  final IconData icon;
  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: AppSpacing.xxs),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ExcludeSemantics(child: Icon(icon, size: AppSizes.iconSm, color: color)),
            const SizedBox(width: AppSpacing.xs),
            Expanded(child: Text(text, style: context.textTheme.bodySmall!.copyWith(color: context.colors.fg2))),
          ],
        ),
      );
}

/// الأمثلة (نفس أمثلة الويب): الاختيار بيحطّ المثال بالحقل
class _ExamplesSheet extends StatelessWidget {
  const _ExamplesSheet({required this.livePrice});

  final double? livePrice;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);
    final examples = signalExamples(l10n, livePrice);
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.only(bottom: AppSpacing.md),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: EdgeInsets.symmetric(horizontal: gutter),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Semantics(header: true, child: Text(l10n.sdExamples, style: context.textTheme.titleLarge)),
                  const SizedBox(height: AppSpacing.xxs),
                  Text(l10n.sdExamplesBody, style: context.textTheme.bodyMedium),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.sm),
            for (final e in examples)
              ListTile(
                contentPadding: EdgeInsets.symmetric(horizontal: gutter, vertical: AppSpacing.xxs),
                minTileHeight: AppSizes.minTap,
                leading: Icon(Icons.format_quote_rounded, color: c.fg3),
                title: Text(e.label, style: context.textTheme.titleSmall),
                subtitle: Text(
                  e.text,
                  maxLines: 3,
                  overflow: TextOverflow.ellipsis,
                  style: context.textTheme.bodySmall!.copyWith(color: c.fg2),
                  textDirection: textDirectionFor(e.text, Directionality.of(context)),
                ),
                onTap: () => Navigator.of(context).pop(e.text),
              ),
          ],
        ),
      ),
    );
  }
}

/// آخر الفحوص بهالجلسة (بالذاكرة بس): الحكم، الدرجة، الوقت، أول سطر
class _RecentChecks extends StatelessWidget {
  const _RecentChecks({required this.entries, required this.now});

  final List<SignalCheckEntry> entries;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(header: true, child: Eyebrow(l10n.sdRecentTitle)),
        const SizedBox(height: AppSpacing.xxs),
        Text(l10n.sdRecentNote, style: context.textTheme.bodySmall!.copyWith(color: c.fg3)),
        for (final e in entries) ...[
          const SizedBox(height: AppSpacing.xs),
          _RecentRow(entry: e, now: now),
        ],
      ],
    );
  }
}

class _RecentRow extends StatelessWidget {
  const _RecentRow({required this.entry, required this.now});

  final SignalCheckEntry entry;
  final DateTime now;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final r = entry.result;
    final color = verdictColor(c, r.verdict);
    final title = verdictTitle(l10n, r.verdict);
    final time = sdPriceTime(context, entry.at, now);
    final dir = Directionality.of(context);
    return AppCard(
      semanticLabel: l10n.sdRecentSpoken(title, '${r.score}', time, entry.preview),
      onTap: () => context.pushSignalCheckResult(entry.id),
      child: Row(
        children: [
          SizedBox(
            width: AppSizes.minTap,
            child: Text(
              '${r.score}',
              style: context.type.num.copyWith(color: color),
              textAlign: TextAlign.center,
              textDirection: TextDirection.ltr,
            ),
          ),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  spacing: AppSpacing.xs,
                  runSpacing: AppSpacing.xxs,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    CoachPill(text: title, color: color),
                    Text(time, style: context.type.numSmall.copyWith(color: c.fg3)),
                  ],
                ),
                if (entry.preview.isNotEmpty) ...[
                  const SizedBox(height: AppSpacing.xxs),
                  Text(
                    entry.preview,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: context.textTheme.bodySmall!.copyWith(color: c.fg2),
                    textDirection: textDirectionFor(entry.preview, dir),
                  ),
                ],
              ],
            ),
          ),
          Icon(Icons.chevron_right_rounded, color: c.fg3, textDirection: dir),
        ],
      ),
    );
  }
}

/// "كيف نحسب الدرجة" (جدول الويب الثابت، مطوي)
class _RulesCard extends StatelessWidget {
  const _RulesCard();

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final u = UnitText(l10n);
    String minus(int n) => u.iso('−$n');
    final rows = <(String, String)>[
      (l10n.sdRuleMissingStop, minus(SignalRulesDoc.missingStop)),
      (l10n.sdRuleInverted, minus(SignalRulesDoc.inverted)),
      (l10n.sdRuleRrTrap, minus(SignalRulesDoc.rrTrap)),
      (l10n.sdRuleWideStop(u.iso('${SignalRulesDoc.wideStopAbovePoints}')), minus(SignalRulesDoc.wideStop)),
      (
        l10n.sdRuleStale(u.money(SignalRulesDoc.staleEntryAboveUsd, 'USD', decimals: 0)),
        minus(SignalRulesDoc.staleEntry)
      ),
      (l10n.sdRuleHype(minus(SignalRulesDoc.hypeMax)), minus(SignalRulesDoc.hypeEach)),
      (l10n.sdRuleAd, minus(SignalRulesDoc.advertisement)),
    ];
    return AppCard(
      padding: EdgeInsets.zero,
      child: ExpansionTile(
        tilePadding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.xxs),
        childrenPadding: const EdgeInsets.only(left: AppSpacing.md, right: AppSpacing.md, bottom: AppSpacing.md),
        shape: const RoundedRectangleBorder(borderRadius: AppRadii.card),
        collapsedShape: const RoundedRectangleBorder(borderRadius: AppRadii.card),
        title: Text(l10n.sdRulesTitle, style: context.textTheme.titleSmall),
        subtitle: Text(l10n.sdRulesMeta, style: context.textTheme.bodySmall!.copyWith(color: c.fg3)),
        expandedCrossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(child: Text(l10n.sdRuleCol, style: context.textTheme.labelMedium!.copyWith(color: c.fg3))),
              Text(l10n.sdPointsCol, style: context.textTheme.labelMedium!.copyWith(color: c.fg3)),
            ],
          ),
          for (final (rule, points) in rows) ...[
            Divider(height: AppSpacing.md, thickness: 1, color: c.hairline),
            MergeSemantics(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(child: Text(rule, style: context.textTheme.bodyMedium)),
                  const SizedBox(width: AppSpacing.sm),
                  Text(stripBidiIsolates(points),
                      style: context.type.numSmall.copyWith(color: c.fg), textDirection: TextDirection.ltr),
                ],
              ),
            ),
          ],
          const SizedBox(height: AppSpacing.sm),
          Text(
            l10n.sdRulesBands(
              u.iso('${SignalRulesDoc.professionalFrom}'),
              u.iso('${SignalRulesDoc.highRiskFrom}'),
              u.iso('${SignalRulesDoc.professionalFrom - 1}'),
            ),
            style: context.textTheme.bodySmall!.copyWith(color: c.fg3),
          ),
        ],
      ),
    );
  }
}
