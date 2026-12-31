import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../../models/user_model.dart';
import '../../auth/auth_state.dart';
import '../data/custom_strategies_repository.dart';
import '../models/custom_strategy_models.dart';
import '../view_models/custom_strategies_providers.dart';
import '../view_models/strategy_lab_providers.dart';
import '../widgets/condition_sheet.dart';
import '../widgets/custom_strategy_text.dart';
import '../widgets/strategy_lab_widgets.dart';

/// R7d: إنشاء / تعديل استراتيجية (باني القواعد). من فوق لتحت: الملخّص، الاسم،
/// النوع، الإشارات (شراء / بيع / كلاهما)، ولكل جهة: و / أو + الشروط (جملة لكل
/// شرط، تعديل / نقل / إزالة). الحفظ: الفحص المحلي أولًا، ثم `/validate` (Prompt
/// 15: كل خطأ بمساره تحت الشرط / الحقل، والحفظ معطّل لحد ما يتغيّر التعريف
/// المرفوض؛ الخادم ما بيرد = الفحص المحلي بس مع سطر)، ثم `POST` أو `PUT`
/// (بالنسخة)؛ 422 = الخطأ تحت الحقل نفسه. رجوع بتغييرات = "تجاهل التغييرات؟".
class CustomStrategyEditorScreen extends ConsumerStatefulWidget {
  const CustomStrategyEditorScreen({super.key, this.strategyId});

  /// null = جديدة
  final String? strategyId;

  @override
  ConsumerState<CustomStrategyEditorScreen> createState() => _CustomStrategyEditorScreenState();
}

enum _Banner { fixErrors, serverInvalid, conflict, limit, offline, failed }

/// الأدوار يلي بيقدر الخادم ينشر استراتيجياتها (`PUBLISH_ROLES`؛ المتداول = 403)
bool canPublishStrategies(UserRole? role) => role == UserRole.analyst || role == UserRole.expert || role == UserRole.admin;

class _CustomStrategyEditorScreenState extends ConsumerState<CustomStrategyEditorScreen> {
  final TextEditingController _name = TextEditingController();

  String? _category;
  RuleSides _sides = RuleSides.buy;
  RuleJoin _buyJoin = RuleJoin.all;
  RuleJoin _sellJoin = RuleJoin.all;
  List<RuleCondition> _buy = const [];
  List<RuleCondition> _sell = const [];
  String _strength = 'fixed';
  int? _version;

  /// Prompt 15: `private` | `public` (افتراضي الخادم: خاصة)
  String _visibility = kVisibilityPrivate;
  String _initialVisibility = kVisibilityPrivate;

  /// `/validate`: ماشي، آخر تعريف رفضه الخادم وأخطاؤه
  bool _validating = false;
  BuilderDefinition? _rejected;
  Map<String, RuleFieldError> _serverErrors = const {};

  /// الحالة يلي انحفظت / انحمّلت (للمقارنة: في تغييرات؟)
  String _initialName = '';
  BuilderDefinition _initial = const BuilderDefinition();

  /// تعديل: تحميل التعريف
  bool _loading = false;
  Object? _loadError;
  bool _notEditable = false;

  bool _saving = false;
  bool _submitted = false;
  Map<String, RuleFieldError> _errors = const {};
  _Banner? _banner;
  String? _bannerText;

  bool get _isNew => widget.strategyId == null;

  BuilderDefinition get _definition => BuilderDefinition(
        buy: _sides.hasBuy ? RuleGroup(join: _buyJoin, children: _buy) : null,
        sell: _sides.hasSell ? RuleGroup(join: _sellJoin, children: _sell) : null,
        category: _category,
        strength: _strength,
      );

  bool get _dirty =>
      _name.text.trim() != _initialName.trim() || _definition != _initial || _visibility != _initialVisibility;

  /// الخادم رفض هالتعريف بالذات = الحفظ معطّل لحد ما يتغيّر
  bool get _serverRejected => _rejected != null && _rejected == _definition;

  @override
  void initState() {
    super.initState();
    _name.addListener(_onNameChanged);
    if (_isNew) {
      _initial = _definition;
    } else {
      _load();
    }
  }

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  void _onNameChanged() {
    if (!mounted) return;
    setState(() {
      if (_submitted) _revalidate();
    });
  }

