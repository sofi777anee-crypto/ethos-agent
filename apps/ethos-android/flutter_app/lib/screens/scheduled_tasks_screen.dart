import 'package:flutter/material.dart';

import '../services/mobile_cron_models.dart';
import '../services/mobile_runtime_controller.dart';

class ScheduledTasksScreen extends StatefulWidget {
  const ScheduledTasksScreen({
    required this.controller,
    required this.onBack,
    super.key,
  });

  final MobileRuntimeController controller;
  final VoidCallback onBack;

  @override
  State<ScheduledTasksScreen> createState() => _ScheduledTasksScreenState();
}

class _ScheduledTasksScreenState extends State<ScheduledTasksScreen> {
  static const _background = Color(0xFFF1F1F1);
  static const _ink = Color(0xFF292A2C);
  static const _muted = Color(0xFF8A8B8D);
  static const _accent = Color(0xFF604B45);

  // The reference opens on the execution-history segment.
  bool _showScheduled = false;

  @override
  Widget build(BuildContext context) {
    return Directionality(
      textDirection: TextDirection.rtl,
      child: ColoredBox(
        color: _background,
        child: Column(
          children: [
            _header(),
            _segments(),
            const SizedBox(height: 18),
            Expanded(child: _content()),
          ],
        ),
      ),
    );
  }

