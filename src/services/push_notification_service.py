"""
Firebase Cloud Messaging (FCM) Push Notification Service.
Handles tenant-isolated mobile device token storage and non-blocking task notification dispatch.
"""

import logging
import os
import threading
from pathlib import Path
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from src.database.models import EmployeeDeviceToken, Tenant
from src.database.session import SessionLocal
from src.utils.timezone import get_ist_now

logger = logging.getLogger("push_notification_service")

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_CREDENTIALS_CANDIDATES = [
    BASE_DIR / "data" / "firebase-service-account.json",
    BASE_DIR / "firebase-service-account.json",
]

_firebase_lock = threading.Lock()
_firebase_app = None
_missing_creds_warned = False


def _resolve_credentials_path() -> Optional[Path]:
    env_path = (os.getenv("FIREBASE_CREDENTIALS_PATH") or "").strip()
    if env_path:
        p = Path(env_path)
        if not p.is_absolute():
            p = BASE_DIR / p
        if p.is_file():
            return p

    for candidate in DEFAULT_CREDENTIALS_CANDIDATES:
        if candidate.is_file():
            return candidate

    for folder in (BASE_DIR / "data", BASE_DIR):
        if folder.is_dir():
            for match in sorted(folder.glob("*firebase*adminsdk*.json")):
                if match.is_file():
                    return match
    return None


def _ensure_firebase_initialized():
    global _firebase_app, _missing_creds_warned
    if _firebase_app is not None:
        return _firebase_app

    with _firebase_lock:
        if _firebase_app is not None:
            return _firebase_app
        try:
            import firebase_admin
            from firebase_admin import credentials
        except ImportError:
            if not _missing_creds_warned:
                logger.warning("firebase-admin package is not installed; mobile push notifications disabled.")
                _missing_creds_warned = True
            return None

        if firebase_admin._apps:
            _firebase_app = firebase_admin.get_app()
            return _firebase_app

        cred_path = _resolve_credentials_path()
        if not cred_path:
            if not _missing_creds_warned:
                logger.warning(
                    "Firebase service account JSON not found (expected data/firebase-service-account.json or FIREBASE_CREDENTIALS_PATH). Push notifications will be skipped safely."
                )
                _missing_creds_warned = True
            return None

        try:
            cred = credentials.Certificate(str(cred_path))
            _firebase_app = firebase_admin.initialize_app(cred)
            logger.info(f"Firebase Admin SDK initialized from {cred_path.name}.")
            return _firebase_app
        except Exception as exc:
            logger.error(f"Failed to initialize Firebase Admin SDK: {exc}")
            return None


