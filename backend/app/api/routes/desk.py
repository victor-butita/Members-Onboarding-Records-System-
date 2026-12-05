from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.models import Member, User, ClearanceLog, utcnow
from app.schemas.schemas import (
    AssistedOnboardRequest, DeskCheckinRequest, VerifyOriginalsRequest, MemberResponse, ReopenSubmissionRequest
)
from app.core.identity import ids_match, normalize_national_id
from app.services.email_service import queue_onboarding_confirmation_email
from app.api.deps import require_units, require_writer, log_audit

router = APIRouter(prefix="/desk", tags=["Registration Desk (Clerks L&P)"])

@router.get("/queue", response_model=List[MemberResponse])
def get_desk_queue(
    q: Optional[str] = None,
    stage: Optional[str] = None,
    current_user: User = Depends(require_units(["CLERK_LP", "CLERK_OFFICE", "AUDITOR"])),
    db: Session = Depends(get_db)
):
    query = db.query(Member).filter(Member.status == "ACTIVE")
    if q:
        query = query.filter(
            (Member.full_name.ilike(f"%{q}%")) |
            (Member.national_id.ilike(f"%{q}%")) |
            (Member.submission_reference.ilike(f"%{q}%")) |
            (Member.constituency.ilike(f"%{q}%")) |
            (Member.county.ilike(f"%{q}%"))
        )
    if stage and stage != "ALL":
        query = query.filter(Member.stage == stage)
        
    return query.order_by(Member.surname.asc()).all()

