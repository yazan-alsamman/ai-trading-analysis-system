import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../strategy_lab/view_models/strategy_lab_providers.dart';
import '../widgets/risk_template_sheet.dart';
import '../models/risk_profile.dart';
import '../models/risk_templates.dart';
import '../view_models/risk_profile_providers.dart';

/// R9b: ملخّص الحدود (صف Profile): "10,000 USD · 1% per trade · 3% a day" /
/// "10,000 دولار · 1% لكل صفقة · 3% يومياً" (كل عبارة من قالبها، الأرقام معزولة)
String riskLimitsSummary(AppLocalizations l10n, RiskProfile profile) {
  final u = UnitText(l10n);
  return UnitText.join([
    u.money(profile.accountSize, profile.displayCurrency),
    u.pctPerTrade(profile.riskPerTradePct),
    u.pctPerDay(profile.dailyLossLimitPct),
  ]);
}

/// R9: حدود المخاطرة من الخادم (Profile → Trading، أو "Edit my limits" / "Set"
/// من قسم الحجم بتفاصيل الـ AI setup). الحفظ بيرجع للشاشة يلي فتحتها.
/// - "مش محدد" (الافتراضي يلي الخادم أنشأه): شرح هادي + "Set my limits".
/// - بلا اتصال: آخر حدود انحمّلت للقراءة + سطر هادي؛ Save معطّل مع سبب.
/// - 422 من الخادم = الخطأ تحت الحقل نفسه. ما في "Reset": العقد ما فيه DELETE.
class RiskLimitsScreen extends ConsumerStatefulWidget {
  const RiskLimitsScreen({super.key, this.fromSetup = false});

  /// مفتوحة من تفاصيل AI setup (الحفظ بيرجع للـ setup، والحجم بيطلع فورًا)
  final bool fromSetup;

  @override
  ConsumerState<RiskLimitsScreen> createState() => _RiskLimitsScreenState();
}

class _RiskLimitsScreenState extends ConsumerState<RiskLimitsScreen> {
  final Map<RiskField, TextEditingController> _fields = {
    for (final f in RiskField.values) f: TextEditingController(),
  };

  /// القيم يلي انحمّلت (للمقارنة: في تغييرات؟)
  RiskLimitsInput? _baseline;

  /// "مش محدد" وكبس "Set my limits"
  bool _editing = false;
  bool _showErrors = false;
  bool _saving = false;
  Map<RiskField, String> _serverErrors = const {};
  String? _banner;

  /// MOBILE-16: قالب انطبّق ولسّا ما انحفظ (الحفظ = قواعده كاملة)
  RiskTemplate? _template;

  static final _numberOnly = [FilteringTextInputFormatter.allow(RegExp(r'[0-9.,٫٬٠-٩]'))];

  /// جوّا initState ما في setState (الـ build جاي لحالو)
  bool _initializing = true;

  @override
  void initState() {
    super.initState();
    ref.listenManual<AsyncValue<RiskProfile>>(riskProfileProvider, (_, next) {
      final profile = next.valueOrNull;
      if (profile == null) return;
      // أول تحميل، أو نسخة أحدث وما في تعديل لسّا
      if (_baseline == null || !_dirty) _fill(profile);
    }, fireImmediately: true);
    _initializing = false;
  }

  @override
  void dispose() {
    for (final c in _fields.values) {
      c.dispose();
    }
    super.dispose();
  }

  static String _text(double? value) => value == null ? '' : Formatters.trimZeros(value.toStringAsFixed(2));

  void _fill(RiskProfile profile) {
    final input = profile.toInput();
    for (final f in RiskField.values) {
      _fields[f]!.text = _text(input.valueOf(f));
    }
    _baseline = input;
    _template = null;
    if (!_initializing && mounted) setState(() {});
  }

  RiskLimitsInput get _draft {
    double? v(RiskField f) => parseUserNumber(_fields[f]!.text);
    return RiskLimitsInput(
      accountSize: v(RiskField.accountSize),
      riskPerTradePct: v(RiskField.riskPerTrade),
      dailyLossLimitPct: v(RiskField.dailyLoss),
      maxDrawdownPct: v(RiskField.maxDrawdown),
      leverage: v(RiskField.leverage),
    );
  }

