import 'dart:async';

import 'package:flutter/material.dart';

import '../services/mobile_runtime_controller.dart';
import 'subscription_sheet.dart';

class SettingsScreen extends StatelessWidget {
  const SettingsScreen({
    required this.onLogout,
    required this.onClose,
    required this.onOpenScheduledTasks,
    required this.controller,
    this.serverUrl,
    this.userId,
    this.displayName,
    this.email,
    super.key,
  });

  final VoidCallback onLogout;
  final VoidCallback onClose;
  final VoidCallback onOpenScheduledTasks;
  final MobileRuntimeController controller;
  final String? serverUrl;
  final String? userId;
  final String? displayName;
  final String? email;

  static const _background = Color(0xFFF1F2F4);
  static const _cardColor = Colors.white;
  static const _ink = Color(0xFF282A2D);
  static const _muted = Color(0xFF85898E);
  static const _divider = Color(0xFFEDEEF0);

  @override
  Widget build(BuildContext context) {
    final name = _accountName;
    final firstLetter = _firstLetter(name);
    return ColoredBox(
      color: _background,
      child: Column(
        children: [
          _AccountHeader(
            onClose: onClose,
            onNotifications: () =>
                unawaited(controller.openNotificationSettings()),
          ),
          Expanded(
            child: ListView(
              key: const Key('account-scroll-list'),
              physics: const BouncingScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
              children: [
                _profileCard(name, firstLetter),
                const SizedBox(height: 28),
                _planAndBalanceCard(context, controller),
                const SizedBox(height: 28),
                _menuGroup(context, [
                  _AccountMenuItem(
                    Icons.schedule_outlined,
                    'المهام المجدولة',
                    onTap: onOpenScheduledTasks,
                  ),
                  const _AccountMenuItem(
                    Icons.lightbulb_outline_rounded,
                    'معرفة',
                  ),
                  const _AccountMenuItem(
                    Icons.mail_outline_rounded,
                    'Mail Ethos',
                  ),
                  const _AccountMenuItem(
                    Icons.storage_outlined,
                    'قواعد البيانات',
                  ),
                  _AccountMenuItem(
                    Icons.credit_card_outlined,
                    'مساحة السحابية',
                  ),
                  _AccountMenuItem(Icons.extension_outlined, 'المهارات'),
                  _AccountMenuItem(Icons.hub_outlined, 'الموصلات'),
                  _AccountMenuItem(Icons.power_outlined, 'التكاملات'),
                ]),
                const SizedBox(height: 28),
                _menuGroup(context, [
                  _AccountMenuItem(
                    Icons.accessibility_new_rounded,
                    'التحكم في الهاتف',
                    value: 'تفعيل يدوي',
                    onTap: () => _explainAndOpenAccessibilitySettings(context),
                  ),
                ]),
                const SizedBox(height: 28),
                _menuGroup(context, const [
                  _AccountMenuItem(Icons.email_outlined, 'البريد الإلكتروني'),
                  _AccountMenuItem(Icons.phone_iphone_outlined, 'الهاتف'),
                  _AccountMenuItem(
                    Icons.desktop_windows_outlined,
                    'جهاز الكمبيوتر',
                  ),
                  _AccountMenuItem(
                    Icons.account_balance_wallet_outlined,
                    'المحفظة',
                  ),
                ]),
                const SizedBox(height: 28),
                _menuGroup(context, [
                  _AccountMenuItem(
                    Icons.account_circle_outlined,
                    'الحساب',
                    onTap: () => _showAccountDetails(context),
                  ),
                  const _AccountMenuItem(
                    Icons.language_rounded,
                    'اللغة',
                    value: 'العربية',
                  ),
                  const _AccountMenuItem(
                    Icons.dark_mode_outlined,
                    'المظهر',
                    value: 'النظام',
                    trailingIcon: Icons.expand_more_rounded,
                  ),
                  const _AccountMenuItem(
                    Icons.storage_rounded,
                    'مركز إدارة التخزين',
                    value: 'KB 667',
                  ),
                ]),
                const SizedBox(height: 28),
                _menuGroup(context, const [
                  _AccountMenuItem(
                    Icons.auto_awesome_outlined,
                    'اكتشف Ethos 2.0',
                    external: true,
                  ),
                  _AccountMenuItem(
                    Icons.favorite_border_rounded,
                    'قيّم هذا التطبيق',
                    external: true,
                  ),
                  _AccountMenuItem(
                    Icons.help_outline_rounded,
                    'الحصول على مساعدة',
                    external: true,
                  ),
                  _AccountMenuItem(
                    Icons.apps_outlined,
                    'الإصدار',
                    value: 'v0.1.1',
                    showChevron: false,
                  ),
                ]),
                const SizedBox(height: 28),
                _logoutCard(context),
              ],
            ),
          ),
        ],
      ),
    );
  }

