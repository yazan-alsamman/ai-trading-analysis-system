# تشغيل TRIAD على سيرفر ويندوز (VPS)

الهدف: يضل TRIAD شغّال 24/5 على حساب الديمو حتى لو اللابتوب طافي.

## الطريق السريع (2026-11-30): حزمة وسكربت واحد

1. **ابني الحزمة على اللابتوب:** `.venv\Scripts\python.exe vps\build_bundle.py`. بتطلع `D:\triad_vps.zip`، حجمها تقريباً 73 MB، وفيها بس اللي بتقرأه الخدمات والتدريب الشهري. وبتطلع جنبها `D:\setup_vps.ps1`.
2. **على السيرفر:**
   - ركّب MT5 تبع FxPro، وافتحو مرة، وادخل على حساب ديمو TRIAD، وبعدين سكّرو.
   - انسخ الملفين لمجلد واحد.
   - شغّل كـ Administrator:
     ```powershell
     powershell -ExecutionPolicy Bypass -File .\setup_vps.ps1
     ```
     السكربت بيعمل الأقسام 2 و3 و4 و5.1 و7.2 من تحت. المكان: `C:\TRIAD\trading_senior` و `C:\TRIAD\ai-service`، ومعهن `TSR_OLD_PROJECT`.
     وبالآخر بيفحص: الـ imports، والتقويم، و `oldsig_gen` تبع SWARM.
3. **شو بيضل بالإيد:**
   - تركيب الـ EAs الثلاثة على الشارتات (5.2).
   - تشغيل ExportCalendar مرة.
   - التجارب بـ `--dry-run` (6).
   - الدخول التلقائي (7.1).
   - نسخ `.env` إذا بدك تليجرام. **الحزمة ما فيها `.env` عن قصد.**

## ليش لازم VPS ويندوز كامل (مش الـ VPS تبع MQL5)

TRIAD مش بس EA. فيه **3 خدمات Python** بتحسب الإشارات وبتكتبها بملفات، والـ EAs بتنفّذها:

| العقل | خدمة Python | الـ EA (magic) |
|---|---|---|
| LEVELS (v1.2) | `scripts\run_live.py` | INTRA5_Bridge_v2 (550012) |
| TREND (INTRA-5) | `scripts\run_intra5.py` | INTRA5_Bridge_v2 (550005) |
| SWARM (INTRA-F) | `scripts\run_intraf.py`، وبيشغّل كود مشروعك القديم (`ai-service`) لـ arm F | INTRAF_Bridge_v2 (550020) |

الاستضافة الافتراضية (Virtual Hosting) جوّا MT5 بتشغّل EAs بس، وما بتشغّل Python. **لهيك لازم VPS ويندوز كامل.**

## 1. المواصفات

- **النظام:** Windows Server 2022 أو Windows 10/11.
- **المعالج والذاكرة:** 4 vCPU و **8 GB RAM على الأقل**، والأفضل 16 GB. التدريب الشهري (LightGBM: 6 عائلات × 3 seeds لـ SWARM، و3 seeds لـ TREND) بيصير على نفس السيرفر.
- **القرص:** SSD بـ 80 GB أو أكثر.
- **المكان:** لندن أو أوروبا، قريب من سيرفرات FxPro. الـ latency مش حرجة، لأن الإشارات على شموع M1.
- اسأل FxPro إذا عندهم VPS مجاني أو مخفّض لعملائهم.

## 2. التنصيب على السيرفر

