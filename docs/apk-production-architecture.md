# التصميم الإنتاجي لمنصة بناء APK في Hermes

## القرار المعماري

لا ينبغي لخادم Hermes Web أن يثبت Android SDK أو يشغّل Gradle أو يحتفظ بمفاتيح التوقيع. الحل الدائم هو فصل هذه المسؤوليات في منصة بناء مستقلة:

```text
المحادثة في Hermes Web
        |
        | نية APK + project_id
        v
Build Dispatcher / Queue
        |
        v
APK Build Worker Pool
        |
        +--> Debug APK
        +--> Release APK بعد موافقة صريحة
        +--> سجلات البناء وSHA-256
        v
Artifact Storage
        |
        v
رابط تنزيل مؤقت داخل المحادثة

Android Emulator Pool (اختياري)
        |
        v
preview.png
```

بهذا يبقى Hermes Web سريعًا وعديم الحالة نسبيًا، بينما تصبح عمليات Android الثقيلة قابلة لإعادة المحاولة والمراقبة والتوسع.

## البنية الموصى بها للإصدار الأول

يُشغّل النظام على مضيف دائم واحد على الأقل باستخدام Docker Compose في البداية، مع إمكانية نقل العمال لاحقًا إلى Kubernetes أو Nomad دون تغيير عقد المحادثة.

| الخدمة | المسؤولية | التخزين |
|---|---|---|
| `hermes-web` | المحادثة، فهم النية، إنشاء المشروع، عرض الحالة | قاعدة بيانات Hermes الحالية |
| `apk-dispatcher` | إنشاء Job، idempotency، الانتظار، retry | Postgres أو SQLite مخصص للـ Jobs |
| `apk-worker` | Gradle وAndroid SDK وبناء APK | workspace مؤقت + Gradle cache |
| `artifact-store` | حفظ APK والصور والسجلات مع TTL | S3/MinIO أو volume مشفر |
| `apk-emulator` | تثبيت APK والتقاط المعاينة | جهاز/حاوية Emulator منفصلة |
| `metrics/logs` | حالة العمال، زمن البناء، الأخطاء | Prometheus/Loki أو سجلات المضيف |

في أول نشر يمكن دمج `apk-dispatcher` داخل Hermes Web، لكن يجب أن يتواصل مع Queue/Worker بدل إنشاء `threading.Thread` محلي. أما `apk-worker` فيظل حاوية مستقلة.

تم تنفيذ أول طبقة انتقالية في Hermes عبر `hermes_cli/apk_job_queue.py`. تحفظ هذه الطبقة Jobs في SQLite داخل `HERMES_HOME`، وتوفر idempotency وlease وattempts وrecovery للحالات المنتهية. التنفيذ المحلي الحالي يكتب Job دائمًا قبل تشغيل thread التوافقي؛ وستستبدل المرحلة التالية هذا التنفيذ بــ Worker API خارجي دون تغيير عقد Job أو واجهة المحادثة.

أضيفت الآن خدمة مستقلة في `apk_worker/service.py` وصورتها `docker/apk-worker.Dockerfile`. الخدمة تحفظ Jobs في SQLite خاص بها، توفر `GET /healthz` و`POST /v1/jobs` و`GET /v1/jobs/{job_id}`، وتقوم ببناء Debug APK من workspace mounted تحت `APK_WORKSPACE_ROOT`. كما تنقل artifacts إلى `APK_ARTIFACT_ROOT`، وتصدر روابط HMAC مؤقتة عند ضبط `APK_ARTIFACT_SIGNING_SECRET`. يدعم Worker الآن Release jobs بشرط وجود `approval_id` وKeystore المالك داخل `APK_SIGNING_KEY_DIR`، ولا يعيد كلمات المرور أو بيانات المالك في API status.

## دورة Job الصحيحة

