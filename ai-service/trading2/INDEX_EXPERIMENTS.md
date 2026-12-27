# فهرس كل التجارب والوثائق (trading2، 2026-12-18)

كل ملف بـ `trading2/docs/`، مع أوّل عنوان فيه، وأوّل سطر حكم أو خلاصة إذا موجود. الخطط المجمّدة بـ `trading2/gold_ai/plans/`.

| الملف | العنوان | أوّل سطر حكم/خلاصة |
|---|---|---|
| `ADAPT_RESULT.md` | نتيجة خطة التأقلم 1: إعادة اختيار المحرّكات كل 3 شهور (ADAPT_PLAN، 2026-12-15) |  |
| `AGREE_REF_TEST_RESULT.md` | نتيجة اختبار "المرجع المتّفق عليه" (AGREE_REF_PLAN، 2025-07-01 → 2026-11-05، مرة وحدة) |  |
| `AGREE_SELECTOR_RESULT.md` | نتيجة: المختار الموحّد v1، اتفاق المحرّكات (2026-12-12) | - **W_AGREE وBOTH حقّقوا شرط الـ Sharpe** (A +0.22، وB مش أقل)، **بس فشلوا بشرط التركّز:** أحسن 10 أيام زادت 4.1 و4.9 نقاط، والحد كان 3. |
| `AI_ENGINE_BLUEPRINT.md` | المخطط البحثي والهندسي: محرّك اكتشاف الفرص بالذكاء الاصطناعي للذهب (XAUUSD) | المجلد `D:\trading2` ليس مشروعاً فارغاً. فيه بحث سابق واسع على نفس الأداة ونفس البيانات، وبعض نتائجه تمسّ مباشرة السؤال المركزي للمواصفة الجديدة. تجاهلها يعني تكرار تجارب فشلت، أو (وهو الأخطر) احتساب بيانات "رأيناها" كأن |
| `BOOK4_RESULT.md` | Result: a portfolio of four engines (2026-12-12) | **The verdict per the plan:** the four engines beat model + $50 + zones on the Sharpe (1.44 vs. 1.27) and lower the concentration (54% vs. 61%). → **Adding LEVELS is useful.** ✔ |
| `BOOK5_RESULT.md` | Result: BOOK5 = BOOK4 + the composite strategy (2026-12-12) | → **The strict verdict: it didn't pass the third condition.** The decline in the old years is small, but it's real. |
| `BOOK5_TRIAD_DETAIL.md` | BOOK5 وTRIAD: كل التفاصيل والنتائج (2026-12-18) | - **BOOK5 لحالو انسجّل كفرضية متابعة مجمّدة** (`gold_ai/plans/FOLLOWUP_BOOK5.md`). الحكم عليه بأيام المتابعة بس، وآخر آذار 2027. |
| `BOOK_NT_R50_RESULT.md` | Result: a portfolio of the no-target model + round $50 (2026-12-12) |  |
| `BOOK_TRIAD_RESULT.md` | Result: combining TRIAD with our portfolio (2026-12-12) |  |
| `CAND_LAB_RESULT.md` | Candidate lab: raw candidates + exits, with no model (result) | - **Verdict:** no stable candidate. Note: these entries are inside the normal news window (`allow_news=True`). |
| `COMBO_LEVELS_ZONES.md` | Combining LEVELS with zones (details) |  |
| `DATA_AUDIT_REPORT.md` | تقرير تدقيق البيانات: المرحلة 1 من محرك الذكاء الاصطناعي للذهب | / البند / الحكم / |
| `DAY_REGIME_RESULT.md` | نتيجة: هل في شي معروف أوّل اليوم بيتنبّأ بالأيام الكبيرة؟ (2026-12-18) |  |
| `DD_BRAKE_RESULT.md` | نتيجة فرامل الهبوط على المرجع (DD_BRAKE_PLAN، 2026-12-14) |  |
| `DEDUP_RESULT.md` | Result: removing cross-engine duplicates (2026-12-12) | **Verdict per the plan: every arm is clearly worse in both windows. BOOK5 unchanged.** |
| `E0_RESULT.md` | نتيجة E0: سلامة الـ labels، والتكلفة، والحد الأعلى (وصفية، 2026-12-10) | / 10 اختبارات اصطناعية للـ labeler (ستوب، هدف، غموض، فجوات، وقت، إغلاق قسري، تناظر شرا/بيع) / **كلها نجحت.** مجموع اختبارات `gold_ai`: 25 / |
| `E1_RESULT.md` | نتيجة E1: خط الأساس الإحصائي |  |
| `E2_RESULT.md` | نتيجة E2: التعلم الآلي التقليدي (تجربة رسمية 1 من 12) | - **الحكم: FAIL.** 2 من 8 شروط نجحت. |
| `E3_RESULT.md` | نتيجة E3: الأفق والحواجز مع المعايرة (تجربة رسمية 3 من 12) | - **الحكم: FAIL.** 3 من 8 شروط نجحت (1، 2، 8). |
| `E4_RESULT.md` | نتيجة E4: المعايرة والتوقع التوزيعي (تجربة رسمية 2 من 12) | - **الحكم: FAIL.** 3 من 8 شروط نجحت. |
| `E6_RESULT.md` | نتيجة E6: التمثيل الذاتي من البيانات الخام (تجربة رسمية 5 من 12) | - **الحكم: FAIL.** نجح شرطين من 8 (الشرط 1 والشرط 8). |
| `ED_RESULT.md` | نتيجة ED: فحص معلومة الاتجاه (المرآة) (تجربة رسمية 6 من 12) | - **المخرجات الخام:** [ed_eval.txt](../gold_ai/reports/ed_eval.txt) و[ed_verdict.json](../gold_ai/reports/ed_verdict.json). |
| `EL_RESULT.md` | نتيجة EL: صفقات طويلة داخل اليوم (تجربة رسمية 4 من 12) | - **الحكم: FAIL.** نجح شرط واحد من 8 (الشرط 8). |
| `EVENTS_RICHNESS_RESULT.md` | نتيجة قياس غنى الأحداث الإحصائية |  |
| `EXIT_LAB_RESULT.md` | The exit lab v2: dynamic stop and target per trade and per family (2026-12-12) | - Everything is closed at the end of the day at the latest. |
| `FEATURES_V1.md` | مواصفة الميزات v1 (`features_v1`) | - **كل ميزة تُحسب عند لحظة القرار** `t_dec`، وهي إغلاق شمعة M1 رقم `i`. الدخول يكون على افتتاح الشمعة `j = i + 1`. |
| `FORWARD_BUILD_PLAN.md` | خطة بناء مشغّلات الـ FORWARD (2026-12-15) |  |
| `FORWARD_RESULT.md` | نتيجة الـ FORWARD (2026-12-16) | 1. **المرجع نجح** بالحد الأدنى: أخضر، بس ضعيف (Sharpe 0.65، مقابل وسيط تاريخي 1.61 لنفس الطول). |
| `LEVELS_AUDIT_RESULT.md` | نتيجة الفحص المستقل لـ LEVELS (لحد 2025-06-30) |  |
| `LEVELS_REPORT.md` | محرك LEVELS: الوصف، والنتايج، وكل اللي جرّبناه لنحسّنه | - **كل محاولات التحسين فشلت أو كانت ضمن الضجيج.** الطريقة الوحيدة لزيادة الربح هي حجم المخاطرة لكل R. |
| `MODEL_POOLS_HYBRID_RESULT.md` | Result: pools model, hybrid exit (no target with the daily trend, partial target against it) (2026-12-12) |  |
| `MODEL_POOLS_RESULT.md` | Result: one monthly model on top of the candidate pools (2026-12-12) | - **The verdict per the plan:** R beats M and T in R/trade, but the gain is inside the seed noise, comes from one year, and is clearly worse in the old years. → **Freedom of direction doesn't add anything reliable.** The |
| `MOMENTUM_FILTER_RESULT.md` | Result: momentum filter on the selected trades (2026-12-12) | **Verdict per the plan: no arm passes.** Each one helps 2019–23 a lot but lowers 2025–26 and raises concentration. No filter; BOOK5 unchanged. |
| `MP_DIAG_RESULT.md` | Diagnosis: is the weakness in the model layer or in the candidates? (2026-12-12) |  |
| `MP_FEATSEL_RESULT.md` | Feature selection: one feature, or only the strongest? (2026-12-12) |  |
| `MP_SETUP_CEILING_RESULT.md` | Ceiling test: the setup ("identity card") features of plan v2 (2026-12-12) |  |
| `MP_X6_BOOK_RESULT.md` | Round $50 raw + a model on X6 only (result, 2026-12-12) |  |
| `MP_XMKT_RESULT.md` | Ceiling test: does information from other markets help? (2026-12-12) | - This idea is closed. |
| `NEW_ENGINE_SCREEN_RESULT.md` | Result: searching for a new engine by what it adds to the portfolio (2026-12-12) |  |
| `ORACLE_BOOK_RESULT.md` | Oracle on BOOK5 + TRIAD trades (2026-12-12) |  |
| `ORACLE_FAIR_RESULT.md` | نتيجة قياس الـ Oracle العادل: لحظات العيلات مقابل لحظات الشبكة |  |
| `PRIOR_ENGINE_BRIEF.md` | وصف المحرك السابق (TRIAD) وقواعد البحث، من المستخدم | - **قاعدة النجاح والفشل بتنكتب قبل التشغيل.** وأي قاعدة بتنكتب بعد ما نشوف النتيجة بتضل "probation". |
| `PULLBACK_AI_FILTER_RESULT.md` | Result: an AI filter on the trader-version pullback baskets (2026-12-12) |  |
| `PULLBACK_RESULT.md` | The pullback strategy, raw rules (result, 2026-12-12) |  |
| `PULLBACK_TRADER_RESULT.md` | Result: the trader's pullback version, raw rules (2026-12-12) |  |
| `RANGE_V1_RESULT.md` | Range-day engine v1: fading back to VWAP (result) |  |
| `RAW_TRAITS.md` | صفات المرشّحين الخام لكل المحرّكات (2026-12-12) |  |
| `REF_FULL_DETAIL.md` | المرجع BOOK5 + TRIAD: النتائج التفصيلية الكاملة (2026-12-14) | - COMP_EXIT: 6 خروجات، ولا وحدة نجحت. |
| `REF_ROBUST_RESULT.md` | نتيجة فحص متانة المرجع (REF_ROBUST_PLAN، 2026-12-13) |  |
| `RUNNER_TRAITS_RESULT.md` | Which features separate the trades that run far? (BOOK5 + TRIAD trades, 2026-12-12) |  |
| `SETTING_BOOK_RESULT.md` | نتيجة كتاب الوضعيات (SETTING_BOOK_PLAN، 2026-12-15) |  |
| `SIDE_CAP_RESULT.md` | Result: a cap on open trades in the same direction (2026-12-12) |  |
| `SPEC.md` | مواصفات محرك تداول الذهب — النسخة 0.1 | / البند / القرار / |
| `SUB2_DEV_EVAL.md` | Sub-engine v2: full evaluation on DEV (2021-01 → 2025-06) (2026-12-13) |  |
| `SUB2_TEST_RESULT.md` | نتيجة اختبار المحرّكات الجزئية v2 وv2b (2025-07-01 → 2026-11-05، مرة وحدة) | - **محرّكات فشلت:** |
| `TRADER_REPORT_ANALYSIS.md` | Analysis of the trader's trade report (2026-12-12) | - The rest were cancelled once E1 closed. |
| `TREND_FILTER_RESULT.md` | نتيجة: فلتر ترند الـ 4 ساعات على الصفقات المختارة (2026-12-12) | - **ولا ذراع نجح.** كل الأذرع رفعت A كتير (0.80 ← 1.25–1.28)، بس نزّلت B (3.67 ← 3.22–3.51). |
| `UNIFIED_FOUNDATION_CHECKS.md` | فحوصات الأساس قبل المحرّك الموحّد (2026-12-12) | - **يعني** "الشمعة نفسها" بميزة الاتفاق معروفة فعلاً لحظة القرار، وما في معلومة من المستقبل. |
| `UNIFIED_QUICKCHECK_RESULT.md` | فحص سريع قبل المحرّك الموحّد (2026-12-12) | **الخلاصة:** |
| `UNIFIED_STAGE0_RESULT.md` | المحرّك الموحّد: نتيجة المرحلة 0 (2026-12-12) |  |
| `UNIFIED_STAGE1_RESULT.md` | المحرّك الموحّد: نتيجة المرحلة 1، الأهداف والخروج (2026-12-12) | / سنة القرار / TP1 / TP2 / TP3 / |
| `UNIFIED_STAGE3_4_RESULT.md` | المحرك الموحّد: المراحل 3–4، ومحرّك من محرّكات، وبناء المحفظة (2026-12-12/13، الفترة A = 2019–2023 بس) |  |
| `ZONES_MULTI_MARKET_RESULT.md` | The zones engine on 11 markets (result) |  |
| `ZONES_V1_RESULT.md` | Zones v1: confluence zones + monthly-retrained model (result) |  |
| `ZONES_V2_MANAGE_RESULT.md` | Trade management on zones v2 (result) |  |
| `ZONES_V2_RESULT.md` | Zones v2: bigger zones and a bigger stop (result) |  |
| `ZONES_V2_TREND_RESULT.md` | Trend filter on zones v2 (result) |  |
| `ZONES_V2S_RESULT.md` | Zones v2s: a truly structural stop, no minimum (result) |  |

