import 'dart:convert';

import 'package:flutter/services.dart';

import 'mobile_cron_models.dart';
import 'mobile_chat_models.dart';
import 'mobile_subscription_models.dart';

export 'mobile_chat_models.dart';

class MobileSession {
  const MobileSession({
    required this.id,
    required this.title,
    this.preview = '',
    this.updatedAt = '',
    this.messageCount = 0,
    this.active = false,
  });

  final String id;
  final String title;
  final String preview;
  final String updatedAt;
  final int messageCount;
  final bool active;

  factory MobileSession.fromMap(Map<Object?, Object?> map) {
    return MobileSession(
      id: _firstString(map, const ['id', 'session_id', 'sessionId']) ?? '',
      title: _firstString(map, const ['title', 'name']) ?? 'محادثة بدون عنوان',
      preview:
          _firstString(map, const ['last_message', 'preview', 'description']) ??
          '',
      updatedAt:
          _firstString(map, const [
            'last_active',
            'updated_at',
            'started_at',
          ]) ??
          '',
      messageCount:
          _readInt(map, 'message_count') ??
          _readInt(map, 'messages_count') ??
          0,
      active: map['is_active'] == true || map['active'] == true,
    );
  }
}

class MobileUploadedAttachment {
  const MobileUploadedAttachment({
    required this.name,
    required this.path,
    required this.size,
  });

  final String name;
  final String path;
  final int size;

  factory MobileUploadedAttachment.fromMap(Map<Object?, Object?> map) {
    return MobileUploadedAttachment(
      name: map['name']?.toString() ?? 'ملف مرفق',
      path: map['path']?.toString() ?? '',
      size: _readInt(map, 'size') ?? 0,
    );
  }
}

abstract interface class MobileRuntimeBridge {
  Stream<Map<Object?, Object?>> get chatEvents;
  Future<List<MobileSession>> listSessions();
  Future<List<MobileChatMessage>> loadHistory(String sessionId);
  Future<MobileSubscriptionOverview> loadSubscriptionOverview();
  Future<MobileCronOverview> loadCronOverview();
  Future<void> createCronJob({
    required String name,
    required String schedule,
    required String prompt,
  });
  Future<void> setCronJobPaused(String jobId, bool paused);
  Future<void> deleteCronJob(String jobId);
  Future<MobileSubscriptionAdminAccount> lookupSubscriptionAccount(
    String identifier,
  );
  Future<MobileSubscriptionAdminAccount> grantSubscription({
    required String identifier,
    required String plan,
    required int durationDays,
  });
  Future<void> openChat({String? sessionId});
  Future<void> closeChat();
  Future<void> openExternalUrl(String url);
  Future<MobileUploadedAttachment?> pickAndUploadAttachment();
  Future<MobileAgentFile> getAgentFileMetadata(String path);
  Future<MobileAgentFilePreview> readAgentFilePreview(String path);
  Future<void> downloadAgentFile(String path);
  Future<void> shareAgentFile(String path);
  Future<String> sendMessage(
    String sessionId,
    String message, {
    List<MobileUploadedAttachment> attachments = const [],
  });
  Future<void> respondApproval({
    required String sessionId,
    required String requestId,
    required String choice,
    bool all = false,
  });
  Future<void> respondClarify({
    required String sessionId,
    required String requestId,
    required String answer,
    String? questionId,
  });
  Future<Map<Object?, Object?>> executeMobilePlan(
    List<Map<String, Object?>> steps,
  );
  Future<void> respondMobileAction({
    required String sessionId,
    required String actionId,
    required Map<String, Object?> result,
  });
  Future<bool> isAccessibilityServiceEnabled();
  Future<void> openAccessibilitySettings();
  Future<void> openNotificationSettings();
  Future<MobileModelOptions> loadModelOptions({bool refresh = false});
  Future<MobileModelProvider> saveModelKey({
    required String slug,
    required String apiKey,
  });
  Future<void> setChatModel(String value);
}