def register_employee_device_token(
    db: Session,
    tenant_id: int,
    student_id: int,
    fcm_token: str,
    platform: str = "android",
) -> EmployeeDeviceToken:
    """
    Registers or refreshes an employee's FCM device token within their tenant scope.
    Reassigns ownership cleanly if the same device token was previously linked to another user.
    """
    clean_token = (fcm_token or "").strip()
    if not clean_token:
        raise ValueError("fcm_token cannot be empty.")

    clean_platform = (platform or "android").strip().lower()[:30] or "android"
    now = get_ist_now()

    # Deactivate token on any other employee record to avoid cross-account pushes on shared phones
    (
        db.query(EmployeeDeviceToken)
        .filter(
            EmployeeDeviceToken.fcm_token == clean_token,
            EmployeeDeviceToken.student_id != student_id,
            EmployeeDeviceToken.is_active == True,
        )
        .update({"is_active": False, "updated_at": now}, synchronize_session=False)
    )

    existing = (
        db.query(EmployeeDeviceToken)
        .filter(
            EmployeeDeviceToken.tenant_id == tenant_id,
            EmployeeDeviceToken.student_id == student_id,
            EmployeeDeviceToken.fcm_token == clean_token,
        )
        .first()
    )
    if existing:
        existing.is_active = True
        existing.platform = clean_platform
        existing.updated_at = now
        db.commit()
        db.refresh(existing)
        return existing

    row = EmployeeDeviceToken(
        tenant_id=tenant_id,
        student_id=student_id,
        fcm_token=clean_token,
        platform=clean_platform,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def unregister_employee_device_token(
    db: Session,
    tenant_id: int,
    student_id: int,
    fcm_token: Optional[str] = None,
) -> int:
    """
    Marks device token(s) inactive when an employee logs out.
    """
    now = get_ist_now()
    query = db.query(EmployeeDeviceToken).filter(
        EmployeeDeviceToken.tenant_id == tenant_id,
        EmployeeDeviceToken.student_id == student_id,
        EmployeeDeviceToken.is_active == True,
    )
    if fcm_token and fcm_token.strip():
        query = query.filter(EmployeeDeviceToken.fcm_token == fcm_token.strip())

    updated = query.update({"is_active": False, "updated_at": now}, synchronize_session=False)
    db.commit()
    return int(updated or 0)


def _deactivate_invalid_tokens(tokens: List[str]) -> None:
    if not tokens:
        return
    try:
        with SessionLocal() as db:
            db.query(EmployeeDeviceToken).filter(
                EmployeeDeviceToken.fcm_token.in_(tokens)
            ).update({"is_active": False, "updated_at": get_ist_now()}, synchronize_session=False)
            db.commit()
    except Exception as exc:
        logger.warning(f"Could not deactivate invalid FCM tokens: {exc}")


def _send_multicast_worker(tokens: List[str], title: str, body: str, data: Dict[str, str]) -> None:
    app = _ensure_firebase_initialized()
    if app is None:
        return

    try:
        from firebase_admin import messaging

        msg = messaging.MulticastMessage(
            tokens=tokens,
            notification=messaging.Notification(title=title, body=body),
            android=messaging.AndroidConfig(
                priority="high",
                notification=messaging.AndroidNotification(
                    channel_id="task_updates_channel",
                    sound="default",
                    click_action="FLUTTER_NOTIFICATION_CLICK",
                ),
            ),
            data=data,
        )
        batch_resp = messaging.send_each_for_multicast(msg, app=app)
        invalid_tokens: List[str] = []
        for idx, resp in enumerate(batch_resp.responses):
            if not resp.success and resp.exception is not None:
                err_code = str(getattr(resp.exception, "code", "") or resp.exception).upper()
                logger.warning(f"FCM delivery failure for token[{idx}]: {resp.exception}")
                if "UNREGISTERED" in err_code or "NOT_FOUND" in err_code or "INVALID_ARGUMENT" in err_code:
                    invalid_tokens.append(tokens[idx])
        if invalid_tokens:
            _deactivate_invalid_tokens(invalid_tokens)
    except Exception as exc:
        logger.error(f"FCM multicast dispatch error: {exc}")


def dispatch_task_notification(
    db: Session,
    tenant_id: int,
    student_id: Optional[int],
    event_type: str,
    task_id: int,
    title: str,
    body: str,
    extra_data: Optional[Dict[str, str]] = None,
) -> bool:
    """
    Non-blocking helper to dispatch a task push notification to an employee's registered devices.
    Strictly enforces Pro edition gating (tenant.has_task_management) and never raises on error.
    """
    if not student_id:
        return False

    try:
        tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
        if not tenant or not tenant.has_task_management:
            return False

        token_rows = (
            db.query(EmployeeDeviceToken.fcm_token)
            .filter(
                EmployeeDeviceToken.tenant_id == tenant_id,
                EmployeeDeviceToken.student_id == student_id,
                EmployeeDeviceToken.is_active == True,
            )
            .all()
        )
        tokens = list(dict.fromkeys([r[0] for r in token_rows if r and r[0]]))
        if not tokens:
            return False

        payload_data: Dict[str, str] = {
            "type": str(event_type),
            "task_id": str(task_id),
            "tenant_id": str(tenant_id),
            "title": str(title),
            "body": str(body),
            "click_action": "FLUTTER_NOTIFICATION_CLICK",
        }
        if extra_data:
            for k, v in extra_data.items():
                if v is not None:
                    payload_data[str(k)] = str(v)

        t = threading.Thread(
            target=_send_multicast_worker,
            args=(tokens, title, body, payload_data),
            daemon=True,
        )
        t.start()
        return True
    except Exception as exc:
        logger.error(f"Non-blocking task notification dispatch error: {exc}")
        return False
