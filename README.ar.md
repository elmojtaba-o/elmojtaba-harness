# Elmojtaba Harness — نسخة أودو

أدوات ومهارات لإدارة مهام برمجة Odoo محليًا: تخطيط المهمة، وإنشاء نسخة عمل
وقاعدة اختبار منفصلتين، وتنفيذ التغيير، ثم تسجيل دليل نجاح وتسليمه للمراجعة.
لا تدمج طلبات الدمج تلقائيًا.

[النسخة العامة](https://github.com/elmojtaba-o/elmojtaba-harness/tree/general-purpose) · [English](README.md)

## سير العمل

![سير العمل: التعريف، التجهيز، التنفيذ، المراجعة](docs/workflow.ar.svg)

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
scripts/odoo-agent-up.sh 7 example-fix --odoo-version 17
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

الفيديو وملف البيانات المصاحب له مرتبطان بالتعديل المختبر. تشغيل `up` للمهمة
نفسها يستأنف نسخة العمل ويعيد إنشاء قاعدة الاختبار. المثال المرفق يختبر الدخول
فقط؛ أضف اختبارات للسلوك المطلوب في مشروعك.

[دليل الإعداد الكامل](SETUP.md) · [نتائج التحقق وحدوده](VERIFICATION.md) · [ترخيص MIT](LICENSE)
