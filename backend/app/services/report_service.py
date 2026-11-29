import csv
import io
from typing import List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.models.models import Member, AuditLog

def _when(value) -> str:
    if not value:
        return "—"
    return value.strftime("%Y-%m-%d %H:%M") if hasattr(value, "strftime") else str(value)

def _yes(flag) -> str:
    return "Yes" if flag else "No"

def _seat(member: Member) -> str:
    if member.constituency and member.county:
        return f"{member.constituency}, {member.county}"
    return member.constituency or member.county or "—"

def _active(members: List[Member]) -> List[Member]:
    return [member for member in members if (member.status or "ACTIVE") == "ACTIVE"]

UNIT_REPORTS = {
    "unit_clerks": {
        "unit": "CLERK_LP",
        "title": "Clerks (L&P) — members cleared at the registration desk",
        "cleared": lambda member: bool(member.original_docs_verified and member.biodata_confirmed),
        "columns": [
            ("full_name", "Member"),
            ("seat", "Seat"),
            ("national_id", "National ID"),
            ("phone", "Phone"),
            ("email", "Email"),
            ("pa_name", "Personal assistant"),
            ("pa_phone", "PA phone"),
            ("documents", "Physical documents"),
            ("biodata", "Biodata confirmed"),
            ("officer", "Cleared by"),
            ("when", "When"),
        ],
    },
    "unit_media": {
        "unit": "MEDIA_RELATIONS",
        "title": "Media Relations — official photograph clearance",
        "cleared": lambda member: bool(member.photo_approved),
        "columns": [
            ("full_name", "Member"),
            ("seat", "Seat"),
            ("photo", "Photo approved"),
            ("source", "Photo source"),
            ("officer", "Approved by"),
            ("when", "When"),
        ],
    },
    "unit_ict": {
        "unit": "ICT",
        "title": "ICT — chamber biometrics clearance",
        "cleared": lambda member: bool(member.biometrics_collected),
        "columns": [
            ("full_name", "Member"),
            ("seat", "Seat"),
            ("biometrics", "Biometrics collected"),
            ("officer", "Captured by"),
            ("when", "When"),
        ],
    },
    "unit_security": {
        "unit": "SECURITY",
        "title": "Security — badge and vetting list",
        "cleared": lambda member: bool(member.security_cleared),
        "columns": [
            ("full_name", "Member"),
            ("seat", "Seat"),
            ("phone", "Phone"),
            ("badge_number", "Badge number"),
            ("cleared", "Security cleared"),
            ("officer", "Issued by"),
            ("when", "When"),
        ],
    },
    "unit_hr": {
        "unit": "HR_FINANCE",
        "title": "HR & Finance — payroll and bank list",
        "cleared": lambda member: bool(member.hr_verified and member.finance_verified),
        "columns": [
            ("full_name", "Member"),
            ("seat", "Seat"),
            ("national_id", "National ID"),
            ("kra_pin", "KRA PIN"),
            ("phone", "Phone"),
            ("bank_name", "Bank"),
            ("bank_branch", "Branch"),
            ("bank_account", "Account"),
            ("nssf_number", "NSSF"),
            ("sha_number", "SHA / SHIF"),
            ("hr", "HR verified"),
            ("finance", "Finance verified"),
        ],
    },
}

def _unit_row(member: Member, report_type: str) -> Dict[str, str]:
    common = {
        "full_name": member.full_name,
        "seat": _seat(member),
        "national_id": member.national_id or "—",
        "phone": member.phone or "—",
        "email": member.email or "—",
    }
    if report_type == "unit_clerks":
        common.update({
            "pa_name": member.pa_name or "—",
            "pa_phone": member.pa_phone or "—",
            "documents": _yes(member.original_docs_verified),
            "biodata": _yes(member.biodata_confirmed),
            "officer": member.desk_checked_in_by or member.biodata_confirmed_by or "—",
            "when": _when(member.desk_checked_in_at or member.biodata_confirmed_at),
        })
    elif report_type == "unit_media":
        common.update({
            "photo": _yes(member.photo_approved),
            "source": member.photo_source or "—",
            "officer": member.photo_approved_by or "—",
            "when": _when(member.photo_approved_at),
        })
    elif report_type == "unit_ict":
        common.update({
            "biometrics": _yes(member.biometrics_collected),
            "officer": member.biometrics_collected_by or "—",
            "when": _when(member.biometrics_collected_at),
        })
    elif report_type == "unit_security":
        common.update({
            "badge_number": member.badge_number or "—",
            "cleared": _yes(member.security_cleared),
            "officer": member.security_cleared_by or "—",
            "when": _when(member.security_cleared_at),
        })
    elif report_type == "unit_hr":
        common.update({
            "kra_pin": member.kra_pin or "—",
            "bank_name": member.bank_name or "—",
            "bank_branch": member.bank_branch or "—",
            "bank_account": member.bank_account or "—",
            "nssf_number": member.nssf_number or "—",
            "sha_number": member.sha_number or "—",
            "hr": _yes(member.hr_verified),
            "finance": _yes(member.finance_verified),
        })
    return common

