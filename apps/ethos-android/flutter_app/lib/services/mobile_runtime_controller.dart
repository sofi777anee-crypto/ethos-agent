import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';

import 'mobile_cron_models.dart';
import 'mobile_runtime_bridge.dart';
import 'mobile_subscription_models.dart';

class PendingChatApproval {
  const PendingChatApproval({
    required this.requestId,
    required this.description,
    this.command,
    this.risk,
  });

  final String requestId;
  final String description;
  final String? command;
  final String? risk;
}

class PendingChatClarification {
  const PendingChatClarification({
    required this.requestId,
    required this.question,
    this.questionId,
  });

  final String requestId;
  final String question;
  final String? questionId;
}

class _PendingChatSend {
  const _PendingChatSend({
    required this.localMessageId,
    required this.attachments,
  });

  final String localMessageId;
  final List<MobileUploadedAttachment> attachments;
}

class MobileRuntimeController extends ChangeNotifier {
  MobileRuntimeController({
    MobileRuntimeBridge? bridge,
    Duration Function(int attempt)? reconnectDelay,
  }) : _bridge = bridge ?? MethodChannelMobileRuntimeBridge(),
       _reconnectDelay = reconnectDelay ?? _defaultReconnectDelay {
    _eventSubscription = _bridge.chatEvents.listen(
      _handleEvent,
      onError: (_) => _handleTransportFailure('انقطع تدفق أحداث المحادثة.'),
    );
  }

  final MobileRuntimeBridge _bridge;
  final Duration Function(int attempt) _reconnectDelay;
  late final StreamSubscription<Map<Object?, Object?>> _eventSubscription;
  Timer? _reconnectTimer;
  bool _chatRequested = false;
  bool _openingChat = false;
  String? _requestedSessionId;
  final Set<String> _retiredActiveSessionIds = <String>{};
  final Set<String> _retiredStoredSessionIds = <String>{};
  int _reconnectAttempt = 0;

  List<MobileSession> _sessions = const [];
  List<MobileChatMessage> _messages = const [];
  List<MobileUploadedAttachment> _attachments = const [];
  String? _activeSessionId;
  String? _storedSessionId;
  int? _activeTurnUserMessageIndex;
  bool _loadingSessions = false;
  bool _loadingChat = false;
  bool _connected = false;
  bool _typing = false;
  bool _busy = false;
  bool _uploadingAttachment = false;
  String _status = '';
  String? _error;
  PendingChatApproval? _approval;
  PendingChatClarification? _clarification;
  final Set<String> _mobileActionsInFlight = <String>{};
  final Map<String, Map<String, Object?>> _mobileActionResults =
      <String, Map<String, Object?>>{};
  final Map<String, _PendingChatSend> _pendingSendRequests =
      <String, _PendingChatSend>{};
  final Map<String, Map<Object?, Object?>> _earlySendErrors =
      <String, Map<Object?, Object?>>{};
  final Map<String, Map<Object?, Object?>> _earlySendResults =
      <String, Map<Object?, Object?>>{};
  final Set<String> _turnArtifactPaths = <String>{};
  final Set<String> _knownAgentArtifactPaths = <String>{};
  String _lastUserRequest = '';
  int _localMessageSequence = 0;
  int _chatGeneration = 0;
  bool _disposed = false;

  List<MobileSession> get sessions => _sessions;
  List<MobileChatMessage> get messages => _messages;
  List<ChatToolProgress> get tools => _messages
      .expand((message) => message.executionSteps)
      .toList(growable: false);
  List<MobileUploadedAttachment> get attachments => _attachments;
  String? get activeSessionId => _activeSessionId;
  bool get hasResumableSession =>
      _storedSessionId != null || _activeSessionId != null;
  bool get loadingSessions => _loadingSessions;
  bool get loadingChat => _loadingChat;
  bool get connected => _connected;
  bool get typing => _typing;
  bool get busy => _busy;
  bool get uploadingAttachment => _uploadingAttachment;
  String get status => _status;
  String? get error => _error;
  PendingChatApproval? get approval => _approval;
  PendingChatClarification? get clarification => _clarification;
  MobileModelOptions? _modelOptions;
  String _selectedModel = 'Ethos 1.0 Lite';
  String? _flexBaseModel;
  bool _flexActive = false;
  MobileModelOptions? get modelOptions => _modelOptions;
  String get selectedModel => _selectedModel;
  bool get flexActive => _flexActive;

  String _serverModelForLabel(String label) {
    switch (label) {
      case 'Ethos 1.0':
        return 'anthropic/claude-sonnet-5 --provider nous';
      case 'Ethos 1.0 Max':
        return 'openai/gpt-6-astra --provider nous';
      case 'Ethos 1.0 Lite':
      default:
        // Keep the default path away from the entitlement-gated Flex Beta IDs.
        return 'z-ai/glm-5.2 --provider nous';
    }
  }

