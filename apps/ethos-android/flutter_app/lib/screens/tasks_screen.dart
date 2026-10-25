import 'package:flutter/material.dart';

import '../services/mobile_runtime_bridge.dart';
import '../services/mobile_runtime_controller.dart';
import '../theme/app_theme.dart';

class TasksScreen extends StatelessWidget {
  const TasksScreen({
    required this.controller,
    required this.onOpenAgent,
    required this.onNewTask,
    required this.onOpenTask,
    required this.onOpenAccount,
    super.key,
  });

  final MobileRuntimeController controller;
  final VoidCallback onOpenAgent;
  final VoidCallback onNewTask;
  final ValueChanged<String> onOpenTask;
  final VoidCallback onOpenAccount;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        _TasksHeader(
          onOpenAgent: onOpenAgent,
          onOpenSearch: () => _searchTasks(context),
          onOpenAccount: onOpenAccount,
        ),
        const SizedBox(height: 26),
        const _CategoryStrip(),
        const SizedBox(height: 16),
        Expanded(
          child: AnimatedBuilder(
            animation: controller,
            builder: (context, _) {
              final sessions = controller.sessions;
              if (sessions.isEmpty) return _emptyTasks(context);
              return _taskList(sessions);
            },
          ),
        ),
      ],
    );
  }

  Widget _emptyTasks(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final topGap = (constraints.maxHeight * 0.40)
            .clamp(120.0, 300.0)
            .toDouble();
        return RefreshIndicator(
          onRefresh: controller.loadSessions,
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            children: [
              SizedBox(height: topGap),
              Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  CustomPaint(
                    size: const Size(44, 44),
                    painter: _DottedTaskBubblePainter(
                      EthosColors.muted.withValues(alpha: 0.42),
                    ),
                  ),
                  const SizedBox(height: 18),
                  const Text(
                    'لا توجد مهام',
                    style: TextStyle(
                      color: Color(0xFF9B9DA1),
                      fontSize: 15,
                      fontWeight: FontWeight.w400,
                    ),
                  ),
                  const SizedBox(height: 44),
                  SizedBox(
                    width: 192,
                    height: 48,
                    child: FilledButton(
                      key: const Key('new-task-button'),
                      onPressed: onNewTask,
                      style: FilledButton.styleFrom(
                        backgroundColor: const Color(0xFF151517),
                        foregroundColor: Colors.white,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(12),
                        ),
                        padding: const EdgeInsets.symmetric(horizontal: 4),
                      ),
                      child: const Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.add_rounded, size: 22),
                          SizedBox(width: 6),
                          Text(
                            'مهمة جديدة',
                            style: TextStyle(
                              fontSize: 14,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 100),
            ],
          ),
        );
      },
    );
  }

  Widget _taskList(List<MobileSession> sessions) {
    return RefreshIndicator(
      onRefresh: controller.loadSessions,
      child: ListView.separated(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 10, 16, 24),
        itemCount: sessions.length,
        separatorBuilder: (_, _) => const SizedBox(height: 10),
        itemBuilder: (context, index) {
          final session = sessions[index];
          return _TaskTile(
            session: session,
            onTap: () => onOpenTask(session.id),
          );
        },
      ),
    );
  }

  Future<void> _searchTasks(BuildContext context) async {
    final selected = await showSearch<MobileSession?>(
      context: context,
      delegate: _TaskSearchDelegate(controller.sessions),
    );
    if (selected != null) onOpenTask(selected.id);
  }
}

class _TasksHeader extends StatelessWidget {
  const _TasksHeader({
    required this.onOpenAgent,
    required this.onOpenSearch,
    required this.onOpenAccount,
  });

  final VoidCallback onOpenAgent;
  final VoidCallback onOpenSearch;
  final VoidCallback onOpenAccount;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 10, 16, 0),
      child: SizedBox(
        height: 42,
        child: Stack(
          alignment: Alignment.center,
          children: [
            Align(
              alignment: Alignment.centerLeft,
              child: IconButton(
                key: const Key('tasks-search-button'),
                tooltip: 'البحث في المهام',
                onPressed: onOpenSearch,
                icon: const Icon(Icons.search_rounded, size: 25),
                visualDensity: VisualDensity.compact,
              ),
            ),
            Align(
              alignment: Alignment.centerRight,
              child: IconButton(
                key: const Key('tasks-account-button'),
                tooltip: 'الحساب',
                onPressed: onOpenAccount,
                icon: const Icon(Icons.person_outline_rounded, size: 25),
                visualDensity: VisualDensity.compact,
              ),
            ),
            Center(child: _AgentTasksSwitch(onOpenAgent: onOpenAgent)),
          ],
        ),
      ),
    );
  }
}

class _AgentTasksSwitch extends StatelessWidget {
  const _AgentTasksSwitch({required this.onOpenAgent});

