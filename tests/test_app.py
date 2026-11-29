"""End-to-end automated tests for the CareerPath AI MVP.

All APIs now require an authenticated session (signup → session cookie).
Tests use the Flask test client which preserves cookies across calls.
"""

from __future__ import annotations

import os
import tempfile
import unittest

from app import create_app

# ---------------------------------------------------------------------------
# Shared signup payloads
# ---------------------------------------------------------------------------
SCHOOL_SIGNUP = {
    "email": "school@test.ai",
    "password": "TestPass123!",
    "name": "Riya Patel",
    "track": "school",
    "school_class": "Class 8",
    "institution": "Greenwood High",
    "subjects_or_focus": "Math, Science",
    "interests": ["Robotics", "AI"],
    "current_skills": ["Digital Literacy", "Logical Thinking"],
    "career_goal": "Undecided",
    "study_hours_per_week": 6,
    "learning_pace": "gentle",
    "resource_preference": "free",
}

COLLEGE_SIGNUP = {
    "email": "college@test.ai",
    "password": "TestPass123!",
    "name": "Karan Mehta",
    "track": "college",
    "college_degree": "BTech",
    "college_year": "3rd Year",
    "college_semester": "Sem 5",
    "institution": "Tech University",
    "board_or_specialization": "CSE",
    "current_skills": ["Python", "SQL", "Git", "DSA"],
    "career_goal": "AI/ML Engineer",
    "study_hours_per_week": 12,
    "learning_pace": "intensive",
    "resource_preference": "mixed",
}


class AuthTests(unittest.TestCase):
    """Sign up, sign in, sign out, and /auth/me endpoint."""

    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        app = create_app(db_path=self.db_path)
        app.config["TESTING"] = True
        self.client = app.test_client()

    def tearDown(self) -> None:
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_index_loads(self) -> None:
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"CareerPath AI", res.data)

    def test_signup_then_me(self) -> None:
        res = self.client.post("/api/auth/signup", json=SCHOOL_SIGNUP)
        self.assertEqual(res.status_code, 201, res.get_json())
        data = res.get_json()
        self.assertIn("student", data)
        self.assertEqual(data["student"]["name"], "Riya Patel")
        self.assertEqual(data["student"]["track"], "school")

        me = self.client.get("/api/auth/me").get_json()
        self.assertTrue(me["authenticated"])
        self.assertEqual(me["student"]["name"], "Riya Patel")

    def test_signout_then_401(self) -> None:
        self.client.post("/api/auth/signup", json=SCHOOL_SIGNUP)
        self.client.post("/api/auth/signout")
        me = self.client.get("/api/auth/me").get_json()
        self.assertFalse(me["authenticated"])
        # Protected endpoint should return 401
        res = self.client.get("/api/roadmap")
        self.assertEqual(res.status_code, 401)

    def test_signin_wrong_password(self) -> None:
        self.client.post("/api/auth/signup", json=SCHOOL_SIGNUP)
        self.client.post("/api/auth/signout")
        res = self.client.post("/api/auth/signin", json={"email": SCHOOL_SIGNUP["email"], "password": "WrongPass!"})
        self.assertEqual(res.status_code, 401)

    def test_signin_correct(self) -> None:
        self.client.post("/api/auth/signup", json=SCHOOL_SIGNUP)
        self.client.post("/api/auth/signout")
        res = self.client.post("/api/auth/signin", json={"email": SCHOOL_SIGNUP["email"], "password": SCHOOL_SIGNUP["password"]})
        self.assertEqual(res.status_code, 200, res.get_json())
        self.assertIn("student", res.get_json())

    def test_duplicate_signup_rejected(self) -> None:
        self.client.post("/api/auth/signup", json=SCHOOL_SIGNUP)
        self.client.post("/api/auth/signout")
        res = self.client.post("/api/auth/signup", json=SCHOOL_SIGNUP)
        self.assertEqual(res.status_code, 409)

    def test_opt_in_demo_school(self) -> None:
        res = self.client.post("/api/auth/demo", json={"track": "school"})
        self.assertIn(res.status_code, (200, 201))
        me = self.client.get("/api/auth/me").get_json()
        self.assertTrue(me["authenticated"])
        self.assertEqual(me["student"]["track"], "school")


