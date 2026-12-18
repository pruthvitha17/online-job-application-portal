
import os
import re
import csv
from io import StringIO
from datetime import date, datetime

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    session,
    flash,
    send_from_directory,
    url_for,
    make_response
)

from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from database import get_db_connection


app = Flask(__name__)
app.secret_key = "jobportal_secret_key"

UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"pdf"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# ============================================================
# DATABASE SETUP
# ============================================================

def ensure_column(cursor, table_name, column_name, column_definition):

    cursor.execute(
        f"SHOW COLUMNS FROM `{table_name}` LIKE %s",
        (column_name,)
    )

    if not cursor.fetchone():

        cursor.execute(
            f"ALTER TABLE `{table_name}` ADD COLUMN `{column_name}` {column_definition}"
        )


def ensure_database_features():

    db = get_db_connection()

    try:

        with db.cursor() as cursor:

            ensure_column(cursor, "jobs", "company_address", "VARCHAR(255) NULL")
            ensure_column(cursor, "jobs", "job_type", "VARCHAR(50) NULL")
            ensure_column(cursor, "jobs", "application_deadline", "DATE NULL")
            ensure_column(cursor, "jobs", "selection_type", "VARCHAR(100) NULL")

            ensure_column(cursor, "applications", "next_step_details", "TEXT NULL")

            ensure_column(cursor, "users", "phone", "VARCHAR(30) NULL")
            ensure_column(cursor, "users", "skills", "TEXT NULL")
            ensure_column(cursor, "users", "education", "TEXT NULL")

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS job_bookmarks (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    job_id INT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE KEY unique_user_job (user_id, job_id)
                ) ENGINE=InnoDB
                """
            )

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS application_status_history (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    application_id INT NOT NULL,
                    status VARCHAR(30) NOT NULL,
                    changed_by INT NULL,
                    details TEXT NULL,
                    changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_history_application (application_id)
                ) ENGINE=InnoDB
                """
            )

        db.commit()
        print("Database feature checks completed.")

    except Exception as error:

        db.rollback()
        print("Database feature setup warning:", error)

    finally:
        db.close()


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def allowed_file(filename):

    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def user_required():

    return (
        "user_id" in session
        and session.get("role") == "user"
    )


def admin_required():

    return (
        "user_id" in session
        and session.get("role") == "admin"
    )


def parse_deadline(value):

    value = (value or "").strip()
    return value if value else None


# ============================================================
# JOB MATCH SCORE
# ============================================================

JOB_SKILLS = [
    "Python", "Java", "JavaScript", "HTML", "CSS",
    "Flask", "Django", "MySQL", "SQL", "PostgreSQL",
    "MongoDB", "React", "Node.js", "PHP", "C++",
    "C#", "Git", "GitHub", "Docker", "Linux",
    "AWS", "Azure", "Excel", "Power BI", "Tableau",
    "Pandas", "NumPy", "Machine Learning", "Deep Learning",
    "TensorFlow", "PyTorch", "NLP", "OpenCV",
    "REST API", "OOP", "Data Analysis",
    "Communication", "Problem Solving"
]


def extract_job_skills(text):

    text = text or ""
    found = []

    for skill in JOB_SKILLS:

        pattern = (
            r"(?<![A-Za-z0-9])"
            + re.escape(skill)
            + r"(?![A-Za-z0-9])"
        )

        if re.search(pattern, text, re.IGNORECASE):
            found.append(skill)

    return found


def calculate_job_match(user_skills, job_text):

    candidate_skills = extract_job_skills(user_skills)
    required_skills = extract_job_skills(job_text)

    if not required_skills:

        return {
            "score": None,
            "matched": [],
            "missing": []
        }

    candidate_lookup = {
        skill.casefold() for skill in candidate_skills
    }

    matched = [
        skill for skill in required_skills
        if skill.casefold() in candidate_lookup
    ]

    missing = [
        skill for skill in required_skills
        if skill.casefold() not in candidate_lookup
    ]

    score = round(
        len(matched) / len(required_skills) * 100
    )

    return {
        "score": score,
        "matched": matched,
        "missing": missing
    }


# ============================================================
# HOME PAGE
# ============================================================

@app.route("/")
def home():

    return render_template("index.html")


