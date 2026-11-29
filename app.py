"""Flask web application, authentication, and REST API for CareerPath AI."""

from __future__ import annotations

import json
from typing import Any

from flask import Flask, jsonify, render_template, request, session
app = Flask(__name__)
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from db import db_session, init_db, parse_json_field, serialize_student, utc_now
from services.ai_engine import generate_assistant_reply, recommend_careers
from services.assessment_service import (
    TARGET_SKILLS_BY_TRACK,
    generate_mock_test,
    get_available_test_topics,
    get_mock_tests,
    start_skill_assessment,
    submit_mock_test,
    submit_skill_assessment,
)
from services.opportunity_service import analyze_opportunities, get_eligibility_notifications
from services.roadmap_service import (
    add_manual_task,
    delete_task,
    generate_and_store_projects,
    get_projects,
    get_roadmap_tasks,
    regenerate_ai_roadmap,
    update_project_status,
    update_task_status,
)
from services.wellness_service import get_mind_check_status, submit_mind_check


def _parse_list_field(value: Any) -> list[str]:
    """Normalize comma-separated strings or JSON arrays into a deduplicated list."""
    if isinstance(value, list):
        items = [str(v).strip() for v in value if str(v).strip()]
    elif isinstance(value, str):
        items = [part.strip() for part in value.split(",") if part.strip()]
    else:
        items = []
    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def _validate_profile_fields(data: dict[str, Any], require_choices: bool = True) -> tuple[dict[str, Any] | None, str | None]:
    """Validate school vs. college fields without assuming missing student answers."""
    name = (data.get("name") or "").strip()
    track = (data.get("track") or "").strip().lower()
    if not name:
        return None, "Full name is required."
    if track not in ("school", "college"):
        return None, "Please select whether you are a School Student or College Student."

    school_class = ""
    college_degree = ""
    college_year = ""
    college_semester = ""

    if track == "school":
        school_class = (data.get("school_class") or "").strip()
        if not school_class:
            return None, "Please select your Class."
        academic_level = school_class
    else:
        college_degree = (data.get("college_degree") or "").strip()
        college_year = (data.get("college_year") or "").strip()
        college_semester = (data.get("college_semester") or "").strip()
        if not college_degree:
            return None, "Please select your College Degree."
        if not college_year:
            return None, "Please select your College Year."
        academic_level = f"{college_degree} — {college_year}" + (
            f" ({college_semester})" if college_semester else ""
        )

    career_goal = (data.get("career_goal") or "").strip()
    raw_hours = data.get("study_hours_per_week")
    learning_pace = (data.get("learning_pace") or "").strip().lower()
    learning_mode = (data.get("learning_mode") or "mixed").strip().lower()
    resource_preference = (data.get("resource_preference") or "free").strip().lower()

    if require_choices:
        if not career_goal:
            return None, "Please choose your Career Goal (or select 'Undecided')."
        if raw_hours in (None, ""):
            return None, "Please select your available weekly study hours."
        if learning_pace not in ("gentle", "balanced", "intensive"):
            return None, "Please choose your preferred learning pace."
        if learning_mode not in ("videos", "hands-on", "reading", "mixed"):
            return None, "Please choose your preferred learning mode."
        if resource_preference not in ("free", "paid", "both", "mixed"):
            return None, "Please choose your study platform preference."

    # Accept the mixed option from older/onboarding payloads and normalize it
    # to the database-supported "both" preference.
    if resource_preference == "mixed":
        resource_preference = "both"

    try:
        study_hours = int(raw_hours)
    except (TypeError, ValueError):
        return None, "Weekly study hours must be a valid number."
    if study_hours < 1 or study_hours > 60:
        return None, "Weekly study hours must be between 1 and 60."

    return {
        "name": name,
        "track": track,
        "academic_level": academic_level,
        "school_class": school_class,
        "college_degree": college_degree,
        "college_year": college_year,
        "college_semester": college_semester,
        "institution": (data.get("institution") or "").strip(),
        "board_or_specialization": (data.get("board_or_specialization") or "").strip(),
        "subjects_or_focus": (data.get("subjects_or_focus") or "").strip(),
        "strengths": (data.get("strengths") or "").strip(),
        "interests": _parse_list_field(data.get("interests")),
        "current_skills": _parse_list_field(data.get("current_skills")),
        "previous_projects": (data.get("previous_projects") or "").strip(),
        "career_goal": career_goal or "Undecided",
        "study_hours_per_week": study_hours,
        "learning_pace": learning_pace or "balanced",
        "learning_mode": learning_mode or "mixed",
        "resource_preference": resource_preference or "free",
    }, None


