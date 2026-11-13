class AgentFileReference {
  const AgentFileReference({
    required this.start,
    required this.end,
    required this.path,
  });

  final int start;
  final int end;
  final String path;
}

final _markdownLink = RegExp(r'\[([^\]]+)\]\(([^)\s]+)\)');
final _inlineCode = RegExp(r'`([^`\n]+)`');
final _absoluteOrRelativePath = RegExp(
  r'(?<![A-Za-z0-9])((?:/[A-Za-z0-9_.@~+/-]+|(?:\.{1,2}/)?[A-Za-z0-9_.@~+-]+/)+[A-Za-z0-9_.@~+-]+\.[A-Za-z0-9]{1,12})(?![A-Za-z0-9])',
);
final _bareFileName = RegExp(
  r'(?<![A-Za-z0-9_./-])([A-Za-z0-9_.@+-]+\.[A-Za-z0-9]{1,12})(?![A-Za-z0-9])',
);
final _fileContext = RegExp(
  r'(?:file|output|created|saved|download|path|ملف|الملف|أنشأ|أنشأت|حفظ|مسار|تنزيل)',
  caseSensitive: false,
);

List<AgentFileReference> extractAgentFileReferences(String text) {
  final found = <AgentFileReference>[];

  void add(int start, int end, String rawPath) {
    final path = _normalizeFilePath(rawPath);
    if (path == null ||
        found.any((item) => start < item.end && end > item.start)) {
      return;
    }
    found.add(AgentFileReference(start: start, end: end, path: path));
  }

  final markdownLinks = _markdownLink.allMatches(text).toList();
  for (final match in markdownLinks) {
    final href = match.group(2)!;
    final target = _localFilePathFromLink(href);
    if (target != null) add(match.start, match.end, target);
  }

  for (final match in _inlineCode.allMatches(text)) {
    final target = _normalizeFilePath(match.group(1)!);
    if (target != null) add(match.start, match.end, target);
  }

  for (final match in _absoluteOrRelativePath.allMatches(text)) {
    if (markdownLinks.any(
      (link) => match.start >= link.start && match.start < link.end,
    )) {
      continue;
    }
    add(match.start, match.end, match.group(1)!);
  }

  for (final line in _linesWithOffsets(text)) {
    if (!_fileContext.hasMatch(line.text)) continue;
    for (final match in _bareFileName.allMatches(line.text)) {
      final start = line.start + match.start;
      final end = line.start + match.end;
      if (markdownLinks.any(
        (link) => start >= link.start && start < link.end,
      )) {
        continue;
      }
      add(start, end, match.group(1)!);
    }
  }

  found.sort((first, second) => first.start.compareTo(second.start));
  return found;
}

Iterable<({int start, String text})> _linesWithOffsets(String text) sync* {
  var start = 0;
  for (final line in text.split('\n')) {
    yield (start: start, text: line);
    start += line.length + 1;
  }
}

String? _localFilePathFromLink(String href) {
  if (href.startsWith('file://')) {
    return Uri.tryParse(href)?.toFilePath();
  }
  final uri = Uri.tryParse(href);
  if (uri == null) return null;
  if (!uri.hasScheme &&
      !uri.hasAuthority &&
      uri.path == '/api/files/download' &&
      uri.fragment.isEmpty &&
      uri.queryParameters.keys.every((key) => key == 'path')) {
    return uri.queryParameters['path'];
  }
  if (uri.hasScheme ||
      uri.hasAuthority ||
      uri.query.isNotEmpty ||
      uri.fragment.isNotEmpty) {
    return null;
  }
  return href;
}

String? _normalizeFilePath(String raw) {
  var candidate = raw.trim();
  if (candidate.startsWith('<') && candidate.endsWith('>')) {
    candidate = candidate.substring(1, candidate.length - 1);
  }
  candidate = candidate.replaceAll(RegExp(r'[.,;:!?]+$'), '');
  if (candidate.isEmpty ||
      candidate.contains('\n') ||
      candidate.contains('\u0000')) {
    return null;
  }
  final uri = Uri.tryParse(candidate);
  if (uri != null && (uri.hasScheme || uri.hasAuthority)) return null;
  if (!RegExp(r'\.[A-Za-z0-9]{1,12}$').hasMatch(candidate)) return null;
  return candidate;
}
