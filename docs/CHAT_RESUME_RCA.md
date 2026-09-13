# Chat Resume Investigation (2026-09-13)

## الحالة

**لم تُحل المشكلة نهائيًا.** يجب عدم اعتبار استعادة المحادثات القديمة عاملة حتى ينجح اختبار فتح جلسة قديمة ويظهر نص رسائلها فعليًا داخل Bubble Chat.

## العَرَض

تظهر جلسات سابقة داخل قسم **Tasks**، لكن عند فتحها في Bubble Chat تظهر شاشة محادثة فارغة. كان السلوك السابق أسوأ؛ فعند فشل `session.resume` كان الكود ينشئ جلسة جديدة بصمت، مما جعل المستخدم يرى محادثة جديدة فارغة بدل ظهور الخطأ الحقيقي.

## ما تم إثباته

1. قسم Tasks يقرأ جلسات من endpoint الإدارة `/api/sessions`، وتظهر جلسات مثل `20260913_042439_772ed1` مع `message_count` و`preview`.
2. استدعاء Gateway التالي يفشل لهذه الجلسات:

   ```json
   {
     "method": "session.resume",
     "params": {
       "session_id": "20260913_042439_772ed1",
       "profile": "default",
       "defer_history": false
     }
   }
   ```

   والخطأ المعاد هو:

   ```text
   session not found
   ```

3. endpoint الرسائل REST `/api/sessions/{id}/messages` يعيد أيضًا `404 Session not found` عند استخدام المعرّف الظاهر في القائمة. هذا يشير إلى اختلاف في مخزن قاعدة البيانات أو profile/ownership بين مسار القائمة ومسار Gateway/الإدارة، وليس إلى مشكلة عرض CSS فقط.
4. Gateway يعيد رسائل العرض في الحقل `text`، وليس بالضرورة `content`. تمت مراجعة `_history_to_messages` في `tui_gateway/session_history.py` للتأكد من ذلك.

## التعديلات الحالية

في `web/src/pages/BubbleChatPage.tsx`:

- إضافة دعم `?resume=<session-id>` لاستئناف جلسة محددة.
- تمرير `profile` (`scopedProfile || "default"`) إلى `session.resume`.
- استخدام الاستئناف الكامل للمحادثات العادية بدل `lazy: true`.
- قراءة `text` و`content` وصيغ المحتوى متعددة الأجزاء عبر `sessionMessageText`.
- إضافة REST fallback عبر `api.getSessionMessages` عند رجوع سجل فارغ.
- منع إنشاء جلسة جديدة بصمت عند فشل استئناف جلسة قديمة؛ يظهر الخطأ الحقيقي للمستخدم بدل شاشة فارغة مضللة.
- استمرار دعم `?new=1` لبدء جلسة جديدة.
- حفظ حالة التشغيل في `localStorage` حتى لا يدور مؤشر Tasks إلا أثناء تنفيذ الوكيل.

في `web/src/index.css`:

- تغيير مؤشر Tasks إلى `.manus-task-status`.
- إضافة `.is-running` بحيث لا يعمل الدوران إلا للمهمة الجارية.

## ما لم يتم حله

لم يتم توحيد مصدر قاعدة البيانات بين:

- `GET /api/sessions` الذي يغذي القائمة.
- `GET /api/sessions/{id}` و`/messages`.
- Gateway `session.resume`.

يجب عند المتابعة فحص `_open_session_db_for_profile` و`_profile_session_db` و`_cron_profile_home` وبيئة عملية dashboard، ثم طباعة مسار ملف `state.db` (دون أي أسرار) لكل مسار ومقارنتها. كما يجب فحص `profile_name`/ملكية الصفوف القديمة، لأن `SessionDB.resolve_session_id` لا يجد المعرّف إلا داخل قاعدة البيانات التي فُتحت له.

## خطوات المتابعة الموصى بها

1. إيقاف لوحة Hermes قبل أي تغيير على قاعدة البيانات.
2. تسجيل المسارات الفعلية التالية لكل مسار:
   - `get_sessions`.
   - `get_session_messages`.
   - `session.resume`.
3. مقارنة `state.db` و`profile_home` و`profile_name`.
4. التأكد من أن جلسات `web-bubbles` القديمة قابلة للتوجيه إلى نفس مخزن Gateway.
5. إصلاح routing/ownership في الخلفية، لا نسخ الجلسات أو حذفها عشوائيًا.
6. تشغيل اختبار حي: إنشاء رسالة، إعادة تحميل الصفحة، فتح رابط `?resume=<id>`, والتحقق من ظهور نص المستخدم والرد.
7. بعد نجاح الاختبار فقط، إعادة رسالة الخطأ الودية بدل التفاصيل التقنية، وإزالة أي fallback غير ضروري.

## ملاحظة مهمة

لا تُحذف قواعد `state.db` ولا تُجرى migration أو backfill عشوائيًا قبل أخذ نسخة احتياطية؛ الجلسات القديمة هي البيانات المطلوب الحفاظ عليها.
