"""
Assessment Service — CareerPath AI

Skill Gap Assessment: questions generated from the student's OWN declared skills to test depth.
Mock Tests: user picks topics from their completed roadmap tasks;
            AI generates questions AND evaluates answers with narrative feedback.
DSA sandbox runner for coding questions.
"""

from __future__ import annotations

import ast
import json
import sqlite3
import subprocess
import sys
import textwrap
from typing import Any

from config import Config
from db import db_session, parse_json_field, utc_now

try:
    from google import genai as _genai_sdk
except Exception:  # pragma: no cover
    _genai_sdk = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Skill-level question bank keyed by SKILL NAME (not track)
# Used to test depth of a skill the student already declared they know.
# ---------------------------------------------------------------------------
SKILL_DEPTH_BANK: dict[str, list[dict[str, Any]]] = {
    "Digital Literacy": [
        {
            "id": "dl_1",
            "prompt": "You receive an email saying you won a prize and must click a link immediately. What should you do?",
            "options": ["Click the link right away", "Check the sender address and avoid clicking suspicious links",
                        "Reply with your phone number", "Forward to friends"],
            "answer": "Check the sender address and avoid clicking suspicious links",
            "explanation": "Urgency + unexpected prizes are classic phishing tactics. Always verify before clicking.",
            "level": "beginner",
        }
    ],
    "Logical Thinking": [
        {
            "id": "lt_1",
            "prompt": "A function doubles every number in a list. Input: [1, 2, 3]. What is the output?",
            "options": ["[1, 2, 3]", "[2, 4, 6]", "[2, 2, 2]", "[1, 4, 9]"],
            "answer": "[2, 4, 6]",
            "explanation": "Each element is multiplied by 2: 1×2=2, 2×2=4, 3×2=6.",
            "level": "beginner",
        }
    ],
    "Scratch Basics": [
        {
            "id": "scratch_1",
            "prompt": "In Scratch, which block makes a sprite move 10 steps forward?",
            "options": ["Say 'Hello'", "Move 10 steps", "Wait 1 second", "Change color"],
            "answer": "Move 10 steps",
            "explanation": "'Move 10 steps' advances the sprite 10 pixels in its current direction.",
            "level": "beginner",
        }
    ],
    "Basic Programming": [
        {
            "id": "bp_1",
            "prompt": "Which Python statement correctly prints 'Hello World'?",
            "options": ["echo 'Hello World'", "print('Hello World')", "console.log('Hello World')", "say('Hello World')"],
            "answer": "print('Hello World')",
            "explanation": "In Python, print() is the built-in function to output text.",
            "level": "beginner",
        }
    ],
    "Python": [
        {
            "id": "py_1",
            "prompt": "What does `len([10, 20, 30, 40])` return in Python?",
            "options": ["3", "4", "40", "10"],
            "answer": "4",
            "explanation": "len() counts the number of elements in a list; this list has 4.",
            "level": "beginner",
        },
        {
            "id": "py_2",
            "prompt": "What is the output of this snippet?\n```python\nx = [1, 2, 3]\nprint(x[-1])\n```",
            "options": ["1", "2", "3", "Error"],
            "answer": "3",
            "explanation": "Negative indexing: -1 refers to the last element.",
            "level": "intermediate",
        },
        {
            "id": "py_3",
            "prompt": "Which built-in turns a list of strings into a single comma-joined string?",
            "options": ["str.join(list)", "', '.join(list)", "list.concat(',')", "merge(list, ',')"],
            "answer": "', '.join(list)",
            "explanation": "str.join(iterable) is called on the delimiter string, not the list.",
            "level": "intermediate",
        },
    ],
    "HTML/CSS": [
        {
            "id": "html_1",
            "prompt": "Which HTML tag creates the largest heading?",
            "options": ["<h6>", "<heading>", "<h1>", "<title>"],
            "answer": "<h1>",
            "explanation": "<h1> is the top-level heading tag in HTML.",
            "level": "beginner",
        },
        {
            "id": "html_2",
            "prompt": "Which CSS property controls the space *inside* an element's border?",
            "options": ["margin", "border-gap", "padding", "spacing"],
            "answer": "padding",
            "explanation": "padding is inside the border; margin is outside.",
            "level": "beginner",
        },
    ],
    "JavaScript": [
        {
            "id": "js_1",
            "prompt": "Which method adds an element to the END of a JavaScript array?",
            "options": ["arr.append()", "arr.push()", "arr.add()", "arr.insert()"],
            "answer": "arr.push()",
            "explanation": "push() appends one or more elements to the end of an array.",
            "level": "beginner",
        },
        {
            "id": "js_2",
            "prompt": "What does `typeof null` return in JavaScript?",
            "options": ["'null'", "'undefined'", "'object'", "'boolean'"],
            "answer": "'object'",
            "explanation": "This is a historic JavaScript quirk — typeof null returns 'object'.",
            "level": "intermediate",
        },
    ],
    "SQL": [
        {
            "id": "sql_1",
            "prompt": "Which SQL clause filters rows *after* a GROUP BY aggregation?",
            "options": ["WHERE", "HAVING", "ORDER BY", "LIMIT"],
            "answer": "HAVING",
            "explanation": "WHERE filters before grouping; HAVING filters aggregated groups.",
            "level": "beginner",
        },
        {
            "id": "sql_2",
            "prompt": "Which JOIN returns ALL rows from both tables, with NULLs for non-matching rows?",
            "options": ["INNER JOIN", "LEFT JOIN", "FULL OUTER JOIN", "CROSS JOIN"],
            "answer": "FULL OUTER JOIN",
            "explanation": "FULL OUTER JOIN returns all rows from both sides, filling NULLs where there's no match.",
            "level": "intermediate",
        },
    ],
    "Git": [
        {
            "id": "git_1",
            "prompt": "Which command creates AND switches to a new branch in modern Git?",
            "options": ["git branch new", "git switch -c new", "git commit -b new", "git merge --new"],
            "answer": "git switch -c new",
            "explanation": "git switch -c <name> creates and checks out a new branch in one step.",
            "level": "beginner",
        },
        {
            "id": "git_2",
            "prompt": "What does `git rebase main` do when run from a feature branch?",
            "options": [
                "Merges feature into main with a merge commit",
                "Replays feature branch commits on top of the latest main",
                "Deletes the feature branch",
                "Pushes feature to origin",
            ],
            "answer": "Replays feature branch commits on top of the latest main",
            "explanation": "Rebase rewrites commit history by re-applying commits on a new base.",
            "level": "intermediate",
        },
    ],
    "APIs": [
        {
            "id": "api_1",
            "prompt": "Which HTTP status code means 'resource successfully created'?",
            "options": ["200 OK", "201 Created", "204 No Content", "400 Bad Request"],
            "answer": "201 Created",
            "explanation": "201 is returned when a POST request successfully creates a new resource.",
            "level": "beginner",
        },
        {
            "id": "api_2",
            "prompt": "What prevents SQL injection in a backend API?",
            "options": [
                "Escaping HTML characters",
                "Using parameterized / prepared SQL queries",
                "Storing queries in environment variables",
                "Using GET instead of POST",
            ],
            "answer": "Using parameterized / prepared SQL queries",
            "explanation": "Parameter binding separates SQL logic from untrusted user data.",
            "level": "intermediate",
        },
    ],
    "Data Structures & Algorithms": [
        {
            "id": "dsa_1",
            "prompt": "What is the average time complexity of a hash map lookup?",
            "options": ["O(n)", "O(log n)", "O(1)", "O(n²)"],
            "answer": "O(1)",
            "explanation": "Hash tables provide O(1) average lookup using key hashing.",
            "level": "beginner",
        },
        {
            "id": "dsa_2",
            "prompt": "A stack is used to solve which of these problems most naturally?",
            "options": [
                "Finding the shortest path in a graph",
                "Checking balanced parentheses",
                "Sorting a list in-place",
                "Finding the median of a stream",
            ],
            "answer": "Checking balanced parentheses",
            "explanation": "Stacks (LIFO) match opening/closing brackets in a single pass.",
            "level": "beginner",
        },
        {
            "id": "dsa_3",
            "prompt": "Which sorting algorithm has O(n log n) time in the average AND worst case?",
            "options": ["Quick Sort", "Merge Sort", "Bubble Sort", "Insertion Sort"],
            "answer": "Merge Sort",
            "explanation": "Merge Sort always splits and merges in O(n log n), even worst case.",
            "level": "intermediate",
        },
    ],
    "Machine Learning": [
        {
            "id": "ml_1",
            "prompt": "What does overfitting mean in a machine learning model?",
            "options": [
                "The model performs well on training data but poorly on unseen data",
                "The model was trained for too few epochs",
                "The model uses too many features",
                "The model has too low a learning rate",
            ],
            "answer": "The model performs well on training data but poorly on unseen data",
            "explanation": "Overfitting means the model memorises training examples instead of learning general patterns.",
            "level": "beginner",
        },
        {
            "id": "ml_2",
            "prompt": "Which metric is most appropriate when class imbalance is severe (e.g., 95% negative, 5% positive)?",
            "options": ["Accuracy", "Precision-Recall AUC or F1-Score", "Mean Squared Error", "R² Score"],
            "answer": "Precision-Recall AUC or F1-Score",
            "explanation": "Accuracy is misleading with imbalanced classes; Precision-Recall or F1 reveals true performance.",
            "level": "intermediate",
        },
    ],
    "Problem Solving": [
        {
            "id": "ps_1",
            "prompt": "Before writing code, what's the most important first step when given a new problem?",
            "options": [
                "Start coding immediately",
                "Understand the problem: clarify inputs, outputs, and edge cases",
                "Pick the fastest algorithm",
                "Search for a solution online",
            ],
            "answer": "Understand the problem: clarify inputs, outputs, and edge cases",
            "explanation": "Defining the problem clearly prevents wasted effort and catches edge cases early.",
            "level": "beginner",
        }
    ],
    "Core CS": [
        {
            "id": "cs_1",
            "prompt": "What prevents one process from directly reading another process's memory in modern operating systems?",
            "options": ["Firewalls", "Virtual memory and process isolation", "Thread locks", "HTTPS"],
            "answer": "Virtual memory and process isolation",
            "explanation": "Each process gets its own virtual address space; the OS prevents cross-process reads.",
            "level": "intermediate",
        }
    ],
    "Robotics Basics": [
        {
            "id": "rob_1",
            "prompt": "What does a sensor do in a simple robotic system?",
            "options": [
                "Executes motor commands",
                "Collects data from the environment for the controller",
                "Stores battery power",
                "Provides internet connectivity",
            ],
            "answer": "Collects data from the environment for the controller",
            "explanation": "Sensors (infrared, ultrasonic, cameras) feed environmental data to the robot's decision logic.",
            "level": "beginner",
        }
    ],
    "Mathematics Foundations": [
        {
            "id": "mf_1",
            "prompt": "If a list has 5 items and you pick one uniformly at random, what is the probability of picking any specific item?",
            "options": ["1/4", "1/5", "5/1", "1/2"],
            "answer": "1/5",
            "explanation": "With 5 equally likely outcomes, each has probability 1/5 = 0.2.",
            "level": "beginner",
        }
    ],
}