1. **MT5 تبع FxPro** بالمسار الافتراضي `C:\Program Files\FxPro Markets MT5\`، لأن الكود بيدوّر عليه هون. سجّل دخول **حساب الديمو** وشغّل Algo Trading. لازم يكون الحساب **Hedging**.
2. **Python 3.11.9** (64-bit) لمشروعنا.
3. **Python 3.13 و `uv`** لمشروعك القديم (`ai-service` مبني بـ uv).

## 3. شو تنسخ من اللابتوب

| من | لـ (مثال) | الحجم تقريباً | ملاحظة |
|---|---|---|---|
| `D:\trading_senior` **بدون** `.venv` و`data\ticks` | `C:\trading_senior` | 2.3 GB | الكود + data + models + `.env` (توكن تليجرام) |
| `...\Desktop\ai-trading-analysis-system\ai-service` **بدون** `.venv` | `C:\TRIAD\ai-service` | 4–6 GB | لازم لـ SWARM (arm F) |

بعدين عرّف متغيّر بيئة دائم بالسيرفر (PowerShell كـ Administrator):
```powershell
[Environment]::SetEnvironmentVariable("TSR_OLD_PROJECT", "C:\TRIAD\ai-service", "Machine")
```
إذا حطّيت المشروع القديم بنفس مساره الأصلي (`C:\Users\LENOVO\Desktop\...`)، ما بتحتاج هالخطوة.

## 4. بيئات Python (على السيرفر)

مشروعنا:
```powershell
cd C:\trading_senior
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r vps\requirements-live.txt
.venv\Scripts\python.exe -m pip install -e .
```
المشروع القديم:
```powershell
cd C:\TRIAD\ai-service
uv sync
```

## 5. MT5 على السيرفر

1. انسخ `mql5_v2\INTRA5_Bridge_v2.ex5` و`mql5_v2\INTRAF_Bridge_v2.ex5` لـ `<terminal data>\MQL5\Experts\`. بتلاقي المجلد من File ← Open Data Folder.
2. افتح **3 charts GOLD**، وركّب على كل واحد EA بنفس الإعدادات اللي على اللابتوب:
   - LEVELS: INTRA5_Bridge_v2، magic 550012، risk 0.25%، TargetR 0، الملف `v12_signals.csv`
   - TREND: INTRA5_Bridge_v2، magic 550005، risk 0.125%، TargetR 2
   - SWARM: INTRAF_Bridge_v2، magic 550020
   - على الثلاثة: `InpSideCap = 30`. **الثلاثة على نفس الحساب.**
3. **الأجندة الاقتصادية** (خروج الأخبار بيعتمد عليها): انسخ `tools\mql5\ExportCalendar.mq5` لـ `MQL5\Scripts`، شغّله مرة، وبعدين:
   ```powershell
   cd C:\trading_senior; .venv\Scripts\python.exe -c "from tsr import calendar as c; import MetaTrader5 as m; m.initialize(); p=m.terminal_info().commondata_path; print(c.build(p + r'\Files\calendar_history.csv'))"
   ```
   كرّر هالخطوة كل كم أسبوع، **وقبل 2026-12-22 بالأكيد**.

## 6. تجربة قبل التشغيل

انتبه: `--dry-run` بيوقف تليجرام بس، **والإشارات بتنكتب للـ EAs**. لهيك اعمل التجربة و**Algo Trading مطفي** بـ MT5 السيرفر.

كل وحدة بنافذة لحالها، شوف إنها بتقرأ الشموع وما في أخطاء، وبعدين سكّرها:
```powershell
cd C:\trading_senior; .venv\Scripts\python.exe scripts\run_live.py --dry-run
```
```powershell
cd C:\trading_senior; .venv\Scripts\python.exe scripts\run_intra5.py --dry-run
```
```powershell
cd C:\trading_senior; .venv\Scripts\python.exe scripts\run_intraf.py --dry-run
```
`run_intraf` لازم يقدر يشغّل المشروع القديم. إذا طلع خطأ `oldsig_gen failed`، تأكد من `TSR_OLD_PROJECT` ومن `uv sync`.

## 7. التشغيل التلقائي (لو السيرفر عمل restart)

1. **دخول تلقائي:** MT5 لازم يشتغل بجلسة مستخدم. فعّل auto-logon (أداة Autologon من Microsoft Sysinternals، أو `netplwiz`).
2. **Task Scheduler** ← Create Task:
   - Trigger: **At log on**.
   - Action: `C:\trading_senior\vps\start_triad.bat`.
   - Settings: علّم "Run with highest privileges".

   الملف بيشغّل MT5، بيستنّى 90 ثانية، وبعدين بيفتح الخدمات الثلاث كل وحدة بنافذة. `vps\run_service.bat` بيعيد تشغيل أي خدمة بتوقف بعد 30 ثانية، وبيسجّل بـ `data\live\service_restarts.log`.
3. **لما تطلع من RDP:** سكّر نافذة الـ Remote Desktop بالـ X. **لا تعمل Sign out**، لأنه بيسكّر MT5 والخدمات.
4. **Windows Update:** حط "active hours" أو أجّل التحديثات. بعد أي restart، الدخول التلقائي والمهمة بيرجّعوا كل شي لحالهم.

## 8. النقل من اللابتوب — مهم جداً

- **لا تشغّل TRIAD على الجهازين بنفس الوقت على نفس الحساب**، لأن كل صفقة رح تنفتح مرتين. وقّف الـ EAs (Algo Trading OFF) وخدمات Python على اللابتوب **قبل** ما تشغّل السيرفر.
- أحسن وقت للنقل: **بعد 17:00 نيويورك**، أو بالويكند. كل صفقات TRIAD بتتسكّر 16:55 نيويورك، فما بيضل شي مفتوح.

## 9. الشغل الدوري

| متى | شو |
|---|---|
| كل أسبوع (أحد بالليل أو اثنين) | `.venv\Scripts\python.exe scripts\triad_regime_alarm.py --telegram`. إذا طلع OFF، حوّل TREND وSWARM لـ shadow |
| كل شهر | تدريب TREND وSWARM بيصير **تلقائي** أول شهر جديد. تأكد برسائل تليجرام إنه نجح |
| كل كم أسبوع | تصدير الأجندة (الخطوة 5.3) |
| كل يوم (نظرة) | رسائل تليجرام + `data\live\service_restarts.log` |
