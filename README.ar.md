# Elmojtaba Harness — نسخة أودو

الوضع السريع هو الافتراضي: نسخة عمل معزولة وفحص ساكن فقط. أما التغيير الذي يمس الحقول المخزنة أو البيانات الموجودة أو صلاحيات الوصول أو القيود المحاسبية فيُنفذ بالوضع العادي (`--regular`) مع نسخة من قاعدة البيانات واختبارات ودليل نجاح، إلا إذا طلب المستخدم الوضع السريع. القاعدة كاملة في `skills/elmojtaba-harness/SKILL.md`.

أدوات ومهارات لإدارة مهام برمجة Odoo محليًا: تخطيط المهمة، وإنشاء نسخة عمل
وقاعدة اختبار منفصلتين، وتنفيذ التغيير، ثم تسجيل دليل نجاح وتسليمه للمراجعة.
لا تدمج طلبات الدمج تلقائيًا.

[النسخة العامة](https://github.com/elmojtaba-o/elmojtaba-harness/tree/general-purpose) · [English](README.md)

## سير العمل

![سير العمل: التعريف، التجهيز، التنفيذ، المراجعة](docs/workflow.ar.svg)

- **الخطة تُكتب مرة واحدة.** إذا كانت على قضية GitHub خطة متفق عليها من جلسة أخرى، يتأكد
  الوكيل من أنها جاهزة وينفّذها كما هي، ولا يسأل إلا عمّا ينقصها، ويزيل العلامة `planned`
  عند بدء العمل. [الخطط المحفوظة](skills/harness-planning/saved-plan.md)
- **خطة كاملة للتغيير الكبير، وقصيرة للإصلاح الصغير.** عند إضافة ميزة يراجع الوكيل قائمة
  أسئلة خاصة بنوع التغيير، ويذكر مصدر كل معلومة عن طريقة عمل النظام اليوم، ويكتب معايير
  قبول للحالة العادية وحالة الرفض والسجلات القديمة وما يجب ألا يتغير. ثم يبحث وكيل آخر لم
  يطّلع على المحادثة عن التخمينات والمعلومات الخاطئة قبل أن توافق على الخطة.
  [أيهما يُستخدم](skills/harness-planning/SKILL.md) · [الخطة الكاملة](skills/harness-planning/full-plan.md)
- **فحص الوضع قبل الكود.** عند الإبلاغ عن خطأ يستبعد الوكيل أولًا أن يكون الإصدار المثبت
  مختلفًا عن الكود، أو أن يكون الإصلاح موجودًا في الفرع الدائم الآخر، أو أن يكون السجل مرتبطًا
  بمستخدم مؤرشف أو مكرر، أو أن تكون شاشة أخرى تخفي الحقل.
  [الفحوص](skills/harness-planning/situation.md)
- **المراجع ليس من كتب الكود.** يثبت المراجع الحقيقة الواحدة التي تجعل التغيير آمنًا، ولا
  تُقبل ملاحظة دون ناتج فعلي يثبتها. [المراجعة](skills/harness-review/SKILL.md)

## التثبيت

```bash
git clone --branch odoo https://github.com/elmojtaba-o/elmojtaba-harness.git
python3 elmojtaba-harness/scripts/install.py --target /absolute/path/to/your-addons
```

المثبت لا يستبدل ملفاتك المختلفة أو تعليمات `AGENTS.md`، ولا ينشئ commit أو
يرفع شيئًا. اقرأ `HARNESS.md` داخل مشروعك بعد التثبيت، وجهز ملف الإعداد
باستخدام `scripts/odoo-agent-config.example.sh`.

يلزم Odoo مثبت وبيئة Python مناسبة وPostgreSQL وأدوات الاختبار. لا تتضمن
الحزمة Odoo أو قواعد بيانات أو بيانات دخول. استخدم قالب اختبار منقحًا ومنفصلًا
عن الإنتاج؛ إنشاء النسخة يغلق الاتصالات بالقالب المحدد.

## اختيار الإصدار

```bash
scripts/odoo-agent-up.sh --regular 7 example-fix --odoo-version 17
```

يختار المعامل نسخة مثبتة ومهيأة لديك. يمكن تعريف ملف مستقل لكل إصدار ضمن
`~/.config/odoo-agent/versions/` باستخدام المثال المرفق. تُفحص نسخة البرنامج
ونسخة القالب قبل إنشاء الموارد، ويُمنع الاستئناف بإصدار مختلف.

## التوافق وحدود التحقق

النسخة مخصصة لأودو مع اختيار الإصدار المثبت في إعداداتك.
**Odoo 17.0 Community هو الإصدار المختبر فعليًا.** الإصدارات الأخرى تجريبية وتتطلب
`ODOO_ALLOW_UNTESTED=1` مع `ODOO_ACCOUNT_MODE=preserve`. اختيار رقم إصدار لا
يرحّل قواعد البيانات ولا يجعل إضافات مشروعك متوافقة معه تلقائيًا.

## دليل النجاح والاستئناف

بعد كتابة اختبارك وحفظ الكود والاختبار في commit داخل نسخة العمل:

```bash
scripts/odoo-agent-evidence.sh 7 tests/harness-login.spec.ts
scripts/odoo-agent-evidence.sh 7 --verify
scripts/odoo-agent-down.sh 7 --keep-worktree
```

الفيديو وملف البيانات المصاحب له مرتبطان بالتعديل المختبر. تشغيل `up --regular` للمهمة
نفسها يستأنف نسخة العمل ويعيد إنشاء قاعدة الاختبار. المثال المرفق يختبر الدخول
فقط؛ أضف اختبارات للسلوك المطلوب في مشروعك.

## الفحص الساكن والتسليم

قبل كل طلب دمج يجرّب أمر واحد دمج التغيير في الفرع المستهدف داخل مكان مؤقت، ثم
يذكر ما سيتعطل: شيفرة لا يستطيع بايثون الخاص بـ Odoo تحميلها، وأسماء غير معرّفة، ودوال مكررة، وملفات لا يحمّلها
Odoo، ومعرّفات خارجية غير موجودة، ونماذج بلا صلاحيات، ورقم إصدار مستخدم من قبل،
وملفات ترحيل لن تعمل. المشكلات الموجودة في الفرع من قبل تُعدّ ولا تُحتسب على
التغيير. لا يغيّر الأمر المستودع ولا أي قاعدة بيانات.

```bash
git fetch origin
python3 scripts/odoo-agent-check.py check --base origin/main
python3 scripts/odoo-agent-check.py twin --base origin/UAT --other issue-7-example-fix --other-base origin/main
python3 scripts/odoo-agent-check.py scan origin/main
```

يبيّن `twin` هل التغيير نفسه مطابق فعلًا في فرع ثانٍ، ويعرض `scan` المشكلات
الموجودة من قبل. تُسجَّل في الخطة مرة واحدة الفروع المستهدفة، وهل يُسمح للوكيل برفع الفروع وفتح طلبات
الدمج بعد نجاح الفحص. [تفاصيل التسليم](skills/harness-execution/delivery.md)

## فحص الجاهزية وتقرير التنظيف وخرائط الشاشات

```bash
python3 scripts/odoo-agent-health.py check
python3 scripts/odoo-agent-health.py templates --base origin/UAT
python3 scripts/odoo-agent-health.py leftovers
```

يبيّن `check` هل يمكن بدء العمل على هذا الجهاز: الإعدادات وOdoo وPostgreSQL ومساحة القرص
والمنافذ، وهل توجد نسخة أحدث من الحزمة، وهل قاعدة القالب أقدم من فرعك. ويجد `templates`
القاعدة المحلية الأنسب لفرع معيّن. ويعرض `leftovers` سجلات المهام القديمة وقواعد البيانات
ونسخ العمل مع سبب كون كل منها آمن الحذف أو لا. لا يغيّر أي منها شيئًا، والقرار لك.
[التفاصيل](skills/elmojtaba-harness/upkeep.md)

يمكن أن تحمل كل وحدة صفحة واحدة `doc/screen_map.md` تشرح طريق الوصول إلى شاشاتها وكيفية
اختبارها وما يتعطل عادة. يقرؤها الوكيل أولًا، ويضيف إليها ما تعلّمه من المهمة.
[الدروس وخرائط الشاشات](skills/elmojtaba-harness/lessons.md)

## دليل المستخدم مع كل طلب دمج

قبل تسجيل دليل النجاح يكتب الوكيل دليلًا للمستخدم النهائي من قالب ثابت (صفحة
بيضاء ونص أسود وخطوط IBM Plex وتسميات ثنائية اللغة داخل إطارات)، ثم يطبعه ملف PDF
بحجم A4 يُحفظ في Git مع الوحدة. بعد فتح كل طلب دمج يُنشر نص الدليل نفسه في تعليق
على الطلب، وعلى المهمة في GitHub إن وُجدت، مع رابط إلى ملف PDF عند الـ commit
المحدد:

```bash
python3 scripts/odoo-agent-guide.py new 7 evidence/issue-7-guide.html
python3 scripts/odoo-agent-guide.py render 7 evidence/issue-7-guide.html your_module/doc/guides/issue-7-guide.pdf
python3 scripts/odoo-agent-guide.py comment 7 evidence/issue-7-guide.html your_module/doc/guides/issue-7-guide.pdf evidence/issue-7-guide-comment.md
python3 scripts/odoo-agent-guide.py post evidence/issue-7-guide-comment.md --pr 42
```

تستخدم الطباعة Playwright الخاص بالمشروع وتحتاج اتصالًا بخطوط Google. النشر يحتاج
`gh` مفوضًا وموافقة المستخدم. دليل مهمة الوضع السريع يذكر أن التغيير لم يُختبر.
[تفاصيل الخطوة](skills/harness-execution/user-guide.md)

[دليل الإعداد الكامل](SETUP.md) · [نتائج التحقق وحدوده](VERIFICATION.md) · [ترخيص MIT](LICENSE)
