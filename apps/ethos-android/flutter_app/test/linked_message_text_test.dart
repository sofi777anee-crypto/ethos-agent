import 'package:ethos_mobile/widgets/linked_message_text.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_markdown_plus/flutter_markdown_plus.dart';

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

  test(
    'localizes Markdown links but leaves inline and fenced code untouched',
    () {
      const url = 'https://youtube.com/watch?v=abc';
      const source = '**شاهد** $url.\n`$url`\n\n```text\n$url\n```';

      final rendered = localizeMarkdownLinks(source, languageCode: 'ar');

      expect(rendered, contains('**شاهد** [يوتيوب]($url).'));
      expect(rendered, contains('`$url`'));
      expect(rendered, contains('```text\n$url\n```'));
    },
  );

  testWidgets(
    'renders Markdown emphasis and lists as formatted selectable text',
    (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: LinkedMessageText(
              text: '# عنوان\n\n**نص عريض** و *مائل*\n\n- عنصر أول\n- عنصر ثان',
              style: const TextStyle(color: Colors.black, fontSize: 16),
              onOpenUrl: (_) async {},
            ),
          ),
        ),
      );

      expect(find.byType(MarkdownBody), findsOneWidget);
      final spans = <TextSpan>[];
      void collect(InlineSpan span) {
        if (span is! TextSpan) return;
        spans.add(span);
        for (final child in span.children ?? const <InlineSpan>[]) {
          collect(child);
        }
      }

      for (final selectable in tester.widgetList<SelectableText>(
        find.byType(SelectableText),
      )) {
        final span = selectable.textSpan;
        if (span != null) collect(span);
      }

      expect(spans.any((span) => span.text == 'عنوان'), isTrue);
      expect(
        spans.any(
          (span) =>
              span.text == 'نص عريض' &&
              span.style?.fontWeight == FontWeight.bold,
        ),
        isTrue,
      );
      expect(
        spans.any((span) => span.text?.contains('عنصر أول') ?? false),
        isTrue,
      );
    },
  );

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
