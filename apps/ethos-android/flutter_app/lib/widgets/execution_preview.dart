import 'package:flutter/material.dart';

import '../services/mobile_chat_models.dart';
import '../services/mobile_runtime_controller.dart';

const _canvas = Color(0xFFF5F5F5);
const _ink = Color(0xFF303033);
const _muted = Color(0xFF8E9093);
const _line = Color(0xFFE0E1E2);
const _green = Color(0xFF62A775);

class ExecutionPreview extends StatelessWidget {
  const ExecutionPreview({required this.controller, super.key});

  final MobileRuntimeController controller;

  List<ChatToolProgress> get tools => controller.tools;
  bool get thinking => controller.typing || controller.busy;

  ChatToolProgress? get _active {
    for (final tool in tools.reversed) {
      if (tool.running) return tool;
    }
    return tools.isEmpty ? null : tools.last;
  }

  @override
  Widget build(BuildContext context) {
    final active = _active;
    final headline = active == null
        ? 'يفكر الوكيل…'
        : _activityText(active, active.running);
    final icon = active == null
        ? Icons.auto_awesome_outlined
        : _activityIcon(active);
    return Padding(
      padding: const EdgeInsets.fromLTRB(4, 0, 4, 8),
      child: Material(
        color: const Color(0xFFF7F7F7),
        borderRadius: BorderRadius.circular(16),
        child: InkWell(
          key: const Key('execution-preview-mini'),
          borderRadius: BorderRadius.circular(16),
          onTap: () => showModalBottomSheet<void>(
            context: context,
            isScrollControlled: true,
            useSafeArea: true,
            enableDrag: true,
            isDismissible: true,
            backgroundColor: Colors.transparent,
            barrierColor: const Color(0x66000000),
            builder: (_) => _ExecutionPreviewSheet(controller: controller),
          ),
          child: Container(
            height: 54,
            padding: const EdgeInsetsDirectional.fromSTEB(12, 7, 10, 7),
            decoration: BoxDecoration(
              border: Border.all(color: _line),
              borderRadius: BorderRadius.circular(16),
            ),
            child: Row(
              children: [
                _ActivityIcon(icon: icon, size: 34),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          const Text(
                            'معاينة التنفيذ',
                            style: TextStyle(
                              color: _ink,
                              fontWeight: FontWeight.w600,
                              fontSize: 12,
                            ),
                          ),
                          const SizedBox(width: 6),
                          if (thinking || (active?.running ?? false))
                            const _LiveDot(),
                        ],
                      ),
                      const SizedBox(height: 2),
                      Text(
                        'مباشر · $headline',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        textDirection: TextDirection.rtl,
                        style: const TextStyle(color: _muted, fontSize: 11),
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: 6),
                const Icon(Icons.open_in_full_rounded, size: 17, color: _muted),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _ExecutionPreviewSheet extends StatefulWidget {
  const _ExecutionPreviewSheet({required this.controller});

  final MobileRuntimeController controller;

  @override
  State<_ExecutionPreviewSheet> createState() => _ExecutionPreviewSheetState();
}

class _ExecutionPreviewSheetState extends State<_ExecutionPreviewSheet> {
  int _selected = 0;
  int _seenToolCount = 0;
  bool _followLatest = true;
  double _dismissDragDistance = 0;

  List<ChatToolProgress> get tools => widget.controller.tools;
  bool get thinking => widget.controller.typing || widget.controller.busy;

  ChatToolProgress? get _active {
    for (final tool in tools.reversed) {
      if (tool.running) return tool;
    }
    return tools.isEmpty ? null : tools.last;
  }

  void _move(int delta) {
    if (tools.isEmpty) return;
    setState(() {
      _followLatest = false;
      _selected = (_selected + delta).clamp(0, tools.length - 1);
    });
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, _) => _buildLiveSheet(context),
    );
  }

  Widget _buildLiveSheet(BuildContext context) {
    if (_followLatest && tools.length != _seenToolCount) {
      _seenToolCount = tools.length;
      _selected = tools.isEmpty ? 0 : tools.length - 1;
    }
    final current = tools.isEmpty
        ? null
        : tools[_selected.clamp(0, tools.length - 1)];
    final active = _active;
    final shown = current ?? active;
    final isRunning = shown?.running ?? thinking;
    final title = shown == null
        ? 'جارٍ التفكير'
        : _activityText(shown, isRunning);
    final body = _previewBody(shown, thinking);
    final doneCount = tools.where((tool) => !tool.running).length;
    final progress = tools.isEmpty
        ? (thinking ? 0.08 : 0.0)
        : doneCount / tools.length;

    return FractionallySizedBox(
      heightFactor: .94,
      child: Container(
        key: const Key('execution-preview-sheet'),
        clipBehavior: Clip.antiAlias,
        decoration: const BoxDecoration(
          color: _canvas,
          borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
        ),
        child: Column(
          children: [
            GestureDetector(
              key: const Key('execution-preview-drag-handle'),
              behavior: HitTestBehavior.opaque,
              onVerticalDragUpdate: (details) {
                if (details.delta.dy > 0) {
                  _dismissDragDistance += details.delta.dy;
                }
              },
              onVerticalDragEnd: (details) {
                final shouldDismiss =
                    _dismissDragDistance >= 72 ||
                    (details.primaryVelocity ?? 0) >= 300;
                _dismissDragDistance = 0;
                if (shouldDismiss) Navigator.of(context).maybePop();
              },
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Container(
                  width: 38,
                  height: 4,
                  decoration: BoxDecoration(
                    color: const Color(0xFFCECFD0),
                    borderRadius: BorderRadius.circular(4),
                  ),
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(18, 18, 18, 12),
              child: Row(
                children: [
                  _sourceSelector(shown),
                  const Spacer(),
                  const Text(
                    'Ethos',
                    style: TextStyle(
                      fontSize: 19,
                      fontWeight: FontWeight.w600,
                      color: _ink,
                    ),
                  ),
                  const SizedBox(width: 5),
                  const Text(
                    'كمبيوتر',
                    style: TextStyle(fontSize: 19, color: _ink),
                  ),
                  const Spacer(),
                  IconButton(
                    key: const Key('execution-preview-close'),
                    tooltip: 'إغلاق المعاينة',
                    onPressed: () => Navigator.of(context).maybePop(),
                    icon: const Icon(
                      Icons.close_rounded,
                      size: 28,
                      color: _ink,
                    ),
                  ),
                ],
              ),
            ),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(18, 4, 18, 12),
                child: Container(
                  width: double.infinity,
                  decoration: BoxDecoration(
                    color: Colors.white,
                    border: Border.all(color: _line),
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Column(
                    children: [
                      Container(
                        height: 42,
                        alignment: Alignment.center,
                        decoration: const BoxDecoration(
                          border: Border(bottom: BorderSide(color: _line)),
                        ),
                        child: Text(
                          _activityKind(shown),
                          style: const TextStyle(color: _muted, fontSize: 14),
                        ),
                      ),
                      Expanded(
                        child: SingleChildScrollView(
                          padding: const EdgeInsets.all(18),
                          child: Align(
                            alignment: Alignment.topRight,
                            child: SelectableText(
                              body,
                              key: const Key('execution-preview-live-content'),
                              textDirection: TextDirection.rtl,
                              textAlign: TextAlign.right,
                              style: TextStyle(
                                color: isRunning ? _ink : _muted,
                                fontSize: 15,
                                height: 1.55,
                              ),
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(26, 6, 26, 4),
              child: Row(
                children: [
                  _ActivityIcon(icon: _activityIcon(shown), size: 40),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.end,
                      children: [
                        Text(
                          title,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          textDirection: TextDirection.rtl,
                          style: const TextStyle(fontSize: 14, color: _ink),
                        ),
                        Text(
                          isRunning ? 'جارٍ التنفيذ الآن' : 'اكتملت هذه الخطوة',
                          style: const TextStyle(fontSize: 12, color: _muted),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 22),
              child: SliderTheme(
                data: SliderTheme.of(context).copyWith(
                  trackHeight: 7,
                  activeTrackColor: const Color(0xFFD8D9DA),
                  inactiveTrackColor: const Color(0xFFE9E9EA),
                  thumbColor: _muted,
                  overlayColor: _muted.withValues(alpha: .12),
                  thumbShape: const RoundSliderThumbShape(
                    enabledThumbRadius: 11,
                  ),
                ),
                child: Slider(
                  key: const Key('execution-preview-progress'),
                  value: progress.clamp(0.0, 1.0),
                  onChanged: null,
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(32, 2, 32, 22),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  IconButton(
                    key: const Key('execution-preview-previous'),
                    onPressed: _selected > 0 ? () => _move(-1) : null,
                    icon: const Icon(Icons.skip_previous_rounded, size: 36),
                  ),
                  Container(
                    constraints: const BoxConstraints(minWidth: 160),
                    padding: const EdgeInsets.symmetric(
                      horizontal: 18,
                      vertical: 10,
                    ),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      border: Border.all(color: _line),
                      borderRadius: BorderRadius.circular(28),
                    ),
                    child: Text(
                      tools.isEmpty
                          ? 'جارٍ تنفيذ الطلب'
                          : 'الخطوة ${_selected + 1} من ${tools.length}',
                      textAlign: TextAlign.center,
                      style: const TextStyle(color: _muted, fontSize: 14),
                    ),
                  ),
                  IconButton(
                    key: const Key('execution-preview-next'),
                    onPressed: _selected < tools.length - 1
                        ? () => _move(1)
                        : null,
                    icon: const Icon(Icons.skip_next_rounded, size: 36),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _sourceSelector(ChatToolProgress? tool) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 7),
      decoration: BoxDecoration(
        color: const Color(0xFFF8F8F8),
        border: Border.all(color: _line),
        borderRadius: BorderRadius.circular(22),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.keyboard_arrow_down_rounded, size: 18, color: _ink),
          const SizedBox(width: 5),
          Icon(_activityIcon(tool), size: 19, color: _ink),
        ],
      ),
    );
  }
}

String _activityKind(ChatToolProgress? tool) {
  if (tool == null) return 'نشاط الوكيل';
  final icon = _activityIcon(tool);
  if (icon == Icons.terminal_rounded) return 'الطرفية';
  if (icon == Icons.language_rounded) return 'التصفح والبحث';
  if (icon == Icons.edit_outlined || icon == Icons.edit_note_rounded) {
    return 'الملفات';
  }
  return 'نشاط الوكيل';
}

String _activityText(ChatToolProgress tool, bool running) {
  final value = running
      ? (tool.detail.trim().isNotEmpty
            ? tool.detail.trim()
            : tool.context.trim().isNotEmpty
            ? tool.context.trim()
            : tool.name)
      : (tool.summary?.trim().isNotEmpty ?? false)
      ? tool.summary!.trim()
      : tool.detail.trim().isNotEmpty
      ? tool.detail.trim()
      : tool.context.trim().isNotEmpty
      ? tool.context.trim()
      : tool.name;
  return value.replaceAll(RegExp(r'\s+'), ' ');
}

String _previewBody(ChatToolProgress? tool, bool thinking) {
  if (tool == null) {
    return thinking
        ? 'الوكيل يعالج طلبك الآن…\n\nستظهر هنا الخطوة الحالية فور وصول تحديث النشاط.'
        : 'لا توجد تفاصيل نشاط متاحة.';
  }
  final text = tool.running
      ? (tool.detail.trim().isNotEmpty ? tool.detail.trim() : tool.name)
      : (tool.summary?.trim().isNotEmpty ?? false)
      ? tool.summary!.trim()
      : (tool.detail.trim().isNotEmpty ? tool.detail.trim() : tool.name);
  final kind = _activityKind(tool);
  return switch (kind) {
    'الطرفية' => [
      'نشاط الطرفية',
      if (tool.context.trim().isNotEmpty) '\$ ${tool.context.trim()}',
      if (tool.detail.trim().isNotEmpty) 'الإجراء: ${tool.detail.trim()}',
      if (!tool.running && (tool.summary?.trim().isNotEmpty ?? false))
        'النتيجة: ${tool.summary!.trim()}',
    ].join('\n\n'),
    'التصفح والبحث' => [
      'نشاط التصفح',
      if (tool.context.trim().isNotEmpty)
        'الرابط أو الاستعلام: ${tool.context.trim()}',
      if (tool.detail.trim().isNotEmpty) 'الإجراء: ${tool.detail.trim()}',
      if (tool.context.trim().isEmpty && tool.detail.trim().isEmpty) text,
      'هذه تفاصيل الحدث المتاحة؛ لا يرسل الخادم حالياً لقطة شاشة للمتصفح.',
    ].join('\n\n'),
    'الملفات' => [
      'نشاط الملفات',
      if (tool.context.trim().isNotEmpty)
        'المسار أو النطاق: ${tool.context.trim()}',
      if (tool.detail.trim().isNotEmpty) 'الإجراء: ${tool.detail.trim()}',
      if (tool.context.trim().isEmpty && tool.detail.trim().isEmpty) text,
    ].join('\n\n'),
    _ => [
      'نشاط الوكيل',
      if (tool.context.trim().isNotEmpty) 'السياق: ${tool.context.trim()}',
      if (tool.detail.trim().isNotEmpty) 'الإجراء: ${tool.detail.trim()}',
      if (tool.context.trim().isEmpty && tool.detail.trim().isEmpty) text,
    ].join('\n\n'),
  };
}

IconData _activityIcon(ChatToolProgress? tool) {
  if (tool == null) return Icons.auto_awesome_outlined;
  final name = tool.name.toLowerCase();
  final content = '$name ${tool.detail} ${tool.summary ?? ''}'.toLowerCase();
  if (RegExp(r'(exec|shell|terminal|command|bash|run)').hasMatch(name)) {
    return Icons.terminal_rounded;
  }
  if (RegExp(r'(browser|search|fetch|web|navigate)').hasMatch(name)) {
    return Icons.language_rounded;
  }
  if (RegExp(r'(edit|write|patch|update|modify|save)').hasMatch(name) ||
      RegExp(r'\.(dart|py|kt|js|ts|html|css|json|yaml)\b').hasMatch(content)) {
    return Icons.edit_outlined;
  }
  if (RegExp(r'(read|file|document|inspect)').hasMatch(name)) {
    return Icons.edit_note_rounded;
  }
  return Icons.smart_toy_outlined;
}

class _ActivityIcon extends StatelessWidget {
  const _ActivityIcon({required this.icon, required this.size});

  final IconData icon;
  final double size;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: const Color(0xFFF0F0F1),
        border: Border.all(color: _line),
        borderRadius: BorderRadius.circular(size * .28),
      ),
      child: Icon(icon, color: _muted, size: size * .55),
    );
  }
}

class _LiveDot extends StatelessWidget {
  const _LiveDot();

  @override
  Widget build(BuildContext context) => Container(
    width: 7,
    height: 7,
    decoration: const BoxDecoration(color: _green, shape: BoxShape.circle),
  );
}