  String get _accountName {
    final name = displayName?.trim();
    if (name != null && name.isNotEmpty) return name;
    final id = userId?.trim();
    if (id != null && id.isNotEmpty) return id;
    return 'حساب Ethos';
  }

  String _firstLetter(String name) {
    final trimmed = name.trim();
    if (trimmed.isEmpty) return 'E';
    return String.fromCharCode(trimmed.runes.first).toUpperCase();
  }

  Widget _profileCard(String name, String firstLetter) {
    return Container(
      constraints: const BoxConstraints(minHeight: 96),
      padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 16),
      decoration: BoxDecoration(
        color: _cardColor,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        children: [
          CircleAvatar(
            radius: 28,
            backgroundColor: const Color(0xFF604B45),
            child: Text(
              firstLetter,
              key: const Key('account-avatar-initial'),
              style: const TextStyle(
                color: Colors.white,
                fontSize: 24,
                fontWeight: FontWeight.w500,
              ),
            ),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  name,
                  key: const Key('account-display-name'),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: _ink,
                    fontSize: 18,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                const SizedBox(height: 5),
                const Text(
                  'حساب شخصي',
                  style: TextStyle(color: _muted, fontSize: 13),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _planAndBalanceCard(
    BuildContext context,
    MobileRuntimeController controller,
  ) {
    return AnimatedBuilder(
      animation: controller,
      builder: (context, _) {
        final overview = controller.subscriptionOverview;
        final planName = switch (overview?.plan) {
          'free' => 'مجاني',
          'pro' => 'Pro',
          'standard' => 'Standard',
          'custom' => 'Custom',
          'extended' => 'Extended',
          _ => controller.loadingSubscription ? 'جار التحميل…' : 'الخطة',
        };
        final balance = overview?.remainingCreditsLabel ?? '—';
        final balanceTitle = overview?.daily.limitCredits != null
            ? 'المتبقي اليوم'
            : 'الرصيد المتبقي';
        return Container(
          padding: const EdgeInsets.fromLTRB(18, 12, 18, 12),
          decoration: BoxDecoration(
            color: _cardColor,
            borderRadius: BorderRadius.circular(20),
          ),
          child: Column(
            children: [
              SizedBox(
                height: 48,
                child: Row(
                  children: [
                    Text(
                      planName,
                      key: const Key('account-current-plan'),
                      style: const TextStyle(
                        color: _ink,
                        fontFamily: 'serif',
                        fontSize: 21,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const Spacer(),
                    SizedBox(
                      width: 70,
                      height: 36,
                      child: FilledButton(
                        key: const Key('account-subscription-options'),
                        onPressed: () {
                          SubscriptionSheet.show(context, controller);
                        },
                        style: FilledButton.styleFrom(
                          backgroundColor: const Color(0xFF171719),
                          foregroundColor: Colors.white,
                          padding: EdgeInsets.zero,
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(11),
                          ),
                        ),
                        child: const Text(
                          'الخطط',
                          style: TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              const Divider(height: 1, color: _divider),
              SizedBox(
                height: 52,
                child: InkWell(
                  key: const Key('account-credit-balance'),
                  onTap: () => SubscriptionSheet.show(context, controller),
                  child: Row(
                    children: [
                      const Icon(
                        Icons.auto_awesome_outlined,
                        color: _ink,
                        size: 21,
                      ),
                      const SizedBox(width: 8),
                      Text(
                        balanceTitle,
                        style: const TextStyle(color: _ink, fontSize: 15),
                      ),
                      const Spacer(),
                      Text(
                        balance,
                        style: const TextStyle(color: _muted, fontSize: 16),
                      ),
                      const SizedBox(width: 8),
                      const Icon(
                        Icons.chevron_left_rounded,
                        color: _muted,
                        size: 22,
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _menuGroup(BuildContext context, List<_AccountMenuItem> items) {
    return Container(
      decoration: BoxDecoration(
        color: _cardColor,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Column(
        children: [
          for (var index = 0; index < items.length; index++) ...[
            _AccountMenuRow(
              item: items[index],
              onTap:
                  items[index].onTap ??
                  () => _showMessage(context, 'سيتم تفعيل هذا القسم لاحقاً.'),
            ),
            if (index != items.length - 1)
              const Padding(
                padding: EdgeInsets.symmetric(horizontal: 18),
                child: Divider(height: 1, color: _divider),
              ),
          ],
        ],
      ),
    );
  }

  Widget _logoutCard(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: _cardColor,
        borderRadius: BorderRadius.circular(20),
      ),
      child: _AccountMenuRow(
        item: const _AccountMenuItem(
          Icons.logout_rounded,
          'تسجيل الخروج',
          iconColor: Color(0xFF3E4145),
          showChevron: false,
        ),
        onTap: onLogout,
      ),
    );
  }

  Future<void> _explainAndOpenAccessibilitySettings(
    BuildContext context,
  ) async {
    final accepted = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('صلاحية التحكم في الهاتف'),
        content: const Text(
          'تسمح هذه الخدمة لـEthos بتنفيذ خطوات واجهة محدودة على هاتفك، مثل فتح تطبيق أو النقر على نص ظاهر. '
          'لا تُفعّل تلقائياً؛ عليك تشغيلها يدوياً في Android. لا تُرسل الشاشة أو تُستخدم الخدمة لأي خطوة '
          'حتى يطلب الوكيل موافقتك على خطة محددة. امنحها فقط إذا كنت تثق بهذا الخادم والتطبيق.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('ليس الآن'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('فتح إعدادات Android'),
          ),
        ],
      ),
    );
    if (accepted != true || !context.mounted) return;
    try {
      await controller.openAccessibilitySettings();
    } catch (_) {
      if (context.mounted) {
        _showMessage(context, 'تعذر فتح إعدادات إمكانية الوصول في Android.');
      }
    }
  }

  void _showAccountDetails(BuildContext context) {
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      backgroundColor: Colors.white,
      builder: (context) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(22, 8, 22, 24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'تفاصيل الحساب',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              const SizedBox(height: 16),
              _detailLine('الاسم', _accountName),
              if (email?.trim().isNotEmpty == true)
                _detailLine('البريد الإلكتروني', email!.trim()),
              if (userId?.trim().isNotEmpty == true)
                _detailLine('معرّف المستخدم', userId!.trim()),
              if (serverUrl?.trim().isNotEmpty == true)
                _detailLine('خادم Ethos', serverUrl!.trim()),
            ],
          ),
        ),
      ),
    );
  }

  Widget _detailLine(String label, String value) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 7),
    child: Row(
      children: [
        Text(label, style: const TextStyle(color: _muted)),
        const Spacer(),
        Flexible(child: Text(value, textAlign: TextAlign.end)),
      ],
    ),
  );

  void _showMessage(BuildContext context, String message) {
    ScaffoldMessenger.maybeOf(context)
        ?.showSnackBar(SnackBar(content: Text(message)));
  }
}

class _AccountHeader extends StatelessWidget {
  const _AccountHeader({required this.onClose, required this.onNotifications});

  final VoidCallback onClose;
  final VoidCallback onNotifications;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 14),
      child: SizedBox(
        height: 56,
        child: Stack(
          alignment: Alignment.center,
          children: [
            Align(
              alignment: Alignment.centerLeft,
              child: IconButton(
                tooltip: 'الإشعارات',
                onPressed: onNotifications,
                icon: const Icon(Icons.notifications_none_rounded, size: 25),
              ),
            ),
            Center(
              child: Text(
                'Ethos',
                style: TextStyle(
                  color: SettingsScreen._ink,
                  fontFamily: 'serif',
                  fontSize: 25,
                  fontWeight: FontWeight.w700,
                  letterSpacing: 0.2,
                ),
              ),
            ),
            Align(
              alignment: Alignment.centerRight,
              child: IconButton(
                tooltip: 'رجوع',
                onPressed: onClose,
                icon: const Icon(Icons.chevron_right_rounded, size: 28),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _AccountMenuItem {
  const _AccountMenuItem(
    this.icon,
    this.title, {
    this.value,
    this.trailingIcon,
    this.showChevron = true,
    this.external = false,
    this.iconColor = SettingsScreen._ink,
    this.onTap,
  });

  final IconData icon;
  final String title;
  final String? value;
  final IconData? trailingIcon;
  final bool showChevron;
  final bool external;
  final Color iconColor;
  final VoidCallback? onTap;
}

class _AccountMenuRow extends StatelessWidget {
  const _AccountMenuRow({required this.item, required this.onTap});

  final _AccountMenuItem item;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 56,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(18),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 20),
          child: Row(
            children: [
              Icon(item.icon, color: item.iconColor, size: 22),
              const SizedBox(width: 14),
              Expanded(
                child: Text(
                  item.title,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: SettingsScreen._ink,
                    fontSize: 15,
                  ),
                ),
              ),
              if (item.value != null) ...[
                const SizedBox(width: 8),
                Text(
                  item.value!,
                  style: const TextStyle(
                    color: SettingsScreen._muted,
                    fontSize: 14,
                  ),
                ),
              ],
              if (item.showChevron) ...[
                const SizedBox(width: 10),
                Icon(
                  item.trailingIcon ??
                      (item.external
                          ? Icons.north_east_rounded
                          : Icons.chevron_left_rounded),
                  color: const Color(0xFF96999E),
                  size: 21,
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