  Future<void> selectChatModel(String label) async {
    if (label == 'Ethos Flex') return;
    await _bridge.setChatModel(_serverModelForLabel(label));
    _selectedModel = label;
    _flexActive = false;
    _notify();
  }

  Future<void> loadFlexOptions({bool refresh = false}) async {
    _modelOptions = await _bridge.loadModelOptions(refresh: refresh);
    _notify();
  }

  Future<void> saveFlexKey({
    required String slug,
    required String apiKey,
  }) async {
    final provider = await _bridge.saveModelKey(slug: slug, apiKey: apiKey);
    final providers = (_modelOptions?.providers ?? const [])
        .map((item) => item.slug == provider.slug ? provider : item)
        .toList();
    _modelOptions = MobileModelOptions(
      providers: providers,
      model: _modelOptions?.model ?? '',
      provider: _modelOptions?.provider ?? '',
    );
    _notify();
  }

  Future<void> activateFlex(String model, String provider) async {
    if (!_flexActive) _flexBaseModel = _selectedModel;
    await _bridge.setChatModel('$model --provider $provider');
    _selectedModel = 'Ethos Flex';
    _flexActive = true;
    _notify();
  }

  Future<void> resetFlex() async {
    final base = _flexBaseModel;
    if (base == null || base.isEmpty)
      throw StateError('لا يوجد نموذج افتراضي محفوظ لهذه المحادثة.');
    await _bridge.setChatModel(_serverModelForLabel(base));
    _selectedModel = base;
    _flexActive = false;
    _flexBaseModel = null;
    _notify();
  }

  MobileSubscriptionOverview? _subscriptionOverview;
  bool _loadingSubscription = false;
  String? _subscriptionError;

  MobileSubscriptionOverview? get subscriptionOverview => _subscriptionOverview;
  bool get loadingSubscription => _loadingSubscription;
  String? get subscriptionError => _subscriptionError;

  MobileCronOverview _cronOverview = const MobileCronOverview();
  bool _loadingCronOverview = false;
  String? _cronError;

  MobileCronOverview get cronOverview => _cronOverview;
  bool get loadingCronOverview => _loadingCronOverview;
  String? get cronError => _cronError;

  Future<void> refreshCronOverview() async {
    if (_loadingCronOverview || _disposed) return;
    _loadingCronOverview = true;
    _cronError = null;
    _notify();
    try {
      _cronOverview = await _bridge.loadCronOverview();
    } catch (_) {
      _cronError = 'تعذر تحميل المهام المجدولة؛ تحقق من اتصال الخادم.';
    } finally {
      _loadingCronOverview = false;
      _notify();
    }
  }

  Future<void> createCronJob({
    required String name,
    required String schedule,
    required String prompt,
  }) async {
    await _bridge.createCronJob(name: name, schedule: schedule, prompt: prompt);
    await refreshCronOverview();
  }

  Future<void> setCronJobPaused(String jobId, bool paused) async {
    await _bridge.setCronJobPaused(jobId, paused);
    await refreshCronOverview();
  }

  Future<void> deleteCronJob(String jobId) async {
    await _bridge.deleteCronJob(jobId);
    await refreshCronOverview();
  }

  Future<void> refreshSubscription() async {
    if (_loadingSubscription || _disposed) return;
    _loadingSubscription = true;
    _subscriptionError = null;
    _notify();
    try {
      _subscriptionOverview = await _bridge.loadSubscriptionOverview();
    } catch (_) {
      _subscriptionError = 'تعذر تحميل بيانات الاشتراك؛ تحقق من اتصال الخادم.';
    } finally {
      _loadingSubscription = false;
      _notify();
    }
  }

  Future<MobileSubscriptionAdminAccount> lookupSubscriptionAccount(
    String identifier,
  ) => _bridge.lookupSubscriptionAccount(identifier);

  Future<MobileSubscriptionAdminAccount> grantSubscription({
    required String identifier,
    required String plan,
    required int durationDays,
  }) => _bridge.grantSubscription(
    identifier: identifier,
    plan: plan,
    durationDays: durationDays,
  );

  Future<bool> isAccessibilityServiceEnabled() =>
      _bridge.isAccessibilityServiceEnabled();

  Future<void> openAccessibilitySettings() =>
      _bridge.openAccessibilitySettings();

  Future<void> openNotificationSettings() => _bridge.openNotificationSettings();

  Future<void> openExternalUrl(String url) => _bridge.openExternalUrl(url);

  Future<void> loadSessions() async {
    _loadingSessions = true;
    _notify();
    try {
      _sessions = await _bridge.listSessions();
      _error = null;
    } catch (_) {
      _error = 'تعذر تحميل الجلسات؛ تحقق من اتصال الخادم.';
    } finally {
      _loadingSessions = false;
      _notify();
    }
  }

