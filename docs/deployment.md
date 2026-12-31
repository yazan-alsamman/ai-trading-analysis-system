# النشر على السيرفر (CI/CD)

المنصة منشورة على VPS من Hostinger (Ubuntu 24.04، 2 vCPU، 8GB). **السيرفر يستضيف مشاريع أخرى حيّة يستخدمها الناس**، لذلك كل ما يخص مشروعنا معزول تماماً.

## الروابط
| | |
|---|---|
| موقع الويب | http://187.127.76.76:8080/ |
| API | `http://187.127.76.76:8080/api/v1/...` |
| التوثيق (Swagger) | http://187.127.76.76:8080/docs (مطفأ افتراضياً، انظر «تشغيل /docs يوم العرض») |
| الجاهزية | http://187.127.76.76:8080/api/v1/health/ready |
| جودة البيانات | http://187.127.76.76:8080/api/v1/health/data (503 إذا كانت أداة `degraded` أو `no_data`؛ لا يؤثر على النشر، انظر [data-quality.md](data-quality.md)) |
| التقويم الاقتصادي | `GET /api/v1/calendar/events` (بتسجيل دخول)، والاستيراد التاريخي `POST /api/v1/admin/calendar/import`، انظر [economic-calendar.md](economic-calendar.md) |
| WebSocket | `ws://187.127.76.76:8080/ws/market` |
| HTTPS (بعد خطوات [https.md](https.md)) | `https://triad.blog` و `wss://triad.blog/ws/market` عبر nginx السيرفر إلى `127.0.0.1:8090` |

لا يوجد دومين حالياً، ولذلك لا يوجد HTTPS. عند إضافة دومين نضع أمامه موقع nginx للسيرفر مع certbot.

## كيف يعمل
1. كل PR يشغّل CI (`.github/workflows/ci.yml`)، ولا يتم الدمج إلا وهو أخضر.
2. بعد الدمج إلى `main` ونجاح CI عليه، يعمل `Deploy` (`.github/workflows/deploy.yml`) تلقائياً:
   - يبني صور `ai-trading-backend` و`ai-trading-ai-service` و`ai-trading-web` (nginx مع موقع الويب المبني من `web/`) ويرفعها إلى GHCR بوسم هو أول 12 حرفاً من الـ commit.
   - يتصل بالسيرفر عبر SSH بالمستخدم `deploy-trading`، وينسخ ملفات الـ stack إلى `/opt/trading`، ثم يشغّل `infra/deploy/remote-deploy.sh`.
   - السكربت يسحب الصور ويشغّل الـ stack. الـ backend يطبّق `alembic upgrade head` عند الإقلاع، والـ workers لا تبدأ إلا بعد أن يصبح الـ backend سليماً.
   - إذا فشل فحص `/api/v1/health/ready` يعود السكربت تلقائياً إلى الوسم السابق ويفشل الـ workflow.
3. لإعادة النشر يدوياً: Actions ← Deploy ← Run workflow.
4. لفحص حالة السيرفر للقراءة فقط: Actions ← Server inspect ← Run workflow.
5. لترقية حساب موجود إلى مدير (بلا SSH): Actions ← Promote admin ← Run workflow، ثم اكتب إيميل الحساب. لا ينشئ حساباً ولا يغيّر كلمة السر.
6. نسخة احتياطية مشفّرة خارج السيرفر يومياً: Actions ← Off-site backup (انظر «النسخ خارج السيرفر»).

## قواعد السيرفر المشترك (لا تُكسر)
- لا نلمس أي حاوية أو شبكة أو volume أو موقع nginx لا يخص مشروع Compose المسمى `trading`.
- ممنوع `docker system prune` و`docker image prune` العام، وممنوع إعادة تشغيل Docker أو السيرفر، وممنوع `apt upgrade`.
- المنفذ العام الوحيد لمشروعنا هو `8080` (حاوية nginx). قاعدة البيانات مربوطة على `127.0.0.1:5435` فقط، وRedis والـ backend بلا منافذ على المضيف.
- الشبكة المستخدمة `172.30.57.0/24`: العناوين الديناميكية من `172.30.57.128/25` فقط (`DOCKER_IP_RANGE`)، وعنوان Nginx
  الثابت `172.30.57.10` خارجها. منافذ المشاريع الأخرى المحجوزة هي 80، 443، 3000-3005، 5000، 5432-5434، 6380، 9000، 9001، 27017.
- لكل حاوية حد للذاكرة والمعالج، ومجموع حدود الذاكرة 3520MiB (≈3.44GiB، نحو 45% من 7.8GB على السيرفر المشترك بلا swap) بعد إضافة `feed-ctrader` (128m، 0.25 CPU، B1) ورفع الـ backend إلى 640m لتحليل صور الشارت (Y14)، وسجلات Docker محدودة بـ 30MB لكل حاوية.
- `cpus:` سقف وليس حجزاً (مجموع سقوفنا 6.5 على سيرفر بـ 2 vCPU)، لذلك لكل خدماتنا `cpu_shares: 512` (الافتراضي 1024):
  عند انشغال السيرفر تأخذ المشاريع الأخرى ضعف وزننا من المعالج، وعندما يكون هادئاً نستطيع استخدام سقوفنا.

## على السيرفر
```
/opt/trading/
  docker-compose.yml   # نسخة من infra/deploy/docker-compose.prod.yml
  .env                 # يُولَّد مرة واحدة بأسرار عشوائية (600)، والإعدادات الجديدة في .env.example تُضاف إليه تلقائياً
  image.env            # IMAGE_TAG الحالي
  nginx/default.conf   # نسخة من infra/nginx/default.conf
  backups/             # pg_dump يومي الساعة 03:17، ويُحتفظ به 7 أيام
```
أوامر مفيدة (بعد `ssh -i ~/.ssh/trading_deploy deploy-trading@187.127.76.76`):
```bash
cd /opt/trading
alias dc='docker compose -f docker-compose.yml --env-file .env --env-file image.env'
dc ps
dc logs -f --tail 100 backend
dc exec backend python -m app.cli create-admin --email you@example.com --password '...'
dc exec backend python -m app.cli seed-instruments
```
للوصول إلى قاعدة البيانات من جهازك عبر نفق SSH:
```bash
ssh -i ~/.ssh/trading_deploy -L 5435:127.0.0.1:5435 deploy-trading@187.127.76.76
# ثم اتصل بـ localhost:5435، واسم المستخدم وكلمة السر موجودان في /opt/trading/.env
```

## الإشعارات (Y15)
- خدمة جديدة **`telegram-bot`** (نفس صورة الـ backend، 128MB، بلا منفذ): تستقبل أوامر تيليغرام
  بالـ long polling. إذا كان `TELEGRAM_BOT_TOKEN` فارغاً تبقى خاملة (لا تخرج، حتى لا يفشل
  `up --wait`).
- الـ `worker` يستهلك الآن الطابورين `celery,notifications`، ولم نضف worker جديداً.
- القنوات معطّلة طالما إعداداتها فارغة، والتطبيق يعمل عادياً. لتفعيلها أضف القيم في
  `/opt/trading/.env` ثم أعد النشر (Actions ← Deploy ← Run workflow):

