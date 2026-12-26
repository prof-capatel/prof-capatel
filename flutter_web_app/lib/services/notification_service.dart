import 'dart:async';
import 'dart:convert';
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'api_service.dart';

class TaskNotificationEvent {
  final String type;
  final int? taskId;
  final int? tenantId;
  final String title;
  final String body;
  final bool openedByTap;

  TaskNotificationEvent({
    required this.type,
    this.taskId,
    this.tenantId,
    this.title = '',
    this.body = '',
    this.openedByTap = false,
  });

  factory TaskNotificationEvent.fromData(
    Map<String, dynamic> data, {
    String? title,
    String? body,
    bool openedByTap = false,
  }) {
    final rawTaskId = data['task_id']?.toString();
    final rawTenantId = data['tenant_id']?.toString();
    return TaskNotificationEvent(
      type: (data['type'] ?? 'task_assigned').toString(),
      taskId: rawTaskId != null ? int.tryParse(rawTaskId) : null,
      tenantId: rawTenantId != null ? int.tryParse(rawTenantId) : null,
      title: (title ?? data['title'] ?? '').toString(),
      body: (body ?? data['body'] ?? '').toString(),
      openedByTap: openedByTap,
    );
  }
}

@pragma('vm:entry-point')
Future<void> firebaseMessagingBackgroundHandler(RemoteMessage message) async {
  try {
    if (Firebase.apps.isEmpty) {
      await Firebase.initializeApp();
    }
  } catch (e) {
    debugPrint('FCM background init note: $e');
  }
  debugPrint('FCM background message received: ${message.messageId} data=${message.data}');
}

class NotificationService {
  NotificationService._internal();
  static final NotificationService instance = NotificationService._internal();

  static const String _taskChannelId = 'task_updates_channel';
  static const String _taskChannelName = 'Task Updates';
  static const String _taskChannelDesc = 'Push notifications for task assignments, edits, reassignments, and deletions.';

  final FlutterLocalNotificationsPlugin _localNotifications = FlutterLocalNotificationsPlugin();
  final StreamController<TaskNotificationEvent> _eventController =
      StreamController<TaskNotificationEvent>.broadcast();

  Stream<TaskNotificationEvent> get taskNotificationStream => _eventController.stream;

  bool _initialized = false;
  bool _firebaseAvailable = false;
  String? _currentAuthToken;
  String? _cachedFcmToken;
  TaskNotificationEvent? _pendingTapEvent;

