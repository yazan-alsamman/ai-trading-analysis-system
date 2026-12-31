import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/app_text_field.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/settings_group.dart';
import '../../../l10n/app_localizations.dart';
import '../../community/models/expert_plan.dart';
import '../../community/widgets/plan_card.dart';
import '../models/studio_models.dart';
import '../view_models/studio_view_models.dart';
import '../widgets/studio_widgets.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-EXPERT-STUDIO: «خطط الاشتراك» (`/me/plans`)
// ═══════════════════════════════════════════════════════════
//
// القائمة: كل الخطط (المتوقفة معها) + «المفعّلة: N من 3» + «خطة جديدة». الحد 3
// مفعّلة (409 → «يمكن تفعيل 3 خطط كحد أقصى»). المحرّر: العملة ومدة الدفع بس
// بالإنشاء (بعده للقراءة). «إيقاف الخطة» = `DELETE` (الخطط ما بتنحذف) بعد تأكيد.

class StudioPlansScreen extends ConsumerWidget {
  const StudioPlansScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final plans = ref.watch(studioPlansProvider);
    final list = plans.valueOrNull;

    final List<Widget> body;
    if (list == null && plans.hasError) {
      body = [StudioLoadProblem(error: plans.error!, onRetry: () => ref.invalidate(studioPlansProvider))];
    } else if (list == null) {
      body = const [
        LoadingRegion(
          child: Column(children: [
            Skeleton(height: AppSizes.buttonHeight * 2, radius: AppRadii.card),
            SizedBox(height: AppSpacing.sm),
            Skeleton(height: AppSizes.buttonHeight * 2, radius: AppRadii.card),
          ]),
        ),
      ];
    } else {
      final active = activePlanCount(list);
      body = [
        Text(l10n.studioActiveCount('$active'), style: context.textTheme.bodyMedium),
        const SizedBox(height: AppSpacing.sm),
        if (list.isEmpty)
          EmptyState(icon: Icons.workspace_premium_outlined, title: l10n.studioNoPlans, message: l10n.studioNoPlansBody)
        else
          for (final (i, p) in list.indexed) ...[
            if (i > 0) const SizedBox(height: AppSpacing.sm),
            _StudioPlanCard(plan: p),
          ],
        const SizedBox(height: AppSpacing.lg),
        AppButton.secondary(
          label: l10n.studioNewPlan,
          icon: Icons.add_rounded,
          expand: true,
          onPressed: () => context.pushStudioPlanEditor(),
        ),
      ];
    }

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.studioPlans, back: const PageBackButton()),
            Expanded(
              child: RefreshIndicator(
                color: context.colors.accent,
                onRefresh: () => ref.read(studioPlansProvider.notifier).refresh(),
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
                  children: body,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _StudioPlanCard extends StatelessWidget {
  const _StudioPlanCard({required this.plan});

  final ExpertPlan plan;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final trial = plan.trialDays > 0 ? l10n.dashPlanTrial(plan.trialDays) : null;
    final status = plan.isActive ? l10n.dashPlanActive : l10n.dashPlanPaused;
    return AppCard(
      onTap: () => context.pushStudioPlanEditor(plan.id),
      semanticLabel: [plan.name, planPriceSpoken(context, plan), if (trial != null) trial, status].join('. '),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(plan.name, style: text.titleSmall!.copyWith(color: c.fg)),
                const SizedBox(height: AppSpacing.xxs),
                Text(planPriceLine(context, plan), style: text.bodyMedium),
                if (trial != null) Text(trial, style: text.bodySmall),
              ],
            ),
          ),
          const SizedBox(width: AppSpacing.xs),
          Icon(
            plan.isActive ? Icons.check_circle_outline_rounded : Icons.pause_circle_outline_rounded,
            size: AppSizes.iconSm,
            color: plan.isActive ? c.accent : c.fg3,
          ),
          const SizedBox(width: AppSpacing.xxs),
          Text(status, style: text.labelMedium!.copyWith(color: plan.isActive ? c.fg : c.fg2)),
        ],
      ),
    );
  }
}

