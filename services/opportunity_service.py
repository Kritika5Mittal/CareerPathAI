"""Opportunity matching, readiness analysis, and eligibility notifications."""

from __future__ import annotations

import json
from typing import Any

from db import db_session, parse_json_field


def _student_level_rank(student: dict[str, Any]) -> int:
    """Approximate student academic progression for coarse eligibility checks."""
    text = (student.get("academic_level") or "").lower()
    if student.get("track") == "school":
        for num in range(12, 5, -1):
            if str(num) in text:
                return num
        return 8
    if any(k in text for k in ("4th", "final", "mca", "sem 7", "sem 8")):
        return 16
    if any(k in text for k in ("3rd", "sem 5", "sem 6")):
        return 15
    if any(k in text for k in ("2nd", "sem 3", "sem 4")):
        return 14
    return 13


def _min_level_rank(min_level: str, opp_track: str) -> int:
    text = (min_level or "").lower()
    if opp_track == "school" or "class" in text:
        for num in range(12, 5, -1):
            if str(num) in text:
                return num
        return 6
    if "2nd" in text:
        return 14
    if "3rd" in text:
        return 15
    return 13


def analyze_opportunities(
    db_path: str,
    student: dict[str, Any],
    opp_type: str | None = None,
) -> list[dict[str, Any]]:
    """Evaluate all relevant opportunities with readiness analysis and verification flags."""
    track = student.get("track", "college")
    student_skills = {s.lower() for s in student.get("current_skills", [])}
    student_rank = _student_level_rank(student)

    with db_session(db_path) as conn:
        completed_tasks = conn.execute(
            "SELECT COUNT(*) FROM roadmap_tasks WHERE student_id = ? AND status = 'completed'",
            (student["id"],),
        ).fetchone()[0]
        completed_projects = conn.execute(
            "SELECT COUNT(*) FROM projects WHERE student_id = ? AND status = 'completed'",
            (student["id"],),
        ).fetchone()[0]

        query = "SELECT * FROM opportunities WHERE track IN (?, 'both')"
        params: list[Any] = [track]
        if opp_type and opp_type != "all":
            query += " AND opp_type = ?"
            params.append(opp_type)
        rows = conn.execute(query, params).fetchall()

    results: list[dict[str, Any]] = []
    for row in rows:
        req_skills = parse_json_field(row["required_skills_json"], [])
        matched = [s for s in req_skills if s.lower() in student_skills]
        missing = [s for s in req_skills if s.lower() not in student_skills]

        skill_ratio = (len(matched) / max(1, len(req_skills))) * 65.0
        progress_bonus = min(20.0, completed_tasks * 5.0 + completed_projects * 10.0)
        level_ok = student_rank >= _min_level_rank(row["min_level"], row["track"])
        level_bonus = 15.0 if level_ok else 0.0

        readiness = int(min(98, round(skill_ratio + progress_bonus + level_bonus)))
        if readiness >= 75 and level_ok:
            tier = "High Match"
        elif readiness >= 50 and level_ok:
            tier = "Eligible — Build Gaps"
        else:
            tier = "Early Preparation"

        eligible_notification = level_ok and readiness >= 50
        why_match = (
            f"Matches {len(matched)}/{len(req_skills)} required skills "
            f"({', '.join(matched) if matched else 'early track interest'}) "
            f"with {completed_projects} completed project(s) and {completed_tasks} completed task(s)."
        )
        if not level_ok:
            why_match += f" Target level starts around {row['min_level']}."

        results.append(
            {
                "id": row["id"],
                "title": row["title"],
                "organization": row["organization"],
                "opp_type": row["opp_type"],
                "track": row["track"],
                "eligibility_summary": row["eligibility_summary"],
                "min_level": row["min_level"],
                "required_skills": req_skills,
                "matched_skills": matched,
                "missing_skills": missing,
                "deadline": row["deadline"],
                "deadline_verified": bool(row["deadline_verified"]),
                "verification_label": "Verified Portal" if row["deadline_verified"] else "Unverified / Sample Cycle — Check Official Link",
                "location_or_remote": row["location_or_remote"],
                "official_url": row["official_url"],
                "description": row["description"],
                "readiness_percent": readiness,
                "readiness_tier": tier,
                "level_eligible": level_ok,
                "eligible_notification": eligible_notification,
                "why_match": why_match,
                "advisory_note": "Readiness supports preparation and decision-making; it does not guarantee selection.",
            }
        )

    results.sort(key=lambda item: (item["eligible_notification"], item["readiness_percent"]), reverse=True)
    return results


def get_eligibility_notifications(db_path: str, student: dict[str, Any]) -> list[dict[str, Any]]:
    """Return actionable notifications for internships, hackathons, and contests the student qualifies for."""
    all_opps = analyze_opportunities(db_path, student)
    eligible = [opp for opp in all_opps if opp["eligible_notification"]]
    return [
        {
            "opportunity_id": opp["id"],
            "title": opp["title"],
            "opp_type": opp["opp_type"],
            "organization": opp["organization"],
            "readiness_percent": opp["readiness_percent"],
            "deadline_verified": opp["deadline_verified"],
            "message": (
                f"You're eligible for {opp['title']} ({opp['opp_type']}) — "
                f"{opp['readiness_percent']}% skill readiness."
            ),
            "official_url": opp["official_url"],
        }
        for opp in eligible[:5]
    ]