1. يكتشف Hermes أن طلب المستخدم تطبيق Android.
2. ينشئ `project_id` و`job_id` مع idempotency key مشتق من المشروع والنسخة.
3. تُحفظ الحالة `queued` في قاعدة البيانات.
4. يلتقط Worker الـ Job ويحوّل حالته إلى `running` مع lease ووقت انتهاء.
5. ينسخ Worker مصدر المشروع إلى workspace مؤقت مملوك للمستخدم داخل الحاوية.
6. يشغّل `assembleDebug` أو `assembleRelease`.
7. يتحقق من APK كملف ZIP صالح، الحجم الأقصى، package name، ونتيجة `apksigner verify` عند Release.
8. يرفع artifact إلى التخزين مع SHA-256 ومدة انتهاء.
9. يكتب events محدودة الحجم ويحوّل الحالة إلى `ready` أو `failed`.
10. تعيد واجهة المحادثة polling أو SSE للحالة، ثم تعرض المعاينة والرابط المؤقت.

يجب أن تكون كل خطوة قابلة لإعادة المحاولة دون إنشاء artifact مضاعف. يستخدم كل Job `job_id` فريدًا، ويُحذف lease المنتهي أو يعاد التقاطه من Worker آخر.

## حدود العزل

حاوية البناء يجب أن تعمل كمستخدم غير root، مع:

```text
--cap-drop=ALL
--security-opt=no-new-privileges
--network=none بعد اكتمال cache
--read-only للنظام الأساسي
--tmpfs /tmp بحجم محدود
--memory و--cpus limits
workspace volume منفصل لكل Job
```

لا تُركّب Docker socket داخل Worker. لا يستخدم Worker `--privileged` للبناء. صلاحية `privileged` أو `/dev/kvm` تخص Emulator Pool فقط، ويجب فصلها عن حاوية البناء.

تُثبت إصدارات JDK وGradle وAndroid API وBuild Tools في image digest أو Dockerfile مراجَع. تُفحص الصورة في CI عبر Trivy أو أداة مماثلة، ويُنشأ SBOM قبل النشر.

## التوقيع والإصدارات

Debug APK لا يحتاج Keystore خاصًا ويمكن بناؤه تلقائيًا.

Release APK لا يُوقّع داخل Hermes Web. يُرسل Job توقيع منفصل إلى Worker موثوق بعد تأكيد المستخدم. لكل مالك Keystore مستقل، ولا توجد Keystore مشتركة بين المستأجرين.

الأسرار يجب أن تأتي من Secret Manager أو mount للقراءة فقط، وليس من `project.json` أو Git أو image layer. لا تُطبع كلمات المرور في logs. يجب أن تكون عملية Release قصيرة العمر، وأن يُمسح workspace والبيئة بعد انتهاء التوقيع.

عقد التوقيع المقترح:

```json
{
  "job_id": "...",
  "project_id": "...",
  "owner_id": "...",
  "variant": "release",
  "version_name": "1.0.0",
  "approval_id": "..."
}
```

لا يكفي أن يرسل العميل `confirm: true` وحدها في نظام إنتاجي. يجب أن يصدر الخادم `approval_id` مرتبطًا بالمستخدم والمشروع والنسخة، صالحًا مرة واحدة ولفترة قصيرة.

## التخزين والتنزيل

لا يُفضّل تقديم ملفات APK من filesystem خادم Hermes مباشرة عند التوسع. يخزّن Worker artifact في S3/MinIO بمفتاح غير قابل للتخمين:

```text
artifacts/{owner_hash}/{project_id}/{job_id}/app-release.apk
```

يعيد Hermes رابطًا موقّتًا signed URL مع TTL قصير، ويعرض SHA-256 في البطاقة. تُحذف artifacts تلقائيًا بعد TTL، مع سياسة احتفاظ أطول فقط إذا طلب المستخدم ذلك صراحة.

## المعاينة

المعاينة ليست شرطًا لنجاح البناء. لذلك:

- ينجح Debug/Release حتى لو لم يوجد Emulator.
- يضع النظام `preview_status=unavailable` بدل فشل Job كامل.
- يرسل APK الجاهز إلى Emulator Pool منفصل.
- يستخدم Emulator snapshot مسبقًا، لا يبدأ image جديدة لكل طلب.
- يحدد زمنًا أقصى للتثبيت والتشغيل والتقاط الشاشة.