  Widget _header() {
    return SizedBox(
      height: 58,
      child: Stack(
        alignment: Alignment.center,
        children: [
          Align(
            alignment: Alignment.centerLeft,
            child: IconButton(
              key: const Key('scheduled-add'),
              tooltip: 'جدول جديد',
              onPressed: _showCreateForm,
              icon: const Icon(Icons.add_rounded, size: 31, color: _ink),
            ),
          ),
          const Center(
            child: Text(
              'المهام المجدولة',
              key: Key('scheduled-page-title'),
              style: TextStyle(
                color: _ink,
                fontSize: 22,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
          Align(
            alignment: Alignment.centerRight,
            child: IconButton(
              tooltip: 'رجوع إلى الحساب',
              onPressed: widget.onBack,
              icon: const Icon(
                Icons.chevron_right_rounded,
                size: 29,
                color: _ink,
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _segments() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 10, 16, 0),
      child: Container(
        height: 48,
        padding: const EdgeInsets.all(3),
        decoration: BoxDecoration(
          color: const Color(0xFFE1E1E1),
          borderRadius: BorderRadius.circular(15),
        ),
        child: Row(
          children: [
            Expanded(
              child: _SegmentTab(
                key: const Key('scheduled-tab-runs'),
                label: 'عمليات التشغيل',
                selected: !_showScheduled,
                onTap: () => setState(() => _showScheduled = false),
              ),
            ),
            Expanded(
              child: _SegmentTab(
                key: const Key('scheduled-tab-jobs'),
                label: 'مجدول',
                selected: _showScheduled,
                onTap: () => setState(() => _showScheduled = true),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _content() {
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, _) {
        final overview = widget.controller.cronOverview;
        final rows = _showScheduled ? overview.jobs : overview.runs;
        final error = widget.controller.cronError;
        if (widget.controller.loadingCronOverview &&
            rows.isEmpty &&
            error == null) {
          return const Center(child: CircularProgressIndicator(color: _accent));
        }
        if (error != null && rows.isEmpty) {
          return Center(
            child: Padding(
              padding: const EdgeInsets.all(28),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  const Icon(Icons.cloud_off_outlined, color: _muted, size: 42),
                  const SizedBox(height: 14),
                  Text(
                    error,
                    textAlign: TextAlign.center,
                    style: const TextStyle(color: _muted, fontSize: 15),
                  ),
                  const SizedBox(height: 14),
                  TextButton.icon(
                    onPressed: widget.controller.refreshCronOverview,
                    icon: const Icon(Icons.refresh_rounded),
                    label: const Text('إعادة المحاولة'),
                  ),
                ],
              ),
            ),
          );
        }
        if (rows.isEmpty) {
          return Center(
            child: _EmptyState(
              key: const Key('scheduled-empty-state'),
              message: _showScheduled
                  ? 'لا توجد مهام مجدولة بعد'
                  : 'لا توجد عمليات تشغيل بعد',
              onCreate: _showCreateForm,
            ),
          );
        }
        final list = RefreshIndicator(
          color: _accent,
          onRefresh: widget.controller.refreshCronOverview,
          child: ListView.separated(
            key: const Key('scheduled-content-list'),
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
            itemCount: rows.length,
            separatorBuilder: (_, _) => const SizedBox(height: 10),
            itemBuilder: (context, index) => _showScheduled
                ? _jobCard(overview.jobs[index])
                : _runCard(overview.runs[index]),
          ),
        );
        if (error == null) return list;
        return Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 4, 16, 4),
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                decoration: BoxDecoration(
                  color: const Color(0xFFFFF5F3),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.cloud_off_outlined, color: _muted, size: 20),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        error,
                        style: const TextStyle(color: _muted, fontSize: 12),
                      ),
                    ),
                    TextButton(
                      onPressed: widget.controller.refreshCronOverview,
                      child: const Text('إعادة المحاولة'),
                    ),
                  ],
                ),
              ),
            ),
            Expanded(child: list),
          ],
        );
      },
    );
  }

  Widget _jobCard(MobileCronJob job) {
    return Container(
      key: Key('scheduled-job-${job.id}'),
      padding: const EdgeInsets.fromLTRB(16, 12, 12, 12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(17),
      ),
      child: Row(
        children: [
          Container(
            width: 42,
            height: 42,
            decoration: BoxDecoration(
              color: const Color(0xFFF2F0EF),
              borderRadius: BorderRadius.circular(13),
            ),
            child: const Icon(Icons.schedule_rounded, color: _accent, size: 22),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  job.name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: _ink,
                    fontSize: 16,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 5),
                Text(
                  job.schedule,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(color: _muted, fontSize: 13),
                ),
                if (job.prompt.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  Text(
                    job.prompt,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(color: _muted, fontSize: 12),
                  ),
                ],
              ],
            ),
          ),
          PopupMenuButton<String>(
            tooltip: 'خيارات المهمة',
            onSelected: (value) {
              if (value == 'toggle') _setPaused(job, !job.paused);
              if (value == 'delete') _confirmDelete(job);
            },
            itemBuilder: (context) => [
              PopupMenuItem(
                value: 'toggle',
                child: Text(job.paused ? 'استئناف الجدولة' : 'إيقاف مؤقت'),
              ),
              const PopupMenuItem(value: 'delete', child: Text('حذف الجدولة')),
            ],
          ),
        ],
      ),
    );
  }

  Widget _runCard(MobileCronRun run) {
    return Container(
      key: Key('scheduled-run-${run.id}'),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(17),
      ),
      child: Row(
        children: [
          Icon(
            run.active
                ? Icons.autorenew_rounded
                : Icons.check_circle_outline_rounded,
            color: run.active ? _accent : const Color(0xFF7B8A78),
            size: 23,
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  run.jobName.isEmpty ? 'مهمة مجدولة' : run.jobName,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: _ink,
                    fontSize: 15,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                if (run.preview.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  Text(
                    run.preview,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(color: _muted, fontSize: 13),
                  ),
                ],
                const SizedBox(height: 5),
                Text(
                  '${run.active ? 'قيد التشغيل' : 'اكتمل'} · ${_formatTime(run.startedAt)}',
                  style: const TextStyle(color: _muted, fontSize: 12),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Future<void> _showCreateForm() async {
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (context) => _CreateCronJobSheet(controller: widget.controller),
    );
  }

  Future<void> _setPaused(MobileCronJob job, bool paused) async {
    try {
      await widget.controller.setCronJobPaused(job.id, paused);
      if (mounted) {
        _message(paused ? 'أُوقفت المهمة مؤقتاً.' : 'استؤنفت جدولة المهمة.');
      }
    } catch (_) {
      if (mounted) _message('تعذر تحديث حالة المهمة؛ حاول مجدداً.');
    }
  }

  Future<void> _confirmDelete(MobileCronJob job) async {
    final accepted = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('حذف المهمة المجدولة؟'),
        content: Text('سيتم حذف «${job.name}» من جداولك.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('إلغاء'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('حذف'),
          ),
        ],
      ),
    );
    if (accepted != true) return;
    try {
      await widget.controller.deleteCronJob(job.id);
      if (mounted) _message('تم حذف المهمة المجدولة.');
    } catch (_) {
      if (mounted) _message('تعذر حذف المهمة؛ حاول مجدداً.');
    }
  }

  void _message(String value) {
    ScaffoldMessenger.maybeOf(context)
        ?.showSnackBar(SnackBar(content: Text(value)));
  }

  static String _formatTime(Object? value) {
    if (value == null) return '—';
    DateTime? date;
    if (value is num) {
      final timestamp = value.abs() >= 100000000000
          ? value.round()
          : (value * 1000).round();
      date = DateTime.fromMillisecondsSinceEpoch(timestamp).toLocal();
    } else {
      final text = value.toString();
      date = DateTime.tryParse(text);
      if (date == null) {
        final numeric = num.tryParse(text);
        if (numeric != null) return _formatTime(numeric);
      }
      date = date?.toLocal();
    }
    if (date == null) return value.toString();
    String two(int number) => number.toString().padLeft(2, '0');
    return '${date.year}-${two(date.month)}-${two(date.day)} ${two(date.hour)}:${two(date.minute)}';
  }
}

