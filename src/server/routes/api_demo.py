"""
Free Demo Self-Service Provisioning API with AWS SES SMTP Integration.
Provides OTP generation, verification, and automated 7-day Pro Edition corporate tenant provisioning.
"""

import os
import re
import json
import time
import uuid
import secrets
import logging
from datetime import timedelta
from typing import Optional, Dict, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from src.config import DATA_DIR
from src.database.session import (
    get_db,
    seed_default_leave_types,
    seed_default_salary_components,
)
from src.database.models import (
    Tenant,
    SystemBranding,
    User,
    AuditLog,
    CompanyLocation,
)
from src.utils.auth_utils import hash_password, verify_password
from src.server.rbac_middleware import create_access_token
from src.utils.timezone import get_ist_now
from src.utils.email import (
    send_otp_email,
    send_demo_welcome_email,
    send_contact_inquiry_notification_email,
    send_trial_registration_notification_email,
)
from src.utils.rate_limit import PersistentRateLimiter, get_client_ip

logger = logging.getLogger("api_demo")

router = APIRouter(prefix="/api/v1/demo", tags=["Free Demo Self-Service"])
contact_router = APIRouter(prefix="/api/v1", tags=["Public Contact"])

# In-memory OTP store: email.lower() -> {otp_hash, name, company_name, mobile, created_at, attempts}
_OTP_STORE: Dict[str, Dict[str, Any]] = {}

_LIMITER = PersistentRateLimiter()

MAX_OTP_PER_WINDOW = 3
RATE_WINDOW_SECONDS = 600   # 10 minutes
MAX_OTP_PER_HOUR = 8
HOUR_WINDOW_SECONDS = 3600
OTP_COOLDOWN_SECONDS = 45
OTP_TTL_SECONDS = 600       # 10 minutes
MAX_OTP_ATTEMPTS = 5

MAX_CONTACT_PER_WINDOW = 3


EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


# =========================================================================
# Request & Response Schemas
# =========================================================================
class DemoOtpRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    company_name: str = Field(..., min_length=2, max_length=120)
    mobile: str = Field(..., min_length=7, max_length=20)
    email: str = Field(..., min_length=5, max_length=150)
    website: Optional[str] = Field(default="", max_length=200)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        v_clean = v.strip().lower()
        if not EMAIL_REGEX.match(v_clean):
            raise ValueError("Invalid email address format")
        return v_clean


class ContactInquiryRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    company_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=150)
    phone: str = Field(..., min_length=7, max_length=20)
    edition: str = Field(default="Pro", max_length=40)
    message: Optional[str] = Field(default="", max_length=1500)
    website: Optional[str] = Field(default="", max_length=200)

    @field_validator("email")
    @classmethod
    def validate_contact_email(cls, v: str) -> str:
        v_clean = v.strip().lower()
        if not EMAIL_REGEX.match(v_clean):
            raise ValueError("Invalid email address format")
        return v_clean


class DemoVerifyRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=150)
    otp: str = Field(..., min_length=4, max_length=10)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        v_clean = v.strip().lower()
        if not EMAIL_REGEX.match(v_clean):
            raise ValueError("Invalid email address format")
        return v_clean


def _generate_clean_slug(company_name: str, db: Session) -> str:
    """Generates an alphanumeric URL slug for the tenant with collision avoidance."""
    clean = re.sub(r"[^a-zA-Z0-9]+", "-", company_name).strip("-").lower()
    base_slug = clean[:32] if clean else "demo-company"
    slug = base_slug

    suffix = 1
    while True:
        exists = db.query(Tenant).filter(Tenant.slug == slug).first()
        if not exists:
            return slug
        suffix_str = secrets.token_hex(2)
        slug = f"{base_slug[:28]}-{suffix_str}"
        suffix += 1


