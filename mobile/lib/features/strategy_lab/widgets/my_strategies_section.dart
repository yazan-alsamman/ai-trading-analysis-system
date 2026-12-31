import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../models/custom_strategy_models.dart';
import '../models/strategy_lab_models.dart';
import '../view_models/custom_strategies_providers.dart';
import '../view_models/strategy_lab_providers.dart';
import 'custom_strategy_text.dart';
import 'strategy_lab_text.dart';
import 'strategy_lab_widgets.dart';

// ═══════════════════════════════════════════════════════════
// R7d: "استراتيجياتي" بالمختبر: كرت لكل استراتيجية (الاسم، ملخّص القاعدة، آخر
// تعديل بتوقيت الجهاز)، "N من 5"، فاضي = "إنشاء استراتيجية"، الحد = رسالة.
// بلا اتصال: القائمة يلي انحمّلت بتضل وكل شي بيغيّر معطّل مع سطر واضح.
// ═══════════════════════════════════════════════════════════

/// اسم استراتيجية اختبار: جاهزة (ترجمتنا) / تبعي (من القائمة، أو اللقطة
/// `config.strategy.name`، أو "استراتيجية مخصّصة")
String runStrategyName(AppLocalizations l10n, WidgetRef ref, BacktestRun run) {
  if (!isCustomStrategyKey(run.strategyKey)) return strategyPlainName(l10n, run.strategyKey);
  final mine = ref.watch(myStrategyByKeyProvider(run.strategyKey));
  return mine?.name ?? run.strategyName ?? l10n.customStrategyFallbackName;
}

/// ملخّص قاعدة استراتيجية (من تفاصيلها): جمل، أو null وهي عم تتحمّل / فشلت
List<String>? customRuleSentences(AppLocalizations l10n, WidgetRef ref, CustomStrategySummary s) {
  final detail = ref.watch(customStrategyDetailProvider((id: s.id, version: s.version))).valueOrNull;
  final def = detail?.definition;
  if (def == null) return null;
  return definitionSentences(l10n, def, catalog: ref.watch(builderCatalogProvider).valueOrNull);
}

/// مدة "Undo" قبل ما ينبعت الحذف
const Duration kCustomDeleteUndoWindow = Duration(seconds: 5);

/// القسم كلو (عنوان + عدد + كروت + إنشاء). [onUse] = اختيارها بالمختبر.
class MyStrategiesSection extends ConsumerWidget {
  const MyStrategiesSection({super.key, required this.onUse});

  final ValueChanged<CustomStrategySummary> onUse;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final text = context.textTheme;
    final mine = ref.watch(myStrategiesProvider);
    final offline = ref.watch(labConnectionProvider.select((c) => !c.online));
    final limit = ref.watch(customStrategyLimitProvider);
    final selectedKey = ref.watch(selectedStrategyProvider).valueOrNull?.strategy.key;

    final List<Widget> children;
    if (mine.valueOrNull case final list?) {
      final full = list.length >= limit;
      children = [
        Text(l10n.myStrategiesCount('${list.length}', '$limit'), style: text.bodySmall),
        const SizedBox(height: AppSpacing.xs),
        if (list.isEmpty)
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                ExcludeSemantics(child: Icon(Icons.rule_rounded, size: AppSizes.iconLg, color: context.colors.fg2)),
                const SizedBox(height: AppSpacing.xs),
                Text(l10n.myStrategiesEmptyTitle, style: text.titleSmall),
                const SizedBox(height: AppSpacing.xxs),
                Text(l10n.myStrategiesEmptyBody, style: text.bodyMedium),
              ],
            ),
          )
        else
          for (final s in list)
            Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.xs),
              child: MyStrategyCard(strategy: s, inUse: s.key == selectedKey, onUse: () => onUse(s)),
            ),
        const SizedBox(height: AppSpacing.xs),
        if (offline)
          Text(l10n.myStrategiesNeedConnection, style: text.bodySmall)
        else if (full)
          Semantics(liveRegion: true, child: Text(l10n.myStrategiesLimitReached('$limit'), style: text.bodySmall)),
        const SizedBox(height: AppSpacing.xs),
        AppButton.secondary(
          label: l10n.myStrategiesCreate,
          icon: Icons.add_rounded,
          expand: true,
          onPressed: offline || full ? null : () => context.pushCustomStrategyEditor(),
        ),
        const SizedBox(height: AppSpacing.sm),
        const CommunityStrategiesEntry(),
      ];
    } else if (mine.hasError && !mine.isLoading) {
      final error = mine.error;
      children = [
        if (error is ApiException && error.isOffline)
          Text(l10n.myStrategiesOffline, style: text.bodyMedium)
        else
          Row(
            children: [
              Expanded(child: Text(l10n.myStrategiesError, style: text.bodyMedium)),
              AppButton.ghost(label: l10n.tryAgain, compact: true, onPressed: () => ref.invalidate(myStrategiesProvider)),
            ],
          ),
      ];
    } else {
      children = [const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card))];
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [LabSectionTitle(l10n.myStrategies), ...children],
    );
  }
}