| القناة | المتغيرات |
|---|---|
| تيليغرام | `TELEGRAM_BOT_TOKEN` (من @BotFather)، اختياري `TELEGRAM_BOT_USERNAME`، `TELEGRAM_MODE=polling` |
| البريد | `SMTP_HOST`، `SMTP_PORT=587`، `SMTP_USER`، `SMTP_PASSWORD`، `SMTP_FROM`، `SMTP_STARTTLS=true` |
| Push | `FCM_PROJECT_ID`، `FCM_CREDENTIALS_JSON` (ملف service account كـ JSON في سطر واحد، أو مسار ملف داخل الحاوية) |

- فحص بعد النشر (من أي جهاز، بتوكن مستخدم):
  ```bash
  curl -s http://187.127.76.76:8080/api/v1/health/ready
  curl -s -H "Authorization: Bearer $TOKEN" http://187.127.76.76:8080/api/v1/me/notifications/channels
  curl -s -X POST -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
       -d '{"channel":"in_app"}' http://187.127.76.76:8080/api/v1/me/notifications/test
  curl -s -H "Authorization: Bearer $TOKEN" http://187.127.76.76:8080/api/v1/me/notifications/unread-count
  ```

## الأخبار والمنشورات وتنبيهات الأسعار (Y18)
- لا خدمات جديدة. الـ `worker` الحالي ينفّذ جلب RSS (`news.fetch` كل 5 دقائق) وتقييم تنبيهات
  الأسعار (`alerts.evaluate` كل دقيقة)، والـ `beat` يجدولهما.
- Migration `0011` إضافية فقط: جداول جديدة، وقيم جديدة لـ `notification_type` عبر
  `ALTER TYPE ... ADD VALUE IF NOT EXISTS` خارج المعاملة (autocommit). عند الرجوع تبقى القيم.
- متغيرات جديدة (كلها لها قيم افتراضية آمنة، تُضاف تلقائياً إلى `.env` على السيرفر):
  `NEWS_RSS_ENABLED=true`، `NEWS_FETCH_TIMEOUT_SECONDS=10`، `NEWS_FETCH_MAX_BYTES=2097152`،
  `NEWS_RETENTION_DAYS=180`، `POST_ROLES=trader,analyst,expert,admin`، `POST_EDIT_WINDOW_HOURS=24`،
  `POSTS_PER_DAY=10`، `COMMENTS_PER_HOUR=60`، `REPORTS_PER_DAY=20`، `CONTENT_CREATE_COST=2`،
  `PRICE_ALERT_LIMIT_TRADER=20`، `PRICE_ALERT_LIMIT_ANALYST=100`،
  `PRICE_ALERT_LIMIT_EXPERT=100`، `PRICE_ALERT_LIMIT_ADMIN=100`.
- لإيقاف جلب RSS: `NEWS_RSS_ENABLED=false` ثم إعادة النشر، أو تعطيل مصدر واحد من
  `PATCH /api/v1/admin/news/sources/{id}`.
- مفتاح `news:write` لفادي يُنشئه حساب مدير (`POST /api/v1/me/api-keys`).
- فحص بعد النشر:
  ```bash
  curl -s -H "Authorization: Bearer $TOKEN" "http://187.127.76.76:8080/api/v1/news?limit=3"
  curl -s -H "Authorization: Bearer $TOKEN" "http://187.127.76.76:8080/api/v1/news/sources"
  curl -s -H "Authorization: Bearer $TOKEN" "http://187.127.76.76:8080/api/v1/news/sentiment?window=24h"
  curl -s -H "Authorization: Bearer $TOKEN" "http://187.127.76.76:8080/api/v1/posts?limit=5"
  curl -s -H "Authorization: Bearer $TOKEN" "http://187.127.76.76:8080/api/v1/me/price-alerts"
  ```

## الخبراء والاشتراكات والمحادثة (Y19)
- لا خدمات جديدة. التجديدات الشهرية/السنوية تنفّذها مهمة `subscriptions.renew` كل 10 دقائق (طابور `maintenance`).
- الدفع **تجريبي فقط** (`PAYMENT_PROVIDER=demo`): لا أموال حقيقية ولا مفاتيح مزوّد. صفحة الدفع التجريبية
  على `/api/v1/pay/demo/{checkout_id}`، وتقبل البطاقات التجريبية فقط.
- Migration `0012` إضافية فقط، وقيم enum الجديدة (`notification_type`، `post_visibility=subscribers`،
  `report_target=message`) تُضاف خارج المعاملة كما في 0011.
- متغيرات جديدة (قيم افتراضية آمنة، تُضاف تلقائياً إلى `.env`): `PAYMENT_PROVIDER=demo`،
  `PAYMENT_DEMO_WEBHOOK_SECRET=` (فارغ = سرّ يُولَّد ويُحفظ في Redis)، `PAYMENT_DEMO_TOOLS=false`،
  `PAYMENT_RETURN_URL=`، `PUBLIC_BASE_URL=`، `PLATFORM_FEE_PCT=20`، `SUBSCRIPTION_GRACE_DAYS=3`،
  `CHECKOUT_TTL_MINUTES=30`، `CHAT_MESSAGES_PER_MINUTE=30`، `CHAT_MESSAGES_PER_DAY=2000`،
  `CHAT_EDIT_WINDOW_MINUTES=15`، `CHAT_NOTIFY_COLLAPSE_MINUTES=5`.
- روابط الدفع مطلقة تلقائياً (Nginx يمرّر `Host` مع المنفذ :8080)؛ `PUBLIC_BASE_URL` اختياري لفرض عنوان آخر. و
  `PAYMENT_DEMO_TOOLS=true` لعرض أداة تقديم الوقت (fast-forward) في العروض التقديمية.
- فحص بعد النشر:
  ```bash
  curl -s -H "Authorization: Bearer $TOKEN" "http://187.127.76.76:8080/api/v1/experts"
  curl -s -H "Authorization: Bearer $TOKEN" "http://187.127.76.76:8080/api/v1/conversations"
  # checkout تجريبي (بحساب متداول وخطة موجودة) ثم فتح صفحة الدفع التجريبية:
  curl -s -X POST -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json'        -d '{"plan_id":"<plan id>"}' http://187.127.76.76:8080/api/v1/subscriptions/checkout
  curl -s "http://187.127.76.76:8080/api/v1/pay/demo/<checkout_id>" | grep -o '<title>[^<]*'
  ```

## التقويم الاقتصادي (B6)
- لا خدمات جديدة ولا أسرار. الـ `worker` ينفّذ `calendar.refresh` (يفحصه الـ `beat` كل 15 دقيقة،
  ويرسل طلباً واحداً فقط إلى ForexFactory كل 4 ساعات على الأكثر، ولا شيء لمدة 6 ساعات بعد 429/403).
- Migration `0014` تنشئ جدول `economic_events` وفهارسه فقط، ولا تلمس أي جدول آخر.
- متغيرات جديدة بقيم افتراضية آمنة: `CALENDAR_ENABLED=true`، `CALENDAR_FF_URL`،
  `CALENDAR_FETCH_INTERVAL_MINUTES=240`، `CALENDAR_FETCH_TIMEOUT_SECONDS=15`،
  `CALENDAR_FETCH_MAX_BYTES=2097152`، `CALENDAR_BACKOFF_HOURS=6`، `CALENDAR_CURRENCIES=USD`.
