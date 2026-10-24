import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({
    required this.onContinue,
    this.serverUrl,
    this.busy = false,
    this.pending = false,
    this.error,
    super.key,
  });

  final Future<void> Function(String serverUrl) onContinue;
  final String? serverUrl;
  final bool busy;
  final bool pending;
  final String? error;

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  late final TextEditingController _serverController;

  @override
  void initState() {
    super.initState();
    _serverController = TextEditingController(text: widget.serverUrl ?? '');
  }

  @override
  void didUpdateWidget(covariant LoginScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.serverUrl != widget.serverUrl &&
        widget.serverUrl != _serverController.text) {
      _serverController.text = widget.serverUrl ?? '';
    }
  }

  @override
  void dispose() {
    _serverController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final waitingForBrowser = widget.pending && !widget.busy;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Align(
                    child: Container(
                      width: 76,
                      height: 76,
                      decoration: BoxDecoration(
                        color: EthosColors.accentStrong,
                        borderRadius: BorderRadius.circular(24),
                      ),
                      child: const Icon(
                        Icons.auto_awesome_rounded,
                        color: Colors.white,
                        size: 36,
                      ),
                    ),
                  ),
                  const SizedBox(height: 28),
                  Text(
                    'مرحباً بك في Ethos',
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.headlineSmall,
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'وكيلك الذكي للعمل والتحليل وبناء الأفكار.',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: EthosColors.muted, height: 1.6),
                  ),
                  const SizedBox(height: 32),
                  TextField(
                    key: const Key('server-url-field'),
                    controller: _serverController,
                    keyboardType: TextInputType.url,
                    textDirection: TextDirection.ltr,
                    textAlign: TextAlign.left,
                    enabled: !widget.busy,
                    decoration: const InputDecoration(
                      labelText: 'عنوان خادم Ethos',
                      hintText: 'https://your-ethos-server.example',
                      prefixIcon: Icon(Icons.dns_outlined),
                    ),
                  ),
                  const SizedBox(height: 14),
                  FilledButton.icon(
                    key: const Key('login-button'),
                    onPressed: widget.busy
                        ? null
                        : () => widget.onContinue(_serverController.text),
                    icon: widget.busy
                        ? const SizedBox.square(
                            dimension: 18,
                            child: CircularProgressIndicator(strokeWidth: 2),
                          )
                        : const Icon(Icons.login_rounded),
                    label: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 13),
                      child: Text(
                        widget.busy
                            ? 'جار تجهيز تسجيل الدخول…'
                            : 'تسجيل الدخول إلى Ethos',
                      ),
                    ),
                  ),
                  if (waitingForBrowser) ...[
                    const SizedBox(height: 16),
                    const _StatusMessage(
                      icon: Icons.open_in_browser_rounded,
                      color: EthosColors.accentStrong,
                      text: 'أكمل تسجيل الدخول في متصفح النظام ثم ارجع إلى التطبيق.',
                    ),
                  ],
                  if (widget.error != null && widget.error!.isNotEmpty) ...[
                    const SizedBox(height: 14),
                    _StatusMessage(
                      icon: Icons.error_outline_rounded,
                      color: Theme.of(context).colorScheme.error,
                      text: widget.error!,
                    ),
                  ],
                  const SizedBox(height: 18),
                  const _SecurityNote(),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _StatusMessage extends StatelessWidget {
  const _StatusMessage({
    required this.icon,
    required this.color,
    required this.text,
  });

  final IconData icon;
  final Color color;
  final String text;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(13),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Row(
        children: [
          Icon(icon, color: color, size: 19),
          const SizedBox(width: 10),
          Expanded(
            child: Text(text, style: TextStyle(color: color, height: 1.4)),
          ),
        ],
      ),
    );
  }
}

class _SecurityNote extends StatelessWidget {
  const _SecurityNote();

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: EthosColors.raised,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: EthosColors.border),
      ),
      child: const Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.lock_outline_rounded, size: 19, color: EthosColors.mint),
          SizedBox(width: 10),
          Expanded(
            child: Text(
              'سيتم تسجيل الدخول عبر متصفح النظام باستخدام OAuth وPKCE. لا تُدخل كلمة مرورك داخل التطبيق.',
              style: TextStyle(
                color: EthosColors.muted,
                height: 1.45,
                fontSize: 12,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