class ConditionalFieldTests(unittest.TestCase):
    """School gets Class; College gets Degree+Year+Semester — strict enforcement."""

    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        app = create_app(db_path=self.db_path)
        app.config["TESTING"] = True
        self.client = app.test_client()

    def tearDown(self) -> None:
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_school_missing_class_rejected(self) -> None:
        payload = dict(SCHOOL_SIGNUP)
        del payload["school_class"]
        payload["email"] = "s1@test.ai"
        res = self.client.post("/api/auth/signup", json=payload)
        self.assertEqual(res.status_code, 400)
        self.assertIn("Class", res.get_json().get("error", ""))

    def test_school_track_stores_class(self) -> None:
        self.client.post("/api/auth/signup", json=SCHOOL_SIGNUP)
        me = self.client.get("/api/auth/me").get_json()
        self.assertEqual(me["student"]["school_class"], "Class 8")
        # college fields must be absent / empty
        self.assertFalse(me["student"].get("college_degree"))

    def test_college_missing_degree_rejected(self) -> None:
        payload = dict(COLLEGE_SIGNUP)
        del payload["college_degree"]
        payload["email"] = "c1@test.ai"
        res = self.client.post("/api/auth/signup", json=payload)
        self.assertEqual(res.status_code, 400)
        self.assertIn("Degree", res.get_json().get("error", ""))

    def test_college_missing_year_rejected(self) -> None:
        payload = dict(COLLEGE_SIGNUP)
        del payload["college_year"]
        payload["email"] = "c2@test.ai"
        res = self.client.post("/api/auth/signup", json=payload)
        self.assertEqual(res.status_code, 400)

    def test_college_track_stores_degree_year_semester(self) -> None:
        self.client.post("/api/auth/signup", json=COLLEGE_SIGNUP)
        me = self.client.get("/api/auth/me").get_json()
        s = me["student"]
        self.assertEqual(s["college_degree"], "BTech")
        self.assertEqual(s["college_year"], "3rd Year")
        self.assertEqual(s["college_semester"], "Sem 5")
        self.assertFalse(s.get("school_class"))


class RoadmapTests(unittest.TestCase):
    """Roadmap generation, manual task addition, and revision task injection."""

    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        app = create_app(db_path=self.db_path)
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.client.post("/api/auth/signup", json=COLLEGE_SIGNUP)

    def tearDown(self) -> None:
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_roadmap_generates(self) -> None:
        res = self.client.post("/api/roadmap/generate", json={"plan_period": "weekly"})
        self.assertIn(res.status_code, (200, 201))
        tasks = self.client.get("/api/roadmap?period=weekly").get_json()["tasks"]
        self.assertGreater(len(tasks), 0)

    def test_manual_task_addition(self) -> None:
        res = self.client.post("/api/roadmap/tasks", json={
            "plan_period": "weekly",
            "topic": "Quick Sort Practice",
            "estimated_minutes": 45,
            "objective": "Implement quick sort from scratch",
        })
        self.assertIn(res.status_code, (200, 201))
        tasks = self.client.get("/api/roadmap?period=weekly").get_json()["tasks"]
        topics = [t["topic"] for t in tasks]
        self.assertIn("Quick Sort Practice", topics)

    def test_task_status_update(self) -> None:
        self.client.post("/api/roadmap/generate", json={"plan_period": "weekly"})
        tasks = self.client.get("/api/roadmap?period=weekly").get_json()["tasks"]
        if tasks:
            tid = tasks[0]["id"]
            patch = self.client.patch(f"/api/roadmap/tasks/{tid}", json={"status": "completed"})
            self.assertEqual(patch.status_code, 200)

    def test_delete_task(self) -> None:
        self.client.post("/api/roadmap/tasks", json={
            "plan_period": "weekly",
            "topic": "DeleteMeTask",
            "estimated_minutes": 30,
        })
        tasks = self.client.get("/api/roadmap?period=weekly").get_json()["tasks"]
        to_del = next((t for t in tasks if t["topic"] == "DeleteMeTask"), None)
        if to_del:
            del_res = self.client.delete(f"/api/roadmap/tasks/{to_del['id']}")
            self.assertEqual(del_res.status_code, 200)
            tasks_after = self.client.get("/api/roadmap?period=weekly").get_json()["tasks"]
            self.assertNotIn("DeleteMeTask", [t["topic"] for t in tasks_after])


