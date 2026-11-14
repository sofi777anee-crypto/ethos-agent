import 'package:flutter/material.dart';

import '../services/mobile_chat_models.dart';
import '../services/mobile_runtime_controller.dart';
import 'agent_file_references.dart';
import 'linked_message_text.dart';

class AgentAssistantContent extends StatelessWidget {
  const AgentAssistantContent({
    required this.text,
    required this.style,
    required this.onOpenUrl,
    required this.controller,
    this.streaming = false,
    this.artifactPaths = const [],
    super.key,
  });

  final String text;
  final TextStyle style;
  final Future<void> Function(String url) onOpenUrl;
  final MobileRuntimeController controller;
  final bool streaming;
  final List<String> artifactPaths;

  @override
  Widget build(BuildContext context) {
    final parsedReferences = streaming
        ? const <AgentFileReference>[]
        : extractAgentFileReferences(text);
    final uniqueArtifactPaths = artifactPaths
        .where((path) => path.trim().isNotEmpty)
        .toSet()
        .toList(growable: false);
    final artifactNames = uniqueArtifactPaths
        .map((path) => path.replaceAll('\\', '/').split('/').last.toLowerCase())
        .toSet();
    final references = parsedReferences
        .where(
          (reference) =>
              !uniqueArtifactPaths.contains(reference.path) &&
              !artifactNames.contains(
                reference.path
                    .replaceAll('\\', '/')
                    .split('/')
                    .last
                    .toLowerCase(),
              ),
        )
        .toList(growable: false);
    if (references.isEmpty && uniqueArtifactPaths.isEmpty) {
      return LinkedMessageText(text: text, style: style, onOpenUrl: onOpenUrl);
    }
    final children = <Widget>[];
    var cursor = 0;
    for (final reference in references) {
      if (reference.start > cursor) {
        final segment = text.substring(cursor, reference.start);
        if (segment.trim().isNotEmpty) {
          children.add(
            LinkedMessageText(
              text: segment,
              style: style,
              onOpenUrl: onOpenUrl,
            ),
          );
        }
      }
      children.add(AgentFileCard(path: reference.path, controller: controller));
      cursor = reference.end;
    }
    if (cursor < text.length && text.substring(cursor).trim().isNotEmpty) {
      children.add(
        LinkedMessageText(
          text: text.substring(cursor),
          style: style,
          onOpenUrl: onOpenUrl,
        ),
      );
    }
    for (final path in uniqueArtifactPaths) {
      children.add(AgentFileCard(path: path, controller: controller));
    }
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: children,
    );
  }
}

class AgentFileCard extends StatefulWidget {
  const AgentFileCard({
    required this.path,
    required this.controller,
    super.key,
  });

  final String path;
  final MobileRuntimeController controller;

  @override
  State<AgentFileCard> createState() => _AgentFileCardState();
}

class _AgentFileCardState extends State<AgentFileCard> {
  late Future<MobileAgentFile> _metadata;

  @override
  void initState() {
    super.initState();
    _metadata = widget.controller.getAgentFileMetadata(widget.path);
  }

