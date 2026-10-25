import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';

import 'mobile_auth_bridge.dart';

class AuthController extends ChangeNotifier {
  AuthController({MobileAuthBridge? bridge})
    : _bridge = bridge ?? MethodChannelMobileAuthBridge() {
    _eventSubscription = _bridge.events.listen(
      _acceptSnapshot,
      onError: (Object error) => _setError(_messageFor(error)),
    );
    unawaited(load());
  }

  final MobileAuthBridge _bridge;
  late final StreamSubscription<AuthSnapshot> _eventSubscription;

  AuthSnapshot _snapshot = const AuthSnapshot();
  bool _busy = true;
  bool _disposed = false;

  AuthSnapshot get snapshot => _snapshot;
  bool get busy => _busy;

  Future<void> load() async {
    _setBusy(true);
    try {
      _acceptSnapshot(await _bridge.getAuthState());
    } catch (error) {
      _setError(_messageFor(error));
    } finally {
      _setBusy(false);
    }
  }

  Future<void> beginLogin(String serverUrl) async {
    _setBusy(true);
    _setError(null);
    try {
      await _bridge.beginLogin(serverUrl.trim());
      _snapshot = AuthSnapshot(
        signedIn: _snapshot.signedIn,
        pending: true,
        serverUrl: serverUrl.trim(),
      );
      _notify();
    } catch (error) {
      _setError(_messageFor(error));
    } finally {
      _setBusy(false);
    }
  }

  Future<void> refresh() async {
    _setBusy(true);
    _setError(null);
    try {
      _acceptSnapshot(await _bridge.refresh());
    } catch (error) {
      _setError(_messageFor(error));
    } finally {
      _setBusy(false);
    }
  }

  Future<void> signOut() async {
    _setBusy(true);
    try {
      _acceptSnapshot(await _bridge.signOut());
    } catch (error) {
      _setError(_messageFor(error));
    } finally {
      _setBusy(false);
    }
  }

  void _acceptSnapshot(AuthSnapshot value) {
    if (_disposed) return;
    _snapshot = value;
    _notify();
  }

  void _setError(String? message) {
    if (_disposed) return;
    _snapshot = AuthSnapshot(
      signedIn: _snapshot.signedIn,
      pending: _snapshot.pending,
      serverUrl: _snapshot.serverUrl,
      userId: _snapshot.userId,
      displayName: _snapshot.displayName,
      email: _snapshot.email,
      provider: _snapshot.provider,
      error: message,
    );
    _notify();
  }

  void _setBusy(bool value) {
    if (_disposed) return;
    _busy = value;
    _notify();
  }

  String _messageFor(Object error) {
    if (error is PlatformException && error.message?.isNotEmpty == true) {
      return error.message!;
    }
    return 'تعذر التواصل مع خدمة تسجيل الدخول في Android.';
  }

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    unawaited(_eventSubscription.cancel());
    super.dispose();
  }
}
