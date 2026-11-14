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
    this.artifactPaths = const [],
  });

  final bool fromUser;
  final String text;
  final String? localId;
  final bool streaming;
  final bool pendingDelivery;
  final List<ChatToolProgress> executionSteps;
  final List<String> artifactPaths;

  MobileChatMessage copyWith({
    bool? fromUser,
    String? text,
    String? localId,
    bool? streaming,
    bool? pendingDelivery,
    List<ChatToolProgress>? executionSteps,
    List<String>? artifactPaths,
  }) {
    return MobileChatMessage(
      fromUser: fromUser ?? this.fromUser,
      text: text ?? this.text,
      localId: localId ?? this.localId,
      streaming: streaming ?? this.streaming,
      pendingDelivery: pendingDelivery ?? this.pendingDelivery,
      executionSteps: executionSteps ?? this.executionSteps,
      artifactPaths: artifactPaths ?? this.artifactPaths,
    );
  }
}

class MobileAgentFile {
  const MobileAgentFile({
    required this.name,
    required this.path,
    required this.size,
    required this.mimeType,
  });

  final String name;
  final String path;
  final int size;
  final String mimeType;

  factory MobileAgentFile.fromMap(Map<Object?, Object?> map) {
    final parsedSize = int.tryParse(map['size']?.toString() ?? '') ?? 0;
    return MobileAgentFile(
      name: map['name']?.toString() ?? 'ملف الوكيل',
      path: map['path']?.toString() ?? '',
      size: parsedSize,
      mimeType: map['mime_type']?.toString() ?? 'application/octet-stream',
    );
  }
}

class MobileAgentFilePreview {
  const MobileAgentFilePreview({
    required this.text,
    required this.size,
    required this.truncated,
  });

  final String text;
  final int size;
  final bool truncated;

  factory MobileAgentFilePreview.fromMap(Map<Object?, Object?> map) {
    return MobileAgentFilePreview(
      text: map['text']?.toString() ?? '',
      size: int.tryParse(map['size']?.toString() ?? '') ?? 0,
      truncated: map['truncated'] == true,
    );
  }
}