  bool get _dirty {
    final base = _baseline;
    if (base == null) return false;
    if (_template != null) return true;
    for (final f in RiskField.values) {
      if (_fields[f]!.text.trim() != _text(base.valueOf(f))) return true;
    }
    return false;
  }

  String? _errorFor(AppLocalizations l10n, RiskField field) {
    if (_serverErrors[field] case final server?) return server;
    if (!_showErrors) return null;
    return switch (validateRiskLimits(_draft)[field]) {
      RiskFieldError.required => l10n.riskErrRequired,
      RiskFieldError.outOfRange => l10n.riskErrRange(Formatters.grouped(RiskBounds.maxOf(field))),
      null => null,
    };
  }

  Future<void> _save() async {
    final l10n = AppLocalizations.of(context)!;
    final input = _draft;
    setState(() {
      _serverErrors = const {};
      _banner = null;
    });
    if (validateRiskLimits(input).isNotEmpty) {
      setState(() => _showErrors = true);
      return;
    }
    if (!ref.read(labConnectionProvider).online) {
      setState(() => _banner = l10n.riskOfflineSave);
      return;
    }
    setState(() => _saving = true);
    try {
      await ref.read(riskProfileProvider.notifier).save(input, template: _template);
      if (!mounted) return;
      _baseline = input;
      _template = null;
      _saving = false;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.riskLimitsSaved)));
      // pop مباشر (المحفوظ = ما في تغييرات، فما في سؤال)؛ الرجوع لنفس الشاشة
      Navigator.of(context).pop();
    } on ApiException catch (e) {
      if (!mounted) return;
      final fields = <RiskField, String>{};
      for (final key in e.fieldErrors.keys) {
        final field = riskFieldOfServerKey(key);
        // نص الخادم إنجليزي: منعرض حدود العقد بلغة التطبيق تحت الحقل نفسه
        if (field != null) fields[field] = l10n.riskErrRange(Formatters.grouped(RiskBounds.maxOf(field)));
      }
      setState(() {
        _saving = false;
        _serverErrors = fields;
        _banner = e.isOffline
            ? l10n.riskOfflineSave
            : e.kind == ApiErrorKind.validation
                ? (fields.isEmpty ? l10n.riskErrServer : null)
                : l10n.riskSaveFailed;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _saving = false;
        _banner = l10n.riskSaveFailed;
      });
    }
  }

  /// MOBILE-16: "البدء من قالب" → القائمة → سؤال الاستبدال مع القيم → بالحقول بس
  /// (ولا شي بينحفظ قبل "حفظ")
  Future<void> _startFromTemplate() async {
    final template = await showRiskTemplateSheet(context);
    if (template == null || !mounted) return;
    if (!await confirmRiskTemplate(context, template) || !mounted) return;
    final next = _draft.withTemplate(template);
    setState(() {
      for (final f in [RiskField.riskPerTrade, RiskField.dailyLoss, RiskField.maxDrawdown]) {
        _fields[f]!.text = _text(next.valueOf(f));
      }
      _template = template;
      _serverErrors = const {};
      _banner = null;
    });
  }

  Future<bool> _confirmDiscard() async {
    final l10n = AppLocalizations.of(context)!;
    final discard = await showDialog<bool>(
      context: context,
      animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (dialogContext) => AlertDialog(
        title: Text(l10n.discardChangesTitle),
        content: Text(l10n.discardChangesBody),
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
    final state = ref.watch(riskProfileProvider);
    final online = ref.watch(labConnectionProvider.select((c) => c.online));
    final profile = state.valueOrNull;

    final Widget body;
    if (profile != null) {
      body = profile.isSet || _editing ? _form(context, profile, online) : _NotSet(onSet: () => setState(() => _editing = true));
    } else if (state.isLoading) {
      body = LoadingRegion(
        child: ListView(
          padding: EdgeInsets.fromLTRB(AppSpacing.gutter(context), AppSpacing.md, AppSpacing.gutter(context), 0),
          children: [
            for (var i = 0; i < 4; i++) ...[
              const Skeleton(height: AppSpacing.huge, radius: AppRadii.field),
              const SizedBox(height: AppSpacing.md),
            ],
          ],
        ),
      );
    } else if (state.error case final ApiException e when e.isOffline) {
      body = Center(
        child: SingleChildScrollView(
          child: EmptyState(
            icon: Icons.cloud_off_outlined,
            title: l10n.offlineBannerTitle,
            message: l10n.riskOfflineNoData,
          ),
        ),
      );
    } else {
      body = Center(
        child: SingleChildScrollView(
          child: ErrorState(
            message: l10n.riskLoadError,
            onRetry: () => ref.read(riskProfileProvider.notifier).retry(),
          ),
        ),
      );
    }

    return PopScope(
      canPop: !_dirty || _saving,
      onPopInvokedWithResult: (didPop, _) async {
        if (didPop) return;
        if (await _confirmDiscard() && context.mounted) {
          _baseline = _draft;
          Navigator.of(context).pop();
        }
      },
      child: Scaffold(
        body: SafeArea(
          bottom: false,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              PageHeader(title: l10n.riskLimits, back: const PageBackButton()),
              Expanded(child: body),
            ],
          ),
        ),
      ),
    );
  }

  Widget _form(BuildContext context, RiskProfile profile, bool online) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final gutter = AppSpacing.gutter(context);
    final currency = profile.displayCurrency;
    final u = UnitText(l10n);
    final rtl = Directionality.of(context) == TextDirection.rtl;
    final account = parseUserNumber(_fields[RiskField.accountSize]!.text);
    final validAccount = account != null && account > 0 && account <= RiskBounds.maxAccountSize;

    /// نسبة من الحساب → "% of account per trade · 100 USD" / "% من الحساب لكل صفقة · 100 دولار"
    String pctHelper(String unit, RiskField field) {
      final pct = parseUserNumber(_fields[field]!.text);
      if (!validAccount || pct == null || pct <= 0 || pct > RiskBounds.maxPct) return unit;
      return UnitText.join([unit, u.money(account * pct / 100, currency)]);
    }

    Widget field(RiskField which, String label, String helper,
        {String? prefix,
        String? suffix,
        TextAlign textAlign = TextAlign.start,
        TextDirection? inputDirection,
        TextInputAction action = TextInputAction.next}) {
      final error = _errorFor(l10n, which);
      // الحقل بينقرا مع وحدته (الـ helper) أو غلطه: عقدة وحدة
      return Padding(
        padding: const EdgeInsets.only(bottom: AppSpacing.md),
        child: MergeSemantics(
          child: TextField(
            controller: _fields[which],
            readOnly: !online,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            inputFormatters: _numberOnly,
            textInputAction: action,
            textAlign: textAlign,
            textDirection: inputDirection,
            style: context.type.num,
            decoration: InputDecoration(
              labelText: label,
              prefixText: prefix,
              suffixText: suffix,
              helperText: helper,
              helperMaxLines: 3,
              errorMaxLines: 3,
              errorText: error,
            ),
            onChanged: (_) => setState(() {
              if (_serverErrors.containsKey(which)) _serverErrors = {..._serverErrors}..remove(which);
            }),
            onSubmitted: action == TextInputAction.done ? (_) => _save() : null,
          ),
        ),
      );
    }

    Widget line(IconData icon, String message, {Color? color}) => Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.md),
          child: Semantics(
            container: true,
            liveRegion: true,
            label: message,
            excludeSemantics: true,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(icon, size: AppSizes.iconSm, color: color ?? c.fg2),
                const SizedBox(width: AppSpacing.xs),
                Expanded(child: Text(message, style: text.bodyMedium!.copyWith(color: color ?? c.fg2))),
              ],
            ),
          ),
        );

    return ListView(
      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, AppSpacing.xxl),
      children: [
        if (!online) line(Icons.cloud_off_outlined, l10n.riskOfflineLine),
        Text(l10n.riskFormIntro, style: text.bodyMedium!.copyWith(color: c.fg2)),
        const SizedBox(height: AppSpacing.md),
        AppButton.secondary(
          label: l10n.riskTemplateStart,
          icon: Icons.auto_awesome_mosaic_outlined,
          expand: true,
          onPressed: online && !_saving ? _startFromTemplate : null,
        ),
        const SizedBox(height: AppSpacing.md),
        if (_template case final applied?)
          line(Icons.check_circle_outline_rounded, l10n.riskTemplateApplied(riskTemplateName(l10n, applied.name))),
        const SizedBox(height: AppSpacing.xs),
        // الرمز "USD" بالخانة الصغيرة (معزول)؛ بالجملة = "الدولار"
        field(RiskField.accountSize, l10n.riskAccountLabel, l10n.riskAccountHelper(u.currencyName(currency)),
            suffix: u.iso(currency)),
        field(RiskField.riskPerTrade, l10n.riskPerTradeLabel, pctHelper(l10n.riskPerTradeUnit, RiskField.riskPerTrade),
            suffix: '%'),
        field(RiskField.dailyLoss, l10n.riskDailyLabel, pctHelper(l10n.riskDailyUnit, RiskField.dailyLoss), suffix: '%'),
        field(RiskField.maxDrawdown, l10n.riskDrawdownLabel, pctHelper(l10n.riskDrawdownUnit, RiskField.maxDrawdown),
            suffix: '%'),
        // R9b: "1:" + الرقم = "1:100" من اليسار لليمين حتى بالعربي: بالـ RTL
        // "1:" بآخر الحقل (يسار) والرقم LTR لازق فيه (كان بيطلع "100:1").
        // R9c: "1:" نفسه معزول LTR (كان بينرسم ":1" → ":1100"). العنوان
        // والشرح والغلط بيضلّوا باتجاه التطبيق؛ المكتوب أرقام بس.
        field(RiskField.leverage, l10n.riskLeverageLabel, l10n.riskLeverageUnit(u.leverage(100), u.number(100)),
            prefix: rtl ? null : u.leverageLead,
            suffix: rtl ? u.leverageLead : null,
            textAlign: rtl ? TextAlign.left : TextAlign.start,
            inputDirection: TextDirection.ltr,
            action: TextInputAction.done),
        if (_banner case final message?)
          line(Icons.info_outline_rounded, message, color: message == l10n.riskOfflineSave ? null : c.danger)
        else if (!online)
          line(Icons.info_outline_rounded, l10n.riskOfflineSave),
        const SizedBox(height: AppSpacing.xs),
        AppButton(
          label: l10n.save,
          expand: true,
          loading: _saving,
          onPressed: !online || _saving ? null : _save,
        ),
        const SizedBox(height: AppSpacing.lg),
        Text(l10n.riskFooter, style: text.bodySmall!.copyWith(color: c.fg2)),
      ],
    );
  }
}

/// "مش محدد": شرح هادي + "Set my limits" (ما في رقم مخمَّن)
class _NotSet extends StatelessWidget {
  const _NotSet({required this.onSet});

  final VoidCallback onSet;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final gutter = AppSpacing.gutter(context);
    return ListView(
      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, AppSpacing.xxl),
      children: [
        AppCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ExcludeSemantics(child: Icon(Icons.shield_outlined, size: AppSizes.iconLg, color: c.fg2)),
              const SizedBox(height: AppSpacing.sm),
              Semantics(header: true, child: Text(l10n.riskIntroTitle, style: text.titleMedium)),
              const SizedBox(height: AppSpacing.xs),
              Text(l10n.riskIntroBody, style: text.bodyMedium!.copyWith(color: c.fg2)),
              const SizedBox(height: AppSpacing.lg),
              AppButton(label: l10n.riskSetMine, expand: true, onPressed: onSet),
            ],
          ),
        ),
      ],
    );
  }
}
