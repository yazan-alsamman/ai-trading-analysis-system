import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';

// MOBILE-14: "تصدير الصفقات (CSV)": البايتات بملف مؤقت (`backtest-<id>-trades.csv`)
// → قائمة المشاركة تبع النظام → الملف بينحذف (إذا قدرنا). الملف متل ما بعته الخادم
// (أوقات UTC ISO 8601)؛ ولا تعديل.

abstract interface class TradesCsvSharer {
  Future<void> share({required String fileName, required List<int> bytes});
}

/// اسم الملف (حروف آمنة بس من المعرّف)
String tradesCsvFileName(String backtestId) =>
    'backtest-${backtestId.replaceAll(RegExp(r'[^A-Za-z0-9_-]'), '_')}-trades.csv';

final class SystemTradesCsvSharer implements TradesCsvSharer {
  const SystemTradesCsvSharer();

  @override
  Future<void> share({required String fileName, required List<int> bytes}) async {
    final dir = await getTemporaryDirectory();
    final file = File('${dir.path}${Platform.pathSeparator}$fileName');
    await file.writeAsBytes(bytes, flush: true);
    try {
      // أندرويد بينسخ الملف لمكانه قبل المشاركة، وiOS بيخلص لما تسكّر القائمة
      await SharePlus.instance.share(ShareParams(files: [XFile(file.path, mimeType: 'text/csv')], fileNameOverrides: [fileName]));
    } finally {
      try {
        if (await file.exists()) await file.delete();
      } on FileSystemException {
        // بيضل بالمجلد المؤقت (النظام بينضّفه)
      }
    }
  }
}

final tradesCsvSharerProvider = Provider<TradesCsvSharer>((ref) => const SystemTradesCsvSharer());
