import 'package:flutter/material.dart';

import '../widgets/connection_placeholder.dart';

class ExploreScreen extends StatelessWidget {
  const ExploreScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return const ConnectionPlaceholder(
      icon: Icons.explore_outlined,
      title: 'استكشف إمكانات Ethos',
      message: 'ستُعرض هنا الأدوات والمهارات والمحتويات المتاحة لحسابك بعد ربط واجهة الاستكشاف بالخادم.',
    );
  }
}
