# Ethos Android

## مسار التطوير المعتمد

واجهة التطبيق الجديدة تُطوّر باستخدام **Flutter/Dart** في [`flutter_app/`](flutter_app/README.md). هذا مشروع مصدر مستقل، وليس واجهة APK Manus المعاد تغليفها. رُبط OAuth/PKCE، والجلسات والمحادثة ورفع المرفقات الآمن. بُني APK إصدار Release لمعمارية ARM64 بحجم 20.8 MB، لكنه أظهر شاشة بيضاء في اختبار الهاتف؛ لذلك لا نعدّه جاهزاً للاستخدام. نسخة Debug ARM64 (نحو 77 MB، رمز الإصدار 4) هي النسخة الحالية لمتابعة اختبار التطوير.

## الجسر الأصلي والمرجع القديم

- [`bridge/`](bridge/README.md) يحتوي تطبيق Android أوليًا بـKotlin/Jetpack Compose ووحدة اتصال بها OAuth/PKCE، تخزين رموز Android Keystore، جلسات وWebSocket ورفع ملفات. مشروع Flutter يضم الوحدة ويستهلك قنوات Android للمصادقة والجلسات والمحادثة. لم يُعد استخدام رافع الملفات القديم ذي الوجهة الثابتة؛ رُبط بدلاً منه مسار مرفقات جديد يفرض المصادقة والتخزين الخاص وحدود الحجم والامتدادات.
- ملف [`Ethos_26.17.3_original-ui_base.apks`](Ethos_26.17.3_original-ui_base.apks) هو حزمة قديمة مبنية على APK بواجهة Manus. نحتفظ بها مؤقتًا كأرشيف/مرجع اختياري، ولا يعتمد عليها مشروع Flutter الجديد. لا تحتوي الحزمة على كامل الشيفرة المصدرية للواجهة الأصلية.

## الحزمة القديمة (أرشيف)

- [تنزيل الحزمة القديمة من GitHub Release](https://github.com/sofi777anee-crypto/ethos-agent/releases/download/v26.17.3-ethos-original-ui-base/Ethos_26.17.3_original-ui_base.apks)
- [صفحة الإصدار](https://github.com/sofi777anee-crypto/ethos-agent/releases/tag/v26.17.3-ethos-original-ui-base)
- SHA-256: `d508bc42c1d65477ef052747f69bc7b5f2b3ad28ddbf99fb1790480540057bb9`

صيغة `.apks` تتطلب SAI أو مثبت Split APK. الملف الكامل محفوظ في GitHub Release؛ مؤشر Git LFS في الفرع ليس الحزمة كاملة.
