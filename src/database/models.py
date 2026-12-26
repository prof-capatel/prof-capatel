import json
from datetime import datetime
from typing import List, Optional, Dict, Any
import numpy as np
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    Date,
    Boolean,
    ForeignKey,
    Text,
    UniqueConstraint,
    Index,
)
from sqlalchemy.orm import declarative_base, relationship
from src.utils.timezone import get_ist_now

Base = declarative_base()


class User(Base):
    """
    User entity for Multi-Tier Role-Based Access Control (RBAC).
    Roles:
    - SUPER_ADMIN: Global control plane access across all SaaS tenants.
    - TENANT_ADMIN: Institutional Dean, Principal, or Campus Admin.
    - TEACHER: Faculty member assigned to specific classes & divisions.
    - STUDENT: Student with access to personal records and attendance turnout.
    """
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True, index=True)
    username = Column(String(50), nullable=False, index=True)
    email = Column(String(100), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False, default="STUDENT")  # SUPER_ADMIN, TENANT_ADMIN, TEACHER, STUDENT
    full_name = Column(String(100), nullable=False)
    phone_number = Column(String(30), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=get_ist_now)
    last_login_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("ix_user_tenant_role", "tenant_id", "role"),
        Index("ix_user_tenant_username", "tenant_id", "username"),
    )

    # Relationships
    tenant = relationship("Tenant", back_populates="users")
    teacher_assignments = relationship("TeacherClassAssignment", back_populates="teacher", cascade="all, delete-orphan")
    student_profile = relationship("Student", back_populates="user", uselist=False, foreign_keys="[Student.user_id]")

    def to_dict(self):
        d = {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "tenant_slug": self.tenant.slug if self.tenant else None,
            "tenant_name": self.tenant.name if self.tenant else "Global Platform",
            "username": self.username,
            "email": self.email,
            "role": self.role,
            "full_name": self.full_name,
            "name": self.full_name,
            "phone_number": self.phone_number,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
            "saas_edition": self.tenant.saas_edition if self.tenant else "PRO",
            "has_leave_module": self.tenant.has_leave_module if self.tenant else True,
            "has_payroll_module": self.tenant.has_payroll_module if self.tenant else True,
            "has_task_management": self.tenant.has_task_module if self.tenant else False,
        }
        if self.student_profile:
            d["student_id"] = self.student_profile.id
            d["roll_number"] = self.student_profile.roll_number
            d["department"] = self.student_profile.department_rel.name if self.student_profile.department_rel else (self.student_profile.department or "")
            d["class_semester"] = self.student_profile.class_obj.name if self.student_profile.class_obj else (self.student_profile.class_semester or "")
            d["division_name"] = self.student_profile.division_obj.name if self.student_profile.division_obj else "N/A"
        return d


class Tenant(Base):
    """
    Multi-tenant Organization / Institute entity for SaaS isolation.
    """
    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True, autoincrement=True)
    slug = Column(String(50), unique=True, nullable=False, index=True)  # e.g. 'default', 'mit', 'oxford'
    name = Column(String(150), nullable=False)                          # e.g. 'FaceAttendance Campus'
    contact_email = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    
    # SaaS Subscription & Quotas
    tenant_type = Column(String(30), default="educational", nullable=False)     # educational, corporate
    subscription_plan = Column(String(30), default="STANDARD", nullable=False)   # FREE, STANDARD, ENTERPRISE
    subscription_status = Column(String(30), default="ACTIVE", nullable=False)   # ACTIVE, SUSPENDED, EXPIRED, DELETED
    max_face_encodings = Column(Integer, default=500, nullable=False)
    max_nodes = Column(Integer, default=10, nullable=False)
    subscription_expires_at = Column(DateTime, nullable=True)
    financial_year_start_month = Column(Integer, default=4, nullable=False) # 4 = April (Indian Standard FY), 1 = January, 7 = July
    is_deleted = Column(Boolean, default=False, nullable=False, index=True)
    deleted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=get_ist_now)

    # Tokenized Corporate & Direct Access Links
    uuid = Column(String(36), unique=True, nullable=True, index=True)
    admin_token = Column(String(64), unique=True, nullable=True, index=True)
    onboarding_token = Column(String(64), unique=True, nullable=True, index=True)
    attendance_slug = Column(String(64), unique=True, nullable=True, index=True)

    # Relationships
    users = relationship("User", back_populates="tenant", cascade="all, delete-orphan")
    students = relationship("Student", back_populates="tenant", cascade="all, delete-orphan")
    attendance_records = relationship("AttendanceRecord", back_populates="tenant", cascade="all, delete-orphan")
    node_devices = relationship("NodeDevice", back_populates="tenant", cascade="all, delete-orphan")
    face_encodings = relationship("FaceEncoding", back_populates="tenant", cascade="all, delete-orphan")
    branding = relationship("SystemBranding", back_populates="tenant", uselist=False, cascade="all, delete-orphan")
    departments = relationship("Department", back_populates="tenant", cascade="all, delete-orphan")
    academic_years = relationship("AcademicYear", back_populates="tenant", cascade="all, delete-orphan")
    classes = relationship("ClassModel", back_populates="tenant", cascade="all, delete-orphan")
    divisions = relationship("Division", back_populates="tenant", cascade="all, delete-orphan")
    teacher_assignments = relationship("TeacherClassAssignment", back_populates="tenant", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="tenant", cascade="all, delete-orphan")
    batch_uploads = relationship("StudentBatchUpload", back_populates="tenant", cascade="all, delete-orphan")
    leave_types = relationship("LeaveType", back_populates="tenant", cascade="all, delete-orphan")
    leave_balances = relationship("LeaveBalance", back_populates="tenant", cascade="all, delete-orphan")
    leave_requests = relationship("LeaveRequest", back_populates="tenant", cascade="all, delete-orphan")
    work_shifts = relationship("WorkShift", back_populates="tenant", cascade="all, delete-orphan")
    company_locations = relationship("CompanyLocation", back_populates="tenant", cascade="all, delete-orphan")
    designations = relationship("DesignationMaster", back_populates="tenant", cascade="all, delete-orphan")
    salary_components = relationship("SalaryComponent", back_populates="tenant", cascade="all, delete-orphan")
    salary_templates = relationship("SalaryTemplate", back_populates="tenant", cascade="all, delete-orphan")
    employee_salary_structures = relationship("EmployeeSalaryStructure", back_populates="tenant", cascade="all, delete-orphan")
    salary_revision_histories = relationship("SalaryRevisionHistory", back_populates="tenant", cascade="all, delete-orphan")
    payroll_batches = relationship("PayrollBatch", back_populates="tenant", cascade="all, delete-orphan")
    payroll_payslips = relationship("PayrollPayslip", back_populates="tenant", cascade="all, delete-orphan")
    geofence_breaches = relationship("EmployeeGeofenceBreach", back_populates="tenant", cascade="all, delete-orphan")
    clients = relationship("Client", back_populates="tenant", cascade="all, delete-orphan")
    tasks = relationship("Task", back_populates="tenant", cascade="all, delete-orphan")
    task_activity_logs = relationship("TaskActivityLog", back_populates="tenant", cascade="all, delete-orphan")
    device_tokens = relationship("EmployeeDeviceToken", back_populates="tenant", cascade="all, delete-orphan")

    @property
    def saas_edition(self) -> str:
        """Returns normalized SaaS edition tier: 'BASIC', 'SMART', or 'PRO'."""
        plan = (self.subscription_plan or "PRO").strip().upper()
        if plan in ["BASIC", "FREE"]:
            return "BASIC"
        elif plan == "SMART":
            return "SMART"
        else:
            return "PRO"  # PRO, STANDARD, ENTERPRISE default to PRO

    @property
    def has_leave_module(self) -> bool:
        """Determines if the tenant edition includes Leave Management (Basic, Smart, and Pro)."""
        return self.saas_edition in ["BASIC", "SMART", "PRO"]

    @property
    def has_payroll_module(self) -> bool:
        """Determines if the tenant edition includes Indian Statutory Payroll & CTC (Smart and Pro)."""
        return self.saas_edition in ["SMART", "PRO"]

    @property
    def max_employees_limit(self):
        """Maximum active employees allowed by SaaS edition (None = unlimited)."""
        return {"BASIC": 30, "SMART": 200}.get(self.saas_edition, None)

    @property
    def max_locations_limit(self):
        """Maximum active office/branch locations allowed by SaaS edition (None = unlimited)."""
        return {"BASIC": 1, "SMART": 5}.get(self.saas_edition, None)

    @property
    def has_task_module(self) -> bool:
        """Determines if Client & Task Management is enabled (Corporate Pro edition only)."""
        t_type = (self.tenant_type or "educational").strip().lower()
        return t_type in ("corporate", "company", "enterprise") and self.saas_edition == "PRO"

    @property
    def has_task_management(self) -> bool:
        """Canonical alias for Pro-gated Client & Task Management feature check."""
        return self.has_task_module

    def to_dict(self):
        t_uuid = self.uuid or self.slug
        admin_login_path = f"/auth/token-login/{t_uuid}/{self.admin_token}" if (t_uuid and self.admin_token) else None
        onboarding_path = f"/onboard/{t_uuid}/{self.onboarding_token}" if (t_uuid and self.onboarding_token) else None
        checkin_path = f"/check-in/{t_uuid}/{self.attendance_slug}" if (t_uuid and self.attendance_slug) else f"/self-attendance/{self.slug}"

        return {
            "id": self.id,
            "uuid": self.uuid,
            "slug": self.slug,
            "name": self.name,
            "tenant_type": self.tenant_type or "educational",
            "contact_email": self.contact_email,
            "is_active": self.is_active,
            "is_deleted": bool(self.is_deleted),
            "deleted_at": self.deleted_at.strftime("%Y-%m-%d %H:%M:%S") if self.deleted_at else None,
            "subscription_plan": self.subscription_plan or "PRO",
            "saas_edition": self.saas_edition,
            "has_leave_module": self.has_leave_module,
            "has_payroll_module": self.has_payroll_module,
            "has_task_module": self.has_task_module,
            "has_task_management": self.has_task_module,
            "max_employees_limit": self.max_employees_limit,
            "max_locations_limit": self.max_locations_limit,
            "financial_year_start_month": self.financial_year_start_month or 4,
            "subscription_status": self.subscription_status or "ACTIVE",
            "max_face_encodings": self.max_face_encodings or 500,
            "max_nodes": self.max_nodes or 10,
            "subscription_expires_at": self.subscription_expires_at.strftime("%Y-%m-%d") if self.subscription_expires_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "admin_token": self.admin_token,
            "onboarding_token": self.onboarding_token,
            "attendance_slug": self.attendance_slug,
            "portal_url": f"/portal/{self.slug}",
            "tenant_login_url": f"/portal/{self.slug}",
            "tokenized_portal_url": f"/portal/{t_uuid}/{self.admin_token}" if (t_uuid and self.admin_token) else f"/portal/{self.slug}",
            "admin_login_url": admin_login_path,
            "onboarding_url": onboarding_path,
            "checkin_url": checkin_path,
            "enrolled_faces_count": len(self.face_encodings) if self.face_encodings else 0,
            "active_nodes_count": len(self.node_devices) if self.node_devices else 0,
            "students_count": len(self.students) if self.students else 0,
        }