# ============================================================
# USER REGISTRATION
# ============================================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form["name"].strip()
        email = request.form["email"].strip()
        password = request.form["password"]

        hashed_password = generate_password_hash(password)

        db = get_db_connection()

        try:

            with db.cursor() as cursor:

                cursor.execute(
                    """
                    INSERT INTO users
                    (name, email, password, role)

                    VALUES (%s, %s, %s, 'user')
                    """,
                    (name, email, hashed_password)
                )

            db.commit()

            flash("Registration successful! Please login.")

            return redirect("/user-login")

        except Exception:

            db.rollback()

            flash("Email already exists or registration failed.")

        finally:

            db.close()

    return render_template("register.html")


# ============================================================
# ADMIN LOGIN
# ============================================================

@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        email = request.form["email"].strip()
        password = request.form["password"]

        db = get_db_connection()

        try:

            with db.cursor() as cursor:

                cursor.execute(
                    "SELECT * FROM users WHERE email = %s",
                    (email,)
                )

                user = cursor.fetchone()

        finally:

            db.close()

        if (
            user
            and check_password_hash(user["password"], password)
            and user["role"] == "admin"
        ):

            session.clear()

            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = "admin"

            return redirect("/admin")

        flash("Invalid admin email or password.")

    return render_template("admin_login.html")


# ============================================================
# USER LOGIN
# ============================================================

@app.route("/user-login", methods=["GET", "POST"])
def user_login():

    if request.method == "POST":

        email = request.form["email"].strip()
        password = request.form["password"]

        db = get_db_connection()

        try:

            with db.cursor() as cursor:

                cursor.execute(
                    "SELECT * FROM users WHERE email = %s",
                    (email,)
                )

                user = cursor.fetchone()

        finally:

            db.close()

        if (
            user
            and check_password_hash(user["password"], password)
            and user["role"] == "user"
        ):

            session.clear()

            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = "user"

            return redirect("/user-dashboard")

        flash("Invalid user email or password.")

    return render_template("user_login.html")


# ============================================================
# USER DASHBOARD
# ============================================================

@app.route("/user-dashboard")
def user_dashboard():

    if not user_required():

        return redirect("/user-login")

    db = get_db_connection()

    try:

        with db.cursor() as cursor:

            cursor.execute(
                "SELECT COUNT(*) AS total_jobs FROM jobs"
            )

            total_jobs = cursor.fetchone()["total_jobs"]

            cursor.execute(
                """
                SELECT COUNT(*) AS total_applications
                FROM applications
                WHERE user_id = %s
                """,
                (session["user_id"],)
            )

            total_applications = cursor.fetchone()["total_applications"]

            cursor.execute(
                """
                SELECT COUNT(*) AS updated_applications
                FROM applications
                WHERE user_id = %s AND status != 'Pending'
                """,
                (session["user_id"],)
            )

            updated_applications = cursor.fetchone()["updated_applications"]

            cursor.execute(
                """
                SELECT jobs.*
                FROM job_bookmarks
                JOIN jobs ON job_bookmarks.job_id = jobs.id
                WHERE job_bookmarks.user_id = %s
                ORDER BY job_bookmarks.created_at DESC
                """,
                (session["user_id"],)
            )

            saved_job_list = cursor.fetchall()

    finally:

        db.close()

    return render_template(
        "user_dashboard.html",
        name=session["name"],
        total_jobs=total_jobs,
        total_applications=total_applications,
        updated_applications=updated_applications,
        saved_jobs=len(saved_job_list),
        saved_job_list=saved_job_list
    )


# ============================================================
# OLD LOGIN URL
# ============================================================

@app.route("/login")
def login():

    return redirect("/user-login")


# ============================================================
# AVAILABLE JOBS AND JOB MATCH SCORE
# ============================================================