- Nginx يقبل حتى 51MB على مسار الاستيراد وحده (`/api/v1/admin/calendar/import`).
- البيانات التاريخية (Kaggle) لا تُرفع إلى المستودع أبداً: يرفعها المدير بنفسه عبر
  `POST /api/v1/admin/calendar/import` (الخطوات في [economic-calendar.md](economic-calendar.md)).
- فحص بعد النشر:
  ```bash
  curl -s -X POST -H "Authorization: Bearer $ADMIN_TOKEN" http://187.127.76.76:8080/api/v1/admin/calendar/refresh
  curl -s -H "Authorization: Bearer $ADMIN_TOKEN" http://187.127.76.76:8080/api/v1/admin/system/status | python3 -c 'import sys,json;print(json.load(sys.stdin)["calendar"])'
  curl -s -H "Authorization: Bearer $TOKEN" "http://187.127.76.76:8080/api/v1/calendar/events?min_impact=medium"
  ```

## عقد ai-service وجداول الذكاء الاصطناعي (B7 + B8)
- لا خدمات جديدة ولا أسرار، ولا شيء يستدعي ai-service بشكل مجدول بعد (هذا B9). العقد مسودة حتى يوافق فادي:
  [ai-contract.md](ai-contract.md).
- Migration `0015` تنشئ خمسة جداول جديدة فقط (`ai_setups`، `ai_setup_events`، `ai_model_versions`،
  `ai_setup_sizes`، `ai_setup_explanations`) ولا تلمس أي جدول آخر.
- متغيرات جديدة بقيم افتراضية آمنة: `AI_EVALUATE_TIMEOUT_SECONDS=10`، `AI_SIZE_TIMEOUT_SECONDS=5`،
  `AI_EXPLAIN_TIMEOUT_SECONDS=30`، `AI_MAX_RETRIES=2`، `AI_BARS_15M=500`، `AI_BARS_1H=500`، `AI_BARS_4H=300`.
- حد ذاكرة `ai-service` من 256m إلى **512m** (بموافقة يزن)، والمعالج كما هو (0.5). مجموع حدود ذاكرة مشروعنا
  من 3040MiB إلى **3296MiB** (≈3.22GiB)، أي نحو 41% من 7.8GB على سيرفر مشترك بلا swap: db 768،
  redis 192، backend 544، worker 384، worker-backtest 512، beat 192، telegram-bot 128، ai-service 512،
  nginx 64. هذه سقوف وليست استهلاكاً فعلياً.
- فحص بعد النشر (حساب مدير):
  ```bash
  curl -s -H "Authorization: Bearer $ADMIN_TOKEN" http://187.127.76.76:8080/api/v1/admin/ai/models
  curl -s -H "Authorization: Bearer $ADMIN_TOKEN" "http://187.127.76.76:8080/api/v1/admin/ai/setups?limit=5"
  ```

## إعدادات مخاطرة AI والصفقات المأخوذة (B10)
- لا خدمات جديدة ولا أسرار. Migration `0016` إضافية: `risk_profiles.leverage` (افتراضي 100 لكل الملفات الموجودة)
  و`risk_profiles.balance_set_at` (فارغ)، و`source` و`computed_at` في `ai_setup_sizes`، وجدول جديد `ai_setup_takes`.
