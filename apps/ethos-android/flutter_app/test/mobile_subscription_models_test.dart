import 'package:ethos_mobile/services/mobile_subscription_models.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('parses live subscription state and remaining daily credits', () {
    final overview = MobileSubscriptionOverview.fromChannelMap(
      <Object?, Object?>{
        'state': <Object?, Object?>{
          'subject_id': 'user-42',
          'subject_type': 'user',
          'plan': 'standard',
          'status': 'active',
          'current_period_end': 1_800_000_000,
          'features': ['chat', 'deep_research'],
          'limits': <String, Object?>{
            'daily_credits': 300,
            'monthly_credits': 4000,
            'scheduled_jobs': 20,
          },
          'usage': <String, Object?>{
            'scheduled_jobs': 2,
            'concurrent_tasks': 1,
          },
          'credit_usage': <String, Object?>{
            'daily': <String, Object?>{
              'used_credits': 12.5,
              'reserved_credits': 2.0,
              'limit_credits': 300,
              'remaining_credits': 285.5,
            },
            'monthly': <String, Object?>{
              'used_credits': 500,
              'reserved_credits': 50,
              'limit_credits': 4000,
              'remaining_credits': 3450,
            },
            'estimated_events_daily': 2,
            'estimated_events_monthly': 8,
          },
          'payment_configured': false,
          'payment_note': 'Checkout is disabled.',
          'can_manage_subscriptions': true,
        },
        'plans': <Object?>[
          <String, Object?>{
            'id': 'standard',
            'name': 'Standard',
            'description': 'Standard monthly usage.',
            'features': ['chat', 'deep_research'],
            'limits': <String, Object?>{
              'daily_credits': 300,
              'monthly_credits': 4000,
            },
            'payment_required': true,
          },
        ],
        'payment_available': false,
      },
    );

    expect(overview.subjectId, 'user-42');
    expect(overview.subjectType, 'user');
    expect(overview.plan, 'standard');
    expect(overview.status, 'active');
    expect(overview.currentPeriodEnd, 1_800_000_000);
    expect(overview.daily.usedCredits, 12.5);
    expect(overview.daily.reservedCredits, 2.0);
    expect(overview.daily.remainingCredits, 285.5);
    expect(overview.monthly.remainingCredits, 3450);
    expect(overview.estimatedEventsDaily, 2);
    expect(overview.estimatedEventsMonthly, 8);
    expect(overview.canManageSubscriptions, isTrue);
    expect(overview.paymentConfigured, isFalse);
    expect(overview.paymentAvailable, isFalse);
    expect(overview.remainingCreditsLabel, '285.5');
    expect(overview.plans.single.id, 'standard');
    expect(overview.plans.single.paymentRequired, isTrue);
    expect(overview.plans.single.limits['monthly_credits'], 4000);
  });

  test('formats whole and fractional credit values without padded zeros', () {
    expect(formatSubscriptionCredits(300), '300');
    expect(formatSubscriptionCredits(0), '0');
    expect(formatSubscriptionCredits(1.23), '1.23');
    expect(formatSubscriptionCredits(0.125), '0.125');
  });
}
