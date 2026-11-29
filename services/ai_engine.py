"""AI integration layer (Gemini API via google-genai) with rich deterministic fallbacks."""

from __future__ import annotations

import json
import re
from typing import Any

from config import Config

try:
    from google import genai
except Exception:  # pragma: no cover - optional when offline
    genai = None  # type: ignore[assignment]


CAREER_CATALOG: dict[str, list[dict[str, Any]]] = {
    "school": [
        {
            "title": "Software & App Creator",
            "tagline": "Build helpful apps, websites, and interactive tools from scratch.",
            "why_suitable": "Great fit if you enjoy logical puzzles, structuring ideas step by step, and seeing instant results on screen.",
            "required_skills": ["Logical Thinking", "Basic Programming", "Python", "HTML/CSS", "Problem Solving"],
            "intro_activity": "Create a 5-question interactive quiz or calculator in Python or Scratch.",
            "subjects_helpful": ["Mathematics", "Computer Science", "English"],
            "comparison": {"coding_intensity": "Medium", "math_level": "Basic Algebra", "creativity": "High", "exploration_stage": "Beginner Friendly"},
            "keywords": ["software", "coding", "app", "web", "game", "programming"],
        },
        {
            "title": "AI & Data Explorer",
            "tagline": "Discover how computers recognize patterns, images, and language.",
            "why_suitable": "Ideal for curious minds who like math patterns, experiments, and understanding smart systems.",
            "required_skills": ["Logical Thinking", "Python", "Data Literacy", "Mathematics Foundations", "Problem Solving"],
            "intro_activity": "Train a safe browser-based gesture/image classifier using Google Teachable Machine.",
            "subjects_helpful": ["Mathematics", "Science", "Computer Science"],
            "comparison": {"coding_intensity": "Low-Medium", "math_level": "Stats & Patterns", "creativity": "Medium-High", "exploration_stage": "Exploratory"},
            "keywords": ["ai", "artificial intelligence", "data", "machine learning", "math"],
        },
        {
            "title": "Cybersecurity Defender",
            "tagline": "Learn how systems stay safe, protect privacy, and solve digital mysteries.",
            "why_suitable": "Suits detail-oriented students who love detective work, puzzles, and understanding how networks operate.",
            "required_skills": ["Digital Literacy", "Cybersecurity Basics", "Logical Thinking", "Networking Basics", "Python"],
            "intro_activity": "Complete beginner cryptography ciphers and password-strength lab activities.",
            "subjects_helpful": ["Computer Science", "Mathematics"],
            "comparison": {"coding_intensity": "Low-Medium", "math_level": "Logic & Ciphers", "creativity": "Medium", "exploration_stage": "Safe & Guided"},
            "keywords": ["cyber", "security", "network", "privacy", "puzzle"],
        },
        {
            "title": "Robotics & Hardware Maker",
            "tagline": "Combine sensors, electronics, and code to make smart physical devices.",
            "why_suitable": "Best for hands-on learners who enjoy science experiments, tinkering, and physical automation.",
            "required_skills": ["Science Foundations", "Logical Thinking", "Basic Programming", "Robotics Basics"],
            "intro_activity": "Simulate a traffic light or obstacle-detector circuit safely in TinkerCAD.",
            "subjects_helpful": ["Physics", "Mathematics", "Science"],
            "comparison": {"coding_intensity": "Low-Medium", "math_level": "Physics & Geometry", "creativity": "High", "exploration_stage": "Hands-On"},
            "keywords": ["robotics", "hardware", "physics", "iot", "science", "maker"],
        },
    ],
    "college": [
        {
            "title": "AI/ML & Backend Software Engineer",
            "tagline": "Design intelligent APIs, data pipelines, and scalable backend services.",
            "why_suitable": "Strong match for BTech/BCA/MCA students combining Python/SQL fundamentals with AI and system building.",
            "required_skills": ["Python", "Data Structures & Algorithms", "SQL", "APIs", "Machine Learning", "Git", "Core CS"],
            "intro_activity": "Build a Flask REST API that evaluates skill gaps or summarizes study notes with automated tests.",
            "subjects_helpful": ["DSA", "DBMS", "Operating Systems", "Linear Algebra & Probability"],
            "comparison": {"coding_intensity": "High", "math_level": "Linear Algebra & Stats", "interview_focus": "DSA + System Design + ML Basics", "internship_readiness": "Projects + GitHub + DSA"},
            "keywords": ["ai", "ml", "machine learning", "backend", "python", "software"],
        },
        {
            "title": "Full-Stack Web Developer",
            "tagline": "Own end-to-end web products from responsive UIs to databases and APIs.",
            "why_suitable": "Great for builders who want fast portfolio visibility for hackathons and product internships.",
            "required_skills": ["HTML/CSS", "JavaScript", "Python", "SQL", "APIs", "Git", "Data Structures & Algorithms"],
            "intro_activity": "Ship a full-stack task or hackathon tracker with authentication, REST APIs, and Chart.js metrics.",
            "subjects_helpful": ["Web Technologies", "DBMS", "Computer Networks", "DSA"],
            "comparison": {"coding_intensity": "High", "math_level": "Low-Medium", "interview_focus": "JS/DOM + Backend APIs + DSA", "internship_readiness": "2 Live Deployed Apps"},
            "keywords": ["web", "frontend", "backend", "full-stack", "javascript", "react", "html"],
        },
        {
            "title": "Data Scientist & Analytics Engineer",
            "tagline": "Turn messy datasets into forecasts, visualizations, and business insights.",
            "why_suitable": "Ideal if you enjoy statistics, SQL querying, Python notebooks, and storytelling with charts.",
            "required_skills": ["Python", "SQL", "Data Analysis", "Machine Learning", "Statistics", "Problem Solving"],
            "intro_activity": "Analyze an open dataset, compute cohort metrics, and publish an interactive insight notebook.",
            "subjects_helpful": ["Probability & Statistics", "DBMS", "Python Programming"],
            "comparison": {"coding_intensity": "Medium-High", "math_level": "High (Stats/Prob)", "interview_focus": "SQL + Case Studies + ML Metrics", "internship_readiness": "End-to-End Case Studies"},
            "keywords": ["data", "analytics", "sql", "statistics", "ml", "science"],
        },
        {
            "title": "Cybersecurity & Cloud Analyst",
            "tagline": "Protect applications, networks, and cloud deployments against modern threats.",
            "why_suitable": "Fits students curious about Linux, networking protocols, secure coding, and cloud reliability.",
            "required_skills": ["Core CS", "Networking", "Linux", "Python", "Cybersecurity Basics", "Git"],
            "intro_activity": "Audit a sample web app for OWASP Top 10 issues and write automated security checks.",
            "subjects_helpful": ["Computer Networks", "Operating Systems", "Cryptography"],
            "comparison": {"coding_intensity": "Medium", "math_level": "Discrete Math", "interview_focus": "Networking + Security Scenarios + Scripting", "internship_readiness": "Labs + Writeups + Certs"},
            "keywords": ["cyber", "security", "cloud", "devops", "linux", "network"],
        },
    ],
}


