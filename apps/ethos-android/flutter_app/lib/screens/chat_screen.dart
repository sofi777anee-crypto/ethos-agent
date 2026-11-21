import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../services/mobile_chat_models.dart';
import '../services/mobile_runtime_controller.dart';
import 'chat_flex_dialog.dart';
import '../widgets/agent_file_card.dart';
import '../widgets/execution_preview.dart';
import 'subscription_sheet.dart';
import '../theme/app_theme.dart';

class _ChatTypingIndicator extends StatefulWidget {
  const _ChatTypingIndicator();

  @override
  State<_ChatTypingIndicator> createState() => _ChatTypingIndicatorState();
}

class _ChatTypingIndicatorState extends State<_ChatTypingIndicator>
    with SingleTickerProviderStateMixin {
  late final AnimationController _animation = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 900),
  )..repeat();

  @override
  void dispose() {
    _animation.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: Alignment.centerLeft,
      child: Semantics(
        key: const Key('chat-typing-indicator'),
        label: 'الوكيل يفكر',
        liveRegion: true,
        child: Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: SizedBox(
            width: 34,
            height: 34,
            child: AnimatedBuilder(
              animation: _animation,
              builder: (context, _) {
                return Row(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.center,
                  children: List.generate(3, (index) {
                    final phase = (_animation.value + index * 0.2) % 1;
                    final lift = math.max(0.0, math.sin(phase * math.pi * 2));
                    final glow = 0.32 + lift * 0.68;
                    return Padding(
                      padding: EdgeInsets.only(left: index == 0 ? 0 : 5),
                      child: Transform.translate(
                        offset: Offset(0, -3.5 * lift),
                        child: Opacity(
                          opacity: glow,
                          child: Container(
                            width: 7,
                            height: 7,
                            decoration: BoxDecoration(
                              color: Color.lerp(
                                const Color(0xFF83C9FF),
                                const Color(0xFF2878F0),
                                lift,
                              ),
                              shape: BoxShape.circle,
                              boxShadow: [
                                BoxShadow(
                                  color: const Color(0xFF438FFF)
                                      .withValues(alpha: 0.12 + lift * 0.30),
                                  blurRadius: 3 + lift * 3,
                                ),
                              ],
                            ),
                          ),
                        ),
                      ),
                    );
                  }),
                );
              },
            ),
          ),
        ),
      ),
    );
  }
}

class _ChatTimelineEntry {
  const _ChatTimelineEntry.message(this.message, this.messageIndex)
    : steps = null,
      stepsKey = null;

  const _ChatTimelineEntry.steps(this.steps, this.stepsKey)
    : message = null,
      messageIndex = null;

  final MobileChatMessage? message;
  final int? messageIndex;
  final List<ChatToolProgress>? steps;
  final String? stepsKey;
}

class ChatScreen extends StatefulWidget {
  const ChatScreen({required this.controller, super.key});

  final MobileRuntimeController controller;

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  final _draft = TextEditingController();
  final _clarificationDraft = TextEditingController();
  static const _prompts = [
    'اشرح سرعة الضوء بفيديو سينمائي',
    'أنشئ تطبيقاً لتتبع العادات',
    'صورة جديدة',
  ];
  static const _chatCanvas = Color(0xFFEAEAEB);
  static const _chatInk = Color(0xFF303033);
  static const _chatMuted = Color(0xFF929396);
  static const _chatBorder = Color(0xFFD9DADB);
  static const _chatChip = Color(0xFFF3F3F4);

  final _messageScrollController = ScrollController();
  bool _showScrollToBottom = false;
  bool _executionStepsExpanded = true;
  int? _lastConversationRevision;

  @override
  void initState() {
    super.initState();
    _messageScrollController.addListener(_updateScrollToBottomButton);
  }

