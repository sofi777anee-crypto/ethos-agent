class ChatToolProgress {
  const ChatToolProgress({
    required this.id,
    required this.name,
    required this.detail,
    this.summary,
    this.running = false,
    this.failed = false,
  });

  final String id;
  final String name;
  final String detail;
  final String? summary;
  final bool running;
  final bool failed;

  ChatToolProgress copyWith({
    String? id,
    String? name,
    String? detail,
    String? summary,
    bool? running,
    bool? failed,
  }) {
    return ChatToolProgress(
      id: id ?? this.id,
      name: name ?? this.name,
      detail: detail ?? this.detail,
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
    this.streaming = false,
    this.executionSteps = const [],
  });

  final bool fromUser;
  final String text;
  final bool streaming;
  final List<ChatToolProgress> executionSteps;

  MobileChatMessage copyWith({
    bool? fromUser,
    String? text,
    bool? streaming,
    List<ChatToolProgress>? executionSteps,
  }) {
    return MobileChatMessage(
      fromUser: fromUser ?? this.fromUser,
      text: text ?? this.text,
      streaming: streaming ?? this.streaming,
      executionSteps: executionSteps ?? this.executionSteps,
    );
  }
}
