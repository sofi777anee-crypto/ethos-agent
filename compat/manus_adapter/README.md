# Ethos Manus Adapter

هذه حزمة معزولة أمام Hermes لخدمة **العميل Manus الأصلي فقط**. لا تنشئ واجهة Android جديدة ولا تعدل `apps/desktop` أو أي تطبيق جوال.

## الوضع الحالي

الإصدار الأول هو transport proxy:

- يمرر HTTP/JSON إلى `ETHOS_HERMES_URL`.
- يمرر `text/event-stream` دون تعديل.
- يمرر WebSocket ثنائي الاتجاه عند توفر اعتماد `websockets`.
- يدعم aliases مرشحة اختيارية من runs/tasks وresponses/chat/models والجلسات والرفع/التنزيل إلى مسارات Hermes المكافئة.
- يحول `X-Manus-Session-Id` و`X-Manus-Session-Key` إلى رؤوس Hermes عند تفعيل aliases.
- يضيف مصادقة Ethos اختيارية ويفصلها عن `ETHOS_HERMES_TOKEN`.
- تم تحليل Split APK الكامل للإصدار 26.17.3؛ المضيف المرصود هو `https://api.manus.im`.
- تم تسجيل المسارات المرصودة في `observed_routes.py`، لكنها تمرّ شفافة ولا تُعاد كتابتها حتى يثبت عقد Hermes المقابل.
- كشف تحليل Flutter AOT (Dart 3.12.2) مؤشرات schema للرفع والجلسات، منها `uploadUrl` و`cdnUrl` و`uploadId` و`segmentEndpoints` و`displayFilename`.
- أضيفت `contracts.py` كطبقة تطبيع صارمة لهذه الحقول، مع رفض payload غير المكتمل؛ وهي غير موصولة بالتمرير العام بعد، منعاً لتحويل Hermes إلى schema تخميني.
- أضيف جسر رفع اختياري في `upload_adapter.py` لدورة `getPresignedUploadUrl` ثم `PUT` ثم `uploadComplete`. لتفعيله للاختبار فقط استخدم `ETHOS_ENABLE_CONTRACT_ADAPTERS=1`; الوضع الافتراضي معطل.
- عند التفعيل، يرسل الجسر المحتوى إلى Hermes عبر `POST /v1/artifacts/upload` باستخدام `X-Artifact-Filename` و`Content-Type`، لذلك يجب أن تكون ميزة Artifacts مفعلة في Hermes.
- عند التفعيل أيضاً تُحوّل `getSessionV2` إلى `/api/sessions/{id}/messages`، و`getSessionFilesV2` إلى قائمة ملفات Hermes، و`deleteSession` إلى `DELETE /api/sessions/{id}`. حاوية `segmentEndpoints` تحفظ الحدث المطبع تحت مفتاح `event`؛ الأنواع غير المؤكدة تبقى `unknown` مع بياناتها الخام.
- بعد تحليل AOT، تُحوّل رسائل Hermes ذات الدور `assistant` إلى `FrontendEvent.chatDelta` بالحقول المؤكدة `id`, `seq`, `finished`, و`delta`. الأنواع الأخرى تحفظ كـ`unknown` مع `rawData` بدلاً من اختلاق مخطط لها.
- جسر الطرفية يوفّر `POST /api/terminals/ticket` و`/api/terminals/ws` عند ضبط `ETHOS_TERMINAL_UPSTREAM_WS`، ويستخدم ticket سداسي 48 خانة، صالحاً لمرة واحدة ولمدة 60 ثانية، مع تمرير text/binary ثنائي الاتجاه. الجسر لا يفعّل نفسه بدون عنوان upstream صريح.
- لا يدّعي المحول تطابق مخططات الطلب/الاستجابة قبل وجود trace مصرح به.

## التشغيل

```bash
ETHOS_HERMES_URL=http://127.0.0.1:8765 \
ETHOS_ENABLE_CANDIDATE_MAPPINGS=1 \
ETHOS_ACCESS_TOKEN='change-me' \
ETHOS_HERMES_TOKEN='hermes-token' \
python -m compat.manus_adapter.server --host 127.0.0.1 --port 8787
```

الفحص:

```bash
curl http://127.0.0.1:8787/__ethos/health
```

## اختبارات التكامل المحلية

تختبر هذه الدورة HTTP JSON وSSE عبر خادم Hermes وهمي، بدون الحاجة إلى APK:

```bash
python -m compat.manus_adapter.test_integration
```

تظل mappings معطلة افتراضياً لأنها مرشحة وليست عقد Manus مؤكدة. لا تُفعّلها أمام APK الحقيقي قبل مقارنة المسارات مع trace مصرح به. الاختبار يغطي دورة JSON، runs/tasks، session headers، artifacts وSSE، إضافة إلى حدود المصادقة واستجابة upstream غير المتاح.

عند التعرض خارج loopback يجب ضبط `ETHOS_ACCESS_TOKEN`. لا تستخدم upstream HTTP غير محلي إلا مع `ETHOS_ALLOW_INSECURE_UPSTREAM=1` في بيئة اختبار.

## المسارات المرصودة من APK

تشمل المسارات المؤكدة: `getSessionV2` و`getSessionFilesV2` و`getPresignedUploadUrl` و`uploadComplete` و`deleteSession`، ومسارات سطح المكتب، و`/api/terminals/ws`، و`/api/terminals/ticket`، و`/api/sessions/`.

## الخطوة التالية

نضيف mappings منفصلة في هذه الحزمة فقط لـ:

- جلسات Manus.
- بدء المهام وحالتها.
- SSE/WS وأحداث الأدوات والموافقات.
- الملفات ورفع/تنزيل artifacts.
- المصادقة والجلسات الخاصة بـ Ethos.

لا تُضاف هذه mappings بالتخمين؛ كل mapping يجب أن يملك trace/contract test.
