# Ethos Android Bridge

هذه الوحدة ليست واجهة جديدة وليست بديلا عن APK الواجهة الأصلية الموجود في المجلد الأب. هي طبقة اتصال قابلة للإدماج لاحقا مع واجهة Manus/Flutter الأصلية عندما تتوفر ملفات المصدر أو نقطة Flutter MethodChannel المناسبة.

## ما توفره

- `PkceSession`: إنشاء `code_verifier` و`code_challenge` و`state` باستخدام `SecureRandom`.
- `EthosAuthClient`: بناء `/auth/mobile/authorize` وتبادل الكود وتجديد الرموز عبر:
  - `/auth/mobile/token`
  - `/auth/mobile/refresh`
- `AndroidTokenStore`: تخزين الرموز باستخدام Android Keystore عبر `EncryptedSharedPreferences`.
- `EthosSessionClient`: قراءة جلسة Manus-shaped عبر `/api/chat/getSessionV2`.
- `EthosChatSocket`: اتصال Bearer WebSocket إلى `/api/chat/events`، وإنشاء جلسة عبر `session.create`، وإرسال `sendMessage`، واستقبال `assistantTyping` و`chatDelta` و`sessionNewMessage`.

## عقد الخادم المستخدم

```text
GET  /auth/mobile/authorize
POST /auth/mobile/token
POST /auth/mobile/refresh
GET  /api/chat/getSessionV2
WS   /api/chat/events
```

يجب أن يستدعي التطبيق `createSession()` قبل أول `sendMessage()`، ثم يستخدم `sessionId` الذي يعيده Ethos. لا يتم قبول معرّفات جلسات عشوائية.

## حدود المرحلة

لا تحتوي الوحدة على Activity أو Compose/Flutter UI ولا تعدّل ملف APK الأصلي. هذا مقصود: طبقة النقل والأمان تُختبر منفصلة، ثم تُوصل بشاشة تسجيل الدخول وقائمة الجلسات وصفحة المحادثة في مرحلة واجهة لاحقة.

## البناء

يتطلب البناء جهاز Android/Gradle مع SDK 35. لم تكن أدوات Android SDK متاحة في بيئة التطوير الحالية وقت إنشاء الوحدة؛ لذلك لم يُدّع نجاح APK build بعد. يمكن تشغيل فحص الصياغة والاختبارات عند توفير SDK/Gradle.
