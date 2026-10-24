import 'package:flutter/material.dart';

import '../services/mobile_runtime_bridge.dart';
import '../services/mobile_runtime_controller.dart';
import '../theme/app_theme.dart';

class SessionsScreen extends StatelessWidget {
  const SessionsScreen({
    required this.controller,
    required this.onOpenSession,
    super.key,
  });

  final MobileRuntimeController controller;
  final ValueChanged<String> onOpenSession;

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: controller,
      builder: (context, _) {
        final sessions = controller.sessions;
        if (controller.loadingSessions && sessions.isEmpty) {
          return const Center(child: CircularProgressIndicator());
        }
        if (sessions.isEmpty) {
          return RefreshIndicator(
            onRefresh: controller.loadSessions,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(24),
              children: [
                const SizedBox(height: 120),
                Icon(
                  Icons.history_rounded,
                  size: 42,
                  color: EthosColors.accentStrong.withValues(alpha: 0.8),
                ),
                const SizedBox(height: 14),
                Text(
                  controller.error ?? 'لا توجد جلسات سابقة',
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 8),
                const Text(
                  'اسحب للأسفل لإعادة تحميل قائمة الجلسات من خادم Ethos.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: EthosColors.muted),
                ),
              ],
            ),
          );
        }
        return RefreshIndicator(
          onRefresh: controller.loadSessions,
          child: ListView.separated(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.all(14),
            itemCount: sessions.length,
            separatorBuilder: (_, _) => const SizedBox(height: 8),
            itemBuilder: (context, index) => _SessionTile(
              session: sessions[index],
              onTap: () => onOpenSession(sessions[index].id),
            ),
          ),
        );
      },
    );
  }
}

class _SessionTile extends StatelessWidget {
  const _SessionTile({required this.session, required this.onTap});

  final MobileSession session;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: ListTile(
        onTap: onTap,
        leading: const CircleAvatar(
          backgroundColor: Color(0x147564E8),
          child: Icon(
            Icons.chat_bubble_outline_rounded,
            color: EthosColors.accentStrong,
          ),
        ),
        title: Text(
          session.title,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(fontWeight: FontWeight.w600),
        ),
        subtitle: Text(
          session.preview.isEmpty ? 'لا توجد معاينة للرسالة' : session.preview,
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
        ),
        trailing: const Icon(Icons.chevron_left_rounded),
      ),
    );
  }
}