@app.route("/jobs")
def jobs():

    if not user_required():

        return redirect("/user-login")

    search = request.args.get("search", "").strip()
    location = request.args.get("location", "").strip()

    conditions = [
        "(application_deadline IS NULL OR application_deadline >= CURDATE())"
    ]

    params = []

    if search:

        conditions.append(
            "(title LIKE %s OR company LIKE %s OR description LIKE %s)"
        )

        value = f"%{search}%"

        params.extend([value, value, value])

    if location:

        conditions.append("location LIKE %s")

        params.append(f"%{location}%")

    sql = (
        "SELECT * FROM jobs WHERE "
        + " AND ".join(conditions)
        + " ORDER BY id DESC"
    )

    db = get_db_connection()

    try:

        with db.cursor() as cursor:

            cursor.execute(sql, tuple(params))

            job_list = cursor.fetchall()

            cursor.execute(
                """
                SELECT skills
                FROM users
                WHERE id = %s
                """,
                (session["user_id"],)
            )

            profile = cursor.fetchone()

            user_skills = (
                profile.get("skills") or ""
                if profile else ""
            )

            cursor.execute(
                """
                SELECT job_id
                FROM job_bookmarks
                WHERE user_id = %s
                """,
                (session["user_id"],)
            )

            saved_job_ids = {
                row["job_id"] for row in cursor.fetchall()
            }

            for job in job_list:

                job_text = job.get("required_skills") or job.get("description") or ""

                match = calculate_job_match(
                    user_skills,
                    job_text
                )

                job["match_score"] = match["score"]
                job["matched_skills"] = match["matched"]
                job["missing_skills"] = match["missing"]

    finally:

        db.close()

    return render_template(
        "jobs.html",
        jobs=job_list,
        search=search,
        location=location,
        saved_job_ids=saved_job_ids
    )

# ============================================================
# SAVE OR REMOVE BOOKMARKED JOBS
# ============================================================

@app.route("/jobs/bookmark/<int:job_id>", methods=["POST"])
def toggle_job_bookmark(job_id):

    if not user_required():

        return redirect("/user-login")

    db = get_db_connection()

    try:

        with db.cursor() as cursor:

            cursor.execute(
                "SELECT id FROM jobs WHERE id = %s",
                (job_id,)
            )

            if not cursor.fetchone():

                flash("Job not found.")

                return redirect("/jobs")

            cursor.execute(
                """
                SELECT id
                FROM job_bookmarks
                WHERE user_id = %s AND job_id = %s
                """,
                (session["user_id"], job_id)
            )

            existing = cursor.fetchone()

            if existing:

                cursor.execute(
                    "DELETE FROM job_bookmarks WHERE id = %s",
                    (existing["id"],)
                )

                flash("Job removed from saved jobs.")

            else:

                cursor.execute(
                    """
                    INSERT INTO job_bookmarks
                    (user_id, job_id)
                    VALUES (%s, %s)
                    """,
                    (session["user_id"], job_id)
                )

                flash("Job saved successfully.")

        db.commit()

    except Exception as error:

        db.rollback()

        print("Bookmark error:", error)

        flash("Could not update saved jobs. Please try again.")

    finally:

        db.close()

    next_page = request.form.get("next_page", "/jobs")

    allowed_pages = {
        "/jobs",
        "/user-dashboard#saved-jobs"
    }

    if next_page not in allowed_pages:

        next_page = "/jobs"

    return redirect(next_page)


# ============================================================
# SAVED JOBS URL
# REDIRECT TO USER DASHBOARD
# ============================================================

@app.route("/saved-jobs")
def saved_jobs():

    if not user_required():

        return redirect("/user-login")

    return redirect("/user-dashboard#saved-jobs")


# ============================================================
# APPLY FOR A JOB
# ============================================================

