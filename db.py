"""SQLite database schema, helpers, migrations, and optional demo account seeding."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from werkzeug.security import generate_password_hash


def utc_now() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def current_month() -> str:
    """Return current YYYY-MM string."""
    return datetime.now(timezone.utc).strftime("%Y-%m")


def get_connection(db_path: str) -> sqlite3.Connection:
    """Open a SQLite connection configured with Row factory and foreign keys."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(db_path: str) -> Iterator[sqlite3.Connection]:
    """Context manager that commits on success and rolls back on error."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl_type: str) -> None:
    """Add a column safely if upgrading an existing SQLite database."""
    cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl_type}")


def init_db(db_path: str) -> None:
    """Create database tables if missing, migrate columns, and seed catalog/demo data."""
    with db_session(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE,
                name TEXT NOT NULL,
                track TEXT NOT NULL CHECK(track IN ('school', 'college')),
                academic_level TEXT NOT NULL,
                school_class TEXT DEFAULT '',
                college_degree TEXT DEFAULT '',
                college_year TEXT DEFAULT '',
                college_semester TEXT DEFAULT '',
                institution TEXT DEFAULT '',
                board_or_specialization TEXT DEFAULT '',
                subjects_or_focus TEXT DEFAULT '',
                strengths TEXT DEFAULT '',
                interests_json TEXT DEFAULT '[]',
                current_skills_json TEXT DEFAULT '[]',
                previous_projects TEXT DEFAULT '',
                career_goal TEXT DEFAULT 'Undecided',
                study_hours_per_week INTEGER DEFAULT 8,
                learning_pace TEXT DEFAULT 'balanced',
                learning_mode TEXT DEFAULT 'mixed',
                resource_preference TEXT DEFAULT 'free',
                workload_multiplier REAL DEFAULT 1.0,
                is_demo INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS skill_assessments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                career_goal TEXT NOT NULL,
                score REAL NOT NULL,
                existing_skills_json TEXT DEFAULT '[]',
                missing_skills_json TEXT DEFAULT '[]',
                weak_skills_json TEXT DEFAULT '[]',
                recommendations_json TEXT DEFAULT '[]',
                answers_json TEXT DEFAULT '[]',
                created_at TEXT NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS roadmap_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                plan_period TEXT NOT NULL CHECK(plan_period IN ('weekly', 'monthly')),
                source TEXT NOT NULL CHECK(source IN ('ai', 'manual')),
                phase_title TEXT NOT NULL,
                topic TEXT NOT NULL,
                objective TEXT NOT NULL,
                resources_json TEXT DEFAULT '[]',
                practice_activity TEXT DEFAULT '',
                project_task TEXT DEFAULT '',
                revision_activity TEXT DEFAULT '',
                estimated_minutes INTEGER DEFAULT 45,
                due_label TEXT DEFAULT 'This Week',
                status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'in_progress', 'completed')),
                sort_order INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                difficulty TEXT NOT NULL CHECK(difficulty IN ('beginner', 'intermediate', 'advanced')),
                track TEXT NOT NULL CHECK(track IN ('school', 'college')),
                required_skills_json TEXT DEFAULT '[]',
                objectives TEXT NOT NULL,
                guidance_steps_json TEXT DEFAULT '[]',
                portfolio_tip TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'suggested' CHECK(status IN ('suggested', 'in_progress', 'completed')),
                created_at TEXT NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS mock_tests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                cadence TEXT NOT NULL CHECK(cadence IN ('weekly', 'monthly')),
                topics_covered_json TEXT DEFAULT '[]',
                questions_json TEXT DEFAULT '[]',
                answers_json TEXT DEFAULT '{}',
                score REAL,
                topic_breakdown_json TEXT DEFAULT '{}',
                weak_areas_json TEXT DEFAULT '[]',
                revision_suggestions_json TEXT DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'completed')),
                created_at TEXT NOT NULL,
                completed_at TEXT,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS opportunities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                organization TEXT NOT NULL,
                opp_type TEXT NOT NULL,
                track TEXT NOT NULL CHECK(track IN ('school', 'college', 'both')),
                eligibility_summary TEXT NOT NULL,
                min_level TEXT DEFAULT '',
                required_skills_json TEXT DEFAULT '[]',
                deadline TEXT NOT NULL,
                deadline_verified INTEGER NOT NULL DEFAULT 0,
                location_or_remote TEXT NOT NULL,
                official_url TEXT DEFAULT '',
                description TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS mind_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                check_month TEXT NOT NULL,
                stress INTEGER NOT NULL,
                motivation INTEGER NOT NULL,
                balance INTEGER NOT NULL,
                sleep INTEGER NOT NULL,
                overwhelmed INTEGER NOT NULL,
                confidence INTEGER NOT NULL,
                wellbeing INTEGER NOT NULL,
                reflection_summary TEXT NOT NULL,
                recommendations_json TEXT DEFAULT '[]',
                workload_multiplier REAL NOT NULL DEFAULT 1.0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );
            """
        )
        # Safe migrations if upgrading an earlier local careerpath.db
        _ensure_column(conn, "students", "user_id", "INTEGER")
        _ensure_column(conn, "students", "school_class", "TEXT DEFAULT ''")
        _ensure_column(conn, "students", "college_degree", "TEXT DEFAULT ''")
        _ensure_column(conn, "students", "college_year", "TEXT DEFAULT ''")
        _ensure_column(conn, "students", "college_semester", "TEXT DEFAULT ''")

        _seed_opportunities(conn)
        _seed_demo_accounts(conn)