class Department(Base):
    """
    Institutional Department entity per tenant (e.g. 'Computer Science', 'Information Technology').
    """
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    name = Column(String(100), nullable=False)
    code = Column(String(30), nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_tenant_department_name"),
    )

    tenant = relationship("Tenant", back_populates="departments")
    classes = relationship("ClassModel", back_populates="department_rel")
    students = relationship("Student", back_populates="department_rel")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "name": self.name,
            "code": self.code or self.name[:6].upper(),
            "description": self.description or "",
            "classes_count": len(self.classes) if self.classes else 0,
            "students_count": len(self.students) if self.students else 0,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AcademicYear(Base):
    """
    Academic Year entity per tenant (e.g. '2025-2026', '2026-2027').
    """
    __tablename__ = "academic_years"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    name = Column(String(50), nullable=False)  # e.g. "2026-2027"
    is_current = Column(Boolean, default=True, nullable=False)
    start_date = Column(String(30), nullable=True)
    end_date = Column(String(30), nullable=True)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_tenant_academic_year"),
    )

    tenant = relationship("Tenant", back_populates="academic_years")
    students = relationship("Student", back_populates="academic_year")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "name": self.name,
            "is_current": self.is_current,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ClassModel(Base):
    """
    Institutional Class / Course / Semester entity (e.g. 'FY Computer Science', 'SY IT').
    """
    __tablename__ = "classes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True)
    department = Column(String(100), default="Computer Science", nullable=False)
    name = Column(String(100), nullable=False)  # e.g. "FY Computer Science"
    code = Column(String(30), nullable=True)   # e.g. "FY-CS"
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_tenant_class_name"),
    )

    tenant = relationship("Tenant", back_populates="classes")
    department_rel = relationship("Department", back_populates="classes")
    divisions = relationship("Division", back_populates="class_obj", cascade="all, delete-orphan")
    students = relationship("Student", back_populates="class_obj", foreign_keys="[Student.class_id]")
    teacher_assignments = relationship("TeacherClassAssignment", back_populates="class_obj", cascade="all, delete-orphan")

    def to_dict(self):
        dept_name = self.department_rel.name if self.department_rel else (self.department or "Computer Science")
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "department_id": self.department_id,
            "department": dept_name,
            "department_code": self.department_rel.code if self.department_rel else "",
            "name": self.name,
            "code": self.code or self.name,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "divisions": [d.to_dict() for d in (self.divisions or [])],
            "students_count": len(self.students) if self.students else 0,
        }


class Division(Base):
    """
    Class Section / Division entity (e.g. 'Division A', 'Division B', 'Batch 1').
    """
    __tablename__ = "divisions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(50), nullable=False)  # e.g. "Division A"
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        UniqueConstraint("tenant_id", "class_id", "name", name="uq_tenant_class_division"),
    )

    tenant = relationship("Tenant", back_populates="divisions")
    class_obj = relationship("ClassModel", back_populates="divisions")
    students = relationship("Student", back_populates="division_obj", foreign_keys="[Student.division_id]")
    teacher_assignments = relationship("TeacherClassAssignment", back_populates="division_obj", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "class_id": self.class_id,
            "class_name": self.class_obj.name if self.class_obj else "Unknown Class",
            "name": self.name,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "students_count": len(self.students) if self.students else 0,
        }


class TeacherClassAssignment(Base):
    """
    Mapping between Faculty (User with role TEACHER) and assigned Classes / Divisions.
    """
    __tablename__ = "teacher_class_assignments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    teacher_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="CASCADE"), nullable=False, index=True)
    division_id = Column(Integer, ForeignKey("divisions.id", ondelete="CASCADE"), nullable=True, index=True)
    academic_year_id = Column(Integer, ForeignKey("academic_years.id", ondelete="CASCADE"), nullable=True, index=True)
    subject = Column(String(100), default="General", nullable=False)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        Index("ix_teacher_assign_tenant_user", "tenant_id", "teacher_id"),
    )

    tenant = relationship("Tenant", back_populates="teacher_assignments")
    teacher = relationship("User", back_populates="teacher_assignments")
    class_obj = relationship("ClassModel", back_populates="teacher_assignments")
    division_obj = relationship("Division", back_populates="teacher_assignments")
    academic_year = relationship("AcademicYear")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "teacher_id": self.teacher_id,
            "teacher_name": self.teacher.full_name if self.teacher else "Unknown Teacher",
            "teacher_username": self.teacher.username if self.teacher else "N/A",
            "class_id": self.class_id,
            "class_name": self.class_obj.name if self.class_obj else "Unknown Class",
            "division_id": self.division_id,
            "division_name": self.division_obj.name if self.division_obj else "All Divisions",
            "academic_year_id": self.academic_year_id,
            "academic_year_name": self.academic_year.name if self.academic_year else "Current",
            "subject": self.subject,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class StudentBatchUpload(Base):
    """
    Tracks bulk Excel spreadsheet upload sessions with validation statistics and soft-delete/rollback support.
    """
    __tablename__ = "student_batch_uploads"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    uploaded_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    total_rows = Column(Integer, default=0)
    valid_rows = Column(Integer, default=0)
    imported_count = Column(Integer, default=0)
    is_active = Column(Boolean, default=True, nullable=False)  # False when batch is rolled back / soft-deleted
    created_at = Column(DateTime, default=get_ist_now)

    # Relationships
    tenant = relationship("Tenant", back_populates="batch_uploads")
    uploaded_by = relationship("User", foreign_keys=[uploaded_by_user_id])
    students = relationship("Student", back_populates="batch_upload", foreign_keys="Student.batch_upload_id")

    def to_dict(self):
        active_student_count = sum(1 for s in (self.students or []) if s.is_active)
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "filename": self.filename,
            "uploaded_by_user_id": self.uploaded_by_user_id,
            "uploader_name": self.uploaded_by.full_name if self.uploaded_by else "Admin",
            "total_rows": self.total_rows,
            "valid_rows": self.valid_rows,
            "imported_count": self.imported_count,
            "active_student_count": active_student_count,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    roll_number = Column(String(50), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    gender = Column(String(20), nullable=True, default="Other")  # Male, Female, Other
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True)
    department = Column(String(100), default="Computer Science")
    email = Column(String(100), nullable=True)
    phone_number = Column(String(50), nullable=True)
    user_role = Column(String(30), default="student", nullable=False)  # student, teacher, admin_staff, other
    class_semester = Column(String(50), nullable=True, default="General")
    
    # Enhanced Academic Structure Links
    class_id = Column(Integer, ForeignKey("classes.id", ondelete="SET NULL"), nullable=True, index=True)
    division_id = Column(Integer, ForeignKey("divisions.id", ondelete="SET NULL"), nullable=True, index=True)
    academic_year_id = Column(Integer, ForeignKey("academic_years.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    batch_upload_id = Column(Integer, ForeignKey("student_batch_uploads.id", ondelete="SET NULL"), nullable=True, index=True)
    shift_id = Column(Integer, ForeignKey("work_shifts.id", ondelete="SET NULL"), nullable=True, index=True)
    location_id = Column(Integer, ForeignKey("company_locations.id", ondelete="SET NULL"), nullable=True, index=True)
    designation_id = Column(Integer, ForeignKey("designations.id", ondelete="SET NULL"), nullable=True, index=True)
    designation = Column(String(100), nullable=True)

    # Statutory & Banking Details
    pan_number = Column(String(30), nullable=True)
    uan_number = Column(String(30), nullable=True)
    esic_number = Column(String(30), nullable=True)
    bank_name = Column(String(100), nullable=True)
    bank_account_number = Column(String(50), nullable=True)
    bank_ifsc_code = Column(String(30), nullable=True)

    # Progression & Transfer Tracking History
    previous_department_id = Column(Integer, nullable=True)
    previous_class_id = Column(Integer, nullable=True)
    previous_division_id = Column(Integer, nullable=True)
    previous_academic_year_id = Column(Integer, nullable=True)
    last_promoted_at = Column(DateTime, nullable=True)
    last_transferred_at = Column(DateTime, nullable=True)

    # Corporate Compensation Attributes
    hourly_rate = Column(Float, nullable=True)
    daily_rate = Column(Float, nullable=True)
    monthly_base_salary = Column(Float, nullable=True)
    date_of_joining = Column(Date, nullable=True)

    # Offboarding / Relieving Status & Audit
    employment_status = Column(String(30), default="ACTIVE", nullable=False)  # ACTIVE, RELIEVED, TERMINATED, RESIGNED
    relieved_at = Column(DateTime, nullable=True)
    relieving_reason = Column(Text, nullable=True)
    relieved_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    created_at = Column(DateTime, default=get_ist_now)
    is_active = Column(Boolean, default=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "roll_number", name="uq_tenant_student_roll"),
        Index("ix_student_tenant_active", "tenant_id", "is_active"),
        Index("ix_student_tenant_status", "tenant_id", "employment_status"),
        Index("ix_student_class_div", "tenant_id", "class_id", "division_id"),
        Index("ix_student_batch", "tenant_id", "batch_upload_id"),
    )

    # Relationships
    tenant = relationship("Tenant", back_populates="students")
    department_rel = relationship("Department", back_populates="students", foreign_keys=[department_id])
    encodings = relationship("FaceEncoding", back_populates="student", cascade="all, delete-orphan")
    attendance_records = relationship("AttendanceRecord", back_populates="student", cascade="all, delete-orphan")
    class_obj = relationship("ClassModel", back_populates="students", foreign_keys=[class_id])
    division_obj = relationship("Division", back_populates="students", foreign_keys=[division_id])
    academic_year = relationship("AcademicYear", back_populates="students", foreign_keys=[academic_year_id])
    user = relationship("User", back_populates="student_profile", foreign_keys=[user_id])
    batch_upload = relationship("StudentBatchUpload", back_populates="students", foreign_keys=[batch_upload_id])
    relieved_by_user = relationship("User", foreign_keys=[relieved_by_user_id])
    leave_balances = relationship("LeaveBalance", back_populates="student", cascade="all, delete-orphan")
    leave_requests = relationship("LeaveRequest", back_populates="student", cascade="all, delete-orphan")
    shift = relationship("WorkShift", back_populates="students", foreign_keys=[shift_id])
    location = relationship("CompanyLocation", back_populates="students", foreign_keys=[location_id])
    designation_rel = relationship("DesignationMaster", back_populates="students", foreign_keys=[designation_id])
    salary_structures = relationship("EmployeeSalaryStructure", back_populates="student", cascade="all, delete-orphan")
    salary_revisions = relationship("SalaryRevisionHistory", back_populates="student", cascade="all, delete-orphan")
    payslips = relationship("PayrollPayslip", back_populates="student", cascade="all, delete-orphan")
    geofence_breaches = relationship("EmployeeGeofenceBreach", back_populates="student", cascade="all, delete-orphan")
    assigned_tasks = relationship("Task", back_populates="assignee", foreign_keys="[Task.assigned_to_emp_id]", cascade="all, delete-orphan")
    device_tokens = relationship("EmployeeDeviceToken", back_populates="student", cascade="all, delete-orphan")

    def to_dict(self):
        photos_list = []
        for enc in (self.encodings or []):
            if enc.photo_path:
                clean_path = enc.photo_path.replace("\\", "/").lstrip("/")
                if not clean_path.startswith("faces/"):
                    clean_path = f"faces/{clean_path}"
                url = f"/data/{clean_path}"
            else:
                url = None
            photos_list.append({
                "id": enc.id,
                "angle": enc.sample_angle,
                "url": url,
                "created_at": enc.created_at.isoformat() if enc.created_at else None,
            })

        dept_display = self.department_rel.name if self.department_rel else (self.department or "Computer Science")
        class_display = self.class_obj.name if self.class_obj else (self.class_semester or "General")
        division_display = self.division_obj.name if self.division_obj else "N/A"
        year_display = self.academic_year.name if self.academic_year else "Current"

        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "roll_number": self.roll_number,
            "name": self.name,
            "gender": self.gender or "Other",
            "department_id": self.department_id,
            "department": dept_display,
            "department_code": self.department_rel.code if self.department_rel else "",
            "email": self.email,
            "phone_number": self.phone_number,
            "user_role": self.user_role or "student",
            "role": self.user_role or "student",
            "class_semester": class_display,
            "class_id": self.class_id,
            "class_name": class_display,
            "division_id": self.division_id,
            "division_name": division_display,
            "academic_year_id": self.academic_year_id,
            "academic_year_name": year_display,
            "batch_upload_id": self.batch_upload_id,
            "previous_department_id": self.previous_department_id,
            "previous_class_id": self.previous_class_id,
            "previous_division_id": self.previous_division_id,
            "previous_academic_year_id": self.previous_academic_year_id,
            "last_promoted_at": self.last_promoted_at.isoformat() if self.last_promoted_at else None,
            "last_transferred_at": self.last_transferred_at.isoformat() if self.last_transferred_at else None,
            "hourly_rate": self.hourly_rate,
            "daily_rate": self.daily_rate,
            "monthly_base_salary": self.monthly_base_salary,
            "location_id": self.location_id,
            "location_name": self.location.name if self.location else None,
            "designation_id": self.designation_id,
            "designation": self.designation or (self.designation_rel.title if self.designation_rel else "Staff"),
            "pan_number": self.pan_number or "",
            "uan_number": self.uan_number or "",
            "esic_number": self.esic_number or "",
            "bank_name": self.bank_name or "",
            "bank_account_number": self.bank_account_number or "",
            "bank_ifsc_code": self.bank_ifsc_code or "",
            "shift_id": self.shift_id,
            "shift_name": self.shift.name if self.shift else None,
            "shift_code": self.shift.code if self.shift else None,
            "shift_start_time": self.shift.start_time if self.shift else None,
            "shift_end_time": self.shift.end_time if self.shift else None,
            "shift_display": f"{self.shift.name} ({self.shift.start_time} - {self.shift.end_time})" if self.shift else "Default Shift",
            "date_of_joining": self.date_of_joining.strftime("%Y-%m-%d") if self.date_of_joining else None,
            "employment_status": self.employment_status or ("ACTIVE" if self.is_active else "RELIEVED"),
            "relieved_at": self.relieved_at.strftime("%Y-%m-%d %H:%M:%S") if self.relieved_at else None,
            "relieving_reason": self.relieving_reason or "",
            "relieved_by_user_id": self.relieved_by_user_id,
            "relieved_by_name": self.relieved_by_user.full_name if self.relieved_by_user else None,
            "salary_template_id": (
                next((s.template_id for s in (self.salary_structures or []) if s.is_current and s.template_id), None)
                or (self.designation_rel.salary_template_id if self.designation_rel else None)
            ),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "is_active": self.is_active,
            "samples_count": len(self.encodings) if self.encodings else 0,
            "photos": photos_list,
            "saas_edition": self.tenant.saas_edition if self.tenant else "PRO",
            "has_leave_module": self.tenant.has_leave_module if self.tenant else True,
            "has_payroll_module": self.tenant.has_payroll_module if self.tenant else True,
            "has_task_management": self.tenant.has_task_module if self.tenant else False,
        }


