import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/widgets/source_tag.dart';
import '../data/instrument_resolver.dart';
import '../models/instrument_catalog.dart';

/// R4: شارة مصدر أداة وحدة: حقيقية = "Live" (مباشر)، محاكاة = "Simulated"
/// (محاكاة). لسّا ما انعرف المصدر (قائمة الخادم عم تنقرا) = ولا شي، حتى ما
/// تبيّن "Simulated" لحظة على أداة حقيقية.
class InstrumentSourceTag extends ConsumerWidget {
  const InstrumentSourceTag({super.key, required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) => switch (ref.watch(instrumentSourceKnownProvider(symbol))) {
        null => const SizedBox.shrink(),
        InstrumentSource.real => const SourceTag(SourceKind.live),
        InstrumentSource.simulated => const SourceTag(SourceKind.demo),
      };
}