@router.post("/checkin")
def check_in_member(
    data: DeskCheckinRequest,
    request: Request,
    current_user: User = Depends(require_units(["CLERK_LP"])),
    writer: User = Depends(require_writer),
    db: Session = Depends(get_db)
):
    member = db.query(Member).filter(Member.id == data.member_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member record not found.")
        
    member.desk_checked_in_at = utcnow()
    member.desk_checked_in_by = current_user.full_name
    
    if member.stage in ["GAZETTED", "SUBMITTED_ONLINE"]:
        member.stage = "DESK_CHECKED_IN"
        
    if data.notes:
        member.notes = f"{member.notes or ''}\n[Check-in Note]: {data.notes}".strip()
        
    log_entry = ClearanceLog(
        member_id=member.id,
        step="Desk Physical Check-In",
        unit="CLERK_LP",
        completed_by_id=current_user.id,
        completed_by_name=current_user.full_name,
        remarks="Member physically reported to Registration Desk.",
        timestamp=utcnow()
    )
    db.add(log_entry)
    db.commit()
    
    log_audit(db, current_user, "CHECKIN", "MEMBER", str(member.id), f"Member {member.full_name} checked in at desk", request)
    return {"message": f"Hon. {member.full_name} successfully checked in.", "stage": member.stage}

@router.post("/verify-documents")
def verify_original_documents(
    data: VerifyOriginalsRequest,
    request: Request,
    current_user: User = Depends(require_units(["CLERK_LP"])),
    writer: User = Depends(require_writer),
    db: Session = Depends(get_db)
):
    member = db.query(Member).filter(Member.id == data.member_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member record not found.")
        
    now = utcnow()
    member.original_docs_verified = data.verified
    member.original_docs_verified_by = current_user.full_name
    member.original_docs_verified_at = now
    
    member.biodata_confirmed = data.biodata_confirmed
    member.biodata_confirmed_by = current_user.full_name
    member.biodata_confirmed_at = now

    if data.verified and data.biodata_confirmed and member.stage != "FULLY_CLEARED":
        member.stage = "DESK_CHECKED_IN"
        if not member.desk_checked_in_at:
            member.desk_checked_in_at = now
            member.desk_checked_in_by = current_user.full_name
        
    if data.notes:
        member.notes = f"{member.notes or ''}\n[L&P Verification Note]: {data.notes}".strip()
        
    check_and_update_fully_cleared(member)
    
    log_entry = ClearanceLog(
        member_id=member.id,
        step="Physical Documents & Biodata Confirmation",
        unit="CLERK_LP",
        completed_by_id=current_user.id,
        completed_by_name=current_user.full_name,
        remarks=f"Physical documents verified: {data.verified}, Biodata confirmed: {data.biodata_confirmed}",
        timestamp=now
    )
    db.add(log_entry)
    db.commit()
    
    log_audit(db, current_user, "TICK", "MEMBER", str(member.id), f"Original documents & biodata verified for {member.full_name}", request)
    return {"message": "Verification records saved.", "stage": member.stage}

@router.post("/reopen")
def reopen_submission_for_correction(
    data: ReopenSubmissionRequest,
    request: Request,
    current_user: User = Depends(require_units(["CLERK_LP"])),
    writer: User = Depends(require_writer),
    db: Session = Depends(get_db)
):
    member = db.query(Member).filter(Member.id == data.member_id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Member record not found.")
        
    member.is_submission_locked = False
    member.reopened_for_correction = True
    member.notes = f"{member.notes or ''}\n[Reopened by {current_user.full_name}]: {data.reason}".strip()
    
    db.commit()
    log_audit(db, current_user, "EDIT", "MEMBER", str(member.id), f"Online submission reopened for {member.full_name}. Reason: {data.reason}", request)
    return {"message": f"Online submission reopened for Hon. {member.full_name}."}

@router.post("/assisted-onboard")
def assisted_onboard(
    data: AssistedOnboardRequest,
    request: Request,
    current_user: User = Depends(require_units(["CLERK_LP"])),
    writer: User = Depends(require_writer),
    db: Session = Depends(get_db),
):
    """Capture onboarding for a gazetted member who did not submit online."""
    method = (data.verification_method or "").strip().upper()
    if method not in {"PHYSICAL_NATIONAL_ID", "GAZETTE_RECORD"}:
        raise HTTPException(status_code=400, detail="Choose the physical identity card or the gazetted record as the verification method.")

    member = db.query(Member).filter(Member.id == data.member_id, Member.status == "ACTIVE").first()
    if not member:
        raise HTTPException(status_code=404, detail="Member record not found.")
    if member.is_submission_locked and not member.reopened_for_correction:
        raise HTTPException(status_code=400, detail="This member already has a submission. Reopen it before capturing a correction.")

    confirmed_id = normalize_national_id(data.national_id)
    if not confirmed_id:
        raise HTTPException(status_code=400, detail="Enter the National ID number exactly as it appears on the identity card.")
    if member.gazetted_national_id and not ids_match(member.gazetted_national_id, confirmed_id):
        log_audit(
            db, current_user, "VERIFY_FAIL", "MEMBER", str(member.id),
            f"Assisted identity check failed for {member.full_name}. The entered number was not stored.",
            request,
        )
        raise HTTPException(status_code=400, detail="The National ID does not match the gazetted record for this member.")

    clash = db.query(Member).filter(
        ((Member.national_id == confirmed_id) | (Member.gazetted_national_id == confirmed_id)),
        Member.id != member.id,
    ).first()
    if clash:
        raise HTTPException(status_code=400, detail="This National ID is already recorded for another member.")

    bound_from_document = not member.gazetted_national_id
    member.gazetted_national_id = member.gazetted_national_id or confirmed_id
    member.national_id = confirmed_id
    member.gender = data.gender.strip()
    member.date_of_birth = data.date_of_birth.strip()
    member.phone = data.phone.strip()
    member.email = data.email.strip()
    member.kra_pin = data.kra_pin.strip().upper()
    member.postal_address = data.postal_address.strip()
    member.qualifications = data.qualifications.strip() if data.qualifications else None
    pa_name = (data.pa_name or "").strip()
    pa_phone = (data.pa_phone or "").strip()
    pa_email = (data.pa_email or "").strip() or None
    member.pa_name = pa_name or None
    member.pa_phone = pa_phone or None
    member.pa_email = pa_email
    member.next_of_kin_name = pa_name or None
    member.next_of_kin_relation = "Personal Assistant"
    member.next_of_kin_phone = pa_phone or None
    member.next_of_kin_email = pa_email

    if not member.submission_reference:
        member.submission_reference = f"MORS-14P-{str(member.id).zfill(4)}"
    member.submitted_at = utcnow()
    member.is_submission_locked = True
    member.reopened_for_correction = False
    if member.stage == "GAZETTED":
        member.stage = "SUBMITTED_ONLINE"
    member.identity_verified_at = utcnow()
    member.identity_verified_by = current_user.full_name
    member.identity_verification_method = method
    member.onboarding_channel = "ASSISTED"
    member.assisted_by_name = current_user.full_name
    if data.notes:
        member.notes = f"{member.notes or ''}\n[Assisted onboarding]: {data.notes}".strip()

    log_entry = ClearanceLog(
        member_id=member.id,
        step="Assisted onboarding",
        unit=current_user.unit,
        completed_by_id=current_user.id,
        completed_by_name=current_user.full_name,
        remarks=f"Verification method: {method}",
        timestamp=utcnow(),
    )
    db.add(log_entry)
    db.commit()
    db.refresh(member)
    queue_onboarding_confirmation_email(db, member)
    how = "Identity was taken from the document presented at the desk." if bound_from_document else "Identity matched the gazetted record."
    log_audit(
        db, current_user, "ASSISTED_ONBOARD", "MEMBER", str(member.id),
        f"{current_user.full_name} onboarded {member.full_name} at the desk under {member.submission_reference}. Method {method}. {how}",
        request,
    )
    return {
        "message": f"Hon. {member.full_name} was onboarded at the desk.",
        "reference_number": member.submission_reference,
        "stage": member.stage,
        "onboarding_channel": member.onboarding_channel,
    }

def check_and_update_fully_cleared(member: Member):
    if (
        member.original_docs_verified and
        member.biodata_confirmed and
        member.photo_approved and
        member.biometrics_collected and
        member.security_cleared and
        member.hr_verified and
        member.finance_verified
    ):
        member.stage = "FULLY_CLEARED"
        member.fully_cleared_at = utcnow()
