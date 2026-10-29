import 'package:ethos_mobile/widgets/linked_message_text.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('parseChatLinkSegments', () {
    test(
      'shows a localized site name and preserves surrounding Arabic text',
      () {
        const url = 'https://www.youtube.com/watch?v=abc';
        final segments = parseChatLinkSegments(
          'شاهد على $url الآن.',
          languageCode: 'ar',
        );

        expect(
          segments.map(
            (segment) => segment.isLink ? segment.displayText : segment.text,
          ),
          ['شاهد على ', 'يوتيوب', ' الآن.'],
        );
        expect(segments[1].text, url);
        expect(segments[1].uri?.toString(), url);
      },
    );

    test('uses the selected language for known sites', () {
      final arabic = parseChatLinkSegments(
        'https://youtu.be/clip',
        languageCode: 'ar',
      );
      final english = parseChatLinkSegments(
        'https://youtu.be/clip',
        languageCode: 'en',
      );

      expect(arabic.single.displayText, 'يوتيوب');
      expect(english.single.displayText, 'YouTube');
    });

    test('uses only the host for unknown websites and removes www', () {
      final segments = parseChatLinkSegments(
        'https://www.example.org/path?q=1#part',
        languageCode: 'ar',
      );

      expect(segments.single.displayText, 'example.org');
      expect(segments.single.text, 'https://www.example.org/path?q=1#part');
    });

    test('keeps trailing punctuation outside the clickable URL', () {
      const url = 'https://github.com/ethos/agent';
      final segments = parseChatLinkSegments(
        'الرابط ($url).',
        languageCode: 'ar',
      );

      expect(segments[1].text, url);
      expect(segments[1].displayText, 'GitHub');
      expect(segments.last.text, ').');
    });

    test('replaces Markdown link syntax with only the localized site name', () {
      final segments = parseChatLinkSegments(
        'شاهد [رابط الفيديو](https://youtube.com/watch?v=abc) الآن',
        languageCode: 'ar',
      );

      expect(
        segments.map(
          (segment) => segment.isLink ? segment.displayText : segment.text,
        ),
        ['شاهد ', 'يوتيوب', ' الآن'],
      );
    });

    test('does not linkify user-info URLs or non-HTTP schemes', () {
      const unsafe = 'https://user:secret@example.org/path';
      final userInfo = parseChatLinkSegments(unsafe, languageCode: 'en');
      final javascript = parseChatLinkSegments(
        'javascript:alert(1)',
        languageCode: 'en',
      );

      expect(userInfo.every((segment) => !segment.isLink), isTrue);
      expect(javascript.every((segment) => !segment.isLink), isTrue);
    });
  });

  testWidgets('tapping the localized site name opens the original HTTPS URL', (
    tester,
  ) async {
    String? openedUrl;
    const url = 'https://www.youtube.com/watch?v=abc';
    await tester.pumpWidget(
      MaterialApp(
        locale: const Locale('ar'),
        supportedLocales: const [Locale('ar'), Locale('en')],
        localizationsDelegates: const [
          GlobalMaterialLocalizations.delegate,
          GlobalCupertinoLocalizations.delegate,
          GlobalWidgetsLocalizations.delegate,
        ],
        home: Scaffold(
          body: LinkedMessageText(
            text: 'افتح $url',
            style: const TextStyle(color: Colors.black),
            onOpenUrl: (value) async => openedUrl = value,
          ),
        ),
      ),
    );

    final selectable = tester.widget<SelectableText>(
      find.byType(SelectableText),
    );
    final rootSpan = selectable.textSpan!;
    final linkSpan = rootSpan.children!.whereType<TextSpan>().firstWhere(
      (span) => span.text == 'يوتيوب',
    );
    expect(linkSpan.style?.color, const Color(0xFF1976D2));
    expect(linkSpan.style?.decoration, TextDecoration.underline);
    (linkSpan.recognizer as TapGestureRecognizer).onTap!.call();
    await tester.pump();

    expect(openedUrl, url);
  });
}