class FaceEncoding(Base):
    __tablename__ = "face_encodings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    sample_angle = Column(String(20), default="frontal")  # frontal, left, right, etc.
    vector_json = Column(Text, nullable=False)            # 128 float values as JSON list
    photo_path = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        Index("ix_face_enc_tenant_student", "tenant_id", "student_id"),
    )

    tenant = relationship("Tenant", back_populates="face_encodings")
    student = relationship("Student", back_populates="encodings")

    def get_numpy_vector(self) -> np.ndarray:
        """Parses stored JSON back into 128-d float64 numpy array."""
        return np.array(json.loads(self.vector_json), dtype=np.float64)

    @classmethod
    def from_numpy(cls, student_id: int, vector: np.ndarray, sample_angle: str = "frontal", photo_path: str = None, tenant_id: int = 1):
        """Creates FaceEncoding instance from numpy array."""
        return cls(
            tenant_id=tenant_id,
            student_id=student_id,
            sample_angle=sample_angle,
            vector_json=json.dumps(vector.tolist()),
            photo_path=photo_path,
        )


class AttendanceRecord(Base):
    __tablename__ = "attendance_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=True, index=True)
    node_id = Column(String(50), nullable=False, default="NODE-CLASSROOM-101", index=True)
    timestamp = Column(DateTime, default=get_ist_now, index=True)
    confidence_distance = Column(Float, nullable=False)
    status = Column(String(20), default="PRESENT")  # PRESENT, UNKNOWN
    snapshot_path = Column(String(255), nullable=True)
    is_manual_override = Column(Boolean, default=False, nullable=False)
    override_reason = Column(String(255), nullable=True)
    override_by = Column(String(100), nullable=True)
    geo_latitude = Column(Float, nullable=True)
    geo_longitude = Column(Float, nullable=True)
    geo_distance_meters = Column(Float, nullable=True)
    is_self_attendance = Column(Boolean, default=False, nullable=False)

    # Corporate Check-In / Check-Out and Shift Tracking
    punch_type = Column(String(20), default="CHECK_IN", nullable=False)  # CHECK_IN, CHECK_OUT, ATTENDANCE
    check_in_time = Column(DateTime, nullable=True)
    check_out_time = Column(DateTime, nullable=True)
    work_duration_minutes = Column(Integer, nullable=True)
    shift_status = Column(String(30), default="ON_TIME", nullable=False)  # ON_TIME, LATE_CHECKIN, EARLY_DEPARTURE, MISSED_CHECKOUT, COMPLETED, PRESENT

    # Soft Delete Audit Tracking
    is_deleted = Column(Boolean, default=False, nullable=False, index=True)
    deleted_at = Column(DateTime, nullable=True)
    deleted_by = Column(String(100), nullable=True)

    __table_args__ = (
        Index("ix_attendance_tenant_ts", "tenant_id", "timestamp"),
        Index("ix_attendance_tenant_node", "tenant_id", "node_id"),
        Index("ix_attendance_student_date", "tenant_id", "student_id", "timestamp"),
        Index("ix_attendance_tenant_deleted", "tenant_id", "is_deleted"),
    )

    tenant = relationship("Tenant", back_populates="attendance_records")
    student = relationship("Student", back_populates="attendance_records")

    @property
    def work_duration_formatted(self) -> str:
        if self.work_duration_minutes is not None:
            hrs = int(self.work_duration_minutes // 60)
            mins = int(self.work_duration_minutes % 60)
            return f"{hrs}h {mins:02d}m" if hrs > 0 else f"{mins}m"
        elif self.check_in_time and self.check_out_time:
            secs = int((self.check_out_time - self.check_in_time).total_seconds())
            if secs >= 0:
                mins = secs // 60
                hrs = mins // 60
                rem_mins = mins % 60
                return f"{hrs}h {rem_mins:02d}m" if hrs > 0 else f"{mins}m"
        return "--"

    def to_dict(self):
        class_name = self.student.class_obj.name if (self.student and self.student.class_obj) else (self.student.class_semester if self.student else "General")
        div_name = self.student.division_obj.name if (self.student and self.student.division_obj) else "N/A"
        
        c_in = self.check_in_time or self.timestamp
        c_in_str = c_in.strftime("%Y-%m-%d %H:%M:%S") if c_in else None
        c_in_short = c_in.strftime("%I:%M %p") if c_in else "N/A"
        
        c_out_str = self.check_out_time.strftime("%Y-%m-%d %H:%M:%S") if self.check_out_time else None
        c_out_short = self.check_out_time.strftime("%I:%M %p") if self.check_out_time else "--"
        duration_formatted = self.work_duration_formatted

        desig_title = self.student.designation if self.student else None
        if not desig_title and self.student and self.student.designation_rel:
            desig_title = self.student.designation_rel.title

        s_name = self.student.name if self.student else (self.override_by if self.is_manual_override else "Unknown Member")
        s_roll = self.student.roll_number if self.student else "N/A"
        s_email = self.student.email if self.student else ""
        s_dept = self.student.department if self.student else "N/A"
        s_role = self.student.user_role if self.student else "student"
        
        c_in_formatted = f"{c_in_str} IST" if c_in_str else "--"
        c_out_formatted = f"{c_out_str} IST" if c_out_str else "--"
        ts_formatted = f"{self.timestamp.strftime('%Y-%m-%d %H:%M:%S')} IST" if self.timestamp else "N/A"

        student_dict = None
        if self.student:
            student_dict = {
                "id": self.student.id,
                "name": s_name,
                "roll_number": s_roll,
                "email": s_email,
                "department": s_dept,
                "designation": desig_title or "Staff",
                "user_role": s_role,
            }

        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "student_id": self.student_id,
            "student_name": s_name,
            "name": s_name,
            "email": s_email,
            "student_email": s_email,
            "student": student_dict,
            "roll_number": s_roll,
            "department": s_dept,
            "user_role": s_role,
            "designation_id": self.student.designation_id if self.student else None,
            "designation": desig_title or "Staff",
            "class_semester": class_name,
            "division_name": div_name,
            "node_id": self.node_id,
            "timestamp": self.timestamp.strftime("%Y-%m-%d %H:%M:%S") if self.timestamp else None,
            "timestamp_formatted": ts_formatted,
            "confidence_distance": round(self.confidence_distance, 4) if self.confidence_distance is not None else 0.0,
            "match_confidence_pct": round(max(0.0, (1.0 - (self.confidence_distance / 0.6))) * 100, 1) if self.confidence_distance is not None else 0.0,
            "status": self.status,
            "snapshot_path": self.snapshot_path,
            "is_manual_override": bool(self.is_manual_override),
            "override_reason": self.override_reason,
            "override_by": self.override_by,
            "geo_latitude": self.geo_latitude,
            "geo_longitude": self.geo_longitude,
            "geo_distance_meters": round(self.geo_distance_meters, 1) if self.geo_distance_meters is not None else None,
            "is_self_attendance": bool(self.is_self_attendance),
            "punch_type": self.punch_type or "CHECK_IN",
            "check_in_time": c_in_str,
            "check_in_short": c_in_short,
            "check_in_formatted": c_in_formatted,
            "check_out_time": c_out_str,
            "check_out_short": c_out_short,
            "check_out_formatted": c_out_formatted,
            "work_duration_minutes": self.work_duration_minutes,
            "work_duration_formatted": duration_formatted,
            "shift_status": self.shift_status or "ON_TIME",
            "is_deleted": bool(self.is_deleted),
            "deleted_at": self.deleted_at.strftime("%Y-%m-%d %H:%M:%S") if self.deleted_at else None,
            "deleted_by": self.deleted_by,
        }


