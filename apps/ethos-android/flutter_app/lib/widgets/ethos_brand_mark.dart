import 'package:flutter/material.dart';

class EthosBrandMark extends StatelessWidget {
  const EthosBrandMark({this.width = 112, super.key});

  final double width;

  @override
  Widget build(BuildContext context) {
    return Image.asset(
      'assets/brand/ethos-logo.png',
      width: width,
      height: width * 770 / 988,
      fit: BoxFit.contain,
      semanticLabel: 'شعار Ethos',
    );
  }
}