  Future<void> _load() async {
    final id = widget.strategyId!;
    setState(() {
      _loading = true;
      _loadError = null;
    });
    try {
      if (!ref.read(labConnectionProvider).online) throw kCustomOffline;
      final detail = await ref.read(customStrategiesRepositoryProvider).get(id);
      if (!mounted) return;
      _apply(detail);
    } catch (error) {
      if (mounted) setState(() => _loadError = error);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _apply(CustomStrategyDetail detail) {
    final d = detail.definition;
    setState(() {
      _version = detail.summary.version;
      _name.text = detail.summary.name;
      _initialName = detail.summary.name;
      _visibility = detail.summary.visibility;
      _initialVisibility = detail.summary.visibility;
      _rejected = null;
      _serverErrors = const {};
      if (d == null || !d.editable) {
        _notEditable = true;
        return;
      }
      _category = d.category;
      _strength = d.strength;
      _sides = d.sides ?? RuleSides.buy;
      _buyJoin = d.buy?.join ?? RuleJoin.all;
      _sellJoin = d.sell?.join ?? RuleJoin.all;
      _buy = d.buy?.conditions ?? const [];
      _sell = d.sell?.conditions ?? const [];
      _initial = _definition;
      _errors = const {};
      _banner = null;
      _submitted = false;
    });
  }

  Iterable<String> get _takenNames => [
        for (final s in ref.read(myStrategiesProvider).valueOrNull ?? const <CustomStrategySummary>[])
          if (s.id != widget.strategyId) s.name,
      ];

  void _revalidate() {
    final catalog = ref.read(builderCatalogProvider).valueOrNull;
    if (catalog == null) return;
    _errors = validateCustomStrategy(name: _name.text, definition: _definition, catalog: catalog, takenNames: _takenNames);
    if (_serverRejected) {
      _errors = {..._serverErrors, ..._errors};
    } else if (_banner == _Banner.serverInvalid) {
      _banner = null;
    }
    if (_errors.isEmpty && _banner == _Banner.fixErrors) _banner = null;
  }

  void _edit(VoidCallback change) {
    setState(() {
      change();
      if (_submitted) _revalidate();
    });
  }

  // ── الشروط ──

  List<RuleCondition> _list(bool buy) => buy ? _buy : _sell;

  void _setList(bool buy, List<RuleCondition> next) => _edit(() => buy ? _buy = next : _sell = next);

  Future<void> _openCondition(BuilderCatalog catalog, bool buy, int? index) async {
    final list = _list(buy);
    final path = index == null ? null : conditionPath(buy ? 'buy' : 'sell', buy ? _buyJoin : _sellJoin, index);
    final rowErrors = path == null
        ? const <String, RuleFieldError>{}
        : {
            for (final e in errorsUnder(_errors, path).entries)
              if (e.key.length > path.length + 1) e.key.substring(path.length + 1): e.value,
          };
    final result = await showConditionSheet(context, catalog: catalog, initial: index == null ? null : list[index], errors: rowErrors);
    if (result == null || !mounted) return;
    final next = [...list];
    if (index == null) {
      next.add(result);
    } else {
      next[index] = result;
      // خطأ خادم قديم لهالشرط ما عاد إلو معنى
      if (path != null) _errors = {for (final e in _errors.entries) if (!e.key.startsWith(path)) e.key: e.value};
    }
    _setList(buy, next);
  }

  void _move(bool buy, int index, int delta) {
    final next = [..._list(buy)];
    final target = index + delta;
    if (target < 0 || target >= next.length) return;
    final item = next.removeAt(index);
    next.insert(target, item);
    _setList(buy, next);
  }

  void _remove(bool buy, int index) => _setList(buy, [..._list(buy)]..removeAt(index));

  // ── الحفظ ──

  Future<void> _save() async {
    final catalog = ref.read(builderCatalogProvider).valueOrNull;
    if (catalog == null || _saving || _validating) return;
    setState(() {
      _submitted = true;
      _revalidate();
      _banner = _errors.isEmpty ? null : _Banner.fixErrors;
    });
    if (_errors.isNotEmpty) return;
    if (!ref.read(labConnectionProvider).online) {
      setState(() => _banner = _Banner.offline);
      return;
    }
    final notifier = ref.read(myStrategiesProvider.notifier);
    final repo = ref.read(customStrategiesRepositoryProvider);
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    final definition = _definition;

    // ── التحقق على الخادم (Prompt 15) ──
    setState(() {
      _validating = true;
      _banner = null;
    });
    var unreachable = false;
    try {
      final result = await repo.validate(definition, id: widget.strategyId);
      if (!mounted) return;
      if (!result.valid) {
        setState(() {
          _serverErrors = placeValidationErrors(result.errors, definition);
          _rejected = definition;
          _errors = {..._serverErrors, ..._errors};
          _banner = _Banner.serverInvalid;
        });
        return;
      }
    } catch (error) {
      if (!mounted) return;
      if (!isValidationUnreachable(error)) {
        setState(() => _onSaveError(error));
        return;
      }
      unreachable = true;
    } finally {
      if (mounted) setState(() => _validating = false);
    }

    setState(() => _saving = true);
    try {
      // حذف مأجّل لسّا بينعدّ عالخادم: بيتبعت أول (الحد)
      await notifier.commitPendingRemovals();
      final name = _name.text.trim();
      final publish = _visibility == kVisibilityPublic;
      var saved = _isNew
          ? await repo.create(name: name, definition: definition, visibility: publish ? kVisibilityPublic : null)
          : await repo.replace(widget.strategyId!, version: _version ?? 1, name: name, definition: definition);
      var shareFailed = false;
      if (!_isNew && _visibility != saved.summary.visibility) {
        try {
          saved = await repo.setVisibility(saved.summary.id, _visibility);
        } catch (_) {
          shareFailed = true;
        }
      }
      if (!mounted) return;
      notifier.upsert(saved.summary);
      // جديدة = بتصير المختارة بالمختبر (إشارتها + Run فورًا)
      if (_isNew) ref.read(strategyLabSettingsProvider.notifier).selectStrategy(saved.summary.key);
      _initialName = name;
      _initial = definition;
      _initialVisibility = _visibility;
      final message = [
        if (shareFailed) l10n.ruleShareFailed else l10n.myStrategySaved,
        if (unreachable) l10n.ruleServerUnreachable,
      ].join('\n');
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(message)));
      Navigator.of(context).pop(saved.summary);
    } catch (error) {
      if (!mounted) return;
      setState(() => _onSaveError(error));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  void _onSaveError(Object error) {
    _bannerText = null;
    final fields = serverFieldErrors(error);
    if (fields.isNotEmpty) {
      _errors = {..._errors, ...fields};
      _banner = _Banner.fixErrors;
    } else if (isNameTakenError(error)) {
      _errors = {..._errors, 'name': const RuleFieldError(RuleErrorKind.nameTaken)};
      _banner = _Banner.fixErrors;
    } else if (isVersionConflict(error)) {
      _banner = _Banner.conflict;
    } else if (customLimitFrom(error) case final limit?) {
      ref.read(customStrategyLimitOverrideProvider.notifier).state = limit;
      _banner = _Banner.limit;
    } else if (error is ApiException && error.isOffline) {
      _banner = _Banner.offline;
    } else {
      _banner = _Banner.failed;
      _bannerText = apiErrorText(AppLocalizations.of(context)!, error);
    }
  }

  Future<bool> _confirmDiscard() async {
    final l10n = AppLocalizations.of(context)!;
    final discard = await showDialog<bool>(
      context: context,
      animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (dialogContext) => AlertDialog(
        title: Text(l10n.discardChangesTitle),
        content: Text(l10n.ruleDiscardBody),
        actions: [
          TextButton(onPressed: () => Navigator.of(dialogContext).pop(false), child: Text(l10n.keepEditing)),
          TextButton(onPressed: () => Navigator.of(dialogContext).pop(true), child: Text(l10n.discard)),
        ],
      ),
    );
    return discard ?? false;
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final catalog = ref.watch(builderCatalogProvider);
    final offline = ref.watch(labConnectionProvider.select((c) => !c.online));

    final Widget body;
    if (_loading || (catalog.isLoading && !catalog.hasValue)) {
      body = const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 6, radius: AppRadii.card));
    } else if (_loadError case final error?) {
      body = (error is ApiException && error.isOffline)
          ? EmptyState(icon: Icons.cloud_off_outlined, title: l10n.ruleEditorOfflineNoData)
          : ErrorState(message: l10n.myStrategyRulesError, onRetry: _load);
    } else if (catalog.valueOrNull == null) {
      final error = catalog.error;
      body = (error is ApiException && error.isOffline)
          ? EmptyState(icon: Icons.cloud_off_outlined, title: l10n.ruleEditorOfflineNoData)
          : ErrorState(message: l10n.ruleSchemaError, onRetry: () => ref.invalidate(builderCatalogProvider));
    } else if (_notEditable) {
      body = Text(l10n.myStrategyNotEditable, style: context.textTheme.bodyMedium);
    } else {
      body = _form(context, catalog.value!, offline);
    }

    return PopScope(
      canPop: !_dirty || _saving,
      onPopInvokedWithResult: (didPop, _) async {
        if (didPop) return;
        if (await _confirmDiscard() && context.mounted) {
          _initialName = _name.text;
          _initial = _definition;
          _initialVisibility = _visibility;
          Navigator.of(context).pop();
        }
      },
      child: Scaffold(
        body: SafeArea(
          bottom: false,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              PageHeader(
                title: _isNew ? l10n.ruleEditorNewTitle : l10n.ruleEditorEditTitle,
                back: const PageBackButton(),
                icon: Icons.rule_rounded,
              ),
              Expanded(
                child: ListView(
                  padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.xxl),
                  children: [body],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _form(BuildContext context, BuilderCatalog catalog, bool offline) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final sentences = definitionSentences(l10n, _definition, catalog: catalog);
    final nameError = _errors['name'];
    final categoryError = _errors['category'];
    final globalError = _errors[''];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const RuleBasedTag(),
        const SizedBox(height: AppSpacing.xs),
        Text(l10n.ruleIntro, style: text.bodyMedium),
        const SizedBox(height: AppSpacing.md),
        // ── الملخّص ──
        LabSectionTitle(l10n.ruleSummaryTitle),
        AppCard(
          child: Semantics(
            container: true,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (sentences.isEmpty)
                  Text(l10n.ruleSummaryEmpty, style: text.bodyMedium!.copyWith(color: c.fg2))
                else
                  for (final s in sentences)
                    Padding(
                      padding: const EdgeInsets.only(bottom: AppSpacing.xxs),
                      child: Text(s, style: text.bodyMedium),
                    ),
              ],
            ),
          ),
        ),
        const SizedBox(height: AppSpacing.lg),
        // ── الاسم ──
        TextField(
          controller: _name,
          inputFormatters: [LengthLimitingTextInputFormatter(kCustomNameMax)],
          textInputAction: TextInputAction.done,
          decoration: InputDecoration(
            labelText: l10n.ruleName,
            helperText: nameError == null ? l10n.ruleNameHelp : null,
            errorText: nameError == null ? null : ruleErrorText(l10n, nameError),
            errorMaxLines: 3,
          ),
        ),
        const SizedBox(height: AppSpacing.lg),
        // ── النوع ──
        LabSectionTitle(l10n.ruleType),
        Semantics(
          container: true,
          label: l10n.ruleType,
          child: Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xxs,
            children: [
              for (final cat in catalog.categories)
                ChoiceChip(
                  label: Text(ruleCategoryLabel(l10n, cat)),
                  selected: _category == cat,
                  showCheckmark: false,
                  materialTapTargetSize: MaterialTapTargetSize.padded,
                  onSelected: (_) => _edit(() => _category = cat),
                ),
            ],
          ),
        ),
        if (categoryError != null) _ErrorLine(l10n.ruleErrChooseType),
        const SizedBox(height: AppSpacing.lg),
        // ── الإشارات ──
        LabSectionTitle(l10n.ruleSignals),
        Semantics(
          container: true,
          label: l10n.ruleSignals,
          child: Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xxs,
            children: [
              for (final (side, label) in [
                (RuleSides.buy, l10n.labSignalBuy),
                (RuleSides.sell, l10n.labSignalSell),
                (RuleSides.both, l10n.ruleSidesBoth),
              ])
                ChoiceChip(
                  label: Text(label),
                  selected: _sides == side,
                  showCheckmark: false,
                  materialTapTargetSize: MaterialTapTargetSize.padded,
                  onSelected: (_) => _edit(() => _sides = side),
                ),
            ],
          ),
        ),
        if (_sides.hasBuy) _side(context, catalog, buy: true),
        if (_sides.hasSell) _side(context, catalog, buy: false),
        if (globalError != null) _ErrorLine(ruleErrorText(l10n, globalError)),
        // ── المشاركة (Prompt 15): بس للأدوار يلي بتقدر تنشر، أو إذا هي عامة أصلًا ──
        if (canPublishStrategies(ref.watch(currentUserRoleProvider)) || _initialVisibility == kVisibilityPublic) ...[
          const SizedBox(height: AppSpacing.md),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            secondary: Icon(Icons.groups_outlined, color: c.fg2),
            title: Text(l10n.ruleShareCommunity),
            subtitle: Text(l10n.ruleShareCommunityNote),
            value: _visibility == kVisibilityPublic,
            onChanged: _saving || _validating
                ? null
                : (on) => setState(() => _visibility = on ? kVisibilityPublic : kVisibilityPrivate),
          ),
        ],
        const SizedBox(height: AppSpacing.lg),
        if (_bannerFor(l10n) case final message?)
          Padding(
            padding: const EdgeInsets.only(bottom: AppSpacing.sm),
            child: Semantics(
              liveRegion: true,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(message, style: text.bodyMedium!.copyWith(color: _banner == _Banner.offline ? c.fg2 : c.danger)),
                  if (_banner == _Banner.conflict)
                    Align(
                      alignment: AlignmentDirectional.centerStart,
                      child: AppButton.ghost(label: l10n.ruleReload, compact: true, onPressed: _load),
                    ),
                ],
              ),
            ),
          ),
        if (offline && _banner != _Banner.offline)
          Padding(
            padding: const EdgeInsets.only(bottom: AppSpacing.sm),
            child: Text(l10n.ruleEditorOffline, style: text.bodySmall),
          ),
        if (_validating)
          Padding(
            padding: const EdgeInsets.only(bottom: AppSpacing.sm),
            child: Semantics(liveRegion: true, child: Text(l10n.ruleValidating, style: text.bodySmall)),
          ),
        AppButton(
          label: l10n.ruleSave,
          icon: Icons.check_rounded,
          expand: true,
          loading: _saving || _validating,
          onPressed: offline || _saving || _validating || _serverRejected ? null : _save,
        ),
      ],
    );
  }

  String? _bannerFor(AppLocalizations l10n) => switch (_banner) {
        null => null,
        _Banner.fixErrors => l10n.ruleFixErrors,
        _Banner.serverInvalid => l10n.ruleServerInvalid,
        _Banner.conflict => l10n.ruleVersionConflict,
        _Banner.limit => l10n.myStrategiesLimitReached('${ref.read(customStrategyLimitProvider)}'),
        _Banner.offline => l10n.ruleEditorOffline,
        _Banner.failed => _bannerText ?? l10n.ruleSaveFailed,
      };

  Widget _side(BuildContext context, BuilderCatalog catalog, {required bool buy}) {
    final l10n = AppLocalizations.of(context)!;
    final list = _list(buy);
    final join = buy ? _buyJoin : _sellJoin;
    final side = buy ? 'buy' : 'sell';
    final sideError = _errors[side];
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.md),
      child: AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Semantics(header: true, child: Text(buy ? l10n.ruleBuyWhen : l10n.ruleSellWhen, style: context.textTheme.titleSmall)),
            if (list.length > 1) ...[
              const SizedBox(height: AppSpacing.xs),
              Semantics(
                container: true,
                label: buy ? l10n.ruleBuyWhen : l10n.ruleSellWhen,
                child: Wrap(
                  spacing: AppSpacing.xs,
                  runSpacing: AppSpacing.xxs,
                  children: [
                    for (final (j, label) in [(RuleJoin.all, l10n.ruleJoinAll), (RuleJoin.any, l10n.ruleJoinAny)])
                      ChoiceChip(
                        label: Text(label),
                        selected: join == j,
                        showCheckmark: false,
                        materialTapTargetSize: MaterialTapTargetSize.padded,
                        onSelected: (_) => _edit(() => buy ? _buyJoin = j : _sellJoin = j),
                      ),
                  ],
                ),
              ),
            ],
            const SizedBox(height: AppSpacing.xs),
            for (var i = 0; i < list.length; i++)
              ConditionRow(
                key: ValueKey('$side-$i'),
                index: i,
                count: list.length,
                sentence: conditionSentence(l10n, list[i], catalog: catalog),
                joinWord: i == 0 ? null : (join == RuleJoin.all ? l10n.ruleAnd : l10n.ruleOr),
                hasError: errorsUnder(_errors, conditionPath(side, join, i)).isNotEmpty,
                errorText: _rowError(l10n, conditionPath(side, join, i)),
                onEdit: () => _openCondition(catalog, buy, i),
                onMoveUp: () => _move(buy, i, -1),
                onMoveDown: () => _move(buy, i, 1),
                onRemove: () => _remove(buy, i),
              ),
            if (sideError != null) _ErrorLine(ruleErrorText(l10n, sideError)),
            Align(
              alignment: AlignmentDirectional.centerStart,
              child: AppButton.ghost(
                label: l10n.ruleAddCondition,
                icon: Icons.add_rounded,
                compact: true,
                onPressed: _definition.conditionCount >= catalog.maxConditions ? null : () => _openCondition(catalog, buy, null),
              ),
            ),
          ],
        ),
      ),
    );
  }

  /// أول خطأ تحت شرط (نص الخادم إذا جاي منو؛ وإلا "صحّح هذا الشرط")
  String? _rowError(AppLocalizations l10n, String path) {
    final under = errorsUnder(_errors, path);
    if (under.isEmpty) return null;
    final first = under.values.first;
    return first.kind == RuleErrorKind.server ? ruleErrorText(l10n, first) : l10n.ruleErrRow;
  }
}

