class SubscriptionCreditWindow {
  const SubscriptionCreditWindow({
    this.usedCredits = 0,
    this.reservedCredits = 0,
    this.limitCredits,
    this.remainingCredits,
  });

  final double usedCredits;
  final double reservedCredits;
  final double? limitCredits;
  final double? remainingCredits;

  factory SubscriptionCreditWindow.fromMap(Map<Object?, Object?> map) {
    return SubscriptionCreditWindow(
      usedCredits: _readDouble(map['used_credits']) ?? 0,
      reservedCredits: _readDouble(map['reserved_credits']) ?? 0,
      limitCredits: _readDouble(map['limit_credits']),
      remainingCredits: _readDouble(map['remaining_credits']),
    );
  }
}

class MobileSubscriptionPlan {
  const MobileSubscriptionPlan({
    required this.id,
    required this.name,
    this.description = '',
    this.features = const [],
    this.limits = const {},
    this.paymentRequired = false,
  });

  final String id;
  final String name;
  final String description;
  final List<String> features;
  final Map<String, Object?> limits;
  final bool paymentRequired;

  factory MobileSubscriptionPlan.fromMap(Map<Object?, Object?> map) {
    return MobileSubscriptionPlan(
      id: map['id']?.toString() ?? '',
      name: map['name']?.toString() ?? map['id']?.toString() ?? '',
      description: map['description']?.toString() ?? '',
      features: _readStringList(map['features']),
      limits: _readStringMap(map['limits']),
      paymentRequired: map['payment_required'] == true,
    );
  }
}

class MobileSubscriptionOverview {
  const MobileSubscriptionOverview({
    this.subjectId = '',
    this.subjectType = '',
    this.plan = 'free',
    this.status = 'active',
    this.currentPeriodEnd,
    this.features = const [],
    this.limits = const {},
    this.usage = const {},
    this.daily = const SubscriptionCreditWindow(),
    this.monthly = const SubscriptionCreditWindow(),
    this.estimatedEventsDaily = 0,
    this.estimatedEventsMonthly = 0,
    this.paymentConfigured = false,
    this.paymentAvailable = false,
    this.paymentNote = '',
    this.canManageSubscriptions = false,
    this.plans = const [],
  });

  final String subjectId;
  final String subjectType;
  final String plan;
  final String status;
  final int? currentPeriodEnd;
  final List<String> features;
  final Map<String, Object?> limits;
  final Map<String, Object?> usage;
  final SubscriptionCreditWindow daily;
  final SubscriptionCreditWindow monthly;
  final int estimatedEventsDaily;
  final int estimatedEventsMonthly;
  final bool paymentConfigured;
  final bool paymentAvailable;
  final String paymentNote;
  final bool canManageSubscriptions;
  final List<MobileSubscriptionPlan> plans;

  String get remainingCreditsLabel {
    final value = daily.limitCredits != null
        ? daily.remainingCredits
        : monthly.remainingCredits;
    return value == null ? '—' : formatSubscriptionCredits(value);
  }

  factory MobileSubscriptionOverview.fromChannelMap(
    Map<Object?, Object?> payload,
  ) {
    final state = _readObjectMap(payload['state']);
    final creditUsage = _readObjectMap(state['credit_usage']);
    final planRows = payload['plans'];
    final parsedPlans = planRows is List
        ? planRows
              .whereType<Map>()
              .map(
                (plan) => MobileSubscriptionPlan.fromMap(
                  Map<Object?, Object?>.from(plan),
                ),
              )
              .where((plan) => plan.id.isNotEmpty)
              .toList(growable: false)
        : const <MobileSubscriptionPlan>[];
    return MobileSubscriptionOverview(
      subjectId: state['subject_id']?.toString() ?? '',
      subjectType: state['subject_type']?.toString() ?? '',
      plan: state['plan']?.toString() ?? 'free',
      status: state['status']?.toString() ?? 'active',
      currentPeriodEnd: _readInt(state['current_period_end']),
      features: _readStringList(state['features']),
      limits: _readStringMap(state['limits']),
      usage: _readStringMap(state['usage']),
      daily: SubscriptionCreditWindow.fromMap(
        _readObjectMap(creditUsage['daily']),
      ),
      monthly: SubscriptionCreditWindow.fromMap(
        _readObjectMap(creditUsage['monthly']),
      ),
      estimatedEventsDaily:
          _readInt(creditUsage['estimated_events_daily']) ?? 0,
      estimatedEventsMonthly:
          _readInt(creditUsage['estimated_events_monthly']) ?? 0,
      paymentConfigured: state['payment_configured'] == true,
      paymentAvailable: payload['payment_available'] == true,
      paymentNote: state['payment_note']?.toString() ?? '',
      canManageSubscriptions: state['can_manage_subscriptions'] == true,
      plans: parsedPlans,
    );
  }
}

class MobileSubscriptionAdminAccount {
  const MobileSubscriptionAdminAccount({
    required this.username,
    this.email = '',
    this.displayName = '',
    this.plan = 'free',
    this.status = 'active',
    this.currentPeriodEnd,
    this.notice = '',
  });

  final String username;
  final String email;
  final String displayName;
  final String plan;
  final String status;
  final int? currentPeriodEnd;
  final String notice;

  factory MobileSubscriptionAdminAccount.fromMap(Map<Object?, Object?> map) {
    final subscription = _readObjectMap(map['subscription']);
    return MobileSubscriptionAdminAccount(
      username: map['username']?.toString() ?? '',
      email: map['email']?.toString() ?? '',
      displayName: map['display_name']?.toString() ?? '',
      plan: subscription['plan']?.toString() ?? 'free',
      status: subscription['status']?.toString() ?? 'active',
      currentPeriodEnd: _readInt(subscription['current_period_end']),
      notice: map['notice']?.toString() ?? '',
    );
  }
}

String formatSubscriptionCredits(double credits) {
  if (credits == credits.roundToDouble()) return credits.toInt().toString();
  return credits
      .toStringAsFixed(3)
      .replaceFirst(RegExp(r'0+$'), '')
      .replaceFirst(RegExp(r'\.$'), '');
}

Map<Object?, Object?> _readObjectMap(Object? value) => value is Map
    ? Map<Object?, Object?>.from(value)
    : const <Object?, Object?>{};

Map<String, Object?> _readStringMap(Object? value) {
  if (value is! Map) return const {};
  return value.map((key, item) => MapEntry(key.toString(), item));
}

List<String> _readStringList(Object? value) => value is List
    ? value.map((item) => item.toString()).toList(growable: false)
    : const [];

double? _readDouble(Object? value) =>
    value is num ? value.toDouble() : double.tryParse(value?.toString() ?? '');

int? _readInt(Object? value) =>
    value is num ? value.toInt() : int.tryParse(value?.toString() ?? '');