  final VoidCallback onOpenAgent;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 172,
      height: 36,
      padding: const EdgeInsets.all(2),
      decoration: BoxDecoration(
        color: const Color(0xFFE9EAEC),
        borderRadius: BorderRadius.circular(22),
      ),
      child: Stack(
        children: [
          Align(
            alignment: Alignment.centerRight,
            child: Container(
              width: 80,
              height: 32,
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(20),
                boxShadow: const [
                  BoxShadow(
                    color: Color(0x0C000000),
                    blurRadius: 4,
                    offset: Offset(0, 1),
                  ),
                ],
              ),
            ),
          ),
          Positioned.fill(
            child: Row(
              textDirection: TextDirection.ltr,
              children: [
                Expanded(
                  child: InkWell(
                    key: const Key('agent-tab'),
                    borderRadius: BorderRadius.circular(20),
                    onTap: onOpenAgent,
                    child: const Center(
                      child: Text(
                        'Agent',
                        style: TextStyle(
                          color: Color(0xFF74777C),
                          fontSize: 14,
                        ),
                      ),
                    ),
                  ),
                ),
                const Expanded(
                  child: Center(
                    child: Text(
                      'المهام',
                      key: Key('tasks-tab'),
                      style: TextStyle(
                        color: Color(0xFF34363A),
                        fontSize: 14,
                        fontWeight: FontWeight.w500,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _CategoryStrip extends StatelessWidget {
  const _CategoryStrip();

  static const _categories = [
    (title: 'أجهزة الحاسوب', icon: Icons.desktop_windows_outlined),
    (title: 'المشاريع', icon: Icons.folder_outlined),
    (title: 'المكتبة', icon: Icons.menu_book_outlined),
    (title: 'الإضافات', icon: Icons.extension_outlined),
  ];

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 76,
      child: Directionality(
        textDirection: TextDirection.rtl,
        child: ListView.separated(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: 16),
          itemCount: _categories.length,
          separatorBuilder: (_, _) => const SizedBox(width: 10),
          itemBuilder: (context, index) {
            final category = _categories[index];
            return _CategoryCard(title: category.title, icon: category.icon);
          },
        ),
      ),
    );
  }
}

class _CategoryCard extends StatelessWidget {
  const _CategoryCard({required this.title, required this.icon});

  final String title;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 106,
      padding: const EdgeInsets.fromLTRB(10, 10, 10, 9),
      decoration: BoxDecoration(
        color: const Color(0xFFFBFBFC),
        borderRadius: BorderRadius.circular(13),
        border: Border.all(color: const Color(0xFFE1E3E6)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.end,
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Icon(icon, size: 19, color: const Color(0xFF50545A)),
          Text(
            title,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              color: Color(0xFF41444A),
              fontSize: 12,
              height: 1.1,
            ),
          ),
        ],
      ),
    );
  }
}

class _TaskTile extends StatelessWidget {
  const _TaskTile({required this.session, required this.onTap});

  final MobileSession session;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.white,
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(14),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 15, vertical: 14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: const Color(0xFFE1E3E6)),
          ),
          child: Row(
            children: [
              const Icon(
                Icons.chat_bubble_outline_rounded,
                size: 20,
                color: Color(0xFF62666C),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      session.title,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    if (session.preview.isNotEmpty) ...[
                      const SizedBox(height: 4),
                      Text(
                        session.preview,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          color: Color(0xFF81848A),
                          fontSize: 12,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
              const SizedBox(width: 8),
              const Icon(Icons.chevron_left_rounded, color: Color(0xFF8A8D92)),
            ],
          ),
        ),
      ),
    );
  }
}

class _TaskSearchDelegate extends SearchDelegate<MobileSession?> {
  _TaskSearchDelegate(this.sessions);

  final List<MobileSession> sessions;

  @override
  String get searchFieldLabel => 'ابحث في المهام';

  @override
  List<Widget> buildActions(BuildContext context) => [
    if (query.isNotEmpty)
      IconButton(
        tooltip: 'مسح البحث',
        onPressed: () => query = '',
        icon: const Icon(Icons.clear_rounded),
      ),
  ];

  @override
  Widget buildLeading(BuildContext context) => IconButton(
    tooltip: 'رجوع',
    onPressed: () => close(context, null),
    icon: const Icon(Icons.arrow_back_rounded),
  );

  @override
  Widget buildResults(BuildContext context) => _results(context);

  @override
  Widget buildSuggestions(BuildContext context) => _results(context);

  Widget _results(BuildContext context) {
    final clean = query.trim().toLowerCase();
    final matches = sessions
        .where((session) {
          if (clean.isEmpty) return true;
          return session.title.toLowerCase().contains(clean) ||
              session.preview.toLowerCase().contains(clean);
        })
        .toList(growable: false);
    if (matches.isEmpty) {
      return const Center(child: Text('لا توجد مهام مطابقة'));
    }
    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: matches.length,
      separatorBuilder: (_, _) => const SizedBox(height: 8),
      itemBuilder: (context, index) {
        final session = matches[index];
        return _TaskTile(
          session: session,
          onTap: () => close(context, session),
        );
      },
    );
  }
}

class _DottedTaskBubblePainter extends CustomPainter {
  const _DottedTaskBubblePainter(this.color);

  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final left = 5.0;
    final right = size.width - 5;
    final top = 5.0;
    final bottom = size.height - 8;
    final path = Path()
      ..moveTo(left + 9, top)
      ..lineTo(right - 9, top)
      ..quadraticBezierTo(right, top, right, top + 9)
      ..lineTo(right, bottom - 9)
      ..quadraticBezierTo(right, bottom, right - 9, bottom)
      ..lineTo(left + 16, bottom)
      ..lineTo(left + 2, size.height - 1)
      ..lineTo(left + 2, bottom - 12)
      ..quadraticBezierTo(left, bottom - 15, left, bottom - 19)
      ..lineTo(left, top + 9)
      ..quadraticBezierTo(left, top, left + 9, top)
      ..close();
    final paint = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.8
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    for (final metric in path.computeMetrics()) {
      var distance = 0.0;
      while (distance < metric.length) {
        final end = distance + 4.0 < metric.length
            ? distance + 4.0
            : metric.length;
        canvas.drawPath(metric.extractPath(distance, end), paint);
        distance += 7.0;
      }
    }
  }

  @override
  bool shouldRepaint(covariant _DottedTaskBubblePainter oldDelegate) =>
      oldDelegate.color != color;
}
