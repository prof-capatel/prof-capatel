import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

class UrlHelper {
  static const String privacyPolicyUrl = 'https://curiosityhub.co.in/privacy-policy.html';
  static const MethodChannel _browserChannel = MethodChannel('com.curiosityhubnew.app/browser');

  /// Opens [url] in the external system browser via native Android Intent.
  /// Displays a user-friendly fallback message if no browser handler is available.
  static Future<void> openExternalUrl(BuildContext context, String url) async {
    try {
      final launched = await _browserChannel.invokeMethod<bool>('openUrl', {'url': url});
      if (launched == true) return;
    } catch (_) {
      // Fall through to SnackBar fallback below
    }

    if (context.mounted) {
      await Clipboard.setData(ClipboardData(text: url));
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Unable to open browser automatically. Link copied: $url'),
          behavior: SnackBarBehavior.floating,
        ),
      );
    }
  }
}
