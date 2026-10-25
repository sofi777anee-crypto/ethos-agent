import 'package:flutter/services.dart';

class AuthSnapshot {
  const AuthSnapshot({
    this.signedIn = false,
    this.pending = false,
    this.serverUrl,
    this.userId,
    this.displayName,
    this.email,
    this.provider,
    this.error,
  });

  final bool signedIn;
  final bool pending;
  final String? serverUrl;
  final String? userId;
  final String? displayName;
  final String? email;
  final String? provider;
  final String? error;

  factory AuthSnapshot.fromMap(Map<Object?, Object?> map) {
    return AuthSnapshot(
      signedIn: map['signedIn'] == true,
      pending: map['pending'] == true,
      serverUrl: map['serverUrl'] as String?,
      userId: map['userId'] as String?,
      displayName: map['displayName'] as String?,
      email: map['email'] as String?,
      provider: map['provider'] as String?,
      error: map['error'] as String?,
    );
  }
}

abstract interface class MobileAuthBridge {
  Stream<AuthSnapshot> get events;
  Future<AuthSnapshot> getAuthState();
  Future<void> beginLogin(String serverUrl);
  Future<AuthSnapshot> refresh();
  Future<AuthSnapshot> signOut();
}

class MethodChannelMobileAuthBridge implements MobileAuthBridge {
  MethodChannelMobileAuthBridge({
    MethodChannel? methodChannel,
    EventChannel? eventChannel,
  }) : _methodChannel = methodChannel ?? const MethodChannel(_authChannel),
       _eventChannel = eventChannel ?? const EventChannel(_authEventsChannel);

  static const _authChannel = 'com.ethos.mobile/auth';
  static const _authEventsChannel = 'com.ethos.mobile/auth_events';

  final MethodChannel _methodChannel;
  final EventChannel _eventChannel;

  @override
  Stream<AuthSnapshot> get events => _eventChannel
      .receiveBroadcastStream()
      .where((event) => event is Map)
      .map((event) => AuthSnapshot.fromMap(event as Map<Object?, Object?>));

  @override
  Future<AuthSnapshot> getAuthState() async {
    final result = await _methodChannel.invokeMapMethod<Object?, Object?>(
      'getAuthState',
    );
    return AuthSnapshot.fromMap(result ?? const {});
  }

  @override
  Future<void> beginLogin(String serverUrl) async {
    await _methodChannel.invokeMethod<Object?>('beginLogin', <String, Object?>{
      'serverUrl': serverUrl,
    });
  }

  @override
  Future<AuthSnapshot> refresh() async {
    final result = await _methodChannel.invokeMapMethod<Object?, Object?>(
      'refresh',
    );
    return AuthSnapshot.fromMap(result ?? const {});
  }

  @override
  Future<AuthSnapshot> signOut() async {
    final result = await _methodChannel.invokeMapMethod<Object?, Object?>(
      'signOut',
    );
    return AuthSnapshot.fromMap(result ?? const {});
  }
}
