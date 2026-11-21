import 'dart:async';

import 'package:ethos_mobile/app.dart';
import 'package:ethos_mobile/services/mobile_auth_bridge.dart';
import 'package:ethos_mobile/services/mobile_cron_models.dart';
import 'package:ethos_mobile/services/mobile_runtime_bridge.dart';
import 'package:ethos_mobile/services/mobile_runtime_controller.dart';
import 'package:ethos_mobile/services/mobile_subscription_models.dart';
import 'package:ethos_mobile/screens/chat_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test(
    'RPC rejection removes only its optimistic message; late tools are ignored',
    () async {
      final runtime = _FakeRuntimeBridge(sessions: []);
      final controller = MobileRuntimeController(bridge: runtime);
      await controller.openChat();
      await Future<void>.delayed(Duration.zero);

      await controller.send('رسالة مرفوضة');
      expect(controller.messages.last.text, 'رسالة مرفوضة');
      expect(controller.messages.last.pendingDelivery, isTrue);
      runtime.emit({
        'type': 'rpc_error',
        'id': 'send-1',
        'message': 'الخادم مشغول',
      });
      await Future<void>.delayed(Duration.zero);
      expect(
        controller.messages.any((message) => message.text == 'رسالة مرفوضة'),
        isFalse,
      );

      await controller.send('رسالة مقبولة');
      expect(controller.messages.last.pendingDelivery, isTrue);
      runtime.emit({
        'type': 'rpc_result',
        'id': 'send-2',
        'status': 'streaming',
      });
      await Future<void>.delayed(Duration.zero);
      expect(controller.messages.last.pendingDelivery, isFalse);
      runtime.emit({'type': 'sessionNewMessage', 'text': 'تم الرد'});
      runtime.emit({
        'type': 'tool.start',
        'payload': {'tool_id': 'late-tool', 'name': 'functions.read'},
      });
      await Future<void>.delayed(Duration.zero);
      expect(controller.messages.last.text, 'تم الرد');
      expect(
        controller.messages
            .firstWhere((message) => message.fromUser)
            .executionSteps,
        isEmpty,
      );

      controller.dispose();
      await runtime.disposeEvents();
    },
  );

  test('history is loaded before the resumed live socket is opened', () async {
    final runtime = _FakeRuntimeBridge(sessions: []);
    runtime.historyCompleter = Completer<List<MobileChatMessage>>();
    final controller = MobileRuntimeController(bridge: runtime);
    final opening = controller.openChat(sessionId: 'stored-session-1');
    await Future<void>.delayed(Duration.zero);
    expect(runtime.openChatCalls, 0);

    runtime.historyCompleter!.complete(const [
      MobileChatMessage(fromUser: true, text: 'رسالة محفوظة'),
      MobileChatMessage(fromUser: false, text: 'رد محفوظ'),
    ]);
    await opening;
    await Future<void>.delayed(Duration.zero);
    expect(runtime.openChatCalls, 1);
    expect(controller.messages.map((message) => message.text), [
      'رسالة محفوظة',
      'رد محفوظ',
    ]);

    controller.dispose();
    await runtime.disposeEvents();
  });

  test(
    'ignores prior-session artifact events while another session restores',
    () async {
      final runtime = _FakeRuntimeBridge(sessions: []);
      final controller = MobileRuntimeController(bridge: runtime);
      await controller.openChat(sessionId: 'stored-session-1');
      await Future<void>.delayed(Duration.zero);
      expect(controller.activeSessionId, 'active-session-1');
      final oldActiveSessionId = controller.activeSessionId!;

      runtime.historyCompleter = Completer<List<MobileChatMessage>>();
      final opening = controller.openChat(sessionId: 'stored-session-2');
      await Future<void>.delayed(Duration.zero);
      runtime.emit({
        'type': 'tool.complete',
        'sessionId': oldActiveSessionId,
        'payload': {
          'name': 'write_file',
          'args': {'path': '/workspace/old-session.txt'},
          'result': {
            'resolved_path': '/workspace/old-session.txt',
            'files_modified': ['/workspace/old-session.txt'],
          },
        },
      });
      runtime.emit({
        'type': 'session_created',
        'sessionId': oldActiveSessionId,
        'storedSessionId': 'stored-session-1',
      });
      await Future<void>.delayed(Duration.zero);
      runtime.historyCompleter!.complete(const []);
      await opening;
      await Future<void>.delayed(Duration.zero);
      final newActiveSessionId = controller.activeSessionId!;
      expect(newActiveSessionId, isNot(oldActiveSessionId));

      await controller.send('سلمني الملف');
      runtime.emit({
        'type': 'sessionNewMessage',
        'sessionId': newActiveSessionId,
        'text': 'لا يوجد ملف في هذه الجلسة.',
      });
      await Future<void>.delayed(Duration.zero);
      expect(controller.messages.last.artifactPaths, isEmpty);
      expect(controller.messages.last.text, 'لا يوجد ملف في هذه الجلسة.');

      controller.dispose();
      await runtime.disposeEvents();
    },
  );

  test('chat socket loss automatically resumes the same session', () async {
    final runtime = _FakeRuntimeBridge(sessions: []);
    final controller = MobileRuntimeController(
      bridge: runtime,
      reconnectDelay: (_) => const Duration(milliseconds: 5),
    );
    await controller.openChat(sessionId: 'stored-session-1');
    await Future<void>.delayed(Duration.zero);
    expect(controller.connected, isTrue);
    final activeSessionBeforeReconnect = controller.activeSessionId;
    await controller.send('تابع المهمة الطويلة');
    runtime.emit({'type': 'rpc_result', 'id': 'send-1', 'status': 'streaming'});
    await Future<void>.delayed(Duration.zero);
    expect(runtime.sentMessages, ['تابع المهمة الطويلة']);

    runtime.emit({'type': 'closed'});
    await Future<void>.delayed(const Duration(milliseconds: 35));

    expect(runtime.openChatCalls, 2);
    expect(runtime.openedSession, 'stored-session-1');
    expect(controller.connected, isTrue);
    expect(controller.activeSessionId, activeSessionBeforeReconnect);
    expect(runtime.sentMessages, ['تابع المهمة الطويلة']);
    controller.dispose();
    await runtime.disposeEvents();
  });

  test('failed chat opening retries and app resume bypasses backoff', () async {
    final runtime = _FakeRuntimeBridge(sessions: [])..failOpenChatAttempts = 1;
    final controller = MobileRuntimeController(
      bridge: runtime,
      reconnectDelay: (_) => const Duration(milliseconds: 5),
    );
    await controller.openChat(sessionId: 'stored-session-1');
    await Future<void>.delayed(const Duration(milliseconds: 35));
    expect(runtime.openChatCalls, 2);
    expect(controller.connected, isTrue);

    runtime.emit({'type': 'closed'});
    await Future<void>.delayed(const Duration(milliseconds: 1));
    controller.reconnectIfNeeded();
    await Future<void>.delayed(const Duration(milliseconds: 20));
    expect(runtime.openChatCalls, 3);
    expect(runtime.openedSession, 'stored-session-1');

    controller.dispose();
    await runtime.disposeEvents();
  });

  test('expired chat auth is surfaced without a retry loop', () async {
    final runtime = _FakeRuntimeBridge(sessions: []);
    final controller = MobileRuntimeController(
      bridge: runtime,
      reconnectDelay: (_) => const Duration(milliseconds: 5),
    );
    await controller.openChat(sessionId: 'stored-session-1');
    await Future<void>.delayed(Duration.zero);
    runtime.emit({'type': 'error', 'responseCode': 401});
    await Future<void>.delayed(const Duration(milliseconds: 35));

    expect(runtime.openChatCalls, 1);
    expect(controller.error, contains('انتهت صلاحية الدخول'));
    controller.dispose();
    await runtime.disposeEvents();
  });

  testWidgets('first launch shows Arabic Ethos sign-in and server field', (
    tester,
  ) async {
    await tester.pumpWidget(EthosMobileApp(authBridge: _FakeAuthBridge()));
    await tester.pumpAndSettle();

    expect(find.text('مرحباً بك في Ethos'), findsOneWidget);
    expect(find.text('عنوان خادم Ethos'), findsOneWidget);
    expect(find.text('تسجيل الدخول إلى Ethos'), findsOneWidget);
    expect(find.textContaining('OAuth وPKCE'), findsOneWidget);
    expect(find.byKey(const Key('server-url-field')), findsOneWidget);
  });

  testWidgets('Tasks is the post-login landing page and Agent opens chat', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(393, 873);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final auth = _FakeAuthBridge(
      initial: const AuthSnapshot(
        signedIn: true,
        serverUrl: 'https://ethos.example',
        userId: 'user-123',
      ),
    );
    final runtime = _FakeRuntimeBridge(sessions: []);
    await tester.pumpWidget(
      EthosMobileApp(authBridge: auth, runtimeBridge: runtime),
    );
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('tasks-tab')), findsOneWidget);
    expect(find.text('لا توجد مهام'), findsOneWidget);
    expect(find.text('أجهزة الحاسوب'), findsOneWidget);
    expect(find.text('المشاريع'), findsOneWidget);
    expect(find.byKey(const Key('new-task-button')), findsOneWidget);

    await tester.tap(find.byKey(const Key('agent-tab')));
    await tester.pumpAndSettle();
    expect(find.text('Ethos 1.0 Lite'), findsOneWidget);
    expect(find.byKey(const Key('model-selector')), findsOneWidget);
    expect(find.text('285'), findsOneWidget);
    expect(find.byKey(const Key('credit-balance')), findsOneWidget);
    expect(find.text('ترقية'), findsOneWidget);
    expect(find.text('أفكار لتجربتها'), findsOneWidget);
    expect(find.text('عرض الكل'), findsOneWidget);
    expect(find.text('اشرح سرعة الضوء بفيديو سينمائي'), findsOneWidget);
    expect(find.text('أنشئ تطبيقاً لتتبع العادات'), findsOneWidget);
    expect(find.text('صورة جديدة'), findsOneWidget);
    expect(find.text('السحابة'), findsOneWidget);
    expect(find.text('لا يوجد مشروع'), findsOneWidget);
    expect(find.text('اضغط للتحدث أو اكتب / للمزيد'), findsOneWidget);
    expect(find.byTooltip('إرفاق ملف (25 ميغابايت كحد أقصى)'), findsOneWidget);
    expect(find.byTooltip('التحدث الصوتي غير متاح بعد'), findsOneWidget);
    expect(find.byTooltip('المحادثة الصوتية غير متاحة بعد'), findsOneWidget);
    expect(find.byTooltip('إرسال الرسالة'), findsOneWidget);
  });

  testWidgets(
    'new task opens a fresh chat and appears with its generated title',
    (tester) async {
      final auth = _FakeAuthBridge(
        initial: const AuthSnapshot(
          signedIn: true,
          serverUrl: 'https://ethos.example',
          userId: 'user-123',
        ),
      );
      final runtime = _FakeRuntimeBridge(sessions: []);
      await tester.pumpWidget(
        EthosMobileApp(authBridge: auth, runtimeBridge: runtime),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('new-task-button')));
      await tester.pumpAndSettle();
      expect(find.text('Ethos 1.0 Lite'), findsOneWidget);
      expect(runtime.openChatCalls, 1);
      expect(runtime.openedSession, isNull);

      runtime.sessions = const [
        MobileSession(
          id: 'generated-task-1',
          title: 'خطة إطلاق المشروع',
          preview: 'جهزت لك خطة من ثلاث مراحل',
        ),
      ];
      runtime.emit({'type': 'sessionNewMessage', 'text': 'جهزت لك الخطة.'});
      await tester.pumpAndSettle();

      await tester.tap(find.byTooltip('القائمة'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('المهام'));
      await tester.pumpAndSettle();
      expect(find.text('خطة إطلاق المشروع'), findsOneWidget);
    },
  );

  testWidgets(
    'execution preview updates live and closes with button or downward swipe',
    (tester) async {
      tester.view.physicalSize = const Size(393, 873);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final runtime = _FakeRuntimeBridge(sessions: []);
      final controller = MobileRuntimeController(bridge: runtime);
      addTearDown(controller.dispose);
      addTearDown(runtime.disposeEvents);
      await controller.openChat(sessionId: 'stored-session-1');
      await tester.pump();
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(body: ChatScreen(controller: controller)),
        ),
      );
      await tester.pump(const Duration(milliseconds: 400));

      runtime.emit({
        'type': 'tool.start',
        'payload': {
          'tool_id': 'preview-terminal',
          'name': 'functions.exec',
          'description': 'يفحص ملفات المشروع',
          'context': 'python3 -m pytest tests/ethos_cli',
        },
      });
      await tester.pump(const Duration(milliseconds: 400));
      expect(find.byKey(const Key('execution-preview-mini')), findsOneWidget);
      expect(find.text('مباشر · يفحص ملفات المشروع'), findsOneWidget);

      await tester.tap(find.byKey(const Key('execution-preview-mini')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('execution-preview-sheet')), findsOneWidget);
      var liveBody = tester.widget<SelectableText>(
        find.byKey(const Key('execution-preview-live-content')),
      );
      expect(liveBody.data, contains('نشاط الطرفية'));
      expect(liveBody.data, contains('يفحص ملفات المشروع'));
      expect(liveBody.data, contains('python3 -m pytest tests/ethos_cli'));

      runtime.emit({
        'type': 'tool.start',
        'payload': {
          'tool_id': 'preview-browser',
          'name': 'functions.web_search',
          'description': 'يفتح صفحة نتائج البحث',
          'context': 'ethos scheduled tasks',
        },
      });
      await tester.pump(const Duration(milliseconds: 400));
      expect(find.text('التصفح والبحث'), findsOneWidget);
      liveBody = tester.widget<SelectableText>(
        find.byKey(const Key('execution-preview-live-content')),
      );
      expect(liveBody.data, contains('يفتح صفحة نتائج البحث'));
      expect(liveBody.data, contains('ethos scheduled tasks'));
      expect(
        liveBody.data,
        contains('لا يرسل الخادم حالياً لقطة شاشة للمتصفح'),
      );

      runtime.emit({
        'type': 'tool.progress',
        'payload': {
          'tool_id': 'preview-browser',
          'name': 'functions.web_search',
          'description': 'يعرض تحديثاً جديداً للبحث',
          'context': 'النتيجة 2 من 5',
        },
      });
      await tester.pump(const Duration(milliseconds: 400));
      liveBody = tester.widget<SelectableText>(
        find.byKey(const Key('execution-preview-live-content')),
      );
      expect(liveBody.data, contains('يعرض تحديثاً جديداً للبحث'));
      expect(liveBody.data, contains('النتيجة 2 من 5'));

      await tester.tap(find.byKey(const Key('execution-preview-close')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('execution-preview-sheet')), findsNothing);

      await tester.tap(find.byKey(const Key('execution-preview-mini')));
      await tester.pumpAndSettle();
      final sheet = find.byKey(const Key('execution-preview-sheet'));
      await tester.drag(
        find.byKey(const Key('execution-preview-drag-handle')),
        const Offset(0, 100),
      );
      await tester.pumpAndSettle();
      expect(sheet, findsNothing);
    },
  );

  testWidgets(
    'login launches the native OAuth flow and shows browser guidance',
    (tester) async {
      final bridge = _FakeAuthBridge();
      await tester.pumpWidget(EthosMobileApp(authBridge: bridge));
      await tester.pumpAndSettle();

      await tester.enterText(
        find.byKey(const Key('server-url-field')),
        'https://ethos.example',
      );
      await tester.ensureVisible(find.byKey(const Key('login-button')));
      await tester.tap(find.byKey(const Key('login-button')));
      await tester.pumpAndSettle();

      expect(bridge.lastServerUrl, 'https://ethos.example');
      expect(
        find.textContaining('أكمل تسجيل الدخول في متصفح النظام'),
        findsOneWidget,
      );
    },
  );

  testWidgets('sessions can be opened and chat responses stream into the UI', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(393, 873);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final auth = _FakeAuthBridge(
      initial: const AuthSnapshot(
        signedIn: true,
        serverUrl: 'https://ethos.example',
        userId: 'user-123',
      ),
    );
    final runtime = _FakeRuntimeBridge();
    await tester.pumpWidget(
      EthosMobileApp(authBridge: auth, runtimeBridge: runtime),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('agent-tab')));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('القائمة'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('الجلسات'));
    await tester.pumpAndSettle();
    expect(find.text('مراجعة الميزانية'), findsOneWidget);
    await tester.tap(find.text('مراجعة الميزانية'));
    await tester.pumpAndSettle();

    expect(find.text('الرسالة السابقة'), findsOneWidget);
    await tester.tap(find.byTooltip('إرفاق ملف (25 ميغابايت كحد أقصى)'));
    await tester.pumpAndSettle();
    expect(runtime.pickerCalls, 1);
    expect(find.text('ملاحظات.txt'), findsOneWidget);
    await tester.enterText(find.byType(TextField).last, 'حلل النتائج');
    await tester.tap(find.byTooltip('إرسال الرسالة'));
    await tester.pump(const Duration(milliseconds: 120));
    expect(runtime.sentMessages, contains('حلل النتائج'));
    expect(find.byKey(const Key('chat-typing-indicator')), findsOneWidget);
    expect(
      find.descendant(
        of: find.byKey(const Key('chat-typing-indicator')),
        matching: find.byType(Opacity),
      ),
      findsNWidgets(3),
    );
    expect(find.text('بانتظار تأكيد الخادم…'), findsNothing);
    final userBubble = tester.widget<Container>(
      find.descendant(
        of: find.byKey(const Key('chat-message-1')),
        matching: find.byType(Container),
      ),
    );
    expect(userBubble.decoration, isNotNull);
    expect(
      runtime.sentAttachments,
      contains('/home/alice/.ethos-uploads/mobile-file.txt'),
    );
    expect(find.text('ملاحظات.txt'), findsNothing);

    runtime.emit({'type': 'chatDelta', 'text': 'رد مباشر'});
    await tester.pump(const Duration(milliseconds: 120));
    expect(find.text('رد مباشر'), findsOneWidget);
    expect(find.byKey(const Key('chat-typing-indicator')), findsNothing);
    final assistantTextContainer = tester.widget<Container>(
      find.descendant(
        of: find.byKey(const Key('chat-message-2')),
        matching: find.byType(Container),
      ),
    );
    expect(assistantTextContainer.decoration, isNull);

    final activeSessionId = tester
        .widget<ChatScreen>(find.byType(ChatScreen))
        .controller
        .activeSessionId;
    final mobileActionEvent = {
      'type': 'mobile.action.request',
      'sessionId': activeSessionId,
      'payload': {
        'action_id': 'mobile-action-1',
        'steps': [
          {'action': 'press_back'},
        ],
      },
    };
    runtime.emit(mobileActionEvent);
    await tester.pump(const Duration(milliseconds: 120));
    expect(runtime.mobilePlanCalls, 1);
    expect(runtime.mobileActionResponses.single['status'], 'succeeded');

    runtime.emit(mobileActionEvent);
    await tester.pump(const Duration(milliseconds: 120));
    expect(runtime.mobilePlanCalls, 1);
    expect(runtime.mobileActionResponses, hasLength(2));

    runtime.emit({
      'type': 'tool.start',
      'payload': {
        'tool_id': 'tool-1',
        'name': 'functions.exec',
        'description': 'جار البحث عن مصادر موثوقة…',
      },
    });
    await tester.pumpAndSettle();
    expect(find.text('جار البحث عن مصادر موثوقة…'), findsOneWidget);

    for (var index = 2; index <= 6; index++) {
      runtime.emit({
        'type': 'tool.start',
        'payload': {
          'tool_id': 'tool-$index',
          'name': 'functions.read',
          'description': index == 2
              ? List.filled(20, 'يفحص ملفات المشروع').join(' ')
              : 'خطوة تنفيذ $index',
        },
      });
    }
    runtime.emit({
      'type': 'tool.start',
      'payload': {'tool_id': 'tool-7', 'name': 'functions.web_search'},
    });
    runtime.emit({
      'type': 'tool.complete',
      'payload': {
        'tool_id': 'tool-1',
        'summary': 'عثر على مصادر موثوقة للموضوع',
      },
    });
    runtime.emit({'type': 'sessionNewMessage', 'text': 'الرد النهائي'});
    runtime.emit({
      'type': 'approval.request',
      'payload': {
        'request_id': 'approval-1',
        'description': 'السماح بتنفيذ الإجراء؟',
      },
    });
    await tester.pumpAndSettle();
    expect(find.text('خطوات التنفيذ'), findsOneWidget);
    expect(
      find.byKey(const Key('execution-steps-toggle-turn-1')),
      findsOneWidget,
    );
    expect(find.byKey(const Key('execution-step-icon-tool-1')), findsOneWidget);
    expect(find.text('عثر على مصادر موثوقة للموضوع'), findsOneWidget);
    expect(find.text('الرد النهائي'), findsOneWidget);
    expect(find.text('جار البحث عن مصادر موثوقة…'), findsNothing);
    expect(find.text('خطوة تنفيذ 6'), findsOneWidget);
    final absentDescription = tester.widget<Text>(
      find.descendant(
        of: find.byKey(const Key('execution-step-tool-7')),
        matching: find.byType(Text),
      ),
    );
    expect(absentDescription.data, 'web search');
    expect(find.text('يبحث عن المعلومات…'), findsNothing);
    final userRect = tester.getRect(find.byKey(const Key('chat-message-1')));
    final stepsHeaderRect = tester.getRect(
      find.byKey(const Key('execution-steps-toggle-turn-1')),
    );
    final lastStepRect = tester.getRect(
      find.byKey(const Key('execution-step-tool-7')),
    );
    final replyRect = tester.getRect(find.byKey(const Key('chat-message-2')));
    expect(userRect.bottom, lessThan(stepsHeaderRect.top));
    expect(lastStepRect.bottom, lessThan(replyRect.top));
    final compactedTitle = tester.widget<Text>(
      find.descendant(
        of: find.byKey(const Key('execution-step-tool-2')),
        matching: find.byType(Text),
      ),
    );
    expect(compactedTitle.data!.runes.length, lessThanOrEqualTo(100));
    expect(compactedTitle.data, endsWith('…'));
    await tester.ensureVisible(
      find.byKey(const Key('execution-steps-toggle-turn-1')),
    );
    await tester.tap(find.byKey(const Key('execution-steps-toggle-turn-1')));
    await tester.pumpAndSettle();
    expect(find.text('عثر על مصادر موثوقة للموضوع'), findsNothing);
    await tester.ensureVisible(
      find.byKey(const Key('execution-steps-toggle-turn-1')),
    );
    await tester.tap(find.byKey(const Key('execution-steps-toggle-turn-1')));
    await tester.pumpAndSettle();
    expect(find.text('عثر على مصادر موثوقة للموضوع'), findsOneWidget);
    expect(find.text('موافقتك مطلوبة'), findsOneWidget);
    await tester.tap(find.text('السماح'));
    await tester.pumpAndSettle();
    expect(runtime.approvalChoices, contains('allow'));

    runtime.emit({
      'type': 'sessionNewMessage',
      'text': 'تم إنشاء الملف: `/workspace/random.txt`',
    });
    await tester.pumpAndSettle();
    final fileCard = find.byKey(
      const Key('agent-file-card-/workspace/random.txt'),
    );
    expect(fileCard, findsOneWidget);
    expect(find.text('random.txt'), findsOneWidget);
    await tester.ensureVisible(fileCard);
    await tester.tap(fileCard);
    await tester.pumpAndSettle();
    expect(find.text('محتوى الملف'), findsOneWidget);
    await tester.tap(find.byTooltip('تنزيل الملف'));
    await tester.pumpAndSettle();
    expect(runtime.downloadedAgentFiles, contains('/workspace/random.txt'));
    await tester.tap(find.byTooltip('مشاركة الملف'));
    await tester.pumpAndSettle();
    expect(runtime.sharedAgentFiles, contains('/workspace/random.txt'));

    Navigator.of(tester.element(find.byTooltip('رجوع'))).pop();
    await tester.pumpAndSettle();
    const structuredPath = '/workspace/created-by-write-tool.txt';
    runtime.emit({
      'type': 'tool.complete',
      'payload': {
        'tool_id': 'write-file-1',
        'name': 'write_file',
        'args': {'path': 'created-by-write-tool.txt'},
        'result': {
          'resolved_path': structuredPath,
          'files_modified': [structuredPath],
          'bytes_written': 18,
        },
      },
    });
    runtime.emit({
      'type': 'sessionNewMessage',
      'text': 'تم إنشاء الملف المطلوب: `$structuredPath`',
    });
    await tester.pumpAndSettle();
    expect(
      find.byKey(const Key('agent-file-card-$structuredPath')),
      findsOneWidget,
    );
    final chat = tester.widget<ChatScreen>(find.byType(ChatScreen));
    await chat.controller.send('سلّمني الملف');
    await tester.pumpAndSettle();
    expect(runtime.sentMessages.last, 'سلّمني الملف');
    runtime.emit({'type': 'sessionNewMessage', 'text': 'تفضل.'});
    await tester.pumpAndSettle();
    expect(
      find.byKey(const Key('agent-file-card-$structuredPath')),
      findsNWidgets(2),
    );
    const failedPath = '/workspace/failed-write.txt';
    runtime.emit({
      'type': 'tool.complete',
      'payload': {
        'tool_id': 'write-file-failed-status',
        'name': 'write_file',
        'args': {'path': failedPath},
        'result': {
          'success': false,
          'resolved_path': failedPath,
          'files_modified': [failedPath],
        },
      },
    });
    runtime.emit({
      'type': 'sessionNewMessage',
      'text': 'لم يكتمل إنشاء الملف.',
    });
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('agent-file-card-$failedPath')), findsNothing);

    final outputPaths = List.generate(
      30,
      (index) => '/workspace/result-$index.txt',
    );
    runtime.emit({
      'type': 'sessionNewMessage',
      'text': outputPaths.map((path) => 'الملف: `$path`').join('\n'),
    });
    await tester.pumpAndSettle();
    for (final path in outputPaths) {
      expect(find.byKey(Key('agent-file-card-$path')), findsOneWidget);
    }
    runtime.emit({
      'type': 'tool.complete',
      'payload': {
        'tool_id': 'patch-similar-files',
        'name': 'patch',
        'args': const {},
        'result': {
          'files_modified': ['/workspace/a.txt', '/workspace/notes-a.txt'],
        },
      },
    });
    runtime.emit({'type': 'sessionNewMessage', 'text': 'تم إعداد الملفين.'});
    await tester.pumpAndSettle();
    final chatForAmbiguousName = tester.widget<ChatScreen>(
      find.byType(ChatScreen),
    );
    await chatForAmbiguousName.controller.send('سلمني a.txt');
    await tester.pumpAndSettle();
    runtime.emit({'type': 'sessionNewMessage', 'text': 'تفضل.'});
    await tester.pumpAndSettle();
    expect(
      find.byKey(const Key('agent-file-card-/workspace/a.txt')),
      findsNWidgets(2),
    );
    expect(
      find.byKey(const Key('agent-file-card-/workspace/notes-a.txt')),
      findsOneWidget,
    );

    const openingText = 'سأنشئ الملف المطلوب وأتحقق من ظهوره.';
    runtime.emit({'type': 'chatDelta', 'text': openingText});
    runtime.emit({
      'type': 'assistantOpening',
      'payload': {'text': openingText, 'already_streamed': true},
    });
    runtime.emit({'type': 'sessionNewMessage', 'text': 'تم إنشاء الملف.'});
    await tester.pumpAndSettle();
    expect(find.text(openingText), findsOneWidget);
    expect(find.text('تم إنشاء الملف.'), findsOneWidget);
  });

  testWidgets('subscription details show live credit usage and no checkout', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(393, 873);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final auth = _FakeAuthBridge(
      initial: const AuthSnapshot(
        signedIn: true,
        serverUrl: 'https://ethos.example',
        userId: 'user-123',
      ),
    );
    final runtime = _FakeRuntimeBridge(sessions: []);
    await tester.pumpWidget(
      EthosMobileApp(authBridge: auth, runtimeBridge: runtime),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('tasks-account-button')));
    await tester.pumpAndSettle();
    expect(find.text('285'), findsOneWidget);
    await tester.tap(find.byKey(const Key('account-subscription-options')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('subscription-current-plan')), findsOneWidget);
    expect(find.text('استخدام الرصيد'), findsOneWidget);
    expect(find.text('285 متبقي'), findsOneWidget);
    expect(
      find.byKey(const Key('subscription-credit-billing-explanation')),
      findsOneWidget,
    );
    expect(
      find.byKey(const Key('subscription-admin-identifier')),
      findsNothing,
    );
    expect(runtime.subscriptionLoads, greaterThan(1));

    await tester.drag(
      find.byKey(const Key('subscription-scroll-list')),
      const Offset(0, -1400),
    );
    await tester.pumpAndSettle();
    expect(find.text('الشراء غير متاح حالياً'), findsWidgets);

    await tester.tap(find.byTooltip('إغلاق'));
    await tester.pumpAndSettle();
  });

  testWidgets('authenticated settings displays account and supports sign-out', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(393, 873);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final auth = _FakeAuthBridge(
      initial: const AuthSnapshot(
        signedIn: true,
        serverUrl: 'https://ethos.example',
        userId: 'user-123',
        displayName: 'سارة يوسف',
        email: 'sara@example.test',
      ),
    );
    final runtime = _FakeRuntimeBridge();
    await tester.pumpWidget(
      EthosMobileApp(authBridge: auth, runtimeBridge: runtime),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('tasks-account-button')));
    await tester.pumpAndSettle();
    expect(find.text('سارة يوسف'), findsOneWidget);
    expect(find.text('س'), findsOneWidget);
    expect(find.byKey(const Key('account-avatar-initial')), findsOneWidget);
    expect(find.text('285'), findsOneWidget);
    expect(find.text('Mail Ethos'), findsOneWidget);
    await tester.tap(find.byTooltip('الإشعارات'));
    await tester.pump();
    expect(runtime.notificationSettingsOpened, isTrue);
    await tester.drag(
      find.byKey(const Key('account-scroll-list')),
      const Offset(0, -2200),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('تسجيل الخروج'));
    await tester.pumpAndSettle();
    expect(find.text('مرحباً بك في Ethos'), findsOneWidget);
    expect(runtime.closed, isTrue);
  });

  testWidgets(
    'scheduled tasks show both tabs and create/manage real schedule payloads',
    (tester) async {
      tester.view.physicalSize = const Size(393, 873);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final auth = _FakeAuthBridge(
        initial: const AuthSnapshot(
          signedIn: true,
          serverUrl: 'https://ethos.example',
          userId: 'user-123',
        ),
      );
      final runtime = _FakeRuntimeBridge(sessions: []);
      await tester.pumpWidget(
        EthosMobileApp(authBridge: auth, runtimeBridge: runtime),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('tasks-account-button')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('المهام المجدولة'));
      await tester.pumpAndSettle();

      expect(find.byKey(const Key('scheduled-page-title')), findsOneWidget);
      expect(find.byKey(const Key('scheduled-tab-runs')), findsOneWidget);
      expect(find.byKey(const Key('scheduled-tab-jobs')), findsOneWidget);
      expect(find.text('لا توجد عمليات تشغيل بعد'), findsOneWidget);
      expect(find.byKey(const Key('scheduled-create-button')), findsOneWidget);
      expect(runtime.cronLoads, greaterThan(0));

      await tester.tap(find.byKey(const Key('scheduled-tab-jobs')));
      await tester.pumpAndSettle();
      expect(find.text('لا توجد مهام مجدولة بعد'), findsOneWidget);
      await tester.tap(find.byKey(const Key('scheduled-create-button')));
      await tester.pumpAndSettle();

      await tester.enterText(
        find.byKey(const Key('cron-name-field')),
        'ملخص الصباح',
      );
      await tester.enterText(
        find.byKey(const Key('cron-schedule-field')),
        'every day at 9am',
      );
      await tester.enterText(
        find.byKey(const Key('cron-prompt-field')),
        'أرسل ملخصاً موجزاً للأخبار.',
      );
      await tester.ensureVisible(find.byKey(const Key('cron-create-submit')));
      await tester.tap(find.byKey(const Key('cron-create-submit')));
      await tester.pumpAndSettle();

      expect(runtime.cronCreates, 1);
      expect(runtime.lastCronName, 'ملخص الصباح');
      expect(runtime.lastCronSchedule, 'every day at 9am');
      expect(runtime.lastCronPrompt, 'أرسل ملخصاً موجزاً للأخبار.');
      expect(find.byKey(const Key('scheduled-job-job-1')), findsOneWidget);

      await tester.tap(
        find.descendant(
          of: find.byKey(const Key('scheduled-job-job-1')),
          matching: find.byType(PopupMenuButton<String>),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('إيقاف مؤقت'));
      await tester.pumpAndSettle();
      expect(runtime.cronPauseCalls, contains(('job-1', true)));

      await tester.tap(
        find.descendant(
          of: find.byKey(const Key('scheduled-job-job-1')),
          matching: find.byType(PopupMenuButton<String>),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('حذف الجدولة'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(FilledButton, 'حذف'));
      await tester.pumpAndSettle();
      expect(runtime.cronDeletes, contains('job-1'));
      expect(find.byKey(const Key('scheduled-job-job-1')), findsNothing);

      await tester.tap(find.byKey(const Key('scheduled-tab-runs')));
      await tester.pumpAndSettle();
      expect(
        find.byKey(const Key('scheduled-run-cron_job-1_001')),
        findsOneWidget,
      );
      expect(find.text('ملخص الصباح'), findsOneWidget);
    },
  );

  testWidgets(
    'scheduled task load errors remain visible when another tab has cached data',
    (tester) async {
      tester.view.physicalSize = const Size(393, 873);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final auth = _FakeAuthBridge(
        initial: const AuthSnapshot(
          signedIn: true,
          serverUrl: 'https://ethos.example',
          userId: 'user-123',
        ),
      );
      final runtime = _FakeRuntimeBridge(sessions: [])
        ..cronOverview = const MobileCronOverview(
          jobs: [
            MobileCronJob(
              id: 'cached-job',
              name: 'مهمة محفوظة',
              schedule: 'every 1h',
              prompt: 'أرسل الملخص',
              enabled: true,
            ),
          ],
        );
      await tester.pumpWidget(
        EthosMobileApp(authBridge: auth, runtimeBridge: runtime),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.byKey(const Key('tasks-account-button')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('المهام المجدولة'));
      await tester.pumpAndSettle();
      expect(find.text('لا توجد عمليات تشغيل بعد'), findsOneWidget);

      await tester.tap(find.byKey(const Key('scheduled-tab-jobs')));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('scheduled-job-cached-job')), findsOneWidget);

      runtime.failCronLoads = true;
      await tester.tap(
        find.descendant(
          of: find.byKey(const Key('scheduled-job-cached-job')),
          matching: find.byType(PopupMenuButton<String>),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('إيقاف مؤقت'));
      await tester.pumpAndSettle();
      expect(runtime.cronPauseCalls, contains(('cached-job', true)));

      await tester.tap(find.byKey(const Key('scheduled-tab-runs')));
      await tester.pumpAndSettle();
      expect(
        find.text('تعذر تحميل المهام المجدولة؛ تحقق من اتصال الخادم.'),
        findsOneWidget,
      );
      expect(find.text('إعادة المحاولة'), findsOneWidget);
    },
  );

  testWidgets('admin subscription grants require confirmation', (tester) async {
    tester.view.physicalSize = const Size(393, 873);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final auth = _FakeAuthBridge(
      initial: const AuthSnapshot(
        signedIn: true,
        serverUrl: 'https://ethos.example',
        userId: 'operator-1',
      ),
    );
    final runtime = _FakeRuntimeBridge(sessions: [])
      ..subscription = _adminSubscription;
    await tester.pumpWidget(
      EthosMobileApp(authBridge: auth, runtimeBridge: runtime),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.byKey(const Key('tasks-account-button')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('account-subscription-options')));
    await tester.pumpAndSettle();
    await tester.drag(
      find.byKey(const Key('subscription-scroll-list')),
      const Offset(0, -1800),
    );
    await tester.pumpAndSettle();
    expect(
      find.byKey(const Key('subscription-admin-identifier')),
      findsOneWidget,
    );

    await tester.ensureVisible(
      find.byKey(const Key('subscription-admin-identifier')),
    );
    await tester.enterText(
      find.byKey(const Key('subscription-admin-identifier')),
      'alice@example.test',
    );
    await tester.ensureVisible(find.text('البحث عن الحساب'));
    await tester.tap(find.text('البحث عن الحساب'));
    await tester.pumpAndSettle();
    expect(find.text('@alice'), findsOneWidget);
    expect(runtime.subscriptionLookups, 1);

    tester.testTextInput.hide();
    await tester.pumpAndSettle();
    await tester.drag(
      find.byKey(const Key('subscription-scroll-list')),
      const Offset(0, -700),
    );
    await tester.pumpAndSettle();
    await tester.ensureVisible(
      find.byKey(const Key('subscription-admin-grant')),
    );
    await tester.tap(find.byKey(const Key('subscription-admin-grant')));
    await tester.pumpAndSettle();
    expect(find.text('تأكيد منح الخطة'), findsOneWidget);
    await tester.tap(find.byKey(const Key('subscription-admin-confirm')));
    await tester.pumpAndSettle();

    expect(runtime.subscriptionGrants, 1);
    expect(find.textContaining('تم منح خطة Standard'), findsOneWidget);
  });
}

const _defaultSubscription = MobileSubscriptionOverview(
  subjectId: 'user-123',
  subjectType: 'user',
  plan: 'free',
  status: 'active',
  daily: SubscriptionCreditWindow(
    usedCredits: 10,
    reservedCredits: 5,
    limitCredits: 300,
    remainingCredits: 285,
  ),
  limits: {'scheduled_jobs': 3, 'concurrent_tasks': 1},
  usage: {'scheduled_jobs': 0, 'concurrent_tasks': 0},
  paymentConfigured: false,
  paymentAvailable: false,
  paymentNote: 'Checkout is disabled.',
  plans: [
    MobileSubscriptionPlan(
      id: 'free',
      name: 'Free',
      features: ['chat'],
      limits: {'daily_credits': 300, 'monthly_credits': null},
    ),
    MobileSubscriptionPlan(
      id: 'standard',
      name: 'Standard',
      features: ['chat', 'deep_research'],
      limits: {'daily_credits': 300, 'monthly_credits': 4000},
      paymentRequired: true,
    ),
    MobileSubscriptionPlan(
      id: 'custom',
      name: 'Custom',
      limits: {'daily_credits': 300, 'monthly_credits': 8000},
      paymentRequired: true,
    ),
    MobileSubscriptionPlan(
      id: 'extended',
      name: 'Extended',
      limits: {'daily_credits': 1500, 'monthly_credits': 40000},
      paymentRequired: true,
    ),
  ],
);

const _adminSubscription = MobileSubscriptionOverview(
  subjectId: 'operator-1',
  subjectType: 'user',
  plan: 'free',
  status: 'active',
  daily: SubscriptionCreditWindow(limitCredits: 300, remainingCredits: 300),
  paymentConfigured: false,
  paymentAvailable: false,
  canManageSubscriptions: true,
  plans: [
    MobileSubscriptionPlan(
      id: 'standard',
      name: 'Standard',
      limits: {'daily_credits': 300, 'monthly_credits': 4000},
      paymentRequired: true,
    ),
  ],
);

class _FakeAuthBridge implements MobileAuthBridge {
  _FakeAuthBridge({AuthSnapshot initial = const AuthSnapshot()})
    : _snapshot = initial;

  AuthSnapshot _snapshot;
  final StreamController<AuthSnapshot> _controller =
      StreamController<AuthSnapshot>.broadcast();
  String? lastServerUrl;

  @override
  Stream<AuthSnapshot> get events => _controller.stream;

  @override
  Future<AuthSnapshot> getAuthState() async => _snapshot;

  @override
  Future<void> beginLogin(String serverUrl) async {
    lastServerUrl = serverUrl;
    _snapshot = AuthSnapshot(pending: true, serverUrl: serverUrl);
    _controller.add(_snapshot);
  }

  @override
  Future<AuthSnapshot> refresh() async => _snapshot;

  @override
  Future<AuthSnapshot> signOut() async {
    _snapshot = const AuthSnapshot();
    _controller.add(_snapshot);
    return _snapshot;
  }
}

class _FakeRuntimeBridge implements MobileRuntimeBridge {
  _FakeRuntimeBridge({
    this.sessions = const [
      MobileSession(
        id: 'stored-session-1',
        title: 'مراجعة الميزانية',
        preview: 'ملخص المصروفات',
        messageCount: 2,
      ),
    ],
  });

  final StreamController<Map<Object?, Object?>> _events =
      StreamController<Map<Object?, Object?>>.broadcast();
  List<MobileSession> sessions;
  MobileSubscriptionOverview subscription = _defaultSubscription;
  MobileCronOverview cronOverview = const MobileCronOverview();
  int subscriptionLoads = 0;
  int subscriptionLookups = 0;
  int subscriptionGrants = 0;
  int cronLoads = 0;
  bool failCronLoads = false;
  int cronCreates = 0;
  String? lastCronName;
  String? lastCronSchedule;
  String? lastCronPrompt;
  final cronPauseCalls = <(String, bool)>[];
  final cronDeletes = <String>[];
  bool closed = false;
  bool notificationSettingsOpened = false;
  String? openedSession;
  String? openedExternalUrl;
  int openChatCalls = 0;
  int createdSessionCount = 0;
  int activeSessionCount = 0;
  final activeSessionIdsByStoredSession = <String, String>{};
  int failOpenChatAttempts = 0;
  Completer<List<MobileChatMessage>>? historyCompleter;
  final sentMessages = <String>[];
  final sentRequestIds = <String>[];
  final sentAttachments = <String>[];
  final approvalChoices = <String>[];
  final mobileActionResponses = <Map<String, Object?>>[];
  int mobilePlanCalls = 0;
  bool accessibilityEnabled = true;
  int pickerCalls = 0;

  @override
  Stream<Map<Object?, Object?>> get chatEvents => _events.stream;

  @override
  Future<List<MobileSession>> listSessions() async => sessions;

  @override
  Future<List<MobileChatMessage>> loadHistory(String sessionId) async {
    return historyCompleter?.future ??
        const [MobileChatMessage(fromUser: true, text: 'الرسالة السابقة')];
  }

  @override
  Future<MobileSubscriptionOverview> loadSubscriptionOverview() async {
    subscriptionLoads += 1;
    return subscription;
  }

  @override
  Future<MobileCronOverview> loadCronOverview() async {
    cronLoads += 1;
    if (failCronLoads) throw StateError('cron unavailable');
    return cronOverview;
  }

  @override
  Future<void> createCronJob({
    required String name,
    required String schedule,
    required String prompt,
  }) async {
    cronCreates += 1;
    lastCronName = name;
    lastCronSchedule = schedule;
    lastCronPrompt = prompt;
    cronOverview = MobileCronOverview(
      jobs: [
        MobileCronJob(
          id: 'job-1',
          name: name,
          schedule: schedule,
          prompt: prompt,
          enabled: true,
        ),
      ],
      runs: const [
        MobileCronRun(
          id: 'cron_job-1_001',
          jobId: 'job-1',
          jobName: 'ملخص الصباح',
          preview: 'أُرسل الملخص المجدول.',
          startedAt: 1800000000,
        ),
      ],
    );
  }

  @override
  Future<void> setCronJobPaused(String jobId, bool paused) async {
    cronPauseCalls.add((jobId, paused));
    cronOverview = MobileCronOverview(
      jobs: cronOverview.jobs
          .map(
            (job) => MobileCronJob(
              id: job.id,
              name: job.name,
              schedule: job.schedule,
              prompt: job.prompt,
              enabled: !paused,
              state: paused ? 'paused' : 'scheduled',
            ),
          )
          .toList(growable: false),
      runs: cronOverview.runs,
    );
  }

  @override
  Future<void> deleteCronJob(String jobId) async {
    cronDeletes.add(jobId);
    cronOverview = MobileCronOverview(
      jobs: cronOverview.jobs.where((job) => job.id != jobId).toList(),
      runs: cronOverview.runs,
    );
  }

  @override
  Future<MobileSubscriptionAdminAccount> lookupSubscriptionAccount(
    String identifier,
  ) async {
    subscriptionLookups += 1;
    return MobileSubscriptionAdminAccount(
      username: identifier.contains('@')
          ? identifier.split('@').first
          : identifier,
      email: identifier.contains('@') ? identifier : '',
      plan: 'free',
    );
  }

  @override
  Future<MobileSubscriptionAdminAccount> grantSubscription({
    required String identifier,
    required String plan,
    required int durationDays,
  }) async {
    subscriptionGrants += 1;
    return MobileSubscriptionAdminAccount(username: identifier, plan: plan);
  }

  @override
  Future<void> openChat({String? sessionId}) async {
    openChatCalls += 1;
    openedSession = sessionId;
    if (failOpenChatAttempts > 0) {
      failOpenChatAttempts -= 1;
      throw StateError('simulated socket opening failure');
    }
    final requestedNumber = RegExp(r'^stored-session-(\d+)$')
        .firstMatch(sessionId ?? '')
        ?.group(1);
    final parsedNumber = int.tryParse(requestedNumber ?? '');
    if (parsedNumber != null && parsedNumber > createdSessionCount) {
      createdSessionCount = parsedNumber;
    }
    final storedSessionId =
        sessionId ?? 'stored-session-${++createdSessionCount}';
    final activeSessionId = activeSessionIdsByStoredSession.putIfAbsent(
      storedSessionId,
      () => 'active-session-${++activeSessionCount}',
    );
    _events.add({'type': 'connected'});
    _events.add({
      'type': 'session_created',
      'sessionId': activeSessionId,
      'storedSessionId': storedSessionId,
    });
  }

  @override
  Future<void> closeChat() async {
    closed = true;
  }

  @override
  Future<void> openExternalUrl(String url) async {
    openedExternalUrl = url;
  }

  @override
  Future<MobileUploadedAttachment?> pickAndUploadAttachment() async {
    pickerCalls += 1;
    return const MobileUploadedAttachment(
      name: 'ملاحظات.txt',
      path: '/home/alice/.ethos-uploads/mobile-file.txt',
      size: 20,
    );
  }

  final downloadedAgentFiles = <String>[];
  final sharedAgentFiles = <String>[];

  @override
  Future<MobileAgentFile> getAgentFileMetadata(String path) async =>
      MobileAgentFile(
        name: path.split('/').last,
        path: path,
        size: 119,
        mimeType: 'text/plain',
      );

  @override
  Future<MobileAgentFilePreview> readAgentFilePreview(String path) async =>
      const MobileAgentFilePreview(
        text: 'محتوى الملف',
        size: 119,
        truncated: false,
      );

  @override
  Future<void> downloadAgentFile(String path) async {
    downloadedAgentFiles.add(path);
  }

  @override
  Future<void> shareAgentFile(String path) async {
    sharedAgentFiles.add(path);
  }

  @override
  Future<String> sendMessage(
    String sessionId,
    String message, {
    List<MobileUploadedAttachment> attachments = const [],
  }) async {
    sentMessages.add(message);
    sentAttachments.addAll(attachments.map((attachment) => attachment.path));
    final id = 'send-${sentMessages.length}';
    sentRequestIds.add(id);
    return id;
  }

  Future<void> disposeEvents() => _events.close();

  @override
  Future<void> respondApproval({
    required String sessionId,
    required String requestId,
    required String choice,
    bool all = false,
  }) async {
    approvalChoices.add(choice);
  }

  @override
  Future<void> respondClarify({
    required String sessionId,
    required String requestId,
    required String answer,
    String? questionId,
  }) async {}

  @override
  Future<Map<Object?, Object?>> executeMobilePlan(
    List<Map<String, Object?>> steps,
  ) async {
    mobilePlanCalls += 1;
    return <Object?, Object?>{
      'status': 'succeeded',
      'steps_completed': steps.length,
    };
  }

  @override
  Future<void> respondMobileAction({
    required String sessionId,
    required String actionId,
    required Map<String, Object?> result,
  }) async {
    mobileActionResponses.add(result);
  }

  @override
  Future<bool> isAccessibilityServiceEnabled() async => accessibilityEnabled;

  @override
  Future<void> openAccessibilitySettings() async {}

  @override
  Future<void> openNotificationSettings() async {
    notificationSettingsOpened = true;
  }

  @override
  Future<MobileModelOptions> loadModelOptions({bool refresh = false}) async =>
      const MobileModelOptions(providers: []);

  @override
  Future<MobileModelProvider> saveModelKey({
    required String slug,
    required String apiKey,
  }) async => MobileModelProvider(
    slug: slug,
    name: slug,
    models: const [],
    authenticated: true,
    authType: 'api_key',
  );

  @override
  Future<void> setChatModel(String value) async {}

  void emit(Map<Object?, Object?> event) => _events.add(event);
}
