# تعديل 2 على UNIFIED_ENGINE_PLAN.md (2026-12-12، قبل أي نتيجة من المرحلة 3)

**موافقة المالك:** "Yes, move to GPU" (2026-12-12).

**السبب:** السرعة بس. تشغيل المرحلة 3 على الـ CPU (LightGBM) انوقف بعد 5 دقايق، وما انكتب ولا ملف scores، وما انشافت ولا نتيجة.
- قياس الوقت (1.4 مليون صف × 90 ميزة): LightGBM على الـ CPU 20.6 ثانية، وXGBoost على CUDA (RTX 5060) 9.6 ثانية.
- LightGBM على الـ GPU (OpenCL) كان أبطأ، ونسخة CUDA منه مش مبنية.

**التغيير:** البند 4 من التعديل 1 (LightGBM على الـ CPU) بيتبدّل بـ:
- `xgboost` مع `device="cuda"` و`tree_method="hist"` و`grow_policy="lossguide"`.
- `max_leaves=15` و`max_depth=0` و`n_estimators=300` و`learning_rate=0.03`.
- `subsample=0.8` و`colsample_bytree=0.8` و`reg_lambda=1.0` و`max_bin=256`.
- `min_child_weight`: XGBoost بيحسب أصغر ورقة بمجموع الـ hessian مش بعدد الصفوف، فبنقابل `min_child_samples=200` تبع LightGBM هيك:
  - **الانحدار:** `200 × متوسط الوزن` (الـ hessian = الوزن).
  - **التصنيف:** `50 × متوسط الوزن` (الـ hessian ≈ 0.25 × الوزن).
- المصنّف بـ `objective="binary:logistic"`، والانحدار بـ `objective="reg:squarederror"`.
- نفس البذور (1, 2, 3) بمتوسطها، ونفس قصّ yR بين −1.5 و+5، ونفس الأوزان، ونفس قواعد القطع.

**ما في شي تاني بيتغيّر.** المرحلة 3 الشهرية (الذراع المختار) بتشتغل بنفس المكتبة ونفس الإعدادات.
