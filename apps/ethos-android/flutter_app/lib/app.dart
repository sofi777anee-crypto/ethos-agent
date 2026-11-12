import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';

import 'screens/home_shell.dart';
import 'screens/login_screen.dart';
import 'services/auth_controller.dart';
import 'services/mobile_auth_bridge.dart';
import 'services/mobile_runtime_bridge.dart';
import 'services/mobile_runtime_controller.dart';
import 'theme/app_theme.dart';
import 'widgets/ethos_startup_screen.dart';

class EthosMobileApp extends StatefulWidget {
  const EthosMobileApp({this.authBridge, this.runtimeBridge, super.key});

  final MobileAuthBridge? authBridge;
  final MobileRuntimeBridge? runtimeBridge;

  @override
  State<EthosMobileApp> createState() => _EthosMobileAppState();
}

class _EthosMobileAppState extends State<EthosMobileApp>
    with WidgetsBindingObserver {
  final _messengerKey = GlobalKey<ScaffoldMessengerState>();
  late final AuthController _authController;
  MobileRuntimeController? _runtimeController;
  String? _lastShownError;
  bool _authBootComplete = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _authController = AuthController(bridge: widget.authBridge)
      ..addListener(_onAuthChanged);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      unawaited(_resumeAfterBackground());
    }
  }

  Future<void> _resumeAfterBackground() async {
    await _authController.load();
    final runtime = _runtimeController;
    if (runtime == null) return;
    unawaited(runtime.refreshSubscription());
    runtime.reconnectIfNeeded();
  }

  void _onAuthChanged() {
    if (!mounted) return;
    if (!_authController.busy) _authBootComplete = true;
    _syncRuntimeController();
    setState(() {});
    final error = _authController.snapshot.error;
    if (error != null && error.isNotEmpty && error != _lastShownError) {
      _lastShownError = error;
      _messengerKey.currentState?.showSnackBar(SnackBar(content: Text(error)));
    }
  }

  void _syncRuntimeController() {
    if (_authController.snapshot.signedIn && _runtimeController == null) {
      final runtime = MobileRuntimeController(bridge: widget.runtimeBridge);
      _runtimeController = runtime;
      unawaited(runtime.loadSessions());
      unawaited(runtime.refreshSubscription());
    } else if (!_authController.snapshot.signedIn &&
        _runtimeController != null) {
      _runtimeController?.dispose();
      _runtimeController = null;
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _runtimeController?.dispose();
    _authController
      ..removeListener(_onAuthChanged)
      ..dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final auth = _authController.snapshot;
    return MaterialApp(
      title: 'Ethos',
      debugShowCheckedModeBanner: false,
      scaffoldMessengerKey: _messengerKey,
      theme: EthosTheme.light,
      locale: const Locale('ar'),
      supportedLocales: const [Locale('ar'), Locale('en')],
      localizationsDelegates: const [
        GlobalMaterialLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
      ],
      builder: (context, child) => Directionality(
        textDirection: TextDirection.rtl,
        child: child ?? const SizedBox.shrink(),
      ),
      home: !_authBootComplete
          ? const EthosStartupScreen()
          : auth.signedIn
          ? HomeShell(
              runtimeController: _runtimeController!,
              onLogout: _authController.signOut,
              serverUrl: auth.serverUrl,
              userId: auth.userId,
              displayName: auth.displayName,
              email: auth.email,
            )
          : LoginScreen(
              serverUrl: auth.serverUrl,
              busy: _authController.busy,
              pending: auth.pending,
              error: auth.error,
              onContinue: _authController.beginLogin,
            ),
    );
  }
}
