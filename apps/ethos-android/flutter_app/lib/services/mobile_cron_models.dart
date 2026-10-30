class MobileCronJob {
  const MobileCronJob({
    required this.id,
    required this.name,
    required this.schedule,
    required this.prompt,
    required this.enabled,
    this.state = 'scheduled',
    this.nextRunAt,
    this.lastRunAt,
  });

  final String id;
  final String name;
  final String schedule;
  final String prompt;
  final bool enabled;
  final String state;
  final Object? nextRunAt;
  final Object? lastRunAt;

  bool get paused => !enabled || state == 'paused';

  factory MobileCronJob.fromMap(Map<Object?, Object?> map) {
    final rawSchedule = map['schedule'];
    final schedule =
        _cronText(map['schedule_display']) ??
        (rawSchedule is Map
            ? _cronText(rawSchedule)
            : rawSchedule?.toString()) ??
        '';
    final id = (map['id'] ?? map['job_id'] ?? '').toString();
    return MobileCronJob(
      id: id,
      name: (map['name'] ?? map['prompt'] ?? id).toString(),
      schedule: schedule,
      prompt: (map['prompt'] ?? '').toString(),
      enabled: map['enabled'] != false,
      state:
          (map['state'] ?? (map['enabled'] == false ? 'paused' : 'scheduled'))
              .toString(),
      nextRunAt: map['next_run_at'],
      lastRunAt: map['last_run_at'],
    );
  }
}

class MobileCronRun {
  const MobileCronRun({
    required this.id,
    required this.jobId,
    required this.jobName,
    required this.preview,
    required this.startedAt,
    this.endedAt,
    this.active = false,
    this.archived = false,
  });

  final String id;
  final String jobId;
  final String jobName;
  final String preview;
  final Object? startedAt;
  final Object? endedAt;
  final bool active;
  final bool archived;

  factory MobileCronRun.fromMap(Map<Object?, Object?> map) {
    return MobileCronRun(
      id: (map['id'] ?? map['session_id'] ?? '').toString(),
      jobId: (map['job_id'] ?? '').toString(),
      jobName: (map['job_name'] ?? map['name'] ?? '').toString(),
      preview: (map['preview'] ?? map['last_message'] ?? '').toString(),
      startedAt: map['started_at'] ?? map['last_active'],
      endedAt: map['ended_at'],
      active: map['is_active'] == true,
      archived: map['archived'] == true,
    );
  }
}

class MobileCronOverview {
  const MobileCronOverview({this.jobs = const [], this.runs = const []});

  final List<MobileCronJob> jobs;
  final List<MobileCronRun> runs;

  factory MobileCronOverview.fromChannelMap(Map<Object?, Object?> map) {
    final jobRows = map['jobs'];
    final runRows = map['runs'];
    final jobs = jobRows is List
        ? jobRows
              .whereType<Map>()
              .map(
                (row) => MobileCronJob.fromMap(Map<Object?, Object?>.from(row)),
              )
              .where((job) => job.id.isNotEmpty)
              .toList(growable: false)
        : const <MobileCronJob>[];
    final runs = runRows is List
        ? runRows
              .whereType<Map>()
              .map(
                (row) => MobileCronRun.fromMap(Map<Object?, Object?>.from(row)),
              )
              .where((run) => run.id.isNotEmpty)
              .toList(growable: false)
        : const <MobileCronRun>[];
    return MobileCronOverview(jobs: jobs, runs: runs);
  }
}

String? _cronText(Object? value) {
  if (value is Map) {
    for (final key in const ['display', 'value', 'expr', 'run_at']) {
      final item = value[key]?.toString().trim();
      if (item != null && item.isNotEmpty && item != 'null') return item;
    }
  }
  final text = value?.toString().trim();
  return text == null || text.isEmpty || text == 'null' ? null : text;
}
