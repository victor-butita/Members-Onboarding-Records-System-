import os
import re
import time
import uuid
import shutil
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Request, Response
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import settings
from app.core.identity import (
    GENERIC_VERIFY_FAILURE,
    SEARCH_LIMIT_PER_IP,
    SEARCH_WINDOW_SECONDS,
    VERIFY_LIMIT_PER_IP,
    VERIFY_LIMIT_PER_MEMBER,
    VERIFY_WINDOW_SECONDS,
    ids_match,
    issue_verification_token,
    normalize_national_id,
    read_verification_token,
)
from app.models.models import IdentityAttempt, Member, SystemSetting
from app.schemas.schemas import IdentityVerifyRequest, MemberPortalLookupItem
from app.services.email_service import queue_onboarding_confirmation_email
from app.api.deps import log_audit

router = APIRouter(prefix="/portal", tags=["Member Self-Service Portal"])

@router.get("/status")
def get_portal_status(db: Session = Depends(get_db)):
    is_open_setting = db.query(SystemSetting).filter(SystemSetting.key == "PORTAL_OPEN").first()
    deadline_setting = db.query(SystemSetting).filter(SystemSetting.key == "PORTAL_CLOSING_DATE").first()
    
    is_open = is_open_setting.value.lower() == "true" if is_open_setting else settings.PORTAL_OPEN
    deadline = deadline_setting.value if deadline_setting else "2027-08-15 23:59:59"
    
    return {
        "is_open": is_open,
        "closing_date": deadline,
        "parliament_term": settings.PARLIAMENT_TERM,
        "help_desk_email": "mors.support@parliament.go.ke",
        "help_desk_phone": "+254 (0)20 284 8000"
    }

def _client_ip(request: Request) -> str:
    return request.client.host if request and request.client else "unknown"

def _purge_old_attempts(db: Session):
    cutoff = int(time.time()) - (2 * 24 * 60 * 60)
    db.query(IdentityAttempt).filter(IdentityAttempt.epoch < cutoff).delete(synchronize_session=False)

def _attempt_count(db: Session, purpose: str, since: int, ip: str = None, member_id: int = None, success: bool = None) -> int:
    query = db.query(IdentityAttempt).filter(
        IdentityAttempt.purpose == purpose,
        IdentityAttempt.epoch >= since,
    )
    if ip is not None:
        query = query.filter(IdentityAttempt.ip_address == ip)
    if member_id is not None:
        query = query.filter(IdentityAttempt.member_id == member_id)
    if success is not None:
        query = query.filter(IdentityAttempt.success == success)
    return query.count()

def _record_attempt(db: Session, purpose: str, ip: str, success: bool, member_id: int = None):
    db.add(IdentityAttempt(
        member_id=member_id,
        ip_address=ip,
        purpose=purpose,
        success=success,
        epoch=int(time.time()),
    ))
    db.commit()

def _public_member(member: Member) -> dict:
    submitted = bool(member.is_submission_locked and not member.reopened_for_correction)
    return {
        "id": member.id,
        "full_name": member.full_name,
        "surname": member.surname,
        "other_names": member.other_names,
        "category": member.category,
        "constituency": member.constituency,
        "county": member.county,
        "party": member.party,
        "is_submission_locked": submitted,
        "reopened_for_correction": bool(member.reopened_for_correction),
        "already_submitted": submitted,
        "correction_open": bool(member.reopened_for_correction),
    }

def _verified_member(member: Member) -> dict:
    """Biodata already held for this member. Returned only after the gazetted ID matches."""
    profile = _public_member(member)
    if member.reopened_for_correction or member.national_id:
        profile.update({
            "submission_reference": member.submission_reference,
            "gender": member.gender,
            "date_of_birth": member.date_of_birth,
            "national_id": member.national_id,
            "phone": member.phone,
            "email": member.email,
            "kra_pin": member.kra_pin,
            "postal_address": member.postal_address,
            "qualifications": member.qualifications,
            "pa_name": member.pa_name or member.next_of_kin_name,
            "pa_phone": member.pa_phone or member.next_of_kin_phone,
            "pa_email": member.pa_email or member.next_of_kin_email,
            "has_id_upload": bool(member.id_document_path),
            "has_iebc_cert": bool(member.iebc_cert_path),
            "has_photo": bool(member.passport_photo_path),
        })
    return profile

