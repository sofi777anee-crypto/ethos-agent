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

class MobileModelProvider {
  const MobileModelProvider({
    required this.slug,
    required this.name,
    required this.models,
    this.authenticated = false,
    this.authType = '',
    this.keyEnv = '',
  });
  final String slug;
  final String name;
  final List<String> models;
  final bool authenticated;
  final String authType;
  final String keyEnv;

  bool get supportsApiKey => authType == 'api_key' || keyEnv.isNotEmpty;

  factory MobileModelProvider.fromMap(Map<Object?, Object?> map) =>
      MobileModelProvider(
        slug: map['slug']?.toString() ?? '',
        name: map['name']?.toString() ?? map['slug']?.toString() ?? '',
        models: (map['models'] is List)
            ? (map['models'] as List).map((item) => item.toString()).toList()
            : const [],
        authenticated: map['authenticated'] == true,
        authType:
            map['auth_type']?.toString() ?? map['authType']?.toString() ?? '',
        keyEnv: map['key_env']?.toString() ?? map['keyEnv']?.toString() ?? '',
      );
}

class MobileModelOptions {
  const MobileModelOptions({
    required this.providers,
    this.model = '',
    this.provider = '',
  });
  final List<MobileModelProvider> providers;
  final String model;
  final String provider;

  List<MobileModelProvider> get flexProviders => providers
      .where((item) => item.supportsApiKey)
      .toList(growable: false);

  MobileModelProvider? get preferredFlexProvider {
    final eligible = flexProviders;
    for (final item in eligible) {
      if (item.slug == provider) return item;
    }
    for (final item in eligible) {
      if (item.authenticated && item.models.isNotEmpty) return item;
    }
    return eligible.isEmpty ? null : eligible.first;
  }

  factory MobileModelOptions.fromMap(Map<Object?, Object?> map) =>
      MobileModelOptions(
        providers: (map['providers'] is List)
            ? (map['providers'] as List)
                  .whereType<Map>()
                  .map(
                    (row) => MobileModelProvider.fromMap(
                      Map<Object?, Object?>.from(row),
                    ),
                  )
                  .where((item) => item.slug.isNotEmpty)
                  .toList()
            : const [],
        model: map['model']?.toString() ?? '',
        provider: map['provider']?.toString() ?? '',
      );
}

String mobileFlexErrorMessage(Object error, {String? secret}) {
  final message = error.toString();
  if (RegExp(
    r'beta_features|Flex Beta requires',
    caseSensitive: false,
  ).hasMatch(message)) {
    return 'ميزة Flex Beta غير متاحة لحسابك حاليًا. أعد تسجيل الدخول أو تواصل مع الدعم.';
  }
  final cleaned = message.replaceFirst('Exception: ', '');
  return secret == null || secret.isEmpty
      ? cleaned
      : cleaned.replaceAll(secret, '[مخفي]');
}