  Future<void> openChat({String? sessionId}) async {
    final resumesCurrentSession =
        sessionId != null &&
        (sessionId == _activeSessionId || sessionId == _storedSessionId);
    if (!resumesCurrentSession) {
      _turnArtifactPaths.clear();
      _knownAgentArtifactPaths.clear();
      _lastUserRequest = '';
    }
    _chatRequested = true;
    _requestedSessionId = sessionId;
    _cancelReconnect();
    _reconnectAttempt = 0;
    await _openChatOnce(sessionId: sessionId);
  }

  Future<void> _openChatOnce({String? sessionId}) async {
    if (_disposed || _openingChat) return;
    _rememberCurrentSessionIds();
    _requestedSessionId = sessionId;
    _openingChat = true;
    final generation = ++_chatGeneration;
    _activeSessionId = null;
    _storedSessionId = sessionId;
    _messages = const [];
    _activeTurnUserMessageIndex = null;
    _pendingSendRequests.clear();
    _earlySendErrors.clear();
    _earlySendResults.clear();
    _approval = null;
    _clarification = null;
    _connected = false;
    _typing = false;
    _loadingChat = true;
    _status = sessionId == null
        ? 'جار بدء محادثة جديدة…'
        : 'جار استعادة المحادثة…';
    _error = null;
    _notify();

    try {
      if (sessionId != null) {
        await _loadHistory(sessionId, generation);
      }
      if (_disposed || generation != _chatGeneration) return;
      await _bridge.openChat(sessionId: sessionId);
      if (!_flexActive) {
        try {
          await _bridge.setChatModel(_serverModelForLabel(_selectedModel));
        } catch (error) {
          _error = error.toString().replaceFirst('Exception: ', '');
        }
      }
    } catch (_) {
      if (_disposed || generation != _chatGeneration) return;
      _loadingChat = false;
      _connected = false;
      _error = null;
      _status = 'تعذر الاتصال؛ سيُعاد المحاولة تلقائياً…';
      _scheduleReconnect();
      _notify();
    } finally {
      _openingChat = false;
    }
  }

  Future<void> _loadHistory(String sessionId, int generation) async {
    try {
      final history = await _bridge.loadHistory(sessionId);
      if (_disposed || generation != _chatGeneration || _messages.isNotEmpty) {
        return;
      }
      _messages = history;
      _knownAgentArtifactPaths.addAll(
        history
            .where((message) => !message.fromUser)
            .expand((message) => message.artifactPaths),
      );
      _activeTurnUserMessageIndex = history.isNotEmpty && history.last.fromUser
          ? history.length - 1
          : null;
      _notify();
    } catch (_) {
      // Live resume can still work if history is unavailable.
    }
  }

  Future<void> newChat() => openChat();

  Future<void> reconnectChat() async {
    _chatRequested = true;
    _requestedSessionId =
        _storedSessionId ?? _activeSessionId ?? _requestedSessionId;
    _cancelReconnect();
    await _openChatOnce(sessionId: _requestedSessionId);
  }

  void reconnectIfNeeded() {
    if (_disposed || !_chatRequested || _connected || _openingChat) return;
    _cancelReconnect();
    _scheduleReconnect(immediate: true);
  }

  Future<void> pickAndUploadAttachment() async {
    if (_uploadingAttachment || _attachments.length >= 5) {
      if (_attachments.length >= 5) {
        _error = 'يمكن إرفاق 5 ملفات كحد أقصى في الرسالة.';
      }
      _notify();
      return;
    }
    _uploadingAttachment = true;
    _error = null;
    _notify();
    try {
      final attachment = await _bridge.pickAndUploadAttachment();
      if (attachment != null && attachment.path.isNotEmpty) {
        _attachments = [..._attachments, attachment];
      }
    } catch (_) {
      _error = 'تعذر رفع الملف. تحقق من اتصال الخادم ونوع الملف وحجمه (25 ميغابايت كحد أقصى).';
    } finally {
      _uploadingAttachment = false;
      _notify();
    }
  }

  Future<MobileAgentFile> getAgentFileMetadata(String path) =>
      _bridge.getAgentFileMetadata(path);

  Future<MobileAgentFilePreview> readAgentFilePreview(String path) =>
      _bridge.readAgentFilePreview(path);

  Future<void> downloadAgentFile(String path) =>
      _bridge.downloadAgentFile(path);

  Future<void> shareAgentFile(String path) => _bridge.shareAgentFile(path);

  void removeAttachment(MobileUploadedAttachment attachment) {
    _attachments = _attachments
        .where((item) => item.path != attachment.path)
        .toList();
    _notify();
  }

