import 'package:flutter/material.dart';

import '../services/mobile_runtime_controller.dart';
import '../theme/app_theme.dart';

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
    'أنشئ فيديو من فكرة',
    'صمّم تطبيقاً صغيراً',
    'حلّل صورة أو مستنداً',
  ];
  static const _modelLabel = 'Ethos 2.0 Lite';
  static const _creditBalance = 300;

  @override
  void dispose() {
    _draft.dispose();
    _clarificationDraft.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, _) {
        final state = widget.controller;
        return Column(
          children: [
            _chatHeader(),
            Expanded(
              child: state.messages.isEmpty
                  ? _emptyConversation(state)
                  : _messageList(state),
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
            if (state.tools.isNotEmpty) _toolProgress(state.tools),
            if (state.approval != null) _approvalCard(state.approval!),
            if (state.clarification != null)
              _clarificationCard(state.clarification!),
            if (state.error != null) _errorBanner(state.error!),
            if (state.status.isNotEmpty || state.typing)
              Align(
                alignment: Alignment.centerRight,
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(18, 4, 18, 6),
                  child: Text(
                    state.status.isEmpty ? 'الوكيل يفكر…' : state.status,
                    style: const TextStyle(
                      color: EthosColors.muted,
                      fontSize: 12,
                    ),
                  ),
                ),
              ),
            _composer(state),
          ],
        );
      },
    );
  }

  Widget _chatHeader() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(10, 4, 10, 7),
      child: SizedBox(
        height: 48,
        child: Row(
          children: [
            Builder(
              builder: (context) => SizedBox(
                width: 44,
                height: 44,
                child: IconButton(
                  tooltip: 'القائمة',
                  padding: EdgeInsets.zero,
                  constraints: const BoxConstraints.tightFor(
                    width: 44,
                    height: 44,
                  ),
                  onPressed: () => Scaffold.of(context).openDrawer(),
                  icon: const Icon(Icons.menu_rounded, size: 25),
                ),
              ),
            ),
            const SizedBox(width: 5),
            Expanded(
              child: Align(
                alignment: Alignment.centerRight,
                child: _modelSelector(),
              ),
            ),
            const SizedBox(width: 7),
            _creditIndicator(),
            const SizedBox(width: 7),
            _upgradeButton(),
          ],
        ),
      ),
    );
  }

  Widget _modelSelector() {
    return Material(
      color: Colors.white,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(15),
        side: const BorderSide(color: EthosColors.border),
      ),
      child: InkWell(
        key: const Key('model-selector'),
        borderRadius: BorderRadius.circular(15),
        onTap: _showModelSheet,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 8),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.auto_awesome_rounded, size: 16),
              const SizedBox(width: 5),
              Flexible(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 104),
                  child: const Directionality(
                    textDirection: TextDirection.ltr,
                    child: Text(
                      _modelLabel,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 1),
              const Icon(Icons.keyboard_arrow_down_rounded, size: 18),
            ],
          ),
        ),
      ),
    );
  }

  Widget _creditIndicator() {
    return Tooltip(
      message: 'الرصيد المتاح: $_creditBalance',
      child: Container(
        key: const Key('credit-balance'),
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 8),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(15),
          border: Border.all(color: EthosColors.border),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(
              Icons.toll_rounded,
              size: 16,
              color: EthosColors.accentStrong,
            ),
            const SizedBox(width: 5),
            Text(
              '$_creditBalance',
              style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700),
            ),
          ],
        ),
      ),
    );
  }

  Widget _upgradeButton() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(15),
        border: Border.all(color: EthosColors.border),
      ),
      child: const Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.workspace_premium_outlined, size: 17),
          SizedBox(width: 5),
          Text(
            'ترقية',
            style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
          ),
        ],
      ),
    );
  }

  void _showModelSheet() {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (sheetContext) => SafeArea(
        child: ListTile(
          leading: const Icon(Icons.auto_awesome_rounded),
          title: const Directionality(
            textDirection: TextDirection.ltr,
            child: Text(_modelLabel),
          ),
          subtitle: const Text('النموذج المحدد حالياً'),
          trailing: const Icon(
            Icons.check_rounded,
            color: EthosColors.accentStrong,
          ),
          onTap: () => Navigator.of(sheetContext).pop(),
        ),
      ),
    );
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
            padding: const EdgeInsets.symmetric(horizontal: 18),
            child: Row(
              children: [
                const Text(
                  'أفكار لتجربتها',
                  style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
                ),
                const Spacer(),
                TextButton(
                  onPressed: _showSuggestionsSheet,
                  child: const Text('عرض الكل'),
                ),
              ],
            ),
          ),
          SizedBox(
            height: 146,
            child: ListView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 16),
              children: [
                _suggestionCard(
                  _prompts[0],
                  asset: 'assets/suggestions/video.jpg',
                  icon: Icons.movie_creation_outlined,
                ),
                const SizedBox(width: 10),
                _suggestionCard(
                  _prompts[1],
                  asset: 'assets/suggestions/app.jpg',
                  icon: Icons.phone_android_rounded,
                ),
                const SizedBox(width: 10),
                _suggestionCard(_prompts[2], icon: Icons.image_search_outlined),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _suggestionCard(
    String title, {
    String? asset,
    required IconData icon,
  }) {
    return InkWell(
      onTap: () => _useSuggestion(title),
      borderRadius: BorderRadius.circular(17),
      child: Container(
        width: 188,
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(17),
          border: Border.all(color: EthosColors.border),
        ),
        clipBehavior: Clip.antiAlias,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Expanded(
              child: asset == null
                  ? Container(
                      decoration: const BoxDecoration(
                        gradient: LinearGradient(
                          colors: [Color(0xFFE8E5DC), Color(0xFFF7F5F0)],
                          begin: Alignment.topRight,
                          end: Alignment.bottomLeft,
                        ),
                      ),
                      child: Icon(
                        icon,
                        size: 35,
                        color: EthosColors.accentStrong,
                      ),
                    )
                  : Image.asset(asset, fit: BoxFit.cover),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(10, 7, 10, 9),
              child: Text(
                title,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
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
    return ListView.builder(
      key: const PageStorageKey('ethos-chat-messages'),
      padding: const EdgeInsets.fromLTRB(14, 14, 14, 20),
      itemCount: state.messages.length,
      itemBuilder: (context, index) {
        final message = state.messages[index];
        final color = message.fromUser
            ? EthosColors.accentStrong
            : EthosColors.raised;
        return Align(
          alignment: message.fromUser
              ? Alignment.centerRight
              : Alignment.centerLeft,
          child: Container(
            constraints: const BoxConstraints(maxWidth: 600),
            margin: const EdgeInsets.only(bottom: 10),
            padding: const EdgeInsets.symmetric(horizontal: 15, vertical: 12),
            decoration: BoxDecoration(
              color: color,
              borderRadius: BorderRadius.circular(18),
              border: message.fromUser
                  ? null
                  : Border.all(color: EthosColors.border),
            ),
            child: SelectableText(
              message.text,
              style: TextStyle(
                height: 1.5,
                color: message.fromUser ? Colors.white : EthosColors.text,
              ),
            ),
          ),
        );
      },
    );
  }

  Widget _toolProgress(List<ChatToolProgress> tools) {
    return Container(
      margin: const EdgeInsets.fromLTRB(14, 0, 14, 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: EthosColors.raised,
        borderRadius: BorderRadius.circular(15),
        border: Border.all(color: EthosColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'نشاط الوكيل',
            style: TextStyle(fontWeight: FontWeight.w700),
          ),
          for (final tool in tools.takeLast(4))
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Row(
                children: [
                  Icon(
                    tool.failed
                        ? Icons.error_outline_rounded
                        : tool.running
                        ? Icons.sync_rounded
                        : Icons.check_circle_outline_rounded,
                    size: 17,
                    color: tool.failed ? Colors.red : EthosColors.accentStrong,
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      '${tool.name}${tool.detail.isEmpty ? '' : ' — ${tool.detail}'}',
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 12),
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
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
      padding: const EdgeInsets.fromLTRB(13, 10, 13, 5),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(25),
        border: Border.all(color: EthosColors.border),
        boxShadow: const [
          BoxShadow(
            color: Color(0x0D17202A),
            blurRadius: 16,
            offset: Offset(0, 4),
          ),
        ],
      ),
      child: SafeArea(
        top: false,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              children: [
                _contextChip(Icons.cloud_outlined, 'السحابة'),
                const SizedBox(width: 6),
                _contextChip(Icons.folder_outlined, 'لا يوجد مشروع'),
                const Spacer(),
              ],
            ),
            if (state.attachments.isNotEmpty)
              Container(
                width: double.infinity,
                margin: const EdgeInsets.only(top: 7),
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: EthosColors.raised,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: EthosColors.border),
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
            TextField(
              controller: _draft,
              enabled: canCompose,
              onChanged: (_) => setState(() {}),
              minLines: 1,
              maxLines: 4,
              textInputAction: TextInputAction.newline,
              decoration: InputDecoration(
                hintText: state.connected
                    ? 'اسأل Ethos عن أي شيء…'
                    : 'بانتظار الاتصال…',
                contentPadding: const EdgeInsets.fromLTRB(5, 14, 5, 12),
                border: InputBorder.none,
                hintStyle: const TextStyle(color: EthosColors.muted),
              ),
            ),
            Row(
              children: [
                IconButton(
                  onPressed: canCompose ? state.pickAndUploadAttachment : null,
                  tooltip: 'إضافة ملف',
                  icon: const Icon(Icons.add_rounded),
                ),
                IconButton(
                  onPressed: canCompose ? state.pickAndUploadAttachment : null,
                  tooltip: 'إرفاق ملف (25 ميغابايت كحد أقصى)',
                  icon: state.uploadingAttachment
                      ? const SizedBox(
                          width: 20,
                          height: 20,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.attach_file_rounded),
                ),
                IconButton(
                  onPressed: null,
                  tooltip: 'التحدث الصوتي غير متاح بعد',
                  icon: const Icon(Icons.mic_none_rounded),
                ),
                IconButton(
                  onPressed: _showSuggestionsSheet,
                  tooltip: 'أفكار للمحادثة',
                  icon: const Icon(Icons.chat_bubble_outline_rounded),
                ),
                const Spacer(),
                IconButton.filled(
                  onPressed: canSend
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
                  tooltip: 'إرسال الرسالة',
                  icon: const Icon(Icons.arrow_upward_rounded),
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
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 6),
      decoration: BoxDecoration(
        color: EthosColors.raised,
        borderRadius: BorderRadius.circular(11),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 15, color: EthosColors.muted),
          const SizedBox(width: 5),
          Text(
            label,
            style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w500),
          ),
          const SizedBox(width: 2),
          const Icon(Icons.keyboard_arrow_down_rounded, size: 15),
        ],
      ),
    );
  }
}

extension on List<ChatToolProgress> {
  Iterable<ChatToolProgress> takeLast(int count) =>
      skip(length > count ? length - count : 0);
}
