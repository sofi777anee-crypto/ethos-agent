# Ethos Android Bridge

المجلد يحتوي على طبقة الاتصال `bridge/` وتطبيق Android متعدد الشاشات في `app/`. التطبيق ليس بديلا بسيطا عن APK الواجهة الأصلية؛ إنه إعادة بناء قابلة للصيانة لتجربة الهاتف، مع نظام تنقل وجلسات ومحادثة واستكشاف وإعدادات، بينما يبقى APK الأصلي مرجعا بصريا ولا يتم تعديله.

## ما توفره

- `PkceSession`: إنشاء `code_verifier` و`code_challenge` و`state` باستخدام `SecureRandom`.
- `EthosAuthClient`: بناء `/auth/mobile/authorize` وتبادل الكود وتجديد الرموز عبر:
  - `/auth/mobile/token`
  - `/auth/mobile/refresh`
- `AndroidTokenStore`: تخزين الرموز باستخدام Android Keystore عبر `EncryptedSharedPreferences`.
- `AndroidAuthStateStore`: تخزين verifier/state المؤقتين مشفرين حتى اكتمال OAuth callback.
- `EthosSessionClient`: قراءة جلسة Manus-shaped عبر `/api/chat/getSessionV2`.
- `EthosChatSocket`: اتصال Bearer WebSocket إلى `/api/chat/events`، وإنشاء جلسة عبر `session.create`، وإرسال `sendMessage`، واستقبال `assistantTyping` و`chatDelta` و`sessionNewMessage`.
- `app/AuthController`: إدارة دورة OAuth الحقيقية، من PKCE وفتح المتصفح إلى callback وتبادل الرموز.
- `app/MainActivity`: واجهة Compose متعددة الشاشات تشمل تسجيل الدخول، التنقل، الجلسات، المحادثة، الاستكشاف، والإعدادات.

## عقد الخادم المستخدم

```text
GET  /auth/mobile/authorize
POST /auth/mobile/token
POST /auth/mobile/refresh
GET  /api/chat/getSessionV2
WS   /api/chat/events
```

يجب أن يستدعي التطبيق `createSession()` للمحادثة الجديدة أو `resumeSession(sessionId)` للجلسة المحفوظة قبل أول `sendMessage()`، ثم يستخدم `sessionId` الذي يعيده Ethos. لا يتم قبول معرّفات جلسات عشوائية.

## حدود المرحلة

الواجهة الحالية هي أساس تصميم احترافي متعدد الشاشات، وليست النسخة النهائية المطابقة لكل تفاصيل Manus. ربط أزرار تسجيل الدخول والجلسات بالمحرك الحقيقي يأتي بعد تثبيت الـUI ومراجعة التدفق على جهاز Android.

## البناء

يتطلب البناء جهاز Android/Gradle مع SDK 35. لم تكن أدوات Android SDK متاحة في بيئة التطوير الحالية وقت إنشاء الوحدة؛ لذلك لم يُدّع نجاح APK build بعد. يمكن تشغيل فحص الصياغة والاختبارات عند توفير SDK/Gradle.
