from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session
from typing import Optional
from app.core.database import get_db
from app.models.models import Member, User
from fastapi import HTTPException
from app.services.report_service import UNIT_REPORTS, get_report_data, export_members_csv
from app.api.deps import get_current_user

router = APIRouter(prefix="/reports", tags=["Printable Reports & Data Export"])

REPORT_UNITS = {
    "unit_clerks": "CLERK_LP",
    "unit_media": "MEDIA_RELATIONS",
    "unit_ict": "ICT",
    "unit_security": "SECURITY",
    "unit_hr": "HR_FINANCE",
}
FULL_BIODATA_UNITS = {"SYSTEM_ADMIN", "CLERK_OFFICE", "HR_FINANCE"}
OVERSIGHT_UNITS = {"SYSTEM_ADMIN", "CLERK_OFFICE", "AUDITOR"}

def _authorize_report(user: User, report_type: str) -> None:
    if report_type == "full_biodata":
        if user.unit not in FULL_BIODATA_UNITS:
            raise HTTPException(status_code=403, detail="Only the Office of the Clerk and HR & Finance can print the full biodata roll.")
        return
    target = REPORT_UNITS.get(report_type)
    if not target:
        return
    if user.unit in OVERSIGHT_UNITS or user.unit == target:
        return
    raise HTTPException(status_code=403, detail="You can print the clearance list for your own department only.")

@router.get("/{report_type}")
def get_report(
    report_type: str,
    category: Optional[str] = Query(None),
    unit: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if report_type not in UNIT_REPORTS and report_type != "full_biodata" and report_type not in {
        "executive_summary", "register_of_members", "online_submissions",
        "physical_onboarding", "outstanding_clearance", "document_status", "audit_log",
    }:
        raise HTTPException(status_code=404, detail="Unknown report.")
    _authorize_report(current_user, report_type)
    return get_report_data(db, report_type, category_filter=category, unit_filter=unit)

@router.get("/export/csv")
def export_csv(
    category: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user.unit not in FULL_BIODATA_UNITS and current_user.unit != "AUDITOR":
        raise HTTPException(status_code=403, detail="Print your department list from Reports. The full export is for the Clerk's Office, HR, and the administrator.")
    query = db.query(Member)
    if category and category != "ALL":
        query = query.filter(Member.category == category)
    members = query.order_by(Member.surname.asc()).all()
    
    csv_str = export_members_csv(members)
    return Response(
        content=csv_str,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=mors_members_export.csv"}
    )