def _special_report(members: List[Member], report_type: str) -> Dict[str, Any]:
    active = _active(members)
    if report_type == "full_biodata":
        onboarded = [member for member in active if member.stage in ("DESK_CHECKED_IN", "FULLY_CLEARED")]
        columns = [
            ("full_name", "Member"), ("category", "Category"), ("seat", "Seat"), ("party", "Party"),
            ("stage", "Stage"), ("gender", "Gender"), ("date_of_birth", "Date of birth"),
            ("national_id", "National ID"), ("kra_pin", "KRA PIN"), ("phone", "Phone"),
            ("email", "Personal email"), ("postal_address", "Postal address"),
            ("pa_name", "Personal assistant"), ("pa_phone", "PA phone"), ("pa_email", "PA email"),
            ("bank_name", "Bank"), ("bank_branch", "Branch"), ("bank_account", "Account"),
            ("nssf_number", "NSSF"), ("sha_number", "SHA / SHIF"),
        ]
        rows = []
        for member in onboarded:
            rows.append({
                "full_name": member.full_name,
                "category": member.category,
                "seat": _seat(member),
                "party": member.party,
                "stage": "ONBOARDED" if member.stage == "DESK_CHECKED_IN" else member.stage.replace("_", " "),
                "gender": member.gender or "—",
                "date_of_birth": member.date_of_birth or "—",
                "national_id": member.national_id or "—",
                "kra_pin": member.kra_pin or "—",
                "phone": member.phone or "—",
                "email": member.email or "—",
                "postal_address": member.postal_address or "—",
                "pa_name": member.pa_name or "—",
                "pa_phone": member.pa_phone or "—",
                "pa_email": member.pa_email or "—",
                "bank_name": member.bank_name or "—",
                "bank_branch": member.bank_branch or "—",
                "bank_account": member.bank_account or "—",
                "nssf_number": member.nssf_number or "—",
                "sha_number": member.sha_number or "—",
            })
        return {
            "title": "Full biodata register of onboarded members",
            "kind": "full_biodata",
            "total": len(active),
            "cleared": len(onboarded),
            "pending": len(active) - len(onboarded),
            "note": "This roll lists members who have been onboarded at the registration desk. The Office of the Clerk and HR & Finance may print it.",
            "columns": [{"key": key, "label": label} for key, label in columns],
            "records": rows,
        }

    spec = UNIT_REPORTS[report_type]
    cleared_members = [member for member in active if spec["cleared"](member)]
    pending_members = [member for member in active if not spec["cleared"](member)]
    ordered = cleared_members + pending_members
    return {
        "title": spec["title"],
        "kind": "unit",
        "unit": spec["unit"],
        "total": len(active),
        "cleared": len(cleared_members),
        "pending": len(pending_members),
        "note": f"{len(cleared_members)} cleared by this unit. {len(pending_members)} still to clear.",
        "columns": [{"key": key, "label": label} for key, label in spec["columns"]],
        "records": [_unit_row(member, report_type) for member in ordered],
    }