class SkillAssessmentTests(unittest.TestCase):
    """Skill gap assessment — questions should reference student's declared skills."""

    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        app = create_app(db_path=self.db_path)
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.client.post("/api/auth/signup", json=COLLEGE_SIGNUP)

    def tearDown(self) -> None:
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_start_assessment_returns_questions(self) -> None:
        res = self.client.post("/api/assessment/start")
        self.assertEqual(res.status_code, 200, res.get_json())
        data = res.get_json()
        self.assertIn("questions", data)
        self.assertGreater(len(data["questions"]), 0)

    def test_assessment_questions_contain_declared_skills(self) -> None:
        res = self.client.post("/api/assessment/start")
        questions = res.get_json()["questions"]
        # At least one question topic should relate to our declared skills
        declared = [s.lower() for s in COLLEGE_SIGNUP["current_skills"]]
        topics_lower = " ".join(q.get("topic", "").lower() for q in questions)
        matched = any(skill in topics_lower for skill in declared)
        self.assertTrue(matched, f"No declared skill found in topics: {topics_lower}")

    def test_submit_assessment_returns_gaps(self) -> None:
        start = self.client.post("/api/assessment/start").get_json()
        questions = start["questions"]
        answers = {q["id"]: (q.get("options") or ["A"])[0] for q in questions}
        res = self.client.post("/api/assessment/submit", json={"answers": answers})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("score", data)
        self.assertIn("gaps", data)


class MockTestTests(unittest.TestCase):
    """Mock test generation (AI + fallback), topic selection, and feedback structure."""

    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        app = create_app(db_path=self.db_path)
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.client.post("/api/auth/signup", json=COLLEGE_SIGNUP)
        # Generate roadmap and mark tasks as completed so topics exist
        self.client.post("/api/roadmap/generate", json={"plan_period": "weekly"})
        tasks = self.client.get("/api/roadmap?period=weekly").get_json()["tasks"]
        for t in tasks[:3]:
            self.client.patch(f"/api/roadmap/tasks/{t['id']}", json={"status": "completed"})

    def tearDown(self) -> None:
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_get_topics_returns_list(self) -> None:
        res = self.client.get("/api/tests/topics")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("topics", data)
        self.assertIsInstance(data["topics"], list)

    def test_generate_weekly_test(self) -> None:
        res = self.client.post("/api/tests/generate", json={"cadence": "weekly"})
        self.assertIn(res.status_code, (200, 201))
        t = res.get_json()["test"]
        self.assertEqual(t["cadence"], "weekly")
        self.assertIn("questions", t)
        self.assertGreater(len(t["questions"]), 0)

    def test_generate_with_selected_topics(self) -> None:
        topics_res = self.client.get("/api/tests/topics").get_json()["topics"]
        selected = topics_res[:2] if topics_res else ["Python", "DSA"]
        res = self.client.post("/api/tests/generate", json={"cadence": "weekly", "selected_topics": selected})
        self.assertIn(res.status_code, (200, 201))
        t = res.get_json()["test"]
        self.assertIn("questions", t)

    def test_submit_test_returns_score_and_feedback(self) -> None:
        gen = self.client.post("/api/tests/generate", json={"cadence": "weekly"}).get_json()
        test = gen["test"]
        answers = {}
        for q in test["questions"]:
            if q["type"] == "mcq":
                answers[q["id"]] = (q.get("options") or ["A"])[0]
            else:
                answers[q["id"]] = "This is my answer to the question."
        res = self.client.post(f"/api/tests/{test['id']}/submit", json={"answers": answers})
        self.assertEqual(res.status_code, 200)
        t = res.get_json()["test"]
        self.assertIn("score", t)
        self.assertIn("weak_areas", t)
        # AI narrative key should exist (may be empty string without API key)
        self.assertIn("ai_narrative", t)

    def test_list_tests(self) -> None:
        self.client.post("/api/tests/generate", json={"cadence": "weekly"})
        res = self.client.get("/api/tests")
        self.assertEqual(res.status_code, 200)
        self.assertIn("tests", res.get_json())