def create_app(db_path: str | None = None) -> Flask:
    """Create and configure the CareerPath AI Flask app."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = Config.SECRET_KEY
    resolved_db = db_path or Config.DATABASE_PATH
    app.config["DATABASE_PATH"] = resolved_db

    init_db(resolved_db)

    def get_authenticated_user() -> dict[str, Any] | None:
        uid = session.get("user_id")
        if uid is None:
            return None
        with db_session(resolved_db) as conn:
            row = conn.execute("SELECT id, email, created_at FROM users WHERE id = ?", (uid,)).fetchone()
        return dict(row) if row else None

    def get_active_student() -> dict[str, Any] | None:
        uid = session.get("user_id")
        if uid is None:
            return None
        with db_session(resolved_db) as conn:
            row = conn.execute("SELECT * FROM students WHERE user_id = ?", (uid,)).fetchone()
        return serialize_student(row) if row else None

    def unauthorized():
        return jsonify({"error": "Please sign in to continue."}), 401

    def build_context_summary(student: dict[str, Any]) -> dict[str, Any]:
        tasks = get_roadmap_tasks(resolved_db, student["id"])
        pending_tasks = [t for t in tasks if t["status"] != "completed"]
        tests = get_mock_tests(resolved_db, student["id"])
        weak_areas: list[str] = []
        for test in tests:
            if test["status"] == "completed" and test["weak_areas"]:
                weak_areas = test["weak_areas"]
                break
        eligible_opps = get_eligibility_notifications(resolved_db, student)
        return {
            "pending_tasks": [{"topic": t["topic"], "period": t["plan_period"]} for t in pending_tasks[:4]],
            "weak_areas": weak_areas,
            "eligible_opportunities": eligible_opps[:3],
        }

    @app.get("/")
    def index():
        return render_template("index.html")

    # ---------------- Authentication ----------------
    @app.get("/api/auth/me")
    def auth_me():
        user = get_authenticated_user()
        student = get_active_student() if user else None
        if not user or not student:
            session.clear()
            return jsonify({"authenticated": False, "ai_enabled": Config.ai_enabled()})
        return jsonify(
            {
                "authenticated": True,
                "user": user,
                "student": student,
                "ai_enabled": Config.ai_enabled(),
            }
        )

    @app.post("/api/auth/signup")
    def auth_signup():
        data = request.get_json(silent=True) or {}
        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""
        if not email or "@" not in email or "." not in email.split("@")[-1]:
            return jsonify({"error": "Please enter a valid email address."}), 400
        if len(password) < 6:
            return jsonify({"error": "Password must be at least 6 characters long."}), 400

        parsed, err = _validate_profile_fields(data, require_choices=True)
        if err or parsed is None:
            return jsonify({"error": err}), 400

        now = utc_now()
        with db_session(resolved_db) as conn:
            existing_user = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            if existing_user:
                return jsonify({"error": "An account with this email already exists. Please sign in."}), 409

            u_cur = conn.execute(
                "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
                (email, generate_password_hash(password), now),
            )
            user_id = u_cur.lastrowid

            s_cur = conn.execute(
                """
                INSERT INTO students (
                    user_id, name, track, academic_level, school_class, college_degree,
                    college_year, college_semester, institution, board_or_specialization,
                    subjects_or_focus, strengths, interests_json, current_skills_json,
                    previous_projects, career_goal, study_hours_per_week, learning_pace,
                    learning_mode, resource_preference, workload_multiplier, is_demo,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1.0, 0, ?, ?)
                """,
                (
                    user_id,
                    parsed["name"],
                    parsed["track"],
                    parsed["academic_level"],
                    parsed["school_class"],
                    parsed["college_degree"],
                    parsed["college_year"],
                    parsed["college_semester"],
                    parsed["institution"],
                    parsed["board_or_specialization"],
                    parsed["subjects_or_focus"],
                    parsed["strengths"],
                    json.dumps(parsed["interests"]),
                    json.dumps(parsed["current_skills"]),
                    parsed["previous_projects"],
                    parsed["career_goal"],
                    parsed["study_hours_per_week"],
                    parsed["learning_pace"],
                    parsed["learning_mode"],
                    parsed["resource_preference"],
                    now,
                    now,
                ),
            )
            student_row = conn.execute("SELECT * FROM students WHERE id = ?", (s_cur.lastrowid,)).fetchone()
            user_row = conn.execute("SELECT id, email, created_at FROM users WHERE id = ?", (user_id,)).fetchone()

        student = serialize_student(student_row)
        session["user_id"] = user_id
        session["student_id"] = student["id"]

        regenerate_ai_roadmap(resolved_db, student, plan_period="weekly")
        regenerate_ai_roadmap(resolved_db, student, plan_period="monthly")
        generate_and_store_projects(resolved_db, student)

        return jsonify({"user": dict(user_row), "student": student}), 201

    @app.post("/api/auth/signin")
    def auth_signin():
        data = request.get_json(silent=True) or {}
        email = (data.get("email") or "").strip().lower()
        password = data.get("password") or ""
        if not email or not password:
            return jsonify({"error": "Email and password are required."}), 400

        with db_session(resolved_db) as conn:
            user_row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if not user_row or not check_password_hash(user_row["password_hash"], password):
                return jsonify({"error": "Invalid email or password."}), 401
            student_row = conn.execute("SELECT * FROM students WHERE user_id = ?", (user_row["id"],)).fetchone()

        if not student_row:
            return jsonify({"error": "Student profile missing for this account."}), 404

        session["user_id"] = user_row["id"]
        session["student_id"] = student_row["id"]
        return jsonify(
            {
                "user": {"id": user_row["id"], "email": user_row["email"], "created_at": user_row["created_at"]},
                "student": serialize_student(student_row),
            }
        )

    @app.post("/api/auth/demo")
    def auth_demo():
        data = request.get_json(silent=True) or {}
        track = (data.get("track") or "college").strip().lower()
        demo_email = "school.demo@careerpath.ai" if track == "school" else "college.demo@careerpath.ai"
        with db_session(resolved_db) as conn:
            user_row = conn.execute("SELECT id, email, created_at FROM users WHERE email = ?", (demo_email,)).fetchone()
            if not user_row:
                return jsonify({"error": "Demo account unavailable."}), 404
            student_row = conn.execute("SELECT * FROM students WHERE user_id = ?", (user_row["id"],)).fetchone()
        if not student_row:
            return jsonify({"error": "Demo profile unavailable."}), 404
        session["user_id"] = user_row["id"]
        session["student_id"] = student_row["id"]
        return jsonify({"user": dict(user_row), "student": serialize_student(student_row)})

    @app.post("/api/auth/signout")
    def auth_signout():
        session.clear()
        return jsonify({"signed_out": True})

    # ---------------- Profile ----------------
    @app.get("/api/profile")
    def get_profile():
        student = get_active_student()
        if not student:
            return unauthorized()
        return jsonify({"student": student, "ai_enabled": Config.ai_enabled()})

    @app.put("/api/profile/<int:student_id>")
    def update_profile(student_id: int):
        active = get_active_student()
        if not active:
            return unauthorized()
        if active["id"] != student_id:
            return jsonify({"error": "You can only update your own profile."}), 403

        data = request.get_json(silent=True) or {}
        merged = {
            "name": data.get("name", active["name"]),
            "track": data.get("track", active["track"]),
            "school_class": data.get("school_class", active["school_class"]),
            "college_degree": data.get("college_degree", active["college_degree"]),
            "college_year": data.get("college_year", active["college_year"]),
            "college_semester": data.get("college_semester", active["college_semester"]),
            "institution": data.get("institution", active["institution"]),
            "board_or_specialization": data.get("board_or_specialization", active["board_or_specialization"]),
            "subjects_or_focus": data.get("subjects_or_focus", active["subjects_or_focus"]),
            "strengths": data.get("strengths", active["strengths"]),
            "interests": data.get("interests", active["interests"]),
            "current_skills": data.get("current_skills", active["current_skills"]),
            "previous_projects": data.get("previous_projects", active["previous_projects"]),
            "career_goal": data.get("career_goal", active["career_goal"]),
            "study_hours_per_week": data.get("study_hours_per_week", active["study_hours_per_week"]),
            "learning_pace": data.get("learning_pace", active["learning_pace"]),
            "learning_mode": data.get("learning_mode", active["learning_mode"]),
            "resource_preference": data.get("resource_preference", active["resource_preference"]),
        }
        parsed, err = _validate_profile_fields(merged, require_choices=True)
        if err or parsed is None:
            return jsonify({"error": err}), 400

        now = utc_now()
        with db_session(resolved_db) as conn:
            conn.execute(
                """
                UPDATE students SET
                    name = ?, track = ?, academic_level = ?, school_class = ?,
                    college_degree = ?, college_year = ?, college_semester = ?,
                    institution = ?, board_or_specialization = ?, subjects_or_focus = ?,
                    strengths = ?, interests_json = ?, current_skills_json = ?,
                    previous_projects = ?, career_goal = ?, study_hours_per_week = ?,
                    learning_pace = ?, learning_mode = ?, resource_preference = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    parsed["name"],
                    parsed["track"],
                    parsed["academic_level"],
                    parsed["school_class"],
                    parsed["college_degree"],
                    parsed["college_year"],
                    parsed["college_semester"],
                    parsed["institution"],
                    parsed["board_or_specialization"],
                    parsed["subjects_or_focus"],
                    parsed["strengths"],
                    json.dumps(parsed["interests"]),
                    json.dumps(parsed["current_skills"]),
                    parsed["previous_projects"],
                    parsed["career_goal"],
                    parsed["study_hours_per_week"],
                    parsed["learning_pace"],
                    parsed["learning_mode"],
                    parsed["resource_preference"],
                    now,
                    student_id,
                ),
            )
            updated_row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()

        updated = serialize_student(updated_row)

        if (
            updated["career_goal"] != active["career_goal"]
            or updated["track"] != active["track"]
            or updated["academic_level"] != active["academic_level"]
            or updated["resource_preference"] != active["resource_preference"]
        ):
            regenerate_ai_roadmap(resolved_db, updated, plan_period="weekly")
            regenerate_ai_roadmap(resolved_db, updated, plan_period="monthly")

        return jsonify({"student": updated})

    # ---------------- Dashboard ----------------
    @app.get("/api/dashboard")
    def get_dashboard():
        student = get_active_student()
        if not student:
            return unauthorized()

        tasks = get_roadmap_tasks(resolved_db, student["id"])
        weekly_tasks = [t for t in tasks if t["plan_period"] == "weekly"]
        monthly_tasks = [t for t in tasks if t["plan_period"] == "monthly"]
        completed_tasks = [t for t in tasks if t["status"] == "completed"]
        upcoming_tasks = [t for t in tasks if t["status"] != "completed"][:5]

        projects = get_projects(resolved_db, student["id"])
        completed_projects = [p for p in projects if p["status"] == "completed"]

        with db_session(resolved_db) as conn:
            assess_rows = conn.execute(
                "SELECT * FROM skill_assessments WHERE student_id = ? ORDER BY id DESC LIMIT 5",
                (student["id"],),
            ).fetchall()
            test_rows = conn.execute(
                "SELECT * FROM mock_tests WHERE student_id = ? AND status = 'completed' ORDER BY id ASC LIMIT 8",
                (student["id"],),
            ).fetchall()

        latest_assessment = (
            {
                "score": assess_rows[0]["score"],
                "existing_skills": parse_json_field(assess_rows[0]["existing_skills_json"], []),
                "missing_skills": parse_json_field(assess_rows[0]["missing_skills_json"], []),
                "weak_skills": parse_json_field(assess_rows[0]["weak_skills_json"], []),
            }
            if assess_rows
            else None
        )

        target_skills = TARGET_SKILLS_BY_TRACK.get(student["track"], TARGET_SKILLS_BY_TRACK["college"])
        current_lower = {s.lower() for s in student["current_skills"]}
        skills_completed = [s for s in target_skills if s.lower() in current_lower]
        skills_remaining = [s for s in target_skills if s.lower() not in current_lower]

        if latest_assessment and latest_assessment["missing_skills"]:
            skills_remaining = latest_assessment["missing_skills"]
            skills_completed = latest_assessment["existing_skills"]

        test_history = [
            {
                "label": f"{r['cadence'].title()} #{r['id']}",
                "score": r["score"],
                "created_at": r["created_at"][:10],
            }
            for r in test_rows
        ]
        avg_test_score = (
            round(sum(t["score"] for t in test_history) / len(test_history), 1)
            if test_history
            else (latest_assessment["score"] if latest_assessment else 0)
        )

        skill_pct = (len(skills_completed) / max(1, len(skills_completed) + len(skills_remaining))) * 40.0
        task_pct = (len(completed_tasks) / max(1, len(tasks))) * 30.0
        proj_pct = min(20.0, len(completed_projects) * 10.0)
        test_pct = (avg_test_score / 100.0) * 10.0
        career_readiness = int(min(99, round(skill_pct + task_pct + proj_pct + test_pct)))

        notifications = get_eligibility_notifications(resolved_db, student)
        mind_check = get_mind_check_status(resolved_db, student["id"])

        if upcoming_tasks:
            next_action = f"Complete '{upcoming_tasks[0]['topic']}' ({upcoming_tasks[0]['estimated_minutes']} mins) in your {upcoming_tasks[0]['plan_period']} plan."
        elif not latest_assessment:
            next_action = "Take your baseline Skill Gap Assessment to pinpoint weak topics."
        elif not mind_check["completed_this_month"]:
            next_action = "Take 1 minute for your Monthly Mind Check to keep your study plan balanced."
        else:
            next_action = "Generate a Weekly/Monthly Mock Test to verify what you have learned!"

        weekly_done = sum(1 for t in weekly_tasks if t["status"] == "completed")
        monthly_done = sum(1 for t in monthly_tasks if t["status"] == "completed")

        return jsonify(
            {
                "student": student,
                "next_action": next_action,
                "career_readiness": career_readiness,
                "skills_completed": skills_completed,
                "skills_remaining": skills_remaining,
                "projects_completed_count": len(completed_projects),
                "projects_total_count": len(projects),
                "tasks_completed_count": len(completed_tasks),
                "tasks_total_count": len(tasks),
                "weekly_progress": {"completed": weekly_done, "total": len(weekly_tasks)},
                "monthly_progress": {"completed": monthly_done, "total": len(monthly_tasks)},
                "upcoming_tasks": upcoming_tasks,
                "latest_assessment": latest_assessment,
                "avg_test_score": avg_test_score,
                "notifications": notifications,
                "mind_check": mind_check,
                "charts": {
                    "skills": {
                        "completed": len(skills_completed),
                        "remaining": len(skills_remaining),
                    },
                    "plans": {
                        "weekly_done": weekly_done,
                        "weekly_pending": max(0, len(weekly_tasks) - weekly_done),
                        "monthly_done": monthly_done,
                        "monthly_pending": max(0, len(monthly_tasks) - monthly_done),
                    },
                    "assessments": test_history,
                },
            }
        )

    # ---------------- Careers ----------------
    @app.post("/api/careers/explore")
    def explore_careers():
        student = get_active_student()
        if not student:
            return unauthorized()
        return jsonify(recommend_careers(student))

    @app.post("/api/careers/select")
    def select_career():
        student = get_active_student()
        if not student:
            return unauthorized()
        data = request.get_json(silent=True) or {}
        goal = (data.get("career_goal") or "").strip()
        if not goal:
            return jsonify({"error": "career_goal is required."}), 400
        now = utc_now()
        with db_session(resolved_db) as conn:
            conn.execute(
                "UPDATE students SET career_goal = ?, updated_at = ? WHERE id = ?",
                (goal, now, student["id"]),
            )
            row = conn.execute("SELECT * FROM students WHERE id = ?", (student["id"],)).fetchone()
        updated = serialize_student(row)
        regenerate_ai_roadmap(resolved_db, updated, plan_period="weekly")
        regenerate_ai_roadmap(resolved_db, updated, plan_period="monthly")
        generate_and_store_projects(resolved_db, updated)
        return jsonify({"student": updated})

    # ---------------- Skills ----------------
    @app.post("/api/skills/assess/start")
    @app.post("/api/assessment/start")
    def api_start_skill_assessment():
        student = get_active_student()
        if not student:
            return unauthorized()
        return jsonify(start_skill_assessment(student))

    @app.post("/api/skills/assess/submit")
    @app.post("/api/assessment/submit")
    def api_submit_skill_assessment():
        student = get_active_student()
        if not student:
            return unauthorized()
        data = request.get_json(silent=True) or {}
        result = submit_skill_assessment(resolved_db, student, data.get("answers") or {})
        return jsonify(result)

    # ---------------- Roadmap ----------------
    @app.get("/api/roadmap")
    def api_get_roadmap():
        student = get_active_student()
        if not student:
            return unauthorized()
        period = request.args.get("period")
        tasks = get_roadmap_tasks(resolved_db, student["id"], period)
        return jsonify({"tasks": tasks, "student": student})

    @app.post("/api/roadmap/generate")
    def api_generate_roadmap():
        student = get_active_student()
        if not student:
            return unauthorized()
        data = request.get_json(silent=True) or {}
        period = data.get("plan_period", "weekly")
        tasks = regenerate_ai_roadmap(resolved_db, student, plan_period=period)
        return jsonify({"tasks": tasks})

    @app.post("/api/roadmap/tasks")
    def api_add_manual_task():
        student = get_active_student()
        if not student:
            return unauthorized()
        data = request.get_json(silent=True) or {}
        try:
            task = add_manual_task(resolved_db, student, data)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"task": task}), 201

    @app.patch("/api/roadmap/tasks/<int:task_id>")
    def api_update_task(task_id: int):
        student = get_active_student()
        if not student:
            return unauthorized()
        data = request.get_json(silent=True) or {}
        try:
            task = update_task_status(resolved_db, student["id"], task_id, data.get("status", ""))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        if not task:
            return jsonify({"error": "Task not found."}), 404
        return jsonify({"task": task})

    @app.delete("/api/roadmap/tasks/<int:task_id>")
    def api_delete_task(task_id: int):
        student = get_active_student()
        if not student:
            return unauthorized()
        if not delete_task(resolved_db, student["id"], task_id):
            return jsonify({"error": "Task not found."}), 404
        return jsonify({"deleted": True})

    # ---------------- Projects ----------------
    @app.get("/api/projects")
    def api_get_projects():
        student = get_active_student()
        if not student:
            return unauthorized()
        projects = get_projects(resolved_db, student["id"])
        if not projects:
            projects = generate_and_store_projects(resolved_db, student)
        return jsonify({"projects": projects})

    @app.post("/api/projects/recommend")
    def api_recommend_projects():
        student = get_active_student()
        if not student:
            return unauthorized()
        return jsonify({"projects": generate_and_store_projects(resolved_db, student)})

    @app.patch("/api/projects/<int:project_id>")
    def api_update_project(project_id: int):
        student = get_active_student()
        if not student:
            return unauthorized()
        data = request.get_json(silent=True) or {}
        try:
            project = update_project_status(resolved_db, student["id"], project_id, data.get("status", ""))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        if not project:
            return jsonify({"error": "Project not found."}), 404
        return jsonify({"project": project})

    # ---------------- Mock Tests & DSA ----------------
    @app.get("/api/tests")
    def api_list_tests():
        student = get_active_student()
        if not student:
            return unauthorized()
        return jsonify({"tests": get_mock_tests(resolved_db, student["id"])})

    @app.get("/api/tests/topics")
    def api_get_test_topics():
        student = get_active_student()
        if not student:
            return unauthorized()
        topics = get_available_test_topics(resolved_db, student["id"])
        return jsonify({"topics": topics})

    @app.post("/api/tests/generate")
    def api_generate_test():
        student = get_active_student()
        if not student:
            return unauthorized()
        data = request.get_json(silent=True) or {}
        selected_topics = data.get("selected_topics") or None
        if isinstance(selected_topics, list):
            selected_topics = [str(t).strip() for t in selected_topics if str(t).strip()] or None
        test = generate_mock_test(
            resolved_db,
            student,
            cadence=data.get("cadence", "weekly"),
            selected_topics=selected_topics,
        )
        return jsonify({"test": test}), 201

    @app.post("/api/tests/<int:test_id>/submit")
    def api_submit_test(test_id: int):
        student = get_active_student()
        if not student:
            return unauthorized()
        data = request.get_json(silent=True) or {}
        result = submit_mock_test(resolved_db, student, test_id, data.get("answers") or {})
        if not result:
            return jsonify({"error": "Mock test not found."}), 404
        return jsonify({"test": result})

    # ---------------- Opportunities ----------------
    @app.get("/api/opportunities")
    def api_get_opportunities():
        student = get_active_student()
        if not student:
            return unauthorized()
        opp_type = request.args.get("type", "all")
        return jsonify(
            {
                "opportunities": analyze_opportunities(resolved_db, student, opp_type=opp_type),
                "notifications": get_eligibility_notifications(resolved_db, student),
            }
        )

    @app.get("/api/opportunities/notifications")
    def api_get_opportunity_notifications():
        student = get_active_student()
        if not student:
            return unauthorized()
        return jsonify({"notifications": get_eligibility_notifications(resolved_db, student)})

    # ---------------- Monthly Mind Check ----------------
    @app.get("/api/mind-check")
    def api_get_mind_check():
        student = get_active_student()
        if not student:
            return unauthorized()
        return jsonify(get_mind_check_status(resolved_db, student["id"]))

    @app.post("/api/mind-check")
    def api_post_mind_check():
        student = get_active_student()
        if not student:
            return unauthorized()
        data = request.get_json(silent=True) or {}
        return jsonify({"entry": submit_mind_check(resolved_db, student, data)}), 201

    # ---------------- AI Career Assistant ----------------
    @app.get("/api/assistant/chat")
    def api_get_chat():
        student = get_active_student()
        if not student:
            return unauthorized()
        with db_session(resolved_db) as conn:
            rows = conn.execute(
                "SELECT id, role, content, created_at FROM chat_messages WHERE student_id = ? ORDER BY id ASC LIMIT 50",
                (student["id"],),
            ).fetchall()
        return jsonify({"messages": [dict(r) for r in rows]})

    @app.post("/api/assistant/chat")
    def api_post_chat():
        student = get_active_student()
        if not student:
            return unauthorized()
        data = request.get_json(silent=True) or {}
        message = (data.get("message") or "").strip()
        if not message:
            return jsonify({"error": "Message cannot be empty."}), 400

        context_summary = build_context_summary(student)
        reply = generate_assistant_reply(student, context_summary, message)
        now = utc_now()
        with db_session(resolved_db) as conn:
            conn.execute(
                "INSERT INTO chat_messages (student_id, role, content, created_at) VALUES (?, 'user', ?, ?)",
                (student["id"], message, now),
            )
            conn.execute(
                "INSERT INTO chat_messages (student_id, role, content, created_at) VALUES (?, 'assistant', ?, ?)",
                (student["id"], reply, now),
            )
        return jsonify({"reply": reply})

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="127.0.0.1", port=5000, debug=True)