class MethodChannelMobileRuntimeBridge implements MobileRuntimeBridge {
  MethodChannelMobileRuntimeBridge({
    MethodChannel? methodChannel,
    EventChannel? eventChannel,
    MethodChannel? subscriptionMethodChannel,
    MethodChannel? cronMethodChannel,
  }) : _methodChannel = methodChannel ?? const MethodChannel(_chatChannel),
       _eventChannel = eventChannel ?? const EventChannel(_chatEventsChannel),
       _subscriptionMethodChannel =
           subscriptionMethodChannel ??
           const MethodChannel(_subscriptionChannel),
       _cronMethodChannel =
           cronMethodChannel ?? const MethodChannel(_cronChannel);

  static const _chatChannel = 'com.ethos.mobile/chat';
  static const _chatEventsChannel = 'com.ethos.mobile/chat_events';
  static const _subscriptionChannel = 'com.ethos.mobile/subscription';
  static const _cronChannel = 'com.ethos.mobile/cron';

  final MethodChannel _methodChannel;
  final EventChannel _eventChannel;
  final MethodChannel _subscriptionMethodChannel;
  final MethodChannel _cronMethodChannel;

  @override
  Stream<Map<Object?, Object?>> get chatEvents => _eventChannel
      .receiveBroadcastStream()
      .where((event) => event is Map)
      .map((event) => Map<Object?, Object?>.from(event as Map));

  @override
  Future<List<MobileSession>> listSessions() async {
    final response = await _methodChannel.invokeMapMethod<Object?, Object?>(
      'listSessions',
    );
    final rows = _readRows(response);
    return rows
        .map(MobileSession.fromMap)
        .where((session) => session.id.isNotEmpty)
        .toList(growable: false);
  }

  @override
  Future<List<MobileChatMessage>> loadHistory(String sessionId) async {
    final response = await _methodChannel.invokeMapMethod<Object?, Object?>(
      'loadHistory',
      <String, Object?>{'sessionId': sessionId},
    );
    final rows = response?['messages'];
    if (rows is! List) return const [];
    final messages = <MobileChatMessage>[];
    final lastUserIndexes = <int>[];
    final toolOwners = <String, int>{};
    final toolNames = <String, String>{};
    final resultRows = <Map<Object?, Object?>>[];

    for (final row in rows.whereType<Map>()) {
      final message = Map<Object?, Object?>.from(row);
      if (message['display_kind']?.toString() == 'hidden') continue;
      final role = (message['role'] ?? message['sender'] ?? '')
          .toString()
          .toLowerCase();
      if (role == 'tool') {
        resultRows.add(message);
        continue;
      }

      final isUser = role == 'user' || role == 'human';
      if (!isUser && role != 'assistant') continue;
      final calls = _readToolCalls(message['tool_calls']);
      if (!isUser && calls.isNotEmpty) {
        final owner = lastUserIndexes.isEmpty ? null : lastUserIndexes.last;
        if (owner != null) {
          for (final call in calls) {
            final id = _firstString(call, const ['id', 'tool_call_id']);
            final name = _safeToolName(call);
            if (id == null) continue;
            final label = _displayToolName(name);
            toolOwners[id] = owner;
            toolNames[id] = name;
            final previous = messages[owner];
            messages[owner] = previous.copyWith(
              executionSteps: [
                ...previous.executionSteps,
                ChatToolProgress(
                  id: id,
                  name: name,
                  detail: label,
                  summary: 'قيد التنفيذ: $label',
                  running: true,
                ),
              ],
            );
          }
        }
      }

      final text = _displayMessageContent(message).trim();
      if (text.isEmpty) continue;
      messages.add(MobileChatMessage(fromUser: isUser, text: text));
      if (isUser) lastUserIndexes.add(messages.length - 1);
    }

    final artifactsByOwner = <int, Set<String>>{};
    for (final result in resultRows) {
      final id = _firstString(result, const ['tool_call_id', 'toolCallId']);
      final owner = id == null ? null : toolOwners[id];
      if (id == null || owner == null) continue;
      final isError = _toolResultFailed(result);
      final prior = messages[owner];
      messages[owner] = prior.copyWith(
        executionSteps: prior.executionSteps
            .map(
              (step) => step.id == id
                  ? step.copyWith(
                      summary: isError
                          ? 'تعذرت: ${step.detail}'
                          : 'اكتملت: ${step.detail}',
                      running: false,
                      failed: isError,
                    )
                  : step,
            )
            .toList(growable: false),
      );
      if (!isError) {
        final resultMap = _toolResultContentMap(result['content']);
        if (resultMap.isNotEmpty && resultMap['error'] == null) {
          final paths = <String>{};
          final modified = resultMap['files_modified'];
          if (modified is List) {
            paths.addAll(
              modified
                  .map((path) => path?.toString().trim() ?? '')
                  .where((path) => path.isNotEmpty),
            );
          }
          final resolved = resultMap['resolved_path']?.toString().trim();
          if (resolved != null &&
              resolved.isNotEmpty &&
              toolNames[id]?.endsWith('write_file') == true) {
            paths.add(resolved);
          }
          if (paths.isNotEmpty) {
            artifactsByOwner.putIfAbsent(owner, () => <String>{}).addAll(paths);
          }
        }
      }
    }

    for (final entry in artifactsByOwner.entries) {
      var nextUserIndex = messages.length;
      for (final index in lastUserIndexes) {
        if (index > entry.key) {
          nextUserIndex = index;
          break;
        }
      }
      var targetIndex = -1;
      for (var index = entry.key + 1; index < nextUserIndex; index++) {
        if (!messages[index].fromUser) targetIndex = index;
      }
      if (targetIndex < 0) continue;
      final message = messages[targetIndex];
      messages[targetIndex] = message.copyWith(
        artifactPaths: <String>{
          ...message.artifactPaths,
          ...entry.value,
        }.toList(growable: false),
      );
    }
    return messages;
  }