class NodeDevice(Base):
    __tablename__ = "node_devices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, index=True)
    node_id = Column(String(50), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    location = Column(String(100), default="Classroom")
    last_heartbeat = Column(DateTime, default=get_ist_now)
    is_online = Column(Boolean, default=True)
    fps = Column(Float, default=2.0)
    total_detections = Column(Integer, default=0)

    __table_args__ = (
        UniqueConstraint("tenant_id", "node_id", name="uq_tenant_node_id"),
    )

    tenant = relationship("Tenant", back_populates="node_devices")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "node_id": self.node_id,
            "name": self.name,
            "location": self.location,
            "last_heartbeat": self.last_heartbeat.strftime("%Y-%m-%d %H:%M:%S") if self.last_heartbeat else None,
            "is_online": self.is_online,
            "fps": self.fps,
            "total_detections": self.total_detections,
        }


class SystemBranding(Base):
    __tablename__ = "system_branding"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, default=1, unique=True, index=True)
    institution_name = Column(String(150), default="FaceAttendance Campus", nullable=False)
    short_code = Column(String(30), default="FA-HUB", nullable=False)
    tagline = Column(String(255), default="Raspberry Pi Zero Edge Nodes & Central Face Recognition")
    logo_filename = Column(String(255), nullable=True)
    primary_accent_color = Column(String(20), default="#c2410c")
    header_badge_text = Column(String(50), default="Thin-Client Hub")
    contact_email = Column(String(100), nullable=True)
    cooldown_minutes = Column(Integer, default=60, nullable=False)
    enable_anti_spoofing = Column(Boolean, default=False, nullable=False)
    liveness_mode = Column(String(20), default="off", nullable=False)
    temporal_frames_required = Column(Integer, default=3, nullable=False)
    enable_audio_chime = Column(Boolean, default=True, nullable=False)
    enable_haptic_feedback = Column(Boolean, default=True, nullable=False)
    enable_self_attendance = Column(Boolean, default=False, nullable=False)
    geo_latitude = Column(Float, nullable=True)
    geo_longitude = Column(Float, nullable=True)
    geo_radius_meters = Column(Float, default=150.0, nullable=False)
    max_gps_accuracy_meters = Column(Float, default=50.0, nullable=False)
    self_attendance_face_threshold = Column(Float, default=0.52, nullable=False)
    mobile_require_face_verification = Column(Boolean, default=False, nullable=False)
    
    # Corporate Shift Configuration (Default: 10:30 AM Check-In, 6:00 PM Check-Out, 15m Grace)
    shift_check_in_time = Column(String(10), default="10:30", nullable=False)
    shift_check_out_time = Column(String(10), default="18:00", nullable=False)
    shift_grace_minutes = Column(Integer, default=15, nullable=False)
    min_checkout_interval_minutes = Column(Integer, default=15, nullable=False)

    # Corporate Payroll & Wage Configuration
    payroll_structure = Column(String(30), default="HOURLY", nullable=False)  # HOURLY, MONTHLY_FIXED, HYBRID, STRUCTURED_SALARY
    default_hourly_rate = Column(Float, default=15.0, nullable=True)
    standard_working_hours_per_day = Column(Float, default=8.0, nullable=True)
    enable_overtime = Column(Boolean, default=True, nullable=False)
    overtime_rate_multiplier = Column(Float, default=1.5, nullable=True)
    holiday_ot_multiplier = Column(Float, default=2.0, nullable=True)
    missed_checkout_policy = Column(String(30), default="HALF_DAY", nullable=False)  # HALF_DAY, ZERO_HOURS, STANDARD_SHIFT
    currency_symbol = Column(String(10), default="₹", nullable=False)

    # Indian Statutory Payroll Defaults
    enable_pf_ceiling = Column(Boolean, default=True, nullable=False)
    epf_ceiling_limit = Column(Float, default=15000.0, nullable=False)
    esi_gross_threshold = Column(Float, default=21000.0, nullable=False)
    epf_employee_pct = Column(Float, default=12.0, nullable=False)
    epf_employer_pct = Column(Float, default=12.0, nullable=False)
    esic_employee_pct = Column(Float, default=0.75, nullable=False)
    esic_employer_pct = Column(Float, default=3.25, nullable=False)
    pt_monthly_default = Column(Float, default=200.0, nullable=False)
    epf_admin_charges_pct = Column(Float, default=0.50, nullable=False)

    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)

    tenant = relationship("Tenant", back_populates="branding")

    def to_dict(self):
        logo_url = f"/data/branding/{self.logo_filename}" if self.logo_filename else None
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "institution_name": self.institution_name,
            "short_code": self.short_code,
            "tagline": self.tagline,
            "logo_filename": self.logo_filename,
            "logo_url": logo_url,
            "primary_accent_color": self.primary_accent_color or "#c2410c",
            "header_badge_text": self.header_badge_text or "Thin-Client Hub",
            "contact_email": self.contact_email,
            "cooldown_minutes": self.cooldown_minutes or 60,
            "enable_anti_spoofing": bool(self.enable_anti_spoofing if self.enable_anti_spoofing is not None else False),
            "liveness_mode": self.liveness_mode or "off",
            "temporal_frames_required": self.temporal_frames_required if self.temporal_frames_required is not None else 3,
            "enable_audio_chime": bool(self.enable_audio_chime),
            "enable_haptic_feedback": bool(self.enable_haptic_feedback),
            "enable_self_attendance": bool(self.enable_self_attendance if self.enable_self_attendance is not None else False),
            "geo_latitude": self.geo_latitude,
            "geo_longitude": self.geo_longitude,
            "geo_radius_meters": float(self.geo_radius_meters if self.geo_radius_meters is not None else 150.0),
            "max_gps_accuracy_meters": float(self.max_gps_accuracy_meters if self.max_gps_accuracy_meters is not None else 50.0),
            "self_attendance_face_threshold": float(self.self_attendance_face_threshold if self.self_attendance_face_threshold is not None else 0.52),
            "mobile_require_face_verification": bool(self.mobile_require_face_verification if self.mobile_require_face_verification is not None else False),
            "shift_check_in_time": self.shift_check_in_time or "10:30",
            "shift_check_out_time": self.shift_check_out_time or "18:00",
            "shift_grace_minutes": self.shift_grace_minutes if self.shift_grace_minutes is not None else 15,
            "min_checkout_interval_minutes": self.min_checkout_interval_minutes if self.min_checkout_interval_minutes is not None else 15,
            "payroll_structure": self.payroll_structure or "HOURLY",
            "default_hourly_rate": float(self.default_hourly_rate if self.default_hourly_rate is not None else 15.0),
            "standard_working_hours_per_day": float(self.standard_working_hours_per_day if self.standard_working_hours_per_day is not None else 8.0),
            "enable_overtime": bool(self.enable_overtime if self.enable_overtime is not None else True),
            "overtime_rate_multiplier": float(self.overtime_rate_multiplier if self.overtime_rate_multiplier is not None else 1.5),
            "holiday_ot_multiplier": float(self.holiday_ot_multiplier if self.holiday_ot_multiplier is not None else 2.0),
            "missed_checkout_policy": self.missed_checkout_policy or "HALF_DAY",
            "currency_symbol": self.currency_symbol or "₹",
            "enable_pf_ceiling": bool(self.enable_pf_ceiling),
            "epf_ceiling_limit": float(self.epf_ceiling_limit if self.epf_ceiling_limit is not None else 15000.0),
            "esi_gross_threshold": float(self.esi_gross_threshold if self.esi_gross_threshold is not None else 21000.0),
            "epf_employee_pct": float(self.epf_employee_pct if self.epf_employee_pct is not None else 12.0),
            "epf_employer_pct": float(self.epf_employer_pct if self.epf_employer_pct is not None else 12.0),
            "esic_employee_pct": float(self.esic_employee_pct if self.esic_employee_pct is not None else 0.75),
            "esic_employer_pct": float(self.esic_employer_pct if self.esic_employer_pct is not None else 3.25),
            "pt_monthly_default": float(self.pt_monthly_default if self.pt_monthly_default is not None else 200.0),
            "epf_admin_charges_pct": float(self.epf_admin_charges_pct if getattr(self, "epf_admin_charges_pct", None) is not None else 0.50),
            "updated_at": self.updated_at.strftime("%Y-%m-%d %H:%M:%S") if self.updated_at else None,
        }


class AuditLog(Base):
    """
    Platform and Institutional Audit Trail entity.
    Tracks administrative events like promotions, rollbacks, quota modifications, role adjustments, tenant suspensions.
    """
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_name = Column(String(100), nullable=False)
    actor_role = Column(String(30), nullable=False)
    action_type = Column(String(50), nullable=False, index=True)  # TENANT_CREATED, TENANT_SUSPENDED, STUDENT_PROMOTED, PROMOTION_ROLLBACK, etc.
    target_type = Column(String(50), nullable=True)              # TENANT, STUDENT, CLASS, TEACHER, QUOTA
    target_id = Column(String(50), nullable=True)
    description = Column(Text, nullable=False)
    ip_address = Column(String(50), nullable=True)
    timestamp = Column(DateTime, default=get_ist_now, index=True)

    __table_args__ = (
        Index("ix_audit_tenant_action", "tenant_id", "action_type"),
    )

    tenant = relationship("Tenant", back_populates="audit_logs")
    user = relationship("User")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "tenant_slug": self.tenant.slug if self.tenant else None,
            "tenant_name": self.tenant.name if self.tenant else "Global Platform",
            "user_id": self.user_id,
            "actor_name": self.actor_name,
            "actor_role": self.actor_role,
            "action_type": self.action_type,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "description": self.description,
            "ip_address": self.ip_address,
            "timestamp": self.timestamp.strftime("%Y-%m-%d %H:%M:%S") if self.timestamp else None,
        }


