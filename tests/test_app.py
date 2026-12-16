
import pytest

from app import (
    app,
    allowed_file,
    user_required,
    admin_required,
    calculate_job_match
)


# ============================================================
# TEST 1: HOME PAGE
# ============================================================

def test_home_page():

    client = app.test_client()

    response = client.get("/")

    assert response.status_code == 200


# ============================================================
# TEST 2: PDF RESUME VALIDATION
# ============================================================

def test_valid_pdf_file():

    assert allowed_file("resume.pdf") is True


def test_uppercase_pdf_file():

    assert allowed_file("RESUME.PDF") is True


def test_invalid_file():

    assert allowed_file("resume.docx") is False


# ============================================================
# TEST 3: USER AUTHENTICATION CHECK
# ============================================================

def test_user_required():

    with app.test_request_context("/"):

        from flask import session

        session["user_id"] = 10
        session["role"] = "user"

        assert user_required() is True


# ============================================================
# TEST 4: ADMIN AUTHENTICATION CHECK
# ============================================================

def test_admin_required():

    with app.test_request_context("/"):

        from flask import session

        session["user_id"] = 1
        session["role"] = "admin"

        assert admin_required() is True


# ============================================================
# TEST 5: JOB MATCH SCORE
# ============================================================

def test_job_match_score():

    user_skills = "Python, Flask, MySQL"

    job_skills = "Python, Flask, SQL"

    result = calculate_job_match(
        user_skills,
        job_skills
    )

    assert result["score"] == 67

    assert "Python" in result["matched"]

    assert "Flask" in result["matched"]

    assert "SQL" in result["missing"]


# ============================================================
# TEST 6: JOB WITH NO RECOGNIZED SKILLS
# ============================================================

def test_no_recognized_job_skills():

    result = calculate_job_match(
        "Python",
        "General responsibilities and workplace activities"
    )

    assert result["score"] is None

    assert result["matched"] == []

    assert result["missing"] == []
