import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

class ConnectionPlaceholder extends StatelessWidget {
  const ConnectionPlaceholder({
    required this.icon,
    required this.title,
    required this.message,
    super.key,
  });

  final IconData icon;
  final String title;
  final String message;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(28),
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 360),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 68,
                height: 68,
                decoration: BoxDecoration(
                  color: const Color(0xFFEAE7FF),
                  borderRadius: BorderRadius.circular(22),
                ),
                child: Icon(icon, color: EthosColors.accentStrong, size: 30),
              ),
              const SizedBox(height: 18),
              Text(
                title,
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.titleLarge,
              ),
              const SizedBox(height: 8),
              Text(
                message,
                textAlign: TextAlign.center,
                style: const TextStyle(color: EthosColors.muted, height: 1.5),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