@app.route("/apply/<int:job_id>", methods=["GET", "POST"])
def apply(job_id):

    if not user_required():

        return redirect("/user-login")

    db = get_db_connection()

    try:

        with db.cursor() as cursor:

            cursor.execute(
                "SELECT * FROM jobs WHERE id = %s",
                (job_id,)
            )

            job = cursor.fetchone()

    finally:

        db.close()

    if not job:

        flash("Job not found.")

        return redirect("/jobs")

    deadline = job.get("application_deadline")

    if deadline:

        if isinstance(deadline, datetime):

            deadline = deadline.date()

        elif isinstance(deadline, str):

            deadline = datetime.strptime(
                deadline,
                "%Y-%m-%d"
            ).date()

        if deadline < date.today():

            flash("The application deadline for this job has passed.")

            return redirect("/jobs")

    if request.method == "POST":

        if "resume" not in request.files:

            flash("Please upload your resume.")

            return redirect(request.url)

        resume = request.files["resume"]

        if resume.filename == "":

            flash("Please select a resume.")

            return redirect(request.url)

        if not allowed_file(resume.filename):

            flash("Only PDF resumes are allowed.")

            return redirect(request.url)

        filename = secure_filename(resume.filename)

        filename = (
            f"{session['user_id']}_"
            f"{datetime.now().strftime('%Y%m%d%H%M%S')}_"
            f"{filename}"
        )

        resume_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            filename
        )

        resume.save(resume_path)

        db = get_db_connection()

        try:

            with db.cursor() as cursor:

                cursor.execute(
                    """
                    INSERT INTO applications
                    (user_id, job_id, resume)
                    VALUES (%s, %s, %s)
                    """,
                    (
                        session["user_id"],
                        job_id,
                        filename
                    )
                )

                application_id = cursor.lastrowid

                cursor.execute(
                    """
                    INSERT INTO application_status_history
                    (application_id, status, changed_by, details)
                    VALUES (%s, 'Pending', %s, %s)
                    """,
                    (
                        application_id,
                        session["user_id"],
                        "Application submitted"
                    )
                )

            db.commit()

            flash("Application submitted successfully!")

        except Exception as error:

            db.rollback()

            if os.path.exists(resume_path):

                os.remove(resume_path)

            print("Application error:", error)

            flash("Application could not be submitted. Please try again.")

        finally:

            db.close()

        return redirect("/my-applications")

    return render_template("apply.html", job=job)


# ============================================================
# MY APPLICATIONS
# ============================================================

@app.route("/my-applications")
def my_applications():

    if not user_required():

        return redirect("/user-login")

    db = get_db_connection()

    try:

        with db.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    applications.id,
                    applications.resume,
                    applications.status,
                    applications.applied_at,
                    applications.next_step_details,
                    jobs.title,
                    jobs.company,
                    jobs.company_address

                FROM applications

                JOIN jobs ON applications.job_id = jobs.id

                WHERE applications.user_id = %s

                ORDER BY applications.applied_at DESC
                """,
                (session["user_id"],)
            )

            application_list = cursor.fetchall()

    finally:

        db.close()

    return render_template(
        "my_applications.html",
        applications=application_list
    )


# ============================================================
# DOWNLOAD APPLICATION REPORT
# ============================================================

@app.route("/download-applications")
def download_application_report():

    if not user_required():

        return redirect("/user-login")

    db = get_db_connection()

    try:

        with db.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    applications.id,
                    jobs.title,
                    jobs.company,
                    applications.status,
                    applications.applied_at,
                    applications.next_step_details

                FROM applications

                JOIN jobs ON applications.job_id = jobs.id

                WHERE applications.user_id = %s

                ORDER BY applications.applied_at DESC
                """,
                (session["user_id"],)
            )

            applications = cursor.fetchall()

    finally:

        db.close()

    output = StringIO()

    writer = csv.writer(output)

    writer.writerow([
        "Application ID",
        "Job Title",
        "Company",
        "Application Status",
        "Applied Date",
        "Next Step Instructions"
    ])

    def safe_csv_value(value):

        if value is None:
            return ""

        text_value = str(value)

        if text_value.startswith(("=", "+", "-", "@", "\t", "\r")):

            text_value = "'" + text_value

        return text_value

    for application in applications:

        writer.writerow([
            safe_csv_value(application["id"]),
            safe_csv_value(application["title"]),
            safe_csv_value(application["company"]),
            safe_csv_value(application["status"]),
            safe_csv_value(application["applied_at"]),
            safe_csv_value(application["next_step_details"] or "Not provided")
        ])

    response = make_response(
        "\ufeff" + output.getvalue()
    )

    response.headers["Content-Disposition"] = (
        "attachment; filename=my_job_applications.csv"
    )

    response.headers["Content-Type"] = "text/csv; charset=utf-8"

    return response


# ============================================================
# APPLICATION TRACKING TIMELINE
# ============================================================

