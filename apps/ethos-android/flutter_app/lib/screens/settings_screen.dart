import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

class SettingsScreen extends StatelessWidget {
  const SettingsScreen({
    required this.onLogout,
    this.serverUrl,
    this.userId,
    super.key,
  });

  final VoidCallback onLogout;
  final String? serverUrl;
  final String? userId;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text('الحساب والاتصال', style: Theme.of(context).textTheme.titleLarge),
        const SizedBox(height: 12),
        Card(
          child: Column(
            children: [
              ListTile(
                leading: Icon(
                  Icons.cloud_outlined,
                  color: EthosColors.accentStrong,
                ),
                title: Text('خادم Ethos'),
                subtitle: Text(serverUrl ?? 'لم يتم تحديد الخادم'),
                trailing: const Icon(
                  Icons.verified_user_outlined,
                  color: EthosColors.mint,
                ),
              ),
              const Divider(height: 1, indent: 56),
              ListTile(
                leading: const Icon(Icons.person_outline_rounded),
                title: const Text('الحساب'),
                subtitle: Text(userId ?? 'تم تسجيل الدخول'),
              ),
              const Divider(height: 1, indent: 56),
              ListTile(
                leading: const Icon(
                  Icons.lock_outline_rounded,
                  color: EthosColors.mint,
                ),
                title: const Text('حماية الحساب'),
                subtitle: const Text('OAuth وPKCE وتخزين آمن على Android'),
                onTap: () => _showInfo(context),
              ),
              const Divider(height: 1, indent: 56),
              const ListTile(
                leading: Icon(Icons.info_outline_rounded),
                title: Text('حول التطبيق'),
                subtitle: Text(
                  'نسخة تطوير مبكرة — الاستكشاف ورفع الملفات قيد المراجعة',
                ),
              ),
              const Divider(height: 1, indent: 56),
              ListTile(
                leading: const Icon(
                  Icons.logout_rounded,
                  color: Colors.redAccent,
                ),
                title: const Text('تسجيل الخروج'),
                onTap: onLogout,
              ),
            ],
          ),
        ),
        const SizedBox(height: 20),
        Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: const Color(0xFFEAE7FF),
            borderRadius: BorderRadius.circular(16),
          ),
          child: const Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(
                Icons.construction_outlined,
                color: EthosColors.accentStrong,
              ),
              SizedBox(width: 10),
              Expanded(
                child: Text(
                  'تم ربط تسجيل الدخول والجلسات والمحادثة الحية. رفع الملفات غير متاح مؤقتاً حتى اكتمال مراجعة أمانه.',
                  style: TextStyle(height: 1.5),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  void _showInfo(BuildContext context) {
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text(
          'تُحفظ رموز الدخول في مخزن Android المشفر ولا ترسلها واجهة Flutter.',
        ),
      ),
    );
  }
}