  Future<void> send(String text) async {
    final clean = text.trim();
    final sessionId = _activeSessionId;
    final attachments = _attachments;
    if ((clean.isEmpty && attachments.isEmpty) ||
        sessionId == null ||
        !_connected ||
        _busy ||
        _typing ||
        _uploadingAttachment) {
      return;
    }
    final attachmentNames = attachments.map((item) => item.name).join('، ');
    _lastUserRequest = clean;
    final visibleText = clean.isEmpty
        ? 'يرجى فحص الملف المرفق: $attachmentNames'
        : attachments.isEmpty
        ? clean
        : '$clean\n\nالمرفقات: $attachmentNames';
    final localMessageId = 'local-${++_localMessageSequence}';

    _busy = true;
    _error = null;
    final userMessageIndex = _messages.length;
    _messages = [
      ..._messages,
      MobileChatMessage(
        fromUser: true,
        text: visibleText,
        localId: localMessageId,
        pendingDelivery: true,
      ),
    ];
    _activeTurnUserMessageIndex = userMessageIndex;
    _typing = true;
    _status = 'جار إرسال الرسالة…';
    _notify();
    try {
      final requestId = await _bridge.sendMessage(
        sessionId,
        clean,
        attachments: attachments,
      );
      _attachments = const [];
      _pendingSendRequests[requestId] = _PendingChatSend(
        localMessageId: localMessageId,
        attachments: attachments,
      );
      final earlyError = _earlySendErrors.remove(requestId);
      if (earlyError != null) {
        _rejectPendingSend(requestId);
      } else {
        if (_earlySendResults.remove(requestId) != null) {
          _acceptPendingSend(requestId);
        }
        _status = 'جار تنفيذ الطلب…';
      }
    } catch (_) {
      _removeLocalMessage(localMessageId);
      _activeTurnUserMessageIndex = null;
      _typing = false;
      _error = 'تعذر إرسال الرسالة؛ تحقق من الاتصال.';
    } finally {
      _busy = false;
      _notify();
    }
  }

  Future<void> respondToApproval(String choice) async {
    final approval = _approval;
    final sessionId = _activeSessionId;
    if (approval == null || sessionId == null) return;
    try {
      await _bridge.respondApproval(
        sessionId: sessionId,
        requestId: approval.requestId,
        choice: choice,
      );
      _approval = null;
      _status = choice == 'deny'
          ? 'تم رفض العملية'
          : 'تمت الموافقة، جار المتابعة…';
      _error = null;
    } catch (_) {
      _error = 'تعذر إرسال قرار الموافقة.';
    }
    _notify();
  }

  Future<void> respondToClarification(String answer) async {
    final clarification = _clarification;
    final sessionId = _activeSessionId;
    if (clarification == null || sessionId == null || answer.trim().isEmpty) {
      return;
    }
    try {
      await _bridge.respondClarify(
        sessionId: sessionId,
        requestId: clarification.requestId,
        answer: answer.trim(),
        questionId: clarification.questionId,
      );
      _clarification = null;
      _typing = true;
      _status = 'تم إرسال التوضيح…';
      _error = null;
    } catch (_) {
      _error = 'تعذر إرسال التوضيح.';
    }
    _notify();
  }

