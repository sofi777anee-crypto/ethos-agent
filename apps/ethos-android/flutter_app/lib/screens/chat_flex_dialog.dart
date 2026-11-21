import 'package:flutter/material.dart';

import '../services/mobile_runtime_controller.dart';

class FlexDialog extends StatefulWidget {
  const FlexDialog({required this.controller, super.key});
  final MobileRuntimeController controller;

  @override
  State<FlexDialog> createState() => _FlexDialogState();
}

class _FlexDialogState extends State<FlexDialog> {
  final _key = TextEditingController();
  String? _providerSlug;
  String _model = '';
  bool _showKey = false;
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _selectFirstProvider();
  }

  @override
  void dispose() {
    _key.dispose();
    super.dispose();
  }

  List<dynamic> get _providers =>
      widget.controller.modelOptions?.providers
          .where(
            (provider) =>
                provider.authType.isEmpty || provider.authType == 'api_key',
          )
          .toList() ??
      const [];

  dynamic get _provider {
    final matches = _providers
        .where((item) => item.slug == _providerSlug)
        .toList();
    return matches.isEmpty ? null : matches.first;
  }

  void _selectFirstProvider() {
    final providers = _providers;
    if (providers.isEmpty) return;
    final currentMatches = providers
        .where((item) => item.slug == widget.controller.modelOptions?.provider)
        .toList();
    final current = currentMatches.isEmpty ? null : currentMatches.first;
    final selected = current ?? providers.first;
    _providerSlug = selected.slug;
    _model = selected.models.isEmpty ? '' : selected.models.first;
  }

  Future<void> _saveKey() async {
    if (_providerSlug == null || _key.text.trim().isEmpty || _busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.controller.saveFlexKey(
        slug: _providerSlug!,
        apiKey: _key.text.trim(),
      );
      _key.clear();
      _showKey = false;
      final provider = _provider;
      _model = provider == null || provider.models.isEmpty
          ? ''
          : provider.models.first;
    } catch (error) {
      _error = error.toString().replaceFirst('Exception: ', '');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _activate() async {
    final provider = _provider;
    if (provider == null || !provider.authenticated || _model.isEmpty || _busy)
      return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.controller.activateFlex(_model, provider.slug);
      if (mounted) Navigator.of(context).pop();
    } catch (error) {
      if (mounted)
        setState(() {
          _busy = false;
          _error = error.toString().replaceFirst('Exception: ', '');
        });
    }
  }

  Future<void> _reset() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.controller.resetFlex();
      if (mounted) Navigator.of(context).pop();
    } catch (error) {
      if (mounted)
        setState(() {
          _busy = false;
          _error = error.toString().replaceFirst('Exception: ', '');
        });
    }
  }

  @override
  Widget build(BuildContext context) {
    final provider = _provider;
    return Directionality(
      textDirection: TextDirection.rtl,
      child: AlertDialog(
        title: Row(
          children: [
            const Icon(Icons.key_rounded, color: Colors.deepPurple),
            const SizedBox(width: 8),
            const Text('Ethos Flex'),
            const SizedBox(width: 8),
            const Chip(label: Text('Beta')),
          ],
        ),
        content: SizedBox(
          width: 420,
          child: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text('استخدم مفتاحك ومزوّدك في هذه المحادثة فقط.'),
                const SizedBox(height: 12),
                const Text(
                  'المفتاح يُحفظ ولا يُعرض مجدداً، وقد يفرض مزوّدك رسوماً مباشرة.',
                ),
                const SizedBox(height: 16),
                if (_providers.isEmpty)
                  const Text('لا توجد مزوّدات API key متاحة حالياً.'),
                if (_providers.isNotEmpty) ...[
                  const Text('1. مزوّد الخدمة'),
                  const SizedBox(height: 6),
                  DropdownButtonFormField<String>(
                    value: _providerSlug,
                    items: [
                      for (final item in _providers)
                        DropdownMenuItem(
                          value: item.slug,
                          child: Text(item.name),
                        ),
                    ],
                    onChanged: _busy
                        ? null
                        : (value) {
                            final next = _providers.firstWhere(
                              (item) => item.slug == value,
                            );
                            setState(() {
                              _providerSlug = value;
                              _model = next.models.isEmpty
                                  ? ''
                                  : next.models.first;
                              _showKey = false;
                              _key.clear();
                            });
                          },
                  ),
                  if (provider != null &&
                      (!provider.authenticated || _showKey)) ...[
                    const SizedBox(height: 14),
                    const Text('2. مفتاح API'),
                    const SizedBox(height: 6),
                    TextField(
                      controller: _key,
                      obscureText: true,
                      enabled: !_busy,
                      decoration: InputDecoration(
                        hintText: 'الصق المفتاح هنا',
                        suffixIcon: IconButton(
                          icon: const Icon(Icons.save_rounded),
                          onPressed: _saveKey,
                        ),
                      ),
                    ),
                    const SizedBox(height: 4),
                    const Text(
                      'لن نعرض قيمة المفتاح بعد الحفظ.',
                      style: TextStyle(fontSize: 12),
                    ),
                  ],
                  if (provider?.authenticated == true && !_showKey) ...[
                    const SizedBox(height: 10),
                    Text(
                      '✓ المزوّد جاهز للاستخدام',
                      style: TextStyle(color: Colors.green),
                    ),
                    TextButton(
                      onPressed: _busy
                          ? null
                          : () => setState(() => _showKey = true),
                      child: const Text('تحديث المفتاح'),
                    ),
                    const SizedBox(height: 8),
                    const Text('3. النموذج'),
                    const SizedBox(height: 6),
                    DropdownButtonFormField<String>(
                      value: provider!.models.contains(_model) ? _model : null,
                      items: [
                        for (final model in provider.models)
                          DropdownMenuItem(
                            value: model,
                            child: Text(model, overflow: TextOverflow.ellipsis),
                          ),
                      ],
                      onChanged: _busy
                          ? null
                          : (value) => setState(() => _model = value ?? ''),
                    ),
                  ],
                ],
                if (_error != null) ...[
                  const SizedBox(height: 12),
                  Text(_error!, style: const TextStyle(color: Colors.red)),
                ],
              ],
            ),
          ),
        ),
        actions: [
          if (widget.controller.flexActive)
            TextButton(
              onPressed: _busy ? null : _reset,
              child: const Text('العودة للنموذج الافتراضي'),
            ),
          TextButton(
            onPressed: _busy ? null : () => Navigator.of(context).pop(),
            child: const Text('إلغاء'),
          ),
          FilledButton(
            onPressed: _busy ? null : _activate,
            child: Text(_busy ? 'جارٍ التنفيذ…' : 'تفعيل Flex'),
          ),
        ],
      ),
    );
  }
}
