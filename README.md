# باك إند بيان

FastAPI وPostgreSQL. العقد فيه 17 عملية، ويغطي تسجيل الدخول، المحادثة ومصادرها، رفع الفواتير والمراجعة، والبحث في كتالوج الموردين والخامات. بدأ V2 بدعم رفع عقود التوريد والبحث في بنودها من المحادثة. ملف العقد متاح في [docs/contract.json](docs/contract.json).

المشروع يستخدم `back-end`، وهو المجلد الموجود بجانب `front-end`. حقل `expected_revision` مطلوب عند الحفظ أو الاعتماد أو الرفض، حسب قرار المعمارية الأحدث وعقد الفرونت. التطبيق يشغّل عامل استخراج داخل عملية API واحدة. قاعدة البيانات وتخزين الأصول يستمران بين مرات التشغيل.

## تشغيل محلي على Windows

شغّل PostgreSQL وأنشئ قاعدة ومستخدمًا مخصصين. استخدم Python 3.12 أو أحدث، ونفّذ من `back-end` في PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

في `.env` اضبط `DATABASE_URL` و`JWT_SECRET` و`DEMO_PASSWORD`. استخدم قيمة عشوائية بطول 32 بايت على الأقل لمفتاح JWT. حسابات العرض بتستخدم كلمة المرور اللي بتحطها عند أول تشغيل للـseed.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m scripts.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

من `front-end` شغّل `npm run dev -- --host 127.0.0.1` وافتح `http://127.0.0.1:5173`. الواجهة بتطلب `/api` وVite بيمرّر الطلبات لباك إند على `http://127.0.0.1:8000`. نفس الربط بيشتغل مع `npm run build` ثم `npm run preview -- --host 127.0.0.1` على `http://127.0.0.1:4173`. افحص اتصال قاعدة البيانات من `/api/health` على أي عنوان منهم. صفحة Swagger متاحة على منفذ الباك إند المحلي عند `/docs`.

لو بتستخدم قاعدة بيان اللي اتجهزت أثناء الاختبار على الجهاز ده، شغّل PostgreSQL الخاص بالمشروع من جذر المشروع قبل تشغيل الواجهة والباك إند.

```powershell
& 'C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe' -D 'back-end/.local/integrated/postgres' -l (Join-Path $PWD 'back-end/.local/integrated/postgres.log') -o '-h 127.0.0.1 -p 55433' -w start
```

إعداد `back-end/.env` المحلي يستخدم حساب تشغيل مقيد. لتنفيذ migrations أو seed على القاعدة دي، استخدم عنوان دور التهيئة من `.local/integrated/migration.url` كمتغير `DATABASE_URL` في جلسة منفصلة. حسابات العرض اتبذرت بالفعل، وكلمة السر في متغير `DEMO_PASSWORD` داخل `back-end/.env`.

| حساب العرض | الاستخدام |
|---|---|
| `owner@copper.demo` | المحادثة والرفع والمراجعة بنفس الحساب |
| `reviewer@copper.demo` | الرفع والمراجعة |
| `limited@copper.demo` | المحادثة بدون أدوات التحليلات |
| `owner@nile.demo` | تجربة شركة تانية معزولة |

لتشغيل الاستخراج التلقائي والمحادثة، اضبط `GEMINI_API_KEY` و`GEMINI_MODEL`. تقدر تضبط `GEMINI_MODEL_FALLBACK` اختياريًا. استخدم الفواتير الاصطناعية مع حساب العرض. عند غياب إعدادات Gemini يظل رفع الفواتير والإدخال اليدوي والاعتماد متاحين، وترجع المحادثة خطأ خدمة موحدًا.

## تشغيل النظام بـDocker Compose

بعد نسخ `.env.example`، اضبط `POSTGRES_PASSWORD` إلى قيمة عشوائية URL-safe واضبط `JWT_SECRET` و`DEMO_PASSWORD`. Compose يضبط رابط قاعدة البيانات بين الحاويات تلقائيًا.

```powershell
docker compose up --build -d
docker compose exec api python -m scripts.seed
```