  void _handleEvent(Map<Object?, Object?> event) {
    if (_disposed) return;
    final type = event['type']?.toString() ?? '';
    final eventSessionId = _payloadString(event, 'sessionId');
    final eventStoredSessionId = _payloadString(event, 'storedSessionId');
    if (type == 'session_created') {
      if (_requestedSessionId != null) {
        // A resume can attach to a still-live runtime and legitimately reuse its active ID.
        // The Android bridge filters callbacks from superseded sockets by chatGeneration.
        if (eventStoredSessionId != _requestedSessionId) return;
      } else {
        if (eventStoredSessionId == null || eventSessionId == null) return;
        if (_retiredStoredSessionIds.contains(eventStoredSessionId) ||
            _retiredActiveSessionIds.contains(eventSessionId)) {
          return;
        }
      }
    } else if (eventSessionId != null &&
        (_activeSessionId == null || eventSessionId != _activeSessionId)) {
      return;
    }
    const sessionScopedEvents = {
      'assistantTyping',
      'chatDelta',
      'assistantOpening',
      'sessionNewMessage',
      'tool.start',
      'tool.complete',
      'executionStep',
    };
    if (_activeSessionId == null && sessionScopedEvents.contains(type)) {
      return;
    }
    if (eventSessionId == null && _activeSessionId == null && _loadingChat) {
      if (type != 'session_created' && type != 'connected') {
        return;
      }
    }
    final text = event['text']?.toString() ?? '';
    final payload = event['payload'] is Map
        ? Map<Object?, Object?>.from(event['payload'] as Map)
        : const <Object?, Object?>{};

    switch (type) {
      case 'connected':
        _cancelReconnect();
        _reconnectAttempt = 0;
        _connected = true;
        _status = 'متصل';
        _error = null;
      case 'session_created':
        _activeSessionId = event['sessionId']?.toString();
        _storedSessionId =
            event['storedSessionId']?.toString() ?? _storedSessionId;
        _loadingChat = false;
        _status = '';
        _error = null;
      case 'session_recovery':
        _rememberCurrentSessionIds();
        _activeSessionId = null;
        _storedSessionId = null;
        _messages = const [];
        _turnArtifactPaths.clear();
        _knownAgentArtifactPaths.clear();
        _lastUserRequest = '';
        _activeTurnUserMessageIndex = null;
        _pendingSendRequests.clear();
        _earlySendErrors.clear();
        _earlySendResults.clear();
        _loadingChat = true;
        _status = 'تعذر استعادة الجلسة؛ جار بدء محادثة جديدة…';
        _error = null;
      case 'assistantTyping':
        _typing = true;
        _status = 'الوكيل يفكر…';
      case 'chatDelta':
        if (text.isNotEmpty) _appendDelta(text);
      case 'sessionNewMessage':
        if (text.isNotEmpty) _finishAssistant(text);
      case 'assistantOpening':
        final opening = _payloadString(payload, 'text') ?? text;
        if (opening.isNotEmpty) {
          _sealAssistantOpening(
            opening,
            alreadyStreamed: payload['already_streamed'] == true,
          );
        }
      case 'statusUpdate':
        _status = text;
      case 'tool.start':
      case 'tool.progress':
        final id = _payloadString(payload, 'tool_id') ?? 'tool-${tools.length}';
        final existingIndex = tools.indexWhere((tool) => tool.id == id);
        final existing = existingIndex < 0 ? null : tools[existingIndex];
        _upsertToolStep(
          ChatToolProgress(
            id: id,
            name:
                _payloadString(payload, 'name') ??
                existing?.name ??
                'أداة الوكيل',
            detail:
                _payloadString(payload, 'description') ??
                existing?.detail ??
                '',
            context:
                _payloadString(payload, 'context') ?? existing?.context ?? '',
            summary: existing?.summary,
            running: true,
            failed: existing?.failed ?? false,
          ),
        );
      case 'tool.complete':
        _captureWrittenArtifact(payload);
        final id = _payloadString(payload, 'tool_id');
        if (id != null) {
          _completeToolStep(
            id,
            summary:
                _payloadString(payload, 'summary') ??
                (text.isNotEmpty ? text : null),
            failed: payload['failed'] == true,
          );
        }
      case 'approval.request':
        _approval = PendingChatApproval(
          requestId: _payloadString(payload, 'request_id') ?? '',
          description:
              _payloadString(payload, 'description') ??
              'يحتاج الوكيل إلى موافقتك قبل المتابعة.',
          command: _payloadString(payload, 'command'),
          risk: _payloadString(payload, 'risk'),
        );
      case 'approval.expire':
        _approval = null;
      case 'clarify.request':
        _clarification = PendingChatClarification(
          requestId: _payloadString(payload, 'request_id') ?? '',
          questionId: _payloadString(payload, 'question_id'),
          question:
              _payloadString(payload, 'question') ??
              (text.isNotEmpty ? text : 'يحتاج الوكيل إلى توضيح.'),
        );
      case 'clarify.expire':
        _clarification = null;
      case 'mobile.action.request':
        unawaited(_handleMobileActionRequest(event, payload));
        _status = 'تمت الموافقة؛ يجري تنفيذ الخطة على الهاتف…';
      case 'rpc_result':
        final requestId = _payloadString(event, 'id');
        if (requestId != null) {
          if (_pendingSendRequests.containsKey(requestId)) {
            _acceptPendingSend(requestId);
          } else {
            if (_earlySendResults.length >= 32) {
              _earlySendResults.remove(_earlySendResults.keys.first);
            }
            _earlySendResults[requestId] = event;
          }
        }
        if (event['status'] == 'streaming') {
          _typing = true;
          _status = 'جار تنفيذ الطلب…';
        }
      case 'rpc_error':
        final requestId = _payloadString(event, 'id');
        if (requestId != null && !_pendingSendRequests.containsKey(requestId)) {
          if (_earlySendErrors.length >= 32) {
            _earlySendErrors.remove(_earlySendErrors.keys.first);
          }
          _earlySendErrors[requestId] = event;
        } else if (requestId != null) {
          _rejectPendingSend(requestId);
        }
        _typing = false;
        _loadingChat = false;
        _error = event['message']?.toString() ?? 'تعذر تنفيذ الطلب.';
      case 'closed':
        _connected = false;
        _typing = false;
        _status = 'انقطع الاتصال؛ جار استعادة المحادثة تلقائياً…';
        _scheduleReconnect();
      case 'error':
        _connected = false;
        _loadingChat = false;
        _typing = false;
        final responseCode = int.tryParse(
          event['responseCode']?.toString() ?? '',
        );
        if (responseCode == 401 || responseCode == 403) {
          _cancelReconnect();
          _error = 'انتهت صلاحية الدخول إلى الخادم؛ أعد تسجيل الدخول ثم استأنف المحادثة.';
          _status = 'تحتاج إلى تسجيل الدخول مجدداً';
        } else {
          _handleTransportFailure('تعذر الاتصال بخادم المحادثة.');
        }
    }
    _notify();
  }

