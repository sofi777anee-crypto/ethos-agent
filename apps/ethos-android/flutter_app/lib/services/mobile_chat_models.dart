class ChatToolProgress {
  const ChatToolProgress({
    required this.id,
    required this.name,
    required this.detail,
    this.context = '',
    this.summary,
    this.running = false,
    this.failed = false,
  });

  final String id;
  final String name;
  final String detail;
  final String context;
  final String? summary;
  final bool running;
  final bool failed;

  ChatToolProgress copyWith({
    String? id,
    String? name,
    String? detail,
    String? context,
    String? summary,
    bool? running,
    bool? failed,
  }) {
    return ChatToolProgress(
      id: id ?? this.id,
      name: name ?? this.name,
      detail: detail ?? this.detail,
      context: context ?? this.context,
      summary: summary ?? this.summary,
      running: running ?? this.running,
      failed: failed ?? this.failed,
    );
  }
}

class MobileChatMessage {
  const MobileChatMessage({
    required this.fromUser,
    required this.text,
    this.localId,
    this.streaming = false,
    this.pendingDelivery = false,
    this.executionSteps = const [],
  });

  final bool fromUser;
  final String text;
  final String? localId;
  final bool streaming;
  final bool pendingDelivery;
  final List<ChatToolProgress> executionSteps;

  MobileChatMessage copyWith({
    bool? fromUser,
    String? text,
    String? localId,
    bool? streaming,
    bool? pendingDelivery,
    List<ChatToolProgress>? executionSteps,
  }) {
    return MobileChatMessage(
      fromUser: fromUser ?? this.fromUser,
      text: text ?? this.text,
      localId: localId ?? this.localId,
      streaming: streaming ?? this.streaming,
      pendingDelivery: pendingDelivery ?? this.pendingDelivery,
      executionSteps: executionSteps ?? this.executionSteps,
    );
  }
}