class OpportunityTests(unittest.TestCase):
    """Opportunities and eligibility notifications."""

    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        app = create_app(db_path=self.db_path)
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.client.post("/api/auth/signup", json=COLLEGE_SIGNUP)

    def tearDown(self) -> None:
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_opportunities_loads(self) -> None:
        res = self.client.get("/api/opportunities")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("opportunities", data)
        self.assertIsInstance(data["opportunities"], list)

    def test_opportunity_filter(self) -> None:
        res = self.client.get("/api/opportunities?type=internship")
        self.assertEqual(res.status_code, 200)

    def test_notifications(self) -> None:
        res = self.client.get("/api/opportunities/notifications")
        self.assertEqual(res.status_code, 200)


class MindCheckTests(unittest.TestCase):
    """Monthly mind check — high stress adjusts workload multiplier."""

    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        app = create_app(db_path=self.db_path)
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.client.post("/api/auth/signup", json=SCHOOL_SIGNUP)

    def tearDown(self) -> None:
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_mind_check_status(self) -> None:
        res = self.client.get("/api/mind-check")
        self.assertEqual(res.status_code, 200)
        self.assertIn("completed_this_month", res.get_json())

    def test_submit_high_stress_check(self) -> None:
        res = self.client.post("/api/mind-check", json={
            "stress": 5, "motivation": 2, "balance": 2,
            "sleep": 2, "overwhelmed": 4, "confidence": 2, "wellbeing": 2,
        })
        self.assertIn(res.status_code, (200, 201))
        entry = res.get_json()["entry"]
        self.assertLessEqual(entry["workload_multiplier"], 0.8)
        self.assertIn("non-diagnostic", entry["privacy_notice"].lower())

    def test_submit_low_stress_check(self) -> None:
        res = self.client.post("/api/mind-check", json={
            "stress": 1, "motivation": 5, "balance": 5,
            "sleep": 5, "overwhelmed": 1, "confidence": 5, "wellbeing": 5,
        })
        self.assertIn(res.status_code, (200, 201))
        entry = res.get_json()["entry"]
        self.assertGreaterEqual(entry["workload_multiplier"], 1.0)


class CareerExplorationTests(unittest.TestCase):
    """Career exploration and AI recommendations."""

    def setUp(self) -> None:
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        app = create_app(db_path=self.db_path)
        app.config["TESTING"] = True
        self.client = app.test_client()
        self.client.post("/api/auth/signup", json=SCHOOL_SIGNUP)

    def tearDown(self) -> None:
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_career_explore_undecided(self) -> None:
        res = self.client.post("/api/careers/explore")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data.get("is_undecided"))
        self.assertGreaterEqual(len(data.get("recommendations", [])), 3)

    def test_career_explore_college_specific_goal(self) -> None:
        # Sign out school, sign up college
        self.client.post("/api/auth/signout")
        self.client.post("/api/auth/signup", json={**COLLEGE_SIGNUP, "email": "college2@test.ai"})
        res = self.client.post("/api/careers/explore")
        self.assertEqual(res.status_code, 200)
        recs = res.get_json().get("recommendations", [])
        self.assertGreater(len(recs), 0)


if __name__ == "__main__":
    unittest.main()