@app.route("/my-applications/timeline/<int:application_id>")
def application_timeline(application_id):

    if not user_required():

        return redirect("/user-login")

    db = get_db_connection()

    try:

        with db.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    applications.id,
                    applications.status,
                    applications.applied_at,
                    jobs.title,
                    jobs.company

                FROM applications

                JOIN jobs ON applications.job_id = jobs.id

                WHERE applications.id = %s
                AND applications.user_id = %s
                """,
                (
                    application_id,
                    session["user_id"]
                )
            )

            application = cursor.fetchone()

            if not application:

                flash("Application not found.")

                return redirect("/my-applications")

            cursor.execute(
                """
                SELECT status, details, changed_at

                FROM application_status_history

                WHERE application_id = %s

                ORDER BY changed_at ASC, id ASC
                """,
                (application_id,)
            )

            history = cursor.fetchall()

    finally:

        db.close()

    if not history:

        history = [{
            "status": "Pending",
            "details": "Application submitted",
            "changed_at": application["applied_at"]
        }]

    return render_template(
        "application_timeline.html",
        application=application,
        history=history
    )

@app.route("/profile", methods=["GET", "POST"])
def user_profile():

    if not user_required():
        return redirect("/user-login")

    db = get_db_connection()

    try:
        with db.cursor() as cursor:

            if request.method == "POST":

                name = request.form.get("name", "").strip()
                email = request.form.get("email", "").strip()
                phone = request.form.get("phone", "").strip()
                skills = request.form.get("skills", "").strip()
                education = request.form.get("education", "").strip()

                if not name or not email:
                    flash("Name and email are required.")

                else:
                    cursor.execute(
                        """
                        UPDATE users
                        SET
                            name = %s,
                            email = %s,
                            phone = %s,
                            skills = %s,
                            education = %s
                        WHERE id = %s AND role = 'user'
                        """,
                        (
                            name,
                            email,
                            phone,
                            skills,
                            education,
                            session["user_id"]
                        )
                    )

                    db.commit()
                    session["name"] = name

                    flash("Profile updated successfully.")
                    return redirect("/profile")

            cursor.execute(
                """
                SELECT id, name, email, phone, skills, education
                FROM users
                WHERE id = %s AND role = 'user'
                """,
                (session["user_id"],)
            )

            profile = cursor.fetchone()

    except Exception as error:

        db.rollback()
        print("Profile error:", error)

        flash("Could not update profile. Check the email address.")

        with db.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, name, email, phone, skills, education
                FROM users
                WHERE id = %s
                """,
                (session["user_id"],)
            )

            profile = cursor.fetchone()

    finally:
        db.close()

    return render_template(
        "profile.html",
        profile=profile
    )


# ============================================================
# ADMIN DASHBOARD
# ============================================================

@app.route("/admin")
def admin_dashboard():

    if not admin_required():
        return redirect("/admin-login")

    db = get_db_connection()

    try:
        with db.cursor() as cursor:

            cursor.execute(
                """
                SELECT COUNT(*) AS total_users
                FROM users
                WHERE role = 'user'
                """
            )

            total_users = cursor.fetchone()["total_users"]

            cursor.execute(
                "SELECT COUNT(*) AS total_jobs FROM jobs"
            )

            total_jobs = cursor.fetchone()["total_jobs"]

            cursor.execute(
                "SELECT COUNT(*) AS total_applications FROM applications"
            )

            total_applications = cursor.fetchone()["total_applications"]

            cursor.execute(
                """
                SELECT COUNT(*) AS pending_applications
                FROM applications
                WHERE status = 'Pending'
                """
            )

            pending_applications = cursor.fetchone()["pending_applications"]

            cursor.execute(
                """
                SELECT
                    applications.id,
                    users.name AS applicant_name,
                    users.email,
                    jobs.title,
                    jobs.company,
                    applications.resume,
                    applications.status,
                    applications.applied_at
                FROM applications
                JOIN users ON applications.user_id = users.id
                JOIN jobs ON applications.job_id = jobs.id
                ORDER BY applications.applied_at DESC
                """
            )

            all_applications = cursor.fetchall()

    finally:
        db.close()

    return render_template(
        "admin_dashboard.html",
        applications=all_applications,
        total_users=total_users,
        total_jobs=total_jobs,
        total_applications=total_applications,
        pending_applications=pending_applications
    )


# ============================================================
# ADMIN ANALYTICS
# ============================================================