  void _rememberCurrentSessionIds() {
    if (_activeSessionId != null) {
      _retiredActiveSessionIds.add(_activeSessionId!);
    }
    if (_storedSessionId != null) {
      _retiredStoredSessionIds.add(_storedSessionId!);
    }
    while (_retiredActiveSessionIds.length > 32) {
      _retiredActiveSessionIds.remove(_retiredActiveSessionIds.first);
    }
    while (_retiredStoredSessionIds.length > 32) {
      _retiredStoredSessionIds.remove(_retiredStoredSessionIds.first);
    }
  }

  Future<void> _handleMobileActionRequest(
    Map<Object?, Object?> event,
    Map<Object?, Object?> payload,
  ) async {
    final actionId = _payloadString(payload, 'action_id');
    final sessionId = event['sessionId']?.toString();
    if (actionId == null || sessionId == null || sessionId.isEmpty) return;
    if (_activeSessionId != sessionId) return;

    final previous = _mobileActionResults[actionId];
    if (previous != null) {
      try {
        await _bridge.respondMobileAction(
          sessionId: sessionId,
          actionId: actionId,
          result: previous,
        );
      } catch (_) {
        // Replaying a completed request must never execute its effects a second time.
      }
      return;
    }
    if (!_mobileActionsInFlight.add(actionId)) return;

    Map<String, Object?> response;
    try {
      final rawSteps = payload['steps'];
      if (rawSteps is! List || rawSteps.isEmpty || rawSteps.length > 8) {
        throw StateError('خطة إجراءات الهاتف غير صالحة.');
      }
      final steps = rawSteps
          .whereType<Map>()
          .map((raw) {
            return raw.map<String, Object?>(
              (key, value) => MapEntry<String, Object?>(key.toString(), value),
            );
          })
          .toList(growable: false);
      if (steps.length != rawSteps.length) {
        throw StateError('تحتوي الخطة على إجراء غير صالح.');
      }
      final result = await _bridge.executeMobilePlan(steps);
      response = result.map<String, Object?>(
        (key, value) => MapEntry<String, Object?>(key.toString(), value),
      );
      if (!const {
        'succeeded',
        'failed',
        'cancelled',
      }.contains(response['status'])) {
        response = <String, Object?>{
          'status': 'failed',
          'steps_completed': 0,
          'error': 'لم يُرجع الهاتف حالة تنفيذ معروفة.',
        };
      }
    } catch (error) {
      final message = error.toString().replaceFirst('Exception: ', '');
      response = <String, Object?>{
        'status': 'failed',
        'steps_completed': 0,
        'error': message.length > 240 ? message.substring(0, 240) : message,
      };
    }

    _mobileActionResults[actionId] = response;
    if (_mobileActionResults.length > 32) {
      _mobileActionResults.remove(_mobileActionResults.keys.first);
    }
    _mobileActionsInFlight.remove(actionId);
    try {
      await _bridge.respondMobileAction(
        sessionId: sessionId,
        actionId: actionId,
        result: response,
      );
      _status = response['status'] == 'succeeded'
          ? 'اكتملت إجراءات الهاتف.'
          : 'توقفت إجراءات الهاتف؛ أُرسلت النتيجة للوكيل.';
    } catch (_) {
      _status = 'نُفذت الخطة محلياً لكن تعذر إرسال نتيجتها إلى المحادثة.';
      _error = _status;
    }
    _notify();
  }

  void _appendDelta(String delta) {
    _confirmActiveTurnSend();
    final messages = [..._messages];
    final last = messages.isEmpty ? null : messages.last;
    if (last != null && !last.fromUser && last.streaming) {
      messages[messages.length - 1] = MobileChatMessage(
        fromUser: false,
        text: last.text + delta,
        streaming: true,
        executionSteps: last.executionSteps,
      );
    } else {
      messages.add(
        MobileChatMessage(fromUser: false, text: delta, streaming: true),
      );
    }
    _messages = messages;
    _typing = true;
  }

  void _sealAssistantOpening(String opening, {required bool alreadyStreamed}) {
    _confirmActiveTurnSend();
    final messages = [..._messages];
    final last = messages.isEmpty ? null : messages.last;
    if (last != null && !last.fromUser && last.streaming && alreadyStreamed) {
      messages[messages.length - 1] = last.copyWith(
        text: last.text.isEmpty ? opening : last.text,
        streaming: false,
      );
    } else {
      messages.add(MobileChatMessage(fromUser: false, text: opening));
    }
    _messages = messages;
    _typing = true;
  }

