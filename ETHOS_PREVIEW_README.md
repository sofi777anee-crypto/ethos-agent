# Ethos 26.17.3 — نسخة معاينة

هذه النسخة مبنية من مجموعة Split APK الأصلية مع:

- تغيير الاسم الظاهر من `Manus` إلى `Ethos` في موارد Android وبعض نصوص Flutter ذات الطول نفسه.
- إعادة توقيع جميع ملفات split بمفتاح تجريبي جديد.
- التحقق من توقيع `base.apk` و`split_config.arm64_v8a.apk` و`split_config.xxhdpi.apk`.

## حدود النسخة

هذه **ليست بعد نسخة مرتبطة بProxy داخل Flutter**. عنوان `api.manus.im` بقي كما هو لأن عنوان Sandbox المؤقت أطول من مساحة سلسلة AOT، وإدخاله مباشرة سيكسر التطبيق. لذلك لا يجب اعتبار هذه النسخة عميلة Ethos مكتملة أو متصلة بالProxy.

Proxy مؤقت للاختبار اليدوي:

```text
https://8787-i60p1do9rifle9084e8wm-c1b05718.us1.manus.computer
```

يعمل الرابط فقط ما دامت جلسة Sandbox والخدمات المؤقتة نشطة، ولا يكفي وحده لربط Flutter قبل تعديل نقطة الاتصال بطريقة صحيحة.

## التثبيت

الملف هو `APKS` ويحتاج SAI أو مثبت Split APK يدعم المجموعة كاملة. لا تحذف ملفات `split_config`.

هذه نسخة معاينة موقعة بمفتاح Ethos جديد؛ لا يمكن تثبيتها فوق نسخة Manus الموقعة بشهادة مختلفة دون إزالة النسخة الأصلية أولاً، وقد يؤدي ذلك إلى فقدان بيانات التطبيق المحلية.


## المسار الرسمي للتطبيق

- [Ethos Android — التطبيق الرسمي الجاري تعديله](apps/ethos-android/README.md)
- [Ethos Original UI Base — GitHub Release](https://github.com/sofi777anee-crypto/hermes-agent/releases/tag/v26.17.3-ethos-original-ui-base)