  @override
  Future<MobileSubscriptionOverview> loadSubscriptionOverview() async {
    final response = await _subscriptionMethodChannel
        .invokeMapMethod<Object?, Object?>('loadSubscriptionOverview');
    if (response == null) {
      throw PlatformException(
        code: 'subscription_response_missing',
        message: 'لم يُرجع الخادم بيانات الاشتراك.',
      );
    }
    return MobileSubscriptionOverview.fromChannelMap(response);
  }

  @override
  Future<MobileCronOverview> loadCronOverview() async {
    final response = await _cronMethodChannel.invokeMapMethod<Object?, Object?>(
      'loadCronOverview',
    );
    if (response == null) {
      throw PlatformException(
        code: 'cron_response_missing',
        message: 'لم يُرجع الخادم بيانات المهام المجدولة.',
      );
    }
    return MobileCronOverview.fromChannelMap(response);
  }

  @override
  Future<void> createCronJob({
    required String name,
    required String schedule,
    required String prompt,
  }) async {
    await _cronMethodChannel.invokeMapMethod<Object?, Object?>(
      'createCronJob',
      <String, Object?>{'name': name, 'schedule': schedule, 'prompt': prompt},
    );
  }

  @override
  Future<void> setCronJobPaused(String jobId, bool paused) async {
    await _cronMethodChannel.invokeMapMethod<Object?, Object?>(
      'setCronJobPaused',
      <String, Object?>{'jobId': jobId, 'paused': paused},
    );
  }

  @override
  Future<void> deleteCronJob(String jobId) async {
    await _cronMethodChannel.invokeMapMethod<Object?, Object?>(
      'deleteCronJob',
      <String, Object?>{'jobId': jobId},
    );
  }

  @override
  Future<MobileSubscriptionAdminAccount> lookupSubscriptionAccount(
    String identifier,
  ) async {
    final response = await _subscriptionMethodChannel
        .invokeMapMethod<Object?, Object?>(
          'lookupSubscriptionAccount',
          <String, Object?>{'identifier': identifier},
        );
    if (response == null) {
      throw PlatformException(
        code: 'subscription_lookup_missing',
        message: 'لم يُرجع الخادم بيانات الحساب.',
      );
    }
    return MobileSubscriptionAdminAccount.fromMap(response);
  }