/// Prompt 15: المدخل الوحيد لـ «استراتيجيات المجتمع» (صف تحت «إنشاء استراتيجية»)
class CommunityStrategiesEntry extends StatelessWidget {
  const CommunityStrategiesEntry({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    return AppCard(
      onTap: () => context.pushCommunityStrategies(),
      semanticLabel: '${l10n.communityStrategies}. ${l10n.communityEntryBody}',
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: ExcludeSemantics(
        child: Row(
          children: [
            Icon(Icons.groups_outlined, color: c.accent, size: AppSizes.iconLg),
            const SizedBox(width: AppSpacing.sm),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(l10n.communityStrategies, style: text.titleSmall),
                  const SizedBox(height: AppSpacing.xxs),
                  Text(l10n.communityEntryBody, style: text.bodySmall!.copyWith(color: c.fg2)),
                ],
              ),
            ),
            Icon(Icons.chevron_right_rounded, color: c.fg3, size: AppSizes.iconLg),
          ],
        ),
      ),
    );
  }
}

/// كرت استراتيجية: عقدة وحدة للقارئ الصوتي (الاسم، الملخّص، آخر تعديل) + الأفعال
/// custom actions؛ بصريًا: الضغط = استخدامها بالمختبر، والقائمة ⋮ للباقي.
class MyStrategyCard extends ConsumerWidget {
  const MyStrategyCard({super.key, required this.strategy, required this.onUse, this.inUse = false});

  final CustomStrategySummary strategy;
  final VoidCallback onUse;
  final bool inUse;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final offline = ref.watch(labConnectionProvider.select((c) => !c.online));
    final detail = ref.watch(customStrategyDetailProvider((id: strategy.id, version: strategy.version)));
    final def = detail.valueOrNull?.definition;
    final sentences = customRuleSentences(l10n, ref, strategy);
    final summary = sentences == null
        ? (detail.hasError && !detail.isLoading
            ? ((detail.error is ApiException && (detail.error as ApiException).isOffline) ? l10n.myStrategyRulesOffline : l10n.myStrategyRulesError)
            : null)
        : sentences.join(' · ');
    final editable = strategy.isBuilder && def != null && def.editable;
    final cantRun = detail.valueOrNull?.valid == false;
    final edited = strategy.updatedAt == null ? null : l10n.myStrategyEdited(labDateTime(context, strategy.updatedAt!));

    Future<void> edit() => context.pushCustomStrategyEditor(strategyId: strategy.id);
    final actions = <(String, VoidCallback?)>[
      (l10n.myStrategyUse, onUse),
      (l10n.myStrategyEdit, offline || !editable ? null : edit),
      (l10n.myStrategyRename, offline ? null : () => _rename(context, ref)),
      (l10n.myStrategyDuplicate, offline ? null : () => _duplicate(context, ref)),
      (l10n.myStrategyDelete, offline ? null : () => _delete(context, ref)),
    ];