نفّذ الأوامر من `back-end`، ثم افتح `http://127.0.0.1:8080` وافحص `/api/health`. خدمة الويب تجمع الواجهة وAPI على نفس العنوان، وPostgreSQL وFastAPI متاحان لخدمات Compose داخل الشبكة. بيانات PostgreSQL وأصول الفواتير في volumes منفصلة. حدود الطلبات مفعّلة افتراضيًا، وSwagger مقفول في Compose.

## الاختبارات والتقييم

لاختبارات PostgreSQL، عيّن `TEST_DATABASE_URL` لقاعدة اختبار يسمح دورها بإنشاء schema واستخدام `pg_trgm`. الاختبارات بتنشئ schema مؤقتة بداخلها.

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m alembic check
```

لتجهيز عينات التقييم، شغّل الأمر التالي باستخدام Chrome مثبت محليًا. يولّد 24 فاتورة PDF وPNG و35 سؤالًا بإجابات مرجعية في `.local/evals`.

```powershell
.\.venv\Scripts\python.exe -m scripts.generate_invoices --browser-channel chrome
.\.venv\Scripts\python.exe -m scripts.seed --company eval
.\.venv\Scripts\python.exe -m evals.run_eval --only capture --limit 10
.\.venv\Scripts\python.exe -m evals.run_eval
```

قياس Gemini الفعلي يتطلب ضبط المفتاح والموديل. التقرير يقيس دقة الحقول، والقبول الخاطئ، وصحة الأداة والمصدر، وزمن الاستجابة.

تقييم الفواتير يطبّق نفس مطابقة المورد والخامات وفحوص المراجعة. نسبة `false_accept_rate` هي عدد الاستخراجات اللي فيها خطأ وعدّت من غير تنبيه أو تحذير، مقسومًا على عدد الاستخراجات اللي رجّعت حقولًا وفيها خطأ. حالات فشل الاستخراج تظهر في `failure_rate` وتتحسب بصفر حقول صحيحة في دقة الحقول. النتائج متاحة إجمالًا وحسب نوع العينة (`pdf` أو `clean` أو `noisy`).

## تجربة البحث في العقود

حدّث تبعيات الباك إند ثم شغّل `alembic upgrade head`. اضبط `GEMINI_API_KEY` و`GEMINI_MODEL` لتشغيل المحادثة و`GEMINI_EMBEDDING_MODEL` لاختيار موديل الفهرسة. القيمة الافتراضية `gemini-embedding-001`. استخدم عقودًا اصطناعية مع إعداد العرض. لو قيمة موديل الفهرسة فارغة، الفهرسة تعتمد على الكلمات.

1. في الواجهة المتصلة بالـAPI، اختار «عقد توريد» من صفحة المستندات وارفع PDF غير محمي فيه طبقة نص قابلة للنسخ، حتى 80 صفحة.
2. بعد ظهور «جاهز للبحث»، اسأل عن بند في العقد أو استخدم رقم العقد في السؤال. افتح المصدر من المحادثة لمعاينة الاقتباس والانتقال لصفحته.
3. من صف العقد، استخدم «رفع نسخة أحدث». النسخة القديمة تبقى في نتائج البحث لحد نجاح فهرسة الجديدة. بتفضل الملفات القديمة متاحة للمصادر المحفوظة، حسب صلاحية العرض.

تطلب أداة البحث صلاحيتي المحادثة وعرض المستندات. ترتيب النتائج يجمع BM25 والتشابه الدلالي، ثم يختار الموديل المقطع الداعم، والسيرفر يعرض النص الأصلي. الإصدار الأول يحفظ المتجهات في PostgreSQL ويحسب التشابه داخل الخدمة. دعم المستندات الممسوحة ضوئيًا وفهرسة `pgvector` على حجم أكبر مرحلة لاحقة.

## بيان · backend

ChatInput يرسل السؤال، ويعيد الخادم أحداث SSE ومصادر الإجابة. عند مراجعة مستند يفحص الخادم expected_revision قبل الحفظ.

نقطة الدخول `app/main.py`. راجع [تفاصيل الإعداد والاختبار](../docs/architecture/backend.md) و[الإصدارات والاعتماديات](../docs/TOOLS.md). من [مجلد التشغيل](.) استخدم `uv run --python 3.12 --no-project --with-requirements requirements-dev.txt python -m pytest -q tests` بعد إعداد المتطلبات. عند تعارض النسخة أعد فتح المستند وقارن البنود قبل الاعتماد.