PLATFORM_LIBRARY: dict[str, list[dict[str, str]]] = {
    "school_programming": [
        {"name": "freeCodeCamp Python for Beginners (YouTube)", "kind": "YouTube Channel", "cost": "free", "url": "https://www.youtube.com/watch?v=rfscVS0vtbw"},
        {"name": "CS50 Scratch & Python Intro", "kind": "Free Course", "cost": "free", "url": "https://cs50.harvard.edu/python/"},
        {"name": "Khan Academy Computing", "kind": "Free Platform", "cost": "free", "url": "https://www.khanacademy.org/computing"},
        {"name": "Codecademy Junior / Pro Interactive", "kind": "Paid Platform", "cost": "paid", "url": "https://www.codecademy.com/"},
    ],
    "school_exploration": [
        {"name": "CrashCourse AI & Computer Science (YouTube)", "kind": "YouTube Channel", "cost": "free", "url": "https://www.youtube.com/playlist?list=PL8dPuuaLjXtO65LeD2p4_Sb5XQ51par_b"},
        {"name": "Google Teachable Machine", "kind": "Free Interactive Lab", "cost": "free", "url": "https://teachablemachine.withgoogle.com/"},
        {"name": "Brilliant.org Logic & Math Foundations", "kind": "Paid Platform", "cost": "paid", "url": "https://brilliant.org/"},
    ],
    "college_dsa": [
        {"name": "Take U Forward — Striver A2Z DSA (YouTube & Web)", "kind": "YouTube / Free Course", "cost": "free", "url": "https://takeuforward.org/"},
        {"name": "NeetCode Roadmap & Explanations (YouTube)", "kind": "YouTube Channel", "cost": "free", "url": "https://neetcode.io/roadmap"},
        {"name": "AlgoExpert / LeetCode Premium Interview Tracks", "kind": "Paid Platform", "cost": "paid", "url": "https://leetcode.com/"},
    ],
    "college_dev": [
        {"name": "Corey Schafer Python & Flask (YouTube)", "kind": "YouTube Channel", "cost": "free", "url": "https://www.youtube.com/@coreyms"},
        {"name": "freeCodeCamp Full-Stack & Data Curriculum", "kind": "Free Course", "cost": "free", "url": "https://www.freecodecamp.org/"},
        {"name": "MIT OpenCourseWare / NPTEL Core CS", "kind": "Free University Course", "cost": "free", "url": "https://nptel.ac.in/"},
        {"name": "Coursera / DeepLearning.AI Specializations", "kind": "Paid Course (Financial Aid Available)", "cost": "paid", "url": "https://www.coursera.org/"},
        {"name": "Udemy Complete Web / System Design Bootcamps", "kind": "Paid Course", "cost": "paid", "url": "https://www.udemy.com/"},
    ],
}


