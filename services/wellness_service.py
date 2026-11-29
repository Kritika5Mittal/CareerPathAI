"""Monthly Mind Check: private, non-diagnostic mental wellness check-in & study load balancer."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from db import current_month, db_session, parse_json_field, utc_now


def _serialize_mind_check(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "student_id": row["student_id"],
        "check_month": row["check_month"],
        "stress": row["stress"],
        "motivation": row["motivation"],
        "balance": row["balance"],
        "sleep": row["sleep"],
        "overwhelmed": row["overwhelmed"],
        "confidence": row["confidence"],
        "wellbeing": row["wellbeing"],
        "reflection_summary": row["reflection_summary"],
        "recommendations": parse_json_field(row["recommendations_json"], []),
        "workload_multiplier": row["workload_multiplier"],
        "created_at": row["created_at"],
    }


def get_mind_check_status(db_path: str, student_id: int) -> dict[str, Any]:
    """Return latest check-in, whether current month is completed, and history."""
    month = current_month()
    with db_session(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM mind_checks WHERE student_id = ? ORDER BY id DESC LIMIT 6",
            (student_id,),
        ).fetchall()
    history = [_serialize_mind_check(r) for r in rows]
    latest = history[0] if history else None
    completed_this_month = bool(latest and latest["check_month"] == month)
    return {
        "current_month": month,
        "completed_this_month": completed_this_month,
        "latest": latest,
        "history": history,
        "privacy_notice": (
            "Monthly Mind Check is private, voluntary, and non-diagnostic. "
            "It does not diagnose any medical or mental health condition."
        ),
    }


def submit_mind_check(db_path: str, student: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Store a monthly mental wellness reflection and adapt study workload sustainably."""
    def clamp(key: str, default: int = 3) -> int:
        val = int(payload.get(key, default))
        return max(1, min(5, val))

    stress = clamp("stress")              # 1 low, 5 high
    motivation = clamp("motivation")      # 1 low, 5 high
    balance = clamp("balance")            # 1 poor, 5 great
    sleep = clamp("sleep")                # 1 poor, 5 great
    overwhelmed = clamp("overwhelmed")    # 1 never, 5 very often
    confidence = clamp("confidence")      # 1 low, 5 high
    wellbeing = clamp("wellbeing")        # 1 low, 5 high

    strain_score = stress + overwhelmed + (6 - sleep) + (6 - balance)
    if strain_score >= 15 or stress >= 4 or overwhelmed >= 4:
        workload_multiplier = 0.7
        summary = (
            "You seem to be carrying noticeable academic or career pressure right now. "
            "We have lightened your recommended study load to 70% so you can breathe and pace yourself."
        )
    elif strain_score >= 11 or motivation <= 2 or sleep <= 2:
        workload_multiplier = 0.85
        summary = (
            "Your routine shows moderate strain or tiredness. "
            "We scaled your weekly goal target to 85% and recommend focusing on one priority at a time."
        )
    else:
        workload_multiplier = 1.0
        summary = (
            "Your study-life balance looks steady this month! "
            "Keep protecting your rest and celebrating small consistent milestones."
        )

    recommendations = [
        "Schedule guilt-free screen-off breaks after every 45–50 minutes of focused study.",
        "Keep a consistent wind-down sleep routine before trying to add extra coding hours.",
    ]
    if stress >= 4 or overwhelmed >= 4 or wellbeing <= 2:
        if student.get("track") == "school":
            recommendations.append(
                "Consider sharing how you feel with a parent, guardian, school teacher, or counselor—you do not have to figure everything out alone."
            )
        else:
            recommendations.append(
                "Consider talking with a trusted friend, mentor, campus counselor, or qualified professional if stress stays heavy."
            )
    else:
        recommendations.append("Keep study goals realistic—steady weekly progress beats cramming.")

    if student.get("track") == "school":
        recommendations.append("Privacy safeguard: Responses stay private and age-appropriate; guardian check-ins are encouraged when pressure rises.")

    month = current_month()
    now = utc_now()
    with db_session(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO mind_checks (
                student_id, check_month, stress, motivation, balance, sleep,
                overwhelmed, confidence, wellbeing, reflection_summary,
                recommendations_json, workload_multiplier, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                student["id"],
                month,
                stress,
                motivation,
                balance,
                sleep,
                overwhelmed,
                confidence,
                wellbeing,
                summary,
                json.dumps(recommendations),
                workload_multiplier,
                now,
            ),
        )
        conn.execute(
            "UPDATE students SET workload_multiplier = ?, updated_at = ? WHERE id = ?",
            (workload_multiplier, now, student["id"]),
        )
        row = conn.execute("SELECT * FROM mind_checks WHERE id = ?", (cur.lastrowid,)).fetchone()

    result = _serialize_mind_check(row)
    result["privacy_notice"] = (
        "Supportive, private, and non-diagnostic: this reflection helps pace your learning and does not diagnose mental health conditions."
    )
    return result
