import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../l10n/app_localizations.dart';
import '../models/custom_strategy_models.dart';
import '../models/strategy_lab_models.dart';
import 'custom_strategy_text.dart';
import 'strategy_lab_widgets.dart';

// ═══════════════════════════════════════════════════════════
// R7d: شرط واحد بالباني (bottom sheet): العامل، الطرف الأول (مؤشر + إعداداته /
// سعر)، والطرف التاني (رقم / مؤشر / سعر) أو "من … إلى …" أو عدد الشموع. الجملة
// فوق بتتحدّث مع كل تغيير. "تم" بيتحقّق بحدود الـ schema (الأخطاء تحت الحقل نفسه).
// ═══════════════════════════════════════════════════════════

/// بيفتح الشيت؛ null = إلغاء. [errors] = أخطاء الخادم لهالشرط (مسارات نسبية:
/// `left.params.length`)
Future<RuleCondition?> showConditionSheet(
  BuildContext context, {
  required BuilderCatalog catalog,
  RuleCondition? initial,
  Map<String, RuleFieldError> errors = const {},
}) =>
    showModalBottomSheet<RuleCondition>(
      context: context,
      useRootNavigator: true,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (_) => ConditionSheet(catalog: catalog, initial: initial, errors: errors),
    );

/// شرط جديد افتراضي: RSI 14 أدنى من 30 (أو أول مؤشر بالكتالوج)
RuleCondition defaultCondition(BuilderCatalog catalog) {
  final rsi = catalog.indicator('rsi') ?? catalog.indicators.first;
  final level = rsi.levels.isNotEmpty ? rsi.levels.first : 0.0;
  return RuleCondition(
    op: RuleOp.lt,
    a: RuleOperand.indicator(rsi.name, params: rsi.defaults, output: rsi.outputRequired ? rsi.outputs.first : null),
    b: RuleOperand.constant(level),
  );
}

/// مسودة طرف: النصوص متل ما كتبها المستخدم (بتنقرا عند "تم")
final class _OperandDraft {
  _OperandDraft.from(RuleOperand o, BuilderCatalog catalog)
      : type = o.type,
        indicator = o.name ?? (catalog.indicator('rsi') ?? catalog.indicators.first).name,
        params = {for (final e in o.params.entries) e.key: formatRuleNumber(e.value)},
        output = o.output,
        field = o.field ?? 'close',
        value = formatRuleNumber(o.value ?? 0),
        shift = '${o.shift}',
        multiplier = formatRuleNumber(o.multiplier) {
    _fillDefaults(catalog);
  }

  OperandType type;
  String indicator;
  Map<String, String> params;
  String? output;
  String field;
  String value;
  String shift;
  String multiplier;

  /// إعدادات ناقصة = الافتراضي؛ مخرج مطلوب ناقص = الأول
  void _fillDefaults(BuilderCatalog catalog) {
    final spec = catalog.indicator(indicator);
    if (spec == null) return;
    for (final p in spec.params) {
      params.putIfAbsent(p.name, () => p.format(p.defaultValue));
    }
    if (spec.outputRequired && (output == null || !spec.outputs.contains(output))) output = spec.outputs.first;
    if (!spec.outputRequired) output = null;
  }

  void setIndicator(String name, BuilderCatalog catalog) {
    indicator = name;
    params = {};
    output = null;
    _fillDefaults(catalog);
  }

