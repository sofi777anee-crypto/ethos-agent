import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_markdown_plus/flutter_markdown_plus.dart';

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
final _explicitMarkdownLinkPattern = RegExp(
  r'\[[^\]]+\]\((https?://[^\s)]+)(?:\s+[^)]*)?\)',
  caseSensitive: false,
);
final _bareUrlPattern = RegExp(r'https?://[^\s<>"“”«»]+', caseSensitive: false);
final _inlineCodePattern = RegExp(r'(`+)(.+?)\1');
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

/// Rewrites HTTP(S) links to localized Markdown links while preserving Markdown
/// syntax and leaving fenced and inline code untouched.
String localizeMarkdownLinks(String text, {required String languageCode}) {
  final lines = text.split('\n');
  final output = StringBuffer();
  var inFence = false;
  String? fenceCharacter;

  for (var index = 0; index < lines.length; index++) {
    final line = lines[index];
    final fence = RegExp(r'^\s*(`{3,}|~{3,})').firstMatch(line);
    if (fence != null) {
      final character = fence.group(1)![0];
      if (!inFence) {
        inFence = true;
        fenceCharacter = character;
      } else if (character == fenceCharacter) {
        inFence = false;
        fenceCharacter = null;
      }
      output.write(line);
    } else if (inFence) {
      output.write(line);
    } else {
      output.write(_localizeOutsideInlineCode(line, languageCode));
    }
    if (index < lines.length - 1) output.write('\n');
  }
  return output.toString();
}

String _localizeOutsideInlineCode(String line, String languageCode) {
  final matches = _inlineCodePattern.allMatches(line).toList();
  if (matches.isEmpty) return _localizeLinksInPlainMarkdown(line, languageCode);

  final output = StringBuffer();
  var cursor = 0;
  for (final match in matches) {
    output.write(
      _localizeLinksInPlainMarkdown(
        line.substring(cursor, match.start),
        languageCode,
      ),
    );
    output.write(match.group(0));
    cursor = match.end;
  }
  output.write(
    _localizeLinksInPlainMarkdown(line.substring(cursor), languageCode),
  );
  return output.toString();
}

String _localizeLinksInPlainMarkdown(String text, String languageCode) {
  final replacements = <({int start, int end, String value})>[];
  final explicitLinks = _explicitMarkdownLinkPattern.allMatches(text).toList();
  final explicitRanges = <(int, int)>[];

  for (final match in explicitLinks) {
    final url = match.group(1)!;
    final uri = Uri.tryParse(url);
    if (!_isSafeHttpUri(uri)) continue;
    explicitRanges.add((match.start, match.end));
    final title = siteNameForUri(uri!, languageCode: languageCode);
    replacements.add((
      start: match.start,
      end: match.end,
      value: '[$title]($url)',
    ));
  }

  for (final match in _bareUrlPattern.allMatches(text)) {
    if (explicitRanges.any(
      (range) => match.start >= range.$1 && match.start < range.$2,
    )) {
      continue;
    }
    var end = match.end;
    while (end > match.start && _trailingPunctuation.contains(text[end - 1])) {
      end--;
    }
    if (end <= match.start) continue;

    final url = text.substring(match.start, end);
    final uri = Uri.tryParse(url);
    if (!_isSafeHttpUri(uri)) continue;
    final title = siteNameForUri(uri!, languageCode: languageCode);
    replacements.add((start: match.start, end: end, value: '[$title]($url)'));
  }

  replacements.sort((a, b) => b.start.compareTo(a.start));
  var result = text;
  for (final replacement in replacements) {
    result = result.replaceRange(
      replacement.start,
      replacement.end,
      replacement.value,
    );
  }
  return result;
}

bool _isSafeHttpUri(Uri? uri) {
  if (uri == null) return false;
  final scheme = uri.scheme.toLowerCase();
  return (scheme == 'http' || scheme == 'https') &&
      uri.host.isNotEmpty &&
      uri.userInfo.isEmpty;
}

class LinkedMessageText extends StatelessWidget {
  const LinkedMessageText({
    required this.text,
    required this.style,
    required this.onOpenUrl,
    super.key,
  });

  final String text;
  final TextStyle style;
  final Future<void> Function(String url) onOpenUrl;

  @override
  Widget build(BuildContext context) {
    final languageCode = Localizations.localeOf(context).languageCode;
    final theme = Theme.of(context);
    final baseStyle = style.copyWith(
      color: style.color ?? theme.colorScheme.onSurface,
    );
    final markdownStyle = MarkdownStyleSheet.fromTheme(theme).copyWith(
      p: baseStyle,
      pPadding: EdgeInsets.zero,
      h1: baseStyle.copyWith(
        fontSize: (baseStyle.fontSize ?? 14) + 8,
        fontWeight: FontWeight.bold,
      ),
      h1Padding: const EdgeInsets.only(bottom: 6),
      h2: baseStyle.copyWith(
        fontSize: (baseStyle.fontSize ?? 14) + 5,
        fontWeight: FontWeight.bold,
      ),
      h2Padding: const EdgeInsets.only(bottom: 4),
      h3: baseStyle.copyWith(
        fontSize: (baseStyle.fontSize ?? 14) + 2,
        fontWeight: FontWeight.bold,
      ),
      h3Padding: const EdgeInsets.only(bottom: 2),
      strong: baseStyle.copyWith(fontWeight: FontWeight.bold),
      em: baseStyle.copyWith(fontStyle: FontStyle.italic),
      a: const TextStyle(
        color: Color(0xFF1976D2),
        decoration: TextDecoration.underline,
        decorationColor: Color(0xFF1976D2),
      ),
      code: TextStyle(
        color: baseStyle.color,
        fontFamily: 'monospace',
        backgroundColor: theme.colorScheme.surfaceContainerHighest,
      ),
      codeblockPadding: const EdgeInsets.all(10),
      codeblockDecoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(8),
      ),
    );

    return MarkdownBody(
      data: localizeMarkdownLinks(text, languageCode: languageCode),
      selectable: true,
      softLineBreak: true,
      styleSheet: markdownStyle,
      onTapLink: (_, href, _) {
        final uri = Uri.tryParse(href ?? '');
        if (_isSafeHttpUri(uri)) unawaited(onOpenUrl(uri.toString()));
      },
    );
  }
}