    return Semantics(
      container: true,
      button: true,
      selected: inUse,
      label: [
        strategy.name,
        if (inUse) l10n.myStrategyInUse,
        if (summary != null) plainRuleText(summary),
        if (cantRun) l10n.myStrategyCantRun,
        if (edited != null) edited,
      ].join('. '),
      hint: l10n.myStrategyOpensInLab,
      onTap: onUse,
      customSemanticsActions: {
        for (final (label, action) in actions.skip(1))
          if (action != null) CustomSemanticsAction(label: label): action,
      },
      excludeSemantics: true,
      child: AppCard(
        onTap: onUse,
        padding: const EdgeInsetsDirectional.fromSTEB(AppSpacing.md, AppSpacing.sm, AppSpacing.xxs, AppSpacing.sm),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Wrap(
                    spacing: AppSpacing.xs,
                    runSpacing: AppSpacing.xxs,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Text(strategy.name, style: text.titleSmall),
                      if (inUse)
                        DecoratedBox(
                          decoration: BoxDecoration(color: c.accentSoft, borderRadius: BorderRadius.circular(AppRadii.pill)),
                          child: Padding(
                            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: 2),
                            child: Text(l10n.myStrategyInUse, style: text.labelSmall!.copyWith(color: c.accent)),
                          ),
                        ),
                    ],
                  ),
                  const SizedBox(height: AppSpacing.xxs),
                  if (summary != null)
                    Text(summary, style: text.bodySmall, maxLines: 4, overflow: TextOverflow.ellipsis)
                  else
                    const LoadingRegion(child: Skeleton(height: AppSpacing.md, radius: AppRadii.card)),
                  if (cantRun) Text(l10n.myStrategyCantRun, style: text.bodySmall!.copyWith(color: c.danger)),
                  if (edited != null) Text(edited, style: text.labelSmall!.copyWith(color: c.fg3)),
                ],
              ),
            ),
            PopupMenuButton<int>(
              tooltip: l10n.myStrategyMore,
              icon: Icon(Icons.more_vert_rounded, color: c.fg2),
              onSelected: (i) => actions[i].$2?.call(),
              itemBuilder: (_) => [
                for (final (i, (label, action)) in actions.indexed) PopupMenuItem(value: i, enabled: action != null, child: Text(label)),
              ],
            ),
          ],
        ),
      ),
    );
  }

  void _snack(BuildContext context, String message) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  String _errorText(AppLocalizations l10n, Object error) {
    if (error is ApiException && error.isOffline) return l10n.myStrategiesNeedConnection;
    if (customLimitFrom(error) case final limit?) return l10n.myStrategiesLimitReached('$limit');
    if (isNameTakenError(error)) return l10n.ruleErrNameTaken;
    if (isUsedByCompositeError(error)) return l10n.myStrategyUsedByComposite;
    return error is ApiException ? apiErrorText(l10n, error) : l10n.myStrategyActionFailed;
  }

  /// حذف + Undo: الكرت بيختفي هلق، الـ DELETE بس لما تتسكّر الـ snackbar بلا Undo
  void _delete(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    final vm = ref.read(myStrategiesProvider.notifier);
    final CustomStrategySummary? removed;
    try {
      removed = vm.remove(strategy.id);
    } catch (error) {
      _snack(context, _errorText(l10n, error));
      return;
    }
    if (removed == null) return;
    messenger.hideCurrentSnackBar();
    final snack = messenger.showSnackBar(SnackBar(
      content: Text(l10n.myStrategyDeleted),
      // بيخلص لحالو (مع action بيضل افتراضيًا) وبعدها بس الـ DELETE
      persist: false,
      duration: kCustomDeleteUndoWindow,
      action: SnackBarAction(label: l10n.undo, onPressed: () => vm.undoRemove(removed!)),
    ));
    snack.closed.then((reason) async {
      if (reason == SnackBarClosedReason.action) return;
      try {
        await vm.commitRemove(removed!.id);
      } catch (error) {
        messenger
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text(_errorText(l10n, error))));
      }
    });
  }

  Future<void> _duplicate(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    try {
      final copy = await ref.read(myStrategiesProvider.notifier).duplicate(strategy.id);
      if (context.mounted) _snack(context, l10n.myStrategyDuplicated(copy.name));
    } catch (error) {
      if (context.mounted) _snack(context, _errorText(l10n, error));
    }
  }

  Future<void> _rename(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    final name = await showDialog<String>(
      context: context,
      animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (_) => RenameStrategyDialog(
        initial: strategy.name,
        taken: [
          for (final s in ref.read(myStrategiesProvider).valueOrNull ?? const <CustomStrategySummary>[])
            if (s.id != strategy.id) s.name,
        ],
      ),
    );
    if (name == null || name.trim() == strategy.name || !context.mounted) return;
    try {
      await ref.read(myStrategiesProvider.notifier).rename(strategy.id, name);
      if (context.mounted) _snack(context, l10n.myStrategyRenamed);
    } catch (error) {
      if (context.mounted) _snack(context, _errorText(l10n, error));
    }
  }
}

/// إعادة تسمية: نفس قواعد الاسم (1–60، مش مكرّر)
class RenameStrategyDialog extends StatefulWidget {
  const RenameStrategyDialog({super.key, required this.initial, this.taken = const []});

  final String initial;
  final List<String> taken;

  @override
  State<RenameStrategyDialog> createState() => _RenameStrategyDialogState();
}

class _RenameStrategyDialogState extends State<RenameStrategyDialog> {
  late final TextEditingController _controller = TextEditingController(text: widget.initial);
  RuleFieldError? _error;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _submit() {
    final name = _controller.text.trim();
    RuleFieldError? error;
    if (name.isEmpty) {
      error = const RuleFieldError(RuleErrorKind.required);
    } else if (name.length > kCustomNameMax) {
      error = const RuleFieldError(RuleErrorKind.tooLong, max: '$kCustomNameMax');
    } else if (widget.taken.any((t) => t.trim().toLowerCase() == name.toLowerCase())) {
      error = const RuleFieldError(RuleErrorKind.nameTaken);
    }
    if (error != null) {
      setState(() => _error = error);
      return;
    }
    Navigator.of(context).pop(name);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return AlertDialog(
      title: Text(l10n.myStrategyRenameTitle),
      content: TextField(
        controller: _controller,
        autofocus: true,
        inputFormatters: [LengthLimitingTextInputFormatter(kCustomNameMax)],
        decoration: InputDecoration(
          labelText: l10n.ruleName,
          helperText: _error == null ? l10n.ruleNameHelp : null,
          errorText: _error == null ? null : ruleErrorText(l10n, _error!),
          errorMaxLines: 3,
        ),
        onSubmitted: (_) => _submit(),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.of(context).pop(), child: Text(l10n.cancel)),
        TextButton(onPressed: _submit, child: Text(l10n.save)),
      ],
    );
  }
}