## الخطط المجمّدة

| الخطة | العنوان | sha256 (أوّل 12) |
|---|---|---|
| `ADAPT_PLAN.md` | خطة التأقلم 1: إعادة اختيار المحرّكات والخروج كل 3 شهور (2026-12-13) | f2ca102e0c45 |
| `AGREE_REF_PLAN.md` | خطة "المرجع المتّفق عليه": صفقات المرجع اللي موديلات v2b كمان اختارتها (2026-12-13) | 16efe64605cc |
| `AGREE_REF_PLAN_AMEND1.md` | تعديل 1 على AGREE_REF_PLAN: شهود أكتر وسقف لكل لحظة (2026-12-13) | baa41f0c7c6c |
| `AGREE_REF_PLAN_AMEND2.md` | تعديل 2 على AGREE_REF_PLAN: الاتفاق كوزن، مش كفلتر (2026-12-13) | 040493ac3e3c |
| `AGREE_SELECTOR_PLAN.md` | خطة: المختار الموحّد v1، اتفاق المحرّكات (2026-12-12) | e6ffdbc15b4b |
| `AGREE_SELECTOR_V2_PLAN.md` | خطة: المختار الموحّد v2، الاتفاق بدون ما يكبر التعرّض (2026-12-12) | ef2611beedad |
| `BOOK4_LOCKED.md` | The locked portfolio: BOOK4 v1 (the owner's decision, 2026-12-12) | d06fb12d96af |
| `BOOK4_PLAN.md` | Plan: a portfolio of four engines (2026-12-12) | 76f5ebeff37f |
| `BOOK4_PLAN_v2.md` | Plan v2: the four-engine portfolio with LEVELS through 2026-11 (2026-12-12) | 3358144d6ec2 |
| `BOOK4_RISK_PLAN.md` | Plan: equal-risk weights for the four engines (2026-12-12) | b0adfeed46d3 |
| `BOOK4_WEIGHT_PLAN.md` | Plan: the model's weight in the four-engine portfolio (2026-12-12) | d4bc53346a03 |
| `BOOK5_PLAN.md` | Plan: BOOK5 = BOOK4 + the composite strategy as a fifth engine (2026-12-12) | 5c5ce0b01a0c |
| `BOOK5_TRIAD_PLAN.md` | Plan: combining TRIAD with BOOK5 (2026-12-12) | f688409ab459 |
| `BOOK_NT_R50_PLAN.md` | Plan: a portfolio of the no-target model + round $50 (2026-12-12) | 03ef9fca834f |
| `BOOK_TRIAD_PLAN.md` | Plan: combining TRIAD with our four-engine portfolio (2026-12-12) | 9abae96ee74b |
| `COMP_EXIT_PLAN.md` | Plan: the composite strategy's exit (2026-12-12) | 2870e4293cce |
| `COMP_ROBUST_PLAN.md` | Plan: robustness of the composite strategy (2026-12-12) | 472733e5f0d9 |
| `DAY_REGIME_PLAN.md` | خطة: هل في شي معروف أوّل اليوم بيتنبّأ بالأيام الكبيرة؟ (2026-12-18) | 9f6662b1ace1 |
| `DD_BRAKE_PLAN.md` | خطة فرامل الهبوط على المرجع (BOOK5 + TRIAD) (2026-12-14) | dc6e3c7b984a |
| `DEDUP_PLAN.md` | خطة: إزالة تكرار الفرصة نفسها بين المحرّكات (2026-12-12) | b2a095fca025 |
| `E0_LABELING_PLAN.md` | خطة المرحلة 2: طريقة الـ labels والتجربة E0 | eebce921f03a |
| `E1_PLAN.md` | خطة E1: خط الأساس الإحصائي | 4e7e77f0ccf5 |
| `E2_PLAN.md` | خطة E2: التعلم الآلي التقليدي (تجربة رسمية رقم 1 من 12) | efe4fe8f1a87 |
| `E3_PLAN.md` | خطة E3: الأفق والحواجز مع المعايرة (تجربة رسمية رقم 3 من 12) | c671036d3c7e |
| `E4_PLAN.md` | خطة E4: المعايرة والتوقع التوزيعي (تجربة رسمية رقم 2 من 12) | dfb8b98912f9 |
| `E6_PLAN.md` | خطة E6: التمثيل الذاتي من البيانات الخام (تجربة رسمية رقم 5 من 12) | 11095b1bf3ba |
| `ED_PLAN.md` | خطة ED: فحص معلومة الاتجاه (المرآة) (تجربة رسمية رقم 6 من 12) | 0c656a302a5a |
| `EL_PLAN.md` | خطة EL: صفقات طويلة داخل اليوم (تجربة رسمية رقم 4 من 12) | 6b70b92f3203 |
| `EVENTS_RICHNESS_SPEC.md` | مواصفة: قياس غنى الأحداث الإحصائية (نفس طريقة الـ Oracle العادل) | ab7a472e3eb4 |
| `FOLLOWUP_BOOK5.md` | فرضية متابعة جديدة: BOOK5 لحالو، بلا TRIAD (2026-12-18) | 981d809e74bc |
| `FOLLOWUP_REF_NO_TTREND.md` | فرضية متابعة تانية: REF بلا T_TREND (2026-12-18) | 50ac9ccdcd17 |
| `FORWARD_JUDGE.md` | كيف منحكم على نتيجة الـ FORWARD: إشارة المرور (2026-12-16) | b06a23afe547 |
| `FORWARD_SEAL.md` | قفل بيانات FORWARD (2026-12-12) | 8763aa9fd55c |
| `LEVELS_AUDIT_SPEC.md` | مواصفة: فحص مستقل لـ LEVELS (لحد 2025-06-30) | e08c24f43c36 |
| `MODEL_POOLS_DIR_PLAN.md` | Plan: freedom to learn direction on the current families (2026-12-12) | f44d57ee288b |
| `MODEL_POOLS_HYBRID_PLAN.md` | Plan: pools model, hybrid exit: no target with the daily trend, partial target against it (frozen before the run, 2026-12-12) | adda355bcd8a |
| `MODEL_POOLS_NOTARGET_PLAN.md` | Plan: the pools model with no target (2026-12-12) | 200d7a364c8e |
| `MODEL_POOLS_NOTARGET_ROBUST_PLAN.md` | Plan: how solid is the model with no target? (2026-12-12) | a3904777cd95 |
| `MODEL_POOLS_PLAN.md` | Plan: one monthly model on top of the candidate pools (frozen before any result, 2026-12-12) | 330b0f22a7b4 |
| `MODEL_POOLS_PLAN_v1.1.md` | Plan v1.1: the pools model + COMPRESS (2026-12-12) | 8a968c0bcc39 |
| `MODEL_POOLS_PLAN_v1.2.md` | Plan v1.2: treating the concentration with a daily rule chosen monthly (2026-12-12) | 596cec6a1ff8 |
| `MODEL_POOLS_PLAN_v2.md` | Plan v2: the pools model + "identity card" features for each signal (2026-12-12) | edcbd80448f9 |
| `MODEL_POOLS_ROBUST_PLAN.md` | Plan: how solid is the v1 result? (2026-12-12) | 5f17c241994c |
| `MOMENTUM_FILTER_MODEL_PLAN.md` | خطة: فلتر الزخم على صفقات الموديل بس (2026-12-12) | 51433da79087 |
| `MOMENTUM_FILTER_PLAN.md` | خطة: فلتر الزخم بالميزات التلاتة الثابتة على الصفقات المختارة (2026-12-12) | f3969a7ed624 |
| `NEW_ENGINE_SCREEN_PLAN.md` | Plan: searching for a new engine by what it adds to the portfolio (2026-12-12) | 31563400a60a |
| `ORACLE_FAIR_SPEC.md` | مواصفة: قياس Oracle عادل بين مرشّحين العيلات ومرشّحين الشبكة | 5e84af14c020 |
| `PULLBACK_AI_FILTER_PLAN.md` | Plan: an AI filter on the trader's pullback baskets (frozen before any result, 2026-12-12) | 7df63fa9dd04 |
| `PULLBACK_PLAN.md` | Plan: the pullback strategy, raw rules, no model (frozen before any result, 2026-12-12) | 0281f873cdeb |
| `PULLBACK_TRADER_PLAN.md` | Plan: the trader's pullback version (from his trade report), raw rules (frozen before any result, 2026-12-12) | 859766117d01 |
| `REF_ROBUST_PLAN.md` | خطة فحص متانة المرجع (BOOK5 + TRIAD): التكلفة، والتأخير، وسقف اللحظة (2026-12-13) | be33e5c67d72 |
| `SETTING_BOOK_PLAN.md` | خطة كتاب الوضعيات (SETTING_BOOK) (2026-12-15) | 7c18f1499706 |
| `SETTING_BOOK_PLAN_AMEND1.md` | تعديل 1 على كتاب الوضعيات: إعلان K3 فرضية للـ FORWARD (2026-12-15) | 7984b05b2aa0 |
| `SIDE_CAP_PLAN.md` | Plan: a cap on open risk in the same direction (2026-12-12) | 5bb7c6bd0718 |
| `SUBENGINE_PLAN.md` | خطة المحرّكات الجزئية: كتاب واحد من محرّكات متخصّصة (2026-12-13) | 7167b68a561b |
| `SUBENGINE_PLAN_AMEND1.md` | تعديل 1 على SUBENGINE_PLAN.md: الموديل على أحسن 3 تركيبات للمحرّكات الكبار (2026-12-13) | 70e9dab6a83b |
| `SUBENGINE_PLAN_AMEND2.md` | تعديل 2 على SUBENGINE_PLAN.md: تصحيح وحدات الجمع مع المرجع (2026-12-13) | f78648e8a201 |
| `SUBENGINE_PLAN_V2.md` | خطة المحرّكات الجزئية v2: كل عيلة محرّك لحاله (2026-12-13) | 0066b0ee3481 |
| `SUBENGINE_PLAN_V2_AMEND1.md` | تعديل 1 على SUBENGINE_PLAN_V2.md: بلا دمج أبداً (2026-12-13) | b5b8d6776369 |
| `SUBENGINE_PLAN_V2_AMEND2.md` | تعديل 2 على SUBENGINE_PLAN_V2.md: الكتاب المنقّح v2b (2026-12-13) | 2836c329195f |
| `TREND_FILTER_PLAN.md` | خطة: فلتر ترند الـ 4 ساعات على الصفقات المختارة (2026-12-12) | 19591a3f6785 |
| `UNIFIED_BOOK_BUILD_PLAN.md` | خطة بناء المحفظة "بعين المحفظة" (2026-12-12، قبل نتيجة M1) | 5e5eb9a4eca7 |
| `UNIFIED_ENGINE_DRAFT.md` | مسودة للنقاش: محرّك موحّد من TRIAD وBOOK5 (2026-12-12) | غير مجمّدة |
| `UNIFIED_ENGINE_PLAN.md` | خطة المحرّك الموحّد من TRIAD وBOOK5 (مثبّتة 2026-12-12) | 1f209501cbe1 |
| `UNIFIED_ENGINE_PLAN_AMEND1.md` | تعديل 1 على UNIFIED_ENGINE_PLAN.md (2026-12-12، قبل أي نتيجة من المرحلة 2 أو 3) | 3d979e1ce7c7 |
| `UNIFIED_ENGINE_PLAN_AMEND2.md` | تعديل 2 على UNIFIED_ENGINE_PLAN.md (2026-12-12، قبل أي نتيجة من المرحلة 3) | 5ae01f82bb91 |
| `UNIFIED_ENGINE_PLAN_AMEND3.md` | تعديل 3 على UNIFIED_ENGINE_PLAN.md: "محرّك من محرّكات" (2026-12-12) | 5d4c3f2d97c2 |
| `UNIFIED_ENGINE_PLAN_AMEND4.md` | تعديل 4 على UNIFIED_ENGINE_PLAN.md: اختبار المحرّكات التلاتة على 2024–2026 (2026-12-13) | d95dbde7571f |
| `UNIFIED_ENGINE_PLAN_AMEND5.md` | تعديل 5 على UNIFIED_ENGINE_PLAN.md: إصلاح خطأ الدمج حسب النتيجة (2026-12-12) | 958de4ddc898 |
| `UNIFIED_ENGINE_PLAN_AMEND6.md` | تعديل 6 على UNIFIED_ENGINE_PLAN.md: وزن التلات محرّكات جنب المرجع (2026-12-13) | e88e090fbad0 |
| `UNIFIED_ENGINE_PLAN_AMEND7.md` | تعديل 7: إعلان فرضية للـ FORWARD، المرجع + التلات محرّكات بوزن 0.2 (2026-12-13) | 80913f5e2908 |
| `V2B_EXIT_PLAN.md` | خطة خروج v2b لتوزيع الربح (2026-12-13) | 6bc1d7ef3483 |
| `V2B_ROBUST_PLAN.md` | خطة فحص متانة كتاب v2b: التكلفة والتأخير (2026-12-13) | e2bf10ff3709 |
| `ZONES_V2_LOCKED.md` | Zones engine v2 on gold — locked version | 1e018858bf6f |
