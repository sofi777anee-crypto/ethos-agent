import 'package:flutter/material.dart';

import '../theme/app_theme.dart';
import 'ethos_brand_mark.dart';

class EthosStartupScreen extends StatelessWidget {
  const EthosStartupScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return const Scaffold(
      backgroundColor: EthosColors.canvas,
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            EthosBrandMark(width: 144),
            SizedBox(height: 24),
            SizedBox.square(
              dimension: 20,
              child: CircularProgressIndicator(
                strokeWidth: 2,
                color: EthosColors.accentStrong,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