class _ErrorLine extends StatelessWidget {
  const _ErrorLine(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: AppSpacing.xxs),
        child: Text(text, style: context.textTheme.bodySmall!.copyWith(color: context.colors.danger)),
      );
}

/// صف شرط: الجملة (عقدة وحدة بتنقرا متل ما هي) + قائمة (تعديل / نقل / إزالة).
/// للقارئ الصوتي: الضغط = تعديل، والباقي custom actions.
class ConditionRow extends StatelessWidget {
  const ConditionRow({
    super.key,
    required this.index,
    required this.count,
    required this.sentence,
    required this.onEdit,
    required this.onMoveUp,
    required this.onMoveDown,
    required this.onRemove,
    this.joinWord,
    this.hasError = false,
    this.errorText,
  });

  final int index;
  final int count;
  final String sentence;

  /// "and" / "or" قبل الشرط (مش الأول)
  final String? joinWord;
  final bool hasError;
  final String? errorText;
  final VoidCallback onEdit;
  final VoidCallback onMoveUp;
  final VoidCallback onMoveDown;
  final VoidCallback onRemove;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    return Semantics(
      container: true,
      button: true,
      label: [
        l10n.ruleConditionN('${index + 1}'),
        plainRuleText(sentence),
        if (errorText != null) errorText!,
      ].join('. '),
      hint: l10n.ruleEditCondition,
      onTap: onEdit,
      customSemanticsActions: {
        if (index > 0) CustomSemanticsAction(label: l10n.ruleMoveUp): onMoveUp,
        if (index < count - 1) CustomSemanticsAction(label: l10n.ruleMoveDown): onMoveDown,
        CustomSemanticsAction(label: l10n.ruleRemove): onRemove,
      },
      excludeSemantics: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (joinWord != null)
            Padding(
              padding: const EdgeInsetsDirectional.only(start: AppSpacing.xs),
              child: Text(joinWord!.toUpperCase(), style: text.labelSmall!.copyWith(color: c.fg3)),
            ),
          InkWell(
            onTap: onEdit,
            borderRadius: AppRadii.card,
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: AppSizes.minTap),
              child: Row(
                children: [
                  Expanded(
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: AppSpacing.xs),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(sentence, style: text.bodyMedium),
                          if (errorText != null)
                            Text(errorText!, style: text.bodySmall!.copyWith(color: c.danger)),
                        ],
                      ),
                    ),
                  ),
                  PopupMenuButton<int>(
                    tooltip: l10n.myStrategyMore,
                    icon: Icon(Icons.more_vert_rounded, color: hasError ? c.danger : c.fg2),
                    onSelected: (v) => switch (v) {
                      0 => onEdit(),
                      1 => onMoveUp(),
                      2 => onMoveDown(),
                      _ => onRemove(),
                    },
                    itemBuilder: (_) => [
                      PopupMenuItem(value: 0, child: Text(l10n.ruleEditCondition)),
                      if (index > 0) PopupMenuItem(value: 1, child: Text(l10n.ruleMoveUp)),
                      if (index < count - 1) PopupMenuItem(value: 2, child: Text(l10n.ruleMoveDown)),
                      PopupMenuItem(value: 3, child: Text(l10n.ruleRemove)),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