# DSA coding problems for interview prep (college track)
DSA_CODING_BANK: list[dict[str, Any]] = [
    {
        "id": "dsa_code_two_sum",
        "topic": "Arrays & Hash Maps",
        "type": "dsa_code",
        "prompt": (
            "Write a Python function `solve(nums, target)` that returns a sorted list of two distinct "
            "indices `[i, j]` whose values sum to `target`. Assume exactly one solution exists."
        ),
        "starter_code": "def solve(nums, target):\n    # Your solution here\n    pass\n",
        "function_name": "solve",
        "sample_input": "nums=[2,7,11,15], target=9",
        "sample_output": "[0, 1]",
        "test_cases": [
            {"args": [[2, 7, 11, 15], 9], "expected": [0, 1]},
            {"args": [[3, 2, 4], 6], "expected": [1, 2]},
            {"args": [[3, 3], 6], "expected": [0, 1]},
        ],
        "reference_solution": (
            "def solve(nums, target):\n"
            "    seen = {}\n"
            "    for i, x in enumerate(nums):\n"
            "        if target - x in seen:\n"
            "            return [seen[target - x], i]\n"
            "        seen[x] = i\n"
            "    return []\n"
        ),
        "explanation": (
            "Use a hash map to store index of each seen value. "
            "For each element x, check if (target-x) is already seen. O(n) time, O(n) space."
        ),
    },
    {
        "id": "dsa_code_valid_parens",
        "topic": "Stacks",
        "type": "dsa_code",
        "prompt": (
            "Write a Python function `solve(s)` that returns `True` if the bracket string `s` "
            "(containing `()[]{}`) is balanced and properly nested, else `False`."
        ),
        "starter_code": "def solve(s):\n    # Your solution here\n    pass\n",
        "function_name": "solve",
        "sample_input": "s='({[]})'",
        "sample_output": "True",
        "test_cases": [
            {"args": ["({[]})"], "expected": True},
            {"args": ["()[]{}"], "expected": True},
            {"args": ["(]"], "expected": False},
            {"args": ["((("], "expected": False},
        ],
        "reference_solution": (
            "def solve(s):\n"
            "    stack, pairs = [], {')':'(',']':'[','}':'{'}\n"
            "    for c in s:\n"
            "        if c in '([{':\n"
            "            stack.append(c)\n"
            "        elif not stack or stack[-1] != pairs[c]:\n"
            "            return False\n"
            "        else:\n"
            "            stack.pop()\n"
            "    return not stack\n"
        ),
        "explanation": "Push opening brackets; for each closing bracket verify the stack top matches. O(n) time.",
    },
]