  @override
  Future<MobileSubscriptionAdminAccount> grantSubscription({
    required String identifier,
    required String plan,
    required int durationDays,
  }) async {
    final response = await _subscriptionMethodChannel
        .invokeMapMethod<Object?, Object?>(
          'grantSubscription',
          <String, Object?>{
            'identifier': identifier,
            'plan': plan,
            'durationDays': durationDays,
          },
        );
    if (response == null) {
      throw PlatformException(
        code: 'subscription_grant_missing',
        message: 'لم يُرجع الخادم نتيجة منح الخطة.',
      );
    }
    return MobileSubscriptionAdminAccount.fromMap(response);
  }

  @override
  Future<void> openChat({String? sessionId}) async {
    await _methodChannel.invokeMethod<Object?>('openChat', <String, Object?>{
      'sessionId': sessionId,
    });
  }

  @override
  Future<void> closeChat() async {
    await _methodChannel.invokeMethod<Object?>('closeChat');
  }

  @override
  Future<void> openExternalUrl(String url) async {
    await _methodChannel.invokeMethod<Object?>(
      'openExternalUrl',
      <String, Object?>{'url': url},
    );
  }

  @override
  Future<MobileUploadedAttachment?> pickAndUploadAttachment() async {
    final response = await _methodChannel.invokeMapMethod<Object?, Object?>(
      'pickAndUploadAttachment',
    );
    if (response == null) return null;
    final attachment = MobileUploadedAttachment.fromMap(response);
    if (attachment.path.isEmpty) {
      throw PlatformException(
        code: 'invalid_upload_response',
        message: 'لم يُرجع الخادم مسار الملف.',
      );
    }
    return attachment;
  }

  @override
  Future<MobileAgentFile> getAgentFileMetadata(String path) async {
    final response = await _methodChannel.invokeMapMethod<Object?, Object?>(
      'getAgentFileMetadata',
      <String, Object?>{'path': path},
    );
    if (response == null) {
      throw PlatformException(
        code: 'agent_file_metadata_missing',
        message: 'تعذر قراءة بيانات الملف.',
      );
    }
    return MobileAgentFile.fromMap(response);
  }

  @override
  Future<MobileAgentFilePreview> readAgentFilePreview(String path) async {
    final response = await _methodChannel.invokeMapMethod<Object?, Object?>(
      'readAgentFilePreview',
      <String, Object?>{'path': path},
    );
    if (response == null) {
      throw PlatformException(
        code: 'agent_file_preview_missing',
        message: 'تعذر معاينة محتوى الملف.',
      );
    }
    return MobileAgentFilePreview.fromMap(response);
  }

  @override
  Future<void> downloadAgentFile(String path) async {
    await _methodChannel.invokeMethod<Object?>(
      'downloadAgentFile',
      <String, Object?>{'path': path},
    );
  }

  @override
  Future<void> shareAgentFile(String path) async {
    await _methodChannel.invokeMethod<Object?>(
      'shareAgentFile',
      <String, Object?>{'path': path},
    );
  }

  @override
  Future<String> sendMessage(
    String sessionId,
    String message, {
    List<MobileUploadedAttachment> attachments = const [],
  }) async {
    final requestId = await _methodChannel.invokeMethod<String>(
      'sendMessage',
      <String, Object?>{
        'sessionId': sessionId,
        'message': message,
        'attachments': attachments
            .map((attachment) => attachment.path)
            .toList(),
      },
    );
    if (requestId == null || requestId.isEmpty) {
      throw PlatformException(
        code: 'send_request_id_missing',
        message: 'لم يُرجع الهاتف معرّف طلب الإرسال.',
      );
    }
    return requestId;
  }

  @override
  Future<MobileModelOptions> loadModelOptions({bool refresh = false}) async {
    final response = await _methodChannel.invokeMapMethod<Object?, Object?>(
      'modelOptions',
      <String, Object?>{'refresh': refresh},
    );
    if (response == null)
      throw PlatformException(
        code: 'model_options_missing',
        message: 'تعذر تحميل خيارات النماذج.',
      );
    return MobileModelOptions.fromMap(response);
  }