  void _finishAssistant(String finalText) {
    _confirmActiveTurnSend();
    final messages = [..._messages];
    if (messages.isNotEmpty &&
        !messages.last.fromUser &&
        messages.last.streaming) {
      messages.removeLast();
    }
    final artifacts = <String>{..._turnArtifactPaths};
    _knownAgentArtifactPaths.addAll(_turnArtifactPaths);
    _turnArtifactPaths.clear();
    if (artifacts.isEmpty && _isFileDeliveryRequest(_lastUserRequest)) {
      artifacts.addAll(_selectPreviouslyCreatedFiles(_lastUserRequest));
    }
    messages.add(
      MobileChatMessage(
        fromUser: false,
        text: finalText,
        artifactPaths: artifacts.toList(growable: false),
      ),
    );
    _lastUserRequest = '';
    _messages = messages;
    _activeTurnUserMessageIndex = null;
    _typing = false;
    _status = '';
    unawaited(loadSessions());
    unawaited(refreshSubscription());
  }

  void _captureWrittenArtifact(Map<Object?, Object?> payload) {
    final toolName = _payloadString(payload, 'name');
    if (payload['failed'] == true) return;
    final args = _objectMap(payload['args']);
    var result = _objectMap(payload['result']);
    if (result.isEmpty && payload['result'] is String) {
      try {
        result = _objectMap(jsonDecode(payload['result']! as String));
      } on FormatException {
        return;
      }
    }
    if (result.isEmpty || _artifactResultFailed(result)) return;

    final paths = <String>{};
    final modified = result['files_modified'];
    if (modified is List) {
      paths.addAll(
        modified
            .map((path) => path?.toString().trim() ?? '')
            .where((path) => path.isNotEmpty),
      );
    }
    if (toolName == 'write_file') {
      final resolved = result['resolved_path']?.toString().trim();
      if (resolved != null && resolved.isNotEmpty) paths.add(resolved);
      if (paths.isEmpty) {
        final requestedPath = _payloadString(args, 'path');
        if (requestedPath != null) paths.add(requestedPath);
      }
    } else if (paths.isEmpty) {
      return;
    }
    _turnArtifactPaths.addAll(paths.where((path) => !path.contains('\u0000')));
  }

  List<String> _selectPreviouslyCreatedFiles(String request) {
    final paths = _knownAgentArtifactPaths.toList(growable: false);
    if (paths.isEmpty) return const [];
    final normalizedRequest = request.toLowerCase();
    final explicitlyNamed = paths
        .where((path) {
          final name = path.split(RegExp(r'[/\\]')).last.toLowerCase();
          return name.isNotEmpty &&
              _containsExactFileName(normalizedRequest, name);
        })
        .toList(growable: false);
    if (explicitlyNamed.isNotEmpty) return explicitlyNamed;
    final asksForMany = RegExp(
      r'\b(all|every|them|files)\b|كل|جميع|كافة|الملفات',
      caseSensitive: false,
    ).hasMatch(request);
    return asksForMany ? paths : <String>[paths.last];
  }

  static bool _containsExactFileName(String request, String name) {
    var searchFrom = 0;
    while (searchFrom < request.length) {
      final start = request.indexOf(name, searchFrom);
      if (start < 0) return false;
      final end = start + name.length;
      final before = start == 0 ? '' : request[start - 1];
      final after = end == request.length ? '' : request[end];
      const boundaryChars = '()[]{}"\'`<>.,،;:!?؟';
      final validBefore =
          before.isEmpty ||
          before.trim().isEmpty ||
          boundaryChars.contains(before);
      final validAfter =
          after.isEmpty ||
          after.trim().isEmpty ||
          boundaryChars.contains(after);
      if (validBefore && validAfter) return true;
      searchFrom = start + 1;
    }
    return false;
  }

  static bool _isFileDeliveryRequest(String request) => RegExp(
    r'ارسل|أرسل|سل[ّ]?م?ني|سل[من]ي|سلمه|سلّمه|هات|اعطني|أعطني|ابعث|حمّل|حمل|نزّل|نزل|send|share|give me|download|attach',
    caseSensitive: false,
  ).hasMatch(request);

  static Map<Object?, Object?> _objectMap(Object? value) => value is Map
      ? Map<Object?, Object?>.from(value)
      : const <Object?, Object?>{};

  static bool _artifactResultFailed(Map<Object?, Object?> result) {
    bool failed(Map<Object?, Object?> value) {
      if (value['is_error'] == true || value['isError'] == true) return true;
      if (value['success'] == false || value['ok'] == false) return true;
      final error = value['error'];
      if (error != null && error.toString().trim().isNotEmpty) return true;
      final status = (value['status'] ?? value['state'] ?? '')
          .toString()
          .toLowerCase();
      return const {
        'error',
        'failed',
        'failure',
        'cancelled',
        'canceled',
        'denied',
      }.contains(status);
    }

    if (failed(result)) return true;
    final content = result['content'];
    if (content is Map) return failed(_objectMap(content));
    if (content is String) {
      try {
        final nested = _objectMap(jsonDecode(content));
        return nested.isNotEmpty && failed(nested);
      } on FormatException {
        return false;
      }
    }
    return false;
  }