def parse_json_field(raw: Any, default: Any) -> Any:
    """Safely parse a JSON column with fallback."""
    if raw is None or raw == "":
        return default
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default


def serialize_student(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a student SQLite row into a clean dictionary."""
    keys = row.keys()
    return {
        "id": row["id"],
        "user_id": row["user_id"] if "user_id" in keys else None,
        "name": row["name"],
        "track": row["track"],
        "academic_level": row["academic_level"],
        "school_class": row["school_class"] if "school_class" in keys else "",
        "college_degree": row["college_degree"] if "college_degree" in keys else "",
        "college_year": row["college_year"] if "college_year" in keys else "",
        "college_semester": row["college_semester"] if "college_semester" in keys else "",
        "institution": row["institution"],
        "board_or_specialization": row["board_or_specialization"],
        "subjects_or_focus": row["subjects_or_focus"],
        "strengths": row["strengths"],
        "interests": parse_json_field(row["interests_json"], []),
        "current_skills": parse_json_field(row["current_skills_json"], []),
        "previous_projects": row["previous_projects"],
        "career_goal": row["career_goal"],
        "study_hours_per_week": row["study_hours_per_week"],
        "learning_pace": row["learning_pace"],
        "learning_mode": row["learning_mode"],
        "resource_preference": row["resource_preference"],
        "workload_multiplier": row["workload_multiplier"],
        "is_demo": bool(row["is_demo"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _seed_opportunities(conn: sqlite3.Connection) -> None:
    """Populate initial school and college opportunities if the catalog is empty."""
    existing = conn.execute("SELECT COUNT(*) FROM opportunities").fetchone()[0]
    if existing > 0:
        return

    opportunities = [
        (
            "Inspire STEM & Innovation Challenge",
            "National School Innovation Network",
            "stem_event",
            "school",
            "Students in Classes 6–12 with interest in science, logic, or basic coding",
            "Class 6",
            ["Logical Thinking", "Basic Programming", "Problem Solving"],
            "Seasonal (Unverified cycle date — confirm on organizer portal)",
            0,
            "Hybrid / Regional",
            "https://www.inspireawards-dst.gov.in/",
            "Submit an original everyday technology or sustainability idea with a simple prototype or visual model.",
        ),
        (
            "Scratch & Python Beginner Coding League",
            "Young Coders Guild",
            "competition",
            "school",
            "Middle and secondary school learners (Classes 6–10)",
            "Class 6",
            ["Basic Programming", "Python", "Logic Puzzles"],
            "Monthly Rolling Contests (Unverified exact window)",
            0,
            "Remote",
            "https://scratch.mit.edu/",
            "Age-appropriate problem-solving and creative coding challenge designed to build confidence without exam pressure.",
        ),
        (
            "CyberSafe Youth Awareness & CTF Starter",
            "Cybersecurity Education Alliance",
            "workshop",
            "school",
            "Classes 8–12 interested in digital safety, networking basics, and puzzles",
            "Class 8",
            ["Digital Literacy", "Cybersecurity Basics", "Logical Thinking"],
            "Open Enrollment (Check current cohort on portal)",
            0,
            "Remote",
            "https://www.staysafeonline.org/",
            "Guided hands-on workshop teaching password hygiene, web safety, and beginner cryptography puzzles.",
        ),
        (
            "Intro Robotics & Maker Lab Bootcamp",
            "STEM Makers India",
            "workshop",
            "school",
            "School students (Classes 7–12) curious about sensors and automation",
            "Class 7",
            ["Robotics Basics", "Science Foundations", "Basic Programming"],
            "Upcoming Cohort (Unverified dates)",
            0,
            "Remote / Partner Schools",
            "https://www.tinkercad.com/",
            "Simulate circuits, microcontrollers, and simple obstacle-avoidance logic safely in the browser.",
        ),
        (
            "Software Engineering Summer Intern Track",
            "TechBridge Talent Network",
            "internship",
            "college",
            "BTech / BCA / MCA students in 2nd year or above with Python/JS & DSA basics",
            "2nd Year",
            ["Python", "Data Structures & Algorithms", "Git", "Web Development"],
            "Rolling Applications (Verify current cycle on portal)",
            0,
            "Remote / Bengaluru",
            "https://www.linkedin.com/jobs/",
            "8-week mentored product engineering internship building backend APIs, tests, and user-facing features.",
        ),
        (
            "AI/ML Applied Student Internship",
            "DataCraft Labs",
            "internship",
            "college",
            "College students pursuing CSE, AI/ML, Data Science, BCA, or MCA",
            "2nd Year",
            ["Python", "Machine Learning", "Data Analysis", "SQL"],
            "Unverified Deadline — Verify directly on company careers page",
            0,
            "Remote",
            "https://www.kaggle.com/competitions",
            "Build classification/recommendation pipelines, evaluate metrics, and deploy lightweight inference APIs.",
        ),
        (
            "Smart India Hackathon (Student Innovation Track)",
            "Ministry of Education Innovation Cell",
            "hackathon",
            "college",
            "Teams of enrolled college students (BTech / BCA / MCA)",
            "1st Year",
            ["Problem Solving", "Git", "Web Development", "APIs"],
            "Annual National Cycle (Confirm official schedule)",
            1,
            "Hybrid / National",
            "https://www.sih.gov.in/",
            "Solve real-world civic and industry problem statements in 36-hour collaborative sprints.",
        ),
        (
            "Weekly DSA & Placement Coding Arena",
            "OpenAlgo Community",
            "competition",
            "college",
            "All college years preparing for technical interviews",
            "1st Year",
            ["Data Structures & Algorithms", "Python", "Problem Solving"],
            "Every Sunday (Evergreen Community Contest)",
            1,
            "Remote",
            "https://leetcode.com/contest/",
            "Timed 90-minute DSA rounds focusing on arrays, trees, graphs, and interview communication.",
        ),
        (
            "Undergraduate AI & Systems Research Fellowship",
            "Open Research Collective",
            "research",
            "college",
            "2nd–4th year BTech or MCA students with strong CS fundamentals & projects",
            "2nd Year",
            ["Python", "Machine Learning", "Core CS", "Technical Writing"],
            "Unverified Cohort Window — Confirm on program page",
            0,
            "Remote",
            "https://research.google/",
            "Pair with mentors on reproducible ML experiments, literature reviews, and open-source benchmarks.",
        ),
        (
            "freeCodeCamp Full-Stack & Python Verified Track",
            "freeCodeCamp",
            "certification",
            "both",
            "Self-paced school (secondary) and college learners",
            "Class 8",
            ["HTML/CSS", "JavaScript", "Python", "SQL"],
            "Always Open (Verified Evergreen Resource)",
            1,
            "Remote",
            "https://www.freecodecamp.org/",
            "Free, project-based curriculum with verified developer certifications and portfolio projects.",
        ),
    ]

    conn.executemany(
        """
        INSERT INTO opportunities (
            title, organization, opp_type, track, eligibility_summary,
            min_level, required_skills_json, deadline, deadline_verified,
            location_or_remote, official_url, description
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                title,
                org,
                opp_type,
                track,
                elig,
                min_level,
                json.dumps(skills),
                deadline,
                verified,
                loc,
                url,
                desc,
            )
            for (
                title,
                org,
                opp_type,
                track,
                elig,
                min_level,
                skills,
                deadline,
                verified,
                loc,
                url,
                desc,
            ) in opportunities
        ],
    )