  @override
  void didUpdateWidget(covariant AgentFileCard oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.path != widget.path ||
        oldWidget.controller != widget.controller) {
      _metadata = widget.controller.getAgentFileMetadata(widget.path);
    }
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<MobileAgentFile>(
      future: _metadata,
      builder: (context, snapshot) {
        final metadata = snapshot.data;
        final name = metadata?.name ?? _fallbackName(widget.path);
        final palette = _filePalette(name);
        return Padding(
          padding: const EdgeInsets.symmetric(vertical: 5),
          child: Material(
            color: Colors.white,
            borderRadius: BorderRadius.circular(20),
            child: InkWell(
              key: Key('agent-file-card-${widget.path}'),
              borderRadius: BorderRadius.circular(20),
              onTap: metadata == null
                  ? null
                  : () => Navigator.of(context).push(
                      MaterialPageRoute<void>(
                        builder: (_) => AgentFilePreviewScreen(
                          file: metadata,
                          controller: widget.controller,
                        ),
                      ),
                    ),
              child: Container(
                constraints: const BoxConstraints(minHeight: 78),
                padding: const EdgeInsets.symmetric(
                  horizontal: 14,
                  vertical: 11,
                ),
                decoration: BoxDecoration(
                  border: Border.all(color: const Color(0xFFE7E7E7)),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Directionality(
                  textDirection: TextDirection.rtl,
                  child: Row(
                    children: [
                      _FileTypeIcon(palette: palette, size: 42),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              name,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                color: Color(0xFF262626),
                                fontSize: 15,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                            const SizedBox(height: 3),
                            Text(
                              snapshot.hasError
                                  ? 'تعذر الوصول إلى الملف'
                                  : metadata == null
                                  ? 'جار تجهيز الملف…'
                                  : '${_fileKindLabel(name)} · ${_formatFileSize(metadata.size)}',
                              style: const TextStyle(
                                color: Color(0xFF858585),
                                fontSize: 12,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}

class AgentFilePreviewScreen extends StatefulWidget {
  const AgentFilePreviewScreen({
    required this.file,
    required this.controller,
    super.key,
  });

  final MobileAgentFile file;
  final MobileRuntimeController controller;

  @override
  State<AgentFilePreviewScreen> createState() => _AgentFilePreviewScreenState();
}

class _AgentFilePreviewScreenState extends State<AgentFilePreviewScreen> {
  late final Future<MobileAgentFilePreview> _preview = widget.controller
      .readAgentFilePreview(widget.file.path);
  bool _actionInProgress = false;

  Future<void> _runFileAction(
    Future<void> Function(String) action,
    String done,
  ) async {
    if (_actionInProgress) return;
    setState(() => _actionInProgress = true);
    try {
      await action(widget.file.path);
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(done)));
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('تعذر تنفيذ الإجراء على الملف.')),
        );
      }
    } finally {
      if (mounted) setState(() => _actionInProgress = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final palette = _filePalette(widget.file.name);
    final codeLike = _isCodeLikeFile(widget.file.name);
    return Directionality(
      textDirection: TextDirection.rtl,
      child: Scaffold(
        backgroundColor: const Color(0xFFF7F7F7),
        body: SafeArea(
          child: Column(
            children: [
              SizedBox(
                height: 58,
                child: Row(
                  children: [
                    IconButton(
                      tooltip: 'رجوع',
                      onPressed: () => Navigator.of(context).maybePop(),
                      icon: const Icon(Icons.chevron_right_rounded, size: 28),
                    ),
                    Expanded(
                      child: Text(
                        widget.file.name,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontSize: 17,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                    IconButton(
                      tooltip: 'مشاركة الملف',
                      onPressed: _actionInProgress
                          ? null
                          : () => _runFileAction(
                              widget.controller.shareAgentFile,
                              'اختر التطبيق الذي تريد مشاركة الملف معه.',
                            ),
                      icon: const Icon(Icons.ios_share_rounded, size: 24),
                    ),
                    IconButton(
                      tooltip: 'تنزيل الملف',
                      onPressed: _actionInProgress
                          ? null
                          : () => _runFileAction(
                              widget.controller.downloadAgentFile,
                              'أُضيف الملف إلى التنزيلات.',
                            ),
                      icon: const Icon(Icons.download_outlined, size: 25),
                    ),
                  ],
                ),
              ),
              Expanded(
                child: FutureBuilder<MobileAgentFilePreview>(
                  future: _preview,
                  builder: (context, snapshot) {
                    if (snapshot.connectionState == ConnectionState.waiting) {
                      return const Center(child: CircularProgressIndicator());
                    }
                    if (snapshot.hasError || !snapshot.hasData) {
                      return Center(
                        child: Padding(
                          padding: const EdgeInsets.all(28),
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              _FileTypeIcon(palette: palette, size: 58),
                              const SizedBox(height: 14),
                              Text(
                                'لا تتوفر معاينة لهذا النوع من الملفات.',
                                textAlign: TextAlign.center,
                                style: TextStyle(color: Colors.grey.shade700),
                              ),
                              const SizedBox(height: 6),
                              Text(
                                '${_fileKindLabel(widget.file.name)} · ${_formatFileSize(widget.file.size)}',
                                style: TextStyle(
                                  color: Colors.grey.shade600,
                                  fontSize: 12,
                                ),
                              ),
                            ],
                          ),
                        ),
                      );
                    }
                    final preview = snapshot.data!;
                    return ListView(
                      padding: const EdgeInsets.fromLTRB(24, 36, 24, 24),
                      children: [
                        SelectableText(
                          preview.text,
                          textAlign: codeLike
                              ? TextAlign.left
                              : TextAlign.right,
                          textDirection: codeLike
                              ? TextDirection.ltr
                              : TextDirection.rtl,
                          style: TextStyle(
                            color: const Color(0xFF3E3E3E),
                            fontSize: codeLike ? 14 : 16,
                            height: codeLike ? 1.55 : 1.8,
                            fontFamily: codeLike ? 'monospace' : null,
                          ),
                        ),
                        if (preview.truncated) ...[
                          const SizedBox(height: 18),
                          const Text(
                            'المعاينة محدودة لأول 512 كيلوبايت. نزّل الملف لعرضه كاملاً.',
                            textAlign: TextAlign.right,
                            style: TextStyle(
                              color: Color(0xFF777777),
                              fontSize: 12,
                            ),
                          ),
                        ],
                      ],
                    );
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _FileTypeIcon extends StatelessWidget {
  const _FileTypeIcon({required this.palette, required this.size});

  final _FilePalette palette;
  final double size;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        color: palette.background,
        borderRadius: BorderRadius.circular(10),
      ),
      child: Icon(palette.icon, color: palette.foreground, size: size * .61),
    );
  }
}

class _FilePalette {
  const _FilePalette(this.icon, this.foreground, this.background);
  final IconData icon;
  final Color foreground;
  final Color background;
}

_FilePalette _filePalette(String name) {
  final ext = name.contains('.') ? name.split('.').last.toLowerCase() : '';
  return switch (ext) {
    'pdf' => const _FilePalette(
      Icons.picture_as_pdf_rounded,
      Color(0xFFD84848),
      Color(0xFFFFE9E9),
    ),
    'doc' || 'docx' || 'rtf' => const _FilePalette(
      Icons.description_rounded,
      Color(0xFF3975D5),
      Color(0xFFEAF1FF),
    ),
    'xls' || 'xlsx' || 'csv' => const _FilePalette(
      Icons.table_chart_rounded,
      Color(0xFF27936A),
      Color(0xFFE6F6ED),
    ),
    'ppt' || 'pptx' => const _FilePalette(
      Icons.slideshow_rounded,
      Color(0xFFD67836),
      Color(0xFFFFF0E4),
    ),
    'png' || 'jpg' || 'jpeg' || 'gif' || 'webp' || 'svg' => const _FilePalette(
      Icons.image_rounded,
      Color(0xFF8158C8),
      Color(0xFFF0EAFE),
    ),
    'zip' || 'gz' || 'tar' || '7z' => const _FilePalette(
      Icons.folder_zip_rounded,
      Color(0xFF7B6A47),
      Color(0xFFF3F0E7),
    ),
    'mp3' || 'wav' || 'ogg' || 'm4a' => const _FilePalette(
      Icons.audio_file_rounded,
      Color(0xFF8B55A7),
      Color(0xFFF5EAF8),
    ),
    'mp4' || 'mov' || 'webm' => const _FilePalette(
      Icons.video_file_rounded,
      Color(0xFFB45175),
      Color(0xFFFFECF2),
    ),
    'json' || 'yaml' || 'yml' || 'toml' || 'xml' => const _FilePalette(
      Icons.data_object_rounded,
      Color(0xFF417E9C),
      Color(0xFFE7F4F9),
    ),
    'txt' || 'md' || 'log' => const _FilePalette(
      Icons.article_rounded,
      Color(0xFF4E7FD6),
      Color(0xFFE8F0FF),
    ),
    _ => const _FilePalette(
      Icons.insert_drive_file_rounded,
      Color(0xFF667085),
      Color(0xFFF0F1F3),
    ),
  };
}

String _fileKindLabel(String name) {
  final ext = name.contains('.') ? name.split('.').last.toLowerCase() : '';
  return switch (ext) {
    'txt' || 'md' || 'log' => 'نص',
    'pdf' => 'PDF',
    'doc' || 'docx' || 'rtf' => 'مستند',
    'xls' || 'xlsx' || 'csv' => 'جدول بيانات',
    'ppt' || 'pptx' => 'عرض تقديمي',
    'png' || 'jpg' || 'jpeg' || 'gif' || 'webp' || 'svg' => 'صورة',
    'zip' || 'gz' || 'tar' || '7z' => 'ملف مضغوط',
    'mp3' || 'wav' || 'ogg' || 'm4a' => 'صوت',
    'mp4' || 'mov' || 'webm' => 'فيديو',
    'json' || 'yaml' || 'yml' || 'toml' || 'xml' => 'بيانات',
    _ => ext.isEmpty ? 'ملف' : ext.toUpperCase(),
  };
}

String _fallbackName(String path) {
  final uri = Uri.tryParse(path);
  final candidate = uri?.queryParameters['path'] ?? path;
  return candidate.split('/').last.isEmpty
      ? 'ملف الوكيل'
      : candidate.split('/').last;
}

bool _isCodeLikeFile(String name) {
  final extension = name.contains('.')
      ? name.split('.').last.toLowerCase()
      : '';
  return const {
    'c',
    'cpp',
    'css',
    'go',
    'h',
    'hpp',
    'html',
    'java',
    'js',
    'jsx',
    'json',
    'kt',
    'lua',
    'mjs',
    'py',
    'rb',
    'rs',
    'sh',
    'sql',
    'toml',
    'ts',
    'tsx',
    'xml',
    'yaml',
    'yml',
  }.contains(extension);
}

String _formatFileSize(int bytes) {
  if (bytes < 1024) return '$bytes B';
  if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
  return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
}