BLOCKED_IMPORTS = {"os", "sys", "subprocess", "socket", "shutil", "pathlib", "ctypes", "importlib"}
BLOCKED_CALLS = {"open", "eval", "exec", "__import__", "compile", "input"}


# ---------------------------------------------------------------------------
# Gemini helper (unified with ai_engine for mock-test generation + evaluation)
# ---------------------------------------------------------------------------
def _gemini_chat(prompt: str) -> str | None:
    if not Config.ai_enabled() or _genai_sdk is None:
        return None
    try:
        client = _genai_sdk.Client(api_key=Config.GEMINI_API_KEY)
        response = client.models.generate_content(model=Config.GEMINI_MODEL, contents=prompt)
        return (response.text or "").strip() or None
    except Exception:
        return None


def _gemini_json(prompt: str) -> Any:
    text = _gemini_chat(prompt)
    if not text:
        return None
    import re
    m = re.search(r"(\[.*\]|\{.*\})", text, re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return None


# ---------------------------------------------------------------------------
# SKILL GAP ASSESSMENT — questions built from student's OWN declared skills
# ---------------------------------------------------------------------------
def build_skill_gap_questions(student: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Generate diagnostic questions from the SKILLS the student declared they know,
    to assess *depth*, not just surface-level coverage.
    """
    skills = [s.strip() for s in student.get("current_skills", []) if s.strip()]
    if not skills:
        # Fallback: assess entry-level skills for the track
        skills = ["Logical Thinking", "Basic Programming"] if student.get("track") == "school" else ["Python", "Problem Solving"]

    questions: list[dict[str, Any]] = []
    for skill in skills:
        bank = SKILL_DEPTH_BANK.get(skill, [])
        for q in bank[:2]:  # up to 2 depth questions per skill
            safe = {k: v for k, v in q.items() if k not in ("answer", "explanation")}
            questions.append({**safe, "skill": skill, "topic": skill})

    # Cap at 10 questions to keep it focused
    return questions[:10]


def start_skill_assessment(student: dict[str, Any]) -> dict[str, Any]:
    """Return skill-gap diagnostic questions tailored to the student's declared skills."""
    questions = build_skill_gap_questions(student)
    skills_tested = list({q["skill"] for q in questions})

    prompt_note = (
        "These questions test the DEPTH of skills you said you know. "
        "They reveal which areas need reinforcement before you advance."
    )
    if not questions:
        prompt_note = "No matching depth questions found. Please complete your profile with skills you have."

    return {
        "track": student.get("track", "college"),
        "career_goal": student.get("career_goal", "Undecided"),
        "skills_being_tested": skills_tested,
        "question_note": prompt_note,
        "questions": questions,
    }


def submit_skill_assessment(db_path: str, student: dict[str, Any], answers: dict[str, str]) -> dict[str, Any]:
    """Grade the skill-depth quiz and persist results with per-skill breakdown."""
    skills = [s.strip() for s in student.get("current_skills", []) if s.strip()]
    if not skills:
        skills = ["Logical Thinking", "Basic Programming"] if student.get("track") == "school" else ["Python", "Problem Solving"]

    all_questions: list[dict[str, Any]] = []
    for skill in skills:
        for q in SKILL_DEPTH_BANK.get(skill, [])[:2]:
            all_questions.append({**q, "skill": skill})
    all_questions = all_questions[:10]

    per_skill_correct: dict[str, int] = {}
    per_skill_total: dict[str, int] = {}
    weak_skills: list[str] = []
    strong_skills: list[str] = []
    breakdown: list[dict[str, Any]] = []
    total_correct = 0

    for q in all_questions:
        sk = q["skill"]
        per_skill_total[sk] = per_skill_total.get(sk, 0) + 1
        given = answers.get(q["id"], "")
        correct = given == q["answer"]
        if correct:
            total_correct += 1
            per_skill_correct[sk] = per_skill_correct.get(sk, 0) + 1
        breakdown.append({
            "id": q["id"],
            "skill": sk,
            "correct": correct,
            "given": given,
            "expected": q["answer"],
            "explanation": q["explanation"],
            "level": q.get("level", "intermediate"),
        })

    for sk, total in per_skill_total.items():
        ratio = per_skill_correct.get(sk, 0) / total
        if ratio < 0.6:
            weak_skills.append(sk)
        elif ratio >= 0.8:
            strong_skills.append(sk)

    score = round((total_correct / max(1, len(all_questions))) * 100.0, 1)
    existing = sorted(strong_skills)
    missing = weak_skills  # skills declared but weak at depth level

    # AI-generated personalised explanation
    ai_feedback = _gemini_chat(
        f"Student: {student.get('track')} track, goal '{student.get('career_goal')}'. "
        f"Skill depth test score: {score}%. Strong in: {strong_skills}. Needs work in: {weak_skills}. "
        f"Give 3-sentence personalised feedback + 2 concrete next actions. Be encouraging and specific."
    )

    recs = []
    for sk in weak_skills:
        recs.append(f"Revisit {sk}: work through 2–3 practice exercises to strengthen your foundation.")
    if not recs:
        recs = ["Strong across your declared skills! Move to practical projects and mock tests."]
    if ai_feedback:
        recs.insert(0, ai_feedback)

    from services.ai_engine import filter_platforms
    pref = student.get("resource_preference", "free")
    bucket = "college_dsa" if student.get("track") == "college" else "school_programming"
    resources = filter_platforms(bucket, pref)

    now = utc_now()
    with db_session(db_path) as conn:
        conn.execute(
            """INSERT INTO skill_assessments
               (student_id, career_goal, score, existing_skills_json,
                missing_skills_json, weak_skills_json, recommendations_json, answers_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                student["id"],
                student.get("career_goal", "Undecided"),
                score,
                json.dumps(sorted(set(student.get("current_skills", [])) - set(weak_skills))),
                json.dumps(missing),
                json.dumps(weak_skills),
                json.dumps(recs),
                json.dumps(answers),
                now,
            ),
        )

    return {
        "score": score,
        "skills_tested": list(per_skill_total.keys()),
        "strong_skills": strong_skills,
        "weak_skills": weak_skills,
        "existing_skills": existing,
        "missing_skills": missing,
        "gaps": weak_skills,
        "recommendations": recs,
        "recommended_resources": resources,
        "breakdown": breakdown,
    }


# ---------------------------------------------------------------------------
# MOCK TEST — user picks topics from their completed tasks; AI generates + evaluates
# ---------------------------------------------------------------------------
def get_available_test_topics(db_path: str, student_id: int) -> list[str]:
    """Return unique topics from both completed and in-progress roadmap tasks."""
    with db_session(db_path) as conn:
        rows = conn.execute(
            """SELECT DISTINCT topic FROM roadmap_tasks
               WHERE student_id = ? AND status IN ('completed', 'in_progress')
               ORDER BY id DESC""",
            (student_id,),
        ).fetchall()
    if rows:
        return [r["topic"] for r in rows]
    # Fallback: all tasks if none completed yet
    with db_session(db_path) as conn:
        rows = conn.execute(
            "SELECT DISTINCT topic FROM roadmap_tasks WHERE student_id = ? ORDER BY sort_order ASC LIMIT 6",
            (student_id,),
        ).fetchall()
    return [r["topic"] for r in rows]


def _ai_generate_questions(student: dict[str, Any], selected_topics: list[str], cadence: str) -> list[dict[str, Any]]:
    """
    Use Gemini to generate test questions for the selected topics.
    Falls back to a deterministic bank if Gemini unavailable.
    """
    track = student.get("track", "college")
    goal = student.get("career_goal", "Software Development")
    n_mcq = 4 if cadence == "weekly" else 6
    include_dsa = track == "college"
    include_coding = include_dsa and any(
        kw in " ".join(selected_topics).lower()
        for kw in ("dsa", "array", "data structure", "algorithm", "linked", "tree", "graph", "stack", "queue")
    )

    if Config.ai_enabled():
        prompt = textwrap.dedent(f"""
            You are CareerPath AI, an expert computer science educator.
            Generate a {cadence} mock test for a {track} student aiming to become a {goal}.
            Topics covered this period: {', '.join(selected_topics)}.

            Output ONLY valid JSON — a list of question objects with this exact schema:
            [
              {{
                "id": "q1",
                "topic": "<topic name>",
                "type": "mcq",
                "prompt": "<clear question text>",
                "options": ["A", "B", "C", "D"],
                "answer": "<correct option text>",
                "explanation": "<why this is correct>"
              }},
              {{
                "id": "q2",
                "topic": "<topic name>",
                "type": "short",
                "prompt": "<conceptual or communication question>",
                "sample_answer": "<model 2-3 sentence answer>",
                "keywords": ["keyword1", "keyword2"],
                "explanation": "<what a good answer covers>"
              }}
            ]

            Rules:
            - Generate {n_mcq} MCQ questions (type=mcq), 1 short-answer/communication question (type=short).
            {"- Also include 1 DSA coding problem object (type=dsa_code) with fields: id, topic, type, prompt, starter_code, function_name, sample_input, sample_output, test_cases (list of args/expected), explanation." if include_coding else ""}
            - MCQ questions must have exactly 4 options with one clearly correct answer.
            - Questions must be directly based on these topics: {', '.join(selected_topics)}.
            - Difficulty level: appropriate for {track} student, {goal} target.
            - Return ONLY the JSON array, no markdown, no extra text.
        """).strip()

        ai_qs = _gemini_json(prompt)
        if isinstance(ai_qs, list) and len(ai_qs) >= 2:
            # Sanitise — ensure required fields exist
            valid = []
            for idx, q in enumerate(ai_qs):
                if not isinstance(q, dict):
                    continue
                q.setdefault("id", f"aiq_{idx + 1}")
                q.setdefault("topic", selected_topics[0] if selected_topics else "General")
                q.setdefault("type", "mcq")
                q.setdefault("prompt", "")
                if q["type"] == "mcq":
                    q.setdefault("options", [])
                    q.setdefault("answer", "")
                    q.setdefault("explanation", "")
                valid.append(q)
            if valid:
                return valid

    # Deterministic fallback — build from skill bank for declared skills
    questions: list[dict[str, Any]] = []
    skills = student.get("current_skills", [])
    for idx, topic in enumerate(selected_topics[:n_mcq]):
        # Try to find matching skill question
        matched = None
        for sk in skills:
            bank = SKILL_DEPTH_BANK.get(sk, [])
            for q in bank:
                if q["id"] not in {prev["id"] for prev in questions}:
                    matched = {
                        "id": f"fb_{idx}_{q['id']}",
                        "topic": topic,
                        "type": "mcq",
                        "prompt": q["prompt"],
                        "options": q["options"],
                        "answer": q["answer"],
                        "explanation": q["explanation"],
                    }
                    break
            if matched:
                break

        if not matched:
            matched = {
                "id": f"fb_gen_{idx}",
                "topic": topic,
                "type": "short",
                "prompt": f"Briefly explain the most important concept you learned about '{topic}' this week.",
                "sample_answer": "Student should describe the core concept in 2-3 sentences with an example.",
                "keywords": ["concept", "example", "learned"],
                "explanation": "A strong answer states the core idea and gives a concrete example.",
            }
        questions.append(matched)

    # Short-answer communication question
    questions.append({
        "id": "comm_q1",
        "topic": selected_topics[0] if selected_topics else "Study Topics",
        "type": "short",
        "prompt": f"Explain how '{selected_topics[0] if selected_topics else 'your recent topic'}' connects to your career goal of {goal}.",
        "sample_answer": "Student should link technical learning to a real career application.",
        "keywords": ["career", "apply", "real", "project", "job"],
        "explanation": "Good answers connect theory to practical use in the target career.",
    })

    # Add DSA coding if applicable
    if include_coding and DSA_CODING_BANK:
        dsa = DSA_CODING_BANK[0]
        questions.append({**dsa, "topic": selected_topics[0]})

    return questions


def _ai_evaluate_answers(
    student: dict[str, Any],
    questions: list[dict[str, Any]],
    answers: dict[str, str],
    code_results: dict[str, Any],
) -> dict[str, Any]:
    """
    Use Gemini to evaluate all answers holistically and generate narrative feedback.
    Returns: score, topic_breakdown, weak_areas, revision_suggestions, full_feedback.
    """
    if Config.ai_enabled():
        qa_pairs = []
        for q in questions:
            given = answers.get(q["id"], "(no answer)")
            if q["type"] == "dsa_code":
                run_info = code_results.get(q["id"], {})
                given = f"[Code submitted — {run_info.get('passed_count', 0)}/{run_info.get('total_count', 0)} test cases passed]\n{given[:300]}"
            qa_pairs.append({
                "id": q["id"],
                "topic": q.get("topic", ""),
                "type": q["type"],
                "question": q.get("prompt", ""),
                "correct_answer": q.get("answer") or q.get("sample_answer", ""),
                "student_answer": given,
                "explanation": q.get("explanation", ""),
            })

        eval_prompt = textwrap.dedent(f"""
            You are CareerPath AI — an expert, supportive CS tutor evaluating a student's mock test.
            Student: {student.get('track')} track, goal: '{student.get('career_goal')}'.

            Here are the Q&A pairs:
            {json.dumps(qa_pairs, indent=2)}

            Evaluate EACH question and return ONLY valid JSON with this schema:
            {{
              "overall_score_percent": <0-100 number>,
              "topic_breakdown": {{"<topic>": <0-100 percent>, ...}},
              "weak_areas": ["<topic if below 70%>"],
              "revision_suggestions": ["<specific actionable revision tip for each weak area>"],
              "question_feedback": [
                {{
                  "id": "<question id>",
                  "earned_percent": <0-100>,
                  "feedback": "<specific 1-2 sentence feedback on what the student got right/wrong>"
                }}
              ],
              "overall_narrative": "<3-5 sentence supportive summary of test performance, what to do next>"
            }}

            Grading guidelines:
            - MCQ: 100 if correct, 0 if wrong. Explain the mistake.
            - Short answer: 100 if covers key concepts, 50 if partially correct, 0 if off-topic.
            - DSA code: use the test-case result provided.
            - Be specific, encouraging, and actionable.
            Return ONLY the JSON object.
        """).strip()

        result = _gemini_json(eval_prompt)
        if isinstance(result, dict) and "overall_score_percent" in result:
            return result

    # Deterministic fallback evaluation
    total_points = 0.0
    topic_points: dict[str, list[float]] = {}
    q_feedback = []

    for q in questions:
        topic = q.get("topic", "General")
        given = answers.get(q["id"], "")
        earned = 0.0
        fb = ""

        if q["type"] == "mcq":
            correct = given == q.get("answer", "")
            earned = 100.0 if correct else 0.0
            fb = "Correct!" if correct else f"Incorrect. The right answer is: {q.get('answer', '')}. {q.get('explanation', '')}"
        elif q["type"] == "short":
            kws = [kw.lower() for kw in q.get("keywords", [])]
            hits = sum(1 for kw in kws if kw in (given or "").lower())
            earned = 100.0 if hits >= 2 else (50.0 if hits == 1 else 0.0)
            fb = q.get("explanation", "Review the core concept for this topic.")
        elif q["type"] == "dsa_code":
            cr = code_results.get(q["id"], {})
            earned = (cr.get("passed_count", 0) / max(1, cr.get("total_count", 1))) * 100
            fb = cr.get("details", "") + " " + q.get("explanation", "")

        total_points += earned
        topic_points.setdefault(topic, []).append(earned)
        q_feedback.append({"id": q["id"], "earned_percent": round(earned), "feedback": fb})

    overall = round(total_points / max(1, len(questions)), 1)
    topic_breakdown = {t: round(sum(v) / len(v)) for t, v in topic_points.items()}
    weak_areas = [t for t, pct in topic_breakdown.items() if pct < 70]
    revision = [f"Revise {a} with focused practice before your next test." for a in weak_areas] or [
        "Great job! Ready to advance to the next milestone."
    ]

    return {
        "overall_score_percent": overall,
        "topic_breakdown": topic_breakdown,
        "weak_areas": weak_areas,
        "revision_suggestions": revision,
        "question_feedback": q_feedback,
        "overall_narrative": (
            f"You scored {overall}% across {len(questions)} questions. "
            + (f"Focus revision on: {', '.join(weak_areas)}." if weak_areas else "Strong performance across all topics!")
        ),
    }


# ---------------------------------------------------------------------------
# DSA Code Runner (sandboxed)
# ---------------------------------------------------------------------------
def _is_safe_python_code(code: str) -> tuple[bool, str]:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, f"Syntax error on line {exc.lineno}: {exc.msg}"
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in BLOCKED_IMPORTS:
                    return False, f"Disallowed import '{alias.name}'."
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] in BLOCKED_IMPORTS:
                return False, f"Disallowed import from '{node.module}'."
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in BLOCKED_CALLS:
                return False, f"Disallowed call '{node.func.id}'."
    return True, ""


def evaluate_dsa_python(code: str, question: dict[str, Any]) -> dict[str, Any]:
    code = (code or "").strip()
    if not code:
        return {"passed": False, "passed_count": 0,
                "total_count": len(question.get("test_cases", [])), "details": "No code submitted."}
    safe, reason = _is_safe_python_code(code)
    if not safe:
        return {"passed": False, "passed_count": 0,
                "total_count": len(question.get("test_cases", [])), "details": reason}

    fn = question["function_name"]
    cases_json = json.dumps(question["test_cases"])
    harness = (
        f"import json\n{code}\n"
        f"cases=json.loads({cases_json!r})\n"
        "passed=0;failures=[]\n"
        "for idx,tc in enumerate(cases,1):\n"
        "  try:\n"
        f"    actual={fn}(*tc['args'])\n"
        "    if actual==tc['expected']:passed+=1\n"
        "    else:failures.append(f'Case {idx}: expected {tc[\"expected\"]}, got {actual}')\n"
        "  except Exception as e:failures.append(f'Case {idx}: {type(e).__name__}: {e}')\n"
        'print(json.dumps({"passed":passed==len(cases),"passed_count":passed,'
        '"total_count":len(cases),"failures":failures}))'
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", harness],
            capture_output=True, text=True, timeout=3,
        )
        if proc.returncode != 0:
            err = (proc.stderr or "Execution failed").strip().splitlines()[-1]
            return {"passed": False, "passed_count": 0,
                    "total_count": len(question["test_cases"]), "details": err}
        result = json.loads(proc.stdout.strip().splitlines()[-1])
        details = "All test cases passed!" if result["passed"] else "; ".join(result["failures"][:2])
        return {"passed": bool(result["passed"]), "passed_count": int(result["passed_count"]),
                "total_count": int(result["total_count"]), "details": details}
    except subprocess.TimeoutExpired:
        return {"passed": False, "passed_count": 0,
                "total_count": len(question["test_cases"]),
                "details": "Execution timed out (3s limit). Check for infinite loops."}
    except Exception as exc:
        return {"passed": False, "passed_count": 0,
                "total_count": len(question.get("test_cases", [])), "details": str(exc)}


# ---------------------------------------------------------------------------
# MOCK TEST CRUD
# ---------------------------------------------------------------------------
def _serialize_mock_test(row: sqlite3.Row, hide_solutions: bool = False) -> dict[str, Any]:
    questions = parse_json_field(row["questions_json"], [])
    if hide_solutions and row["status"] != "completed":
        sanitised = []
        for q in questions:
            item = dict(q)
            item.pop("answer", None)
            item.pop("keywords", None)
            item.pop("explanation", None)
            item.pop("sample_answer", None)
            item.pop("reference_solution", None)
            item.pop("test_cases", None)
            sanitised.append(item)
        questions = sanitised
    return {
        "id": row["id"],
        "student_id": row["student_id"],
        "cadence": row["cadence"],
        "selected_topics": parse_json_field(row["topics_covered_json"], []),
        "questions": questions,
        "answers": parse_json_field(row["answers_json"], {}),
        "score": row["score"],
        "topic_breakdown": parse_json_field(row["topic_breakdown_json"], {}),
        "weak_areas": parse_json_field(row["weak_areas_json"], []),
        "revision_suggestions": parse_json_field(row["revision_suggestions_json"], []),
        "ai_narrative": row.get("ai_narrative") if hasattr(row, "get") else None,
        "question_feedback": parse_json_field(row["question_feedback_json"], []) if "question_feedback_json" in row.keys() else [],
        "status": row["status"],
        "created_at": row["created_at"],
        "completed_at": row["completed_at"],
    }


def get_mock_tests(db_path: str, student_id: int) -> list[dict[str, Any]]:
    with db_session(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM mock_tests WHERE student_id = ? ORDER BY id DESC",
            (student_id,),
        ).fetchall()
    return [_serialize_mock_test(r, hide_solutions=True) for r in rows]


def generate_mock_test(
    db_path: str,
    student: dict[str, Any],
    cadence: str = "weekly",
    selected_topics: list[str] | None = None,
) -> dict[str, Any]:
    """
    Generate a mock test. `selected_topics` = list of task topic strings the user chose.
    If not provided, picks the most recent completed tasks.
    """
    cadence = cadence if cadence in ("weekly", "monthly") else "weekly"

    if not selected_topics:
        topics = get_available_test_topics(db_path, student["id"])
        selected_topics = topics[:4] if cadence == "weekly" else topics[:6]
    if not selected_topics:
        selected_topics = ["Core Concepts", "Problem Solving"]

    questions = _ai_generate_questions(student, selected_topics, cadence)
    now = utc_now()
    with db_session(db_path) as conn:
        cur = conn.execute(
            """INSERT INTO mock_tests
               (student_id, cadence, topics_covered_json, questions_json, status, created_at)
               VALUES (?, ?, ?, ?, 'pending', ?)""",
            (student["id"], cadence, json.dumps(selected_topics), json.dumps(questions), now),
        )
        row = conn.execute("SELECT * FROM mock_tests WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _serialize_mock_test(row, hide_solutions=True)


def submit_mock_test(
    db_path: str,
    student: dict[str, Any],
    test_id: int,
    answers: dict[str, str],
) -> dict[str, Any] | None:
    """Grade mock test: DSA code run → AI holistic evaluation → store + return full feedback."""
    with db_session(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM mock_tests WHERE id = ? AND student_id = ?",
            (test_id, student["id"]),
        ).fetchone()
        if not row:
            return None
        questions = parse_json_field(row["questions_json"], [])

    # 1. Run DSA code questions in sandbox first
    code_results: dict[str, Any] = {}
    for q in questions:
        if q.get("type") == "dsa_code" and q.get("test_cases"):
            user_code = answers.get(q["id"], "")
            code_results[q["id"]] = evaluate_dsa_python(user_code, q)

    # 2. AI holistic evaluation
    eval_result = _ai_evaluate_answers(student, questions, answers, code_results)

    score = float(eval_result.get("overall_score_percent", 0))
    topic_breakdown = eval_result.get("topic_breakdown", {})
    weak_areas = eval_result.get("weak_areas", [])
    revision_suggestions = eval_result.get("revision_suggestions", [])
    narrative = eval_result.get("overall_narrative", "")
    q_feedback = eval_result.get("question_feedback", [])

    now = utc_now()
    with db_session(db_path) as conn:
        # Ensure column exists (safe migration)
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(mock_tests)").fetchall()}
        if "ai_narrative" not in cols:
            conn.execute("ALTER TABLE mock_tests ADD COLUMN ai_narrative TEXT DEFAULT ''")
        if "question_feedback_json" not in cols:
            conn.execute("ALTER TABLE mock_tests ADD COLUMN question_feedback_json TEXT DEFAULT '[]'")

        conn.execute(
            """UPDATE mock_tests
               SET answers_json=?, score=?, topic_breakdown_json=?,
                   weak_areas_json=?, revision_suggestions_json=?,
                   ai_narrative=?, question_feedback_json=?,
                   status='completed', completed_at=?
               WHERE id=? AND student_id=?""",
            (
                json.dumps(answers),
                score,
                json.dumps(topic_breakdown),
                json.dumps(weak_areas),
                json.dumps(revision_suggestions),
                narrative,
                json.dumps(q_feedback),
                now,
                test_id,
                student["id"],
            ),
        )
        updated = conn.execute("SELECT * FROM mock_tests WHERE id = ?", (test_id,)).fetchone()

    # 3. Inject adaptive revision tasks into roadmap for weak areas
    if weak_areas:
        from services.roadmap_service import inject_adaptive_revision_tasks
        inject_adaptive_revision_tasks(db_path, student, weak_areas, plan_period=row["cadence"])

    result = _serialize_mock_test(updated, hide_solutions=False)
    result["question_feedback"] = q_feedback
    result["ai_narrative"] = narrative
    result["code_results"] = code_results
    return result


# Keep this name for test backwards compat
TARGET_SKILLS_BY_TRACK = {
    "school": ["Digital Literacy", "Logical Thinking", "Basic Programming", "Python", "Mathematics Foundations", "Problem Solving"],
    "college": ["Python", "Data Structures & Algorithms", "SQL", "Git", "APIs", "Core CS", "Problem Solving"],
}