def get_report_data(db: Session, report_type: str, category_filter: str = None, unit_filter: str = None) -> Dict[str, Any]:
    query = db.query(Member)
    if category_filter and category_filter != "ALL":
        query = query.filter(Member.category == category_filter)
        
    members = query.order_by(Member.surname.asc()).all()
    if report_type == "full_biodata" or report_type in UNIT_REPORTS:
        return _special_report(members, report_type)
    total = len(members)
    
    if report_type == "executive_summary":
        # Aggregate summary
        stages = {
            "GAZETTED": sum(1 for m in members if m.stage == "GAZETTED"),
            "SUBMITTED_ONLINE": sum(1 for m in members if m.stage == "SUBMITTED_ONLINE"),
            "DESK_CHECKED_IN": sum(1 for m in members if m.stage == "DESK_CHECKED_IN"),
            "FULLY_CLEARED": sum(1 for m in members if m.stage == "FULLY_CLEARED"),
        }
        unit_progress = {
            "clerks_verified": sum(1 for m in members if m.original_docs_verified),
            "media_approved": sum(1 for m in members if m.photo_approved),
            "ict_biometrics": sum(1 for m in members if m.biometrics_collected),
            "security_cleared": sum(1 for m in members if m.security_cleared),
            "hr_verified": sum(1 for m in members if m.hr_verified),
            "finance_verified": sum(1 for m in members if m.finance_verified),
        }
        return {
            "title": "Executive Summary Report",
            "parliament_term": "14th Parliament of Kenya",
            "total_members": total,
            "stages": stages,
            "unit_progress": unit_progress,
            "generated_at": str(func.now())
        }
        
    elif report_type == "register_of_members":
        rows = []
        for m in members:
            rows.append({
                "id": m.id,
                "full_name": m.full_name,
                "category": m.category,
                "county": m.county or "N/A",
                "constituency": m.constituency or "N/A",
                "party": m.party,
                "stage": m.stage,
                "status": m.status,
                "submission_reference": m.submission_reference or "—"
            })
        return {"title": "Register of Members (14th Parliament)", "total": total, "records": rows}
        
    elif report_type == "online_submissions":
        online_members = [m for m in members if m.submitted_at is not None]
        rows = []
        for m in online_members:
            rows.append({
                "full_name": m.full_name,
                "category": m.category,
                "constituency": m.constituency,
                "national_id": m.national_id,
                "submission_reference": m.submission_reference,
                "submitted_at": m.submitted_at.strftime("%Y-%m-%d %H:%M") if m.submitted_at else "",
                "has_id_upload": bool(m.id_document_path),
                "has_iebc_cert": bool(m.iebc_cert_path),
                "has_photo": bool(m.passport_photo_path),
                "stage": m.stage
            })
        return {"title": "Online Submissions Report", "total": len(rows), "records": rows}

    elif report_type == "physical_onboarding":
        desk_members = [m for m in members if m.desk_checked_in_at is not None]
        rows = []
        for m in desk_members:
            rows.append({
                "full_name": m.full_name,
                "category": m.category,
                "checked_in_at": m.desk_checked_in_at.strftime("%Y-%m-%d %H:%M") if m.desk_checked_in_at else "",
                "checked_in_by": m.desk_checked_in_by or "Clerks L&P",
                "original_docs_verified": m.original_docs_verified,
                "biodata_confirmed": m.biodata_confirmed,
                "stage": m.stage
            })
        return {"title": "Physical Onboarding & Verification Report", "total": len(rows), "records": rows}

    elif report_type == "outstanding_clearance":
        rows = []
        for m in members:
            pending_units = []
            if not m.original_docs_verified or not m.biodata_confirmed:
                pending_units.append("Clerks (L&P)")
            if not m.photo_approved: pending_units.append("Media Relations")
            if not m.biometrics_collected: pending_units.append("ICT")
            if not m.security_cleared: pending_units.append("Security")
            if not (m.hr_verified and m.finance_verified): pending_units.append("HR & Finance")
            
            if pending_units:
                rows.append({
                    "full_name": m.full_name,
                    "category": m.category,
                    "county": m.county,
                    "party": m.party,
                    "pending_units": pending_units,
                    "stage": m.stage
                })
        return {"title": "Outstanding Clearance by Unit Report", "total": len(rows), "records": rows}

    elif report_type == "document_status":
        rows = []
        for m in members:
            rows.append({
                "full_name": m.full_name,
                "national_id": m.national_id or "—",
                "id_uploaded": bool(m.id_document_path),
                "iebc_uploaded": bool(m.iebc_cert_path),
                "photo_uploaded": bool(m.passport_photo_path),
                "originals_verified": m.original_docs_verified,
                "photo_approved": m.photo_approved
            })
        return {"title": "Document Verification Status Report", "total": len(rows), "records": rows}

    elif report_type == "audit_log":
        audits = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(200).all()
        rows = []
        for a in audits:
            rows.append({
                "timestamp": a.timestamp.strftime("%Y-%m-%d %H:%M:%S") if a.timestamp else "",
                "user_name": a.user_name,
                "unit": a.unit,
                "action": a.action,
                "resource_type": a.resource_type,
                "resource_id": a.resource_id or "",
                "details": a.details,
                "ip_address": a.ip_address or ""
            })
        return {"title": "MORS Complete Audit Log", "total": len(rows), "records": rows}

    return {"title": "Report", "records": []}

def export_members_csv(members: List[Member]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "ID", "Surname", "Other Names", "Full Name", "Category", "County", "Constituency",
        "Party", "Status", "Stage", "Submission Ref", "National ID", "Phone", "Email",
        "Originals Verified", "Photo Approved", "Biometrics Collected", "Security Cleared",
        "HR Verified", "Finance Verified"
    ])
    for m in members:
        writer.writerow([
            m.id, m.surname, m.other_names, m.full_name, m.category, m.county or "", m.constituency or "",
            m.party, m.status, m.stage, m.submission_reference or "", m.national_id or "", m.phone or "", m.email or "",
            m.original_docs_verified, m.photo_approved, m.biometrics_collected, m.security_cleared,
            m.hr_verified, m.finance_verified
        ])
    return output.getvalue()
