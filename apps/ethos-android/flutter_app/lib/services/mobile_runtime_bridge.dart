import 'package:flutter/services.dart';

import 'mobile_cron_models.dart';
import 'mobile_subscription_models.dart';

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

class MobileChatMessage {
  const MobileChatMessage({
    required this.fromUser,
    required this.text,
    this.streaming = false,
  });

  final bool fromUser;
  final String text;
  final bool streaming;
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
  Future<void> sendMessage(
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
    return rows
        .whereType<Map>()
        .map((row) {
          final message = Map<Object?, Object?>.from(row);
          final text = (message['content'] ?? message['text'] ?? '')
              .toString()
              .trim();
          final role = (message['role'] ?? message['sender'] ?? '')
              .toString()
              .toLowerCase();
          return MobileChatMessage(
            fromUser: role == 'user' || role == 'human',
            text: text,
          );
        })
        .where((message) => message.text.isNotEmpty)
        .toList(growable: false);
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
  Future<void> sendMessage(
    String sessionId,
    String message, {
    List<MobileUploadedAttachment> attachments = const [],
  }) async {
    await _methodChannel.invokeMethod<Object?>('sendMessage', <String, Object?>{
      'sessionId': sessionId,
      'message': message,
      'attachments': attachments.map((attachment) => attachment.path).toList(),
    });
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

int? _readInt(Map<Object?, Object?> map, String key) {
  final value = map[key];
  return value is int ? value : int.tryParse(value?.toString() ?? '');
}
