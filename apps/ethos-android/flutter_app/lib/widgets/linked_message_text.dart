import 'dart:async';

import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';

class ChatLinkSegment {
  const ChatLinkSegment({required this.text, this.uri, this.displayText});

  final String text;
  final Uri? uri;
  final String? displayText;

  bool get isLink => uri != null;
}

const _siteNames = <String, Map<String, String>>{
  'youtube.com': {'ar': 'يوتيوب', 'en': 'YouTube'},
  'youtu.be': {'ar': 'يوتيوب', 'en': 'YouTube'},
  'google.com': {'ar': 'غوغل', 'en': 'Google'},
  'github.com': {'ar': 'GitHub', 'en': 'GitHub'},
  'instagram.com': {'ar': 'إنستغرام', 'en': 'Instagram'},
  'facebook.com': {'ar': 'فيسبوك', 'en': 'Facebook'},
  'x.com': {'ar': 'إكس', 'en': 'X'},
  'twitter.com': {'ar': 'إكس', 'en': 'X'},
  'tiktok.com': {'ar': 'تيك توك', 'en': 'TikTok'},
  'wikipedia.org': {'ar': 'ويكيبيديا', 'en': 'Wikipedia'},
  'reddit.com': {'ar': 'ريديت', 'en': 'Reddit'},
  'linkedin.com': {'ar': 'لينكدإن', 'en': 'LinkedIn'},
  'openai.com': {'ar': 'أوبن إيه آي', 'en': 'OpenAI'},
};

final _urlPattern = RegExp(
  r'\[[^\]]+\]\((https?://[^\s)]+)\)|https?://[^\s<>"“”«»]+',
  caseSensitive: false,
);
const _trailingPunctuation = '.,!?;:،؛؟)]}»\'"';

List<ChatLinkSegment> parseChatLinkSegments(
  String text, {
  required String languageCode,
}) {
  final segments = <ChatLinkSegment>[];
  var cursor = 0;

  for (final match in _urlPattern.allMatches(text)) {
    final markdownUrl = match.group(1);
    var end = match.end;
    if (markdownUrl == null) {
      while (end > match.start &&
          _trailingPunctuation.contains(text[end - 1])) {
        end--;
      }
    }
    if (end <= match.start || match.start < cursor) continue;

    final rawUrl = markdownUrl ?? text.substring(match.start, end);
    final uri = Uri.tryParse(rawUrl);
    if (!_isSafeHttpUri(uri)) continue;

    if (match.start > cursor) {
      segments.add(ChatLinkSegment(text: text.substring(cursor, match.start)));
    }
    segments.add(
      ChatLinkSegment(
        text: rawUrl,
        uri: uri,
        displayText: siteNameForUri(uri!, languageCode: languageCode),
      ),
    );
    cursor = end;
  }

  if (cursor < text.length) {
    segments.add(ChatLinkSegment(text: text.substring(cursor)));
  }
  if (segments.isEmpty && text.isNotEmpty) {
    segments.add(ChatLinkSegment(text: text));
  }
  return segments;
}

String siteNameForUri(Uri uri, {required String languageCode}) {
  final host = uri.host.toLowerCase().replaceFirst(RegExp(r'^www\.'), '');
  final language = languageCode.toLowerCase().split('-').first;
  final matches =
      _siteNames.entries
          .where((entry) => host == entry.key || host.endsWith('.${entry.key}'))
          .toList()
        ..sort((a, b) => b.key.length.compareTo(a.key.length));
  if (matches.isNotEmpty) {
    final names = matches.first.value;
    return names[language] ?? names['en']!;
  }
  return host;
}

bool _isSafeHttpUri(Uri? uri) {
  if (uri == null) return false;
  final scheme = uri.scheme.toLowerCase();
  return (scheme == 'http' || scheme == 'https') &&
      uri.host.isNotEmpty &&
      uri.userInfo.isEmpty;
}

class LinkedMessageText extends StatefulWidget {
  const LinkedMessageText({
    required this.text,
    required this.style,
    required this.onOpenUrl,
    this.textAlign = TextAlign.start,
    super.key,
  });

  final String text;
  final TextStyle style;
  final Future<void> Function(String url) onOpenUrl;
  final TextAlign textAlign;

  @override
  State<LinkedMessageText> createState() => _LinkedMessageTextState();
}

class _LinkedMessageTextState extends State<LinkedMessageText> {
  final _recognizers = <TapGestureRecognizer>[];

  void _disposeRecognizers() {
    for (final recognizer in _recognizers) {
      recognizer.dispose();
    }
    _recognizers.clear();
  }

  @override
  void dispose() {
    _disposeRecognizers();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    _disposeRecognizers();
    final languageCode = Localizations.localeOf(context).languageCode;
    final spans = <InlineSpan>[];
    for (final segment in parseChatLinkSegments(
      widget.text,
      languageCode: languageCode,
    )) {
      final uri = segment.uri;
      if (uri == null) {
        spans.add(TextSpan(text: segment.text));
        continue;
      }
      final recognizer = TapGestureRecognizer()
        ..onTap = () => unawaited(widget.onOpenUrl(uri.toString()));
      _recognizers.add(recognizer);
      spans.add(
        TextSpan(
          text: segment.displayText,
          style: const TextStyle(
            color: Color(0xFF1976D2),
            decoration: TextDecoration.underline,
            decorationColor: Color(0xFF1976D2),
          ),
          recognizer: recognizer,
        ),
      );
    }

    return SelectableText.rich(
      TextSpan(style: widget.style, children: spans),
      textAlign: widget.textAlign,
    );
  }
}
