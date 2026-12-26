class UserSession {
  final int id;
  final int? studentId;
  final String username;
  final String name;
  final String role;
  final int tenantId;
  final String? tenantSlug;
  final String tenantName;
  final String? rollNumber;
  final String? department;
  final String? classSemester;
  final String? divisionName;
  final String saasEdition;
  final bool hasLeaveModule;
  final bool hasPayrollModule;
  final bool hasTaskManagement;
  final String token;

  UserSession({
    required this.id,
    this.studentId,
    required this.username,
    required this.name,
    required this.role,
    required this.tenantId,
    this.tenantSlug,
    required this.tenantName,
    this.rollNumber,
    this.department,
    this.classSemester,
    this.divisionName,
    this.saasEdition = 'BASIC',
    this.hasLeaveModule = true,
    this.hasPayrollModule = false,
    this.hasTaskManagement = false,
    required this.token,
  });

  factory UserSession.fromJson(Map<String, dynamic> json, String token) {
    final edition = (json['saas_edition'] ?? 'BASIC').toString().toUpperCase();
    return UserSession(
      id: json['id'] ?? 0,
      studentId: json['student_id'],
      username: json['username'] ?? '',
      name: json['name'] ?? json['full_name'] ?? 'User',
      role: (json['role'] ?? 'STUDENT').toString().toUpperCase(),
      tenantId: json['tenant_id'] ?? 1,
      tenantSlug: json['tenant_slug']?.toString(),
      tenantName: json['tenant_name'] ?? 'FaceAttendance Campus',
      rollNumber: json['roll_number'],
      department: json['department'],
      classSemester: json['class_semester'],
      divisionName: json['division_name'],
      saasEdition: edition,
      hasLeaveModule: json['has_leave_module'] ?? true,
      hasPayrollModule: json['has_payroll_module'] ?? (edition == 'SMART' || edition == 'PRO'),
      hasTaskManagement: json['has_task_management'] ?? (json['has_task_module'] ?? (edition == 'PRO')),
      token: token,
    );
  }

  UserSession copyWith({
    String? saasEdition,
    bool? hasLeaveModule,
    bool? hasPayrollModule,
    bool? hasTaskManagement,
  }) {
    return UserSession(
      id: id,
      studentId: studentId,
      username: username,
      name: name,
      role: role,
      tenantId: tenantId,
      tenantSlug: tenantSlug,
      tenantName: tenantName,
      rollNumber: rollNumber,
      department: department,
      classSemester: classSemester,
      divisionName: divisionName,
      saasEdition: saasEdition ?? this.saasEdition,
      hasLeaveModule: hasLeaveModule ?? this.hasLeaveModule,
      hasPayrollModule: hasPayrollModule ?? this.hasPayrollModule,
      hasTaskManagement: hasTaskManagement ?? this.hasTaskManagement,
      token: token,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'student_id': studentId,
      'username': username,
      'name': name,
      'role': role,
      'tenant_id': tenantId,
      'tenant_slug': tenantSlug,
      'tenant_name': tenantName,
      'roll_number': rollNumber,
      'department': department,
      'class_semester': classSemester,
      'division_name': divisionName,
      'saas_edition': saasEdition,
      'has_leave_module': hasLeaveModule,
      'has_payroll_module': hasPayrollModule,
      'has_task_management': hasTaskManagement,
      'token': token,
    };
  }
}