  @override
  Future<MobileModelProvider> saveModelKey({
    required String slug,
    required String apiKey,
  }) async {
    final response = await _methodChannel.invokeMapMethod<Object?, Object?>(
      'saveModelKey',
      <String, Object?>{'slug': slug, 'apiKey': apiKey},
    );
    final provider = response?['provider'];
    if (provider is! Map)
      throw PlatformException(
        code: 'model_key_missing',
        message: 'لم يُرجع الخادم المزوّد بعد حفظ المفتاح.',
      );
    return MobileModelProvider.fromMap(Map<Object?, Object?>.from(provider));
  }

  @override
  Future<void> setChatModel(String value) async {
    await _methodChannel.invokeMethod<Object?>(
      'setChatModel',
      <String, Object?>{'value': value},
    );
  }

  @override
  Future<void> respondApproval({
    required String sessionId,
    required String requestId,
    required String choice,
    bool all = false,
  }) async {
    await _methodChannel.invokeMethod<Object?>(
      'respondApproval',
      <String, Object?>{
        'sessionId': sessionId,
        'requestId': requestId,
        'choice': choice,
        'all': all,
      },
    );
  }

  @override
  Future<void> respondClarify({
    required String sessionId,
    required String requestId,
    required String answer,
    String? questionId,
  }) async {
    await _methodChannel.invokeMethod<Object?>(
      'respondClarify',
      <String, Object?>{
        'sessionId': sessionId,
        'requestId': requestId,
        'answer': answer,
        'questionId': questionId,
      },
    );
  }

  @override
  Future<Map<Object?, Object?>> executeMobilePlan(
    List<Map<String, Object?>> steps,
  ) async {
    final response = await _methodChannel.invokeMapMethod<Object?, Object?>(
      'executeMobilePlan',
      <String, Object?>{'steps': steps},
    );
    if (response == null) {
      throw PlatformException(
        code: 'mobile_action_result_missing',
        message: 'لم يُرجع الهاتف نتيجة تنفيذ الخطة.',
      );
    }
    return response;
  }

  @override
  Future<void> respondMobileAction({
    required String sessionId,
    required String actionId,
    required Map<String, Object?> result,
  }) async {
    await _methodChannel.invokeMethod<Object?>(
      'respondMobileAction',
      <String, Object?>{
        'sessionId': sessionId,
        'actionId': actionId,
        'result': result,
      },
    );
  }

  @override
  Future<bool> isAccessibilityServiceEnabled() async {
    return await _methodChannel.invokeMethod<bool>(
          'isAccessibilityServiceEnabled',
        ) ??
        false;
  }

  @override
  Future<void> openAccessibilitySettings() async {
    await _methodChannel.invokeMethod<Object?>('openAccessibilitySettings');
  }

  @override
  Future<void> openNotificationSettings() async {
    await _methodChannel.invokeMethod<Object?>('openNotificationSettings');
  }
}

List<Map<Object?, Object?>> _readRows(Map<Object?, Object?>? response) {
  final rows = response?['sessions'];
  if (rows is List) {
    return rows.whereType<Map>().map(Map<Object?, Object?>.from).toList();
  }
  final data = response?['data'];
  if (data is Map) {
    final nested = data['sessions'];
    if (nested is List) {
      return nested.whereType<Map>().map(Map<Object?, Object?>.from).toList();
    }
  }
  return const [];
}

String? _firstString(Map<Object?, Object?> map, List<String> keys) {
  for (final key in keys) {
    final value = map[key]?.toString().trim();
    if (value != null && value.isNotEmpty && value != 'null') return value;
  }
  return null;
}

