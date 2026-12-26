"""
Client & Task Management Service (Tenant-Isolated for Corporate Organizations).
Handles Client CRUD, Task lifecycle, Activity audit timeline, Reassignment,
Reports, and Employee mobile-ready task endpoints.
"""

from datetime import datetime
import logging
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from src.database.models import (
    Client,
    Student,
    Task,
    TaskActivityLog,
    Tenant,
    User,
)
from src.services.push_notification_service import dispatch_task_notification
from src.utils.timezone import get_ist_now

logger = logging.getLogger("task_service")

VALID_PRIORITIES = ("Low", "Medium", "High", "Urgent")
VALID_STATUSES = ("Pending", "In Progress", "On Hold", "Completed")
PRIORITY_WEIGHT = {"Urgent": 0, "High": 1, "Medium": 2, "Low": 3}


def normalize_priority(value: Optional[str]) -> str:
    raw = (value or "Medium").strip().lower()
    mapping = {"low": "Low", "medium": "Medium", "high": "High", "urgent": "Urgent"}
    if raw not in mapping:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid priority '{value}'. Choose from: Low, Medium, High, Urgent.",
        )
    return mapping[raw]


def normalize_status(value: Optional[str]) -> str:
    raw = (value or "Pending").strip().lower().replace("_", " ")
    mapping = {
        "pending": "Pending",
        "in progress": "In Progress",
        "inprogress": "In Progress",
        "on hold": "On Hold",
        "onhold": "On Hold",
        "completed": "Completed",
    }
    if raw not in mapping:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid task status '{value}'. Choose from: Pending, In Progress, On Hold, Completed.",
        )
    return mapping[raw]


def parse_due_datetime(raw_value: Any) -> datetime:
    if isinstance(raw_value, datetime):
        return raw_value
    raw = str(raw_value or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail="Due date and time is required.")
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw[:19], fmt)
            if fmt == "%Y-%m-%d":
                dt = dt.replace(hour=18, minute=0, second=0)
            return dt
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(raw.replace("Z", "")).replace(tzinfo=None)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid due date/time format. Use YYYY-MM-DDTHH:MM.")