class _SegmentTab extends StatelessWidget {
  const _SegmentTab({
    required this.label,
    required this.selected,
    required this.onTap,
    super.key,
  });

  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: onTap,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 150),
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: selected ? Colors.white : Colors.transparent,
          borderRadius: BorderRadius.circular(12),
          boxShadow: selected
              ? const [
                  BoxShadow(
                    color: Color(0x11000000),
                    blurRadius: 3,
                    offset: Offset(0, 1),
                  ),
                ]
              : null,
        ),
        child: Text(
          label,
          style: TextStyle(
            color: selected ? const Color(0xFF303033) : const Color(0xFF77787A),
            fontSize: 15,
            fontWeight: selected ? FontWeight.w500 : FontWeight.w400,
          ),
        ),
      ),
    );
  }
}

class _EmptyState extends StatelessWidget {
  const _EmptyState({required this.message, required this.onCreate, super.key});

  final String message;
  final VoidCallback onCreate;

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        const Icon(Icons.search_rounded, size: 72, color: Color(0xFFB6B6B6)),
        const SizedBox(height: 22),
        Text(
          message,
          style: const TextStyle(color: Color(0xFF8A8A8A), fontSize: 18),
          textAlign: TextAlign.center,
        ),
        const SizedBox(height: 28),
        FilledButton.icon(
          key: const Key('scheduled-create-button'),
          onPressed: onCreate,
          icon: const Icon(Icons.add_rounded, size: 23),
          label: const Text('جدول جديد'),
          style: FilledButton.styleFrom(
            backgroundColor: const Color(0xFFE3E3E3),
            foregroundColor: const Color(0xFF292A2C),
            elevation: 0,
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(15),
            ),
            textStyle: const TextStyle(
              fontSize: 16,
              fontWeight: FontWeight.w400,
            ),
          ),
        ),
      ],
    );
  }
}

class _CreateCronJobSheet extends StatefulWidget {
  const _CreateCronJobSheet({required this.controller});

  final MobileRuntimeController controller;

  @override
  State<_CreateCronJobSheet> createState() => _CreateCronJobSheetState();
}

class _CreateCronJobSheetState extends State<_CreateCronJobSheet> {
  final _formKey = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _schedule = TextEditingController();
  final _prompt = TextEditingController();
  bool _saving = false;

