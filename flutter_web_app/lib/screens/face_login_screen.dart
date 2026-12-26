import 'dart:async';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';
import '../config/api_config.dart';
import '../providers/auth_provider.dart';
import '../providers/attendance_provider.dart';
import '../services/api_service.dart';
import '../services/camera_web_service.dart';
import '../utils/error_formatter.dart';
import '../providers/theme_provider.dart';
import '../widgets/exit_dialog.dart';
import '../widgets/privacy_policy_link.dart';
import '../widgets/theme_dialog.dart';
import 'employee_mobile_home_screen.dart';
import 'employee_registration_screen.dart';
import 'tenant_server_setup_screen.dart';

class FaceLoginScreen extends StatefulWidget {
  const FaceLoginScreen({Key? key}) : super(key: key);

  @override
  State<FaceLoginScreen> createState() => _FaceLoginScreenState();
}

class _FaceLoginScreenState extends State<FaceLoginScreen> {
  final CameraWebService _cameraService = CameraWebService();
  bool _showFaceScanner = false;
  bool _isInitializingCamera = false;
  bool _isCameraReady = false;
  bool _isAuthenticating = false;
  String? _errorMessage;
  int _countdownSeconds = 2;
  Timer? _countdownTimer;
  bool _isCountingDown = false;

  @override
  void initState() {
    super.initState();
    // Do not auto-start camera on launch; activate only when user taps "Scan Face to Log In"
  }

  void _stopFaceScan() {
    _countdownTimer?.cancel();
    _cameraService.dispose();
    if (mounted) {
      setState(() {
        _showFaceScanner = false;
        _isInitializingCamera = false;
        _isCameraReady = false;
        _isCountingDown = false;
        _isAuthenticating = false;
      });
    }
  }

  Future<void> _startFaceScan() async {
    if (_isInitializingCamera || _isAuthenticating) return;
    _countdownTimer?.cancel();
    setState(() {
      _showFaceScanner = true;
      _isInitializingCamera = true;
      _isCameraReady = false;
      _isCountingDown = false;
      _errorMessage = null;
    });

    try {
      await _cameraService.initialize(useFrontCamera: true);
      if (!mounted) {
        _cameraService.dispose();
        return;
      }
      if (!_showFaceScanner) {
        // User cancelled while camera was initializing
        _cameraService.dispose();
        return;
      }
      setState(() {
        _isCameraReady = true;
        _isInitializingCamera = false;
        _errorMessage = null;
      });
      _startAutoCaptureCountdown();
    } catch (e) {
      _cameraService.dispose();
      if (mounted) {
        setState(() {
          _showFaceScanner = false;
          _isInitializingCamera = false;
          _isCameraReady = false;
          _errorMessage = ErrorFormatter.format(e);
        });
      }
    }
  }

  Future<void> _openSetupScreen() async {
    _stopFaceScan();
    await Navigator.of(context).push(
      MaterialPageRoute(builder: (_) => const TenantServerSetupScreen(isEditing: true)),
    );
  }

  Future<void> _openRegistrationScreen() async {
    _stopFaceScan();
    await Navigator.of(context).push(
      MaterialPageRoute(builder: (_) => const EmployeeRegistrationScreen()),
    );
  }

