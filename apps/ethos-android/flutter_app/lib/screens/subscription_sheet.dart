import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../services/mobile_runtime_controller.dart';
import '../services/mobile_subscription_models.dart';

class SubscriptionSheet extends StatefulWidget {
  const SubscriptionSheet({required this.controller, super.key});

  final MobileRuntimeController controller;

  static Future<void> show(
    BuildContext context,
    MobileRuntimeController controller,
  ) {
    return showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: Colors.transparent,
      builder: (_) => SubscriptionSheet(controller: controller),
    );
  }

  @override
  State<SubscriptionSheet> createState() => _SubscriptionSheetState();
}

class _SubscriptionSheetState extends State<SubscriptionSheet> {
  static const _ink = Color(0xFF24262A);
  static const _muted = Color(0xFF73777D);
  static const _line = Color(0xFFE7E9EC);
  static const _accent = Color(0xFF2876D2);

  final _adminIdentifier = TextEditingController();
  final _durationDays = TextEditingController(text: '30');
  MobileSubscriptionAdminAccount? _adminAccount;
  String _adminPlan = 'standard';
  bool _adminBusy = false;
  String? _adminError;
  String? _adminNotice;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) unawaited(widget.controller.refreshSubscription());
    });
  }

  @override
  void dispose() {
    _adminIdentifier.dispose();
    _durationDays.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return FractionallySizedBox(
      heightFactor: 0.94,
      child: DecoratedBox(
        decoration: const BoxDecoration(
          color: Color(0xFFF8F9FA),
          borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
        ),
        child: Column(
          children: [
            _header(context),
            Expanded(
              child: AnimatedBuilder(
                animation: widget.controller,
                builder: (context, _) => _content(),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _header(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 6, 12, 8),
      child: Row(
        children: [
          SizedBox(
            width: 42,
            height: 42,
            child: IconButton(
              key: const Key('subscription-refresh'),
              tooltip: 'تحديث بيانات الاشتراك',
              padding: EdgeInsets.zero,
              constraints: const BoxConstraints.tightFor(width: 42, height: 42),
              onPressed: widget.controller.loadingSubscription
                  ? null
                  : widget.controller.refreshSubscription,
              icon: widget.controller.loadingSubscription
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.refresh_rounded),
            ),
          ),
          Expanded(
            child: Text(
              'الاشتراك والرصيد',
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              textAlign: TextAlign.center,
              style: const TextStyle(
                color: _ink,
                fontSize: 19,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
          SizedBox(
            width: 42,
            height: 42,
            child: IconButton(
              tooltip: 'إغلاق',
              padding: EdgeInsets.zero,
              constraints: const BoxConstraints.tightFor(width: 42, height: 42),
              onPressed: () => Navigator.of(context).pop(),
              icon: const Icon(Icons.close_rounded),
            ),
          ),
        ],
      ),
    );
  }

  Widget _content() {
    final overview = widget.controller.subscriptionOverview;
    if (overview == null) {
      if (widget.controller.loadingSubscription) {
        return const Center(child: CircularProgressIndicator());
      }
      return _loadFailure();
    }

    final publicPlans = overview.plans
        .where(
          (plan) => const {'standard', 'custom', 'extended'}.contains(plan.id),
        )
        .toList(growable: false);
    final grantPlans = overview.plans
        .where((plan) => plan.id != 'free')
        .toList(growable: false);

    return ListView(
      key: const Key('subscription-scroll-list'),
      padding: const EdgeInsets.fromLTRB(16, 4, 16, 28),
      children: [
        if (widget.controller.subscriptionError != null)
          _staleDataNotice(widget.controller.subscriptionError!),
        _currentPlanCard(overview),
        const SizedBox(height: 12),
        _usageCard(overview),
        const SizedBox(height: 16),
        Row(
          children: [
            const Expanded(
              child: Text(
                'الخطط المتاحة',
                style: TextStyle(
                  color: _ink,
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
            if (widget.controller.loadingSubscription)
              const SizedBox(
                width: 15,
                height: 15,
                child: CircularProgressIndicator(strokeWidth: 2),
              ),
          ],
        ),
        const SizedBox(height: 8),
        const Text(
          'تُعرض حدود الخطط وميزاتها من الخادم. الشراء والدفع الإلكتروني غير متاحين حالياً.',
          style: TextStyle(color: _muted, fontSize: 12, height: 1.5),
        ),
        const SizedBox(height: 10),
        if (publicPlans.isEmpty)
          _simpleNotice('تعذر تحميل قائمة الخطط من الخادم.')
        else
          for (final plan in publicPlans) ...[
            _planCard(plan, overview),
            const SizedBox(height: 10),
          ],
        if (overview.canManageSubscriptions) ...[
          const SizedBox(height: 8),
          _adminSection(overview, grantPlans),
        ],
      ],
    );
  }

  Widget _loadFailure() {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.cloud_off_outlined, size: 36, color: _muted),
            const SizedBox(height: 12),
            Text(
              widget.controller.subscriptionError ?? 'تعذر تحميل الاشتراك.',
              textAlign: TextAlign.center,
              style: const TextStyle(color: _ink, height: 1.5),
            ),
            const SizedBox(height: 14),
            OutlinedButton.icon(
              onPressed: widget.controller.refreshSubscription,
              icon: const Icon(Icons.refresh_rounded),
              label: const Text('إعادة المحاولة'),
            ),
          ],
        ),
      ),
    );
  }

  Widget _staleDataNotice(String message) {
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: const Color(0xFFFFF7E8),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFFFE0A6)),
      ),
      child: Row(
        children: [
          const Icon(Icons.info_outline_rounded, color: Color(0xFF8B5B00)),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              '$message تُعرض آخر بيانات محفوظة إن وُجدت.',
              style: const TextStyle(color: Color(0xFF6E4A08), fontSize: 12),
            ),
          ),
        ],
      ),
    );
  }

  Widget _currentPlanCard(MobileSubscriptionOverview overview) {
    final periodEnd = overview.currentPeriodEnd;
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.verified_user_outlined, color: _accent),
              const SizedBox(width: 8),
              const Text(
                'خطتك الحالية',
                style: TextStyle(color: _muted, fontSize: 13),
              ),
              const Spacer(),
              _statusChip(overview.status),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            _planName(overview.plan),
            key: const Key('subscription-current-plan'),
            style: const TextStyle(
              color: _ink,
              fontSize: 23,
              fontWeight: FontWeight.w700,
            ),
          ),
          if (periodEnd != null) ...[
            const SizedBox(height: 4),
            Text(
              'ينتهي الوصول في ${_formatDate(context, periodEnd)}',
              style: const TextStyle(color: _muted, fontSize: 12),
            ),
          ],
          const SizedBox(height: 8),
          Text(
            overview.paymentAvailable && overview.paymentConfigured
                ? 'تتوفر إعدادات دفع على الخادم.'
                : 'الدفع الإلكتروني غير مفعّل. الخطط المدفوعة تُمنح من مسؤول مخوّل، ولا تُسجّل أي عملية دفع هنا.',
            style: const TextStyle(color: _muted, fontSize: 12, height: 1.5),
          ),
        ],
      ),
    );
  }

  Widget _usageCard(MobileSubscriptionOverview overview) {
    final scheduledUsed = _intValue(overview.usage['scheduled_jobs']);
    final scheduledLimit = _intValue(overview.limits['scheduled_jobs']);
    final turnsUsed = _intValue(overview.usage['concurrent_tasks']);
    final turnsLimit = _intValue(overview.limits['concurrent_tasks']);
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'استخدام الرصيد',
            style: TextStyle(
              color: _ink,
              fontSize: 15,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 12),
          _creditWindow('اليوم', overview.daily),
          const SizedBox(height: 14),
          _creditWindow('دورة 30 يوماً', overview.monthly),
          const SizedBox(height: 12),
          Text(
            'عمليات بتكلفة تقديرية: ${overview.estimatedEventsDaily} اليوم · ${overview.estimatedEventsMonthly} خلال الدورة',
            style: const TextStyle(color: _muted, fontSize: 11, height: 1.4),
          ),
          const SizedBox(height: 7),
          const Text(
            'الرصيد يقيس تكلفة استخدام اعتماد Ethos. لا يُخصم عند استخدام مفتاحك الشخصي أو اشتراكك لدى مزود النموذج، لأن المزود يحاسبك مباشرة. تُحدّث الأرقام بعد تسجيل تكلفة الرد.',
            key: Key('subscription-credit-billing-explanation'),
            style: TextStyle(color: _muted, fontSize: 11, height: 1.5),
          ),
          const Divider(height: 22, color: _line),
          Row(
            children: [
              Expanded(
                child: _quotaMetric(
                  'المهام المجدولة',
                  scheduledUsed,
                  scheduledLimit,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: _quotaMetric('تشغيل الوكيل', turnsUsed, turnsLimit),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _creditWindow(String label, SubscriptionCreditWindow window) {
    final limit = window.limitCredits;
    final consumed = window.usedCredits + window.reservedCredits;
    final left = window.remainingCredits;
    if (limit == null) {
      return Row(
        children: [
          Expanded(
            child: Text(
              label,
              style: const TextStyle(color: _ink, fontSize: 13),
            ),
          ),
          const Text(
            'لا يوجد حد منفصل',
            style: TextStyle(color: _muted, fontSize: 12),
          ),
        ],
      );
    }
    final progress = limit <= 0 ? 0.0 : (consumed / limit).clamp(0.0, 1.0);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                label,
                style: const TextStyle(color: _ink, fontSize: 13),
              ),
            ),
            Text(
              '${formatSubscriptionCredits(left ?? 0)} متبقي',
              style: const TextStyle(
                color: _accent,
                fontSize: 12,
                fontWeight: FontWeight.w700,
              ),
            ),
          ],
        ),
        const SizedBox(height: 6),
        ClipRRect(
          borderRadius: BorderRadius.circular(5),
          child: LinearProgressIndicator(
            value: progress,
            minHeight: 6,
            backgroundColor: const Color(0xFFEDEFF2),
            color: _accent,
          ),
        ),
        const SizedBox(height: 5),
        Text(
          '${formatSubscriptionCredits(window.usedCredits)} مستخدم + ${formatSubscriptionCredits(window.reservedCredits)} محجوز / ${formatSubscriptionCredits(limit)}',
          style: const TextStyle(color: _muted, fontSize: 11),
        ),
      ],
    );
  }

  Widget _quotaMetric(String label, int? used, int? limit) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: const TextStyle(color: _muted, fontSize: 11)),
        const SizedBox(height: 3),
        Text(
          '${used?.toString() ?? '—'} / ${limit?.toString() ?? '—'}',
          style: const TextStyle(
            color: _ink,
            fontSize: 14,
            fontWeight: FontWeight.w600,
          ),
        ),
      ],
    );
  }

  Widget _planCard(
    MobileSubscriptionPlan plan,
    MobileSubscriptionOverview overview,
  ) {
    final daily = _intValue(plan.limits['daily_credits']);
    final monthly = _intValue(plan.limits['monthly_credits']);
    final features = plan.features.map(_featureName).toList(growable: false);
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  _planName(plan.id),
                  style: const TextStyle(
                    color: _ink,
                    fontSize: 17,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              if (overview.plan == plan.id)
                const Icon(
                  Icons.check_circle_rounded,
                  color: _accent,
                  size: 20,
                ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            _planDescription(plan.id),
            style: const TextStyle(color: _muted, fontSize: 12, height: 1.45),
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 7,
            runSpacing: 7,
            children: [
              if (daily != null) _limitChip('حد يومي ${daily.toString()}'),
              if (monthly != null)
                _limitChip('${monthly.toString()} / 30 يوماً'),
              for (final feature in features) _limitChip(feature),
            ],
          ),
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: OutlinedButton.icon(
              key: Key('checkout-disabled-${plan.id}'),
              onPressed: null,
              icon: const Icon(Icons.lock_outline_rounded, size: 17),
              label: const Text('الشراء غير متاح حالياً'),
            ),
          ),
        ],
      ),
    );
  }

  Widget _adminSection(
    MobileSubscriptionOverview overview,
    List<MobileSubscriptionPlan> plans,
  ) {
    final validPlanIds = plans.map((plan) => plan.id).toSet();
    final selectedPlan = validPlanIds.contains(_adminPlan)
        ? _adminPlan
        : (validPlanIds.contains('standard')
              ? 'standard'
              : (plans.isNotEmpty ? plans.first.id : null));
    return _card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.admin_panel_settings_outlined, color: _accent),
              SizedBox(width: 8),
              Expanded(
                child: Text(
                  'إدارة الاشتراكات',
                  style: TextStyle(
                    color: _ink,
                    fontSize: 16,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          const Text(
            'هذه الأدوات تظهر لأن الخادم منح هذا الحساب صلاحية الإدارة. المنح إداري ولا يعالج أي دفعة.',
            style: TextStyle(color: _muted, fontSize: 12, height: 1.5),
          ),
          const SizedBox(height: 12),
          TextField(
            key: const Key('subscription-admin-identifier'),
            controller: _adminIdentifier,
            maxLength: 254,
            textInputAction: TextInputAction.search,
            decoration: const InputDecoration(
              labelText: 'اسم المستخدم أو البريد المسجل',
              counterText: '',
              border: OutlineInputBorder(),
              isDense: true,
            ),
            onChanged: (_) => setState(() {
              _adminAccount = null;
              _adminNotice = null;
              _adminError = null;
            }),
          ),
          const SizedBox(height: 8),
          SizedBox(
            width: double.infinity,
            child: OutlinedButton.icon(
              onPressed: _adminBusy ? null : _lookupAccount,
              icon: const Icon(Icons.search_rounded),
              label: Text(_adminBusy ? 'جار البحث…' : 'البحث عن الحساب'),
            ),
          ),
          if (_adminAccount != null) ...[
            const SizedBox(height: 10),
            _adminAccountCard(_adminAccount!),
            const SizedBox(height: 10),
            if (plans.isNotEmpty)
              DropdownButtonFormField<String>(
                initialValue: selectedPlan,
                decoration: const InputDecoration(
                  labelText: 'الخطة الممنوحة',
                  border: OutlineInputBorder(),
                  isDense: true,
                ),
                items: plans
                    .map(
                      (plan) => DropdownMenuItem<String>(
                        value: plan.id,
                        child: Text(_planName(plan.id)),
                      ),
                    )
                    .toList(growable: false),
                onChanged: _adminBusy
                    ? null
                    : (value) =>
                          setState(() => _adminPlan = value ?? 'standard'),
              ),
            const SizedBox(height: 10),
            TextField(
              key: const Key('subscription-admin-duration'),
              controller: _durationDays,
              keyboardType: TextInputType.number,
              maxLength: 4,
              decoration: const InputDecoration(
                labelText: 'المدة بالأيام (1 إلى 3650)',
                counterText: '',
                border: OutlineInputBorder(),
                isDense: true,
              ),
            ),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                key: const Key('subscription-admin-grant'),
                onPressed: _adminBusy || selectedPlan == null
                    ? null
                    : () => _confirmGrant(selectedPlan),
                child: Text('منح خطة ${_planName(selectedPlan ?? 'standard')}'),
              ),
            ),
          ],
          if (_adminError != null) ...[
            const SizedBox(height: 8),
            Text(
              _adminError!,
              style: const TextStyle(color: Colors.red, fontSize: 12),
            ),
          ],
          if (_adminNotice != null) ...[
            const SizedBox(height: 8),
            Text(
              _adminNotice!,
              style: const TextStyle(color: Color(0xFF13734A), fontSize: 12),
            ),
          ],
        ],
      ),
    );
  }

  Widget _adminAccountCard(MobileSubscriptionAdminAccount account) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: const Color(0xFFF4F6F8),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '@${account.username}',
            style: const TextStyle(color: _ink, fontWeight: FontWeight.w700),
          ),
          if (account.email.isNotEmpty) ...[
            const SizedBox(height: 3),
            Text(
              account.email,
              style: const TextStyle(color: _muted, fontSize: 12),
            ),
          ],
          const SizedBox(height: 5),
          Text(
            'الوصول الحالي: ${_planName(account.plan)} · ${_statusName(account.status)}',
            style: const TextStyle(color: _muted, fontSize: 12),
          ),
        ],
      ),
    );
  }

  Future<void> _lookupAccount() async {
    final identifier = _adminIdentifier.text.trim();
    if (identifier.isEmpty) {
      setState(() => _adminError = 'أدخل اسم المستخدم أو البريد الإلكتروني.');
      return;
    }
    setState(() {
      _adminBusy = true;
      _adminError = null;
      _adminNotice = null;
      _adminAccount = null;
    });
    try {
      final account = await widget.controller.lookupSubscriptionAccount(
        identifier,
      );
      if (mounted) setState(() => _adminAccount = account);
    } catch (error) {
      if (mounted) setState(() => _adminError = _errorMessage(error));
    } finally {
      if (mounted) setState(() => _adminBusy = false);
    }
  }

  Future<void> _confirmGrant(String plan) async {
    final target = _adminAccount;
    final duration = int.tryParse(_durationDays.text.trim());
    if (target == null) return;
    if (duration == null || duration < 1 || duration > 3650) {
      setState(
        () => _adminError = 'يجب أن تكون المدة بين يوم واحد و3650 يوماً.',
      );
      return;
    }
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('تأكيد منح الخطة'),
        content: Text(
          'هل تريد منح خطة ${_planName(plan)} للحساب @${target.username} لمدة $duration يوماً؟ هذا إجراء إداري ولا تتم معالجة أي دفعة.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('إلغاء'),
          ),
          FilledButton(
            key: const Key('subscription-admin-confirm'),
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('تأكيد المنح'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    setState(() {
      _adminBusy = true;
      _adminError = null;
      _adminNotice = null;
    });
    try {
      final result = await widget.controller.grantSubscription(
        identifier: target.username,
        plan: plan,
        durationDays: duration,
      );
      if (!mounted) return;
      setState(() {
        _adminAccount = result;
        _adminNotice =
            'تم منح خطة ${_planName(result.plan)} للحساب @${result.username}. لم تتم معالجة أي دفعة.';
      });
      await widget.controller.refreshSubscription();
    } catch (error) {
      if (mounted) setState(() => _adminError = _errorMessage(error));
    } finally {
      if (mounted) setState(() => _adminBusy = false);
    }
  }

  Widget _statusChip(String status) {
    final active = status == 'active' || status == 'trialing';
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
      decoration: BoxDecoration(
        color: active ? const Color(0xFFE8F5ED) : const Color(0xFFF0F1F3),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Text(
        _statusName(status),
        style: TextStyle(
          color: active ? const Color(0xFF267148) : _muted,
          fontSize: 11,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }

  Widget _limitChip(String text) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 6),
    decoration: BoxDecoration(
      color: const Color(0xFFF1F3F5),
      borderRadius: BorderRadius.circular(18),
    ),
    child: Text(text, style: const TextStyle(color: _ink, fontSize: 11)),
  );

  Widget _simpleNotice(String text) => Container(
    padding: const EdgeInsets.all(12),
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(14),
      border: Border.all(color: _line),
    ),
    child: Text(text, style: const TextStyle(color: _muted, fontSize: 12)),
  );

  Widget _card({required Widget child}) => Container(
    padding: const EdgeInsets.all(15),
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(18),
      border: Border.all(color: _line),
    ),
    child: child,
  );

  String _errorMessage(Object error) {
    if (error is PlatformException && error.message?.isNotEmpty == true) {
      return error.message!;
    }
    return 'تعذر تنفيذ الطلب؛ تحقق من الصلاحية والاتصال بالخادم.';
  }

  String _formatDate(BuildContext context, int timestamp) {
    final date = DateTime.fromMillisecondsSinceEpoch(timestamp * 1000)
        .toLocal();
    return MaterialLocalizations.of(context).formatMediumDate(date);
  }

  String _planName(String id) => switch (id) {
    'free' => 'مجاني',
    'pro' => 'Pro (خطة قديمة)',
    'standard' => 'Standard',
    'custom' => 'Custom',
    'extended' => 'Extended',
    _ => id,
  };

  String _statusName(String status) => switch (status) {
    'active' => 'نشط',
    'trialing' => 'تجريبي',
    'pending' => 'معلّق',
    'past_due' => 'متأخر',
    'canceled' => 'ملغي',
    'expired' => 'منتهي',
    _ => status,
  };

  String _planDescription(String id) => switch (id) {
    'standard' =>
      'استخدام متوازن للعمل اليومي، مع مزايا البحث المتعمق وإنشاء المشاريع.',
    'custom' => 'سعة شهرية أعلى للمهام المتكررة، مع مزايا Ethos المتقدمة.',
    'extended' => 'أكبر سعة شهرية وحد يومي أعلى للاستخدام المكثف.',
    _ => 'خطة استخدام من Ethos.',
  };

  String _featureName(String feature) => switch (feature) {
    'chat' => 'المحادثة',
    'skills' => 'المهارات',
    'projects' => 'المشاريع',
    'deep_research' => 'البحث المتعمق',
    'website_creation' => 'إنشاء المواقع',
    'wide_research' => 'البحث المتوازي',
    'beta_features' => 'ميزات تجريبية',
    'advanced_tools' => 'أدوات متقدمة',
    'priority_runtime' => 'أولوية التنفيذ',
    _ => feature,
  };

  int? _intValue(Object? value) =>
      value is num ? value.toInt() : int.tryParse(value?.toString() ?? '');
}
