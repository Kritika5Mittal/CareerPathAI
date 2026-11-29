"""Roadmap, weekly/monthly learning plan, manual tasks, and project recommendation services."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from db import db_session, parse_json_field, utc_now
from services.ai_engine import filter_platforms, generate_roadmap_tasks


def _serialize_task(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "student_id": row["student_id"],
        "plan_period": row["plan_period"],
        "source": row["source"],
        "phase_title": row["phase_title"],
        "topic": row["topic"],
        "objective": row["objective"],
        "resources": parse_json_field(row["resources_json"], []),
        "practice_activity": row["practice_activity"],
        "project_task": row["project_task"],
        "revision_activity": row["revision_activity"],
        "estimated_minutes": row["estimated_minutes"],
        "due_label": row["due_label"],
        "status": row["status"],
        "sort_order": row["sort_order"],
        "created_at": row["created_at"],
    }


def _serialize_project(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "student_id": row["student_id"],
        "title": row["title"],
        "difficulty": row["difficulty"],
        "track": row["track"],
        "required_skills": parse_json_field(row["required_skills_json"], []),
        "objectives": row["objectives"],
        "guidance_steps": parse_json_field(row["guidance_steps_json"], []),
        "portfolio_tip": row["portfolio_tip"],
        "status": row["status"],
        "created_at": row["created_at"],
    }


def get_roadmap_tasks(db_path: str, student_id: int, plan_period: str | None = None) -> list[dict[str, Any]]:
    """Fetch roadmap tasks for a student, optionally filtered by weekly or monthly."""
    with db_session(db_path) as conn:
        if plan_period in ("weekly", "monthly"):
            rows = conn.execute(
                """
                SELECT * FROM roadmap_tasks
                WHERE student_id = ? AND plan_period = ?
                ORDER BY CASE status WHEN 'in_progress' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END,
                         sort_order ASC, id ASC
                """,
                (student_id, plan_period),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM roadmap_tasks
                WHERE student_id = ?
                ORDER BY plan_period ASC, sort_order ASC, id ASC
                """,
                (student_id,),
            ).fetchall()
    return [_serialize_task(r) for r in rows]