@router.get("/search", response_model=List[MemberPortalLookupItem])
def search_gazetted_members(q: str, request: Request, response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    text = (q or "").strip()
    if len(text) < 3 or re.fullmatch(r"[\d\s\-]+", text):
        return []

    ip = _client_ip(request)
    since = int(time.time()) - SEARCH_WINDOW_SECONDS
    if _attempt_count(db, "SEARCH", since, ip=ip) >= SEARCH_LIMIT_PER_IP:
        raise HTTPException(status_code=429, detail="Too many searches. Please wait a minute and try again.")
    _purge_old_attempts(db)
    _record_attempt(db, "SEARCH", ip, True)

    query_str = f"%{text}%"
    from sqlalchemy import or_
    members = db.query(Member).filter(
        Member.status == "ACTIVE",
        or_(
            Member.full_name.ilike(query_str),
            Member.surname.ilike(query_str),
            Member.other_names.ilike(query_str),
            Member.constituency.ilike(query_str),
            Member.county.ilike(query_str)
        )
    ).limit(8).all()

    return [
        MemberPortalLookupItem(
            id=m.id,
            full_name=m.full_name,
            category=m.category,
            constituency=m.constituency,
            county=m.county,
            party=m.party,
            already_submitted=bool(m.is_submission_locked and not m.reopened_for_correction),
            correction_open=bool(m.reopened_for_correction),
            is_submission_locked=bool(m.is_submission_locked and not m.reopened_for_correction),
            reopened_for_correction=bool(m.reopened_for_correction),
        )
        for m in members
    ]

@router.post("/verify")
def verify_member_identity(data: IdentityVerifyRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    ip = _client_ip(request)
    now = int(time.time())
    since = now - VERIFY_WINDOW_SECONDS
    if _attempt_count(db, "VERIFY", since, ip=ip, success=False) >= VERIFY_LIMIT_PER_IP:
        raise HTTPException(status_code=429, detail="Too many attempts. Please wait 15 minutes, or report to the Registration Desk.")
    if _attempt_count(db, "VERIFY", since, member_id=data.member_id, success=False) >= VERIFY_LIMIT_PER_MEMBER:
        raise HTTPException(status_code=429, detail="Too many attempts for this member. Please wait 15 minutes, or report to the Registration Desk.")

    member = db.query(Member).filter(Member.id == data.member_id, Member.status == "ACTIVE").first()
    if not member:
        _record_attempt(db, "VERIFY", ip, False, data.member_id)
        raise HTTPException(status_code=404, detail="Member record not found in the gazette notice.")
    if member.is_submission_locked and not member.reopened_for_correction:
        raise HTTPException(
            status_code=400,
            detail="This record has already been submitted. Contact the Registration Desk if a correction is required.",
        )

    matched = bool(member.gazetted_national_id) and ids_match(member.gazetted_national_id, data.national_id)
    _record_attempt(db, "VERIFY", ip, matched, member.id)
    if not matched:
        log_audit(
            db, None, "VERIFY_FAIL", "MEMBER", str(member.id),
            f"Identity check failed for {member.full_name}. The entered number was not stored.",
            request,
        )
        raise HTTPException(status_code=403, detail=GENERIC_VERIFY_FAILURE)

    log_audit(
        db, None, "VERIFY_OK", "MEMBER", str(member.id),
        f"Identity check matched the gazetted record for {member.full_name}.",
        request,
    )
    return {
        "verification_token": issue_verification_token(member.id, member.gazetted_national_id),
        "expires_in": 20 * 60,
    }

@router.get("/member/{member_id}")
def get_member_portal_profile(
    member_id: int,
    response: Response,
    verification_token: Optional[str] = None,
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    member = db.query(Member).filter(Member.id == member_id, Member.status == "ACTIVE").first()
    if not member:
        raise HTTPException(status_code=404, detail="Member record not found in gazette notice.")

    if verification_token and member.gazetted_national_id and read_verification_token(
        verification_token, member.id, member.gazetted_national_id
    ):
        return _verified_member(member)
    return _public_member(member)

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}

def validate_and_save_upload(file: UploadFile, member_id: int, doc_type: str) -> str:
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Invalid file type for {doc_type}. Only PDF, JPG, and PNG are allowed.")
        
    unique_name = f"{member_id}_{doc_type}_{uuid.uuid4().hex[:8]}{ext}"
    dest_path = os.path.join(settings.UPLOAD_DIR, unique_name)
    
    file.file.seek(0)
    with open(dest_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    size_mb = os.path.getsize(dest_path) / (1024 * 1024)
    if size_mb > settings.MAX_FILE_SIZE_MB:
        os.remove(dest_path)
        raise HTTPException(status_code=400, detail=f"{doc_type} file exceeds 5MB limit.")
        
    return f"/uploads/{unique_name}"

@router.post("/submit")
async def submit_member_portal(
    request: Request,
    member_id: int = Form(...),
    gender: str = Form(...),
    date_of_birth: str = Form(...),
    national_id: str = Form(...),
    phone: str = Form(...),
    email: str = Form(...),
    kra_pin: str = Form(...),
    postal_address: str = Form(...),
    qualifications: Optional[str] = Form(None),
    # Personal Assistant / Next of Kin
    pa_name: Optional[str] = Form(None),
    pa_phone: Optional[str] = Form(None),
    pa_email: Optional[str] = Form(None),
    next_of_kin_name: Optional[str] = Form(None),
    next_of_kin_relation: Optional[str] = Form(None),
    next_of_kin_phone: Optional[str] = Form(None),
    next_of_kin_email: Optional[str] = Form(None),
    spam_honeypot: Optional[str] = Form(None),
    verification_token: Optional[str] = Form(None),
    id_document: Optional[UploadFile] = File(None),
    iebc_cert: Optional[UploadFile] = File(None),
    passport_photo: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db)
):
    # Spam honeypot check
    if spam_honeypot:
        raise HTTPException(status_code=400, detail="Invalid submission.")
        
    # Check portal open
    is_open_setting = db.query(SystemSetting).filter(SystemSetting.key == "PORTAL_OPEN").first()
    if is_open_setting and is_open_setting.value.lower() != "true":
        raise HTTPException(status_code=403, detail="The Member Onboarding Portal is currently closed.")

    member = db.query(Member).filter(Member.id == member_id, Member.status == "ACTIVE").first()
    if not member:
        raise HTTPException(status_code=404, detail="Member record not found.")

    if not member.gazetted_national_id or not read_verification_token(
        verification_token, member.id, member.gazetted_national_id
    ):
        raise HTTPException(
            status_code=403,
            detail="Identity verification is required before onboarding. Confirm the National ID on the gazetted record first.",
        )
    if not ids_match(member.gazetted_national_id, national_id):
        raise HTTPException(status_code=403, detail=GENERIC_VERIFY_FAILURE)

    # Safeguard: one submission per member unless reopened for correction
    if member.is_submission_locked and not member.reopened_for_correction:
        raise HTTPException(
            status_code=400,
            detail=f"This record has already been submitted under reference {member.submission_reference}. Please contact the Registration Desk to request a correction."
        )
        
    confirmed_id = normalize_national_id(national_id)
    # Safeguard: unique National ID check across members
    existing_id = db.query(Member).filter(
        ((Member.national_id == confirmed_id) | (Member.gazetted_national_id == confirmed_id)),
        Member.id != member_id
    ).first()
    if existing_id:
        raise HTTPException(status_code=400, detail="This National ID/Passport number is already registered to another Member.")

    # Save document files if provided
    if id_document and id_document.filename:
        member.id_document_path = validate_and_save_upload(id_document, member.id, "national_id")
    if iebc_cert and iebc_cert.filename:
        member.iebc_cert_path = validate_and_save_upload(iebc_cert, member.id, "iebc_cert")
    if passport_photo and passport_photo.filename:
        member.passport_photo_path = validate_and_save_upload(passport_photo, member.id, "photo")

    # Update member biodata
    member.gender = gender.strip()
    member.date_of_birth = date_of_birth.strip()
    member.national_id = confirmed_id
    member.identity_verified_at = datetime.now(timezone.utc)
    member.identity_verified_by = "SELF_SERVICE"
    member.identity_verification_method = "NATIONAL_ID_MATCH"
    member.onboarding_channel = "SELF_SERVICE"
    member.phone = phone.strip()
    member.email = email.strip()
    member.kra_pin = kra_pin.strip().upper()
    member.postal_address = postal_address.strip()
    member.qualifications = qualifications.strip() if qualifications else None
    
    # Personal Assistant / Next of Kin fields
    effective_pa_name = (pa_name or next_of_kin_name or "").strip()
    effective_pa_phone = (pa_phone or next_of_kin_phone or "").strip()
    effective_pa_email = (pa_email or next_of_kin_email or "").strip() if (pa_email or next_of_kin_email) else None
    
    member.pa_name = effective_pa_name
    member.pa_phone = effective_pa_phone
    member.pa_email = effective_pa_email
    member.next_of_kin_name = effective_pa_name
    member.next_of_kin_relation = (next_of_kin_relation or "Personal Assistant").strip()
    member.next_of_kin_phone = effective_pa_phone
    member.next_of_kin_email = effective_pa_email
    
    # Generate reference number if not already assigned
    if not member.submission_reference:
        ref_seq = str(member.id).zfill(4)
        member.submission_reference = f"MORS-14P-{ref_seq}"
        
    member.submitted_at = datetime.now(timezone.utc)
    member.is_submission_locked = True
    member.reopened_for_correction = False
    
    if member.stage == "GAZETTED":
        member.stage = "SUBMITTED_ONLINE"
        
    db.commit()
    db.refresh(member)
    
    # Queue confirmation email
    queue_onboarding_confirmation_email(db, member)
    
    log_audit(
        db, None, "SUBMIT", "MEMBER", str(member.id),
        f"Member {member.full_name} completed online onboarding with reference {member.submission_reference} after a gazetted identity match.",
        request
    )
    
    return {
        "success": True,
        "message": "Onboarding information successfully submitted.",
        "reference_number": member.submission_reference,
        "member_name": member.full_name,
        "category": member.category,
        "submitted_at": member.submitted_at.isoformat()
    }