  @override
  void dispose() {
    _name.dispose();
    _schedule.dispose();
    _prompt.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final bottom = MediaQuery.viewInsetsOf(context).bottom;
    return Padding(
      padding: EdgeInsets.fromLTRB(22, 16, 22, 22 + bottom),
      child: SingleChildScrollView(
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Center(
                child: Container(
                  width: 38,
                  height: 4,
                  decoration: BoxDecoration(
                    color: const Color(0xFFD8D8D8),
                    borderRadius: BorderRadius.circular(4),
                  ),
                ),
              ),
              const SizedBox(height: 20),
              const Text(
                'جدولة مهمة جديدة',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 21, fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 20),
              _field(
                controller: _name,
                keyName: 'cron-name-field',
                label: 'اسم المهمة',
                hint: 'مثال: ملخص الصباح',
                validator: (value) => value == null || value.trim().isEmpty
                    ? 'أدخل اسماً للمهمة.'
                    : null,
              ),
              const SizedBox(height: 14),
              _field(
                controller: _schedule,
                keyName: 'cron-schedule-field',
                label: 'موعد التكرار',
                hint: 'مثال: every day at 09:00 أو every 30m',
                validator: (value) => value == null || value.trim().isEmpty
                    ? 'أدخل موعداً أو نمط تكرار صالحاً.'
                    : null,
              ),
              const Padding(
                padding: EdgeInsets.only(top: 6),
                child: Text(
                  'اكتب الموعد بصيغة يفهمها الخادم، مثل: every day at 9am أو every monday at 9am.',
                  style: TextStyle(color: Color(0xFF85898E), fontSize: 12),
                ),
              ),
              const SizedBox(height: 14),
              _field(
                controller: _prompt,
                keyName: 'cron-prompt-field',
                label: 'تعليمات الوكيل',
                hint: 'ما الذي تريد من Ethos أن يفعله عند الموعد؟',
                minLines: 3,
                maxLines: 5,
                validator: (value) => value == null || value.trim().isEmpty
                    ? 'اكتب تعليمات المهمة.'
                    : null,
              ),
              const SizedBox(height: 20),
              FilledButton(
                key: const Key('cron-create-submit'),
                onPressed: _saving ? null : _submit,
                style: FilledButton.styleFrom(
                  backgroundColor: const Color(0xFF19191B),
                  foregroundColor: Colors.white,
                  padding: const EdgeInsets.symmetric(vertical: 14),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(13),
                  ),
                ),
                child: _saving
                    ? const SizedBox(
                        width: 21,
                        height: 21,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          color: Colors.white,
                        ),
                      )
                    : const Text('حفظ الجدول'),
              ),
              const SizedBox(height: 5),
            ],
          ),
        ),
      ),
    );
  }

  Widget _field({
    required TextEditingController controller,
    required String keyName,
    required String label,
    required String hint,
    required String? Function(String?) validator,
    int minLines = 1,
    int maxLines = 1,
  }) {
    return TextFormField(
      key: Key(keyName),
      controller: controller,
      minLines: minLines,
      maxLines: maxLines,
      textDirection: TextDirection.rtl,
      decoration: InputDecoration(
        labelText: label,
        hintText: hint,
        alignLabelWithHint: maxLines > 1,
        filled: true,
        fillColor: const Color(0xFFF7F7F7),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(13),
          borderSide: const BorderSide(color: Color(0xFFE5E5E5)),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(13),
          borderSide: const BorderSide(color: Color(0xFFE5E5E5)),
        ),
      ),
      validator: validator,
    );
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      await widget.controller.createCronJob(
        name: _name.text.trim(),
        schedule: _schedule.text.trim(),
        prompt: _prompt.text.trim(),
      );
      if (!mounted) return;
      Navigator.of(context).pop();
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(
        const SnackBar(content: Text('تمت إضافة المهمة المجدولة.')),
      );
    } catch (_) {
      if (!mounted) return;
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(
        const SnackBar(
          content: Text('تعذر حفظ الجدول. تحقق من صيغة الموعد واتصال الخادم.'),
        ),
      );
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }
}