class SubscriptionPlan(Base):
    """
    SaaS Subscription Tier Plan configuration.
    Defines available tiers (FREE, STANDARD, ENTERPRISE, CUSTOM) with default quota ceilings.
    """
    __tablename__ = "subscription_plans"

    id = Column(Integer, primary_key=True, autoincrement=True)
    plan_code = Column(String(30), unique=True, nullable=False, index=True)  # FREE, STANDARD, ENTERPRISE, PRO
    name = Column(String(100), nullable=False)                               # Free Starter, Standard Campus, Enterprise Hub
    max_face_encodings = Column(Integer, default=500, nullable=False)
    max_nodes = Column(Integer, default=10, nullable=False)
    price_monthly = Column(Float, default=0.0, nullable=False)
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=get_ist_now)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)

    def to_dict(self):
        return {
            "id": self.id,
            "plan_code": self.plan_code,
            "name": self.name,
            "max_face_encodings": self.max_face_encodings,
            "max_nodes": self.max_nodes,
            "price_monthly": self.price_monthly,
            "description": self.description or "",
            "is_active": self.is_active,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
            "updated_at": self.updated_at.strftime("%Y-%m-%d %H:%M:%S") if self.updated_at else None,
        }


class LeaveType(Base):
    """
    Leave Type master configuration per tenant (e.g. Casual Leave, Medical Leave, Earned Leave, Unpaid Leave).
    """
    __tablename__ = "leave_types"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)           # e.g., "Casual Leave"
    code = Column(String(20), nullable=False)            # e.g., "CL"
    description = Column(Text, nullable=True)
    is_paid = Column(Boolean, default=True, nullable=False)
    default_days_per_year = Column(Float, default=12.0, nullable=False)
    accrual_frequency = Column(String(20), default="ANNUAL", nullable=False) # ANNUAL, MONTHLY
    requires_document = Column(Boolean, default=False, nullable=False)
    allow_carry_forward = Column(Boolean, default=False, nullable=False)
    max_carry_forward_days = Column(Float, default=0.0, nullable=True) # 0.0 or None means unlimited when allow_carry_forward is True
    lapse_policy = Column(String(50), default="LAPSE_EXCESS", nullable=False) # LAPSE_EXCESS, LAPSE_ALL
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_tenant_leave_code"),
        Index("ix_leave_type_tenant_active", "tenant_id", "is_active"),
    )

    tenant = relationship("Tenant", back_populates="leave_types")
    balances = relationship("LeaveBalance", back_populates="leave_type", cascade="all, delete-orphan")
    requests = relationship("LeaveRequest", back_populates="leave_type", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "name": self.name,
            "code": self.code,
            "description": self.description or "",
            "is_paid": bool(self.is_paid),
            "default_days_per_year": float(self.default_days_per_year if self.default_days_per_year is not None else 12.0),
            "accrual_frequency": self.accrual_frequency or "ANNUAL",
            "requires_document": bool(self.requires_document),
            "allow_carry_forward": bool(self.allow_carry_forward),
            "max_carry_forward_days": float(self.max_carry_forward_days or 0.0),
            "lapse_policy": self.lapse_policy or "LAPSE_EXCESS",
            "is_active": bool(self.is_active),
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
        }


class LeaveBalance(Base):
    """
    Real-time leave balance tracker per employee, leave type, and calendar year.
    """
    __tablename__ = "leave_balances"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    leave_type_id = Column(Integer, ForeignKey("leave_types.id", ondelete="CASCADE"), nullable=False, index=True)
    year = Column(Integer, nullable=False)               # Starting year of FY (e.g. 2026)
    financial_year = Column(String(20), nullable=True, index=True) # e.g. "2026-2027"
    annual_quota = Column(Float, default=0.0, nullable=False)
    carried_forward_days = Column(Float, default=0.0, nullable=False)
    carried_forward_used = Column(Float, default=0.0, nullable=False)
    lapsed_days = Column(Float, default=0.0, nullable=False)
    total_allocated = Column(Float, default=0.0, nullable=False)
    used_days = Column(Float, default=0.0, nullable=False)
    pending_days = Column(Float, default=0.0, nullable=False)
    remaining_days = Column(Float, default=0.0, nullable=False)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)

    __table_args__ = (
        UniqueConstraint("tenant_id", "student_id", "leave_type_id", "year", name="uq_tenant_student_leave_year"),
        Index("ix_leave_balance_student_year", "tenant_id", "student_id", "year"),
    )

    tenant = relationship("Tenant", back_populates="leave_balances")
    student = relationship("Student", back_populates="leave_balances")
    leave_type = relationship("LeaveType", back_populates="balances")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "student_id": self.student_id,
            "student_name": self.student.name if self.student else "",
            "roll_number": self.student.roll_number if self.student else "",
            "department": self.student.department if self.student else "",
            "leave_type_id": self.leave_type_id,
            "leave_type_name": self.leave_type.name if self.leave_type else "",
            "leave_type_code": self.leave_type.code if self.leave_type else "",
            "is_paid": bool(self.leave_type.is_paid) if self.leave_type else True,
            "year": self.year,
            "financial_year": self.financial_year or f"{self.year}-{self.year+1}",
            "annual_quota": float(self.annual_quota if self.annual_quota is not None else self.total_allocated),
            "carried_forward_days": float(self.carried_forward_days or 0.0),
            "carried_forward_used": float(self.carried_forward_used or 0.0),
            "lapsed_days": float(self.lapsed_days or 0.0),
            "total_allocated": float(self.total_allocated if self.total_allocated is not None else 0.0),
            "used_days": float(self.used_days if self.used_days is not None else 0.0),
            "pending_days": float(self.pending_days if self.pending_days is not None else 0.0),
            "remaining_days": float(self.remaining_days if self.remaining_days is not None else 0.0),
            "updated_at": self.updated_at.strftime("%Y-%m-%d %H:%M:%S") if self.updated_at else None,
        }


class LeaveRequest(Base):
    """
    Employee Leave Application and Admin Approval Request.
    """
    __tablename__ = "leave_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    leave_type_id = Column(Integer, ForeignKey("leave_types.id", ondelete="CASCADE"), nullable=False, index=True)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    is_half_day = Column(Boolean, default=False, nullable=False)
    half_day_period = Column(String(20), default="NONE", nullable=False) # NONE, FIRST_HALF, SECOND_HALF
    total_days = Column(Float, default=1.0, nullable=False)
    financial_year = Column(String(20), nullable=True, index=True)       # e.g. "2026-2027"
    reason = Column(Text, nullable=False)
    status = Column(String(30), default="PENDING", nullable=False)       # PENDING, APPROVED, REJECTED, CANCELLED
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    admin_remarks = Column(Text, nullable=True)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        Index("ix_leave_req_tenant_status", "tenant_id", "status"),
        Index("ix_leave_req_student_dates", "tenant_id", "student_id", "start_date", "end_date"),
    )

    tenant = relationship("Tenant", back_populates="leave_requests")
    student = relationship("Student", back_populates="leave_requests")
    leave_type = relationship("LeaveType", back_populates="requests")
    reviewed_by_user = relationship("User", foreign_keys=[reviewed_by_user_id])

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "student_id": self.student_id,
            "student_name": self.student.name if self.student else "",
            "roll_number": self.student.roll_number if self.student else "",
            "department": self.student.department if self.student else "",
            "leave_type_id": self.leave_type_id,
            "leave_type_name": self.leave_type.name if self.leave_type else "",
            "leave_type_code": self.leave_type.code if self.leave_type else "",
            "is_paid": bool(self.leave_type.is_paid) if self.leave_type else True,
            "start_date": self.start_date.strftime("%Y-%m-%d") if self.start_date else None,
            "end_date": self.end_date.strftime("%Y-%m-%d") if self.end_date else None,
            "is_half_day": bool(self.is_half_day),
            "half_day_period": self.half_day_period or "NONE",
            "total_days": float(self.total_days if self.total_days is not None else 1.0),
            "financial_year": self.financial_year or "",
            "reason": self.reason or "",
            "status": self.status or "PENDING",
            "reviewed_by_user_id": self.reviewed_by_user_id,
            "reviewer_name": self.reviewed_by_user.full_name if self.reviewed_by_user else (self.reviewed_by_user.username if self.reviewed_by_user else None),
            "reviewed_at": self.reviewed_at.strftime("%Y-%m-%d %H:%M:%S") if self.reviewed_at else None,
            "admin_remarks": self.admin_remarks or "",
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
        }


class WorkShift(Base):
    """
    Work Shift master configuration per tenant (e.g. General Shift, Morning Shift, Night Shift).
    """
    __tablename__ = "work_shifts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)           # e.g., "General Shift", "Night Shift"
    code = Column(String(30), nullable=True)            # e.g., "GEN", "MORN", "NIGHT"
    start_time = Column(String(10), default="10:30", nullable=False) # "HH:MM" 24-hr format
    end_time = Column(String(10), default="18:00", nullable=False)   # "HH:MM" 24-hr format
    grace_period_minutes = Column(Integer, default=15, nullable=False)
    break_duration_minutes = Column(Integer, default=0, nullable=False)
    half_day_hours = Column(Float, default=4.0, nullable=False)
    is_default = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_tenant_shift_name"),
        Index("ix_work_shift_tenant_active", "tenant_id", "is_active"),
    )

    tenant = relationship("Tenant", back_populates="work_shifts")
    students = relationship("Student", back_populates="shift", foreign_keys="Student.shift_id")

    @property
    def total_shift_hours(self) -> float:
        try:
            sh, sm = map(int, self.start_time.split(":"))
            eh, em = map(int, self.end_time.split(":"))
            start_mins = sh * 60 + sm
            end_mins = eh * 60 + em
            if end_mins < start_mins:
                # Midnight crossover (e.g. 22:00 to 06:00 -> (1440 - 1320) + 360 = 480 mins = 8h)
                total_mins = (1440 - start_mins) + end_mins
            else:
                total_mins = end_mins - start_mins
            return round(total_mins / 60.0, 2)
        except Exception:
            return 8.0

    @property
    def is_night_shift(self) -> bool:
        try:
            sh, sm = map(int, self.start_time.split(":"))
            eh, em = map(int, self.end_time.split(":"))
            return (eh * 60 + em) < (sh * 60 + sm)
        except Exception:
            return False

    def to_dict(self):
        active_emp_count = sum(1 for s in (self.students or []) if s.is_active)
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "name": self.name,
            "code": self.code or self.name[:4].upper(),
            "start_time": self.start_time or "10:30",
            "end_time": self.end_time or "18:00",
            "start_time_formatted": self._format_12hr(self.start_time),
            "end_time_formatted": self._format_12hr(self.end_time),
            "grace_period_minutes": self.grace_period_minutes if self.grace_period_minutes is not None else 15,
            "break_duration_minutes": self.break_duration_minutes if self.break_duration_minutes is not None else 0,
            "half_day_hours": float(self.half_day_hours if self.half_day_hours is not None else 4.0),
            "total_shift_hours": self.total_shift_hours,
            "is_night_shift": self.is_night_shift,
            "is_default": bool(self.is_default),
            "is_active": bool(self.is_active),
            "assigned_employees_count": active_emp_count,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
        }

    @staticmethod
    def _format_12hr(time_str: str) -> str:
        if not time_str:
            return "--"
        try:
            h, m = map(int, time_str.split(":"))
            period = "AM" if h < 12 else "PM"
            h12 = h % 12
            if h12 == 0:
                h12 = 12
            return f"{h12:02d}:{m:02d} {period}"
        except Exception:
            return time_str