  void _startAutoCaptureCountdown() {
    if (_isAuthenticating || !mounted || !_showFaceScanner || !_isCameraReady) return;
    _countdownTimer?.cancel();
    setState(() {
      _countdownSeconds = 2;
      _isCountingDown = true;
    });

    _countdownTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (!mounted || !_showFaceScanner) {
        timer.cancel();
        return;
      }
      if (_countdownSeconds > 1) {
        setState(() => _countdownSeconds--);
      } else {
        timer.cancel();
        setState(() => _isCountingDown = false);
        _handleFaceLogin();
      }
    });
  }

  Future<void> _handleFaceLogin() async {
    _countdownTimer?.cancel();
    setState(() => _isCountingDown = false);
    if (_isAuthenticating || !_isCameraReady) return;

    setState(() {
      _isAuthenticating = true;
      _errorMessage = null;
    });

    try {
      final frameBytes = await _cameraService.captureFrame();
      if (frameBytes == null) {
        if (mounted) {
          setState(() {
            _isAuthenticating = false;
          });
        }
        return;
      }

      final authProvider = context.read<AuthProvider>();
      final success = await authProvider.loginWithFace(frameBytes);

      if (success && mounted) {
        _cameraService.dispose();
        Navigator.of(context).pushReplacement(
          MaterialPageRoute(builder: (_) => const EmployeeMobileHomeScreen()),
        );
      } else if (mounted) {
        setState(() {
          _errorMessage = authProvider.errorMessage ?? 'Face not recognized in institution records.';
          _isAuthenticating = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _errorMessage = ErrorFormatter.format(e);
          _isAuthenticating = false;
        });
      }
    }
  }

  void _showPasswordLoginDialog() {
    final usernameCtrl = TextEditingController();
    final passwordCtrl = TextEditingController();
    bool isLoggingIn = false;
    String? dialogError;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    showDialog(
      context: context,
      barrierDismissible: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          scrollable: true,
          backgroundColor: isDark ? const Color(0xFF161B22) : Colors.white,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
            side: BorderSide(color: isDark ? Colors.white.withOpacity(0.12) : const Color(0xFFE2E8F0)),
          ),
          title: Row(
            children: [
              const Icon(Icons.lock_outline_rounded, color: Color(0xFF6366F1)),
              const SizedBox(width: 10),
              Text(
                'Password Sign In',
                style: TextStyle(
                  color: isDark ? Colors.white : const Color(0xFF0F172A),
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                TextField(
                  controller: usernameCtrl,
                  style: TextStyle(color: isDark ? Colors.white : const Color(0xFF0F172A)),
                  decoration: InputDecoration(
                    labelText: 'Username or Roll Number',
                    labelStyle: TextStyle(color: isDark ? Colors.white.withOpacity(0.6) : const Color(0xFF64748B)),
                    filled: true,
                    fillColor: isDark ? const Color(0xFF0D1117) : const Color(0xFFF8FAFC),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(10),
                      borderSide: BorderSide(color: isDark ? Colors.white.withOpacity(0.15) : const Color(0xFFCBD5E1)),
                    ),
                    enabledBorder: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(10),
                      borderSide: BorderSide(color: isDark ? Colors.white.withOpacity(0.15) : const Color(0xFFCBD5E1)),
                    ),
                    focusedBorder: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(10),
                      borderSide: const BorderSide(color: Color(0xFF6366F1), width: 1.5),
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: passwordCtrl,
                  obscureText: true,
                  style: TextStyle(color: isDark ? Colors.white : const Color(0xFF0F172A)),
                  decoration: InputDecoration(
                    labelText: 'Password',
                    labelStyle: TextStyle(color: isDark ? Colors.white.withOpacity(0.6) : const Color(0xFF64748B)),
                    filled: true,
                    fillColor: isDark ? const Color(0xFF0D1117) : const Color(0xFFF8FAFC),
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(10),
                      borderSide: BorderSide(color: isDark ? Colors.white.withOpacity(0.15) : const Color(0xFFCBD5E1)),
                    ),
                    enabledBorder: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(10),
                      borderSide: BorderSide(color: isDark ? Colors.white.withOpacity(0.15) : const Color(0xFFCBD5E1)),
                    ),
                    focusedBorder: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(10),
                      borderSide: const BorderSide(color: Color(0xFF6366F1), width: 1.5),
                    ),
                  ),
                ),
                if (dialogError != null) ...[
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: const Color(0xFFEF4444).withOpacity(0.15),
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(color: const Color(0xFFEF4444).withOpacity(0.5)),
                    ),
                    child: Row(
                      children: [
                        const Icon(Icons.error_outline_rounded, color: Color(0xFFEF4444), size: 16),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            dialogError!,
                            style: const TextStyle(color: Color(0xFFEF4444), fontSize: 12, fontWeight: FontWeight.w600),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 18),
                // Dedicated High-Contrast Full-Width "Login" Button Inside Content
                SizedBox(
                  width: double.infinity,
                  height: 46,
                  child: ElevatedButton(
                    onPressed: isLoggingIn
                        ? null
                        : () async {
                            if (usernameCtrl.text.trim().isEmpty || passwordCtrl.text.trim().isEmpty) {
                              setDialogState(() => dialogError = 'Please enter both username and password.');
                              return;
                            }
                            setDialogState(() {
                              isLoggingIn = true;
                              dialogError = null;
                            });
                            try {
                              final auth = context.read<AuthProvider>();
                              final ok = await auth.loginWithPassword(
                                usernameCtrl.text.trim(),
                                passwordCtrl.text.trim(),
                                tenantSlug: auth.tenantSlug,
                              );

                              if (ok && mounted) {
                                Navigator.of(ctx).pop();
                                _countdownTimer?.cancel();
                                _cameraService.dispose();
                                Navigator.of(context).pushReplacement(
                                  MaterialPageRoute(builder: (_) => const EmployeeMobileHomeScreen()),
                                );
                              } else if (mounted) {
                                setDialogState(() {
                                  isLoggingIn = false;
                                  dialogError = auth.errorMessage ?? 'Invalid credentials. Please verify your username and password.';
                                });
                              }
                            } catch (e) {
                              if (mounted) {
                                setDialogState(() {
                                  isLoggingIn = false;
                                  dialogError = ErrorFormatter.format(e);
                                });
                              }
                            }
                          },
                    style: ElevatedButton.styleFrom(
                      backgroundColor: const Color(0xFF6366F1),
                      foregroundColor: Colors.white,
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                      elevation: 2,
                    ),
                    child: isLoggingIn
                        ? const SizedBox(
                            width: 18,
                            height: 18,
                            child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                          )
                        : const Text(
                            'Login',
                            style: TextStyle(
                              color: Colors.white,
                              fontSize: 15,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                  ),
                ),
                const SizedBox(height: 6),
                Center(
                  child: TextButton(
                    onPressed: () => Navigator.of(ctx).pop(),
                    child: Text(
                      'Cancel',
                      style: TextStyle(
                        color: isDark ? Colors.white.withOpacity(0.6) : const Color(0xFF64748B),
                        fontSize: 13,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  void _showServerConfigDialog() {
    final urlCtrl = TextEditingController(text: ApiConfig.baseUrl);

    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: const Color(0xFF161B22),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: BorderSide(color: Colors.white.withOpacity(0.1)),
        ),
        title: const Row(
          children: [
            Icon(Icons.dns_rounded, color: Color(0xFF6366F1)),
            SizedBox(width: 10),
            Text(
              'Server Connection',
              style: TextStyle(color: Colors.white, fontSize: 16, fontWeight: FontWeight.w700),
            ),
          ],
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Backend FastAPI host address:',
              style: TextStyle(color: Colors.white.withOpacity(0.7), fontSize: 13),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: urlCtrl,
              style: const TextStyle(color: Colors.white, fontSize: 13),
              decoration: InputDecoration(
                hintText: 'http://10.192.19.168:8000',
                filled: true,
                fillColor: const Color(0xFF0D1117),
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
              ),
            ),
            const SizedBox(height: 8),
            Text(
              'Default LAN: http://10.192.19.168:8000',
              style: TextStyle(color: Colors.white.withOpacity(0.4), fontSize: 11),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: Text('Cancel', style: TextStyle(color: Colors.white.withOpacity(0.6))),
          ),
          ElevatedButton(
            onPressed: () async {
              final newUrl = urlCtrl.text.trim();
              if (newUrl.isNotEmpty) {
                await ApiConfig.setBaseUrl(newUrl);
                if (mounted) {
                  context.read<AttendanceProvider>().initConfig();
                  Navigator.of(ctx).pop();
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(content: Text('Server updated to $newUrl')),
                  );
                }
              }
            },
            style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF6366F1)),
            child: const Text('Save'),
          ),
        ],
      ),
    );
  }

  void _showSwitchOrgDialog() {
    final authProvider = context.read<AuthProvider>();
    final orgCtrl = TextEditingController(text: authProvider.tenantSlug);
    bool isValidating = false;
    String? errorText;

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          backgroundColor: const Color(0xFF161B22),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
            side: BorderSide(color: Colors.white.withOpacity(0.1)),
          ),
          title: const Row(
            children: [
              Icon(Icons.business_rounded, color: Color(0xFF6366F1)),
              SizedBox(width: 10),
              Text(
                'Organization Code',
                style: TextStyle(color: Colors.white, fontSize: 16, fontWeight: FontWeight.w700),
              ),
            ],
          ),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Enter your institution or corporate slug (e.g. pulin1, default):',
                style: TextStyle(color: Colors.white.withOpacity(0.7), fontSize: 13),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: orgCtrl,
                style: const TextStyle(color: Colors.white, fontSize: 14, fontWeight: FontWeight.bold),
                decoration: InputDecoration(
                  hintText: 'e.g. pulin1',
                  filled: true,
                  fillColor: const Color(0xFF0D1117),
                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                  errorText: errorText,
                ),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(),
              child: Text('Cancel', style: TextStyle(color: Colors.white.withOpacity(0.6))),
            ),
            ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF6366F1)),
              onPressed: isValidating
                  ? null
                  : () async {
                      final code = orgCtrl.text.trim().toLowerCase();
                      if (code.isEmpty) return;
                      setDialogState(() {
                        isValidating = true;
                        errorText = null;
                      });

                      try {
                        final res = await ApiService.resolveTenant(code);
                        final tName = res['tenant']?['name'] ?? code;
                        await authProvider.setTenant(code, name: tName);
                        if (mounted) {
                          context.read<AttendanceProvider>().initConfig(tenantSlug: code);
                          Navigator.of(ctx).pop();
                          ScaffoldMessenger.of(context).showSnackBar(
                            SnackBar(
                              content: Text('Connected to $tName ($code)'),
                              backgroundColor: const Color(0xFF10B981),
                            ),
                          );
                        }
                      } catch (e) {
                        setDialogState(() {
                          isValidating = false;
                          errorText = e.toString().replaceAll('Exception:', '').trim();
                        });
                      }
                    },
              child: isValidating
                  ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                  : const Text('Connect Org'),
            ),
          ],
        ),
      ),
    );
  }

  @override
  void dispose() {
    _countdownTimer?.cancel();
    _cameraService.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final branding = context.watch<AttendanceProvider>().geofenceConfig;
    final isDark = Theme.of(context).brightness == Brightness.dark;

    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, result) async {
        if (didPop) return;
        final shouldExit = await showExitConfirmationDialog(context);
        if (shouldExit == true) {
          SystemNavigator.pop();
        }
      },
      child: Scaffold(
        backgroundColor: isDark ? const Color(0xFF0D1117) : const Color(0xFFF8FAFC),
      appBar: AppBar(
        backgroundColor: Colors.transparent,
        elevation: 0,
        actions: [
          // Theme Switcher 3-Way Action (Light / Dark / System Default)
          Consumer<ThemeProvider>(
            builder: (ctx, themeProv, _) => IconButton(
              icon: Icon(themeProv.themeIcon, color: isDark ? Colors.white70 : const Color(0xFF0F172A), size: 20),
              tooltip: 'Theme: ${themeProv.themeDisplayName}',
              onPressed: () => showThemeSelectionDialog(context),
            ),
          ),
          Consumer<AuthProvider>(
            builder: (ctx, auth, _) => TextButton.icon(
              style: TextButton.styleFrom(
                foregroundColor: const Color(0xFF818CF8),
                padding: const EdgeInsets.symmetric(horizontal: 10),
              ),
              icon: const Icon(Icons.business_rounded, size: 16),
              label: Text(
                auth.tenantSlug.toUpperCase(),
                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12),
              ),
              onPressed: _openSetupScreen,
            ),
          ),
          IconButton(
            icon: Icon(Icons.tune_rounded, color: isDark ? Colors.white70 : const Color(0xFF0F172A)),
            tooltip: 'Server & Organization Settings',
            onPressed: _openSetupScreen,
          ),
        ],
      ),
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 460),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  // Header Logo & Acronym
                  Container(
                    width: 56,
                    height: 56,
                    decoration: BoxDecoration(
                      gradient: const LinearGradient(
                        colors: [Color(0xFF6366F1), Color(0xFF4338CA)],
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                      ),
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: const Icon(Icons.face_retouching_natural_rounded, color: Colors.white, size: 30),
                  ),
                  const SizedBox(height: 14),
                  Text(
                    branding?.institutionName ?? 'Curiosity HUB Attendance',
                    style: TextStyle(
                      color: isDark ? Colors.white : const Color(0xFF0F172A),
                      fontSize: 18,
                      fontWeight: FontWeight.w800,
                    ),
                    textAlign: TextAlign.center,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Biometric Face Sign In',
                    style: TextStyle(
                      color: isDark ? Colors.white60 : const Color(0xFF64748B),
                      fontSize: 13,
                    ),
                  ),
                  const SizedBox(height: 8),
                  InkWell(
                    onTap: _openSetupScreen,
                    borderRadius: BorderRadius.circular(20),
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                      decoration: BoxDecoration(
                        color: const Color(0xFF6366F1).withOpacity(0.12),
                        borderRadius: BorderRadius.circular(20),
                        border: Border.all(color: const Color(0xFF6366F1).withOpacity(0.35)),
                      ),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          const Icon(Icons.business_rounded, color: Color(0xFF818CF8), size: 14),
                          const SizedBox(width: 6),
                          Text(
                            'Org: ${context.watch<AuthProvider>().tenantSlug.toUpperCase()}',
                            style: const TextStyle(color: Color(0xFF818CF8), fontSize: 12, fontWeight: FontWeight.bold),
                          ),
                          const SizedBox(width: 4),
                          const Icon(Icons.swap_horiz_rounded, color: Color(0xFF818CF8), size: 16),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 20),

                  // Expandable On-Demand Camera Preview Container (Hidden until "Scan Face to Log In" is tapped)
                  if (_showFaceScanner) ...[
                    Container(
                      width: double.infinity,
                      height: 320,
                      decoration: BoxDecoration(
                        color: const Color(0xFF161B22),
                        borderRadius: BorderRadius.circular(20),
                        border: Border.all(
                          color: _isAuthenticating
                              ? const Color(0xFF6366F1)
                              : Colors.white.withOpacity(0.1),
                          width: 2,
                        ),
                        boxShadow: [
                          BoxShadow(
                            color: Colors.black.withOpacity(0.4),
                            blurRadius: 16,
                            offset: const Offset(0, 6),
                          ),
                        ],
                      ),
                      clipBehavior: Clip.antiAlias,
                      child: Stack(
                        alignment: Alignment.center,
                        children: [
                          if (_isCameraReady)
                            Positioned.fill(
                              child: FittedBox(
                                fit: BoxFit.cover,
                                child: SizedBox(
                                  width: 400,
                                  height: 533,
                                  child: _cameraService.buildPreview(),
                                ),
                              ),
                            )
                          else
                            Column(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: [
                                const CircularProgressIndicator(color: Color(0xFF6366F1)),
                                const SizedBox(height: 12),
                                Text(
                                  'Starting front camera...',
                                  style: TextStyle(color: Colors.white.withOpacity(0.6), fontSize: 12),
                                ),
                              ],
                            ),

                          IgnorePointer(
                            child: Container(
                              width: 190,
                              height: 240,
                              decoration: BoxDecoration(
                                borderRadius: BorderRadius.circular(95),
                                border: Border.all(
                                  color: _isAuthenticating
                                      ? const Color(0xFF10B981)
                                      : (_isCountingDown ? const Color(0xFF6366F1) : Colors.white.withOpacity(0.4)),
                                  width: 2.5,
                                ),
                              ),
                            ),
                          ),

                          if (_isCountingDown && !_isAuthenticating)
                            Positioned(
                              bottom: 14,
                              child: Container(
                                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 7),
                                decoration: BoxDecoration(
                                  color: Colors.black.withOpacity(0.78),
                                  borderRadius: BorderRadius.circular(20),
                                  border: Border.all(color: const Color(0xFF818CF8)),
                                ),
                                child: Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    const SizedBox(
                                      width: 12,
                                      height: 12,
                                      child: CircularProgressIndicator(color: Color(0xFF818CF8), strokeWidth: 2),
                                    ),
                                    const SizedBox(width: 8),
                                    Text(
                                      'Auto-capturing in $_countdownSeconds...',
                                      style: const TextStyle(color: Colors.white, fontSize: 11.5, fontWeight: FontWeight.bold),
                                    ),
                                  ],
                                ),
                              ),
                            ),

                          if (_isAuthenticating)
                            Container(
                              color: Colors.black.withOpacity(0.65),
                              child: const Column(
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  CircularProgressIndicator(color: Color(0xFF6366F1)),
                                  SizedBox(height: 12),
                                  Text(
                                    'Verifying biometric vectors...',
                                    style: TextStyle(
                                      color: Colors.white,
                                      fontSize: 13,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 14),
                  ],

                  // Error message banner if any
                  if (_errorMessage != null)
                    Container(
                      width: double.infinity,
                      margin: const EdgeInsets.only(bottom: 14),
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: const Color(0xFFEF4444).withOpacity(0.15),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: const Color(0xFFEF4444).withOpacity(0.4)),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.error_outline_rounded, color: Color(0xFFEF4444), size: 18),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              _errorMessage!,
                              style: const TextStyle(color: Color(0xFFFCA5A5), fontSize: 12),
                            ),
                          ),
                        ],
                      ),
                    ),

                  // Action Buttons
                  if (_showFaceScanner) ...[
                    Row(
                      children: [
                        Expanded(
                          child: SizedBox(
                            height: 48,
                            child: OutlinedButton.icon(
                              onPressed: _isAuthenticating ? null : _stopFaceScan,
                              icon: const Icon(Icons.close_rounded, size: 18),
                              label: const Text('Cancel', style: TextStyle(fontWeight: FontWeight.w600)),
                              style: OutlinedButton.styleFrom(
                                foregroundColor: isDark ? Colors.white70 : const Color(0xFF475569),
                                side: BorderSide(color: isDark ? Colors.white24 : const Color(0xFFCBD5E1)),
                                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          flex: 2,
                          child: SizedBox(
                            height: 48,
                            child: ElevatedButton.icon(
                              onPressed: (_isCameraReady && !_isAuthenticating) ? _handleFaceLogin : null,
                              icon: _isAuthenticating
                                  ? const SizedBox(
                                      width: 18,
                                      height: 18,
                                      child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                                    )
                                  : const Icon(Icons.face_retouching_natural_rounded, size: 20),
                              label: Text(
                                _isAuthenticating
                                    ? 'Verifying...'
                                    : (_isInitializingCamera ? 'Starting...' : 'Capture & Log In'),
                                style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
                              ),
                              style: ElevatedButton.styleFrom(
                                backgroundColor: const Color(0xFF6366F1),
                                foregroundColor: Colors.white,
                                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                                elevation: 4,
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ] else ...[
                    SizedBox(
                      width: double.infinity,
                      height: 48,
                      child: ElevatedButton.icon(
                        onPressed: _startFaceScan,
                        icon: const Icon(Icons.face_retouching_natural_rounded, size: 20),
                        label: const Text(
                          'Scan Face to Log In',
                          style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700),
                        ),
                        style: ElevatedButton.styleFrom(
                          backgroundColor: const Color(0xFF6366F1),
                          foregroundColor: Colors.white,
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          elevation: 4,
                        ),
                      ),
                    ),
                  ],
                  const SizedBox(height: 12),

                  // Password login fallback
                  Container(
                    width: double.infinity,
                    height: 44,
                    margin: const EdgeInsets.only(top: 4, bottom: 4),
                    child: OutlinedButton.icon(
                      onPressed: _showPasswordLoginDialog,
                      icon: Icon(
                        Icons.key_rounded,
                        size: 17,
                        color: isDark ? const Color(0xFF818CF8) : const Color(0xFF4F46E5),
                      ),
                      label: Text(
                        'Sign in with username/password',
                        style: TextStyle(
                          color: isDark ? const Color(0xFFC7D2FE) : const Color(0xFF3730A3),
                          fontSize: 13,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      style: OutlinedButton.styleFrom(
                        backgroundColor: isDark ? Colors.white.withOpacity(0.04) : Colors.black.withOpacity(0.03),
                        side: BorderSide(
                          color: isDark ? const Color(0xFF6366F1).withOpacity(0.4) : const Color(0xFF6366F1).withOpacity(0.4),
                          width: 1.2,
                        ),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                      ),
                    ),
                  ),

                  const SizedBox(height: 10),

                  // Employee Self-Registration (Only available when logged out)
                  Container(
                    width: double.infinity,
                    height: 44,
                    margin: const EdgeInsets.only(top: 4),
                    child: OutlinedButton.icon(
                      onPressed: _openRegistrationScreen,
                      icon: const Icon(Icons.person_add_alt_1_rounded, size: 18),
                      label: const Text(
                        'New Employee? Register Here',
                        style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
                      ),
                      style: OutlinedButton.styleFrom(
                        foregroundColor: const Color(0xFF818CF8),
                        side: BorderSide(color: const Color(0xFF6366F1).withOpacity(0.4)),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                      ),
                    ),
                  ),

                  const SizedBox(height: 10),
                  const PrivacyPolicyLink(),
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  );
}
}