def filter_platforms(bucket: str, preference: str) -> list[dict[str, str]]:
    """Return study platforms matching the user's free/paid/both preference."""
    items = PLATFORM_LIBRARY.get(bucket, PLATFORM_LIBRARY["college_dev"])
    pref = (preference or "free").lower()
    if pref == "free":
        filtered = [item for item in items if item["cost"] == "free"]
        return filtered or items[:2]
    if pref == "paid":
        paid = [item for item in items if item["cost"] == "paid"]
        free_yt = [item for item in items if item["kind"].startswith("YouTube")][:1]
        return paid + free_yt if paid else items
    return items


def _call_gemini(prompt: str, expect_json: bool = False) -> Any:
    """Invoke Gemini if configured; return None on missing key or failure so caller falls back cleanly."""
    if not Config.ai_enabled() or genai is None:
        return None
    try:
        client = genai.Client(api_key=Config.GEMINI_API_KEY)
        response = client.models.generate_content(
            model=Config.GEMINI_MODEL,
            contents=prompt,
        )
        text = (response.text or "").strip()
        if not text:
            return None
        if not expect_json:
            return text
        match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
        cleaned = match.group(1) if match else text
        return json.loads(cleaned)
    except Exception:
        return None


def recommend_careers(student: dict[str, Any]) -> dict[str, Any]:
    """Generate personalized career path options and comparison metadata."""
    track = student.get("track", "college")
    catalog = CAREER_CATALOG.get(track, CAREER_CATALOG["college"])
    interests_blob = " ".join(
        [
            str(student.get("career_goal", "")),
            str(student.get("subjects_or_focus", "")),
            str(student.get("strengths", "")),
            " ".join(student.get("interests", [])),
            " ".join(student.get("current_skills", [])),
        ]
    ).lower()

    scored: list[tuple[int, dict[str, Any]]] = []
    student_skills_lower = {s.lower() for s in student.get("current_skills", [])}

    for entry in catalog:
        score = 50
        for kw in entry["keywords"]:
            if kw in interests_blob:
                score += 12
        overlap = [s for s in entry["required_skills"] if s.lower() in student_skills_lower]
        score += len(overlap) * 6
        enriched = dict(entry)
        enriched["match_score"] = min(98, score)
        enriched["matched_skills"] = overlap
        enriched["missing_skills"] = [s for s in entry["required_skills"] if s.lower() not in student_skills_lower]
        scored.append((score, enriched))

    scored.sort(key=lambda item: item[0], reverse=True)
    recommendations = [item[1] for item in scored]

    is_undecided = (student.get("career_goal") or "").strip().lower() in ("", "undecided", "exploring")
    guidance_note = (
        "You are still exploring—try two introductory activities below before committing to one track."
        if track == "school" or is_undecided
        else f"Recommendations are tailored to {student.get('academic_level', 'your current level')} and your goal ({student.get('career_goal')})."
    )

    # Optional Gemini enrichment for custom reasoning
    if Config.ai_enabled():
        ai_note = _call_gemini(
            f"Give a 2-sentence encouraging, realistic career exploration note for a {track} student "
            f"at level '{student.get('academic_level')}' with interests {student.get('interests')} "
            f"and skills {student.get('current_skills')}. Keep it age-appropriate and concise.",
            expect_json=False,
        )
        if isinstance(ai_note, str) and ai_note:
            guidance_note = ai_note

    return {
        "track": track,
        "is_undecided": is_undecided,
        "guidance_note": guidance_note,
        "recommendations": recommendations,
    }


