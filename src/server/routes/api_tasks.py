"""
Admin Client & Task Management API Routes (Tenant-Isolated for Corporate Tenants).
"""

import io
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill

from src.database.models import Tenant, User
from src.database.session import get_db
from src.server.rbac_middleware import check_tenant_operational_access, check_tenant_task_access, require_roles
from src.server.tenant_middleware import get_current_tenant
from src.services.task_service import TaskService

router = APIRouter(prefix="/api/v1/tasks", tags=["Client & Task Management"])


def _require_corporate_admin(
    current_user: User = Depends(require_roles(["SUPER_ADMIN", "TENANT_ADMIN"])),
    current_tenant: Tenant = Depends(get_current_tenant),
):
    check_tenant_operational_access(current_tenant)
    check_tenant_task_access(current_tenant)
    TaskService.ensure_corporate_tenant(current_tenant)
    return current_user, current_tenant


# -----------------------------------------------------------------------------
# Request Schemas
# -----------------------------------------------------------------------------
class ClientPayload(BaseModel):
    name: str
    address: Optional[str] = ""
    mobile: Optional[str] = ""
    email: Optional[str] = ""
    is_active: Optional[bool] = True


class ClientUpdatePayload(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    mobile: Optional[str] = None
    email: Optional[str] = None
    is_active: Optional[bool] = None


class ClientTogglePayload(BaseModel):
    is_active: Optional[bool] = None


class TaskCreatePayload(BaseModel):
    client_id: int
    assigned_to_emp_id: int
    title: str
    description: Optional[str] = ""
    priority: str = "Medium"
    due_datetime: str


class TaskUpdatePayload(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    due_datetime: Optional[str] = None
    client_id: Optional[int] = None
    remark: Optional[str] = None


class TaskReassignPayload(BaseModel):
    new_emp_id: int
    remark: Optional[str] = ""


class TaskActivityPayload(BaseModel):
    status: Optional[str] = None
    progress_percent: Optional[int] = Field(None, ge=0, le=100)
    remark: Optional[str] = ""


# -----------------------------------------------------------------------------
# Clients Directory Endpoints
# -----------------------------------------------------------------------------
@router.get("/clients")
def list_clients(
    search: Optional[str] = Query(None),
    active_only: bool = Query(False),
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    _, current_tenant = ctx
    svc = TaskService(db)
    return {"status": "success", "clients": svc.list_clients(current_tenant.id, search=search, active_only=active_only)}


@router.post("/clients", status_code=status.HTTP_201_CREATED)
def create_client(
    payload: ClientPayload,
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    _, current_tenant = ctx
    svc = TaskService(db)
    client = svc.create_client(
        tenant_id=current_tenant.id,
        name=payload.name,
        address=payload.address,
        mobile=payload.mobile,
        email=payload.email,
        is_active=payload.is_active if payload.is_active is not None else True,
    )
    return {"status": "success", "message": f"Client '{client['name']}' created.", "client": client}


@router.put("/clients/{client_id}")
def update_client(
    client_id: int,
    payload: ClientUpdatePayload,
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    _, current_tenant = ctx
    svc = TaskService(db)
    client = svc.update_client(
        tenant_id=current_tenant.id,
        client_id=client_id,
        name=payload.name,
        address=payload.address,
        mobile=payload.mobile,
        email=payload.email,
        is_active=payload.is_active,
    )
    return {"status": "success", "message": f"Client '{client['name']}' updated.", "client": client}


@router.patch("/clients/{client_id}/toggle-active")
def toggle_client_active(
    client_id: int,
    payload: Optional[ClientTogglePayload] = None,
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    _, current_tenant = ctx
    svc = TaskService(db)
    client = svc.toggle_client_active(
        tenant_id=current_tenant.id,
        client_id=client_id,
        is_active=payload.is_active if payload else None,
    )
    state_label = "activated" if client["is_active"] else "deactivated"
    return {"status": "success", "message": f"Client '{client['name']}' {state_label}.", "client": client}


# -----------------------------------------------------------------------------
# Helper / Employee Dropdown Endpoint
# -----------------------------------------------------------------------------
@router.get("/employees")
def list_assignable_employees(
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    _, current_tenant = ctx
    svc = TaskService(db)
    return {"status": "success", "employees": svc.list_active_employees(current_tenant.id)}


# -----------------------------------------------------------------------------
# Task Reports & Exports (declared before /{task_id})
# -----------------------------------------------------------------------------
@router.get("/reports/summary")
def get_task_reports_summary(
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    client_id: Optional[int] = Query(None),
    assigned_to_emp_id: Optional[int] = Query(None),
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    _, current_tenant = ctx
    svc = TaskService(db)
    return svc.get_reports_summary(
        tenant_id=current_tenant.id,
        start_date=start_date,
        end_date=end_date,
        client_id=client_id,
        assigned_to_emp_id=assigned_to_emp_id,
    )


@router.get("/reports/export")
def export_task_reports(
    export_format: str = Query("csv", pattern="^(csv|xlsx)$"),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    client_id: Optional[int] = Query(None),
    assigned_to_emp_id: Optional[int] = Query(None),
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    _, current_tenant = ctx
    svc = TaskService(db)
    tasks = svc.list_tasks(
        tenant_id=current_tenant.id,
        assigned_to_emp_id=assigned_to_emp_id,
        client_id=client_id,
        start_date=start_date,
        end_date=end_date,
    )
    rows = []
    for t in tasks:
        rows.append(
            {
                "Task ID": t["id"],
                "Title": t["title"],
                "Client": t["client_name"],
                "Assignee": f"{t['assigned_to_name']} ({t['assigned_to_code']})",
                "Priority": t["priority"],
                "Status": t["status"],
                "Progress (%)": t["progress_percent"],
                "Overdue": "YES" if t["is_overdue"] else "NO",
                "Due Date/Time": t["due_datetime"] or "",
                "Completed At": t["completed_at"] or "",
                "Description": t["description"],
            }
        )

    df = pd.DataFrame(rows or [{
        "Task ID": "", "Title": "", "Client": "", "Assignee": "", "Priority": "",
        "Status": "", "Progress (%)": "", "Overdue": "", "Due Date/Time": "", "Completed At": "", "Description": ""
    }])
    filename_base = f"task_report_{current_tenant.slug}"

    if export_format == "csv":
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        return StreamingResponse(
            io.BytesIO(buf.getvalue().encode("utf-8")),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename_base}.csv"},
        )

    excel_buf = io.BytesIO()
    with pd.ExcelWriter(excel_buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Tasks Report", startrow=2)
        ws = writer.sheets["Tasks Report"]
        ws.merge_cells("A1:K1")
        ws["A1"] = f"{current_tenant.name} — Client & Task Report"
        ws["A1"].font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
        ws["A1"].fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
        ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    excel_buf.seek(0)
    return StreamingResponse(
        excel_buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename_base}.xlsx"},
    )


# -----------------------------------------------------------------------------
# Tasks CRUD, Reassign & Activity Endpoints
# -----------------------------------------------------------------------------
@router.get("")
def list_tasks(
    status_filter: Optional[str] = Query(None, alias="status"),
    priority: Optional[str] = Query(None),
    assigned_to_emp_id: Optional[int] = Query(None),
    client_id: Optional[int] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    overdue_only: bool = Query(False),
    search: Optional[str] = Query(None),
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    _, current_tenant = ctx
    svc = TaskService(db)
    tasks = svc.list_tasks(
        tenant_id=current_tenant.id,
        status_filter=status_filter,
        priority_filter=priority,
        assigned_to_emp_id=assigned_to_emp_id,
        client_id=client_id,
        start_date=start_date,
        end_date=end_date,
        overdue_only=overdue_only,
        search=search,
    )
    return {"status": "success", "tasks": tasks}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreatePayload,
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    current_user, current_tenant = ctx
    svc = TaskService(db)
    task = svc.create_task(
        tenant_id=current_tenant.id,
        creator_user_id=current_user.id,
        client_id=payload.client_id,
        assigned_to_emp_id=payload.assigned_to_emp_id,
        title=payload.title,
        description=payload.description,
        priority=payload.priority,
        due_datetime=payload.due_datetime,
    )
    return {"status": "success", "message": f"Task '{task['title']}' created.", "task": task}


@router.get("/{task_id}")
def get_task_detail(
    task_id: int,
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    _, current_tenant = ctx
    svc = TaskService(db)
    return {"status": "success", "task": svc.get_task_detail(current_tenant.id, task_id)}


@router.put("/{task_id}")
def update_task(
    task_id: int,
    payload: TaskUpdatePayload,
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    current_user, current_tenant = ctx
    svc = TaskService(db)
    task = svc.update_task_details(
        tenant_id=current_tenant.id,
        admin_user_id=current_user.id,
        task_id=task_id,
        title=payload.title,
        description=payload.description,
        priority=payload.priority,
        due_datetime=payload.due_datetime,
        client_id=payload.client_id,
        remark=payload.remark,
    )
    return {"status": "success", "message": "Task updated.", "task": task}


@router.post("/{task_id}/reassign")
def reassign_task(
    task_id: int,
    payload: TaskReassignPayload,
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    current_user, current_tenant = ctx
    svc = TaskService(db)
    task = svc.reassign_task(
        tenant_id=current_tenant.id,
        admin_user_id=current_user.id,
        task_id=task_id,
        new_emp_id=payload.new_emp_id,
        remark=payload.remark,
    )
    return {
        "status": "success",
        "message": f"Task reassigned to {task['assigned_to_name']}.",
        "task": task,
    }


@router.delete("/{task_id}")
def delete_task(
    task_id: int,
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    current_user, current_tenant = ctx
    svc = TaskService(db)
    deleted = svc.delete_task(
        tenant_id=current_tenant.id,
        admin_user_id=current_user.id,
        task_id=task_id,
    )
    return {
        "status": "success",
        "message": f"Task '{deleted['title']}' deleted.",
        "deleted_task": deleted,
    }


@router.post("/{task_id}/activity")
@router.patch("/{task_id}/activity")
def admin_update_task_activity(
    task_id: int,
    payload: TaskActivityPayload,
    ctx=Depends(_require_corporate_admin),
    db: Session = Depends(get_db),
):
    current_user, current_tenant = ctx
    svc = TaskService(db)
    task = svc.get_task_detail(current_tenant.id, task_id)
    from src.database.models import Task as TaskModel
    task_row = db.query(TaskModel).filter(TaskModel.id == task["id"], TaskModel.tenant_id == current_tenant.id).first()
    updated = svc.apply_progress_and_status(
        tenant_id=current_tenant.id,
        task=task_row,
        actor_id=current_user.id,
        actor_role="admin",
        status_value=payload.status,
        progress_percent=payload.progress_percent,
        remark=payload.remark,
    )
    return {"status": "success", "message": "Task progress updated.", "task": updated}
