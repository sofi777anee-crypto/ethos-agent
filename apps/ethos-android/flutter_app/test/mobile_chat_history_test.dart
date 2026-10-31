import 'dart:convert';

import 'package:ethos_mobile/services/mobile_runtime_bridge.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const channel = MethodChannel('ethos.mobile/history-test');
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;

  tearDown(() {
    messenger.setMockMethodCallHandler(channel, null);
  });

  test(
    'restores saved tool steps between each user turn and agent reply',
    () async {
      final rows = <Map<String, Object?>>[
        {'role': 'user', 'content': 'ابحث عن مصدر'},
        {
          'role': 'assistant',
          'content': '',
          'tool_calls': jsonEncode([
            {
              'id': 'call-search',
              'type': 'function',
              'function': {
                'name': 'functions.web_search',
                'arguments': '{"query":"private query"}',
              },
            },
          ]),
        },
        {
          'role': 'tool',
          'tool_call_id': 'call-search',
          'content': 'Sensitive raw result that must not appear in chat',
        },
        {'role': 'assistant', 'content': 'وجدت مصدرًا مناسبًا.'},
        {'role': 'user', 'content': 'افتح الملف'},
        {
          'role': 'assistant',
          'content': '',
          'tool_calls': [
            {
              'id': 'call-read',
              'type': 'function',
              'function': {'name': 'functions.read_file', 'arguments': '{}'},
            },
          ],
        },
        {
          'role': 'tool',
          'tool_call_id': 'call-read',
          'content': 'Error: access denied',
        },
        {'role': 'assistant', 'content': 'تعذر فتح الملف.'},
      ];

      messenger.setMockMethodCallHandler(channel, (call) async {
        expect(call.method, 'loadHistory');
        return <String, Object?>{'messages': rows};
      });

      final bridge = MethodChannelMobileRuntimeBridge(methodChannel: channel);
      final history = await bridge.loadHistory('session-1');

      expect(history, hasLength(4));
      expect(history[0].fromUser, isTrue);
      expect(history[0].text, 'ابحث عن مصدر');
      expect(history[0].executionSteps, hasLength(1));
      expect(
        history[0].executionSteps.single.summary,
        'اكتملت: البحث عن معلومات',
      );
      expect(history[1].text, 'وجدت مصدرًا مناسبًا.');
      expect(history[2].fromUser, isTrue);
      expect(history[2].executionSteps.single.failed, isTrue);
      expect(history[2].executionSteps.single.summary, 'تعذرت: قراءة محتوى');
      expect(history[3].text, 'تعذر فتح الملف.');
      expect(
        history.map((message) => message.text).join('\n'),
        isNot(contains('Sensitive raw result')),
      );
      expect(
        history.map((message) => message.text).join('\n'),
        isNot(contains('private query')),
      );
    },
  );

  test('history displays only chat roles and safe projected content', () async {
    final rows = <Map<String, Object?>>[
      {'role': 'system', 'content': 'hidden system prompt'},
      {'role': 'developer', 'content': 'hidden developer instructions'},
      {'role': 'session_meta', 'content': 'internal metadata'},
      {
        'role': 'assistant',
        'content': 'internal compaction carrier',
        'display_kind': 'hidden',
      },
      {
        'role': 'user',
        'content': 'حلل هذا الملف\n\nالمرفقات المرفوعة والمتاحة للفحص:\n- /home/alice/.ethos-uploads/notes.txt',
      },
      {
        'role': 'assistant',
        'content': 'internal compaction carrier',
        'display_content': 'ملخص محادثة سابق آمن للعرض',
      },
    ];
    messenger.setMockMethodCallHandler(channel, (_) async {
      return <String, Object?>{'messages': rows};
    });

    final bridge = MethodChannelMobileRuntimeBridge(methodChannel: channel);
    final history = await bridge.loadHistory('session-1');

    expect(history, hasLength(2));
    expect(history.first.fromUser, isTrue);
    expect(history.first.text, 'حلل هذا الملف\n\nالمرفقات: notes.txt');
    expect(history.last.fromUser, isFalse);
    expect(history.last.text, 'ملخص محادثة سابق آمن للعرض');
    final displayedText = history.map((message) => message.text).join('\n');
    expect(displayedText, isNot(contains('/home/alice')));
    expect(displayedText, isNot(contains('hidden system prompt')));
    expect(displayedText, isNot(contains('internal compaction carrier')));
  });
}