@app.route("/admin/analytics")
def admin_analytics():

    if not admin_required():
        return redirect("/admin-login")

    db = get_db_connection()

    try:
        with db.cursor() as cursor:

            cursor.execute(
                """
                SELECT status, COUNT(*) AS total
                FROM applications
                GROUP BY status
                ORDER BY status
                """
            )

            status_summary = cursor.fetchall()

            cursor.execute(
                """
                SELECT
                    jobs.title,
                    jobs.company,
                    COUNT(applications.id) AS total_applications
                FROM jobs
                LEFT JOIN applications
                ON jobs.id = applications.job_id
                GROUP BY jobs.id, jobs.title, jobs.company
                ORDER BY total_applications DESC, jobs.title ASC
                LIMIT 10
                """
            )

            popular_jobs = cursor.fetchall()

            cursor.execute(
                """
                SELECT
                    DATE(applied_at) AS application_date,
                    COUNT(*) AS total
                FROM applications
                GROUP BY DATE(applied_at)
                ORDER BY application_date DESC
                LIMIT 14
                """
            )

            daily_applications = cursor.fetchall()

    finally:
        db.close()

    return render_template(
        "admin_analytics.html",
        status_summary=status_summary,
        popular_jobs=popular_jobs,
        daily_applications=daily_applications
    )


# ============================================================
# ADMIN - MANAGE JOBS
# ============================================================

@app.route("/admin/jobs", methods=["GET", "POST"])
def manage_jobs():

    if not admin_required():
        return redirect("/admin-login")

    db = get_db_connection()

    try:

        if request.method == "POST":

            title = request.form["title"].strip()
            company = request.form["company"].strip()

            company_address = request.form.get(
                "company_address", ""
            ).strip()

            location = request.form["location"].strip()
            description = request.form["description"].strip()
            salary = request.form["salary"].strip()

            job_type = request.form.get(
                "job_type", ""
            ).strip() or None

            application_deadline = parse_deadline(
                request.form.get("application_deadline")
            )

            selection_type = request.form.get(
                "selection_type", ""
            ).strip() or None

            with db.cursor() as cursor:

                cursor.execute(
                    """
                    INSERT INTO jobs
                    (
                        title,
                        company,
                        company_address,
                        location,
                        description,
                        salary,
                        job_type,
                        application_deadline,
                        selection_type
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        title,
                        company,
                        company_address,
                        location,
                        description,
                        salary,
                        job_type,
                        application_deadline,
                        selection_type
                    )
                )

            db.commit()

            flash("New job added successfully!")
            return redirect("/admin/jobs")

        with db.cursor() as cursor:

            cursor.execute(
                "SELECT * FROM jobs ORDER BY id DESC"
            )

            job_list = cursor.fetchall()

    except Exception as error:

        db.rollback()

        flash("Could not save or load jobs. Please check the job form fields.")

        print("Manage jobs error:", error)

        job_list = []

    finally:
        db.close()

    return render_template(
        "manage_jobs.html",
        jobs=job_list
    )


# ============================================================
# ADMIN - DELETE JOB
# ============================================================

@app.route("/admin/jobs/delete/<int:job_id>", methods=["POST"])
def delete_job(job_id):

    if not admin_required():
        return redirect("/admin-login")

    db = get_db_connection()

    try:
        with db.cursor() as cursor:

            cursor.execute(
                """
                SELECT COUNT(*) AS total
                FROM applications
                WHERE job_id = %s
                """,
                (job_id,)
            )

            result = cursor.fetchone()

            if result["total"] > 0:

                flash("This job has applications and cannot be deleted.")

            else:

                cursor.execute(
                    "DELETE FROM job_bookmarks WHERE job_id = %s",
                    (job_id,)
                )

                cursor.execute(
                    "DELETE FROM jobs WHERE id = %s",
                    (job_id,)
                )

                db.commit()

                flash("Job deleted successfully!")

    finally:
        db.close()

    return redirect("/admin/jobs")


# ============================================================
# ADMIN - EDIT JOB
# ============================================================

@app.route("/admin/jobs/edit/<int:job_id>", methods=["GET", "POST"])
def edit_job(job_id):

    if not admin_required():
        return redirect("/admin-login")

    db = get_db_connection()

    try:
        with db.cursor() as cursor:

            if request.method == "POST":

                cursor.execute(
                    """
                    SELECT job_type, application_deadline, selection_type
                    FROM jobs
                    WHERE id = %s
                    """,
                    (job_id,)
                )

                existing_job = cursor.fetchone()

                if not existing_job:

                    flash("Job not found.")
                    return redirect("/admin/jobs")

                title = request.form["title"].strip()
                company = request.form["company"].strip()

                company_address = request.form.get(
                    "company_address", ""
                ).strip()

                location = request.form["location"].strip()
                description = request.form["description"].strip()
                salary = request.form["salary"].strip()

                if "job_type" in request.form:

                    job_type = request.form.get(
                        "job_type", ""
                    ).strip() or None

                else:
                    job_type = existing_job["job_type"]

                if "application_deadline" in request.form:

                    application_deadline = parse_deadline(
                        request.form.get("application_deadline")
                    )

                else:
                    application_deadline = existing_job["application_deadline"]

                if "selection_type" in request.form:

                    selection_type = request.form.get(
                        "selection_type", ""
                    ).strip() or None

                else:
                    selection_type = existing_job["selection_type"]

                cursor.execute(
                    """
                    UPDATE jobs
                    SET
                        title = %s,
                        company = %s,
                        company_address = %s,
                        location = %s,
                        description = %s,
                        salary = %s,
                        job_type = %s,
                        application_deadline = %s,
                        selection_type = %s
                    WHERE id = %s
                    """,
                    (
                        title,
                        company,
                        company_address,
                        location,
                        description,
                        salary,
                        job_type,
                        application_deadline,
                        selection_type,
                        job_id
                    )
                )

                db.commit()

                flash("Job updated successfully!")
                return redirect("/admin/jobs")

            cursor.execute(
                "SELECT * FROM jobs WHERE id = %s",
                (job_id,)
            )

            job = cursor.fetchone()

    finally:
        db.close()

    if not job:

        flash("Job not found.")
        return redirect("/admin/jobs")

    return render_template(
        "edit_job.html",
        job=job
    )

# ============================================================
# ADMIN - MANAGE APPLICATIONS
# ============================================================

@app.route("/admin/applications")
def manage_applications():

    if not admin_required():
        return redirect("/admin-login")

    db = get_db_connection()

    try:
        with db.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    applications.id,
                    users.name,
                    users.email,
                    jobs.title,
                    jobs.company,
                    jobs.company_address,
                    applications.resume,
                    applications.status,
                    applications.applied_at,
                    applications.next_step_details
                FROM applications
                JOIN users ON applications.user_id = users.id
                JOIN jobs ON applications.job_id = jobs.id
                ORDER BY applications.applied_at DESC
                """
            )

            applications = cursor.fetchall()

    finally:
        db.close()

    return render_template(
        "manage_applications.html",
        applications=applications
    )