def generate_roadmap_tasks(
    student: dict[str, Any],
    plan_period: str = "weekly",
    weak_topics: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Build an adaptive weekly or monthly task list respecting pace, study hours, and Mind Check load."""
    track = student.get("track", "college")
    skills_lower = {s.lower() for s in student.get("current_skills", [])}
    goal = (student.get("career_goal") or "Software & Technology").lower()
    pref = student.get("resource_preference", "free")
    hours = max(2, int(student.get("study_hours_per_week") or 8))
    multiplier = float(student.get("workload_multiplier") or 1.0)
    pace = (student.get("learning_pace") or "balanced").lower()
    effective_minutes_week = int(hours * 60 * multiplier * (0.85 if pace == "gentle" else 1.1 if pace == "intensive" else 1.0))

    level_text = (student.get("academic_level") or "").lower()
    is_senior_college = track == "college" and any(k in level_text for k in ("3rd", "4th", "final", "mca", "sem 5", "sem 6", "sem 7", "sem 8"))

    tasks: list[dict[str, Any]] = []

    if weak_topics:
        for idx, topic in enumerate(weak_topics[:2], start=1):
            tasks.append(
                {
                    "phase_title": "Adaptive Revision Boost",
                    "topic": f"Revision: {topic}",
                    "objective": f"Strengthen {topic} after recent assessment feedback before advancing.",
                    "resources": filter_platforms("college_dsa" if track == "college" else "school_programming", pref),
                    "practice_activity": f"Work through 3 guided exercises focused specifically on {topic}.",
                    "project_task": f"Refactor one earlier exercise applying clean {topic} patterns.",
                    "revision_activity": "Write a 5-bullet cheat sheet in your own words.",
                    "estimated_minutes": 60,
                    "due_label": "Priority This Week" if idx == 1 else "Mid-Week Revision",
                }
            )

    if track == "school":
        pool = [
            {
                "phase_title": "Digital & Logical Foundations",
                "topic": "Digital Literacy & Algorithmic Thinking",
                "objective": "Break everyday problems into clear step-by-step flowcharts and safe online habits.",
                "resources": filter_platforms("school_exploration", pref),
                "practice_activity": "Draw a flowchart for a daily routine or number-guessing puzzle.",
                "project_task": "Create a digital safety checklist poster or mini quiz.",
                "revision_activity": "Explain input, process, and output with 2 real-life examples.",
                "estimated_minutes": 50,
            },
            {
                "phase_title": "Programming Basics",
                "topic": "Python Variables, Conditions & Loops",
                "objective": "Build comfort writing small programs using variables, if/else, and loops.",
                "resources": filter_platforms("school_programming", pref),
                "practice_activity": "Code a multiplication table helper and temperature converter.",
                "project_task": "Build a beginner-friendly Text Adventure or Trivia Game.",
                "revision_activity": "Trace 3 short loop snippets on paper before running them.",
                "estimated_minutes": 75,
            },
            {
                "phase_title": "Math & Science Tech Link",
                "topic": "Coordinates, Ratios & Logic in Code",
                "objective": "See how school math powers animations, sensors, and simple AI predictions.",
                "resources": filter_platforms("school_exploration", pref),
                "practice_activity": "Plot simple shapes or simulate coin-toss probability in Python.",
                "project_task": "Visual Pattern Generator or Science Formula Helper.",
                "revision_activity": "Connect 2 math formulas you know to how games calculate scores.",
                "estimated_minutes": 60,
            },
            {
                "phase_title": "Career Exploration Activity",
                "topic": "Explore AI, Cybersecurity & Robotics Careers",
                "objective": "Try safe mini-demos across tech fields without rushing a permanent career choice.",
                "resources": filter_platforms("school_exploration", pref),
                "practice_activity": "Compare what an AI engineer vs. cybersecurity defender does daily.",
                "project_task": "Write a short 'Day in the Life' reflection on your favorite tech demo.",
                "revision_activity": "Update your profile interests based on what felt most fun.",
                "estimated_minutes": 45,
            },
        ]
        # Skip intro programming if student already knows Python
        if "python" in skills_lower:
            pool[1]["topic"] = "Python Functions & Lists for Mini Projects"
            pool[1]["objective"] = "Organize code into reusable functions and lists."
    else:
        pool = []
        if not is_senior_college and "python" not in skills_lower and "javascript" not in skills_lower:
            pool.append(
                {
                    "phase_title": "Programming Fundamentals",
                    "topic": "Modular Python / JS & Git Workflow",
                    "objective": "Write clean functions, handle edge cases, and version code with Git commits.",
                    "resources": filter_platforms("college_dev", pref),
                    "practice_activity": "Solve 5 input-parsing and string-manipulation exercises.",
                    "project_task": "Initialize a clean GitHub repository with README and unit tests.",
                    "revision_activity": "Review time/space complexity of your solutions.",
                    "estimated_minutes": 110,
                }
            )

        pool.extend(
            [
                {
                    "phase_title": "DSA & Interview Readiness",
                    "topic": "Arrays, Hash Maps, Sliding Window & Recursion",
                    "objective": "Recognize core interview patterns and articulate Big-O complexity clearly.",
                    "resources": filter_platforms("college_dsa", pref),
                    "practice_activity": "Solve 4 curated DSA problems (2 easy, 2 medium) and write complexity notes.",
                    "project_task": "Maintain a structured DSA pattern notebook with edge cases.",
                    "revision_activity": "Re-implement 1 solved problem from memory under a 20-minute timer.",
                    "estimated_minutes": 140,
                },
                {
                    "phase_title": "Core CS Subjects",
                    "topic": "DBMS Normalization, SQL Joins & OS/Networking Basics",
                    "objective": "Connect university CS theory to real backend and interview questions.",
                    "resources": filter_platforms("college_dev", pref),
                    "practice_activity": "Write 6 SQL join/aggregation queries and explain indexing trade-offs.",
                    "project_task": "Add normalized relational schema diagram to your portfolio repo.",
                    "revision_activity": "Practice answering 5 rapid-fire DBMS/OS interview questions aloud.",
                    "estimated_minutes": 100,
                },
                {
                    "phase_title": "Career-Specific Tech Stack",
                    "topic": (
                        "Machine Learning Pipelines & Model Evaluation"
                        if any(k in goal for k in ("ai", "ml", "data"))
                        else "REST APIs, Validation & Testing"
                    ),
                    "objective": (
                        "Train, evaluate, and serve a clean baseline ML model with clear metrics."
                        if any(k in goal for k in ("ai", "ml", "data"))
                        else "Build production-style API endpoints with error handling and automated tests."
                    ),
                    "resources": filter_platforms("college_dev", pref),
                    "practice_activity": "Implement one end-to-end endpoint or notebook experiment with test cases.",
                    "project_task": "Ship one milestone feature toward your flagship internship project.",
                    "revision_activity": "Document architecture trade-offs in your project README.",
                    "estimated_minutes": 150,
                },
                {
                    "phase_title": "Portfolio, Resume & Placement Prep",
                    "topic": "Impact-Driven Resume Bullets & Mock Interview Drill",
                    "objective": "Translate your projects into measurable resume bullets and crisp STAR stories.",
                    "resources": filter_platforms("college_dev", pref),
                    "practice_activity": "Draft 3 quantified project bullets and record a 2-minute project walkthrough.",
                    "project_task": "Polish live demo screenshots and setup instructions on GitHub.",
                    "revision_activity": "Take a Weekly/Monthly Mock Test to benchmark readiness.",
                    "estimated_minutes": 75,
                },
            ]
        )

    target_count = 4 if plan_period == "weekly" else 6
    if plan_period == "monthly" and len(pool) < target_count:
        pool.append(
            {
                "phase_title": "Monthly Capstone Milestone",
                "topic": "End-to-End Mini Project & Peer/Mentor Review",
                "objective": "Integrate this month's topics into one demonstrable artifact.",
                "resources": filter_platforms("college_dev" if track == "college" else "school_programming", pref),
                "practice_activity": "Complete final testing and fix 3 edge cases.",
                "project_task": "Publish project demo or share summary with a mentor.",
                "revision_activity": "Take the Monthly Assessment covering all completed topics.",
                "estimated_minutes": 120,
            }
        )

    due_labels_weekly = ["Day 1–2", "Day 3–4", "Day 5–6", "Day 7"]
    due_labels_monthly = ["Week 1", "Week 2", "Week 3", "Week 4", "Week 4 Wrap-up", "End of Month"]
    due_labels = due_labels_weekly if plan_period == "weekly" else due_labels_monthly

    combined = (tasks + pool)[:target_count]
    total_target_minutes = effective_minutes_week if plan_period == "weekly" else effective_minutes_week * 4
    per_task_cap = max(35, total_target_minutes // max(1, len(combined)))

    for idx, item in enumerate(combined):
        item["estimated_minutes"] = min(item["estimated_minutes"], per_task_cap)
        item.setdefault("due_label", due_labels[idx % len(due_labels)])

    return combined


def generate_assistant_reply(
    student: dict[str, Any],
    context_summary: dict[str, Any],
    user_message: str,
) -> str:
    """Answer student career/study questions grounded in profile, progress, and wellness state."""
    if Config.ai_enabled():
        prompt = (
            "You are CareerPath AI, a supportive, practical career companion for school and college students.\n"
            f"Student Profile: {json.dumps(student)}\n"
            f"Live Progress Context: {json.dumps(context_summary)}\n"
            f"Student Question: {user_message}\n\n"
            "Instructions: Be concise, encouraging, actionable, and grounded in their actual skills, tasks, "
            "academic level, and workload multiplier. Do not claim unverified live deadlines as confirmed. "
            "Never give medical diagnoses."
        )
        ai_reply = _call_gemini(prompt, expect_json=False)
        if isinstance(ai_reply, str) and ai_reply:
            return ai_reply

    msg = user_message.lower()
    name = student.get("name", "there").split()[0]
    track = student.get("track", "college")
    goal = student.get("career_goal", "Undecided")
    skills = student.get("current_skills", [])
    pending_tasks = context_summary.get("pending_tasks", [])
    weak_areas = context_summary.get("weak_areas", [])
    eligible_opps = context_summary.get("eligible_opportunities", [])
    multiplier = float(student.get("workload_multiplier") or 1.0)

    if any(k in msg for k in ("suitable", "which career", "career path", "undecided")):
        career_data = recommend_careers(student)
        top_two = career_data["recommendations"][:2]
        names = " and ".join(c["title"] for c in top_two)
        return (
            f"Hi {name}! Based on your {student.get('academic_level')} background and interests "
            f"({', '.join(student.get('interests', []) or ['technology exploration'])}), **{names}** stand out.\n\n"
            f"- **Why:** {top_two[0]['why_suitable']}\n"
            f"- **Try next:** {top_two[0]['intro_activity']}\n"
            "Open the **Career Explorer** tab to compare required skills side by side."
        )

    if any(k in msg for k in ("revise", "mock test", "test", "weak")):
        if weak_areas:
            return (
                f"Before your next mock test, {name}, prioritize revising: **{', '.join(weak_areas)}**.\n\n"
                "1. Review your incorrect answers and write a 5-line summary per topic.\n"
                + (
                    "2. Re-solve 2 array/hashing DSA problems cleanly without hints.\n"
                    if track == "college"
                    else "2. Trace 2 short Python loop examples by hand.\n"
                )
                + "3. Retake a short Weekly Mock Test from the **Mock Tests & DSA** tab."
            )
        return (
            f"You do not have flagged weak areas yet! Start by completing 1–2 tasks in your "
            f"**Roadmap**, then generate a **Weekly Mock Test** so CareerPath AI can target questions to what you just studied."
        )

    if any(k in msg for k in ("hackathon", "internship", "opportunity", "eligible")):
        if eligible_opps:
            top = eligible_opps[0]
            return (
                f"You currently show **{top['readiness_percent']}% readiness** for **{top['title']}** ({top['organization']}).\n\n"
                f"- **Matched skills:** {', '.join(top['matched_skills']) or 'Foundational track match'}\n"
                f"- **Boost your odds by working on:** {', '.join(top['missing_skills']) or 'Polishing a live project demo'}\n"
                "Remember: readiness guides preparation—always verify final dates on the official link."
            )
        return (
            f"Check the **Opportunities for You** tab to see skill gaps for internships and hackathons matching your {track} track."
        )

    if any(k in msg for k in ("project", "build", "portfolio")):
        if track == "school":
            return (
                f"For {student.get('academic_level')}, keep projects fun, safe, and focused on core logic:\n"
                "- **Starter:** Python Trivia Quiz or Study Break Timer\n"
                "- **Next:** Gesture/Sound Classifier in Google Teachable Machine\n"
                "Visit the **Projects Lab** tab for step-by-step guidance."
            )
        return (
            f"For **{goal}**, aim for 1–2 portfolio projects that prove real engineering skill:\n"
            "- Include clean Git history, automated tests, and measurable results in your README.\n"
            "- Build an API + SQL-backed project or an applied ML tool aligned with your missing skills.\n"
            "Check **Projects Lab** for tailored Intermediate and Advanced blueprints."
        )

    if any(k in msg for k in ("stress", "balance", "workload", "overwhelm", "manage", "time")):
        pace_note = (
            "Your recent Mind Check already scaled your recommended workload down so you can recover sustainably."
            if multiplier < 1.0
            else "If your schedule feels heavy, run a quick **Monthly Mind Check** to automatically lighten your study targets."
        )
        return (
            f"With **{student.get('study_hours_per_week')} hrs/week** available, focus on consistency over cramming:\n"
            "1. Pick **1 core topic + 1 small practice task** per session.\n"
            "2. Protect sleep and take guilt-free breaks between study blocks.\n"
            f"3. {pace_note}"
        )

    # Default "What should I learn next?" response
    next_task = pending_tasks[0]["topic"] if pending_tasks else "your next Skill Gap diagnostic"
    return (
        f"Here is your personalized next step, {name} ({student.get('academic_level')} → **{goal}**):\n\n"
        f"- **Current skills:** {', '.join(skills) if skills else 'Getting started'}\n"
        f"- **Learn next:** **{next_task}**\n"
        f"- **Study budget:** ~{int(int(student.get('study_hours_per_week') or 8) * multiplier)} hrs/week "
        f"({student.get('resource_preference', 'free')} resources prioritized)\n\n"
        "Check off your next task in **Roadmap & Plans** or ask me about projects, DSA prep, or eligible hackathons!"
    )
