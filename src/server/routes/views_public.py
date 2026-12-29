from pathlib import Path
from fastapi import APIRouter, Request, Depends, Response
from fastapi.responses import HTMLResponse, RedirectResponse, PlainTextResponse
from sqlalchemy.orm import Session

from src.database.models import Tenant, User, Student
from src.database.session import get_db
from src.server.tenant_middleware import get_current_tenant
from src.server.rbac_middleware import get_current_user_optional
from src.server.services.view_service import (
    render_template,
    get_branding_dict,
    get_all_active_tenants,
    check_employee_portal_redirect,
)
from src.server.services import seo_service

router = APIRouter(include_in_schema=False)


@router.get("/robots.txt", response_class=PlainTextResponse)
def robots_txt():
    """Technical SEO robots.txt file with dynamic rules from Super Admin SEO Hub."""
    return PlainTextResponse(content=seo_service.get_robots_txt(), media_type="text/plain")


@router.get("/sitemap.xml")
def sitemap_xml():
    """Technical SEO sitemap.xml file dynamically generated with search priority."""
    return Response(content=seo_service.get_sitemap_xml(), media_type="application/xml")



@router.get("/", response_class=HTMLResponse)
def page_landing(
    request: Request,
    db: Session = Depends(get_db),
    fallback_tenant: Tenant = Depends(get_current_tenant),
):
    """
    Public Enterprise Marketing & Product Showcase Landing Page.
    Unauthenticated visitors see the marketing showcase.
    Authenticated users are redirected to their active dashboard/portal,
    unless ?view=landing is explicitly requested.
    """
    view_mode = request.query_params.get("view")
    if view_mode != "landing":
        emp_redirect = check_employee_portal_redirect(request, db)
        if emp_redirect:
            return emp_redirect

    current_user = get_current_user_optional(request, db)

    if current_user and view_mode != "landing":
        if current_user.role == "TEACHER":
            return RedirectResponse(url="/teacher-portal", status_code=303)
        if current_user.role in ["STUDENT", "EMPLOYEE"]:
            return RedirectResponse(url="/logs", status_code=303)
        from src.server.routes.views_dashboard import page_dashboard
        return page_dashboard(request=request, db=db, fallback_tenant=fallback_tenant)

    all_tenants = get_all_active_tenants(db)
    branding = {
        "institution_name": "Curiosity HUB",
        "short_code": "CURIOSITY-HUB",
        "tagline": "AI Biometric Attendance & Employee Management SaaS Platform",
        "primary_accent_color": "#c2410c",
        "header_badge_text": "Enterprise SaaS Platform",
    }

    seo_config = seo_service.get_seo_settings()
    return render_template(
        request,
        "landing.html",
        {
            "page_title": "Curiosity HUB — Face Recognition Attendance System & Payroll India",
            "page_description": "Stop proxy attendance without buying biometric machines. Face attendance, geofencing attendance app, leave management software, and payroll software for Indian businesses.",
            "canonical_path": "/",
            "active_page": "landing",
            "branding": branding,
            "seo": seo_config,
            "all_tenants": all_tenants,
            "current_user": current_user.to_dict() if current_user else None,
        },
    )