def _seed_demo_accounts(conn: sqlite3.Connection) -> None:
    """Ensure optional demo sign-in accounts exist without auto-logging users into them."""
    now = utc_now()
    demo_specs = [
        {
            "email": "school.demo@careerpath.ai",
            "password_hash": generate_password_hash("DemoPass123!"),
            "name": "Aarav Sharma (Demo)",
            "track": "school",
            "academic_level": "Class 9",
            "school_class": "Class 9",
            "college_degree": "",
            "college_year": "",
            "college_semester": "",
            "institution": "Sunrise Public School",
            "board_or_specialization": "CBSE",
            "subjects_or_focus": "Mathematics, Computer Science, Physics",
            "strengths": "Logical puzzles and curiosity about how apps work",
            "interests": ["Artificial Intelligence", "Robotics"],
            "skills": ["Digital Literacy", "Logical Thinking", "Scratch Basics"],
            "previous_projects": "Built a simple quiz game in Scratch",
            "career_goal": "AI & Data Explorer",
            "study_hours": 6,
            "pace": "gentle",
            "mode": "videos",
            "pref": "free",
        },
        {
            "email": "college.demo@careerpath.ai",
            "password_hash": generate_password_hash("DemoPass123!"),
            "name": "Priya Nair (Demo)",
            "track": "college",
            "academic_level": "BTech / BE — 3rd Year (Sem 5)",
            "school_class": "",
            "college_degree": "BTech / BE",
            "college_year": "3rd Year",
            "college_semester": "Sem 5",
            "institution": "National Institute of Technology",
            "board_or_specialization": "Computer Science & Engineering",
            "subjects_or_focus": "Internships, Hackathons, Backend & AI Engineering",
            "strengths": "Consistent problem solving and Python scripting",
            "interests": ["Software Development", "Artificial Intelligence", "Cloud & APIs"],
            "skills": ["Python", "Git", "HTML/CSS", "SQL", "Problem Solving"],
            "previous_projects": "Built a personal expense tracker CLI and college event webpage",
            "career_goal": "AI/ML & Backend Software Engineer",
            "study_hours": 14,
            "pace": "balanced",
            "mode": "hands-on",
            "pref": "both",
        },
    ]

    for spec in demo_specs:
        existing_user = conn.execute("SELECT id FROM users WHERE email = ?", (spec["email"],)).fetchone()
        if existing_user:
            continue
        u_cur = conn.execute(
            "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
            (spec["email"], spec["password_hash"], now),
        )
        user_id = u_cur.lastrowid

        # Reuse legacy seeded demo student row if present without user_id
        legacy = conn.execute(
            "SELECT id FROM students WHERE is_demo = 1 AND track = ? AND user_id IS NULL LIMIT 1",
            (spec["track"],),
        ).fetchone()
        if legacy:
            conn.execute(
                """
                UPDATE students SET
                    user_id = ?, school_class = ?, college_degree = ?,
                    college_year = ?, college_semester = ?
                WHERE id = ?
                """,
                (
                    user_id,
                    spec["school_class"],
                    spec["college_degree"],
                    spec["college_year"],
                    spec["college_semester"],
                    legacy["id"],
                ),
            )
            continue

        s_cur = conn.execute(
            """
            INSERT INTO students (
                user_id, name, track, academic_level, school_class, college_degree,
                college_year, college_semester, institution, board_or_specialization,
                subjects_or_focus, strengths, interests_json, current_skills_json,
                previous_projects, career_goal, study_hours_per_week, learning_pace,
                learning_mode, resource_preference, workload_multiplier, is_demo,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1.0, 1, ?, ?)
            """,
            (
                user_id,
                spec["name"],
                spec["track"],
                spec["academic_level"],
                spec["school_class"],
                spec["college_degree"],
                spec["college_year"],
                spec["college_semester"],
                spec["institution"],
                spec["board_or_specialization"],
                spec["subjects_or_focus"],
                spec["strengths"],
                json.dumps(spec["interests"]),
                json.dumps(spec["skills"]),
                spec["previous_projects"],
                spec["career_goal"],
                spec["study_hours"],
                spec["pace"],
                spec["mode"],
                spec["pref"],
                now,
                now,
            ),
        )
        student_id = s_cur.lastrowid
        _seed_demo_student_activity(conn, student_id, spec["track"], now)


