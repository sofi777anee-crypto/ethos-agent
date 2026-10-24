import 'package:flutter/material.dart';

import '../theme/app_theme.dart';
import '../services/mobile_runtime_controller.dart';
import 'chat_screen.dart';
import 'explore_screen.dart';
import 'sessions_screen.dart';
import 'settings_screen.dart';

class HomeShell extends StatefulWidget {
  const HomeShell({
    required this.onLogout,
    required this.runtimeController,
    this.serverUrl,
    this.userId,
    super.key,
  });

  final VoidCallback onLogout;
  final MobileRuntimeController runtimeController;
  final String? serverUrl;
  final String? userId;

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _index = 0;

  static const _titles = ['المحادثة', 'الجلسات', 'استكشاف', 'الإعدادات'];
  static const _icons = [
    Icons.chat_bubble_outline_rounded,
    Icons.history_rounded,
    Icons.explore_outlined,
    Icons.settings_outlined,
  ];

  @override
  Widget build(BuildContext context) {
    final pages = <Widget>[
      ChatScreen(controller: widget.runtimeController),
      SessionsScreen(
        controller: widget.runtimeController,
        onOpenSession: _openSession,
      ),
      const ExploreScreen(),
      SettingsScreen(
        onLogout: widget.onLogout,
        serverUrl: widget.serverUrl,
        userId: widget.userId,
      ),
    ];
    return Directionality(
      textDirection: TextDirection.rtl,
      child: Scaffold(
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
                      Text('Ethos', style: Theme.of(context).textTheme.titleLarge),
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
                  leading: const Icon(Icons.add_comment_outlined),
                  title: const Text('محادثة جديدة'),
                  onTap: () {
                    Navigator.of(context).pop();
                    widget.runtimeController.newChat();
                    setState(() => _index = 0);
                  },
                ),
                const SizedBox(height: 12),
              ],
            ),
          ),
        ),
        appBar: _index == 0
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
        body: SafeArea(child: IndexedStack(index: _index, children: pages)),
        bottomNavigationBar: _index == 0
            ? null
            : NavigationBar(
                selectedIndex: _index,
                onDestinationSelected: (value) => setState(() => _index = value),
                destinations: const [
                  NavigationDestination(
                    icon: Icon(Icons.chat_bubble_outline_rounded),
                    selectedIcon: Icon(Icons.chat_bubble_rounded),
                    label: 'المحادثة',
                  ),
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
                    label: 'الإعدادات',
                  ),
                ],
              ),
      ),
    );
  }

  void _selectTab(int value) {
    setState(() => _index = value);
    Navigator.of(context).pop();
  }

  Future<void> _openSession(String sessionId) async {
    await widget.runtimeController.openChat(sessionId: sessionId);
    if (mounted) setState(() => _index = 0);
  }
}