class CompanyLocation(Base):
    """
    Company Location / Branch / Office master entity per tenant.
    """
    __tablename__ = "company_locations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)           # e.g., "Bengaluru Tech Park", "Mumbai Head Office"
    code = Column(String(30), nullable=True)            # e.g., "BLR-01", "MUM-HQ"
    city = Column(String(50), nullable=True)
    state = Column(String(50), nullable=True, default="Maharashtra")
    address = Column(Text, nullable=True)
    contact_number = Column(String(30), nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    radius_meters = Column(Float, default=150.0, nullable=False)
    self_attendance_geofencing_enabled = Column(Boolean, default=True, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_tenant_location_name"),
        Index("ix_location_tenant_active", "tenant_id", "is_active"),
    )

    tenant = relationship("Tenant", back_populates="company_locations")
    students = relationship("Student", back_populates="location", foreign_keys="Student.location_id")

    def to_dict(self):
        active_emp_count = sum(1 for s in (self.students or []) if s.is_active)
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "name": self.name,
            "code": self.code or self.name[:4].upper(),
            "city": self.city or "",
            "state": self.state or "Maharashtra",
            "address": self.address or "",
            "contact_number": self.contact_number or "",
            "latitude": self.latitude,
            "longitude": self.longitude,
            "radius_meters": float(self.radius_meters if self.radius_meters is not None else 150.0),
            "self_attendance_geofencing_enabled": bool(self.self_attendance_geofencing_enabled if self.self_attendance_geofencing_enabled is not None else True),
            "is_active": bool(self.is_active),
            "assigned_employees_count": active_emp_count,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
        }


class DesignationMaster(Base):
    """
    Company Designation and Job-Role master per tenant.
    """
    __tablename__ = "designations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True)
    salary_template_id = Column(Integer, ForeignKey("salary_templates.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(100), nullable=False)          # e.g., "Senior Software Engineer", "Sales Executive"
    code = Column(String(30), nullable=True)            # e.g., "SSE", "SE"
    description = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        UniqueConstraint("tenant_id", "title", name="uq_tenant_designation_title"),
        Index("ix_designation_tenant_active", "tenant_id", "is_active"),
    )

    tenant = relationship("Tenant", back_populates="designations")
    department = relationship("Department")
    salary_template = relationship("SalaryTemplate", foreign_keys=[salary_template_id])
    students = relationship("Student", back_populates="designation_rel", foreign_keys="Student.designation_id")

    def to_dict(self):
        active_emp_count = sum(1 for s in (self.students or []) if s.is_active)
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "department_id": self.department_id,
            "department_name": self.department.name if self.department else "All Departments",
            "salary_template_id": self.salary_template_id,
            "salary_template_name": self.salary_template.name if self.salary_template else None,
            "salary_template_code": self.salary_template.code if self.salary_template else None,
            "salary_template_model": self.salary_template.compensation_model if self.salary_template else None,
            "title": self.title,
            "code": self.code or self.title[:4].upper(),
            "description": self.description or "",
            "is_active": bool(self.is_active),
            "assigned_employees_count": active_emp_count,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
        }


class SalaryComponent(Base):
    """
    Master Catalogue of Indian Salary Components (Earnings, Deductions, Statutory).
    """
    __tablename__ = "salary_components"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)           # Basic Pay, House Rent Allowance, EPF, ESIC, etc.
    code = Column(String(50), nullable=False)            # BASIC, HRA, DA, SPECIAL, EPF_EE, EPF_ER, ESIC_EE, PT, TDS
    component_type = Column(String(30), nullable=False)  # EARNING, DEDUCTION, STATUTORY_EMPLOYEE, STATUTORY_EMPLOYER
    calculation_type = Column(String(30), default="FIXED", nullable=False) # FIXED, PERCENTAGE_BASIC, PERCENTAGE_GROSS, FORMULA
    default_value = Column(Float, default=0.0, nullable=False)
    is_taxable = Column(Boolean, default=True, nullable=False)
    is_statutory = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_tenant_salary_component_code"),
        Index("ix_salary_comp_tenant_type", "tenant_id", "component_type"),
    )

    tenant = relationship("Tenant", back_populates="salary_components")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "name": self.name,
            "code": self.code,
            "component_type": self.component_type,
            "calculation_type": self.calculation_type,
            "default_value": float(self.default_value or 0.0),
            "is_taxable": bool(self.is_taxable),
            "is_statutory": bool(self.is_statutory),
            "is_active": bool(self.is_active),
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
        }


class SalaryTemplate(Base):
    """
    Reusable Salary Structure Template (e.g. "Standard Executive Structure", "Hourly Plant Staff", "Intern Stipend").
    """
    __tablename__ = "salary_templates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)           # Standard Executive CTC, Hourly Operative, etc.
    code = Column(String(30), nullable=False)            # EXEC_STD, PROD_HRLY, INTERN_STIP
    compensation_model = Column(String(30), default="STRUCTURED_SALARY", nullable=False) # STRUCTURED_SALARY, MONTHLY_FIXED, HOURLY, DAILY_WAGE, STIPEND, CONTRACT, COMMISSION, HYBRID
    description = Column(Text, nullable=True)
    basic_percentage = Column(Float, default=50.0, nullable=False)   # % of CTC or Gross
    hra_percentage = Column(Float, default=20.0, nullable=False)     # % of CTC or Basic
    da_percentage = Column(Float, default=0.0, nullable=False)
    conveyance_fixed = Column(Float, default=1600.0, nullable=False)
    medical_fixed = Column(Float, default=1250.0, nullable=False)
    other_perks_fixed = Column(Float, default=0.0, nullable=False)
    enable_pf = Column(Boolean, default=True, nullable=False)
    pf_capped_at_ceiling = Column(Boolean, default=True, nullable=False)
    enable_esi = Column(Boolean, default=True, nullable=False)
    enable_pt = Column(Boolean, default=True, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_tenant_salary_tpl_code"),
        Index("ix_salary_tpl_tenant_active", "tenant_id", "is_active"),
    )

    tenant = relationship("Tenant", back_populates="salary_templates")
    structures = relationship("EmployeeSalaryStructure", back_populates="template")

    def to_dict(self):
        active_assigned_count = sum(1 for s in (self.structures or []) if s.is_current)
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "name": self.name,
            "code": self.code,
            "compensation_model": self.compensation_model,
            "description": self.description or "",
            "basic_percentage": float(self.basic_percentage or 50.0),
            "hra_percentage": float(self.hra_percentage or 20.0),
            "da_percentage": float(self.da_percentage or 0.0),
            "conveyance_fixed": float(self.conveyance_fixed or 0.0),
            "medical_fixed": float(self.medical_fixed or 0.0),
            "other_perks_fixed": float(self.other_perks_fixed or 0.0),
            "enable_pf": bool(self.enable_pf),
            "pf_capped_at_ceiling": bool(self.pf_capped_at_ceiling),
            "enable_esi": bool(self.enable_esi),
            "enable_pt": bool(self.enable_pt),
            "is_active": bool(self.is_active),
            "assigned_count": active_assigned_count,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
        }


class EmployeeSalaryStructure(Base):
    """
    Employee Active and Historical Salary / Wage Structure Assignment with Effective Dates.
    """
    __tablename__ = "employee_salary_structures"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    template_id = Column(Integer, ForeignKey("salary_templates.id", ondelete="SET NULL"), nullable=True, index=True)
    compensation_model = Column(String(30), default="STRUCTURED_SALARY", nullable=False) # STRUCTURED_SALARY, MONTHLY_FIXED, HOURLY, DAILY_WAGE, STIPEND, CONTRACT, COMMISSION, HYBRID

    annual_ctc = Column(Float, default=0.0, nullable=False)
    monthly_gross = Column(Float, default=0.0, nullable=False)
    monthly_basic = Column(Float, default=0.0, nullable=False)
    monthly_da = Column(Float, default=0.0, nullable=False)
    monthly_hra = Column(Float, default=0.0, nullable=False)
    conveyance_allowance = Column(Float, default=0.0, nullable=False)
    medical_allowance = Column(Float, default=0.0, nullable=False)
    special_allowance = Column(Float, default=0.0, nullable=False)
    other_allowances = Column(Float, default=0.0, nullable=False)

    hourly_rate = Column(Float, default=0.0, nullable=False)
    daily_rate = Column(Float, default=0.0, nullable=False)
    fixed_stipend = Column(Float, default=0.0, nullable=False)
    commission_percentage = Column(Float, default=0.0, nullable=False)

    enable_pf = Column(Boolean, default=True, nullable=False)
    pf_capped_at_ceiling = Column(Boolean, default=True, nullable=False)
    enable_esi = Column(Boolean, default=True, nullable=False)
    enable_pt = Column(Boolean, default=True, nullable=False)
    pt_monthly_amount = Column(Float, default=200.0, nullable=False)
    tds_monthly_amount = Column(Float, default=0.0, nullable=False)

    effective_from_date = Column(Date, nullable=False)
    effective_to_date = Column(Date, nullable=True) # None = currently active/open-ended
    is_current = Column(Boolean, default=True, nullable=False, index=True)
    revision_reason = Column(String(255), default="Initial Placement / Increment", nullable=True)
    revised_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        Index("ix_emp_sal_tenant_student", "tenant_id", "student_id", "is_current"),
        Index("ix_emp_sal_dates", "tenant_id", "student_id", "effective_from_date", "effective_to_date"),
    )

    tenant = relationship("Tenant", back_populates="employee_salary_structures")
    student = relationship("Student", back_populates="salary_structures")
    template = relationship("SalaryTemplate", back_populates="structures")
    revised_by = relationship("User", foreign_keys=[revised_by_user_id])

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "student_id": self.student_id,
            "student_name": self.student.name if self.student else "",
            "roll_number": self.student.roll_number if self.student else "",
            "department": self.student.department if self.student else "",
            "template_id": self.template_id,
            "template_name": self.template.name if self.template else "Custom Individual Structure",
            "compensation_model": self.compensation_model,
            "annual_ctc": float(self.annual_ctc or 0.0),
            "monthly_gross": float(self.monthly_gross or 0.0),
            "monthly_basic": float(self.monthly_basic or 0.0),
            "monthly_da": float(self.monthly_da or 0.0),
            "monthly_hra": float(self.monthly_hra or 0.0),
            "conveyance_allowance": float(self.conveyance_allowance or 0.0),
            "medical_allowance": float(self.medical_allowance or 0.0),
            "special_allowance": float(self.special_allowance or 0.0),
            "other_allowances": float(self.other_allowances or 0.0),
            "hourly_rate": float(self.hourly_rate or 0.0),
            "daily_rate": float(self.daily_rate or 0.0),
            "fixed_stipend": float(self.fixed_stipend or 0.0),
            "commission_percentage": float(self.commission_percentage or 0.0),
            "enable_pf": bool(self.enable_pf),
            "pf_capped_at_ceiling": bool(self.pf_capped_at_ceiling),
            "enable_esi": bool(self.enable_esi),
            "enable_pt": bool(self.enable_pt),
            "pt_monthly_amount": float(self.pt_monthly_amount or 200.0),
            "tds_monthly_amount": float(self.tds_monthly_amount or 0.0),
            "effective_from_date": self.effective_from_date.strftime("%Y-%m-%d") if self.effective_from_date else None,
            "effective_to_date": self.effective_to_date.strftime("%Y-%m-%d") if self.effective_to_date else None,
            "is_current": bool(self.is_current),
            "revision_reason": self.revision_reason or "",
            "revised_by_user_id": self.revised_by_user_id,
            "revised_by_name": self.revised_by.full_name if self.revised_by else "Admin",
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
        }