def regenerate_ai_roadmap(
    db_path: str,
    student: dict[str, Any],
    plan_period: str = "weekly",
    weak_topics: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Regenerate AI tasks for the given plan period while preserving user manual tasks."""
    period = plan_period if plan_period in ("weekly", "monthly") else "weekly"
    generated = generate_roadmap_tasks(student, plan_period=period, weak_topics=weak_topics)
    now = utc_now()

    with db_session(db_path) as conn:
        conn.execute(
            "DELETE FROM roadmap_tasks WHERE student_id = ? AND plan_period = ? AND source = 'ai'",
            (student["id"], period),
        )
        for idx, task in enumerate(generated, start=1):
            conn.execute(
                """
                INSERT INTO roadmap_tasks (
                    student_id, plan_period, source, phase_title, topic, objective,
                    resources_json, practice_activity, project_task, revision_activity,
                    estimated_minutes, due_label, status, sort_order, created_at
                ) VALUES (?, ?, 'ai', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
                """,
                (
                    student["id"],
                    period,
                    task["phase_title"],
                    task["topic"],
                    task["objective"],
                    json.dumps(task["resources"]),
                    task["practice_activity"],
                    task["project_task"],
                    task["revision_activity"],
                    int(task["estimated_minutes"]),
                    task["due_label"],
                    idx,
                    now,
                ),
            )
    return get_roadmap_tasks(db_path, student["id"], period)


def inject_adaptive_revision_tasks(
    db_path: str,
    student: dict[str, Any],
    weak_areas: list[str],
    plan_period: str = "weekly",
) -> None:
    """Add targeted revision tasks when assessment performance indicates weak areas."""
    if not weak_areas:
        return
    now = utc_now()
    pref = student.get("resource_preference", "free")
    bucket = "college_dsa" if student.get("track") == "college" else "school_programming"
    resources = filter_platforms(bucket, pref)

    with db_session(db_path) as conn:
        for area in weak_areas[:2]:
            topic_name = f"Adaptive Revision: {area}"
            exists = conn.execute(
                """
                SELECT id FROM roadmap_tasks
                WHERE student_id = ? AND topic = ? AND status != 'completed'
                """,
                (student["id"], topic_name),
            ).fetchone()
            if exists:
                continue
            conn.execute(
                """
                INSERT INTO roadmap_tasks (
                    student_id, plan_period, source, phase_title, topic, objective,
                    resources_json, practice_activity, project_task, revision_activity,
                    estimated_minutes, due_label, status, sort_order, created_at
                ) VALUES (?, ?, 'ai', 'Adaptive Revision', ?, ?, ?, ?, '', ?, 45, 'Priority Revision', 'pending', 0, ?)
                """,
                (
                    student["id"],
                    plan_period if plan_period in ("weekly", "monthly") else "weekly",
                    topic_name,
                    f"Rebuild confidence in {area} based on your recent test breakdown.",
                    json.dumps(resources),
                    f"Solve 3 targeted practice exercises on {area}.",
                    f"Review mistakes and summarize core rules of {area}.",
                    now,
                ),
            )


def add_manual_task(db_path: str, student: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Allow students to manually add custom learning tasks alongside AI tasks."""
    period = payload.get("plan_period", "weekly")
    if period not in ("weekly", "monthly"):
        period = "weekly"
    topic = (payload.get("topic") or "").strip()
    if not topic:
        raise ValueError("Task topic is required.")

    objective = (payload.get("objective") or f"Complete self-planned study goal: {topic}").strip()
    phase_title = (payload.get("phase_title") or "Custom Study Goal").strip()
    practice_activity = (payload.get("practice_activity") or "Hands-on practice session").strip()
    project_task = (payload.get("project_task") or "").strip()
    revision_activity = (payload.get("revision_activity") or "Quick self-quiz on key takeaways").strip()
    due_label = (payload.get("due_label") or ("This Week" if period == "weekly" else "This Month")).strip()
    estimated_minutes = max(15, min(360, int(payload.get("estimated_minutes") or 45)))
    resource_note = (payload.get("resource_link") or "").strip()

    resources = []
    if resource_note:
        resources.append(
            {
                "name": payload.get("resource_name") or "Student Added Resource",
                "kind": "Custom Resource",
                "cost": student.get("resource_preference", "free"),
                "url": resource_note,
            }
        )
    else:
        bucket = "college_dev" if student.get("track") == "college" else "school_programming"
        resources = filter_platforms(bucket, student.get("resource_preference", "free"))[:2]

    now = utc_now()
    with db_session(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO roadmap_tasks (
                student_id, plan_period, source, phase_title, topic, objective,
                resources_json, practice_activity, project_task, revision_activity,
                estimated_minutes, due_label, status, sort_order, created_at
            ) VALUES (?, ?, 'manual', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 99, ?)
            """,
            (
                student["id"],
                period,
                phase_title,
                topic,
                objective,
                json.dumps(resources),
                practice_activity,
                project_task,
                revision_activity,
                estimated_minutes,
                due_label,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM roadmap_tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _serialize_task(row)


def update_task_status(db_path: str, student_id: int, task_id: int, status: str) -> dict[str, Any] | None:
    """Update task completion state and return the updated task."""
    if status not in ("pending", "in_progress", "completed"):
        raise ValueError("Invalid task status.")
    with db_session(db_path) as conn:
        conn.execute(
            "UPDATE roadmap_tasks SET status = ? WHERE id = ? AND student_id = ?",
            (status, task_id, student_id),
        )
        row = conn.execute(
            "SELECT * FROM roadmap_tasks WHERE id = ? AND student_id = ?",
            (task_id, student_id),
        ).fetchone()
    return _serialize_task(row) if row else None


def delete_task(db_path: str, student_id: int, task_id: int) -> bool:
    """Delete a roadmap task belonging to the student."""
    with db_session(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM roadmap_tasks WHERE id = ? AND student_id = ?",
            (task_id, student_id),
        )
        return cur.rowcount > 0


def get_projects(db_path: str, student_id: int) -> list[dict[str, Any]]:
    """Fetch all saved/recommended projects for a student."""
    with db_session(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM projects WHERE student_id = ? ORDER BY id DESC",
            (student_id,),
        ).fetchall()
    return [_serialize_project(r) for r in rows]


def generate_and_store_projects(db_path: str, student: dict[str, Any]) -> list[dict[str, Any]]:
    """Recommend beginner, intermediate, and advanced projects appropriate for school or college."""
    track = student.get("track", "college")
    goal = (student.get("career_goal") or "").lower()
    now = utc_now()

    if track == "school":
        templates = [
            {
                "title": "Interactive Science & Math Quiz App",
                "difficulty": "beginner",
                "required_skills": ["Logical Thinking", "Basic Programming", "Python"],
                "objectives": "Build a safe, fun quiz game that gives instant hints and tracks high scores.",
                "guidance_steps": [
                    "Create a list of 6 school science/math questions and answers.",
                    "Use a loop and if/else checks to give encouraging feedback.",
                    "Display a summary score and replay option.",
                ],
                "portfolio_tip": "Present this in class or a school tech club to show your coding basics.",
            },
            {
                "title": "Safe Browser AI Emotion/Gesture Demo",
                "difficulty": "intermediate",
                "required_skills": ["Digital Literacy", "AI Concepts", "Problem Solving"],
                "objectives": "Train a harmless browser classifier for hand signs (rock/paper/scissors) without storing personal data.",
                "guidance_steps": [
                    "Collect 15–20 sample gestures for 3 classes in Google Teachable Machine.",
                    "Test accuracy under different lighting and note when predictions fail.",
                    "Write 4 takeaways on how training data quality affects AI.",
                ],
                "portfolio_tip": "Great entry for a school STEM exhibition or beginner innovation contest.",
            },
            {
                "title": "Eco-Habit Tracker & Energy Calculator",
                "difficulty": "advanced",
                "required_skills": ["Python", "HTML/CSS", "Logic Puzzles"],
                "objectives": "Help students log daily water/electricity-saving habits and visualize weekly streaks.",
                "guidance_steps": [
                    "Design simple inputs for daily eco-friendly actions.",
                    "Calculate weekly points and show milestone badges.",
                    "Add tips explaining the science behind each habit.",
                ],
                "portfolio_tip": "Ideal starter project for youth STEM and innovation challenges.",
            },
        ]
    else:
        is_ai = any(k in goal for k in ("ai", "ml", "data"))
        templates = [
            {
                "title": "CLI DSA Progress & Complexity Benchmark Tool",
                "difficulty": "beginner",
                "required_skills": ["Python", "Git", "Data Structures & Algorithms"],
                "objectives": "Track solved DSA patterns and compare O(n^2) vs O(n) runtime on sample inputs.",
                "guidance_steps": [
                    "Implement brute-force and hash-map solutions for 3 classic array problems.",
                    "Measure execution time across input sizes 100, 1,000, and 10,000.",
                    "Store progress locally in JSON/SQLite and push clean commits to GitHub.",
                ],
                "portfolio_tip": "Demonstrates Big-O mastery and disciplined Git workflow to recruiters.",
            },
            {
                "title": (
                    "Internship & Syllabus Skill-Gap NLP Classifier"
                    if is_ai
                    else "Full-Stack Campus Placement & Hackathon Tracker"
                ),
                "difficulty": "intermediate",
                "required_skills": (
                    ["Python", "Machine Learning", "SQL", "APIs"]
                    if is_ai
                    else ["HTML/CSS", "JavaScript", "Python", "SQL", "APIs"]
                ),
                "objectives": (
                    "Extract required skills from internship descriptions and rank student readiness with actionable gaps."
                    if is_ai
                    else "Build a responsive web app with REST APIs, relational DB schema, and dashboard charts."
                ),
                "guidance_steps": [
                    "Design normalized SQLite tables and REST endpoints with input validation.",
                    "Implement core scoring/matching logic with edge-case unit tests.",
                    "Build a clean UI and deploy with clear README documentation.",
                ],
                "portfolio_tip": "Highlight latency, test coverage, and real user workflow on your resume.",
            },
            {
                "title": (
                    "End-to-End Adaptive Study Recommender Service"
                    if is_ai
                    else "Scalable Mock Interview & Code Runner Platform"
                ),
                "difficulty": "advanced",
                "required_skills": ["Python", "Data Structures & Algorithms", "APIs", "Core CS", "Git"],
                "objectives": "Deliver a production-ready microservice with automated test grading, analytics, and adaptive feedback.",
                "guidance_steps": [
                    "Architect modular service layers with clear separation of concerns.",
                    "Add sandboxed execution/evaluation checks and structured error handling.",
                    "Write integration tests and document system design trade-offs.",
                ],
                "portfolio_tip": "Strong flagship capstone for software/AI internships and final-year placements.",
            },
        ]

    with db_session(db_path) as conn:
        existing_titles = {
            row["title"]
            for row in conn.execute("SELECT title FROM projects WHERE student_id = ?", (student["id"],)).fetchall()
        }
        for item in templates:
            if item["title"] in existing_titles:
                continue
            conn.execute(
                """
                INSERT INTO projects (
                    student_id, title, difficulty, track, required_skills_json,
                    objectives, guidance_steps_json, portfolio_tip, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'suggested', ?)
                """,
                (
                    student["id"],
                    item["title"],
                    item["difficulty"],
                    track,
                    json.dumps(item["required_skills"]),
                    item["objectives"],
                    json.dumps(item["guidance_steps"]),
                    item["portfolio_tip"],
                    now,
                ),
            )
    return get_projects(db_path, student["id"])


def update_project_status(db_path: str, student_id: int, project_id: int, status: str) -> dict[str, Any] | None:
    """Update a project's completion status."""
    if status not in ("suggested", "in_progress", "completed"):
        raise ValueError("Invalid project status.")
    with db_session(db_path) as conn:
        conn.execute(
            "UPDATE projects SET status = ? WHERE id = ? AND student_id = ?",
            (status, project_id, student_id),
        )
        row = conn.execute(
            "SELECT * FROM projects WHERE id = ? AND student_id = ?",
            (project_id, student_id),
        ).fetchone()
    return _serialize_project(row) if row else None