String _displayMessageContent(Map<Object?, Object?> message) {
  final content =
      (message['display_content'] ??
              message['content'] ??
              message['text'] ??
              '')
          .toString();
  const attachmentHeader = 'المرفقات المرفوعة والمتاحة للفحص:';
  final headerIndex = content.indexOf(attachmentHeader);
  if (headerIndex < 0) return content;

  final visibleText = content.substring(0, headerIndex).trimRight();
  final names = content
      .substring(headerIndex + attachmentHeader.length)
      .split('\n')
      .map((line) => line.trim().replaceFirst(RegExp(r'^[-*]\s*'), ''))
      .where((line) => line.isNotEmpty)
      .map((path) => path.replaceAll('\\', '/').split('/').last.trim())
      .where((name) => name.isNotEmpty && name != '.' && name != '..')
      .toList(growable: false);
  if (names.isEmpty) return visibleText;
  if (visibleText == 'يرجى فحص الملف المرفق.') {
    return 'يرجى فحص الملف المرفق: ${names.join('، ')}';
  }
  return '$visibleText\n\nالمرفقات: ${names.join('، ')}';
}

List<Map<Object?, Object?>> _readToolCalls(Object? raw) {
  Object? value = raw;
  if (value is String) {
    try {
      value = jsonDecode(value);
    } on FormatException {
      return const [];
    }
  }
  if (value is! List) return const [];
  return value
      .whereType<Map>()
      .map((call) => Map<Object?, Object?>.from(call))
      .toList(growable: false);
}

Map<Object?, Object?> _toolResultContentMap(Object? raw) {
  if (raw is Map) return Map<Object?, Object?>.from(raw);
  if (raw is! String) return const <Object?, Object?>{};
  try {
    final decoded = jsonDecode(raw);
    return decoded is Map
        ? Map<Object?, Object?>.from(decoded)
        : const <Object?, Object?>{};
  } on FormatException {
    return const <Object?, Object?>{};
  }
}

String _safeToolName(Map<Object?, Object?> call) {
  final function = call['function'];
  final functionMap = function is Map
      ? Map<Object?, Object?>.from(function)
      : const <Object?, Object?>{};
  final rawName =
      _firstString(call, const ['name', 'tool_name']) ??
      _firstString(functionMap, const ['name']);
  if (rawName == null) return 'أداة';
  final safeName = rawName.replaceAll(RegExp(r'[^\w.-]'), '');
  if (safeName.isEmpty) return 'أداة';
  return safeName.length > 48 ? safeName.substring(0, 48) : safeName;
}

String _displayToolName(String name) {
  final shortName = name.split('.').last.toLowerCase();
  if (shortName.contains('mobile_execute_plan')) return 'تنفيذ إجراءات الهاتف';
  if (shortName.contains('search')) return 'البحث عن معلومات';
  if (shortName.contains('browser') || shortName == 'fetch') {
    return 'فتح صفحة ويب';
  }
  if (shortName.contains('read')) return 'قراءة محتوى';
  if (shortName.contains('write') || shortName.contains('edit')) {
    return 'تعديل محتوى';
  }
  if (shortName.contains('exec') || shortName.contains('shell')) {
    return 'تنفيذ أداة';
  }
  return shortName.replaceAll('_', ' ');
}

bool _toolResultFailed(Map<Object?, Object?> result) {
  bool failedMap(Map<Object?, Object?> map) {
    if (map['is_error'] == true || map['isError'] == true) return true;
    if (map['success'] == false || map['ok'] == false) return true;
    final error = map['error'];
    if (error != null && error.toString().trim().isNotEmpty) return true;
    final status = (map['status'] ?? map['state'] ?? '')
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

  if (failedMap(result)) return true;
  final content = result['content'];
  if (content is Map) {
    return failedMap(Map<Object?, Object?>.from(content));
  }
  if (content is String) {
    final normalized = content.trimLeft().toLowerCase();
    if (normalized.startsWith('error:') ||
        normalized.startsWith('failed:') ||
        normalized.startsWith('failure:')) {
      return true;
    }
    try {
      final decoded = jsonDecode(content);
      if (decoded is Map) {
        return failedMap(Map<Object?, Object?>.from(decoded));
      }
    } on FormatException {
      return false;
    }
  }
  return false;
}

int? _readInt(Map<Object?, Object?> map, String key) {
  final value = map[key];
  return value is int ? value : int.tryParse(value?.toString() ?? '');
}