بيئة Emulator وحدها يمكن أن تحتاج KVM أو صلاحيات أعلى؛ لا يجوز منح هذه الصلاحيات لWorker البناء.

## ما يجب تغييره في الكود الحالي

الكود الحالي في `hermes_cli/web_routers/apk_projects.py` مناسب كنموذج أولي، لكنه يستخدم `threading.Thread` وfilesystem محليًا. في النسخة الإنتاجية يجب استبدال ذلك بالتالي:

1. استخراج Job repository مستقل بدل `project.json` فقط.
2. استبدال `_jobs` و`threading.Thread` بطابور دائم وWorker lease.
3. جعل `apk_projects.py` يرسل Job إلى Dispatcher بدل تشغيل Gradle محليًا.
4. نقل `_build_worker` و`_release_worker` إلى خدمة `apk-worker`.
5. إبقاء API المحادثة كما هو تقريبًا حتى لا تتغير تجربة المستخدم.
6. تحويل download إلى artifact service أو signed URL.
7. إضافة `approval_id` أحادي الاستخدام قبل Release.
8. إضافة تنظيف للـ workspaces وartifacts المنتهية.

## خطة التنفيذ المرحلية

### المرحلة A — Worker image

- اعتماد `docker/apk-builder.Dockerfile` كصورة أساس.
- إضافة healthcheck لـ Java وGradle وSDK و`apksigner` و`zipalign`.
- إضافة اختبار smoke يبني مشروع Compose starter داخل CI.
- تثبيت image digest بدل الاعتماد على tag متحرك في الإنتاج.

### المرحلة B — Dispatcher وQueue

- إضافة Job schema وحالات `queued`, `running`, `signing`, `ready`, `failed`, `expired`.
- إضافة retry محدود مع exponential backoff.
- إضافة lease وheartbeat.
- إضافة idempotency وعدم تشغيل نفس Job مرتين.

### المرحلة C — Worker service

- API داخلي أو consumer من Queue.
- workspace مؤقت لكل Job.
- limits للع CPU والذاكرة والوقت.
- حفظ logs bounded مع إزالة الأسرار.
- رفع artifact والتحقق منه قبل إعلان النجاح.

### المرحلة D — Release وEmulator

- approval token أحادي الاستخدام.
- Secret Manager أو keystore mount للقراءة فقط.
- Emulator Pool منفصل.
- signed URLs وTTL cleanup.

### المرحلة E — التشغيل والمراقبة

- metrics: queue depth، build duration، success rate، retry count، artifact size.
- structured logs مع `job_id`, `project_id`, `owner_hash` فقط.
- تنبيه إذا توقف Worker أو امتلأ التخزين.
- CI يبني الصورة ويفحصها ويجري smoke build قبل النشر.

## معيار قبول الإنتاج

لا نعتبر المنصة جاهزة قبل نجاح الاختبارات التالية:

1. تشغيل Job Debug حقيقي داخل Docker وإنتاج APK.
2. إعادة تشغيل Worker أثناء Job واستعادة Job بعد انتهاء lease.
3. منع مستخدم من تنزيل artifact يخص مالكًا آخر.
4. انتهاء رابط التنزيل بعد TTL.
5. رفض Release بلا approval_id صالح.
6. عدم ظهور Keystore أو كلمات المرور في logs أو metadata.
7. فشل Emulator لا يفشل بناء APK.
8. حذف workspace بعد النجاح والفشل والانتهاء.
9. بناء الصورة من CI على نسخة نظيفة دون اعتماد على حالة المضيف.
10. عدم لمس تطبيقات الهاتف أو سطح المكتب في هذا المسار.

## القرار العملي

للمشروع الحالي، أفضل تنفيذ هو **APK Worker مستقل على Docker Compose مع Queue وvolume/artifact storage في الإصدار الأول**. لا ننقل Hermes Web نفسه إلى Docker SDK، ولا نربط Docker socket بخادم المحادثة، ولا نبدأ بتوقيع Release قبل اكتمال lease وartifact storage وapproval token.