@router.get("/demo-login", response_class=HTMLResponse)
@router.get("/demo", response_class=HTMLResponse)
def page_demo_login(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Super Admin Demo Role-Switching Portal & Sandbox.
    Provides standard system layout with 1-click test login into any system role and tenant.
    """
    tenants = db.query(Tenant).filter(Tenant.is_deleted == False).order_by(Tenant.id.asc()).all()
    tenant_cards = []

    for t in tenants:
        t_type = (t.tenant_type or "educational").lower()
        is_corp = t_type in ["corporate", "company", "enterprise"]
        t_branding = get_branding_dict(db, t.id)
        
        users_list = []
        # Admin user
        t_admin = db.query(User).filter(User.tenant_id == t.id, User.role == "TENANT_ADMIN", User.is_active == True).first()
        if t_admin:
            users_list.append({
                "role": "TENANT_ADMIN",
                "role_name": "Tenant Administrator",
                "username": t_admin.username,
                "full_name": t_admin.full_name,
                "icon": "fa-user-shield",
                "badge_class": "badge-primary",
            })

        if is_corp:
            emp = db.query(Student).filter(Student.tenant_id == t.id, Student.is_active == True).first()
            if emp:
                users_list.append({
                    "role": "EMPLOYEE",
                    "role_name": "Employee Demo",
                    "username": emp.roll_number or str(emp.id),
                    "full_name": emp.name,
                    "icon": "fa-id-badge",
                    "badge_class": "badge-emerald",
                })
        else:
            teach = db.query(User).filter(User.tenant_id == t.id, User.role == "TEACHER", User.is_active == True).first()
            if teach:
                users_list.append({
                    "role": "TEACHER",
                    "role_name": "Teacher / Faculty",
                    "username": teach.username,
                    "full_name": teach.full_name,
                    "icon": "fa-chalkboard-user",
                    "badge_class": "badge-emerald",
                })
            stud = db.query(User).filter(User.tenant_id == t.id, User.role == "STUDENT", User.is_active == True).first()
            if stud:
                users_list.append({
                    "role": "STUDENT",
                    "role_name": "Student",
                    "username": stud.username,
                    "full_name": stud.full_name,
                    "icon": "fa-user-graduate",
                    "badge_class": "badge-cyan",
                })

        tenant_cards.append({
            "tenant": t.to_dict(),
            "branding": t_branding,
            "is_corporate": is_corp,
            "users": users_list,
            "login_url": f"/portal/{t.slug}",
        })

    super_admin_user = db.query(User).filter(User.role == "SUPER_ADMIN", User.is_active == True).first()

    return render_template(
        request,
        "demo_login.html",
        {
            "page_title": "Demo Sandbox & Role Switcher - Face Recognition Attendance System",
            "active_page": "demo",
            "super_admin": super_admin_user.to_dict() if super_admin_user else None,
            "tenant_cards": tenant_cards,
            "branding": {
                "institution_name": "Face Recognition - Attendance System",
                "tagline": "Super Admin Sandbox & Multi-Role Testing Portal",
                "primary_accent_color": "#c2410c",
            },
        },
    )


# =========================================================================
# TARGETED HIGH-INTENT SAAS LANDING & RESOURCE HUB ROUTES
# =========================================================================

def _get_public_page_context(request: Request, db: Session, active_page: str, page_title: str, page_description: str = "", canonical_path: str = "/"):
    """Helper to assemble shared branding, SEO, tenants and session context."""
    all_tenants = get_all_active_tenants(db)
    branding = {
        "institution_name": "Curiosity HUB",
        "short_code": "CURIOSITY-HUB",
        "tagline": "Face Attendance, Leave & Payroll SaaS",
        "primary_accent_color": "#2563eb",
        "header_badge_text": "Enterprise SaaS Platform",
    }
    seo_config = seo_service.get_seo_settings()
    current_user = get_current_user_optional(request, db)
    return {
        "page_title": page_title,
        "page_description": page_description or seo_config.get("meta_description", ""),
        "canonical_path": canonical_path,
        "active_page": active_page,
        "branding": branding,
        "seo": seo_config,
        "all_tenants": all_tenants,
        "current_user": current_user.to_dict() if current_user else None,
    }


@router.get("/free-trial", response_class=HTMLResponse)
def page_free_trial(request: Request, db: Session = Depends(get_db)):
    """Dedicated 7-day Pro Edition free trial signup and email OTP verification page."""
    ctx = _get_public_page_context(
        request, db,
        active_page="free_trial",
        page_title="Start Free Trial — Face Recognition Attendance System | Curiosity HUB",
        page_description="Start a 7-day free Pro Edition trial. Set up Face Attendance, Branch GPS Geofencing, Leave Management, and Payroll & Payslips in minutes.",
        canonical_path="/free-trial",
    )
    return render_template(request, "free_trial.html", ctx)


@router.get("/mobile-app", response_class=HTMLResponse)
def page_mobile_app(request: Request, db: Session = Depends(get_db)):
    """Dedicated page for the Biometric Attendance System Android app on Google Play."""
    ctx = _get_public_page_context(
        request, db,
        active_page="mobile_app",
        page_title="Geofencing Attendance App for Android — Biometric Attendance System",
        page_description="Download Biometric Attendance System on Google Play. Mark Face Attendance with optional Branch GPS Geofencing, apply for leave, and view salary summaries.",
        canonical_path="/mobile-app",
    )
    return render_template(request, "mobile_app.html", ctx)


@router.get("/help", response_class=HTMLResponse)
def page_help_manual(request: Request, db: Session = Depends(get_db)):
    """Searchable user manual for Admin, HR/Payroll, and Employee roles."""
    ctx = _get_public_page_context(
        request, db,
        active_page="help",
        page_title="Help & User Manual — Admin, HR & Employee Guide",
        page_description="Find setup steps, Android app instructions, and quick fixes for Curiosity HUB Admins, HR teams, and Employees.",
        canonical_path="/help",
    )
    return render_template(request, "help.html", ctx)


@router.get("/technology", response_class=HTMLResponse)
def page_technology(request: Request, db: Session = Depends(get_db)):
    """Technical architecture overview for IT and security reviewers."""
    ctx = _get_public_page_context(
        request, db,
        active_page="technology",
        page_title="Technology & Security — Face Attendance Architecture | Curiosity HUB",
        page_description="Technical architecture for IT and security teams covering face embeddings, optional anti-spoofing checks, Branch GPS Geofencing, and tenant isolation.",
        canonical_path="/technology",
    )
    return render_template(request, "technology.html", ctx)


@router.get("/cloud-face-recognition-attendance", response_class=HTMLResponse)
def page_cloud_face_attendance(request: Request, db: Session = Depends(get_db)):
    """Dedicated landing page for Cloud Face Recognition Attendance System."""
    ctx = _get_public_page_context(
        request, db,
        active_page="cloud_face_attendance",
        page_title="Face Recognition Attendance System | Curiosity HUB",
        page_description="Stop proxy attendance with our face recognition attendance system. Works on Android phones and office webcams without fingerprint hardware.",
        canonical_path="/cloud-face-recognition-attendance",
    )
    return render_template(request, "cloud_face_attendance.html", ctx)


@router.get("/tablet-mobile-attendance-kiosk", response_class=HTMLResponse)
def page_tablet_mobile_kiosk(request: Request, db: Session = Depends(get_db)):
    """Dedicated landing page for Tablet & Mobile Attendance Kiosk Software."""
    ctx = _get_public_page_context(
        request, db,
        active_page="tablet_mobile_kiosk",
        page_title="Android Tablet & Phone Attendance Software | Curiosity HUB",
        page_description="Use existing Android phones, tablets, or office webcams as a face attendance check-in terminal with no fingerprint hardware.",
        canonical_path="/tablet-mobile-attendance-kiosk",
    )
    return render_template(request, "tablet_mobile_kiosk.html", ctx)


@router.get("/zero-hardware-time-tracking", response_class=HTMLResponse)
def page_zero_hardware_time_tracking(request: Request, db: Session = Depends(get_db)):
    """Dedicated landing page for Zero-Hardware Time Tracking Software."""
    ctx = _get_public_page_context(
        request, db,
        active_page="zero_hardware_time_tracking",
        page_title="Zero-Hardware Time Tracking Software | Curiosity HUB",
        page_description="Track shifts, grace windows, and work hours without buying fingerprint hardware. Powered by Face Attendance on Android and office webcams.",
        canonical_path="/zero-hardware-time-tracking",
    )
    return render_template(request, "zero_hardware_time_tracking.html", ctx)


@router.get("/leave-management-software", response_class=HTMLResponse)
def page_leave_management_product(request: Request, db: Session = Depends(get_db)):
    """Dedicated product page for Leave Management Software."""
    ctx = _get_public_page_context(
        request, db,
        active_page="leave_management_product",
        page_title="Leave Management Software India | Curiosity HUB",
        page_description="Leave management software built for Indian April-to-March financial years. Track Casual, Medical, and Earned balances plus approvals and payroll sync.",
        canonical_path="/leave-management-software",
    )
    return render_template(request, "leave_management_product.html", ctx)


@router.get("/automated-payroll-software", response_class=HTMLResponse)
def page_automated_payroll_product(request: Request, db: Session = Depends(get_db)):
    """Dedicated product page for Automated Payroll Software."""
    ctx = _get_public_page_context(
        request, db,
        active_page="automated_payroll_product",
        page_title="Attendance and Payroll Software India | Curiosity HUB",
        page_description="Attendance and payroll software India teams use to turn verified attendance and leave logs into salary batches, statutory deductions, and PDF payslips.",
        canonical_path="/automated-payroll-software",
    )
    return render_template(request, "automated_payroll_product.html", ctx)


@router.get("/saas-vs-hardware-attendance", response_class=HTMLResponse)
def page_saas_vs_hardware(request: Request, db: Session = Depends(get_db)):
    """Dedicated comparison page: Cloud SaaS vs. Traditional Biometric Machines."""
    ctx = _get_public_page_context(
        request, db,
        active_page="saas_vs_hardware",
        page_title="Face Attendance Software vs Biometric Machine | Curiosity HUB",
        page_description="Compare wall fingerprint machines vs Curiosity HUB face attendance software across hardware cost, dusty hands, branch GPS tracking, and payroll sync.",
        canonical_path="/saas-vs-hardware-attendance",
    )
    return render_template(request, "saas_vs_hardware.html", ctx)


@router.get("/tools/attendance-roi-calculator", response_class=HTMLResponse)
def page_roi_calculator(request: Request, db: Session = Depends(get_db)):
    """Interactive Attendance ROI Calculator."""
    ctx = _get_public_page_context(
        request, db,
        active_page="roi_calculator",
        page_title="Attendance ROI Calculator | Curiosity HUB",
        page_description="Calculate estimated monthly work-hour savings and biometric hardware cost avoided when switching to Face Attendance software.",
        canonical_path="/tools/attendance-roi-calculator",
    )
    return render_template(request, "roi_calculator.html", ctx)


@router.get("/resources/attendance-policy-template", response_class=HTMLResponse)
def page_attendance_policy_template(request: Request, db: Session = Depends(get_db)):
    """Downloadable Corporate HR Attendance & Punctuality Policy Template."""
    ctx = _get_public_page_context(
        request, db,
        active_page="attendance_policy_template",
        page_title="Employee Attendance Policy Template | Curiosity HUB",
        page_description="Ready-to-edit company attendance policy template covering Face Attendance, Branch GPS Geofencing, shift grace rules, and Leave Management.",
        canonical_path="/resources/attendance-policy-template",
    )
    return render_template(request, "attendance_policy_template.html", ctx)


@router.get("/resources/holiday-calendar-2026", response_class=HTMLResponse)
def page_holiday_calendar_2026(request: Request, db: Session = Depends(get_db)):
    """2026 Indian Public, Gazetted & Regional Holiday Calendar Resource Hub."""
    ctx = _get_public_page_context(
        request, db,
        active_page="holiday_calendar_2026",
        page_title="Indian Public & Holiday Calendar 2026 | Curiosity HUB",
        page_description="Filter 2026 Indian national gazetted, regional state, and restricted holidays for HR shift rosters and Leave Management planning.",
        canonical_path="/resources/holiday-calendar-2026",
    )
    return render_template(request, "holiday_calendar_2026.html", ctx)


@router.get("/onboarding-guide", response_class=HTMLResponse)
def page_onboarding_guide(request: Request, db: Session = Depends(get_db)):
    """Crawlable full-length 10-step administrator onboarding and setup guide."""
    ctx = _get_public_page_context(
        request, db,
        active_page="onboarding_guide",
        page_title="Administrator Setup & Onboarding Guide | Curiosity HUB",
        page_description="5-step checklist to configure branches, Branch GPS Geofencing, shifts, Face Attendance enrollment, Leave Management, and Payroll & Payslips.",
        canonical_path="/onboarding-guide",
    )
    return render_template(request, "onboarding_guide_page.html", ctx)


@router.get("/compare-editions", response_class=HTMLResponse)
def page_compare_editions(request: Request, db: Session = Depends(get_db)):
    """Full architectural specification comparison across Basic, Smart, and Pro editions."""
    ctx = _get_public_page_context(
        request, db,
        active_page="compare_editions",
        page_title="Compare Editions: Basic, Smart & Pro | Curiosity HUB",
        page_description="Compare Basic Edition, Smart Edition, and Pro Edition features across Face Attendance, Branch GPS Geofencing, Leave Management, and Payroll & Payslips.",
        canonical_path="/compare-editions",
    )
    return render_template(request, "compare_editions_page.html", ctx)


@router.get("/face-attendance-for-retail", response_class=HTMLResponse)
def page_retail_attendance(request: Request, db: Session = Depends(get_db)):
    """Dedicated retail store & multi-outlet attendance solution page."""
    ctx = _get_public_page_context(
        request, db,
        active_page="retail_attendance",
        page_title="Face Attendance for Retail Stores & Chains | Curiosity HUB",
        page_description="Stop buddy punching across outlets. Track store managers and floor staff with Face Attendance, Branch GPS Geofencing, and shift tracking.",
        canonical_path="/face-attendance-for-retail",
    )
    return render_template(request, "retail_attendance.html", ctx)


@router.get("/face-attendance-for-factories", response_class=HTMLResponse)
def page_factory_attendance(request: Request, db: Session = Depends(get_db)):
    """Industrial manufacturing plant and factory shift attendance solution page."""
    ctx = _get_public_page_context(
        request, db,
        active_page="factory_attendance",
        page_title="Face Attendance for Factories & Shift Workers | Curiosity HUB",
        page_description="Eliminate fingerprint delays at factory gates. Run Face Attendance for morning, evening, and overnight shifts with Payroll & Payslips export.",
        canonical_path="/face-attendance-for-factories",
    )
    return render_template(request, "factory_attendance.html", ctx)


@router.get("/face-attendance-for-corporate-offices", response_class=HTMLResponse)
def page_corporate_attendance(request: Request, db: Session = Depends(get_db)):
    """Corporate office, multi-branch, and tech park attendance solution page."""
    ctx = _get_public_page_context(
        request, db,
        active_page="corporate_attendance",
        page_title="Face Attendance & Payroll for Corporate Offices | Curiosity HUB",
        page_description="Connect office Face Attendance, Android mobile check-ins, Leave Management, and monthly Payroll & Payslips across every company branch.",
        canonical_path="/face-attendance-for-corporate-offices",
    )
    return render_template(request, "corporate_attendance.html", ctx)


@router.get("/face-attendance-for-field-teams", response_class=HTMLResponse)
def page_field_attendance(request: Request, db: Session = Depends(get_db)):
    """Field sales, remote workers, and mobile GPS geofenced attendance solution page."""
    ctx = _get_public_page_context(
        request, db,
        active_page="field_attendance",
        page_title="Geofencing Attendance App for Field Teams | Curiosity HUB",
        page_description="Verify client visits with Face Attendance and Branch GPS Geofencing rules. Disable perimeter locks for roaming teams while checking mock GPS.",
        canonical_path="/face-attendance-for-field-teams",
    )
    return render_template(request, "field_attendance.html", ctx)


@router.get("/face-attendance-software-ahmedabad", response_class=HTMLResponse)
def page_ahmedabad_attendance(request: Request, db: Session = Depends(get_db)):
    """Local landing page for Ahmedabad and Gujarat commercial & industrial enterprises."""
    ctx = _get_public_page_context(
        request, db,
        active_page="ahmedabad_attendance",
        page_title="Face Attendance Software Ahmedabad | Curiosity HUB",
        page_description="Face attendance software Ahmedabad teams trust across retail, offices, GIDC factories, and field staff—with local support and Payroll & Payslips.",
        canonical_path="/face-attendance-software-ahmedabad",
    )
    return render_template(request, "ahmedabad_attendance.html", ctx)


@router.get("/biometric-data-policy", response_class=HTMLResponse)
def page_biometric_data_policy(request: Request, db: Session = Depends(get_db)):
    """Biometric data protection, mathematical vector non-reversibility, and DPDP Act 2023 policy."""
    ctx = _get_public_page_context(
        request, db,
        active_page="biometric_data_policy",
        page_title="Biometric Data & DPDP Compliance Policy | Curiosity HUB",
    )
    return render_template(request, "biometric_data_policy.html", ctx)


@router.get("/privacy-policy", response_class=HTMLResponse)
def page_privacy_policy(request: Request, db: Session = Depends(get_db)):
    """Curiosity HUB platform Privacy Policy."""
    ctx = _get_public_page_context(
        request, db,
        active_page="privacy_policy",
        page_title="Privacy Policy | Curiosity HUB Attendance SaaS",
    )
    return render_template(request, "privacy_policy.html", ctx)


@router.get("/delete-account.html", response_class=HTMLResponse)
@router.get("/delete-account", response_class=HTMLResponse)
def page_delete_account():
    """Public Google Play Account & Data Deletion Request page."""
    static_file = Path(__file__).resolve().parent.parent / "static" / "delete-account.html"
    return HTMLResponse(content=static_file.read_text(encoding="utf-8"))


@router.get("/terms", response_class=HTMLResponse)
def page_terms(request: Request, db: Session = Depends(get_db)):
    """Curiosity HUB platform Terms of Service."""
    ctx = _get_public_page_context(
        request, db,
        active_page="terms",
        page_title="Terms of Service | Curiosity HUB Attendance SaaS",
    )
    return render_template(request, "terms_of_service.html", ctx)


