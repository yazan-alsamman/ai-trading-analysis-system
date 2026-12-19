# DIRML forward test — محرّك الأيام الهادية (بلّش 2026-12-02)

قرار المستخدم 2026-12-01: نركّز على الأيام اللي TREND و SWARM ما بيفتحوا فيها شي.
- البداية: **تسجيل بس (stage A)**، وبعدين EA (stage B).
- الحساب: **demo منفصل** لمرحلة الـ EA.
- الأسواق: **الدهب + 6 مؤشرات**.

## Stage A — recorder (ما بيبعت ولا order)
- الكود: `ai-service\lab\live\dirml_live.py record`.
- الموديل: 5 seeds، متدرّب على 2016–2025. الـ parity نجح (12/12، فرق 0).
- كل نص ساعة بيسجّل الإشارة مع السعر الحقيقي بملف `lab\live\data\decisions.csv`.
- بيقرأ من نفس الـ MT5 تبع TRIAD، بس قراءة. الرموز: GOLD، #US30، #USSPX500، #USNDAQ100، #Germany40، #UK100، #Japan225.
- `scripts/dirml_forward_report.py` بيحسب R لكل إشارة سكّرت (60 دقيقة):
  - R = (side × y2 − cost) / 6، نفس الـ proxy تبع reports/triad_p4.md.
  - بيقسم الأيام حسب TREND و SWARM من logs الإشارات.
  - بيكتب النتيجة بـ `reports/dirml_forward.md`.

## قاعدة الانتقال لـ stage B (مكتوبة قبل أول تسجيل)
منحكم بعد **40 يوم هادي على الأقل**. اليوم الهادي = يوم ما فتح فيه لا TREND ولا SWARM. هاد تقريباً 2–3 شهور.
- **GO لـ EA على demo منفصل**: إذا R/صفقة بالأيام الهادية ≥ ‎+0.02، ومجموع R > 0، ومتوسط الانزلاق عند الدخول بعد 5 ثواني (أمر `report` تبع الـ recorder) أقل من 0.10 V.
- **STOP**: إذا R/صفقة بالأيام الهادية < 0.
- **بين الاتنين**: منكمّل 40 يوم هادي كمان، وبعدها منحكم مرة وحدة نهائية بنفس القاعدة.

## خطوات الـ VPS (المستخدم بيعملها)
1. انسخ `vps\dirml_bundle.zip` للـ VPS وفكّو:
   - كل شي تحت `ai-service\` بينحط بـ `C:\TRIAD\ai-service\`. هاد مجلد `lab\`، وهو مش بالـ git.
   - كل شي تحت `trading_senior\` بينحط بمجلد TRIAD تبعك.
2. حدّث الـ calendar. الـ calendar تبع ai-service بيخلص بـ 2026-12-10:
   ```
   set TSR_OLD_PROJECT=C:\TRIAD\ai-service
   .venv\Scripts\python.exe scripts\dirml_calendar_sync.py
   ```
3. فحص قراءة بس. لازم يطلع 7 رموز وقرار واحد:
   ```
   cd /d C:\TRIAD\ai-service
   .venv\Scripts\python.exe -m lab.live.dirml_live check
   ```
4. شغّل الـ recorder (من مجلد TRIAD): `start "DIRML recorder" cmd /c vps\run_dirml_recorder.bat`.
   `start_triad.bat` الجديد بيشغّلو لحالو كل ما يقلع الـ VPS.
5. كل أسبوع: `.venv\Scripts\python.exe scripts\dirml_forward_report.py`. بنفس الوقت شغّل `triad_regime_alarm.py`.
6. كل ما تعيد export للـ calendar تبع TRIAD، أعد شغّل الخطوة 2.

## Stage B (لاحقاً، بس إذا GO)
EA جديد بـ magic خاص، على حساب demo منفصل:
- دخول market على كل إشارة؛
- خروج بعد 60 دقيقة؛
- risk صغير ثابت؛
- emergency stop بعيد.

الـ EA ما بينبنى قبل قرار GO.

## Amendment 2026-12-10 (قرار المستخدم بعد DIVERSIFY-1)
الدهب بس بيبلّش EA على demo منفصل من هلّق، قبل قاعدة الـ 40 يوم هادي. الخطة وقاعدة القرار الجديدة بـ docs/DIRML_GOLD_DEMO.md.
المؤشرات بتضل recorder بس، وقاعدة الـ GO/STOP اللي فوق بتضل للمعلومات.
