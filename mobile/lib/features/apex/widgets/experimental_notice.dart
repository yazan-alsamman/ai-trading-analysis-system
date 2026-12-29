import 'package:flutter/material.dart';

import '../../../core/theme/theme_context.dart';

/// Fixed strip on the APEX screen: the engine is still on a demo account.
class ApexExperimentalNotice extends StatelessWidget {
  const ApexExperimentalNotice({required this.arabic, super.key});

  final bool arabic;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Container(
      padding: const EdgeInsets.all(AppSpacing.xs),
      decoration: BoxDecoration(
        color: c.warningSoft,
        borderRadius: AppRadii.field,
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(
            child: Icon(Icons.science_outlined, size: AppSizes.iconSm, color: c.warning),
          ),
          const SizedBox(width: AppSpacing.xs),
          Expanded(
            child: Text(
              arabic
                  ? 'إشارات تجريبية: المحرك لسا قيد الاختبار على حساب ديمو. لا تدل النتائج السابقة على النتائج المستقبلية.'
                  : 'Experimental signals: the engine is still being tested on a demo account. Past results do not predict future results.',
              style: context.textTheme.bodySmall!.copyWith(color: c.fg),
            ),
          ),
        ],
      ),
    );
  }
}