- متغيرات جديدة بقيم افتراضية آمنة: `AI_SIZE_MODE=auto`، `AI_SIZE_CONCURRENCY=4`، `AI_DEFAULT_RISK_PCT=1.0`،
  `AI_DEFAULT_DAILY_LOSS_PCT=3.0`، `AI_DEFAULT_MAX_DRAWDOWN_PCT=10.0`. التفاصيل في
  [risk-management.md](risk-management.md#ai-setups-b10).
- لا توجد إعدادات AI في الإنتاج بعد، لذلك `/ai/setups/{id}/size` و`/take` تعيد 404 وهذا متوقع.
- فحص بعد النشر:
  ```bash
  curl -s -H "Authorization: Bearer $TOKEN" http://187.127.76.76:8080/api/v1/me/risk-profile   # leverage 100 و ai_risk
  curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $TOKEN" http://187.127.76.76:8080/api/v1/ai/setups/x/size  # 404
  curl -s -H "Authorization: Bearer $TOKEN" http://187.127.76.76:8080/api/v1/me/ai/trades   # {"items":[],"total":0,...}
  ```

## تنبيهات إعدادات AI والإشعارات العالقة (B11)
- لا خدمات جديدة ولا أسرار. Migration `0017` إضافية: قيمة `ai_setup` لنوع الإشعار، وجدولا `ai_setup_outbox` و`ai_alert_follows`،
  وعمود `next_attempt_at` (فارغ للصفوف الموجودة) وفهرس جزئي على `notification_deliveries`.
- مهمتان جديدتان على طابور `notifications` (خدمة `worker`): `ai_alerts.dispatch` كل 30 ثانية (استعلام مفهرس واحد حين لا يوجد شيء)،
  و`notifications.sweep` كل دقيقة (يعيد إرسال الإشعارات التي ضاعت مهمة إرسالها، ويعلّم ما هو أقدم من يوم `skipped` بدل
  إرساله، ويكتب سطراً واحداً `requeued=N expired=M`).
- متغيرات جديدة بقيم افتراضية آمنة: `AI_ALERTS_ENABLED=true`، `AI_ALERTS_BATCH=50`، `AI_ALERTS_MAX_ATTEMPTS=8`،
  `AI_ALERTS_MAX_AGE_SECONDS=900`، `AI_EXPLAIN_LANGS=ar,en`، `NOTIFICATION_SWEEP_AFTER_SECONDS=120`، `NOTIFICATION_SWEEP_BATCH=500`، `NOTIFICATION_SWEEP_MAX_AGE_SECONDS=86400`.
  التفاصيل في [notifications.md](notifications.md#ai-setup-alerts-b11).
- فحص بعد النشر (حساب مدير):
  ```bash
  curl -s -H "Authorization: Bearer $ADMIN_TOKEN" "http://187.127.76.76:8080/api/v1/admin/ai/outbox"   # total 0
  curl -s -H "Authorization: Bearer $ADMIN_TOKEN" http://187.127.76.76:8080/api/v1/admin/system/status | python3 -c 'import sys,json;print(json.load(sys.stdin)["ai_alerts"])'
  curl -s -H "Authorization: Bearer $TOKEN" http://187.127.76.76:8080/api/v1/me/ai/follows   # []
  ```

## HTTPS على triad.blog
- حاوية nginx الخاصة بنا تستمع أيضاً على المنفذ 8090، منشوراً على `127.0.0.1:8090` فقط، و8080 لم يتغير. موقع واحد
  جديد في nginx السيرفر يمرّر `https://triad.blog` إليه.
- القالب في `infra/host-nginx/`. النشر ينسخه إلى `/opt/trading/host-nginx/` ولا يطبّقه: الخطوات يدوية (root) في
  [https.md](https.md).
- النشر يفحص 8090 فحصاً إضافياً لا يُفشل النشر، فيكتب `Port 8090 (HTTPS proxy entry): ok` أو تحذيراً.
- `CORS_ORIGINS` و`PUBLIC_BASE_URL` تُضبط يدوياً بعد نجاح HTTPS (https.md، الخطوة 8)، ولا يغيّرها النشر.

## توزيع المهام على الـ workers (T05/T07 + hardening)
- `worker` (`-Q celery,notifications`): المسار الحي فقط: محرك الإشارات (`signals.*`)، تنبيهات الأسعار
  (`alerts.*`)، وإرسال الإشعارات والملخصات، وفحص جودة البيانات (`data_quality.check`)، وجلب التقويم
  الاقتصادي (`calendar.refresh`: طلب واحد كل 4 ساعات، 15 ثانية كحد أقصى).
- `worker-backtest` (`-Q backtests,maintenance`): الاختبارات التاريخية، والمهام غير العاجلة على طابور
  `maintenance`: جلب RSS وتنظيف الأخبار (`news.*`)، تنظيف التوكنات والمفاتيح (`housekeeping.*`)،
  احتفاظ صندوق الإشعارات (`notifications.cleanup`)، التجديدات (`subscriptions.renew`)، والملخص اليومي (`ops.*`).

## حذف حسابات التجربة (purge-demo)
سكربتات التحقق تنشئ حسابات بأسماء مثل `y19-…@example.com` و`e2e-…`. لحذفها مع كل ما تملكه:
```bash
python -m app.cli purge-demo --prefix y19-              # تجربة فقط: يعرض ما سيُحذف
python -m app.cli purge-demo --prefix y19- --yes        # حذف فعلي
python -m app.cli purge-demo --prefix e2e- --instrument-prefix E2E --yes
```
يرفض البادئات القصيرة (أقل من 3 أحرف) وحذف آخر مدير. **لا يُشغَّل على سيرفر الإنتاج من هنا** (لا SSH)؛ على
الإنتاج يحتاج تنفيذاً يدوياً مقصوداً عبر workflow مخصص لاحقاً.

## النسخ الاحتياطي والاستعادة
- **النسخ**: `backup.sh` يعمل يومياً الساعة 03:17 من crontab المستخدم `deploy-trading`:
  `pg_dump -Fc` إلى `/opt/trading/backups/trading-YYYY-MM-DD.dump`، ويحتفظ بـ 7 أيام.
- **اختبار الاستعادة** (محلياً، يلمس حاوية مؤقتة فقط ثم يحذفها):
  ```bash
  docker compose exec -T db pg_dump -U trading -Fc trading > /tmp/trading.dump
  bash infra/deploy/restore-test.sh /tmp/trading.dump aitradinganalysissystem-db-1 trading trading
  ```
  يقارن عدد الصفوف في الجداول الرئيسية (ومنها `candles_1m` و`candles_1h`) بين المصدر والنسخة المستعادة.
  آخر نتيجة: كل الجداول متطابقة (candles_1m 331,303 صف)، الاستعادة 13 ثانية لنسخة 16.6MB.
- **الاستعادة على السيرفر** (يدوياً عند الحاجة فقط، وتلمس stack الـ trading وحده). TimescaleDB يحتاج
  `timescaledb_pre_restore()` قبل `pg_restore` و`timescaledb_post_restore()` بعده:
  ```bash
  cd /opt/trading
  dc() { docker compose -f docker-compose.yml --env-file .env --env-file image.env "$@"; }
  dc stop backend worker worker-backtest beat telegram-bot          # لا كتابة أثناء الاستعادة
  dc exec -T db psql -U trading -d postgres -c "DROP DATABASE trading WITH (FORCE)"
  dc exec -T db psql -U trading -d postgres -c "CREATE DATABASE trading"
  dc exec -T db psql -U trading -d trading -c "CREATE EXTENSION IF NOT EXISTS timescaledb"
  dc exec -T db psql -U trading -d trading -c "SELECT timescaledb_pre_restore()"
  dc exec -T db pg_restore -U trading -d trading --no-owner < backups/trading-YYYY-MM-DD.dump
  dc exec -T db psql -U trading -d trading -c "SELECT timescaledb_post_restore()"
  dc up -d --wait                                                  # يعيد تشغيل الخدمات
  ```
  (`pg_restore` يقرأ الملف من stdin، فلا حاجة لنسخه داخل الحاوية.)

## النسخ خارج السيرفر (GitHub Actions)
النسخ اليومية على السيرفر وحده تضيع مع قرصه، لذلك يعمل workflow **Off-site backup**
(`.github/workflows/backup-offsite.yml`) يومياً الساعة 06:40 UTC، ويمكن تشغيله يدوياً من Actions ← Off-site backup ← Run workflow:
1. **على السيرفر قراءة فقط**: أمر `find` واحد في `/opt/trading/backups` يحدد أحدث `trading-*.dump`، ثم `scp` لهذا
   الملف. لا كتابة ولا أي أمر آخر. يفشل إذا كان عمر أحدث نسخة أكثر من 26 ساعة (أي أن النسخ اليومي على السيرفر لم يعمل).
2. يشفّر النسخة على الـ runner بـ `gpg --symmetric --cipher-algo AES256` بكلمة السر `BACKUP_PASSPHRASE`.
3. يفك التشفير مرة أخرى ويستعيد النسخة في حاوية TimescaleDB جديدة (`infra/deploy/restore-test.sh`): عدد الصفوف،
   الـ alembic revision، وهل `candles_1m` hypertable. أي خلل يُفشل التشغيل.
4. يرفع **الملف المشفّر فقط** كـ artifact باسم `trading-db-YYYY-MM-DD`. النسخة غير المشفّرة لا تُرفع أبداً، لأن أي شخص
   يستطيع قراءة الريبو يستطيع تنزيل الـ artifacts.
5. ملخص التشغيل يعرض اسم النسخة وحجمها وعمرها وsha256 ونتيجة اختبار الاستعادة.

**إعداد لمرة واحدة**: Settings ← Secrets and variables ← Actions ← New repository secret، الاسم `BACKUP_PASSPHRASE`،
والقيمة كلمة سر طويلة عشوائية (مثلاً ناتج `openssl rand -base64 32`). **احتفظ بنسخة منها خارج GitHub** (في مدير كلمات
سر مثلاً): GitHub لا يعرض الـ secret بعد حفظه، وبدونها لا يمكن فك أي نسخة. إذا لم يكن الـ secret موجوداً يفشل الـ workflow
برسالة واضحة ولا ينسخ شيئاً.

**الاحتفاظ**: 14 يوماً على GitHub (نسخة يومية بحجم ~16MB، أي حوالي 250MB من مساحة Actions)، و7 أيام على السيرفر.

**التنزيل وفك التشفير** (على جهازك):
```bash
gh run list --workflow "Off-site backup" --limit 5
gh run download <run-id> -n trading-db-YYYY-MM-DD        # أو من صفحة التشغيل ← Artifacts (ملف zip، فكّه أولاً)
gpg --decrypt --output trading-YYYY-MM-DD.dump trading-YYYY-MM-DD.dump.gpg   # يطلب كلمة السر
```
**الاستعادة محلياً** (للتحقق، حاوية مؤقتة فقط): `bash infra/deploy/restore-test.sh trading-YYYY-MM-DD.dump`

**الاستعادة على السيرفر** (عند فقدان النسخ هناك): انسخ الملف المفكوك إلى مجلد النسخ ثم اتبع خطوات «الاستعادة على
السيرفر» أعلاه بنفس الاسم:
```bash
scp -i ~/.ssh/trading_deploy trading-YYYY-MM-DD.dump deploy-trading@187.127.76.76:/opt/trading/backups/
```

## المراقبة والسجلات والحِمل
- `GET /api/v1/admin/system/status` (للمدير): الإصدار ومدة التشغيل، قاعدة البيانات (الحجم، الاتصالات،
  الـ migration)، Redis، طوابير Celery والـ workers وآخر تشغيل لكل مهمة مجدولة، حداثة بيانات السوق،
  قنوات الإشعارات، أخطاء 5xx في آخر ساعة، والـ WebSocket لكل عمليات الـ API (كل عملية تكتب أرقامها في Redis كل
  30 ثانية: `api_processes` و`clients` و`processes`) مع أرقام العملية التي خدمت الطلب (`process_*`). `GET /api/v1/health/live` للحياة فقط.
- السجلات: سطر واحد لكل طلب (`app.request`) فيه `request_id` (يُعاد في ترويسة `X-Request-ID`) والمسار
  والحالة والمدة والمستخدم. `LOG_FORMAT=auto` يعني JSON في الإنتاج. `APP_VERSION` يُثبَّت في الصورة عند البناء.
- اتصالات قاعدة البيانات: `DB_POOL_SIZE=5` و`DB_MAX_OVERFLOW=10` لكل عملية، و`DB_POOL_TIMEOUT=10`: عند
  الضغط ينتظر الطلب 10 ثوانٍ على الأكثر ثم يحصل على `503` مع `Retry-After` بدل 500.
- اختبار الحِمل: `infra/loadtest/` (k6 على الـ stack المحلي بحدود الإنتاج، **لا يُشغَّل على السيرفر**). آخر نتيجة
  (عمليتا backend، 1.5 CPU للـ backend ولقاعدة البيانات): 40 طلباً في الثانية، p50 بين 1.6 و2.4 ثانية (كان ~3.2)، وفشل
  ~2% كلها `503` (كان 6.3%). الـ backend وقاعدة البيانات ما زالا عند سقفيهما. التفاصيل في `infra/loadtest/README.md`.

## السعة (Y20 الجزء الثاني)
- الـ backend يعمل بعمليتي uvicorn (`API_WORKERS`، فارغ = 2 في الإنتاج و1 في التطوير). الاسم ليس `WEB_CONCURRENCY`
  لأن uvicorn يقرأ هذا المتغير بنفسه ويتعطل إذا وُجد فارغاً.
- ما تم فحصه لعمليتين: تحديد المعدل وقفل الدخول وحدود اتصالات WebSocket في Redis (مشتركة)؛ توزيع WebSocket عبر
  Redis Pub/Sub (كل عملية تستقبل كل رسالة لعملائها)؛ حضور المحادثة في Redis؛ عدّاد 5xx في Redis؛ سرّ webhook الدفع
  التجريبي يُنشأ بـ `SET NX`؛ الـ warm-up لكل عملية؛ إنشاء المدير الأول عند الإقلاع صار تحت قفل `pg_advisory_xact_lock`
  (كانت العمليتان تتسابقان)؛ وأرقام WebSocket في `/admin/system/status` صارت مجموع كل العمليات.
- أسوأ حالة لاتصالات قاعدة البيانات (`max_connections=100`): الـ backend 2 × (5 + 10) = 30، والـ `worker` عمليتا Celery
  × 8 (دفعة الإشعارات، NullPool) = 16، والـ `worker-backtest` 2 × 2 = 4، و`telegram-bot` 2، و`beat` 0، و`pg_dump` 1،
  وجلسات يدوية ~3، أي ~56 من 100.
- الحدود قبل/بعد: الـ backend من 384m / 1.0 CPU إلى 544m / 1.5 CPU (أعلى قمة 400MiB)، وقاعدة البيانات من 1.0 إلى 1.5
  CPU، و`cpu_shares: 512` للجميع. مجموع الذاكرة من 2880MiB إلى 3040MiB، ومجموع سقوف المعالج من 5.5 إلى 6.5.

## ترحيل الشبكة لمرة واحدة (Y20 الجزء الثاني)
كان عنوان Nginx ثابتاً (`172.30.57.10`) والعناوين الأخرى ديناميكية من نفس الشبكة، فقد تأخذ حاويةٌ أُعيد إنشاؤها مع Nginx
في نفس `up` عنوانَه. الآن للشبكة `ip_range: 172.30.57.128/25` (`DOCKER_IP_RANGE`)، وNginx خارجه. Docker لا يغيّر IPAM
لشبكة موجودة، لذلك `remote-deploy.sh` يفعل ذلك **مرة واحدة**:
- يجد شبكتنا بوسوم compose (`com.docker.compose.project=trading`، الشبكة `trading_default`) ويقارن `IPAM.Config` بالـ
  `ip_range` المطلوب.
- إذا لم يكن موجوداً: يطبع `=== ONE-TIME NETWORK MIGRATION`، ثم `docker compose down --remove-orphans` لمشروعنا فقط
  (**بدون `-v`**، فالبيانات تبقى)، ويحذف شبكتنا إن بقيت، ثم `up -d --wait` العادي يعيد إنشاءها.
- في النشر التالي يجد الـ `ip_range` فيتخطى ذلك. لا `prune` ولا أي شبكة أو حاوية لمشروع آخر.
- **توقف المنصة** من `down` حتى ينجح فحص الصحة: ~45 ثانية محلياً، ومتوقع 1-2 دقيقة على السيرفر، مرة واحدة عند دمج Y20
  الجزء الثاني.
- إذا فشل الإقلاع بعد الترحيل يعود السكربت إلى الصورة السابقة على الشبكة الجديدة كالعادة (جُرّب محلياً).

## تشغيل /docs يوم العرض
في الإنتاج Swagger UI و`/redoc` و`/openapi.json` مطفأة افتراضياً (`API_DOCS_ENABLED=` فارغ). لتشغيلها:
```bash
cd /opt/trading
sed -i 's/^API_DOCS_ENABLED=.*/API_DOCS_ENABLED=true/' .env
docker compose -p trading -f docker-compose.yml --env-file .env --env-file image.env up -d --no-deps --force-recreate backend
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/docs   # 200
```
لإطفائها بعد العرض (نفس الأمر بقيمة فارغة):
```bash
cd /opt/trading
sed -i 's/^API_DOCS_ENABLED=.*/API_DOCS_ENABLED=/' .env
docker compose -p trading -f docker-compose.yml --env-file .env --env-file image.env up -d --no-deps --force-recreate backend
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/docs   # 404
```
- الأمر يعيد إنشاء حاوية `backend` الخاصة بمشروعنا فقط (`--no-deps`)، ولا يمس nginx ولا أي مشروع آخر.
- **تحذير**: أطفئها بعد العرض مباشرة. النشر لا يغيّر قيمة موجودة في `.env` (يضيف المفاتيح الجديدة فقط)، فتبقى
  `/docs` مفتوحة للعموم إلى أن تُعاد القيمة فارغة.

## للبرومبتات القادمة
- أي إعداد جديد يُضاف إلى `.env.example` بقيمة افتراضية صالحة للإنتاج، فيصل إلى السيرفر تلقائياً في النشر التالي.
- أي خدمة جديدة تُضاف إلى `docker-compose.yml` (للتطوير) **وإلى** `infra/deploy/docker-compose.prod.yml` (للإنتاج) مع `mem_limit` و`cpus` و`cpu_shares: 512` و`restart: unless-stopped`، ومن دون أي منفذ عام.
- الـ migrations تُطبَّق تلقائياً عند النشر، لذلك يجب أن تكون آمنة على بيانات موجودة.

## بث cTrader الحي (B1)
- خدمة جديدة **`feed-ctrader`** (نفس صورة الـ backend، `python -m app.feeds.ctrader`، 128m و0.25 CPU و`restart: unless-stopped`، بلا منفذ: اتصال WebSocket صادر فقط). مجموع حدود الذاكرة من 3296MiB إلى **3424MiB**، ومجموع سقوف المعالج من 6.5 إلى 6.75.
- خاملة افتراضياً (`CTRADER_ENABLED=false`): تفحص كل دقيقة وتكتب سطراً واحداً في الساعة، ولا تتصل بـ cTrader حتى يُربط الحساب ويُفعَّل الإعداد.
- النشر يكتب `CTRADER_CLIENT_ID` و`CTRADER_CLIENT_SECRET` من أسرار GitHub في `/opt/trading/.env` **فقط إذا كان المفتاح غير موجود أو فارغاً**، عبر `set-env-secrets.sh` على stdin ودون طباعة القيم. خطوات التفعيل في docs/ctrader-feed.md.

## فلتر الدرجة في تنبيهات AI (B11b)
- إعداد جديد `AI_GRADES_ENABLED=false` (في `.env.example`، يصل في النشر التالي). في v1 لا يُرجع ai-service درجات (`grade` دائماً null)، فلا يُطبَّق `min_grade` ويصل تنبيه ARMED لكل متابع. `min_grade` يبقى محفوظاً كما هو.
- يُفعَّل (`true`) فقط حين يُرجع ai-service درجات، ثم إعادة تشغيل `worker` و`backend`. بلا migration وبلا خدمة جديدة.

## تتبع دقة التوقعات (Y16)
- Migration **0022** إضافية فقط: جدول جديد `signal_outcomes` مع فهرس على `resolved_at`، ولا تغيّر أي جدول موجود.
- إعدادات جديدة في `.env.example`: `PREDICTION_HORIZON_BARS=10`، `PREDICTION_RESOLVE_INTERVAL_SECONDS=300`، `PREDICTION_RESOLVE_BATCH=500`.
- مهمة beat جديدة `predictions.resolve_signals` على طابور `maintenance` (أي `worker-backtest`، وليس `worker` الحي). بلا خدمة جديدة. كل تشغيل يحسم 500 إشارة كحد أقصى ويقرأ شموع أفقها فقط، فتُحسم الإشارات القديمة تدريجياً.
- فحص بعد النشر: `GET /api/v1/admin/predictions/resolver` (آخر تشغيل والمتبقي `backlog`) و`GET /api/v1/predictions/stats`. التفاصيل في docs/predictions.md.

## التوصيات (Y17)
- بلا migration وبلا خدمة أو مهمة Celery جديدة: نقطتا قراءة فقط في الـ backend، `GET /api/v1/me/recommendations` و`GET /api/v1/recommendations/strategies`.
- إعدادات جديدة في `.env.example`: `RECOMMENDATION_MAX_AGE_BARS=3`، `RECOMMENDATION_MIN_SAMPLES=20`، `RECOMMENDATION_CACHE_SECONDS=300`، `RECOMMENDATIONS_NOTIFY=false`. القيمة الأخيرة مطفأة، فلا يتغير إشعار الإشارة.
- سجل كل (أداة، فريم) يُخزَّن في Redis تحت `reco:track:*` لمدة 300 ثانية، ولا يُخزَّن أي شيء خاص بمستخدم. التفاصيل في docs/recommendations.md.

## تحليل صورة الشارت عبر Gemini (Y14)
- Migration **0023** إضافية فقط: جدول جديد `chart_analyses` (الصورة نفسها لا تُخزَّن، فقط بصمتها SHA-256).
- إعدادات جديدة في `.env.example` بقيم آمنة: `GEMINI_API_KEY=` (فارغ = الميزة مطفأة، 503، وباقي المنصة يعمل)، `CHART_ANALYSIS_ENABLED=true`، `CHART_VISION_MODEL=gemini-3.6-flash`، `CHART_VISION_TIMEOUT_SECONDS=45`، `CHART_IMAGE_MAX_BYTES=5242880`، الحدود اليومية `CHART_ANALYSIS_DAILY_LIMIT_{TRADER,ANALYST,EXPERT,ADMIN}=5/20/20/100`، و`CHART_ANALYSIS_MAX_CONCURRENT=1`.
- السر: خطوة جديدة في `deploy.yml` تكتب `GEMINI_API_KEY` من سر GitHub بنفس الاسم إلى `/opt/trading/.env` **فقط إذا كان المفتاح غير موجود أو فارغاً**، عبر `set-env-secrets.sh` على stdin ودون طباعة القيمة. إذا لم يُضبط السر في GitHub تطبع "GEMINI_API_KEY not set in GitHub: skipped" ويستمر النشر. خطوة `up -d` التالية تعيد إنشاء الـ backend (وسم صورة جديد) فيقرأ المفتاح.
- Nginx: موقع خاص بـ `/api/v1/analysis/chart-image` فقط، مع `client_max_body_size 6m` و`proxy_read_timeout 60s`. باقي المسارات بلا تغيير.
- الذاكرة: حد الـ backend من 544m إلى **640m (+96m)** بعد القياس (4 تحليلات متوازية بأسوأ صور 4.5MB، القمة 508MiB؛ التفاصيل في docs/chart-analysis.md §7). مجموع حدود الذاكرة من 3424MiB إلى **3520MiB** (≈45% من 7.8GB).
- بلا خدمة جديدة وبلا منفذ عام. التفعيل: أضف سر GitHub `GEMINI_API_KEY`، ثم ادمج أو أعد تشغيل Deploy، وتحقق أن `/admin/system/status` يعرض `chart_analysis.enabled: true`.


## استقبال أحداث TRIAD (محرك الذهب على VPS فادي)
- Migration **0027** إضافية فقط: جدول جديد `triad_events` و view `triad_setups` (آخر حالة لكل `setup_id`). لا تغيّر أي جدول موجود.
- إعدادات جديدة في `.env.example`: `TRIAD_ENABLED=false` (مطفأ: `POST /api/v1/triad/events` يعيد 503)، `TRIAD_READS_FOR_ALL_USERS=true`، `TRIAD_PUSH_PER_MINUTE=60`، `TRIAD_HEARTBEAT_STALE_SECONDS=180`.
- بلا خدمة جديدة وبلا منفذ عام وبلا مهمة Celery. الـ VPS يرسل عبر HTTPS على الاسم العام فقط. Nginx الحاوية: `location` خاص بالمسار بحد 2m. Nginx المضيف (يُركَّب يدوياً): `location` خاص فيه allow-list معلّقة لـ IP الـ VPS، تُفعَّل حين يكون IP ثابتاً.
- القراءة لكل مستخدم مسجّل تحت `/api/v1/triad/*` مع تنبيه "ديمو، استشاري، غير مضمون" (قرار يزن). `TRIAD_READS_FOR_ALL_USERS=false` يجعلها للأدمن فقط. الأحداث الخام `/api/v1/admin/triad/events` للأدمن دائماً.
- التفعيل: أنشئ من حساب أدمن مفتاح API بصلاحية `triad:write` فقط و`rate_limit_per_minute: 60`، وسلّمه لفادي ليضعه في `.env` على الـ VPS فقط (لا يوضع في git)، ثم `TRIAD_ENABLED=true` في `/opt/trading/.env` وأعد تشغيل `backend`. التفاصيل في docs/triad.md.

## تقييم تقارير المتداول (Trader report evaluation)
- مسار جديد `POST /api/v1/me/trader/evaluate` (docs/ai-contract.md §15): المستخدم المسجّل يرفع تقرير MT5 (حقل `file`، حتى 20MB) فيمرّره الـ backend كما هو إلى `/v1/trader/evaluate` في ai-service ويعيد رد المحرك (JSON مضغوط gzip) كما هو. **بلا تخزين**: لا migration ولا جدول ولا مفتاح Redis ولا ملف مؤقت، ولا يُسجَّل في السجلات إلا الأحجام والحالة ومعرّف الطلب.
- إعدادات الـ backend (قيمها الافتراضية في الكود، لا حاجة لإضافتها إلا للتغيير): `TRADER_EVALUATE_ENABLED=true` (false = 503 `not_configured`)، `AI_TRADER_TIMEOUT_SECONDS=90`، `TRADER_REPORT_MAX_BYTES=20000000`، `TRADER_MAX_CONCURRENT=2` (لكل worker). **المسار يعمل فور النشر** لأن القيمة الافتراضية true: إذا لم تكن صورة ai-service على السيرفر تحتوي `/v1/trader/evaluate` بعد فالرد 502 `analysis_failed`؛ اضبط `TRADER_EVALUATE_ENABLED=false` حتى تُنشر.
- متغيرات يضبطها يزن في `/opt/trading/.env` (الأسماء فقط، تصل إلى ai-service عبر قائمة صريحة في `docker-compose.prod.yml`، وفارغة = بلا شموع وسرد بالقالب): `TRADER_PRICE_SOURCE`، `TRADER_CANDLES_BASE_URL`، `TRADER_CANDLES_API_KEY`، `TRADER_CANDLES_INSTRUMENT_ID`، `GEMINI_MODEL`. و`GEMINI_API_KEY` موجود أصلاً للـ backend، والآن يصل إلى ai-service أيضاً: هذا يشغّل نموذج اللغة في سرد تقرير المتداول **وفي `/v1/explain` كذلك** (F3 عند فادي). ثم أعد إنشاء `ai-service` فقط.
- Nginx الحاوية (`infra/nginx/trading-site.inc`، يُنشر مع الـ deploy): `location = /api/v1/me/trader/evaluate` بـ `client_max_body_size 21m` و`proxy_read_timeout 120s` و`proxy_send_timeout 120s` و`proxy_request_buffering off` و`proxy_max_temp_file_size 0`. **Nginx المضيف** (`infra/host-nginx/triad.blog.conf`) يُركَّب يدوياً: انسخ نفس الـ `location`، ثم `nginx -t` و`systemctl reload nginx`. بدونه ينتظر المضيف 60 ثانية فقط (القيمة الافتراضية) ويخزّن الطلب الكبير مؤقتاً على قرصه قبل تمريره.
- بلا خدمة جديدة وبلا منفذ عام: ai-service لا ينشر المنفذ 8001 في الإنتاج. الذاكرة: كل worker يحمل حتى تقريرين (~20MB لكل واحد مع الرد) لم يُقَس بعد تحت `mem_limit` الحالي للـ backend.

## الفحص بعد النشر: Prod smoke (Y20)
workflow يدوي فقط (`.github/workflows/prod-smoke.yml`، لا يعمل تلقائياً أبداً): Actions ← Prod smoke ← Run workflow. يشغّله يزن
**بعد كل نشر، ويوم العرض** (انظر [demo-day.md](demo-day.md)).
- يعمل من runner الخاص بـ GitHub على `http://<VPS_HOST>:8080` (نفس سر `VPS_HOST` الذي يستخدمه النشر). **لا SSH** ولا يلمس السيرفر.
- **قراءة فقط**: كل الطلبات GET، والطلب الوحيد غير GET هو تسجيل الدخول. لا DELETE، ولا `POST /analysis/chart-image` أبداً
  (يستهلك حصة Gemini). السكربت `infra/smoke/prod_smoke.py` يرفض أي طلب آخر.
- التوكن مُقنَّع (`::add-mask::`) ولا يُطبع، ولا يُطبع أي جسم استجابة: أعداد وحالات وأعلام فقط، وسطر واحد لكل فحص
  (`ok` / `warn` / `fail`).
- **بلا حساب**: `/api/v1/health` و`/health/ready` و`/health/data` (حالة `degraded` تُطبع `warn` ولا تُفشل)، وصفحة الويب
  (`<div id="root">`)، و`/api/v1/market/instruments` و`/calendar/events` لآخر 7 أيام (بلا حساب يجب أن تعيدا 401).
- **مع حساب** (فقط إذا وُجد السرّان `SMOKE_EMAIL` و`SMOKE_PASSWORD`): تسجيل الدخول ثم GET فقط:
  `/admin/system/status` (تطبع الأعلام: AI evaluate، الدرجات `ai_alerts.grades_enabled`، تحليل الشارت، حالة بث cTrader وانتهاء
  التوكن، تحديث التقويم)، `/predictions?source=ai&limit=1` (إعدادات AI المنشورة؛ لا توجد قائمة `/ai/setups` للمستخدمين)،
  `/predictions/stats`، `/admin/predictions/resolver`، `/analysis/chart-image/quota`، `/me/recommendations?limit=1`، وعدد
  الأدوات وأحداث التقويم.
- **يفشل فقط عند عطل حقيقي**: 5xx (غير 503 المقصود مثل `not_configured` أو بيانات `degraded`)، أو فحص الصحة/الجاهزية لا
  يجيب، أو صفحة الويب غير موجودة، أو رُفض تسجيل الدخول. ميزة مطفأة أو حساب ليس مديراً = `warn`.
- **إضافة السرّين (مرة واحدة)**: أنشئ حساباً خاصاً للفحص (يفضَّل مديراً لترى الأعلام؛ بلا مدير تبقى الفحوص العامة)، ثم
  Settings ← Secrets and variables ← Actions ← New repository secret: `SMOKE_EMAIL` و`SMOKE_PASSWORD`. لا تضع كلمة السر
  في الريبو أبداً. بدونهما يعمل الفحص العام فقط ويطبع `warn login: SMOKE_EMAIL / SMOKE_PASSWORD not set`.
- مثال حقيقي (2026-10-27، على السيرفر بلا حساب: `VPS_HOST=<VPS_HOST> python infra/smoke/prod_smoke.py`):
  ```
  ok   health: 200
  ok   ready: database, redis and migrations ok
  ok   data: ok (fxpro:XAU/USD ok)
  ok   web: index.html with <div id="root">
  ok   instruments: 401 without a login (auth enforced)
  ok   calendar: 401 without a login (auth enforced)
  warn login: SMOKE_EMAIL / SMOKE_PASSWORD not set: public checks only
  summary: 6 ok, 1 warn, 0 fail
  ```

## اختبارات التكامل النهائية (Y20)
- مهمة `e2e` في CI تشغّل الآن أيضاً `fake-ai` و`fake-gemini` (ملفّا profile للتطوير/CI فقط، غير موجودين في
  `infra/deploy/docker-compose.prod.yml`، بلا منفذ منشور)، وتضبط في `.env` الخاص بها فقط: `AI_SERVICE_URL=http://fake-ai:8001`،
  `AI_EVALUATE_ENABLED=true`، `CHART_VISION_BASE_URL=http://fake-gemini:8002`، ومفتاح `GEMINI_API_KEY` وهمي. CI لا يستدعي
  Gemini ولا ai-service حقيقياً أبداً.
- ملفات جديدة في `backend/tests_e2e/`: `test_09_ai_evaluate.py` (B9-B11)، `test_10_predictions_recommendations.py`
  (Y16، Y17)، `test_11_chart_analysis.py` (Y14، ومنها إطفاء الميزة بإعداد واحد وإعادة إنشاء الـ backend: 503).
- إعداد جديد في `.env.example`: `CHART_VISION_BASE_URL=` (فارغ في الإنتاج دائماً). و`/admin/system/status` يعرض الآن
  `ai_alerts.grades_enabled`. بلا migration وبلا خدمة إنتاج جديدة ولا منفذ عام.
- مدة مهمة `e2e` في CI: نحو 4:05 دقائق (كانت 2:19 إلى 3:08 على main)؛ خطوة الاختبارات 139 ث بدل 65 ث، معظم الزيادة من
  `test_11` (نحو 36 ث: إعادة إنشاء الـ backend مرتين).

## تشغيل gold_levels على السيرفر
(B13، العقد 0.3.0، التفاصيل في [ai-contract.md القسم 14](ai-contract.md#14-contract-030-gold_levels-and-daily-volatility-b13))
- النشر نفسه لا يغيّر شيئاً على السيرفر: Migration **0024** إضافية (أعمدة فارغة `exit_type` و`exit_reason` في `ai_setups`،
  و`sl` في `ai_setup_events` و`ai_setup_outbox`، وجدول جديد `ai_volatility_daily`)، و`AI_PROFILES` يبقى `intraday`،
  و`AI_BARS_15M` على السيرفر يبقى كما هو. تُضاف تلقائياً من `.env.example`: `AI_GOLD_LEVELS_BARS=5m:3000,1h:500,4h:300,1d:260`،
  `AI_GOLD_LEVELS_INSTRUMENTS=fxpro:XAU/USD`، `AI_NOTIFY_SL_MOVED=true`.
- مهمة beat `ai.evaluate_tick` تعمل الآن كل 5 دقائق (كانت كل 15)، وتجدول `intraday` عند حدود الـ 15 دقيقة فقط كما كان.
  بلا خدمة جديدة ولا منفذ عام.
- **بعد أن ينشر فادي جهته فقط** (ai-service يفهم `gold_levels`)، سطر واحد في `.env` ثم إعادة إنشاء `worker` و`beat` فقط:
  ```bash
  cd /opt/trading
  sed -i 's/^AI_PROFILES=.*/AI_PROFILES=intraday,gold_levels/' .env
  grep -E '^AI_(PROFILES|GOLD_LEVELS_|NOTIFY_SL_MOVED)' .env
  docker compose -p trading -f docker-compose.yml --env-file .env --env-file image.env \
    up -d --no-deps --force-recreate worker beat
  # بعد حد الـ 5 دقائق التالي + 20 ث: آخر تشغيل لكل ملف تداول، وآخر يوم تذبذب مخزّن
  curl -s -H "Authorization: Bearer $ADMIN_TOKEN" http://127.0.0.1:8080/api/v1/admin/system/status \
    | python3 -c 'import json,sys; s=json.load(sys.stdin)["ai_evaluate"]; print(json.dumps({k: s.get(k) for k in ("profiles","profile_settings","volatility","last_runs")}, indent=1))'
  ```
  للإيقاف: نفس السطر بـ `AI_PROFILES=intraday` ونفس إعادة الإنشاء. تنبيه تحريك الستوب يطفأ بـ `AI_NOTIFY_SL_MOVED=false`
  (ثم `worker` فقط).
- الذاكرة: قيس محلياً عامل بإعدادات الإنتاج (`--concurrency 2`، حد 384m بلا swap) والملفّان على نفس حد الـ 15 دقيقة
  وبالعدد الكامل من الشموع (intraday 2000 ثم 2500 من 15m، وgold_levels 3000 من 5m، وسنة من 1m في القاعدة): الذروة
  **272MiB من 384MiB** (نحو 71%)، وكل عملية فرعية تزيد نحو 13 إلى 15MiB أثناء التقييم. حجم الطلب نحو 450KB لـ intraday
  و590KB لـ gold_levels. لذلك لا تغيير في `mem_limit`.
- صورة الـ backend تثبّت الآن `celery[redis]`: kombu 5.7 يستورد `packaging` لنقل redis ولا يعلنه إلا في إضافة `redis`،
  فبناء جديد للصورة بدونها يُسقط `worker` و`beat` عند الإقلاع (`No module named 'packaging'`).
- `AI_BARS_15M=2500` (طلب فادي لنموذج التذبذب) **ليس جزءاً من هذا النشر**: يُغيَّر لاحقاً بسطر `.env` واحد في برومبت سيرفر.

## رموز واتساب عبر LightOTP (docs/otp.md)

- إعدادات جديدة في `.env.example`: `LIGHTOTP_TOKEN=` (فارغ = الميزة مطفأة، 503، وباقي المنصة يعمل)، `LIGHTOTP_BASE_URL=https://api.lightotp.com`، `LIGHTOTP_TIMEOUT_SECONDS=15`، `LIGHTOTP_LANGUAGE=ar`، `OTP_LENGTH=5`، `OTP_TTL_SECONDS=300`، `OTP_MAX_ATTEMPTS=5`، `OTP_RESEND_SECONDS=60`، `OTP_PHONE_PER_HOUR=5`، `AUTH_OTP_IP_PER_MINUTE=5`.
- المفتاح: إما سطر `LIGHTOTP_TOKEN=...` يدوياً في `/opt/trading/.env` (بأحرف كبيرة)، أو سر GitHub بنفس الاسم تكتبه خطوة جديدة في `deploy.yml` إلى `.env` **فقط إذا كان غير موجود أو فارغاً** عبر `set-env-secrets.sh` ودون طباعة القيمة.
- Migration `0025` إضافية وآمنة: عمودان `phone_e164` و`phone_verified_at` (NULL لكل المستخدمين الحاليين) مع قيد unique وفحص E.164.