  int? _toolOwnerIndex() {
    final active = _activeTurnUserMessageIndex;
    if (active != null &&
        active >= 0 &&
        active < _messages.length &&
        _messages[active].fromUser) {
      return active;
    }
    return null;
  }

  void _acceptPendingSend(String requestId) {
    final pending = _pendingSendRequests.remove(requestId);
    if (pending == null) return;
    final index = _messages.indexWhere(
      (message) => message.localId == pending.localMessageId,
    );
    if (index < 0) return;
    final messages = [..._messages];
    messages[index] = messages[index].copyWith(pendingDelivery: false);
    _messages = messages;
  }

  void _rejectPendingSend(String requestId) {
    final pending = _pendingSendRequests.remove(requestId);
    if (pending == null) return;
    _removeLocalMessage(pending.localMessageId);
    if (_attachments.isEmpty && pending.attachments.isNotEmpty) {
      _attachments = pending.attachments;
    }
    _activeTurnUserMessageIndex = null;
  }

  void _removeLocalMessage(String localMessageId) {
    final index = _messages.indexWhere(
      (message) => message.localId == localMessageId,
    );
    if (index < 0) return;
    _messages = [
      ..._messages.where((message) => message.localId != localMessageId),
    ];
    final active = _activeTurnUserMessageIndex;
    if (active == index) {
      _activeTurnUserMessageIndex = null;
    } else if (active != null && active > index) {
      _activeTurnUserMessageIndex = active - 1;
    }
  }

  void _confirmActiveTurnSend() {
    final index = _toolOwnerIndex();
    if (index == null || !_messages[index].pendingDelivery) return;
    final localId = _messages[index].localId;
    final messages = [..._messages];
    messages[index] = messages[index].copyWith(pendingDelivery: false);
    _messages = messages;
    _pendingSendRequests.removeWhere(
      (_, pending) => pending.localMessageId == localId,
    );
  }

  void _upsertToolStep(ChatToolProgress step) {
    final owner = _toolOwnerIndex();
    if (owner == null) return;
    final message = _messages[owner];
    final steps = [...message.executionSteps];
    final index = steps.indexWhere((item) => item.id == step.id);
    if (index < 0) {
      steps.add(step);
    } else {
      steps[index] = step;
    }
    final messages = [..._messages];
    messages[owner] = message.copyWith(executionSteps: steps);
    _messages = messages;
  }

  void _completeToolStep(
    String id, {
    required String? summary,
    required bool failed,
  }) {
    final owner = _toolOwnerIndex();
    if (owner == null) return;
    final message = _messages[owner];
    final steps = [...message.executionSteps];
    final index = steps.indexWhere((item) => item.id == id);
    if (index < 0) return;
    steps[index] = steps[index].copyWith(
      summary: summary,
      running: false,
      failed: failed,
    );
    final messages = [..._messages];
    messages[owner] = message.copyWith(executionSteps: steps);
    _messages = messages;
  }

  String? _payloadString(Map<Object?, Object?> payload, String key) {
    final value = payload[key]?.toString().trim();
    return value == null || value.isEmpty || value == 'null' ? null : value;
  }

  void _handleTransportFailure(String message) {
    if (_disposed) return;
    _connected = false;
    _loadingChat = false;
    _typing = false;
    if (_chatRequested) {
      _error = null;
      _status = 'انقطع الاتصال؛ سيحاول Ethos استعادة المحادثة تلقائياً…';
      _scheduleReconnect();
    } else {
      _error = message;
    }
    _notify();
  }

  void _scheduleReconnect({bool immediate = false}) {
    if (_disposed || !_chatRequested || _connected || _reconnectTimer != null) {
      return;
    }
    final attempt = ++_reconnectAttempt;
    final delay = immediate ? Duration.zero : _reconnectDelay(attempt);
    _status = 'جار استعادة الاتصال بالمحادثة…';
    _reconnectTimer = Timer(delay, () {
      _reconnectTimer = null;
      if (_disposed || !_chatRequested || _connected) return;
      final sessionId =
          _storedSessionId ?? _activeSessionId ?? _requestedSessionId;
      _requestedSessionId = sessionId;
      unawaited(_openChatOnce(sessionId: sessionId));
    });
  }

  void _cancelReconnect() {
    _reconnectTimer?.cancel();
    _reconnectTimer = null;
  }

  static Duration _defaultReconnectDelay(int attempt) {
    final exponent = (attempt - 1).clamp(0, 5).toInt();
    final seconds = 1 << exponent;
    return Duration(seconds: seconds > 30 ? 30 : seconds);
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    _chatRequested = false;
    _cancelReconnect();
    _chatGeneration += 1;
    unawaited(_eventSubscription.cancel());
    unawaited(_closeQuietly());
    super.dispose();
  }

  Future<void> _closeQuietly() async {
    try {
      await _bridge.closeChat();
    } catch (_) {
      // The activity may already be shutting down during logout.
    }
  }
}
