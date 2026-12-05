import pytest
from fastapi.testclient import TestClient
from app.core.database import SessionLocal
from app.models.models import Member, User
from main import app

client = TestClient(app)

def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}

def test_login_success():
    res = client.post("/api/v1/auth/login", json={
        "username": "clerk.lp",
        "password": "Password123!"
    })
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    assert data["user"]["unit"] == "CLERK_LP"
    assert data["user"]["role"] == "SUPER_USER"

def test_portal_search():
    res = client.get("/api/v1/portal/search?q=Kariuki")
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, list)
    if len(data) > 0:
        assert "full_name" in data[0]
        assert "category" in data[0]
        assert "national_id" not in data[0]
        assert "phone" not in data[0]
        assert "email" not in data[0]

def test_portal_prefill():
    res = client.get("/api/v1/portal/member/1")
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == 1
    assert "full_name" in data
    assert "party" in data
    assert "national_id" not in data
    assert "phone" not in data
    assert "kra_pin" not in data
    assert "email" not in data

def test_dashboard_summary():
    # Login as clerk office to view dashboard
    login_res = client.post("/api/v1/auth/login", json={
        "username": "clerk.office",
        "password": "Password123!"
    })
    token = login_res.json()["access_token"]
    
    res = client.get("/api/v1/dashboards/summary", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert "funnel" in data
    assert data["funnel"]["total_gazetted"] == 349
    assert len(data["unit_progress"]) == 5

def test_demographic_insights():
    login_res = client.post("/api/v1/auth/login", json={
        "username": "clerk.office",
        "password": "Password123!"
    })
    token = login_res.json()["access_token"]
    
    res = client.get("/api/v1/dashboards/insights", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert "avg_age" in data
    assert "female_share_pct" in data
    assert "party_breakdown" in data

def test_clearance_unit_restrictions():
    # Media relations user should not be able to tick ICT biometrics
    login_res = client.post("/api/v1/auth/login", json={
        "username": "media.lead",
        "password": "Password123!"
    })
    token = login_res.json()["access_token"]
    
    res = client.post("/api/v1/clearance/ict/biometrics", json={
        "member_id": 1,
        "collected": True
    }, headers={"Authorization": f"Bearer {token}"})
    
    assert res.status_code == 403  # Forbidden for non-ICT

def _login(username):
    res = client.post("/api/v1/auth/login", json={
        "username": username,
        "password": "Password123!"
    })
    assert res.status_code == 200
    return res.json()["access_token"]

def _pdf_with_lines(lines):
    content = ["BT", "/F1 11 Tf", "48 740 Td"]
    for index, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if index:
            content.append("0 -16 Td")
        content.append(f"({escaped}) Tj")
    content.append("ET")
    stream = "\n".join(content).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        (b"<< /Length %d >>\nstream\n" % len(stream)) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(output)
    output += f"xref\n0 {len(objects) + 1}\n".encode()
    output += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        output += f"{offset:010d} 00000 n \n".encode()
    output += (
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF"
    ).encode()
    return bytes(output)

def test_media_cannot_open_another_department_queue():
    token = _login("media.lead")
    res = client.get(
        "/api/v1/clearance/queue/ICT",
        headers={"Authorization": f"Bearer {token}"}
    )
    assert res.status_code == 403

def test_pdf_extracts_members_and_ignores_preamble():
    from app.services.gazette_service import parse_gazette_pdf
    pdf = _pdf_with_lines([
        "THE KENYA GAZETTE",
        "GAZETTE NOTICE NO. 170",
        "IN EXERCISE OF THE POWERS conferred upon the Commission by the Constitution of Kenya and the Elections Act",
        "MEMBERS OF THE NATIONAL ASSEMBLY",
        "OCHIENG  John Otieno  Nairobi  Embakasi East  Orange Democratic Movement",
        "COUNTY WOMAN REPRESENTATIVE",
        "CHEBET  Faith Wanjiku  Nakuru  United Democratic Alliance",
    ])
    items, warnings = parse_gazette_pdf(pdf)
    names = {item.full_name for item in items}
    assert "OCHIENG John Otieno" in names
    assert any(item.category == "WOMAN_REP" and "CHEBET" in item.surname for item in items)
    assert all("GAZETTE" not in item.surname.upper() for item in items)
    assert not any("EXERCISE" in item.full_name.upper() for item in items)
    assert warnings == [] or isinstance(warnings, list)

def test_preview_returns_the_full_member_list():
    token = _login("ict.lead")
    rows = ["Surname,Other Names,Constituency,County,Party,Category"]
    rows.extend([
        f"Testsurname{i},Othername{i},ZZ Seat {i},Nairobi,United Democratic Alliance,MP"
        for i in range(20)
    ])
    res = client.post(
        "/api/v1/gazette/preview",
        files={"file": ("notice.csv", "\n".join(rows), "text/csv")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["total_parsed"] == 20
    assert len(data["records"]) == 20
    assert len(data["sample_records"]) == 15

def test_overwrite_keeps_biodata_for_the_same_person():
    from app.core.database import SessionLocal
    from app.models.models import Member
    from app.api.routes.gazette import apply_gazette_notice
    from app.schemas.schemas import MemberGazetteItem

    db = SessionLocal()
    try:
        member = Member(
            surname="Zzkeep",
            other_names="Biodata",
            full_name="Zzkeep Biodata",
            category="MP",
            constituency="ZZ Keep Seat",
            county="Nairobi",
            party="Independent",
            national_id="ZZ-KEEP-100",
            email="zzkeep@example.com",
            stage="SUBMITTED_ONLINE",
            status="ACTIVE",
        )
        db.add(member)
        db.flush()
        same = MemberGazetteItem(
            surname="Zzkeep",
            other_names="Biodata",
            full_name="Zzkeep Biodata",
            category="MP",
            constituency="ZZ Keep Seat",
            county="Nairobi",
            party="United Democratic Alliance",
        )
        result = apply_gazette_notice(db, [same], "TEST-KEEP", True, False, False)
        db.flush()
        db.refresh(member)
        assert result["updated"] == 1
        assert member.national_id == "ZZ-KEEP-100"
        assert member.email == "zzkeep@example.com"
        assert member.party == "United Democratic Alliance"
        assert member.stage == "SUBMITTED_ONLINE"

        changed = MemberGazetteItem(
            surname="Zznew",
            other_names="Person",
            full_name="Zznew Person",
            category="MP",
            constituency="ZZ Keep Seat",
            county="Nairobi",
            party="Orange Democratic Movement",
        )
        replaced = apply_gazette_notice(db, [changed], "TEST-REPLACE", True, False, False)
        db.flush()
        db.refresh(member)
        assert replaced["replaced"] == 1
        assert member.status == "SUPERSEDED"
        assert member.national_id == "ZZ-KEEP-100"
        created = db.query(Member).filter(Member.full_name == "Zznew Person").one()
        assert created.stage == "GAZETTED"
        assert created.national_id is None
    finally:
        db.rollback()
        db.close()

def test_partial_overwrite_requires_confirmation():
    from app.core.database import SessionLocal
    from app.api.routes.gazette import apply_gazette_notice
    from app.schemas.schemas import MemberGazetteItem
    from fastapi import HTTPException

    db = SessionLocal()
    item = MemberGazetteItem(
        surname="Zzpartial",
        other_names="Notice",
        full_name="Zzpartial Notice",
        category="MP",
        constituency="ZZ Partial Seat",
        county="Nairobi",
        party="Independent",
    )
    try:
        apply_gazette_notice(db, [item], "TEST-PARTIAL", True, True, False)
        raise AssertionError("Partial overwrite should have been refused")
    except HTTPException as exc:
        assert exc.status_code == 400
    finally:
        db.rollback()
        db.close()

def test_desk_verification_marks_member_onboarded():
    from app.core.database import SessionLocal
    from app.models.models import Member

    db = SessionLocal()
    member = Member(
        surname="Zzonboard",
        other_names="Desk",
        full_name="Zzonboard Desk",
        category="MP",
        constituency="ZZ Onboard Seat",
        county="Nairobi",
        party="Independent",
        status="ACTIVE",
        stage="SUBMITTED_ONLINE",
    )
    db.add(member)
    db.commit()
    member_id = member.id
    db.close()
    try:
        token = _login("clerk.lp")
        res = client.post("/api/v1/desk/verify-documents", json={
            "member_id": member_id,
            "verified": True,
            "biodata_confirmed": True,
            "notes": "Originals matched the submitted particulars."
        }, headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 200
        assert res.json()["stage"] == "DESK_CHECKED_IN"
    finally:
        cleanup = SessionLocal()
        cleanup.query(Member).filter(Member.id == member_id).delete()
        cleanup.commit()
        cleanup.close()

def test_unit_report_is_limited_to_the_department():
    media = _login("media.lead")
    denied = client.get("/api/v1/reports/unit_security", headers={"Authorization": f"Bearer {media}"})
    assert denied.status_code == 403
    own = client.get("/api/v1/reports/unit_media", headers={"Authorization": f"Bearer {media}"})
    assert own.status_code == 200
    body = own.json()
    assert body["cleared"] + body["pending"] == body["total"]
    keys = [column["key"] for column in body["columns"]]
    assert "photo" in keys
    assert "bank_account" not in keys

def test_full_biodata_is_for_the_clerk_office_and_hr():
    security = _login("security.lead")
    denied = client.get("/api/v1/reports/full_biodata", headers={"Authorization": f"Bearer {security}"})
    assert denied.status_code == 403
    hr = _login("hr.finance")
    allowed = client.get("/api/v1/reports/full_biodata", headers={"Authorization": f"Bearer {hr}"})
    assert allowed.status_code == 200
    assert allowed.json()["kind"] == "full_biodata"

def test_only_the_administrator_can_withdraw_the_gazette():
    ict = _login("ict.lead")
    denied = client.post(
        "/api/v1/gazette/withdraw",
        json={"confirmation": "WITHDRAW GAZETTE"},
        headers={"Authorization": f"Bearer {ict}"},
    )
    assert denied.status_code == 403
    admin = _login("admin")
    unconfirmed = client.post(
        "/api/v1/gazette/withdraw",
        json={"confirmation": "no"},
        headers={"Authorization": f"Bearer {admin}"},
    )
    assert unconfirmed.status_code == 400

def test_clearing_the_register_rolls_back_with_the_session():
    from app.core.database import SessionLocal
    from app.models.models import Member
    from app.api.routes.gazette import clear_member_register

    db = SessionLocal()
    try:
        before = db.query(Member).count()
        assert before > 0
        removed = clear_member_register(db)
        assert removed == before
        assert db.query(Member).count() == 0
        db.rollback()
        assert db.query(Member).count() == before
    finally:
        db.rollback()
        db.close()

def _cleanup_member(member_id):
    from app.models.models import ClearanceLog, IdentityAttempt, EmailOutbox
    cleanup = SessionLocal()
    cleanup.query(ClearanceLog).filter(ClearanceLog.member_id == member_id).delete()
    cleanup.query(IdentityAttempt).filter(IdentityAttempt.member_id == member_id).delete()
    member = cleanup.query(Member).filter(Member.id == member_id).first()
    if member and member.submission_reference:
        cleanup.query(EmailOutbox).filter(EmailOutbox.reference_no == member.submission_reference).delete()
    cleanup.query(Member).filter(Member.id == member_id).delete()
    cleanup.commit()
    cleanup.close()

def _gazetted_member(full_name, gazetted_id=None, **extra):
    surname, other = full_name.split(" ", 1)
    member = Member(
        surname=surname,
        other_names=other,
        full_name=full_name,
        category="MP",
        constituency=f"ZZ {surname} Seat",
        county="Nairobi",
        party="Independent",
        status="ACTIVE",
        stage="GAZETTED",
        gazetted_national_id=gazetted_id,
        phone="0712000000",
        email="hidden@example.com",
        kra_pin="A000000000Z",
        national_id="77776666" if gazetted_id is None else None,
        **extra,
    )
    db = SessionLocal()
    db.add(member)
    db.commit()
    member_id = member.id
    db.close()
    return member_id

def test_pdf_extracts_a_national_id_column():
    from app.services.gazette_service import parse_gazette_pdf
    pdf = _pdf_with_lines([
        "MEMBERS OF THE NATIONAL ASSEMBLY",
        "OCHIENG  John Otieno  32345678  Nairobi  Embakasi East  Orange Democratic Movement",
    ])
    items, _warnings = parse_gazette_pdf(pdf)
    matched = [item for item in items if item.surname == "OCHIENG"]
    assert matched
    assert matched[0].national_id == "32345678"
    assert matched[0].constituency == "Embakasi East"

def test_spreadsheet_flags_a_duplicate_national_id_before_import():
    token = _login("ict.lead")
    csv_body = "\n".join([
        "Surname,Other Names,Constituency,County,Party,Category,National ID",
        "Zzdup,One,ZZ Dup Seat A,Nairobi,Independent,MP,45678901",
        "Zzdup,Two,ZZ Dup Seat B,Nairobi,Independent,MP,45678901",
    ])
    res = client.post(
        "/api/v1/gazette/preview",
        files={"file": ("notice.csv", csv_body, "text/csv")},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    notes = [row.get("review_notes") for row in res.json()["records"]]
    assert notes.count("Duplicate National ID in this notice.") == 2

def test_public_profile_hides_identity_until_the_gazetted_id_matches():
    member_id = _gazetted_member("Zzverify Portal", "45670011")
    try:
        exposed = client.get(f"/api/v1/portal/member/{member_id}")
        assert exposed.status_code == 200
        assert "national_id" not in exposed.json()
        assert "phone" not in exposed.json()
        assert "email" not in exposed.json()

        wrong = client.post("/api/v1/portal/verify", json={"member_id": member_id, "national_id": "11111111"})
        assert wrong.status_code == 403
        assert "45670011" not in wrong.text

        blocked = client.post("/api/v1/portal/submit", data={
            "member_id": member_id,
            "gender": "MALE",
            "date_of_birth": "1980-01-01",
            "national_id": "45670011",
            "phone": "0711111111",
            "email": "zzverify@example.com",
            "kra_pin": "A111111111K",
            "postal_address": "P.O. Box 1",
        })
        assert blocked.status_code == 403

        verified = client.post("/api/v1/portal/verify", json={"member_id": member_id, "national_id": "45670011"})
        assert verified.status_code == 200
        token = verified.json()["verification_token"]
        opened = client.get(f"/api/v1/portal/member/{member_id}", params={"verification_token": token})
        assert opened.status_code == 200
        assert "kra_pin" not in opened.json()

        saved = client.post("/api/v1/portal/submit", data={
            "member_id": member_id,
            "gender": "MALE",
            "date_of_birth": "1980-01-01",
            "national_id": "45670011",
            "phone": "0711111111",
            "email": "zzverify@example.com",
            "kra_pin": "A111111111K",
            "postal_address": "P.O. Box 1",
            "verification_token": token,
            "pa_name": "Jane Aide",
            "pa_phone": "0722000000",
        })
        assert saved.status_code == 200
        again = client.post("/api/v1/portal/submit", data={
            "member_id": member_id,
            "gender": "MALE",
            "date_of_birth": "1980-01-01",
            "national_id": "45670011",
            "phone": "0711111111",
            "email": "zzverify@example.com",
            "kra_pin": "A111111111K",
            "postal_address": "P.O. Box 1",
            "verification_token": token,
        })
        assert again.status_code == 400
    finally:
        _cleanup_member(member_id)

def test_repeated_wrong_ids_are_rate_limited():
    member_id = _gazetted_member("Zzlimit Portal", "45670022")
    try:
        for _ in range(8):
            res = client.post("/api/v1/portal/verify", json={"member_id": member_id, "national_id": "22222222"})
            assert res.status_code == 403
        blocked = client.post("/api/v1/portal/verify", json={"member_id": member_id, "national_id": "45670022"})
        assert blocked.status_code == 429
    finally:
        _cleanup_member(member_id)

def test_assisted_onboarding_is_limited_to_the_registration_desk():
    member_id = _gazetted_member("Zzassist Desk")
    try:
        media = _login("media.lead")
        denied = client.post("/api/v1/desk/assisted-onboard", json={
            "member_id": member_id,
            "national_id": "45670033",
            "gender": "FEMALE",
            "date_of_birth": "1982-02-02",
            "phone": "0733000000",
            "email": "zzassist@example.com",
            "kra_pin": "A222222222K",
            "postal_address": "P.O. Box 2",
            "verification_method": "PHYSICAL_NATIONAL_ID",
        }, headers={"Authorization": f"Bearer {media}"})
        assert denied.status_code == 403

        clerk = _login("clerk.lp")
        saved = client.post("/api/v1/desk/assisted-onboard", json={
            "member_id": member_id,
            "national_id": "45670033",
            "gender": "FEMALE",
            "date_of_birth": "1982-02-02",
            "phone": "0733000000",
            "email": "zzassist@example.com",
            "kra_pin": "A222222222K",
            "postal_address": "P.O. Box 2",
            "verification_method": "PHYSICAL_NATIONAL_ID",
        }, headers={"Authorization": f"Bearer {clerk}"})
        assert saved.status_code == 200
        assert saved.json()["onboarding_channel"] == "ASSISTED"
        db = SessionLocal()
        member = db.query(Member).filter(Member.id == member_id).one()
        assert member.gazetted_national_id == "45670033"
        assert member.assisted_by_name
        assert member.stage == "SUBMITTED_ONLINE"
        db.close()

        duplicate = client.post("/api/v1/portal/verify", json={
            "member_id": member_id,
            "national_id": "45670033",
        })
        assert duplicate.status_code == 400
    finally:
        _cleanup_member(member_id)
