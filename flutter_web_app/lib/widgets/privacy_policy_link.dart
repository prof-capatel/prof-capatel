import 'package:flutter/material.dart';
import '../utils/url_helper.dart';

class PrivacyPolicyLink extends StatelessWidget {
  final String label;

  const PrivacyPolicyLink({
    Key? key,
    this.label = 'Privacy Policy',
  }) : super(key: key);

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final linkColor = isDark ? const Color(0xFF94A3B8) : const Color(0xFF475569);

    return Center(
      child: TextButton.icon(
        onPressed: () => UrlHelper.openExternalUrl(context, UrlHelper.privacyPolicyUrl),
        style: TextButton.styleFrom(
          foregroundColor: linkColor,
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
          minimumSize: const Size(0, 36),
          tapTargetSize: MaterialTapTargetSize.shrinkWrap,
        ),
        icon: Icon(
          Icons.privacy_tip_outlined,
          size: 15,
          color: isDark ? const Color(0xFF818CF8) : const Color(0xFF4F46E5),
        ),
        label: Text(
          label,
          style: TextStyle(
            fontSize: 12.5,
            fontWeight: FontWeight.w600,
            color: linkColor,
            decoration: TextDecoration.underline,
            decorationColor: linkColor.withOpacity(0.6),
          ),
        ),
      ),
    );
  }
}