# ============================================================
# ADMIN - UPDATE APPLICATION STATUS
# ============================================================

@app.route(
    "/admin/applications/update/<int:application_id>",
    methods=["POST"]
)
def update_application_status(application_id):

    if not admin_required():
        return redirect("/admin-login")

    allowed_statuses = {
        "Pending",
        "Under Review",
        "Shortlisted",
        "Rejected",
        "Selected"
    }

    status = request.form.get("status")

    next_step_details = request.form.get(
        "next_step_details", ""
    ).strip()

    if status not in allowed_statuses:
        flash("Invalid application status.")
        return redirect("/admin/applications")

    db = get_db_connection()

    try:
        with db.cursor() as cursor:

            cursor.execute(
                """
                SELECT status
                FROM applications
                WHERE id = %s
                """,
                (application_id,)
            )

            application = cursor.fetchone()

            if not application:
                flash("Application not found.")
                return redirect("/admin/applications")

            previous_status = application["status"]

            cursor.execute(
                """
                UPDATE applications
                SET status = %s,
                    next_step_details = %s
                WHERE id = %s
                """,
                (
                    status,
                    next_step_details,
                    application_id
                )
            )

            if previous_status != status:

                cursor.execute(
                    """
                    INSERT INTO application_status_history
                    (
                        application_id,
                        status,
                        changed_by,
                        details
                    )
                    VALUES (%s, %s, %s, %s)
                    """,
                    (
                        application_id,
                        status,
                        session["user_id"],
                        next_step_details or "Status updated"
                    )
                )

        db.commit()

        flash(
            "Application status and instructions updated successfully."
        )

    except Exception as error:

        db.rollback()

        flash("Could not update application. Please try again.")

        print("Update application error:", error)

    finally:
        db.close()

    return redirect("/admin/applications")


