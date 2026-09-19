# Web smoke test findings

- The web dashboard was built and started on port 9120.
- Login succeeded with the temporary local test account.
- Message 1: `اهلاا`
- Final visible response: `أهلًا — كيف أستطيع مساعدتك؟`
- The UI showed one execution-stage record and one final assistant response; no duplicate assistant response was visible.
- Screenshot: `/home/ubuntu/screenshots/9120-ih0wjiiskuyu2y7_2026-09-19_07-53-11_6899.webp`

The test is continuing with six additional messages.

- Message 2: `كيفك؟`
- Final visible response: `أنا بخير، شكرًا. كيف أقدر أساعدك اليوم؟`
- The first and second turns each show one execution-stage record and one final assistant response; no duplicate response was visible.
- Screenshot: `/home/ubuntu/screenshots/9120-ih0wjiiskuyu2y7_2026-09-19_07-53-27_2516.webp`

- Message 3: `من أنت؟`
- Final visible response identifies the agent as Ethos AI on Hermes Agent and lists relevant capabilities.
- The turn has one execution-stage record and one final assistant response; no duplicated response was visible.
- Final screenshot: `/home/ubuntu/screenshots/9120-ih0wjiiskuyu2y7_2026-09-19_07-53-50_9998.webp`

- Message 4: `ما الذي تستطيع مساعدتي فيه؟`
- Final response lists capabilities directly, without replaying the previous identity or wellbeing answer.
- One execution-stage record and one final assistant response were visible; no duplicate response appeared.
- Final screenshot: `/home/ubuntu/screenshots/9120-ih0wjiiskuyu2y7_2026-09-19_07-54-12_3492.webp`

- Message 5: `ما عاصمة الجزائر؟`
- Final visible response correctly answers: `عاصمة الجزائر هي مدينة الجزائر (الجزائر العاصمة).`
- One execution-stage record and one final assistant response were visible; no duplicate response appeared.
- Final screenshot: `/home/ubuntu/screenshots/9120-ih0wjiiskuyu2y7_2026-09-19_07-54-28_1926.webp`

- Message 6: `احسب 17 ضرب 6.`
- Final visible response: `102`, which is correct.
- One execution-stage record and one final assistant response were visible; no duplicate response appeared.
- Final screenshot: `/home/ubuntu/screenshots/9120-ih0wjiiskuyu2y7_2026-09-19_07-54-51_9363.webp`

- Message 7: `ما آخر سؤال طرحته عليك؟`
- Final visible response correctly identifies the previous question as `احسب 17 ضرب 6.`
- One execution-stage record and one final assistant response were visible; no duplicate response appeared.
- Final screenshot: `/home/ubuntu/screenshots/9120-ih0wjiiskuyu2y7_2026-09-19_07-55-09_2182.webp`

## Overall result

All seven sequential messages completed successfully. Each turn displayed one execution-stage record followed by one final assistant response. No repeated assistant rows or replayed prior answers were observed in the browser UI.

## Deep website-builder investigation

A live Chrome test submitted an Arabic cafe-site request. The project eventually reached `Preview ready`, but its metadata reported `agent_summary: تم تطبيق التعديل محليًا بسبب انقطاع مؤقت في خدمة التوليد.` and `routing_engine: hermes`. The project name became the hard-coded fallback `موقع نواة - منصة إدارة المشاريع`, and the generated preview contained only a generic starter page rather than the requested cafe brief. This confirms that a successful build can still represent a semantic generation failure.

The backend fallback is hard-coded in `hermes_cli/web_routers/website_projects.py` inside `_generate_site_files`: connection/timeout-related exceptions return `name: موقع نواة - منصة إدارة المشاريع` and fallback files. The frontend then unconditionally displays `تم إنشاء الموقع وتجهيز المعاينة: ${built.name}` in `web/src/pages/BubbleChatPage.tsx`, without surfacing that fallback was used.

There is also a request-classification risk in `isWebsiteBuilderRequest`: its second alternative matches the bare word `موقع`/`website`/`site` in ordinary questions, so non-builder messages containing that word can be routed into website creation.

## Final repair verification

The web-only repair added bounded SDK calls with `max_retries=0`, separated first-generation starter files from existing project files, extracted a tested website-request classifier, made fallback output preserve the requested brand/language, and surfaced fallback status in both the chat message and project card.

A live Chrome test submitted `Create an English website for a cafe named Blue Bean, with a drinks menu and a warm design.` The final API state was `Preview ready`, `name: Blue Bean`, `generation_fallback: true`, and the generated preview contained `lang="en"`, `Blue Bean`, `Drinks menu`, and `Warm coffee`, with no `نواة`. The UI correctly said it was a fallback preview rather than falsely claiming full generation.

Validation: 23 backend website/orchestrator tests passed; targeted frontend tests and typecheck passed; frontend lint completed with existing warnings and zero errors; production web build succeeded. No desktop application paths were modified.