  /// الطرف، أو null مع أخطاء القراءة بـ [errors] (تحت [path])
  RuleOperand? build(String path, BuilderCatalog catalog, Map<String, RuleFieldError> errors) {
    int? shiftValue;
    final s = parseParamInput(shift);
    if (s == null) {
      errors['$path.shift'] = const RuleFieldError(RuleErrorKind.notNumber);
    } else if (s != s.roundToDouble()) {
      errors['$path.shift'] = const RuleFieldError(RuleErrorKind.notInteger);
    } else {
      shiftValue = s.round();
    }
    double? mult = 1;
    if (type != OperandType.constant) {
      mult = parseParamInput(multiplier);
      if (mult == null) errors['$path.multiplier'] = const RuleFieldError(RuleErrorKind.notNumber);
    }
    switch (type) {
      case OperandType.constant:
        final v = parseParamInput(value);
        if (v == null) {
          errors['$path.value'] = const RuleFieldError(RuleErrorKind.notNumber);
          return null;
        }
        if (shiftValue == null) return null;
        return RuleOperand.constant(v, shift: shiftValue);
      case OperandType.price:
        if (shiftValue == null || mult == null) return null;
        return RuleOperand.price(field, shift: shiftValue, multiplier: mult);
      case OperandType.indicator:
        final spec = catalog.indicator(indicator);
        final values = <String, num>{};
        var ok = true;
        for (final p in spec?.params ?? const <StrategyParamSpec>[]) {
          final v = parseParamInput(params[p.name] ?? '');
          if (v == null) {
            errors['$path.params.${p.name}'] = const RuleFieldError(RuleErrorKind.notNumber);
            ok = false;
          } else {
            values[p.name] = p.isInteger && v == v.roundToDouble() ? v.round() : v;
          }
        }
        if (!ok || shiftValue == null || mult == null) return null;
        return RuleOperand.indicator(indicator, params: values, output: output, shift: shiftValue, multiplier: mult);
    }
  }
}

class ConditionSheet extends StatefulWidget {
  const ConditionSheet({super.key, required this.catalog, this.initial, this.errors = const {}});

  final BuilderCatalog catalog;
  final RuleCondition? initial;
  final Map<String, RuleFieldError> errors;

  @override
  State<ConditionSheet> createState() => _ConditionSheetState();
}

class _ConditionSheetState extends State<ConditionSheet> {
  late RuleOp _op;
  late _OperandDraft _a;
  late _OperandDraft _b;
  late _OperandDraft _lower;
  late _OperandDraft _upper;
  late String _bars;
  late Map<String, RuleFieldError> _errors;

  /// كل تغيير بيعيد بناء الحقول (مفاتيح جديدة) لما يتغيّر المؤشر / النوع
  int _generation = 0;

  BuilderCatalog get _catalog => widget.catalog;

  @override
  void initState() {
    super.initState();
    final c = widget.initial ?? defaultCondition(_catalog);
    _op = c.op;
    _a = _OperandDraft.from(c.a, _catalog);
    _b = _OperandDraft.from(c.b ?? const RuleOperand.constant(0), _catalog);
    _lower = _OperandDraft.from(c.lower ?? const RuleOperand.constant(0), _catalog);
    _upper = _OperandDraft.from(c.upper ?? const RuleOperand.constant(100), _catalog);
    _bars = '${c.bars}';
    _errors = {...widget.errors};
  }

  String get _aKey => _op.isCompare ? 'left' : 'value';

  /// الشرط من المسودة (null = في حقل ما بينقرا) + كل الأخطاء
  (RuleCondition?, Map<String, RuleFieldError>) _build() {
    final errors = <String, RuleFieldError>{};
    final a = _a.build(_aKey, _catalog, errors);
    final b = _op.isCompare ? _b.build('right', _catalog, errors) : null;
    final lower = _op == RuleOp.between ? _lower.build('lower', _catalog, errors) : null;
    final upper = _op == RuleOp.between ? _upper.build('upper', _catalog, errors) : null;
    var bars = 3;
    if (_op.isTrend) {
      final v = parseParamInput(_bars);
      if (v == null) {
        errors['bars'] = const RuleFieldError(RuleErrorKind.notNumber);
      } else if (v != v.roundToDouble()) {
        errors['bars'] = const RuleFieldError(RuleErrorKind.notInteger);
      } else {
        bars = v.round();
      }
    }
    if (a == null || (_op.isCompare && b == null) || (_op == RuleOp.between && (lower == null || upper == null)) || errors.isNotEmpty) {
      return (null, errors);
    }
    final condition = RuleCondition(op: _op, a: a, b: b, lower: lower, upper: upper, bars: bars);
    // نفس قواعد الخادم (الحدود، المخرج، fast < slow...)؛ المسار نسبي
    for (final e in validateCondition(condition, '_', _catalog).entries) {
      errors[e.key.substring(2)] = e.value;
    }
    return (errors.isEmpty ? condition : null, errors);
  }