/// خطة جديدة ([planId] null) أو تعديل خطة
class StudioPlanEditorScreen extends ConsumerStatefulWidget {
  const StudioPlanEditorScreen({super.key, this.planId});

  final String? planId;

  @override
  ConsumerState<StudioPlanEditorScreen> createState() => _StudioPlanEditorScreenState();
}

class _StudioPlanEditorScreenState extends ConsumerState<StudioPlanEditorScreen> {
  final _formKey = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _description = TextEditingController();
  final _price = TextEditingController();
  final _trial = TextEditingController(text: '0');
  String _currency = kPlanCurrencies.first;
  PlanInterval _interval = PlanInterval.month;
  Map<String, bool> _perks = const {'premium_posts': true, 'chat': true, 'signals_feed': false};
  bool _active = true;

  ExpertPlan? _plan;
  bool _ready = false;
  bool _dirty = false;
  bool _saving = false;
  Map<String, String> _fieldErrors = const {};

  bool get _isNew => widget.planId == null;

  @override
  void initState() {
    super.initState();
    for (final c in [_name, _description, _price, _trial]) {
      c.addListener(_changed);
    }
  }

  @override
  void dispose() {
    _name.dispose();
    _description.dispose();
    _price.dispose();
    _trial.dispose();
    super.dispose();
  }

  void _changed() {
    if (!_ready) return;
    setState(() {
      _dirty = true;
      _fieldErrors = const {};
    });
  }

  void _fill(ExpertPlan? plan, {required int activeCount}) {
    _ready = false;
    _plan = plan;
    if (plan == null) {
      // الحد مليان: الخطة الجديدة بتبلّش متوقفة (الخادم بيقبلها)
      _active = activeCount < kMaxActivePlans;
    } else {
      final d = PlanDraft.from(plan);
      _name.text = d.name;
      _description.text = d.description;
      _price.text = d.price;
      _trial.text = '${d.trialDays}';
      _currency = d.currency;
      _interval = d.interval;
      _perks = {...d.perks};
      _active = d.isActive;
    }
    _ready = true;
  }

  void _set(VoidCallback change) => setState(() {
        change();
        _dirty = true;
      });

  PlanDraft _draft() => PlanDraft(
        name: _name.text,
        description: _description.text,
        price: normalizePlanPrice(_price.text) ?? _price.text.trim(),
        currency: _currency,
        interval: _interval,
        trialDays: int.tryParse(_trial.text.trim()) ?? 0,
        perks: _perks,
        isActive: _active,
      );