class TaskService:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def ensure_corporate_tenant(tenant: Tenant) -> None:
        if not tenant:
            raise HTTPException(status_code=404, detail="Organization not found.")
        t_type = (tenant.tenant_type or "educational").strip().lower()
        if t_type not in ("corporate", "company", "enterprise"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Client & Task Management is available for corporate/company workspaces only.",
            )
        if getattr(tenant, "saas_edition", "PRO") != "PRO":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Client & Task Management is not included in the {tenant.saas_edition} edition. Upgrade to Pro to access this module.",
            )

    # =========================================================================
    # CLIENTS DIRECTORY
    # =========================================================================
    def list_clients(
        self,
        tenant_id: int,
        search: Optional[str] = None,
        active_only: bool = False,
    ) -> List[Dict[str, Any]]:
        query = self.db.query(Client).filter(Client.tenant_id == tenant_id)
        if active_only:
            query = query.filter(Client.is_active == True)
        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Client.name.ilike(term),
                    Client.mobile.ilike(term),
                    Client.email.ilike(term),
                    Client.address.ilike(term),
                )
            )
        clients = query.order_by(Client.is_active.desc(), Client.name.asc()).all()

        # Precompute task counts per client within tenant
        counts_rows = (
            self.db.query(Task.client_id, func.count(Task.id))
            .filter(Task.tenant_id == tenant_id)
            .group_by(Task.client_id)
            .all()
        )
        counts_map = {cid: int(cnt) for cid, cnt in counts_rows}

        open_rows = (
            self.db.query(Task.client_id, func.count(Task.id))
            .filter(Task.tenant_id == tenant_id, Task.status != "Completed")
            .group_by(Task.client_id)
            .all()
        )
        open_map = {cid: int(cnt) for cid, cnt in open_rows}

        result = []
        for c in clients:
            d = c.to_dict()
            d["total_tasks"] = counts_map.get(c.id, 0)
            d["open_tasks"] = open_map.get(c.id, 0)
            result.append(d)
        return result

    def _check_client_uniqueness(
        self,
        tenant_id: int,
        name: str,
        mobile: Optional[str],
        exclude_client_id: Optional[int] = None,
    ) -> None:
        clean_name = name.strip().lower()
        name_q = self.db.query(Client).filter(
            Client.tenant_id == tenant_id,
            func.lower(Client.name) == clean_name,
        )
        if exclude_client_id is not None:
            name_q = name_q.filter(Client.id != exclude_client_id)
        if name_q.first():
            raise HTTPException(
                status_code=400,
                detail=f"A client named '{name.strip()}' already exists in your directory.",
            )

        clean_mobile = (mobile or "").strip()
        if clean_mobile:
            mob_q = self.db.query(Client).filter(
                Client.tenant_id == tenant_id,
                Client.mobile == clean_mobile,
            )
            if exclude_client_id is not None:
                mob_q = mob_q.filter(Client.id != exclude_client_id)
            if mob_q.first():
                raise HTTPException(
                    status_code=400,
                    detail=f"Another client already uses mobile number '{clean_mobile}'.",
                )

    def create_client(
        self,
        tenant_id: int,
        name: str,
        address: Optional[str] = "",
        mobile: Optional[str] = "",
        email: Optional[str] = "",
        is_active: bool = True,
    ) -> Dict[str, Any]:
        clean_name = (name or "").strip()
        if len(clean_name) < 2:
            raise HTTPException(status_code=400, detail="Client name must be at least 2 characters.")
        clean_mobile = (mobile or "").strip()
        clean_email = (email or "").strip().lower()
        clean_addr = (address or "").strip()

        self._check_client_uniqueness(tenant_id, clean_name, clean_mobile)

        client = Client(
            tenant_id=tenant_id,
            name=clean_name,
            address=clean_addr,
            mobile=clean_mobile,
            email=clean_email,
            is_active=bool(is_active),
        )
        self.db.add(client)
        self.db.commit()
        self.db.refresh(client)
        d = client.to_dict()
        d["total_tasks"] = 0
        d["open_tasks"] = 0
        return d

    def update_client(
        self,
        tenant_id: int,
        client_id: int,
        name: Optional[str] = None,
        address: Optional[str] = None,
        mobile: Optional[str] = None,
        email: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> Dict[str, Any]:
        client = (
            self.db.query(Client)
            .filter(Client.id == client_id, Client.tenant_id == tenant_id)
            .first()
        )
        if not client:
            raise HTTPException(status_code=404, detail="Client not found in this organization.")

        next_name = name.strip() if name is not None else client.name
        if len(next_name) < 2:
            raise HTTPException(status_code=400, detail="Client name must be at least 2 characters.")
        next_mobile = mobile.strip() if mobile is not None else (client.mobile or "")

        self._check_client_uniqueness(tenant_id, next_name, next_mobile, exclude_client_id=client.id)

        client.name = next_name
        if address is not None:
            client.address = address.strip()
        if mobile is not None:
            client.mobile = next_mobile
        if email is not None:
            client.email = email.strip().lower()
        if is_active is not None:
            client.is_active = bool(is_active)
        client.updated_at = get_ist_now()

        self.db.commit()
        self.db.refresh(client)
        d = client.to_dict()
        d["total_tasks"] = self.db.query(Task).filter(Task.tenant_id == tenant_id, Task.client_id == client.id).count()
        d["open_tasks"] = self.db.query(Task).filter(Task.tenant_id == tenant_id, Task.client_id == client.id, Task.status != "Completed").count()
        return d

    def toggle_client_active(self, tenant_id: int, client_id: int, is_active: Optional[bool] = None) -> Dict[str, Any]:
        client = (
            self.db.query(Client)
            .filter(Client.id == client_id, Client.tenant_id == tenant_id)
            .first()
        )
        if not client:
            raise HTTPException(status_code=404, detail="Client not found in this organization.")
        client.is_active = (not client.is_active) if is_active is None else bool(is_active)
        client.updated_at = get_ist_now()
        self.db.commit()
        self.db.refresh(client)
        return client.to_dict()

    # =========================================================================
    # INTERNAL VALIDATION & ACTIVITY LOGGING
    # =========================================================================
    def _get_active_client(self, tenant_id: int, client_id: int) -> Client:
        client = (
            self.db.query(Client)
            .filter(Client.id == client_id, Client.tenant_id == tenant_id)
            .first()
        )
        if not client:
            raise HTTPException(status_code=404, detail="Selected client does not exist in this organization.")
        if not client.is_active:
            raise HTTPException(
                status_code=400,
                detail=f"Client '{client.name}' is inactive. Activate the client before assigning new tasks.",
            )
        return client

    def _get_active_employee(self, tenant_id: int, emp_id: int) -> Student:
        emp = (
            self.db.query(Student)
            .filter(Student.id == emp_id, Student.tenant_id == tenant_id)
            .first()
        )
        if not emp:
            raise HTTPException(status_code=404, detail="Selected employee does not exist in this organization.")
        if not emp.is_active or (emp.employment_status or "").upper() in ("RELIEVED", "TERMINATED", "RESIGNED", "INACTIVE"):
            raise HTTPException(
                status_code=400,
                detail=f"Employee '{emp.name}' is inactive or relieved and cannot be assigned tasks.",
            )
        return emp

    def _add_activity_log(
        self,
        tenant_id: int,
        task_id: int,
        updated_by_id: Optional[int],
        updated_by_role: str,
        action_type: str,
        old_value: Optional[str] = None,
        new_value: Optional[str] = None,
        remark: Optional[str] = None,
    ) -> TaskActivityLog:
        log = TaskActivityLog(
            tenant_id=tenant_id,
            task_id=task_id,
            updated_by_id=updated_by_id,
            updated_by_role=updated_by_role,
            action_type=action_type,
            old_value=old_value,
            new_value=new_value,
            remark=(remark or "").strip() or None,
            timestamp=get_ist_now(),
        )
        self.db.add(log)
        return log

    def _serialize_logs_with_actors(self, tenant_id: int, logs: List[TaskActivityLog]) -> List[Dict[str, Any]]:
        admin_ids = {l.updated_by_id for l in logs if l.updated_by_role == "admin" and l.updated_by_id}
        emp_ids = {l.updated_by_id for l in logs if l.updated_by_role == "employee" and l.updated_by_id}

        user_map = {}
        if admin_ids:
            for u in self.db.query(User).filter(User.id.in_(admin_ids)).all():
                user_map[u.id] = u.full_name or u.username

        emp_map = {}
        if emp_ids:
            for e in self.db.query(Student).filter(Student.id.in_(emp_ids), Student.tenant_id == tenant_id).all():
                emp_map[e.id] = f"{e.name} ({e.roll_number})" if e.roll_number else e.name

        out = []
        for l in logs:
            d = l.to_dict()
            if l.updated_by_role == "admin":
                d["actor_name"] = user_map.get(l.updated_by_id, "Admin")
            elif l.updated_by_role == "employee":
                d["actor_name"] = emp_map.get(l.updated_by_id, "Employee")
            else:
                d["actor_name"] = "System"
            out.append(d)
        return out

    # =========================================================================
    # ADMIN TASK OPERATIONS
    # =========================================================================
    def list_active_employees(self, tenant_id: int) -> List[Dict[str, Any]]:
        emps = (
            self.db.query(Student)
            .filter(
                Student.tenant_id == tenant_id,
                Student.is_active == True,
                Student.user_role != "student",
                or_(Student.employment_status == "ACTIVE", Student.employment_status == None),
            )
            .order_by(Student.name.asc())
            .all()
        )
        return [
            {
                "id": e.id,
                "name": e.name,
                "roll_number": e.roll_number,
                "department": e.department_rel.name if e.department_rel else (e.department or "General"),
                "designation": e.designation or (e.designation_rel.title if e.designation_rel else "Staff"),
            }
            for e in emps
        ]

    def create_task(
        self,
        tenant_id: int,
        creator_user_id: Optional[int],
        client_id: int,
        assigned_to_emp_id: int,
        title: str,
        description: Optional[str],
        priority: str,
        due_datetime: Any,
    ) -> Dict[str, Any]:
        clean_title = (title or "").strip()
        if len(clean_title) < 2:
            raise HTTPException(status_code=400, detail="Task title must be at least 2 characters.")

        client = self._get_active_client(tenant_id, client_id)
        emp = self._get_active_employee(tenant_id, assigned_to_emp_id)
        clean_priority = normalize_priority(priority)
        due_dt = parse_due_datetime(due_datetime)

        now = get_ist_now()
        task = Task(
            tenant_id=tenant_id,
            client_id=client.id,
            assigned_to_emp_id=emp.id,
            title=clean_title,
            description=(description or "").strip(),
            priority=clean_priority,
            due_datetime=due_dt,
            status="Pending",
            progress_percent=0,
            created_by=creator_user_id,
            created_at=now,
            updated_at=now,
        )
        self.db.add(task)
        self.db.flush()

        self._add_activity_log(
            tenant_id=tenant_id,
            task_id=task.id,
            updated_by_id=creator_user_id,
            updated_by_role="admin",
            action_type="created",
            old_value=None,
            new_value=f"Assigned to {emp.name} ({emp.roll_number}) for client {client.name}",
            remark=f"Priority: {clean_priority}, Due: {due_dt.strftime('%d-%b-%Y %H:%M')}",
        )
        self.db.commit()
        self.db.refresh(task)
        detail = self.get_task_detail(tenant_id, task.id)
        dispatch_task_notification(
            self.db,
            tenant_id=tenant_id,
            student_id=emp.id,
            event_type="task_assigned",
            task_id=task.id,
            title="New Task Assigned",
            body=f"{clean_title} • Client: {client.name} • Priority: {clean_priority} • Due: {due_dt.strftime('%d %b %Y, %I:%M %p')}",
            extra_data={"client_name": client.name, "priority": clean_priority},
        )
        return detail

    def list_tasks(
        self,
        tenant_id: int,
        status_filter: Optional[str] = None,
        priority_filter: Optional[str] = None,
        assigned_to_emp_id: Optional[int] = None,
        client_id: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        overdue_only: bool = False,
        search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        now_ist = get_ist_now()
        query = (
            self.db.query(Task)
            .options(joinedload(Task.client), joinedload(Task.assignee), joinedload(Task.creator))
            .filter(Task.tenant_id == tenant_id)
        )

        if status_filter and status_filter.strip() and status_filter.strip().lower() != "all":
            query = query.filter(Task.status == normalize_status(status_filter))
        if priority_filter and priority_filter.strip() and priority_filter.strip().lower() != "all":
            query = query.filter(Task.priority == normalize_priority(priority_filter))
        if assigned_to_emp_id:
            query = query.filter(Task.assigned_to_emp_id == assigned_to_emp_id)
        if client_id:
            query = query.filter(Task.client_id == client_id)

        if start_date and start_date.strip():
            try:
                s_dt = datetime.strptime(start_date.strip(), "%Y-%m-%d")
                query = query.filter(Task.due_datetime >= s_dt)
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid start_date format. Use YYYY-MM-DD.")
        if end_date and end_date.strip():
            try:
                e_dt = datetime.strptime(end_date.strip(), "%Y-%m-%d").replace(hour=23, minute=59, second=59)
                query = query.filter(Task.due_datetime <= e_dt)
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid end_date format. Use YYYY-MM-DD.")

        if overdue_only:
            query = query.filter(Task.status != "Completed", Task.due_datetime < now_ist)

        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.outerjoin(Client, Task.client_id == Client.id).outerjoin(Student, Task.assigned_to_emp_id == Student.id).filter(
                or_(
                    Task.title.ilike(term),
                    Task.description.ilike(term),
                    Client.name.ilike(term),
                    Student.name.ilike(term),
                    Student.roll_number.ilike(term),
                )
            )

        tasks = query.order_by(Task.due_datetime.asc(), Task.id.desc()).all()
        return [t.to_dict(now_ist=now_ist) for t in tasks]

    def get_task_detail(self, tenant_id: int, task_id: int) -> Dict[str, Any]:
        task = (
            self.db.query(Task)
            .options(joinedload(Task.client), joinedload(Task.assignee), joinedload(Task.creator))
            .filter(Task.id == task_id, Task.tenant_id == tenant_id)
            .first()
        )
        if not task:
            raise HTTPException(status_code=404, detail="Task not found in this organization.")

        logs = (
            self.db.query(TaskActivityLog)
            .filter(TaskActivityLog.task_id == task.id, TaskActivityLog.tenant_id == tenant_id)
            .order_by(TaskActivityLog.timestamp.desc(), TaskActivityLog.id.desc())
            .all()
        )
        d = task.to_dict()
        d["activity_logs"] = self._serialize_logs_with_actors(tenant_id, logs)
        return d

    def update_task_details(
        self,
        tenant_id: int,
        admin_user_id: Optional[int],
        task_id: int,
        title: Optional[str] = None,
        description: Optional[str] = None,
        priority: Optional[str] = None,
        due_datetime: Any = None,
        client_id: Optional[int] = None,
        remark: Optional[str] = None,
    ) -> Dict[str, Any]:
        task = (
            self.db.query(Task)
            .filter(Task.id == task_id, Task.tenant_id == tenant_id)
            .first()
        )
        if not task:
            raise HTTPException(status_code=404, detail="Task not found in this organization.")

        changes: List[str] = []
        if title is not None:
            clean_title = title.strip()
            if len(clean_title) < 2:
                raise HTTPException(status_code=400, detail="Task title must be at least 2 characters.")
            if clean_title != task.title:
                changes.append(f"Title updated to '{clean_title}'")
                task.title = clean_title
        if description is not None:
            clean_desc = description.strip()
            if clean_desc != (task.description or ""):
                changes.append("Description updated")
                task.description = clean_desc
        if priority is not None:
            next_prio = normalize_priority(priority)
            if next_prio != task.priority:
                changes.append(f"Priority: {task.priority} -> {next_prio}")
                task.priority = next_prio
        if due_datetime is not None and str(due_datetime).strip():
            next_due = parse_due_datetime(due_datetime)
            if next_due != task.due_datetime:
                changes.append(f"Due date: {task.due_datetime.strftime('%d-%b %H:%M')} -> {next_due.strftime('%d-%b %H:%M')}")
                task.due_datetime = next_due
        if client_id is not None and client_id != task.client_id:
            next_client = self._get_active_client(tenant_id, client_id)
            old_client_name = task.client.name if task.client else f"#{task.client_id}"
            changes.append(f"Client: {old_client_name} -> {next_client.name}")
            task.client_id = next_client.id

        if changes or (remark and remark.strip()):
            task.updated_at = get_ist_now()
            self._add_activity_log(
                tenant_id=tenant_id,
                task_id=task.id,
                updated_by_id=admin_user_id,
                updated_by_role="admin",
                action_type="remark",
                old_value=None,
                new_value="; ".join(changes) if changes else None,
                remark=remark or ("; ".join(changes) if changes else None),
            )
            self.db.commit()
            summary_parts = list(changes)
            if remark and remark.strip() and remark.strip() not in summary_parts:
                summary_parts.append(remark.strip())
            summary_text = "; ".join(summary_parts) if summary_parts else "Task details updated"
            dispatch_task_notification(
                self.db,
                tenant_id=tenant_id,
                student_id=task.assigned_to_emp_id,
                event_type="task_updated",
                task_id=task.id,
                title="Task Updated",
                body=f"{task.title}: {summary_text}",
                extra_data={"client_name": task.client.name if task.client else "", "priority": task.priority or "Medium"},
            )

        return self.get_task_detail(tenant_id, task.id)

    def reassign_task(
        self,
        tenant_id: int,
        admin_user_id: Optional[int],
        task_id: int,
        new_emp_id: int,
        remark: Optional[str] = None,
    ) -> Dict[str, Any]:
        task = (
            self.db.query(Task)
            .filter(Task.id == task_id, Task.tenant_id == tenant_id)
            .first()
        )
        if not task:
            raise HTTPException(status_code=404, detail="Task not found in this organization.")
        if task.status == "Completed":
            raise HTTPException(
                status_code=400,
                detail="Completed tasks cannot be reassigned unless reopened first.",
            )

        new_emp = self._get_active_employee(tenant_id, new_emp_id)
        if new_emp.id == task.assigned_to_emp_id:
            raise HTTPException(status_code=400, detail="Task is already assigned to this employee.")

        old_emp_id = task.assigned_to_emp_id
        old_emp = task.assignee
        old_label = f"{old_emp.name} ({old_emp.roll_number})" if old_emp else f"Employee #{task.assigned_to_emp_id}"
        new_label = f"{new_emp.name} ({new_emp.roll_number})"

        task.assigned_to_emp_id = new_emp.id
        task.updated_at = get_ist_now()

        self._add_activity_log(
            tenant_id=tenant_id,
            task_id=task.id,
            updated_by_id=admin_user_id,
            updated_by_role="admin",
            action_type="reassigned",
            old_value=old_label,
            new_value=new_label,
            remark=remark,
        )
        self.db.commit()
        detail = self.get_task_detail(tenant_id, task.id)
        client_name = detail.get("client_name") or (task.client.name if task.client else "")
        due_str = task.due_datetime.strftime("%d %b %Y, %I:%M %p") if task.due_datetime else "N/A"
        # 1. Notify previous employee
        dispatch_task_notification(
            self.db,
            tenant_id=tenant_id,
            student_id=old_emp_id,
            event_type="task_reassigned",
            task_id=task.id,
            title="Task Reassigned",
            body=f"Task '{task.title}' ({client_name}) has been reassigned to {new_emp.name}.",
            extra_data={"client_name": client_name},
        )
        # 2. Notify new employee
        dispatch_task_notification(
            self.db,
            tenant_id=tenant_id,
            student_id=new_emp.id,
            event_type="task_assigned",
            task_id=task.id,
            title="New Task Assigned",
            body=f"{task.title} • Client: {client_name} • Priority: {task.priority} • Due: {due_str}",
            extra_data={"client_name": client_name, "priority": task.priority or "Medium"},
        )
        return detail

    def delete_task(
        self,
        tenant_id: int,
        admin_user_id: Optional[int],
        task_id: int,
    ) -> Dict[str, Any]:
        task = (
            self.db.query(Task)
            .options(joinedload(Task.client))
            .filter(Task.id == task_id, Task.tenant_id == tenant_id)
            .first()
        )
        if not task:
            raise HTTPException(status_code=404, detail="Task not found in this organization.")

        assigned_emp_id = task.assigned_to_emp_id
        task_title = task.title
        client_name = task.client.name if task.client else ""

        self.db.query(TaskActivityLog).filter(
            TaskActivityLog.task_id == task.id,
            TaskActivityLog.tenant_id == tenant_id,
        ).delete(synchronize_session=False)
        self.db.delete(task)
        self.db.commit()

        dispatch_task_notification(
            self.db,
            tenant_id=tenant_id,
            student_id=assigned_emp_id,
            event_type="task_deleted",
            task_id=task_id,
            title="Task Removed",
            body=f"Task '{task_title}' (Client: {client_name}) has been deleted by Admin.",
            extra_data={"client_name": client_name},
        )
        return {"id": task_id, "title": task_title, "client_name": client_name}

    def apply_progress_and_status(
        self,
        tenant_id: int,
        task: Task,
        actor_id: Optional[int],
        actor_role: str,
        status_value: Optional[str] = None,
        progress_percent: Optional[int] = None,
        remark: Optional[str] = None,
    ) -> Dict[str, Any]:
        old_status = task.status
        old_progress = int(task.progress_percent or 0)
        now_ist = get_ist_now()

        next_status = normalize_status(status_value) if status_value is not None else old_status
        if progress_percent is not None:
            if progress_percent < 0 or progress_percent > 100:
                raise HTTPException(status_code=400, detail="progress_percent must be between 0 and 100.")
            next_progress = int(progress_percent)
        else:
            next_progress = old_progress

        # Sync rules: Completed <-> 100% progress, reopening clears completed_at
        if status_value is not None and next_status == "Completed":
            next_progress = 100
        elif progress_percent == 100 and (status_value is None or next_status != "On Hold"):
            next_status = "Completed"
        elif next_status != "Completed" and next_progress == 100 and progress_percent is None:
            # Reopening Completed -> non-Completed without overriding progress keeps <100 or 50
            next_progress = 0 if next_status == "Pending" else old_progress

        status_changed = next_status != old_status
        progress_changed = next_progress != old_progress
        clean_remark = (remark or "").strip()

        if not status_changed and not progress_changed and not clean_remark:
            raise HTTPException(status_code=400, detail="Provide a status update, progress percentage, or remark.")

        task.status = next_status
        task.progress_percent = next_progress
        task.updated_at = now_ist

        if next_status == "Completed":
            if old_status != "Completed" or task.completed_at is None:
                task.completed_at = now_ist
        else:
            task.completed_at = None

        if status_changed:
            self._add_activity_log(
                tenant_id=tenant_id,
                task_id=task.id,
                updated_by_id=actor_id,
                updated_by_role=actor_role,
                action_type="status_change",
                old_value=old_status,
                new_value=next_status,
                remark=clean_remark or None,
            )

        if progress_changed:
            self._add_activity_log(
                tenant_id=tenant_id,
                task_id=task.id,
                updated_by_id=actor_id,
                updated_by_role=actor_role,
                action_type="progress_update",
                old_value=f"{old_progress}%",
                new_value=f"{next_progress}%",
                remark=clean_remark if (clean_remark and not status_changed) else None,
            )

        if not status_changed and not progress_changed and clean_remark:
            self._add_activity_log(
                tenant_id=tenant_id,
                task_id=task.id,
                updated_by_id=actor_id,
                updated_by_role=actor_role,
                action_type="remark",
                old_value=None,
                new_value=None,
                remark=clean_remark,
            )

        self.db.commit()
        return self.get_task_detail(tenant_id, task.id)

    # =========================================================================
    # EMPLOYEE SCOPED APIs (Mobile-Ready)
    # =========================================================================
    def list_employee_tasks(self, tenant_id: int, emp_id: int, include_completed: bool = True) -> List[Dict[str, Any]]:
        now_ist = get_ist_now()
        query = (
            self.db.query(Task)
            .options(joinedload(Task.client), joinedload(Task.assignee), joinedload(Task.activity_logs))
            .filter(Task.tenant_id == tenant_id, Task.assigned_to_emp_id == emp_id)
        )
        if not include_completed:
            query = query.filter(Task.status != "Completed")

        tasks = query.all()
        # Sort: Open tasks first by priority (Urgent..Low) then due_datetime asc; Completed at bottom
        tasks.sort(
            key=lambda t: (
                1 if t.status == "Completed" else 0,
                PRIORITY_WEIGHT.get(t.priority or "Medium", 9),
                t.due_datetime or datetime.max,
                t.id,
            )
        )

        # Collect actor display names across returned logs
        all_logs = [log for t in tasks for log in (t.activity_logs or [])[:15]]
        serialized_all = self._serialize_logs_with_actors(tenant_id, all_logs)
        log_by_id = {item["id"]: item for item in serialized_all}

        output = []
        for t in tasks:
            d = t.to_dict(now_ist=now_ist)
            recent_logs = sorted(t.activity_logs or [], key=lambda l: (l.timestamp, l.id), reverse=True)[:15]
            d["activity_logs"] = [log_by_id.get(l.id, l.to_dict()) for l in recent_logs]
            output.append(d)
        return output

    def get_employee_task_detail(self, tenant_id: int, emp_id: int, task_id: int) -> Dict[str, Any]:
        task = (
            self.db.query(Task)
            .filter(Task.id == task_id, Task.tenant_id == tenant_id, Task.assigned_to_emp_id == emp_id)
            .first()
        )
        if not task:
            raise HTTPException(status_code=404, detail="Assigned task not found.")
        return self.get_task_detail(tenant_id, task.id)

    def update_employee_task(
        self,
        tenant_id: int,
        emp_id: int,
        task_id: int,
        status_value: Optional[str] = None,
        progress_percent: Optional[int] = None,
        remark: Optional[str] = None,
    ) -> Dict[str, Any]:
        task = (
            self.db.query(Task)
            .filter(Task.id == task_id, Task.tenant_id == tenant_id, Task.assigned_to_emp_id == emp_id)
            .first()
        )
        if not task:
            raise HTTPException(status_code=404, detail="Task not found or not assigned to you.")
        return self.apply_progress_and_status(
            tenant_id=tenant_id,
            task=task,
            actor_id=emp_id,
            actor_role="employee",
            status_value=status_value,
            progress_percent=progress_percent,
            remark=remark,
        )

    # =========================================================================
    # TASK REPORTS & ANALYTICS
    # =========================================================================
    def get_reports_summary(
        self,
        tenant_id: int,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        client_id: Optional[int] = None,
        assigned_to_emp_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        now_ist = get_ist_now()
        tasks_list = self.list_tasks(
            tenant_id=tenant_id,
            assigned_to_emp_id=assigned_to_emp_id,
            client_id=client_id,
            start_date=start_date,
            end_date=end_date,
        )

        summary = {
            "total": len(tasks_list),
            "pending": 0,
            "in_progress": 0,
            "on_hold": 0,
            "completed": 0,
            "overdue": 0,
        }

        emp_stats: Dict[int, Dict[str, Any]] = {}
        for emp in self.list_active_employees(tenant_id):
            if assigned_to_emp_id and emp["id"] != assigned_to_emp_id:
                continue
            emp_stats[emp["id"]] = {
                "employee_id": emp["id"],
                "employee_name": emp["name"],
                "roll_number": emp["roll_number"],
                "department": emp["department"],
                "assigned": 0,
                "pending": 0,
                "in_progress": 0,
                "on_hold": 0,
                "completed": 0,
                "overdue": 0,
                "completion_rate": 0.0,
            }

        client_history_map: Dict[int, Dict[str, Any]] = {}
        for c in self.db.query(Client).filter(Client.tenant_id == tenant_id).order_by(Client.name.asc()).all():
            if client_id and c.id != client_id:
                continue
            client_history_map[c.id] = {
                "client_id": c.id,
                "client_name": c.name,
                "mobile": c.mobile or "",
                "email": c.email or "",
                "is_active": bool(c.is_active),
                "total": 0,
                "completed": 0,
                "open": 0,
                "overdue": 0,
                "tasks": [],
            }

        for t in tasks_list:
            st = t["status"]
            if st == "Pending":
                summary["pending"] += 1
            elif st == "In Progress":
                summary["in_progress"] += 1
            elif st == "On Hold":
                summary["on_hold"] += 1
            elif st == "Completed":
                summary["completed"] += 1
            if t["is_overdue"]:
                summary["overdue"] += 1

            eid = t["assigned_to_emp_id"]
            if eid not in emp_stats:
                emp_stats[eid] = {
                    "employee_id": eid,
                    "employee_name": t["assigned_to_name"],
                    "roll_number": t["assigned_to_code"],
                    "department": "",
                    "assigned": 0,
                    "pending": 0,
                    "in_progress": 0,
                    "on_hold": 0,
                    "completed": 0,
                    "overdue": 0,
                    "completion_rate": 0.0,
                }
            erow = emp_stats[eid]
            erow["assigned"] += 1
            if st == "Pending":
                erow["pending"] += 1
            elif st == "In Progress":
                erow["in_progress"] += 1
            elif st == "On Hold":
                erow["on_hold"] += 1
            elif st == "Completed":
                erow["completed"] += 1
            if t["is_overdue"]:
                erow["overdue"] += 1

            cid = t["client_id"]
            if cid in client_history_map:
                crow = client_history_map[cid]
                crow["total"] += 1
                if st == "Completed":
                    crow["completed"] += 1
                else:
                    crow["open"] += 1
                if t["is_overdue"]:
                    crow["overdue"] += 1
                crow["tasks"].append(
                    {
                        "id": t["id"],
                        "title": t["title"],
                        "priority": t["priority"],
                        "status": t["status"],
                        "progress_percent": t["progress_percent"],
                        "assigned_to_name": t["assigned_to_name"],
                        "assigned_to_code": t["assigned_to_code"],
                        "due_datetime": t["due_datetime"],
                        "completed_at": t["completed_at"],
                        "is_overdue": t["is_overdue"],
                    }
                )

        employee_workload = []
        for erow in emp_stats.values():
            erow["completion_rate"] = round((erow["completed"] / erow["assigned"]) * 100.0, 1) if erow["assigned"] > 0 else 0.0
            employee_workload.append(erow)
        employee_workload.sort(key=lambda r: (-r["assigned"], r["employee_name"]))

        client_history = [c for c in client_history_map.values() if c["total"] > 0 or client_id == c["client_id"]]

        return {
            "status": "success",
            "generated_at": now_ist.strftime("%Y-%m-%d %H:%M:%S"),
            "summary": summary,
            "employee_workload": employee_workload,
            "client_history": client_history,
        }