  Future<void> init() async {
    if (_initialized || kIsWeb) {
      _initialized = true;
      return;
    }

    try {
      if (Firebase.apps.isEmpty) {
        await Firebase.initializeApp();
      }
      _firebaseAvailable = true;
    } catch (e) {
      debugPrint('Firebase not initialized (check google-services.json): $e');
      _firebaseAvailable = false;
      _initialized = true;
      return;
    }

    try {
      const androidInit = AndroidInitializationSettings('@mipmap/ic_launcher');
      const initSettings = InitializationSettings(android: androidInit);
      await _localNotifications.initialize(
        initSettings,
        onDidReceiveNotificationResponse: (NotificationResponse details) {
          if (details.payload != null && details.payload!.isNotEmpty) {
            try {
              final decoded = jsonDecode(details.payload!) as Map<String, dynamic>;
              _emitEvent(TaskNotificationEvent.fromData(decoded, openedByTap: true));
            } catch (e) {
              debugPrint('Error decoding local notification payload: $e');
            }
          }
        },
      );

      final androidPlugin = _localNotifications
          .resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>();
      if (androidPlugin != null) {
        await androidPlugin.createNotificationChannel(
          const AndroidNotificationChannel(
            _taskChannelId,
            _taskChannelName,
            description: _taskChannelDesc,
            importance: Importance.max,
          ),
        );
        // Request Android 13+ POST_NOTIFICATIONS runtime permission
        await androidPlugin.requestNotificationsPermission();
      }

      await FirebaseMessaging.instance.requestPermission(
        alert: true,
        badge: true,
        sound: true,
      );

      await FirebaseMessaging.instance.setForegroundNotificationPresentationOptions(
        alert: true,
        badge: true,
        sound: true,
      );

      _cachedFcmToken = await FirebaseMessaging.instance.getToken();
      debugPrint('FCM device token ready: ${_cachedFcmToken != null}');

      FirebaseMessaging.instance.onTokenRefresh.listen((newToken) async {
        _cachedFcmToken = newToken;
        if (_currentAuthToken != null && _currentAuthToken!.isNotEmpty) {
          await syncTokenWithBackend(_currentAuthToken!);
        }
      });

      // Foreground FCM arrival -> display system banner + notify live Tasks UI
      FirebaseMessaging.onMessage.listen((RemoteMessage message) async {
        final title = message.notification?.title ?? message.data['title']?.toString() ?? 'Task Update';
        final body = message.notification?.body ?? message.data['body']?.toString() ?? '';

        await _showForegroundNotification(
          id: message.hashCode,
          title: title,
          body: body,
          data: message.data,
        );

        _emitEvent(
          TaskNotificationEvent.fromData(
            message.data,
            title: title,
            body: body,
            openedByTap: false,
          ),
        );
      });

      // Background notification tap
      FirebaseMessaging.onMessageOpenedApp.listen((RemoteMessage message) {
        _emitEvent(
          TaskNotificationEvent.fromData(
            message.data,
            title: message.notification?.title,
            body: message.notification?.body,
            openedByTap: true,
          ),
        );
      });

      // Cold start / terminated notification tap
      final initialMsg = await FirebaseMessaging.instance.getInitialMessage();
      if (initialMsg != null) {
        _pendingTapEvent = TaskNotificationEvent.fromData(
          initialMsg.data,
          title: initialMsg.notification?.title,
          body: initialMsg.notification?.body,
          openedByTap: true,
        );
      }
    } catch (e) {
      debugPrint('NotificationService initialization error: $e');
    }

    _initialized = true;
  }

  Future<void> _showForegroundNotification({
    required int id,
    required String title,
    required String body,
    required Map<String, dynamic> data,
  }) async {
    try {
      const androidDetails = AndroidNotificationDetails(
        _taskChannelId,
        _taskChannelName,
        channelDescription: _taskChannelDesc,
        importance: Importance.max,
        priority: Priority.high,
        icon: '@mipmap/ic_launcher',
      );
      const details = NotificationDetails(android: androidDetails);
      await _localNotifications.show(
        id,
        title,
        body,
        details,
        payload: jsonEncode(data),
      );
    } catch (e) {
      debugPrint('Error displaying local notification: $e');
    }
  }

  void _emitEvent(TaskNotificationEvent event) {
    if (event.openedByTap) {
      _pendingTapEvent = event;
    }
    if (!_eventController.isClosed) {
      _eventController.add(event);
    }
  }

  TaskNotificationEvent? consumePendingTapEvent() {
    final evt = _pendingTapEvent;
    _pendingTapEvent = null;
    return evt;
  }

  Future<void> syncTokenWithBackend(String authToken) async {
    _currentAuthToken = authToken;
    if (kIsWeb || !_firebaseAvailable || authToken.isEmpty) return;

    try {
      _cachedFcmToken ??= await FirebaseMessaging.instance.getToken();
      if (_cachedFcmToken != null && _cachedFcmToken!.isNotEmpty) {
        await ApiService.registerDeviceToken(
          token: authToken,
          fcmToken: _cachedFcmToken!,
          platform: 'android',
        );
        debugPrint('FCM token synced with backend.');
      }
    } catch (e) {
      debugPrint('Failed to sync FCM token with backend: $e');
    }
  }

  Future<void> unregisterTokenFromBackend(String? authToken) async {
    final tok = authToken ?? _currentAuthToken;
    _currentAuthToken = null;
    if (kIsWeb || tok == null || tok.isEmpty) return;

    try {
      await ApiService.unregisterDeviceToken(
        token: tok,
        fcmToken: _cachedFcmToken,
      );
      debugPrint('FCM token unregistered from backend.');
    } catch (e) {
      debugPrint('Failed to unregister FCM token: $e');
    }
  }
}