def _seed_demo_student_activity(conn: sqlite3.Connection, student_id: int, track: str, now: str) -> None:
    """Seed initial tasks/projects for optional demo accounts."""
    if track == "school":
        conn.execute(
            """
            INSERT INTO roadmap_tasks (
                student_id, plan_period, source, phase_title, topic, objective,
                resources_json, practice_activity, project_task, revision_activity,
                estimated_minutes, due_label, status, sort_order, created_at
            ) VALUES (?, 'weekly', 'ai', 'Phase 1: Coding Foundations', 'Variables & Loops in Python',
                      'Write short interactive Python scripts using variables and loops.',
                      ?, 'Build a 5-question math quiz', 'Mini Calculator', 'Trace 3 loops on paper',
                      60, 'Day 1–3', 'completed', 1, ?)
            """,
            (
                student_id,
                json.dumps([{"name": "freeCodeCamp Python (YouTube)", "kind": "YouTube", "cost": "free", "url": "https://www.youtube.com/watch?v=rfscVS0vtbw"}]),
                now,
            ),
        )
    else:
        conn.execute(
            """
            INSERT INTO roadmap_tasks (
                student_id, plan_period, source, phase_title, topic, objective,
                resources_json, practice_activity, project_task, revision_activity,
                estimated_minutes, due_label, status, sort_order, created_at
            ) VALUES (?, 'weekly', 'ai', 'Phase 1: Interview DSA Core', 'Arrays, Hashing & Two-Pointer Patterns',
                      'Master O(n) lookup patterns for technical interviews.',
                      ?, 'Solve Two Sum & Valid Anagram', 'Benchmark runtime script', 'Re-solve 2 tricky problems',
                      120, 'Mon–Wed', 'completed', 1, ?)
            """,
            (
                student_id,
                json.dumps([{"name": "NeetCode Roadmap (YouTube)", "kind": "YouTube", "cost": "free", "url": "https://neetcode.io/roadmap"}]),
                now,
            ),
        )
