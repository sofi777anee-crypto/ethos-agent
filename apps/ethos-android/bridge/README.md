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

## البناء

يتطلب البناء Android SDK 35 وGradle 8.9. تم إنشاء Gradle Wrapper ويمكن إعادة البناء من هذا المجلد:

```bash
./gradlew clean :app:assembleDebug
```

ينتج الملف هنا:

```text
app/build/outputs/apk/debug/app-debug.apk
```

آخر بناء Debug ناجح تم على بيئة التطوير الحالية. ظهر تحذير غير مانع متعلق بعدم strip لمكتبة `libandroidx.graphics.path.so`، وقام Gradle بتضمينها كما هي.
