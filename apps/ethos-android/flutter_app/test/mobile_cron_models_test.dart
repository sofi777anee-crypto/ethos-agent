import 'package:ethos_mobile/services/mobile_cron_models.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test(
    'parses scheduled jobs with canonical and structured schedule fields',
    () {
      final overview = MobileCronOverview.fromChannelMap({
        'jobs': [
          {
            'id': 'a1b2c3d4e5f6',
            'name': 'ملخص الصباح',
            'schedule': {'kind': 'cron', 'expr': '0 9 * * *'},
            'schedule_display': 'كل يوم عند 09:00',
            'prompt': 'أرسل ملخصاً موجزاً.',
            'enabled': false,
            'state': 'paused',
            'next_run_at': 1800000000,
          },
        ],
        'runs': [],
      });

      expect(overview.jobs, hasLength(1));
      expect(overview.jobs.single.id, 'a1b2c3d4e5f6');
      expect(overview.jobs.single.name, 'ملخص الصباح');
      expect(overview.jobs.single.schedule, 'كل يوم عند 09:00');
      expect(overview.jobs.single.paused, isTrue);
      expect(overview.jobs.single.nextRunAt, 1800000000);
    },
  );

  test('parses recent run metadata and filters malformed rows', () {
    final overview = MobileCronOverview.fromChannelMap({
      'jobs': [],
      'runs': [
        {
          'id': 'cron_a1b2c3d4e5f6_1800000000',
          'job_id': 'a1b2c3d4e5f6',
          'job_name': 'ملخص الصباح',
          'preview': 'تم إعداد الملخص.',
          'started_at': 1800000000,
          'ended_at': 1800000001,
          'is_active': false,
          'archived': false,
        },
        {'preview': 'without an id'},
      ],
    });

    expect(overview.runs, hasLength(1));
    expect(overview.runs.single.jobName, 'ملخص الصباح');
    expect(overview.runs.single.preview, 'تم إعداد الملخص.');
    expect(overview.runs.single.active, isFalse);
  });
}