class SalaryRevisionHistory(Base):
    """
    Audit Trail of every Salary Increment, Promotion or Compensation Change.
    """
    __tablename__ = "salary_revision_histories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    salary_structure_id = Column(Integer, ForeignKey("employee_salary_structures.id", ondelete="CASCADE"), nullable=False, index=True)

    effective_from_date = Column(Date, nullable=False)
    effective_to_date = Column(Date, nullable=True)
    previous_annual_ctc = Column(Float, default=0.0, nullable=False)
    new_annual_ctc = Column(Float, default=0.0, nullable=False)
    previous_monthly_gross = Column(Float, default=0.0, nullable=False)
    new_monthly_gross = Column(Float, default=0.0, nullable=False)
    previous_model = Column(String(30), nullable=True)
    new_model = Column(String(30), nullable=False)
    revision_reason = Column(String(255), nullable=True)
    revised_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        Index("ix_sal_rev_tenant_student", "tenant_id", "student_id"),
    )

    tenant = relationship("Tenant", back_populates="salary_revision_histories")
    student = relationship("Student", back_populates="salary_revisions")
    salary_structure = relationship("EmployeeSalaryStructure")
    revised_by = relationship("User", foreign_keys=[revised_by_user_id])

    def to_dict(self):
        inc_pct = 0.0
        if self.previous_annual_ctc > 0:
            inc_pct = round(((self.new_annual_ctc - self.previous_annual_ctc) / self.previous_annual_ctc) * 100.0, 2)

        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "student_id": self.student_id,
            "student_name": self.student.name if self.student else "",
            "roll_number": self.student.roll_number if self.student else "",
            "salary_structure_id": self.salary_structure_id,
            "effective_from_date": self.effective_from_date.strftime("%Y-%m-%d") if self.effective_from_date else None,
            "effective_to_date": self.effective_to_date.strftime("%Y-%m-%d") if self.effective_to_date else None,
            "previous_annual_ctc": float(self.previous_annual_ctc or 0.0),
            "new_annual_ctc": float(self.new_annual_ctc or 0.0),
            "increment_percentage": inc_pct,
            "previous_monthly_gross": float(self.previous_monthly_gross or 0.0),
            "new_monthly_gross": float(self.new_monthly_gross or 0.0),
            "previous_model": self.previous_model or "N/A",
            "new_model": self.new_model,
            "revision_reason": self.revision_reason or "",
            "revised_by_user_id": self.revised_by_user_id,
            "revised_by_name": self.revised_by.full_name if self.revised_by else "Admin",
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
        }


class PayrollBatch(Base):
    """
    Monthly Corporate Payroll Processing Batch Lifecycle.
    """
    __tablename__ = "payroll_batches"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_number = Column(String(50), nullable=False)    # e.g., "PAYROLL-2026-09-A"
    period_month = Column(Integer, nullable=False)       # 1-12
    period_year = Column(Integer, nullable=False)        # e.g., 2026
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    total_working_days = Column(Float, default=26.0, nullable=False)
    status = Column(String(30), default="DRAFT", nullable=False) # DRAFT, PROCESSED, VERIFIED, APPROVED, DISBURSED, LOCKED

    total_employees_count = Column(Integer, default=0, nullable=False)
    total_gross_outlay = Column(Float, default=0.0, nullable=False)
    total_net_outlay = Column(Float, default=0.0, nullable=False)
    total_pf_liability = Column(Float, default=0.0, nullable=False)
    total_esi_liability = Column(Float, default=0.0, nullable=False)
    total_pt_liability = Column(Float, default=0.0, nullable=False)
    total_tds_liability = Column(Float, default=0.0, nullable=False)
    total_employer_contributions = Column(Float, default=0.0, nullable=False)

    processed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    disbursed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    processed_at = Column(DateTime, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    disbursed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        UniqueConstraint("tenant_id", "period_year", "period_month", name="uq_tenant_payroll_period"),
        Index("ix_payroll_batch_tenant_status", "tenant_id", "status"),
    )

    tenant = relationship("Tenant", back_populates="payroll_batches")
    payslips = relationship("PayrollPayslip", back_populates="batch", cascade="all, delete-orphan")
    processed_by = relationship("User", foreign_keys=[processed_by_user_id])
    approved_by = relationship("User", foreign_keys=[approved_by_user_id])
    disbursed_by = relationship("User", foreign_keys=[disbursed_by_user_id])

    def to_dict(self):
        month_names = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
        m_name = month_names[self.period_month] if 1 <= self.period_month <= 12 else str(self.period_month)
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "batch_number": self.batch_number,
            "period_month": self.period_month,
            "period_year": self.period_year,
            "period_label": f"{m_name} {self.period_year}",
            "start_date": self.start_date.strftime("%Y-%m-%d") if self.start_date else None,
            "end_date": self.end_date.strftime("%Y-%m-%d") if self.end_date else None,
            "total_working_days": float(self.total_working_days or 26.0),
            "status": self.status,
            "total_employees_count": self.total_employees_count or len(self.payslips or []),
            "total_gross_outlay": float(self.total_gross_outlay or 0.0),
            "total_net_outlay": float(self.total_net_outlay or 0.0),
            "total_pf_liability": float(self.total_pf_liability or 0.0),
            "total_esi_liability": float(self.total_esi_liability or 0.0),
            "total_pt_liability": float(self.total_pt_liability or 0.0),
            "total_tds_liability": float(self.total_tds_liability or 0.0),
            "total_employer_contributions": float(self.total_employer_contributions or 0.0),
            "processed_at": self.processed_at.strftime("%Y-%m-%d %H:%M:%S") if self.processed_at else None,
            "approved_at": self.approved_at.strftime("%Y-%m-%d %H:%M:%S") if self.approved_at else None,
            "disbursed_at": self.disbursed_at.strftime("%Y-%m-%d %H:%M:%S") if self.disbursed_at else None,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
        }


class PayrollPayslip(Base):
    """
    Individual Employee Itemized Monthly Payslip.
    """
    __tablename__ = "payroll_payslips"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    batch_id = Column(Integer, ForeignKey("payroll_batches.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    template_id = Column(Integer, ForeignKey("salary_templates.id", ondelete="SET NULL"), nullable=True)

    period_month = Column(Integer, nullable=False)
    period_year = Column(Integer, nullable=False)

    calendar_days = Column(Integer, default=30, nullable=False)
    working_days = Column(Float, default=26.0, nullable=False)
    present_days = Column(Float, default=0.0, nullable=False)
    paid_leave_days = Column(Float, default=0.0, nullable=False)
    unpaid_leave_days = Column(Float, default=0.0, nullable=False) # LWP (Loss of Pay)
    absent_days = Column(Float, default=0.0, nullable=False)

    billable_hours = Column(Float, default=0.0, nullable=False)
    regular_ot_hours = Column(Float, default=0.0, nullable=False)
    holiday_ot_hours = Column(Float, default=0.0, nullable=False)
    ot_earnings = Column(Float, default=0.0, nullable=False)

    # Earnings
    basic_earned = Column(Float, default=0.0, nullable=False)
    da_earned = Column(Float, default=0.0, nullable=False)
    hra_earned = Column(Float, default=0.0, nullable=False)
    conveyance_earned = Column(Float, default=0.0, nullable=False)
    medical_earned = Column(Float, default=0.0, nullable=False)
    special_allowance_earned = Column(Float, default=0.0, nullable=False)
    other_earnings = Column(Float, default=0.0, nullable=False)
    incentives_bonus = Column(Float, default=0.0, nullable=False)
    gross_earnings = Column(Float, default=0.0, nullable=False)

    # Deductions
    epf_employee = Column(Float, default=0.0, nullable=False)
    epf_employer = Column(Float, default=0.0, nullable=False)
    eps_employer = Column(Float, default=0.0, nullable=False)
    esic_employee = Column(Float, default=0.0, nullable=False)
    esic_employer = Column(Float, default=0.0, nullable=False)
    professional_tax = Column(Float, default=0.0, nullable=False)
    tds_deduction = Column(Float, default=0.0, nullable=False)
    advance_loan_deduction = Column(Float, default=0.0, nullable=False)
    other_deductions = Column(Float, default=0.0, nullable=False)
    total_deductions = Column(Float, default=0.0, nullable=False)

    net_salary = Column(Float, default=0.0, nullable=False)
    employer_total_ctc_outlay = Column(Float, default=0.0, nullable=False)

    payment_status = Column(String(30), default="PENDING", nullable=False) # PENDING, PROCESSED, PAID, HOLD
    payment_method = Column(String(30), default="BANK_TRANSFER", nullable=False) # BANK_TRANSFER, CHEQUE, CASH, UPI
    payment_ref_no = Column(String(100), nullable=True)
    payment_date = Column(Date, nullable=True)
    breakdown_json = Column(Text, nullable=True)
    remarks = Column(Text, nullable=True)
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        UniqueConstraint("tenant_id", "batch_id", "student_id", name="uq_tenant_batch_student_payslip"),
        Index("ix_payslip_student_period", "tenant_id", "student_id", "period_year", "period_month"),
    )

    tenant = relationship("Tenant", back_populates="payroll_payslips")
    batch = relationship("PayrollBatch", back_populates="payslips")
    student = relationship("Student", back_populates="payslips")
    template = relationship("SalaryTemplate")

    def to_dict(self):
        month_names = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
        m_name = month_names[self.period_month] if 1 <= self.period_month <= 12 else str(self.period_month)
        
        breakdown = {}
        if self.breakdown_json:
            try:
                breakdown = json.loads(self.breakdown_json)
            except Exception:
                breakdown = {}

        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "batch_id": self.batch_id,
            "batch_number": self.batch.batch_number if self.batch else "",
            "student_id": self.student_id,
            "student_name": self.student.name if self.student else "",
            "roll_number": self.student.roll_number if self.student else "",
            "department": self.student.department if self.student else "",
            "designation": self.student.designation if (self.student and self.student.designation) else ((self.student.designation_rel.title if (self.student and self.student.designation_rel) else "Staff") if self.student else "Staff"),
            "pan_number": self.student.pan_number if self.student else "",
            "uan_number": self.student.uan_number if self.student else "",
            "esic_number": self.student.esic_number if self.student else "",
            "bank_name": self.student.bank_name if self.student else "",
            "bank_account_number": self.student.bank_account_number if self.student else "",
            "bank_ifsc_code": self.student.bank_ifsc_code if self.student else "",
            "date_of_joining": self.student.date_of_joining.strftime("%Y-%m-%d") if (self.student and self.student.date_of_joining) else None,
            "period_month": self.period_month,
            "period_year": self.period_year,
            "period_label": f"{m_name} {self.period_year}",
            "calendar_days": self.calendar_days,
            "working_days": float(self.working_days),
            "present_days": float(self.present_days),
            "paid_leave_days": float(self.paid_leave_days),
            "unpaid_leave_days": float(self.unpaid_leave_days),
            "absent_days": float(self.absent_days),
            "billable_hours": float(self.billable_hours),
            "regular_ot_hours": float(self.regular_ot_hours),
            "holiday_ot_hours": float(self.holiday_ot_hours),
            "ot_earnings": float(self.ot_earnings),
            "basic_earned": float(self.basic_earned),
            "da_earned": float(self.da_earned),
            "hra_earned": float(self.hra_earned),
            "conveyance_earned": float(self.conveyance_earned),
            "medical_earned": float(self.medical_earned),
            "special_allowance_earned": float(self.special_allowance_earned),
            "other_earnings": float(self.other_earnings),
            "incentives_bonus": float(self.incentives_bonus),
            "gross_earnings": float(self.gross_earnings),
            "epf_employee": float(self.epf_employee),
            "epf_employer": float(self.epf_employer),
            "eps_employer": float(self.eps_employer),
            "esic_employee": float(self.esic_employee),
            "esic_employer": float(self.esic_employer),
            "professional_tax": float(self.professional_tax),
            "tds_deduction": float(self.tds_deduction),
            "advance_loan_deduction": float(self.advance_loan_deduction),
            "other_deductions": float(self.other_deductions),
            "total_deductions": float(self.total_deductions),
            "net_salary": float(self.net_salary),
            "employer_total_ctc_outlay": float(self.employer_total_ctc_outlay),
            "payment_status": self.payment_status,
            "payment_method": self.payment_method,
            "payment_ref_no": self.payment_ref_no or "",
            "payment_date": self.payment_date.strftime("%Y-%m-%d") if self.payment_date else None,
            "breakdown": breakdown,
            "remarks": self.remarks or "",
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
        }