  void _changed() => setState(() {
        // الأخطاء القديمة بتنمسح أول ما يتغيّر شي (بترجع عند "تم" إذا لسّا موجودة)
        _errors = {};
      });

  void _done() {
    final (condition, errors) = _build();
    if (condition == null) {
      setState(() => _errors = errors);
      return;
    }
    Navigator.of(context).pop(condition);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final text = context.textTheme;
    final (preview, _) = _build();
    final sentence = preview == null ? null : plainRuleText(conditionSentence(l10n, preview, catalog: _catalog));
    final bottom = MediaQuery.viewInsetsOf(context).bottom;

    return SafeArea(
      child: Padding(
        padding: EdgeInsets.only(bottom: bottom),
        child: SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(AppSpacing.md, 0, AppSpacing.md, AppSpacing.md),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Semantics(
                header: true,
                child: Text(widget.initial == null ? l10n.ruleNewCondition : l10n.ruleEditCondition, style: text.titleMedium),
              ),
              if (sentence != null) ...[
                const SizedBox(height: AppSpacing.xs),
                Text(conditionSentence(l10n, preview!, catalog: _catalog), style: text.bodyMedium),
              ],
              const SizedBox(height: AppSpacing.md),
              // ── الطرف الأول ──
              LabSectionTitle(l10n.ruleLeft),
              _OperandEditor(
                key: ValueKey('a-$_generation'),
                draft: _a,
                path: _aKey,
                catalog: _catalog,
                types: const [OperandType.indicator, OperandType.price, OperandType.constant],
                errors: _errors,
                onChanged: _changed,
                onReset: () => setState(() => _generation++),
              ),
              const SizedBox(height: AppSpacing.md),
              // ── العامل ──
              LabSectionTitle(l10n.ruleOperator),
              DropdownButtonFormField<RuleOp>(
                key: ValueKey('op-$_generation'),
                initialValue: _op,
                isExpanded: true,
                decoration: InputDecoration(labelText: l10n.ruleOperator),
                items: [
                  for (final op in _catalog.ops)
                    DropdownMenuItem(value: op, child: Text(ruleOpName(l10n, op), overflow: TextOverflow.ellipsis)),
                ],
                onChanged: (op) {
                  if (op == null) return;
                  setState(() {
                    _op = op;
                    _errors = {};
                  });
                },
              ),
              const SizedBox(height: AppSpacing.md),
              // ── الطرف التاني ──
              if (_op.isCompare) ...[
                LabSectionTitle(l10n.ruleRight),
                _OperandEditor(
                  key: ValueKey('b-$_generation'),
                  draft: _b,
                  path: 'right',
                  catalog: _catalog,
                  types: const [OperandType.constant, OperandType.indicator, OperandType.price],
                  errors: _errors,
                  onChanged: _changed,
                  onReset: () => setState(() => _generation++),
                ),
              ] else if (_op == RuleOp.between) ...[
                LabSectionTitle(l10n.ruleLower),
                _OperandEditor(
                  key: ValueKey('l-$_generation'),
                  draft: _lower,
                  path: 'lower',
                  catalog: _catalog,
                  types: const [OperandType.constant, OperandType.indicator, OperandType.price],
                  errors: _errors,
                  onChanged: _changed,
                  onReset: () => setState(() => _generation++),
                ),
                const SizedBox(height: AppSpacing.md),
                LabSectionTitle(l10n.ruleUpper),
                _OperandEditor(
                  key: ValueKey('u-$_generation'),
                  draft: _upper,
                  path: 'upper',
                  catalog: _catalog,
                  types: const [OperandType.constant, OperandType.indicator, OperandType.price],
                  errors: _errors,
                  onChanged: _changed,
                  onReset: () => setState(() => _generation++),
                ),
              ] else
                _NumberField(
                  key: ValueKey('bars-$_generation'),
                  label: l10n.ruleBars,
                  helper: l10n.labParamRange('${_catalog.barsMin}', '${_catalog.barsMax}'),
                  initial: _bars,
                  integer: true,
                  error: _errors['bars'],
                  onChanged: (v) {
                    _bars = v;
                    _changed();
                  },
                ),
              const SizedBox(height: AppSpacing.lg),
              AppButton(label: l10n.ruleDone, expand: true, onPressed: _done),
              const SizedBox(height: AppSpacing.xs),
              AppButton.ghost(label: l10n.cancel, expand: true, onPressed: () => Navigator.of(context).pop()),
            ],
          ),
        ),
      ),
    );
  }
}