  @override
  void dispose() {
    _draft.dispose();
    _clarificationDraft.dispose();
    _messageScrollController
      ..removeListener(_updateScrollToBottomButton)
      ..dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: const SystemUiOverlayStyle(
        statusBarColor: _chatCanvas,
        statusBarIconBrightness: Brightness.dark,
        systemNavigationBarColor: _chatCanvas,
        systemNavigationBarIconBrightness: Brightness.dark,
        systemNavigationBarDividerColor: _chatCanvas,
      ),
      child: AnimatedBuilder(
        animation: widget.controller,
        builder: (context, _) {
          final state = widget.controller;
          _scheduleConversationScroll(state);
          final hasConversationContent =
              state.messages.isNotEmpty || state.tools.isNotEmpty;
          return ColoredBox(
            color: _chatCanvas,
            child: Column(
              children: [
                _chatHeader(),
                Expanded(
                  child: hasConversationContent
                      ? _messageList(state)
                      : _emptyConversation(state),
                ),
                if (!state.connected && !state.loadingChat)
                  Align(
                    alignment: Alignment.centerRight,
                    child: TextButton.icon(
                      onPressed: state.hasResumableSession
                          ? () => widget.controller.reconnectChat()
                          : () => widget.controller.newChat(),
                      icon: const Icon(Icons.refresh_rounded, size: 18),
                      label: Text(
                        state.hasResumableSession
                            ? 'استئناف الاتصال'
                            : 'إعادة الاتصال',
                      ),
                    ),
                  ),
                if (state.approval != null) _approvalCard(state.approval!),
                if (state.clarification != null)
                  _clarificationCard(state.clarification!),
                if (state.error != null) _errorBanner(state.error!),
                if (state.status.isNotEmpty &&
                    (!state.connected ||
                        (state.tools.isEmpty && !state.typing)))
                  Align(
                    alignment: Alignment.centerRight,
                    child: Padding(
                      padding: const EdgeInsets.fromLTRB(18, 4, 18, 6),
                      child: Text(
                        state.status,
                        style: const TextStyle(color: _chatMuted, fontSize: 12),
                      ),
                    ),
                  ),
                _composer(state),
              ],
            ),
          );
        },
      ),
    );
  }

  Widget _chatHeader() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(14, 4, 14, 7),
      child: SizedBox(
        height: 48,
        child: Row(
          children: [
            Builder(
              builder: (context) => IconButton(
                tooltip: 'القائمة',
                padding: EdgeInsets.zero,
                constraints: const BoxConstraints.tightFor(
                  width: 36,
                  height: 44,
                ),
                onPressed: () => Scaffold.of(context).openDrawer(),
                icon: const Icon(
                  Icons.chevron_right_rounded,
                  size: 28,
                  color: _chatInk,
                ),
              ),
            ),
            const SizedBox(width: 4),
            _modelSelector(),
            const Spacer(),
            _creditUpgradePill(),
          ],
        ),
      ),
    );
  }

  Widget _modelSelector() {
    return Material(
      color: Colors.transparent,
      child: InkWell(
        key: const Key('model-selector'),
        borderRadius: BorderRadius.circular(12),
        onTap: _showModelSheet,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 2, vertical: 8),
          child: Directionality(
            textDirection: TextDirection.ltr,
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(
                  Icons.keyboard_arrow_down_rounded,
                  size: 20,
                  color: _chatInk,
                ),
                const SizedBox(width: 4),
                ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 120),
                  child: Text(
                    widget.controller.selectedModel,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w700,
                      color: _chatInk,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _creditUpgradePill() {
    final overview = widget.controller.subscriptionOverview;
    final balance =
        overview?.remainingCreditsLabel ??
        (widget.controller.loadingSubscription ? '…' : '—');
    return Tooltip(
      message: overview == null
          ? 'عرض الخطط والرصيد'
          : 'الرصيد المتبقي: $balance',
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          key: const Key('credit-balance'),
          borderRadius: BorderRadius.circular(21),
          onTap: () => SubscriptionSheet.show(context, widget.controller),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(21),
              border: Border.all(color: _chatBorder),
            ),
            child: Directionality(
              textDirection: TextDirection.ltr,
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Text(
                    'ترقية',
                    textDirection: TextDirection.rtl,
                    style: TextStyle(
                      color: Color(0xFF1976D2),
                      fontSize: 14,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                  const SizedBox(width: 6),
                  Container(width: 1, height: 20, color: _chatBorder),
                  const SizedBox(width: 6),
                  Text(
                    balance,
                    style: const TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w600,
                      color: _chatInk,
                    ),
                  ),
                  const SizedBox(width: 4),
                  const Icon(
                    Icons.auto_awesome_outlined,
                    size: 18,
                    color: _chatInk,
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  void _showModelSheet() {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (sheetContext) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (final model in const [
              'Ethos 1.0 Lite',
              'Ethos 1.0',
              'Ethos 1.0 Max',
            ])
              ListTile(
                leading: const Icon(Icons.auto_awesome_rounded),
                title: Directionality(
                  textDirection: TextDirection.ltr,
                  child: Text(model),
                ),
                subtitle: Text(
                  model == 'Ethos 1.0 Lite'
                      ? 'خفيف للمهام اليومية'
                      : model == 'Ethos 1.0 Max'
                      ? 'للعمل المتقدم'
                      : 'النموذج المتوازن',
                ),
                trailing: widget.controller.selectedModel == model
                    ? const Icon(Icons.check_rounded, color: _chatMuted)
                    : null,
                onTap: () async {
                  Navigator.of(sheetContext).pop();
                  await widget.controller.selectChatModel(model);
                  if (mounted) setState(() {});
                },
              ),
            ListTile(
              leading: const Icon(Icons.key_rounded, color: Colors.deepPurple),
              title: const Directionality(
                textDirection: TextDirection.ltr,
                child: Text('Ethos Flex'),
              ),
              subtitle: const Text('استخدم مفتاح API ومزوّدك الخاص'),
              trailing: widget.controller.flexActive
                  ? const Icon(Icons.check_rounded, color: Colors.deepPurple)
                  : const Icon(Icons.chevron_left_rounded),
              onTap: () {
                Navigator.of(sheetContext).pop();
                _showFlexDialog();
              },
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _showFlexDialog() async {
    try {
      await widget.controller.loadFlexOptions();
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (_) => FlexDialog(controller: widget.controller),
      );
    } catch (error) {
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(mobileFlexErrorMessage(error)),
            duration: const Duration(seconds: 5),
          ),
        );
    }
  }

  Widget _emptyConversation(MobileRuntimeController state) {
    return Column(
      children: [
        const Expanded(child: SizedBox.expand()),
        if (state.loadingChat)
          const Padding(
            padding: EdgeInsets.only(bottom: 8),
            child: Text(
              'جار الاتصال بـEthos…',
              style: TextStyle(color: EthosColors.muted),
            ),
          ),
        if (MediaQuery.viewInsetsOf(context).bottom == 0) _suggestionGallery(),
      ],
    );
  }

  Widget _suggestionGallery() {
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: Row(
              children: [
                const Text(
                  'أفكار لتجربتها',
                  style: TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w500,
                    color: _chatInk,
                  ),
                ),
                const Spacer(),
                InkWell(
                  onTap: _showSuggestionsSheet,
                  borderRadius: BorderRadius.circular(8),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 4,
                      vertical: 7,
                    ),
                    child: Directionality(
                      textDirection: TextDirection.ltr,
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(
                            Icons.chevron_right_rounded,
                            size: 19,
                            color: _chatMuted,
                          ),
                          const SizedBox(width: 4),
                          Text(
                            'عرض الكل',
                            style: TextStyle(color: _chatMuted, fontSize: 13),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
          SizedBox(
            height: 132,
            child: ListView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsetsDirectional.only(start: 16),
              children: [
                _suggestionCard(
                  _prompts[0],
                  asset: 'assets/suggestions/video.jpg',
                ),
                const SizedBox(width: 12),
                _suggestionCard(
                  _prompts[1],
                  asset: 'assets/suggestions/app.jpg',
                ),
                const SizedBox(width: 12),
                _suggestionPhotoPeek(),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _suggestionCard(String title, {required String asset}) {
    return InkWell(
      onTap: () => _useSuggestion(title),
      borderRadius: BorderRadius.circular(17),
      child: Container(
        width: 146,
        height: 132,
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(17),
          border: Border.all(color: _chatBorder),
        ),
        clipBehavior: Clip.antiAlias,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            SizedBox(height: 87, child: Image.asset(asset, fit: BoxFit.cover)),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(9, 6, 9, 5),
                child: Align(
                  alignment: Alignment.centerRight,
                  child: Text(
                    title,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    textAlign: TextAlign.right,
                    style: const TextStyle(
                      fontSize: 12.5,
                      height: 1.18,
                      fontWeight: FontWeight.w500,
                      color: _chatInk,
                    ),
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _suggestionPhotoPeek() {
    return InkWell(
      onTap: () => _useSuggestion(_prompts[2]),
      borderRadius: const BorderRadius.horizontal(right: Radius.circular(16)),
      child: Container(
        width: 60,
        height: 132,
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: const BorderRadius.horizontal(
            right: Radius.circular(16),
          ),
          border: Border.all(color: _chatBorder),
        ),
        clipBehavior: Clip.antiAlias,
        child: Column(
          children: [
            SizedBox(
              width: 60,
              height: 87,
              child: Image.asset(
                'assets/suggestions/photo-peek.jpg',
                fit: BoxFit.fill,
              ),
            ),
            const Expanded(
              child: Center(
                child: Text(
                  'صورة جديدة',
                  textAlign: TextAlign.center,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(fontSize: 11, color: _chatInk, height: 1.15),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  void _useSuggestion(String prompt) {
    _draft.text = prompt;
    _draft.selection = TextSelection.collapsed(offset: prompt.length);
    setState(() {});
  }

  void _showSuggestionsSheet() {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (sheetContext) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (final prompt in _prompts)
              ListTile(
                leading: const Icon(Icons.auto_awesome_outlined),
                title: Text(prompt),
                onTap: () {
                  Navigator.of(sheetContext).pop();
                  _useSuggestion(prompt);
                },
              ),
          ],
        ),
      ),
    );
  }

  Widget _messageList(MobileRuntimeController state) {
    final assistantHasStartedReply =
        state.messages.isNotEmpty &&
        !state.messages.last.fromUser &&
        state.messages.last.streaming;
    final showTypingDots =
        state.typing && state.tools.isEmpty && !assistantHasStartedReply;
    final timeline = <_ChatTimelineEntry>[];
    for (var index = 0; index < state.messages.length; index++) {
      final message = state.messages[index];
      timeline.add(_ChatTimelineEntry.message(message, index));
      if (message.fromUser && message.executionSteps.isNotEmpty) {
        timeline.add(
          _ChatTimelineEntry.steps(message.executionSteps, 'turn-$index'),
        );
      }
    }
    return Stack(
      children: [
        ListView.builder(
          key: const PageStorageKey('ethos-chat-messages'),
          controller: _messageScrollController,
          padding: const EdgeInsets.fromLTRB(14, 14, 14, 20),
          itemCount: timeline.length + (showTypingDots ? 1 : 0),
          itemBuilder: (context, index) {
            if (showTypingDots && index == timeline.length) {
              return const _ChatTypingIndicator();
            }
            final entry = timeline[index];
            final steps = entry.steps;
            if (steps != null) {
              return _toolProgress(steps, groupKey: entry.stepsKey!);
            }
            final message = entry.message!;
            final messageStyle = TextStyle(
              height: 1.5,
              color: message.fromUser ? Colors.white : _chatInk,
            );
            if (!message.fromUser) {
              return Align(
                key: Key('chat-message-${entry.messageIndex}'),
                alignment: Alignment.centerLeft,
                child: Container(
                  constraints: const BoxConstraints(maxWidth: 600),
                  margin: const EdgeInsets.only(bottom: 10),
                  child: AgentAssistantContent(
                    text: message.text,
                    style: messageStyle,
                    onOpenUrl: _openMessageUrl,
                    controller: widget.controller,
                    streaming: message.streaming,
                    artifactPaths: message.artifactPaths,
                  ),
                ),
              );
            }
            return Align(
              key: Key('chat-message-${entry.messageIndex}'),
              alignment: Alignment.centerRight,
              child: Container(
                constraints: const BoxConstraints(maxWidth: 600),
                margin: const EdgeInsets.only(bottom: 10),
                padding: const EdgeInsets.symmetric(
                  horizontal: 15,
                  vertical: 12,
                ),
                decoration: BoxDecoration(
                  color: _chatInk,
                  borderRadius: BorderRadius.circular(18),
                ),
                child: SelectableText(message.text, style: messageStyle),
              ),
            );
          },
        ),
        if (_showScrollToBottom)
          Positioned(
            left: 14,
            bottom: 12,
            child: Material(
              color: Colors.white,
              elevation: 2,
              shape: CircleBorder(side: BorderSide(color: _chatBorder)),
              child: IconButton(
                key: const Key('execution-scroll-to-bottom'),
                tooltip: 'الانتقال إلى أحدث خطوة',
                onPressed: _scrollToBottom,
                icon: const Icon(
                  Icons.keyboard_arrow_down_rounded,
                  color: _chatInk,
                  size: 25,
                ),
              ),
            ),
          ),
      ],
    );
  }

  Future<void> _openMessageUrl(String url) async {
    try {
      await widget.controller.openExternalUrl(url);
    } catch (_) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('تعذر فتح الرابط في المتصفح.')),
      );
    }
  }

  void _scheduleConversationScroll(MobileRuntimeController state) {
    final revision = Object.hashAll(
      state.messages.map(
        (message) => Object.hash(
          message.text.length,
          message.streaming,
          message.fromUser,
          message.pendingDelivery,
          Object.hashAll(
            message.executionSteps.map(
              (tool) => Object.hash(
                tool.id,
                tool.running,
                tool.failed,
                tool.summary,
                tool.detail,
              ),
            ),
          ),
        ),
      ),
    );
    if (revision == _lastConversationRevision) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _updateScrollToBottomButton();
      });
      return;
    }
    final wasNearBottom =
        !_messageScrollController.hasClients ||
        _messageScrollController.position.extentAfter < 100;
    _lastConversationRevision = revision;
    if (!wasNearBottom) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || !_messageScrollController.hasClients) return;
      if (wasNearBottom) {
        _messageScrollController.animateTo(
          _messageScrollController.position.maxScrollExtent,
          duration: const Duration(milliseconds: 220),
          curve: Curves.easeOutCubic,
        );
      }
      _updateScrollToBottomButton();
    });
  }

  void _updateScrollToBottomButton() {
    if (!mounted || !_messageScrollController.hasClients) return;
    final shouldShow = _messageScrollController.position.extentAfter > 140;
    if (shouldShow != _showScrollToBottom) {
      setState(() => _showScrollToBottom = shouldShow);
    }
  }

  void _scrollToBottom() {
    if (!_messageScrollController.hasClients) return;
    _messageScrollController.animateTo(
      _messageScrollController.position.maxScrollExtent,
      duration: const Duration(milliseconds: 260),
      curve: Curves.easeOutCubic,
    );
  }

  Widget _toolProgress(
    List<ChatToolProgress> tools, {
    required String groupKey,
  }) {
    return Padding(
      padding: const EdgeInsetsDirectional.fromSTEB(6, 18, 6, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Material(
            color: Colors.transparent,
            child: InkWell(
              key: Key('execution-steps-toggle-$groupKey'),
              borderRadius: BorderRadius.circular(10),
              onTap: () => setState(
                () => _executionStepsExpanded = !_executionStepsExpanded,
              ),
              child: Padding(
                padding: const EdgeInsetsDirectional.fromSTEB(12, 8, 12, 8),
                child: Row(
                  children: [
                    const Expanded(
                      child: Text(
                        'خطوات التنفيذ',
                        textAlign: TextAlign.right,
                        style: TextStyle(
                          color: _chatMuted,
                          fontSize: 14,
                          fontWeight: FontWeight.w400,
                        ),
                      ),
                    ),
                    Icon(
                      _executionStepsExpanded
                          ? Icons.keyboard_arrow_down_rounded
                          : Icons.chevron_left_rounded,
                      size: 20,
                      color: _chatMuted,
                    ),
                  ],
                ),
              ),
            ),
          ),
          if (_executionStepsExpanded)
            for (final tool in tools) _executionStepRow(tool),
        ],
      ),
    );
  }

  Widget _executionStepRow(ChatToolProgress tool) {
    final title = _executionStepTitle(tool);
    return Semantics(
      label: title.isEmpty ? null : title,
      excludeSemantics: title.isEmpty,
      child: Padding(
        key: Key('execution-step-${tool.id}'),
        padding: const EdgeInsetsDirectional.fromSTEB(10, 5, 10, 5),
        child: Row(
          children: [
            Tooltip(
              message: tool.name,
              child: Container(
                key: Key('execution-step-icon-${tool.id}'),
                width: 24,
                height: 24,
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: const Color(0xFFF1F1F2),
                  border: Border.all(
                    color: tool.failed ? const Color(0xFFE3B9B9) : _chatBorder,
                  ),
                  borderRadius: BorderRadius.circular(5),
                ),
                child: Icon(
                  _executionStepIcon(tool),
                  size: 14,
                  color: tool.failed ? const Color(0xFFB24B4B) : _chatMuted,
                ),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                title,
                textDirection: TextDirection.rtl,
                textAlign: TextAlign.right,
                maxLines: 1,
                softWrap: false,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  color: Color(0xFF8D8F92),
                  fontSize: 13,
                  height: 1.25,
                  fontWeight: FontWeight.w400,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  String _executionStepTitle(ChatToolProgress tool) {
    final detail = tool.detail.trim();
    final summary = tool.summary?.trim() ?? '';
    final preferred = tool.running ? detail : summary;
    final secondary = tool.running ? summary : detail;
    final title = preferred.isNotEmpty
        ? preferred
        : secondary.isNotEmpty
        ? secondary
        : _toolDisplayName(tool.name);
    return _compactExecutionTitle(title);
  }

  String _toolDisplayName(String rawName) {
    final shortName = rawName.split('.').last.replaceAll('_', ' ').trim();
    return shortName.isEmpty ? 'خطوة تنفيذ' : shortName;
  }

  String _compactExecutionTitle(String value) {
    final normalized = value.replaceAll(RegExp(r'\s+'), ' ').trim();
    if (normalized.isEmpty) return '';
    final runes = normalized.runes.toList(growable: false);
    if (runes.length <= 100) return normalized;
    return '${String.fromCharCodes(runes.take(99))}…';
  }

  IconData _executionStepIcon(ChatToolProgress tool) {
    final name = tool.name.toLowerCase();
    final content = '$name ${tool.detail} ${tool.summary ?? ''}'.toLowerCase();
    if (RegExp(
      r'\.(png|jpe?g|webp|gif)\b|\b(image|photo|screenshot|picture|crop|thumbnail)\b',
    ).hasMatch(content)) {
      return Icons.image_outlined;
    }
    if (RegExp(r'(exec|shell|terminal|command|bash|run)').hasMatch(name)) {
      return Icons.terminal_rounded;
    }
    if (RegExp(r'(edit|write|patch|update|modify|save)').hasMatch(name)) {
      return Icons.edit_outlined;
    }
    if (RegExp(r'(browser|search|fetch|web)').hasMatch(name)) {
      return Icons.language_rounded;
    }
    if (RegExp(r'(read|file|document|inspect)').hasMatch(name)) {
      return Icons.edit_note_rounded;
    }
    return Icons.description_outlined;
  }

  Widget _approvalCard(PendingChatApproval approval) {
    return _requestCard(
      title: 'موافقتك مطلوبة',
      description: [approval.description, approval.command, approval.risk]
          .whereType<String>()
          .where((value) => value.trim().isNotEmpty)
          .join('\n'),
      child: Row(
        children: [
          OutlinedButton(
            onPressed: () => widget.controller.respondToApproval('deny'),
            child: const Text('رفض'),
          ),
          const SizedBox(width: 8),
          FilledButton(
            onPressed: () => widget.controller.respondToApproval('allow'),
            child: const Text('السماح'),
          ),
        ],
      ),
    );
  }

  Widget _clarificationCard(PendingChatClarification clarification) {
    return _requestCard(
      title: 'يحتاج الوكيل إلى توضيح',
      description: clarification.question,
      child: Row(
        children: [
          Expanded(
            child: TextField(
              controller: _clarificationDraft,
              minLines: 1,
              maxLines: 3,
              decoration: const InputDecoration(hintText: 'اكتب التوضيح…'),
            ),
          ),
          IconButton.filled(
            onPressed: () async {
              await widget.controller.respondToClarification(
                _clarificationDraft.text,
              );
              if (widget.controller.error == null) _clarificationDraft.clear();
            },
            icon: const Icon(Icons.arrow_upward_rounded),
          ),
        ],
      ),
    );
  }

  Widget _requestCard({
    required String title,
    required String description,
    required Widget child,
  }) {
    return Container(
      margin: const EdgeInsets.fromLTRB(14, 0, 14, 8),
      padding: const EdgeInsets.all(13),
      decoration: BoxDecoration(
        color: const Color(0xFFFFF8E8),
        borderRadius: BorderRadius.circular(15),
        border: Border.all(color: const Color(0xFFE9CD78)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: const TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 5),
          Text(description, style: const TextStyle(height: 1.4, fontSize: 13)),
          const SizedBox(height: 10),
          child,
        ],
      ),
    );
  }

  Widget _errorBanner(String error) {
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.fromLTRB(14, 0, 14, 8),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: const Color(0xFFFFEBEE),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Text(error, style: const TextStyle(color: Colors.redAccent)),
    );
  }

  Widget _composer(MobileRuntimeController state) {
    final canCompose =
        state.connected &&
        state.activeSessionId != null &&
        !state.busy &&
        !state.uploadingAttachment;
    final canSend =
        canCompose &&
        (_draft.text.trim().isNotEmpty || state.attachments.isNotEmpty);
    return Container(
      margin: const EdgeInsets.fromLTRB(14, 0, 14, 10),
      padding: const EdgeInsets.fromLTRB(10, 7, 10, 4),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(28),
        border: Border.all(color: _chatBorder),
      ),
      child: SafeArea(
        top: false,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (state.typing ||
                state.busy ||
                state.tools.any((tool) => tool.running))
              ExecutionPreview(controller: state),
            Row(
              children: [
                Flexible(
                  flex: 2,
                  fit: FlexFit.loose,
                  child: _contextChip(Icons.cloud_outlined, 'السحابة'),
                ),
                const SizedBox(width: 8),
                Flexible(
                  flex: 3,
                  fit: FlexFit.loose,
                  child: _contextChip(
                    Icons.inventory_2_outlined,
                    'لا يوجد مشروع',
                  ),
                ),
                const Spacer(),
              ],
            ),
            if (state.attachments.isNotEmpty)
              Container(
                width: double.infinity,
                margin: const EdgeInsets.only(top: 7),
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: _chatChip,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: _chatBorder),
                ),
                child: Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    for (final attachment in state.attachments)
                      InputChip(
                        avatar: const Icon(Icons.attach_file_rounded, size: 16),
                        label: ConstrainedBox(
                          constraints: const BoxConstraints(maxWidth: 170),
                          child: Text(
                            attachment.name,
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        onDeleted: () => state.removeAttachment(attachment),
                      ),
                  ],
                ),
              ),
            Container(
              height: _draft.text.isEmpty ? 54 : 78,
              width: double.infinity,
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(20),
              ),
              child: TextField(
                controller: _draft,
                enabled: canCompose,
                onChanged: (_) => setState(() {}),
                minLines: 1,
                maxLines: 3,
                textInputAction: TextInputAction.newline,
                style: const TextStyle(fontSize: 15, color: _chatInk),
                decoration: const InputDecoration(
                  hintText: 'اضغط للتحدث أو اكتب / للمزيد',
                  contentPadding: EdgeInsets.symmetric(
                    horizontal: 12,
                    vertical: 12,
                  ),
                  filled: false,
                  border: InputBorder.none,
                  enabledBorder: InputBorder.none,
                  focusedBorder: InputBorder.none,
                  disabledBorder: InputBorder.none,
                  hintStyle: TextStyle(color: Color(0xFFB8B9BB), fontSize: 15),
                ),
              ),
            ),
            Row(
              children: [
                IconButton(
                  onPressed: canCompose
                      ? () => _showComposerActions(state)
                      : null,
                  tooltip: 'إضافة ملف',
                  style: IconButton.styleFrom(
                    foregroundColor: _chatInk,
                    disabledForegroundColor: _chatMuted,
                  ),
                  icon: const Icon(Icons.add_rounded, size: 27),
                ),
                IconButton(
                  onPressed: canCompose ? state.pickAndUploadAttachment : null,
                  tooltip: 'إرفاق ملف (25 ميغابايت كحد أقصى)',
                  style: IconButton.styleFrom(
                    foregroundColor: _chatInk,
                    disabledForegroundColor: _chatMuted,
                  ),
                  icon: state.uploadingAttachment
                      ? const SizedBox(
                          width: 20,
                          height: 20,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.settings_input_component_outlined),
                ),
                IconButton(
                  onPressed: null,
                  tooltip: 'المحادثة الصوتية غير متاحة بعد',
                  style: IconButton.styleFrom(
                    disabledForegroundColor: _chatInk,
                  ),
                  icon: _voiceChatIcon(),
                ),
                IconButton(
                  onPressed: null,
                  tooltip: 'التحدث الصوتي غير متاح بعد',
                  style: IconButton.styleFrom(
                    disabledForegroundColor: _chatInk,
                  ),
                  icon: const Icon(Icons.mic_none_rounded, size: 24),
                ),
                const Spacer(),
                Tooltip(
                  message: 'إرسال الرسالة',
                  child: SizedBox(
                    width: 46,
                    height: 46,
                    child: Material(
                      color: canSend ? _chatInk : const Color(0xFFF0F0F1),
                      borderRadius: BorderRadius.circular(17),
                      child: InkWell(
                        onTap: canSend
                            ? () async {
                                final text = _draft.text;
                                _draft.clear();
                                setState(() {});
                                await widget.controller.send(text);
                                if (widget.controller.error != null) {
                                  _draft.text = text;
                                  setState(() {});
                                }
                              }
                            : null,
                        borderRadius: BorderRadius.circular(17),
                        child: Icon(
                          Icons.arrow_upward_rounded,
                          color: canSend
                              ? Colors.white
                              : const Color(0xFFD0D1D2),
                          size: 24,
                        ),
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _contextChip(IconData icon, String label) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
      decoration: BoxDecoration(
        color: _chatChip,
        borderRadius: BorderRadius.circular(13),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 19, color: _chatMuted),
          const SizedBox(width: 5),
          Flexible(
            child: Text(
              label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                fontSize: 13,
                fontWeight: FontWeight.w500,
                color: _chatInk,
              ),
            ),
          ),
          const SizedBox(width: 4),
          const Icon(Icons.unfold_more_rounded, size: 17, color: _chatMuted),
        ],
      ),
    );
  }

  Widget _voiceChatIcon() {
    return SizedBox(
      width: 25,
      height: 25,
      child: Stack(
        alignment: Alignment.center,
        children: [
          const Icon(Icons.chat_bubble_outline_rounded, size: 25),
          Padding(
            padding: const EdgeInsets.only(bottom: 2),
            child: Icon(Icons.graphic_eq_rounded, size: 13, color: _chatInk),
          ),
        ],
      ),
    );
  }

  void _showComposerActions(MobileRuntimeController state) {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (sheetContext) => SafeArea(
        child: ListTile(
          leading: const Icon(Icons.attach_file_rounded),
          title: const Text('إرفاق ملف'),
          subtitle: const Text('رفع آمن إلى محادثة Ethos'),
          onTap: () {
            Navigator.of(sheetContext).pop();
            state.pickAndUploadAttachment();
          },
        ),
      ),
    );
  }
}
