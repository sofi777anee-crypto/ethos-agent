import 'dart:async';

import 'package:flutter/material.dart';

import '../services/mobile_runtime_controller.dart';
import '../theme/app_theme.dart';
import 'chat_screen.dart';
import 'explore_screen.dart';
import 'scheduled_tasks_screen.dart';
import 'sessions_screen.dart';
import 'settings_screen.dart';
import 'tasks_screen.dart';

class HomeShell extends StatefulWidget {
  const HomeShell({
    required this.onLogout,
    required this.runtimeController,
    this.serverUrl,
    this.userId,
    this.displayName,
    this.email,
    super.key,
  });

  final VoidCallback onLogout;
  final MobileRuntimeController runtimeController;
  final String? serverUrl;
  final String? userId;
  final String? displayName;
  final String? email;

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  static const _agentIndex = 0;
  static const _tasksIndex = 1;
  static const _sessionsIndex = 2;
  static const _settingsIndex = 4;
  static const _scheduledTasksIndex = 5;

  int _index = _tasksIndex;
  int _previousIndex = _tasksIndex;

  static const _titles = ['المحادثة', 'المهام', 'الجلسات', 'استكشاف', 'الحساب'];
  static const _icons = [
    Icons.chat_bubble_outline_rounded,
    Icons.task_alt_outlined,
    Icons.history_rounded,
    Icons.explore_outlined,
    Icons.person_outline_rounded,
  ];

  @override
  Widget build(BuildContext context) {
    final pages = <Widget>[
      ChatScreen(controller: widget.runtimeController),
      TasksScreen(
        controller: widget.runtimeController,
        onOpenAgent: _openAgent,
        onNewTask: _startNewTask,
        onOpenTask: _openTask,
        onOpenAccount: _openAccount,
      ),
      SessionsScreen(
        controller: widget.runtimeController,
        onOpenSession: _openTask,
      ),
      const ExploreScreen(),
      SettingsScreen(
        onLogout: widget.onLogout,
        onClose: _closeAccount,
        onOpenScheduledTasks: _openScheduledTasks,
        controller: widget.runtimeController,
        serverUrl: widget.serverUrl,
        userId: widget.userId,
        displayName: widget.displayName,
        email: widget.email,
      ),
      ScheduledTasksScreen(
        controller: widget.runtimeController,
        onBack: _closeScheduledTasks,
      ),
    ];

    return Directionality(
      textDirection: TextDirection.rtl,
      child: Scaffold(
        backgroundColor: _index == _agentIndex ? const Color(0xFFEAEAEB) : null,
        drawer: Drawer(
          child: SafeArea(
            child: Column(
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 20, 20, 18),
                  child: Row(
                    children: [
                      Container(
                        width: 38,
                        height: 38,
                        decoration: BoxDecoration(
                          color: EthosColors.accentStrong,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: const Icon(
                          Icons.auto_awesome_rounded,
                          color: Colors.white,
                          size: 20,
                        ),
                      ),
                      const SizedBox(width: 12),
                      Text(
                        'Ethos',
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                    ],
                  ),
                ),
                const Divider(height: 1),
                const SizedBox(height: 8),
                for (var i = 0; i < _titles.length; i++)
                  ListTile(
                    selected: _index == i,
                    leading: Icon(_icons[i]),
                    title: Text(_titles[i]),
                    onTap: () => _selectTab(i),
                  ),
                const Spacer(),
                ListTile(
                  leading: const Icon(Icons.add_circle_outline_rounded),
                  title: const Text('مهمة جديدة'),
                  onTap: () {
                    Navigator.of(context).pop();
                    _startNewTask();
                  },
                ),
                const SizedBox(height: 12),
              ],
            ),
          ),
        ),
        appBar:
            _index == _agentIndex ||
                _index == _tasksIndex ||
                _index == _settingsIndex ||
                _index == _scheduledTasksIndex
            ? null
            : AppBar(
                title: Row(
                  children: [
                    Container(
                      width: 32,
                      height: 32,
                      decoration: BoxDecoration(
                        color: EthosColors.accentStrong,
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: const Icon(
                        Icons.auto_awesome_rounded,
                        color: Colors.white,
                        size: 18,
                      ),
                    ),
                    const SizedBox(width: 10),
                    const Text('Ethos'),
                    const Spacer(),
                    Text(
                      _titles[_index],
                      style: Theme.of(context).textTheme.titleSmall,
                    ),
                  ],
                ),
              ),
        body: SafeArea(
          child: IndexedStack(index: _index, children: pages),
        ),
        bottomNavigationBar:
            _index < _sessionsIndex ||
                _index == _settingsIndex ||
                _index == _scheduledTasksIndex
            ? null
            : NavigationBar(
                selectedIndex: _index - _sessionsIndex,
                onDestinationSelected: (value) =>
                    _selectTab(value + _sessionsIndex, closeDrawer: false),
                destinations: const [
                  NavigationDestination(
                    icon: Icon(Icons.history_rounded),
                    selectedIcon: Icon(Icons.history_rounded),
                    label: 'الجلسات',
                  ),
                  NavigationDestination(
                    icon: Icon(Icons.explore_outlined),
                    selectedIcon: Icon(Icons.explore_rounded),
                    label: 'استكشاف',
                  ),
                  NavigationDestination(
                    icon: Icon(Icons.settings_outlined),
                    selectedIcon: Icon(Icons.settings_rounded),
                    label: 'الحساب',
                  ),
                ],
              ),
      ),
    );
  }

  void _openAgent() {
    if (!widget.runtimeController.hasResumableSession) {
      unawaited(widget.runtimeController.newChat());
    }
    setState(() => _index = _agentIndex);
  }

  void _openAccount() {
    _previousIndex = _index;
    unawaited(widget.runtimeController.refreshSubscription());
    setState(() => _index = _settingsIndex);
  }

  void _closeAccount() {
    setState(
      () => _index = _previousIndex == _settingsIndex
          ? _tasksIndex
          : _previousIndex,
    );
  }

  void _openScheduledTasks() {
    unawaited(widget.runtimeController.refreshCronOverview());
    setState(() => _index = _scheduledTasksIndex);
  }

  void _closeScheduledTasks() {
    setState(() => _index = _settingsIndex);
  }

  void _startNewTask() {
    setState(() => _index = _agentIndex);
    unawaited(widget.runtimeController.newChat());
  }

  Future<void> _openTask(String sessionId) async {
    await widget.runtimeController.openChat(sessionId: sessionId);
    if (mounted) setState(() => _index = _agentIndex);
  }

  void _selectTab(int value, {bool closeDrawer = true}) {
    if (value == _settingsIndex && _index != _settingsIndex) {
      _previousIndex = _index;
      unawaited(widget.runtimeController.refreshSubscription());
    }
    if (value == _agentIndex && !widget.runtimeController.hasResumableSession) {
      unawaited(widget.runtimeController.newChat());
    }
    if (value == _tasksIndex) {
      unawaited(widget.runtimeController.loadSessions());
    }
    setState(() => _index = value);
    if (closeDrawer && Navigator.of(context).canPop()) {
      Navigator.of(context).pop();
    }
  }
}