class EmployeeGeofenceBreach(Base):
    """
    Tracks and logs when an active checked-in employee steps out of the institution's geofenced perimeter.
    Maintains exact timestamps, coordinates, duration, and status for administrative audit trails.
    """
    __tablename__ = "employee_geofence_breaches"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    breach_date = Column(Date, nullable=False, index=True)
    start_time = Column(DateTime, nullable=False, default=get_ist_now)
    end_time = Column(DateTime, nullable=True)
    duration_seconds = Column(Integer, default=0, nullable=False)
    last_known_latitude = Column(Float, nullable=True)
    last_known_longitude = Column(Float, nullable=True)
    distance_meters = Column(Float, nullable=True)
    geofence_radius_meters = Column(Float, nullable=True)
    status = Column(String(20), default="ACTIVE", nullable=False, index=True)  # ACTIVE, RESOLVED
    created_at = Column(DateTime, default=get_ist_now)

    __table_args__ = (
        Index("ix_breach_tenant_date", "tenant_id", "breach_date"),
        Index("ix_breach_student_status", "student_id", "status"),
    )

    tenant = relationship("Tenant", back_populates="geofence_breaches")
    student = relationship("Student", back_populates="geofence_breaches")

    def to_dict(self):
        dur_mins = round(self.duration_seconds / 60.0, 1)
        dur_fmt = f"{int(self.duration_seconds // 3600)}h {int((self.duration_seconds % 3600) // 60)}m" if self.duration_seconds >= 3600 else f"{int(self.duration_seconds // 60)}m {int(self.duration_seconds % 60)}s"
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "student_id": self.student_id,
            "student_name": self.student.name if self.student else "",
            "roll_number": self.student.roll_number if self.student else "",
            "department": self.student.department if self.student else "",
            "breach_date": self.breach_date.strftime("%Y-%m-%d") if self.breach_date else None,
            "start_time": self.start_time.strftime("%Y-%m-%d %H:%M:%S") if self.start_time else None,
            "end_time": self.end_time.strftime("%Y-%m-%d %H:%M:%S") if self.end_time else None,
            "duration_seconds": self.duration_seconds,
            "duration_minutes": dur_mins,
            "duration_formatted": dur_fmt,
            "last_known_latitude": self.last_known_latitude,
            "last_known_longitude": self.last_known_longitude,
            "distance_meters": round(self.distance_meters, 1) if self.distance_meters is not None else None,
            "geofence_radius_meters": self.geofence_radius_meters,
            "status": self.status,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
        }


class Client(Base):
    """
    Reusable Tenant-Scoped Client / Customer directory for corporate task assignments.
    """
    __tablename__ = "clients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    address = Column(Text, nullable=True)
    mobile = Column(String(50), nullable=True)
    email = Column(String(120), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime, default=get_ist_now, nullable=False)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now, nullable=False)

    __table_args__ = (
        Index("ix_client_tenant_name", "tenant_id", "name"),
        Index("ix_client_tenant_active", "tenant_id", "is_active"),
    )

    tenant = relationship("Tenant", back_populates="clients")
    tasks = relationship("Task", back_populates="client", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "name": self.name,
            "address": self.address or "",
            "mobile": self.mobile or "",
            "email": self.email or "",
            "is_active": bool(self.is_active),
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
            "updated_at": self.updated_at.strftime("%Y-%m-%d %H:%M:%S") if self.updated_at else None,
        }


class Task(Base):
    """
    Tenant-Scoped Client Work / Field Task assigned to an active employee.
    """
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    client_id = Column(Integer, ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_to_emp_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    priority = Column(String(20), default="Medium", nullable=False, index=True)  # Low, Medium, High, Urgent
    due_datetime = Column(DateTime, nullable=False, index=True)
    status = Column(String(20), default="Pending", nullable=False, index=True)  # Pending, In Progress, On Hold, Completed
    progress_percent = Column(Integer, default=0, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=get_ist_now, nullable=False)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now, nullable=False)
    completed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("ix_task_tenant_status", "tenant_id", "status"),
        Index("ix_task_tenant_emp", "tenant_id", "assigned_to_emp_id"),
        Index("ix_task_tenant_client", "tenant_id", "client_id"),
        Index("ix_task_tenant_due", "tenant_id", "due_datetime"),
    )

    tenant = relationship("Tenant", back_populates="tasks")
    client = relationship("Client", back_populates="tasks")
    assignee = relationship("Student", back_populates="assigned_tasks", foreign_keys=[assigned_to_emp_id])
    creator = relationship("User", foreign_keys=[created_by])
    activity_logs = relationship(
        "TaskActivityLog",
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="TaskActivityLog.timestamp.desc()",
    )

    def to_dict(self, now_ist: Optional[datetime] = None):
        ref_now = now_ist or get_ist_now()
        is_overdue = bool(
            self.due_datetime
            and (self.status or "") != "Completed"
            and self.due_datetime < ref_now
        )
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "client_id": self.client_id,
            "client": self.client.to_dict() if self.client else None,
            "client_name": self.client.name if self.client else "",
            "assigned_to_emp_id": self.assigned_to_emp_id,
            "assigned_to_name": self.assignee.name if self.assignee else "",
            "assigned_to_code": self.assignee.roll_number if self.assignee else "",
            "title": self.title,
            "description": self.description or "",
            "priority": self.priority or "Medium",
            "due_datetime": self.due_datetime.strftime("%Y-%m-%d %H:%M:%S") if self.due_datetime else None,
            "due_iso": self.due_datetime.strftime("%Y-%m-%dT%H:%M") if self.due_datetime else None,
            "status": self.status or "Pending",
            "progress_percent": int(self.progress_percent or 0),
            "is_overdue": is_overdue,
            "created_by": self.created_by,
            "created_by_name": self.creator.full_name if self.creator else "Admin",
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None,
            "updated_at": self.updated_at.strftime("%Y-%m-%d %H:%M:%S") if self.updated_at else None,
            "completed_at": self.completed_at.strftime("%Y-%m-%d %H:%M:%S") if self.completed_at else None,
        }


class TaskActivityLog(Base):
    """
    Chronological immutable audit log for task creation, status/progress changes, remarks, and reassignments.
    """
    __tablename__ = "task_activity_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    updated_by_id = Column(Integer, nullable=True)
    updated_by_role = Column(String(20), nullable=False)  # admin, employee
    action_type = Column(String(30), nullable=False, index=True)  # created, status_change, progress_update, remark, reassigned
    old_value = Column(Text, nullable=True)
    new_value = Column(Text, nullable=True)
    remark = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=get_ist_now, nullable=False, index=True)

    __table_args__ = (
        Index("ix_task_log_tenant_task", "tenant_id", "task_id"),
        Index("ix_task_log_task_ts", "task_id", "timestamp"),
    )

    tenant = relationship("Tenant", back_populates="task_activity_logs")
    task = relationship("Task", back_populates="activity_logs")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "task_id": self.task_id,
            "updated_by_id": self.updated_by_id,
            "updated_by_role": self.updated_by_role,
            "action_type": self.action_type,
            "old_value": self.old_value or "",
            "new_value": self.new_value or "",
            "remark": self.remark or "",
            "timestamp": self.timestamp.strftime("%Y-%m-%d %H:%M:%S") if self.timestamp else None,
        }


class EmployeeDeviceToken(Base):
    """
    Stores active mobile push notification tokens (FCM) per employee, strictly isolated by tenant_id.
    """
    __tablename__ = "device_tokens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    fcm_token = Column(String(512), nullable=False, index=True)
    platform = Column(String(30), default="android", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime, default=get_ist_now, nullable=False)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now, nullable=False)

    __table_args__ = (
        Index("ix_device_token_tenant_emp_active", "tenant_id", "student_id", "is_active"),
        Index("ix_device_token_tenant_token", "tenant_id", "fcm_token"),
    )

    tenant = relationship("Tenant", back_populates="device_tokens")
    student = relationship("Student", back_populates="device_tokens")


# Corporate Domain Alias: In corporate institutions, Student model represents Employee
Employee = Student