/// محرّر طرف: النوع (شرائح)، ثم المؤشر + إعداداته + الخط، أو حقل السعر، أو الرقم؛
/// + "قبل كم شمعة" و"المضاعف"
class _OperandEditor extends StatelessWidget {
  const _OperandEditor({
    super.key,
    required this.draft,
    required this.path,
    required this.catalog,
    required this.types,
    required this.errors,
    required this.onChanged,
    required this.onReset,
  });

  final _OperandDraft draft;
  final String path;
  final BuilderCatalog catalog;
  final List<OperandType> types;
  final Map<String, RuleFieldError> errors;
  final VoidCallback onChanged;

  /// تغيير بيحتاج حقول جديدة (نوع / مؤشر)
  final VoidCallback onReset;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final spec = catalog.indicator(draft.indicator);
    if (!types.contains(draft.type)) draft.type = types.first;
    String typeLabel(OperandType t) => switch (t) {
          OperandType.indicator => l10n.ruleOperandIndicator,
          OperandType.price => l10n.ruleOperandPrice,
          OperandType.constant => l10n.ruleOperandNumber,
        };
    RuleFieldError? err(String field) => errors['$path.$field'];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Wrap(
          spacing: AppSpacing.xs,
          runSpacing: AppSpacing.xxs,
          children: [
            for (final t in types)
              ChoiceChip(
                label: Text(typeLabel(t)),
                selected: draft.type == t,
                showCheckmark: false,
                materialTapTargetSize: MaterialTapTargetSize.padded,
                onSelected: (_) {
                  if (draft.type == t) return;
                  draft.type = t;
                  onReset();
                  onChanged();
                },
              ),
          ],
        ),
        const SizedBox(height: AppSpacing.xs),
        ...switch (draft.type) {
          OperandType.constant => [
              _NumberField(
                label: l10n.ruleOperandNumber,
                initial: draft.value,
                signed: true,
                error: err('value'),
                onChanged: (v) {
                  draft.value = v;
                  onChanged();
                },
              ),
            ],
          OperandType.price => [
              DropdownButtonFormField<String>(
                initialValue: catalog.priceFields.contains(draft.field) ? draft.field : catalog.priceFields.first,
                isExpanded: true,
                decoration: InputDecoration(labelText: l10n.ruleOperandPrice, errorText: err('field') == null ? null : ruleErrorText(l10n, err('field')!)),
                items: [
                  for (final f in catalog.priceFields)
                    DropdownMenuItem(value: f, child: Text(priceFieldName(l10n, f), overflow: TextOverflow.ellipsis)),
                ],
                onChanged: (f) {
                  if (f == null) return;
                  draft.field = f;
                  onChanged();
                },
              ),
            ],
          OperandType.indicator => [
              DropdownButtonFormField<String>(
                initialValue: spec == null ? null : draft.indicator,
                isExpanded: true,
                decoration: InputDecoration(
                  labelText: l10n.ruleOperandIndicator,
                  errorText: err('name') == null ? null : ruleErrorText(l10n, err('name')!),
                ),
                items: [
                  for (final i in catalog.indicators)
                    DropdownMenuItem(
                      value: i.name,
                      child: Text(indicatorLongName(l10n, i.name, serverTitle: i.title), overflow: TextOverflow.ellipsis),
                    ),
                ],
                onChanged: (name) {
                  if (name == null || name == draft.indicator) return;
                  draft.setIndicator(name, catalog);
                  onReset();
                  onChanged();
                },
              ),
              if (spec != null)
                for (final p in spec.params)
                  Padding(
                    padding: const EdgeInsets.only(top: AppSpacing.xs),
                    child: _NumberField(
                      label: indicatorParamLabel(l10n, p),
                      helper: l10n.labParamRange(p.format(p.min), p.format(p.max)),
                      initial: draft.params[p.name] ?? p.format(p.defaultValue),
                      integer: p.isInteger,
                      error: err('params.${p.name}'),
                      onChanged: (v) {
                        draft.params[p.name] = v;
                        onChanged();
                      },
                    ),
                  ),
              if (spec != null && spec.outputRequired)
                Padding(
                  padding: const EdgeInsets.only(top: AppSpacing.xs),
                  child: DropdownButtonFormField<String>(
                    initialValue: spec.outputs.contains(draft.output) ? draft.output : spec.outputs.first,
                    isExpanded: true,
                    decoration: InputDecoration(
                      labelText: l10n.ruleOutput,
                      errorText: err('output') == null ? null : ruleErrorText(l10n, err('output')!),
                    ),
                    items: [
                      for (final o in spec.outputs)
                        DropdownMenuItem(value: o, child: Text(outputName(l10n, o), overflow: TextOverflow.ellipsis)),
                    ],
                    onChanged: (o) {
                      draft.output = o;
                      onChanged();
                    },
                  ),
                ),
            ],
        },
        // ── قبل كم شمعة + المضاعف ──
        Padding(
          padding: const EdgeInsets.only(top: AppSpacing.xs),
          child: _NumberField(
            label: l10n.ruleShift,
            helper: '${l10n.ruleShiftHelp} · ${l10n.labParamRange('0', '${catalog.shiftMax}')}',
            initial: draft.shift,
            integer: true,
            error: err('shift'),
            onChanged: (v) {
              draft.shift = v;
              onChanged();
            },
          ),
        ),
        if (draft.type != OperandType.constant)
          Padding(
            padding: const EdgeInsets.only(top: AppSpacing.xs),
            child: _NumberField(
              label: l10n.ruleMultiplier,
              helper: l10n.ruleMultiplierHelp,
              initial: draft.multiplier,
              error: err('multiplier'),
              onChanged: (v) {
                draft.multiplier = v;
                onChanged();
              },
            ),
          ),
      ],
    );
  }
}

/// حقل رقم (أرقام عربية وفاصلة مقبولة، متل إعدادات المختبر)
class _NumberField extends StatelessWidget {
  const _NumberField({
    super.key,
    required this.label,
    required this.initial,
    required this.onChanged,
    this.helper,
    this.error,
    this.integer = false,
    this.signed = false,
  });

  final String label;
  final String initial;
  final String? helper;
  final RuleFieldError? error;
  final bool integer;
  final bool signed;
  final ValueChanged<String> onChanged;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return TextFormField(
      initialValue: initial,
      keyboardType: TextInputType.numberWithOptions(decimal: !integer, signed: signed),
      inputFormatters: [FilteringTextInputFormatter.allow(RegExp(signed ? r'[-−0-9٠-٩.,٫]' : r'[0-9٠-٩.,٫]'))],
      textInputAction: TextInputAction.next,
      decoration: InputDecoration(
        labelText: label,
        helperText: error == null ? helper : null,
        helperMaxLines: 3,
        errorText: error == null ? null : ruleErrorText(l10n, error!),
        errorMaxLines: 3,
      ),
      onChanged: (v) => onChanged(v.replaceAll('−', '-')),
    );
  }
}