# =========================================================================
# Endpoints
# =========================================================================
@router.post("/request-otp")
def request_demo_otp(payload: DemoOtpRequest, request: Request):
    """
    Validates user contact info, enforces honeypot + persistent rate limits/cooldown,
    generates a 6-digit OTP, and dispatches it via AWS SES SMTP.
    """
    if payload.website and payload.website.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to process request.",
        )

    client_ip = get_client_ip(request)
    clean_email = payload.email.strip().lower()
    clean_name = payload.name.strip()
    clean_company = payload.company_name.strip()
    clean_mobile = payload.mobile.strip()

    ip_key = f"otp_ip:{client_ip}"
    email_key = f"otp_email:{clean_email}"

    wait_sec = _LIMITER.check_cooldown(email_key, OTP_COOLDOWN_SECONDS)
    if wait_sec > 0:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {wait_sec}s before requesting a new verification code.",
        )

    if (
        _LIMITER.is_rate_limited(ip_key, MAX_OTP_PER_WINDOW, RATE_WINDOW_SECONDS)
        or _LIMITER.is_rate_limited(email_key, MAX_OTP_PER_WINDOW, RATE_WINDOW_SECONDS)
        or _LIMITER.is_rate_limited(ip_key, MAX_OTP_PER_HOUR, HOUR_WINDOW_SECONDS)
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many trial requests. Please wait a few minutes before trying again.",
        )

    # Generate 6-digit cryptographic OTP
    otp_code = f"{secrets.randbelow(900000) + 100000}"
    otp_hash = hash_password(otp_code)

    _OTP_STORE[clean_email] = {
        "otp_hash": otp_hash,
        "name": clean_name,
        "company_name": clean_company,
        "mobile": clean_mobile,
        "created_at": time.time(),
        "attempts": 0,
    }

    _LIMITER.record_hit(ip_key, HOUR_WINDOW_SECONDS)
    _LIMITER.record_hit(email_key, HOUR_WINDOW_SECONDS)

    # Dispatch OTP via AWS SES
    email_sent = send_otp_email(to_email=clean_email, recipient_name=clean_name, otp_code=otp_code)
    if not email_sent:
        logger.warning(f"AWS SES SMTP dispatch returned false for {clean_email}. Stored OTP in memory.")

    return {
        "status": "success",
        "message": f"A 6-digit verification code has been sent to {clean_email}. It expires in 10 minutes.",
        "email": clean_email,
    }