  Future<void> _save() async {
    final l10n = AppLocalizations.of(context)!;
    if (!(_formKey.currentState?.validate() ?? false)) return;
    setState(() => _saving = true);
    final vm = ref.read(studioPlansProvider.notifier);
    try {
      final plan = _plan;
      if (plan == null) {
        await vm.create(_draft());
      } else {
        await vm.edit(plan, _draft());
      }
      if (!mounted) return;
      setState(() => _dirty = false);
      showStudioSnack(context, l10n.studioPlanSaved);
      Navigator.of(context).pop();
    } on Object catch (e) {
      if (!mounted) return;
      setState(() => _fieldErrors = e is ApiException ? e.fieldErrors : const {});
      showStudioSnack(context, studioErrorText(l10n, e, plans: true, creating: _plan == null));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _stop() async {
    final l10n = AppLocalizations.of(context)!;
    final plan = _plan;
    if (plan == null) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text(l10n.studioStopPlanTitle),
        content: Text(l10n.studioStopPlanBody),
        actions: [
          TextButton(onPressed: () => Navigator.of(dialogContext).pop(false), child: Text(l10n.cancel)),
          TextButton(onPressed: () => Navigator.of(dialogContext).pop(true), child: Text(l10n.studioStopPlan)),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    setState(() => _saving = true);
    try {
      await ref.read(studioPlansProvider.notifier).deactivate(plan);
      if (!mounted) return;
      setState(() => _dirty = false);
      showStudioSnack(context, l10n.studioPlanStopped);
      Navigator.of(context).pop();
    } on Object catch (e) {
      if (mounted) showStudioSnack(context, studioErrorText(l10n, e, plans: true));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final plans = ref.watch(studioPlansProvider);
    final list = plans.valueOrNull;

    if (!_ready && list != null) {
      final plan = _isNew ? null : list.where((p) => p.id == widget.planId).firstOrNull;
      if (_isNew || plan != null) _fill(plan, activeCount: activePlanCount(list));
    }

    final Widget body;
    if (_ready) {
      body = _form(context);
    } else if (list == null && plans.hasError) {
      body = StudioLoadProblem(error: plans.error!, onRetry: () => ref.invalidate(studioPlansProvider));
    } else if (list == null) {
      body = const LoadingRegion(child: Skeleton(height: AppSizes.buttonHeight * 4, radius: AppRadii.card));
    } else {
      body = EmptyState(icon: Icons.search_off_rounded, title: l10n.studioPlanNotFound);
    }

    return PopScope(
      canPop: !_dirty || _saving,
      onPopInvokedWithResult: (didPop, _) async {
        if (didPop) return;
        if (await confirmStudioDiscard(context) && context.mounted) {
          setState(() => _dirty = false);
          Navigator.of(context).pop();
        }
      },
      child: Scaffold(
        body: SafeArea(
          bottom: false,
          child: ListView(
            padding: const EdgeInsets.only(bottom: AppSpacing.xxl),
            children: [
              PageHeader(title: _isNew ? l10n.studioNewPlan : l10n.studioEditPlan, back: const PageBackButton()),
              Padding(padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, 0), child: body),
            ],
          ),
        ),
      ),
    );
  }

  Widget _form(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final text = context.textTheme;
    final plan = _plan;
    final activeCount = activePlanCount(ref.watch(studioPlansProvider).valueOrNull ?? const []);
    // تفعيل خطة متوقفة والحد مليان: الخادم 409 → منقول قبلها
    final canActivate = (plan?.isActive ?? false) || activeCount < kMaxActivePlans;

    String perkTitle(String key) => planPerkName(l10n, key) ?? key;

    return Form(
      key: _formKey,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          AppTextField(
            label: l10n.studioPlanName,
            controller: _name,
            enabled: !_saving,
            errorText: _fieldErrors['name'],
            textInputAction: TextInputAction.next,
            validator: (v) {
              final t = v?.trim() ?? '';
              if (t.isEmpty) return l10n.studioPlanNameRequired;
              if (t.length > kPlanNameMax) return l10n.studioTooLong('$kPlanNameMax');
              return null;
            },
          ),
          const SizedBox(height: AppSpacing.md),
          AppTextField(
            label: l10n.studioPlanDescription,
            controller: _description,
            enabled: !_saving,
            errorText: _fieldErrors['description'],
            maxLines: 5,
            minLines: 2,
            keyboardType: TextInputType.multiline,
            validator: (v) => (v?.trim().length ?? 0) > kPlanDescriptionMax ? l10n.studioTooLong('$kPlanDescriptionMax') : null,
          ),
          const SizedBox(height: AppSpacing.md),
          AppTextField(
            label: l10n.studioPlanPrice,
            controller: _price,
            enabled: !_saving,
            errorText: _fieldErrors['price'],
            textDirection: TextDirection.ltr,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            validator: (v) => normalizePlanPrice(v ?? '') == null ? l10n.studioPlanPriceInvalid : null,
          ),
          if (plan != null) ...[
            const SizedBox(height: AppSpacing.xxs),
            Text(l10n.studioPriceChangeNote, style: text.bodySmall),
          ],
          const SizedBox(height: AppSpacing.md),
          if (plan == null) ...[
            Text(l10n.studioPlanCurrency, style: text.titleSmall),
            const SizedBox(height: AppSpacing.xs),
            SegmentedButton<String>(
              showSelectedIcon: false,
              segments: [
                for (final code in kPlanCurrencies) ButtonSegment(value: code, label: Text(code, style: context.type.numSmall)),
              ],
              selected: {_currency},
              onSelectionChanged: _saving ? null : (s) => _set(() => _currency = s.first),
            ),
            const SizedBox(height: AppSpacing.md),
            Text(l10n.studioPlanInterval, style: text.titleSmall),
            const SizedBox(height: AppSpacing.xs),
            SegmentedButton<PlanInterval>(
              showSelectedIcon: false,
              segments: [
                ButtonSegment(value: PlanInterval.month, label: Text(l10n.studioMonthly)),
                ButtonSegment(value: PlanInterval.year, label: Text(l10n.studioYearly)),
              ],
              selected: {_interval},
              onSelectionChanged: _saving ? null : (s) => _set(() => _interval = s.first),
            ),
            const SizedBox(height: AppSpacing.xxs),
            Text(l10n.studioLockedAfterCreate, style: text.bodySmall),
          ] else
            // بعد الإنشاء: للقراءة بس
            SettingsGroup(
              children: [
                SettingsTile(
                  icon: Icons.payments_outlined,
                  title: l10n.studioPlanCurrency,
                  trailing: Text(_currency, style: context.type.numSmall),
                ),
                SettingsTile(
                  icon: Icons.event_repeat_outlined,
                  title: l10n.studioPlanInterval,
                  subtitle: l10n.studioLockedAfterCreate,
                  trailing: Text(_interval == PlanInterval.month ? l10n.studioMonthly : l10n.studioYearly, style: text.bodyMedium),
                ),
              ],
            ),
          const SizedBox(height: AppSpacing.md),
          AppTextField(
            label: l10n.studioTrialDays,
            controller: _trial,
            enabled: !_saving,
            errorText: _fieldErrors['trial_days'],
            textDirection: TextDirection.ltr,
            keyboardType: TextInputType.number,
            validator: (v) {
              final n = int.tryParse(v?.trim() ?? '');
              return n == null || n < 0 || n > kPlanTrialMax ? l10n.studioTrialInvalid : null;
            },
          ),
          const SizedBox(height: AppSpacing.md),
          SettingsGroup(
            title: l10n.studioPerks,
            children: [
              for (final key in kPlanPerkOrder)
                SettingsSwitchTile(
                  icon: switch (key) {
                    'chat' => Icons.chat_bubble_outline_rounded,
                    'signals_feed' => Icons.notifications_active_outlined,
                    _ => Icons.lock_open_outlined,
                  },
                  title: perkTitle(key),
                  value: _perks[key] ?? false,
                  onChanged: _saving ? null : (v) => _set(() => _perks = {..._perks, key: v}),
                ),
            ],
          ),
          const SizedBox(height: AppSpacing.md),
          SettingsGroup(
            children: [
              SettingsSwitchTile(
                icon: Icons.check_circle_outline_rounded,
                title: l10n.studioPlanActiveToggle,
                subtitle: canActivate || _active ? l10n.studioPlanActiveToggleHint : l10n.studioPlanLimit,
                value: _active,
                onChanged: _saving || (!_active && !canActivate) ? null : (v) => _set(() => _active = v),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.xl),
          AppButton(
            label: l10n.studioSave,
            expand: true,
            loading: _saving,
            onPressed: _dirty || plan == null ? _save : null,
          ),
          if (plan != null && plan.isActive) ...[
            const SizedBox(height: AppSpacing.sm),
            AppButton.ghost(
              label: l10n.studioStopPlan,
              icon: Icons.pause_circle_outline_rounded,
              expand: true,
              onPressed: _saving ? null : _stop,
            ),
          ],
        ],
      ),
    );
  }
}