# ============================================================
# ADMIN - DELETE APPLICATION
# ============================================================

@app.route(
    "/admin/applications/delete/<int:application_id>",
    methods=["POST"]
)
def delete_application(application_id):

    if not admin_required():
        return redirect("/admin-login")

    db = get_db_connection()

    try:
        with db.cursor() as cursor:

            cursor.execute(
                """
                DELETE FROM application_status_history
                WHERE application_id = %s
                """,
                (application_id,)
            )

            cursor.execute(
                """
                DELETE FROM applications
                WHERE id = %s
                """,
                (application_id,)
            )

            if cursor.rowcount > 0:

                db.commit()

                flash("Application deleted successfully.")

            else:

                db.rollback()

                flash("Application not found.")

    finally:
        db.close()

    return redirect("/admin/applications")


# ============================================================
# ADMIN - MANAGE USERS
# ============================================================

@app.route("/admin/users")
def manage_users():

    if not admin_required():
        return redirect("/admin-login")

    db = get_db_connection()

    try:
        with db.cursor() as cursor:

            cursor.execute(
                """
                SELECT
                    users.id,
                    users.name,
                    users.email,
                    COUNT(applications.id) AS total_applications
                FROM users
                LEFT JOIN applications
                ON users.id = applications.user_id
                WHERE users.role = 'user'
                GROUP BY users.id, users.name, users.email
                ORDER BY users.id DESC
                """
            )

            users = cursor.fetchall()

    finally:
        db.close()

    return render_template(
        "manage_users.html",
        users=users
    )


# ============================================================
# ADMIN - DELETE USER
# ============================================================

@app.route(
    "/admin/users/delete/<int:user_id>",
    methods=["POST"]
)
def delete_user(user_id):

    if not admin_required():
        return redirect("/admin-login")

    db = get_db_connection()

    try:
        with db.cursor() as cursor:

            cursor.execute(
                "SELECT id, role FROM users WHERE id = %s",
                (user_id,)
            )

            user = cursor.fetchone()

            if not user or user["role"] != "user":

                flash("User not found.")

                return redirect("/admin/users")

            cursor.execute(
                """
                SELECT COUNT(*) AS total
                FROM applications
                WHERE user_id = %s
                """,
                (user_id,)
            )

            if cursor.fetchone()["total"] > 0:

                flash(
                    "Cannot delete this user because applications exist."
                )

            else:

                cursor.execute(
                    "DELETE FROM job_bookmarks WHERE user_id = %s",
                    (user_id,)
                )

                cursor.execute(
                    "DELETE FROM users WHERE id = %s",
                    (user_id,)
                )

                db.commit()

                flash("User deleted successfully.")

    finally:
        db.close()

    return redirect("/admin/users")


# ============================================================
# ADMIN - VIEW UPLOADED RESUME
# ============================================================

@app.route("/admin/resume/<int:application_id>")
def view_resume(application_id):

    if not admin_required():
        return redirect("/admin-login")

    db = get_db_connection()

    try:
        with db.cursor() as cursor:

            cursor.execute(
                """
                SELECT resume
                FROM applications
                WHERE id = %s
                """,
                (application_id,)
            )

            application = cursor.fetchone()

    finally:
        db.close()

    if not application or not application["resume"]:

        flash("Resume not found.")

        return redirect("/admin/applications")

    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        application["resume"],
        as_attachment=False
    )


# ============================================================
# LOGOUT
# ============================================================

@app.route("/logout")
def logout():

    session.clear()

    flash("You have logged out successfully.")

    return redirect("/")


# ============================================================
# DATABASE SETUP
# ============================================================
if os.getenv("SKIP_DATABASE_SETUP") != "1":
    ensure_database_features()

# ============================================================
# RUN APPLICATION
# ============================================================

if __name__ == "__main__":
    app.run(debug=True)