@router.post("/verify-and-provision")
def verify_otp_and_provision(
    payload: DemoVerifyRequest,
    response: Response,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Verifies the submitted 6-digit OTP, programmatically provisions a 7-day Pro Edition
    corporate tenant with complete master structures, seeds initial admin user,
    dispatches credentials email, and sets session cookies for instant seamless access.
    """
    clean_email = payload.email.strip().lower()
    submitted_otp = payload.otp.strip()

    record = _OTP_STORE.get(clean_email)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No verification code found or session expired. Please request a new code.",
        )

    # Check expiration (10 mins)
    if time.time() - record["created_at"] > OTP_TTL_SECONDS:
        _OTP_STORE.pop(clean_email, None)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification code has expired. Please request a new code.",
        )

    # Check max failed attempts
    if record["attempts"] >= MAX_OTP_ATTEMPTS:
        _OTP_STORE.pop(clean_email, None)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Too many invalid verification attempts. Please request a new code.",
        )

    # Verify password hash of OTP
    if not verify_password(submitted_otp, record["otp_hash"]):
        record["attempts"] += 1
        remaining = MAX_OTP_ATTEMPTS - record["attempts"]
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid verification code. {remaining} attempt(s) remaining.",
        )

    # OTP is verified successfully! Proceed to automated tenant provisioning
    name = record["name"]
    company_name = record["company_name"]
    mobile = record["mobile"]

    # 1. Create Tenant (Corporate, Pro Plan, 7-day trial)
    tenant_slug = _generate_clean_slug(company_name, db)
    now_ist = get_ist_now()
    expires_at = now_ist + timedelta(days=7)

    tenant_uuid = str(uuid.uuid4())
    admin_token = secrets.token_urlsafe(32)
    onboarding_token = secrets.token_urlsafe(32)
    attendance_slug = secrets.token_urlsafe(24)

    new_tenant = Tenant(
        uuid=tenant_uuid,
        slug=tenant_slug,
        name=company_name,
        contact_email=clean_email,
        is_active=True,
        is_deleted=False,
        tenant_type="corporate",
        subscription_plan="PRO",
        subscription_status="ACTIVE",
        subscription_expires_at=expires_at,
        max_face_encodings=999999,
        max_nodes=9999,
        admin_token=admin_token,
        onboarding_token=onboarding_token,
        attendance_slug=attendance_slug,
    )
    db.add(new_tenant)
    db.flush()

    # 2. Create System Branding (Corporate Hub, Royal Blue Accent)
    branding = SystemBranding(
        tenant_id=new_tenant.id,
        institution_name=company_name,
        short_code=tenant_slug[:10].upper(),
        tagline=f"Face Recognition Employee Management - {company_name}",
        primary_accent_color="#2563eb",
        header_badge_text="Corporate Hub",
        cooldown_minutes=60,
        enable_anti_spoofing=False,
        liveness_mode="off",
        enable_self_attendance=True,
    )
    db.add(branding)

    # 3. Seed Corporate Master Structures
    # Primary Branch Location
    primary_location = CompanyLocation(
        tenant_id=new_tenant.id,
        name="Main Branch / Head Office",
        code="HQ",
        city="Ahmedabad",
        state="Gujarat",
        address="Commercial Center",
        contact_number=mobile,
        is_active=True,
    )
    db.add(primary_location)

    # Master Leave Types & Indian Salary Components
    seed_default_leave_types(db, new_tenant.id)
    seed_default_salary_components(db, new_tenant.id)

    # 4. Create Initial Administrator User
    raw_admin_password = secrets.token_urlsafe(8)
    admin_username = f"admin_{tenant_slug[:12]}"
    # Ensure username is unique
    user_check = db.query(User).filter(User.username == admin_username, User.tenant_id == new_tenant.id).first()
    if user_check:
        admin_username = f"admin_{secrets.token_hex(3)}"

    admin_user = User(
        tenant_id=new_tenant.id,
        username=admin_username,
        email=clean_email,
        password_hash=hash_password(raw_admin_password),
        role="TENANT_ADMIN",
        full_name=name,
        phone_number=mobile,
        is_active=True,
        last_login_at=now_ist,
    )
    db.add(admin_user)

    # 5. Audit Log Entry
    audit = AuditLog(
        tenant_id=new_tenant.id,
        user_id=None,
        actor_name=name,
        actor_role="SELF_SERVICE_REGISTRATION",
        action_type="DEMO_TENANT_PROVISIONED",
        target_type="TENANT",
        target_id=str(new_tenant.id),
        description=f"Self-service Free Demo provisioned: '{company_name}' ({tenant_slug}) on PRO Edition (7-day trial).",
        ip_address=request.client.host if request.client else None,
    )
    db.add(audit)
    db.commit()

    # Clear OTP entry from cache
    _OTP_STORE.pop(clean_email, None)

    # 6. Generate Credential-Based Admin Login URL
    base_host = request.headers.get("host") or "localhost:8000"
    scheme = "https" if "curiosityhub.co.in" in base_host else request.url.scheme
    admin_login_url = f"{scheme}://{base_host}/login/{new_tenant.slug}"
    expires_str = expires_at.strftime("%d-%b-%Y %I:%M %p IST")

    # 7. Dispatch Welcome Credentials Email
    try:
        welcome_sent = send_demo_welcome_email(
            to_email=clean_email,
            recipient_name=name,
            company_name=company_name,
            portal_url=admin_login_url,
            username=admin_username,
            password=raw_admin_password,
            expires_at_str=expires_str,
        )
        if not welcome_sent:
            logger.error(f"Welcome credentials email failed for '{clean_email}' (SMTP returned False).")
    except Exception as e:
        logger.error(f"Error dispatching welcome credentials email: {e}", exc_info=True)

    # 7b. Notify Curiosity HUB Admin Inbox on New Free Trial Signup (non-fatal)
    hostname = (request.url.hostname or "").lower()
    trial_ts_str = now_ist.strftime("%d-%b-%Y %I:%M:%S %p IST")
    if hostname != "testserver" and os.getenv("DISABLE_OUTBOUND_EMAILS") != "1":
        try:
            trial_sent = send_trial_registration_notification_email(
                admin_name=name,
                email=clean_email,
                phone=mobile,
                company_name=company_name,
                tenant_slug=new_tenant.slug,
                expires_at_str=expires_str,
                timestamp_str=trial_ts_str,
            )
            if not trial_sent:
                logger.error(f"Trial admin notification email failed for '{new_tenant.slug}' (SMTP returned False).")
        except Exception as exc:
            logger.error(f"Trial admin notification email error: {exc}", exc_info=True)
    else:
        logger.info(f"[TESTSERVER TRIAL LOGGED] {company_name} ({new_tenant.slug}) <{clean_email}> (outbound email disabled)")

    # 8. Create Access Token & Set Authentication Cookies for Instant Seamless Access
    token = create_access_token(
        user_id=admin_user.id,
        role=admin_user.role,
        tenant_id=new_tenant.id,
        username=admin_user.username,
    )

    response.set_cookie("access_token", token, httponly=True, max_age=86400, path="/")
    response.set_cookie("active_role", admin_user.role, httponly=False, max_age=86400, path="/")
    response.set_cookie("active_tenant_id", str(new_tenant.id), httponly=False, max_age=86400, path="/")

    return {
        "status": "success",
        "message": f"Welcome to Curiosity HUB! Your 7-day Pro Edition demo portal for '{company_name}' is live.",
        "tenant": {
            "id": new_tenant.id,
            "slug": new_tenant.slug,
            "name": new_tenant.name,
            "edition": "PRO",
            "expires_at": expires_str,
        },
        "credentials": {
            "username": admin_username,
            "password": raw_admin_password,
        },
        "login_url": f"/login/{new_tenant.slug}",
        "portal_url": f"/portal/{new_tenant.slug}",
        "redirect_url": "/dashboard",
    }


@contact_router.post("/contact")
def submit_contact_inquiry(payload: ContactInquiryRequest, request: Request):
    """
    Receives public Contact Us inquiries with honeypot + persistent rate limiting.
    Saves to data/contact_inquiries.jsonl without mutating core database schema,
    and dispatches notification email in production hosts (skipped on localhost tests).
    """
    if payload.website and payload.website.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to process request.",
        )

    client_ip = get_client_ip(request)
    ip_key = f"contact_ip:{client_ip}"
    if _LIMITER.is_rate_limited(ip_key, MAX_CONTACT_PER_WINDOW, RATE_WINDOW_SECONDS):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many inquiries sent recently. Please message us on WhatsApp (+91 8866868245) or try again shortly.",
        )

    now_ist = get_ist_now()
    clean_name = payload.name.strip()
    clean_company = payload.company_name.strip()
    clean_email = payload.email.strip().lower()
    clean_phone = payload.phone.strip()
    clean_edition = (payload.edition or "Pro").strip()
    clean_msg = (payload.message or "").strip()

    entry = {
        "timestamp_ist": now_ist.strftime("%Y-%m-%d %H:%M:%S"),
        "ip": client_ip,
        "name": clean_name,
        "company_name": clean_company,
        "email": clean_email,
        "phone": clean_phone,
        "edition": clean_edition,
        "message": clean_msg,
    }
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    log_path = DATA_DIR / "contact_inquiries.jsonl"
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    _LIMITER.record_hit(ip_key, HOUR_WINDOW_SECONDS)

    hostname = (request.url.hostname or "").lower()
    if hostname != "testserver" and os.getenv("DISABLE_OUTBOUND_EMAILS") != "1":
        try:
            inquiry_sent = send_contact_inquiry_notification_email(
                name=clean_name,
                company_name=clean_company,
                email=clean_email,
                phone=clean_phone,
                edition=clean_edition,
                message=clean_msg,
                timestamp_str=now_ist.strftime("%d-%b-%Y %I:%M:%S %p IST"),
            )
            if not inquiry_sent:
                logger.error(f"Contact inquiry email failed for '{clean_company}' <{clean_email}> (SMTP returned False).")
        except Exception as exc:
            logger.error(f"Contact email dispatch error: {exc}", exc_info=True)
    else:
        logger.info(f"[TESTSERVER INQUIRY LOGGED] {clean_company} <{clean_email}> (outbound email disabled)")

    wa_text = (
        f"Hello Curiosity HUB, I am {clean_name} from {clean_company} "
        f"(Email: {clean_email}, Phone: {clean_phone}). Edition: {clean_edition}."
        + (f" Notes: {clean_msg}" if clean_msg else "")
    )
    return {
        "status": "success",
        "message": f"Thank you, {clean_name}. Your inquiry for {clean_company} has been recorded.",
        "whatsapp_url": f"https://wa.me/918866868245?text={quote(wa_text)}",
    }
