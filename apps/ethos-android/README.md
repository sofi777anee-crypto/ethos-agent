# Ethos Android

هذا هو **تطبيق الجوال الرسمي الذي نعدّله حالياً** داخل مشروع Ethos. وهو مبني من APK Manus الأصلي مع الحفاظ على واجهة Flutter الأصلية، وليس تطبيق Ethos Mobile المستقل.

## الحالة الحالية

- الحزمة: `com.ethos.previewx`
- الإصدار: `26.17.3`
- الواجهة: واجهة Manus/Flutter الأصلية مستعادة
- التثبيت: بجانب تطبيق Manus الأصلي
- الحالة: **Original UI Base**؛ تكامل تسجيل الدخول الخاص بـEthos وربط Ethos داخل Flutter ما زال مرحلة لاحقة

## طبقة الربط الحالية

أضيفت وحدة مصدرية مستقلة في [`bridge/`](bridge/README.md). هذه الوحدة لا تستبدل الواجهة الأصلية ولا تنشئ تطبيق سطح مكتب؛ إنها طبقة Android للنقل والمصادقة والجلسات وWebSocket، تمهيدا لإدماجها مع واجهة Flutter الأصلية.

## تحميل APK

الملف الكامل موجود الآن داخل هذا المسار باستخدام **Git LFS**:

- [ملف APK الكامل داخل المستودع](Ethos_26.17.3_original-ui_base.apks)
- [تحميل من GitHub Release](https://github.com/sofi777anee-crypto/ethos-agent/releases/download/v26.17.3-ethos-original-ui-base/Ethos_26.17.3_original-ui_base.apks)
- [صفحة الإصدار](https://github.com/sofi777anee-crypto/ethos-agent/releases/tag/v26.17.3-ethos-original-ui-base)

عند استنساخ المستودع، يجب تفعيل Git LFS حتى يتم تنزيل الملف الكامل بدلاً من ملف المؤشر الصغير:

```bash
git lfs install
git lfs pull
```

SHA-256:

```text
d508bc42c1d65477ef052747f69bc7b5f2b3ad28ddbf99fb1790480540057bb9
```

## التثبيت

الملف بصيغة `.apks` ويحتاج SAI أو مثبت Split APK يدعم المجموعة كاملة. يجب تثبيت `base.apk` مع split الخاص بـ`arm64-v8a` وsplit الكثافة معاً.

لا تحذف Manus الأصلي؛ هذه حزمة مختلفة للتثبيت الجانبي. لا يمكن تثبيت Ethos فوق نسخة Ethos موقعة بمفتاح مختلف دون إزالة النسخة القديمة.

## الخطة التالية

1. استبدال مصادقة Manus بمصادقة Ethos متعددة المستخدمين.
2. جعل عنوان Proxy قابلاً للضبط وثابتاً.
3. إكمال تحويل جلسات Ethos والأحداث وخطوات الأدوات إلى عقود الواجهة الأصلية.
4. إدماج `bridge/` مع MethodChannel/مصدر Flutter الأصلي عند توفره.
5. إصدار نسخة Ethos النهائية بعد اختبار دورة محادثة كاملة.
