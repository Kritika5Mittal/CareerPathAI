/* CareerPath AI Frontend Controller */

const state = {
  user: null,
  student: null,
  activeView: "dashboard",
  activePeriod: "weekly",
  charts: { skills: null, plans: null, assessments: null },
  testsById: {},
  selectedInterests: new Set(),
  selectedSkills: new Set(),
};

const INTEREST_OPTIONS = {
  school: ["Artificial Intelligence", "Coding & Apps", "Cybersecurity", "Robotics", "Game Design", "Data & Math"],
  college: ["Software Development", "Artificial Intelligence & ML", "Full-Stack Web", "Data Science", "Cybersecurity", "Cloud & DevOps"],
};

const SKILL_OPTIONS = {
  school: ["Complete Beginner", "Digital Literacy", "Logical Thinking", "Scratch", "Python", "HTML/CSS", "Robotics Basics"],
  college: ["Complete Beginner", "Python", "JavaScript", "HTML/CSS", "SQL", "Git", "Data Structures & Algorithms", "Machine Learning"],
};

const VIEW_TITLES = {
  dashboard: "Student Dashboard",
  profile: "My Student Profile",
  careers: "AI Career Explorer",
  skills: "Skill Gap Analyzer",
  roadmap: "Weekly & Monthly Roadmap",
  projects: "Projects Lab",
  tests: "Mock Tests & DSA Prep",
  opportunities: "Opportunities for You",
  mindcheck: "Monthly Mind Check",
  assistant: "AI Career Assistant",
};

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401) {
      showAuthPortal();
    }
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function showToast(msg, isError = false) {
  const el = document.getElementById("toastBanner");
  el.textContent = msg;
  el.classList.toggle("toast-error", isError);
  el.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.add("hidden"), 3400);
}

function showAuthError(msg) {
  const box = document.getElementById("authErrorBox");
  if (!msg) {
    box.classList.add("hidden");
    box.textContent = "";
    return;
  }
  box.textContent = msg;
  box.classList.remove("hidden");
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatSafeMarkdown(text) {
  return escapeHtml(text)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\n/g, "<br>");
}

function showAuthPortal() {
  state.user = null;
  state.student = null;
  document.getElementById("authPortal").classList.remove("hidden");
  document.getElementById("appShell").classList.add("hidden");
}

function showAppShell(user, student, aiEnabled) {
  state.user = user;
  state.student = student;
  document.getElementById("authPortal").classList.add("hidden");
  document.getElementById("appShell").classList.remove("hidden");
  document.getElementById("accountUserPill").textContent = `${student.name} (${user.email})`;
  document.getElementById("aiModeBadge").textContent = aiEnabled ? "Gemini API Connected" : "Local Intelligent Engine";
  switchView("dashboard");
}

function renderSelectableChips(track) {
  const effectiveTrack = track || "college";
  const interestEl = document.getElementById("suInterestChips");
  const skillEl = document.getElementById("suSkillChips");

  interestEl.innerHTML = INTEREST_OPTIONS[effectiveTrack]
    .map(
      (item) =>
        `<button type="button" class="select-chip ${state.selectedInterests.has(item) ? "selected" : ""}" data-chip-group="interest" data-chip-val="${escapeHtml(item)}">${escapeHtml(item)}</button>`
    )
    .join("");

  skillEl.innerHTML = SKILL_OPTIONS[effectiveTrack]
    .map(
      (item) =>
        `<button type="button" class="select-chip ${state.selectedSkills.has(item) ? "selected" : ""}" data-chip-group="skill" data-chip-val="${escapeHtml(item)}">${escapeHtml(item)}</button>`
    )
    .join("");
}

function toggleSignUpTrackFields(track) {
  const isSchool = track === "school";
  const isCollege = track === "college";
  document.getElementById("suTrackPrompt").classList.toggle("hidden", isSchool || isCollege);
  document.getElementById("suSchoolBlock").classList.toggle("hidden", !isSchool);
  document.getElementById("suCollegeBlock").classList.toggle("hidden", !isCollege);

  document.getElementById("suSchoolClass").required = isSchool;
  document.getElementById("suCollegeDegree").required = isCollege;
  document.getElementById("suCollegeYear").required = isCollege;

  if (isSchool || isCollege) {
    renderSelectableChips(track);
  }
}

function toggleProfileTrackFields(track) {
  const isSchool = track === "school";
  document.getElementById("pfSchoolBlock").classList.toggle("hidden", !isSchool);
  document.getElementById("pfCollegeBlock").classList.toggle("hidden", isSchool);
  document.getElementById("pfSchoolClass").required = isSchool;
  document.getElementById("pfCollegeDegree").required = !isSchool;
  document.getElementById("pfCollegeYear").required = !isSchool;
}

function switchView(viewName) {
  state.activeView = viewName;
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
  document.getElementById(`view-${viewName}`).classList.add("active");
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
  document.getElementById("viewTitle").textContent = VIEW_TITLES[viewName] || "CareerPath AI";
  document.getElementById("sidebar").classList.remove("open");

  if (viewName === "dashboard") loadDashboard().catch((e) => showToast(e.message, true));
  if (viewName === "profile") populateProfileForm();
  if (viewName === "careers") loadCareers().catch((e) => showToast(e.message, true));
  if (viewName === "roadmap") loadRoadmap().catch((e) => showToast(e.message, true));
  if (viewName === "projects") loadProjects().catch((e) => showToast(e.message, true));
  if (viewName === "tests") loadTests().catch((e) => showToast(e.message, true));
  if (viewName === "opportunities") loadOpportunities().catch((e) => showToast(e.message, true));
  if (viewName === "mindcheck") loadMindCheck().catch((e) => showToast(e.message, true));
  if (viewName === "assistant") loadChat().catch((e) => showToast(e.message, true));
}

async function loadDashboard() {
  const data = await api("/api/dashboard");
  state.student = data.student;

  const s = data.student;
  document.getElementById("activeTrackLabel").textContent = `${s.track.toUpperCase()} STUDENT • ${s.academic_level}`;
  document.getElementById("dashGoalBadge").textContent = `Goal: ${s.career_goal}`;
  document.getElementById("dashLoadBadge").textContent = `Study Load: ${Math.round((s.workload_multiplier || 1) * 100)}% (${s.study_hours_per_week}h/wk)`;
  document.getElementById("dashNextAction").textContent = data.next_action;

  document.getElementById("kpiReadiness").textContent = `${data.career_readiness}%`;
  document.getElementById("kpiSkills").textContent = `${data.skills_completed.length} / ${data.skills_completed.length + data.skills_remaining.length}`;
  document.getElementById("kpiSkillsRemaining").textContent = `${data.skills_remaining.length} skills remaining`;
  document.getElementById("kpiProjects").textContent = `${data.projects_completed_count} / ${data.projects_total_count}`;
  document.getElementById("kpiMindCheck").textContent = data.mind_check.completed_this_month ? "Checked In" : "Due This Month";
  document.getElementById("kpiTestAvg").textContent = `Assessment Avg: ${data.avg_test_score}%`;
  document.getElementById("notifCount").textContent = data.notifications.length;

  renderCharts(data.charts);

  const upcomingEl = document.getElementById("dashUpcomingTasks");
  upcomingEl.innerHTML = data.upcoming_tasks.length
    ? data.upcoming_tasks
        .map(
          (t) => `
          <div class="item-card">
            <div class="item-top">
              <strong>${escapeHtml(t.topic)}</strong>
              <span class="badge ${t.source === "manual" ? "badge-warn" : "badge-primary"}">${t.source.toUpperCase()} • ${t.plan_period}</span>
            </div>
            <p class="muted">${escapeHtml(t.objective)} (${t.estimated_minutes} mins)</p>
          </div>`
        )
        .join("")
    : `<p class="muted">All tasks completed! Generate a new weekly plan or take a Mock Test.</p>`;

  const notifEl = document.getElementById("dashNotifications");
  notifEl.innerHTML = data.notifications.length
    ? data.notifications
        .map(
          (n) => `
          <div class="item-card">
            <div class="item-top">
              <strong>${escapeHtml(n.title)}</strong>
              <span class="badge badge-success">${n.readiness_percent}% Match</span>
            </div>
            <p class="muted">${escapeHtml(n.message)}</p>
          </div>`
        )
        .join("")
    : `<p class="muted">Complete more roadmap skills to unlock eligible internship and hackathon alerts.</p>`;
}

function renderCharts(charts) {
  if (typeof Chart === "undefined") return;
  Object.values(state.charts).forEach((c) => c && c.destroy());

  state.charts.skills = new Chart(document.getElementById("skillsChart"), {
    type: "doughnut",
    data: {
      labels: ["Completed Skills", "Remaining Skills"],
      datasets: [{ data: [charts.skills.completed, Math.max(0, charts.skills.remaining)], backgroundColor: ["#16a34a", "#cbd5e1"] }],
    },
    options: { plugins: { legend: { position: "bottom" } } },
  });

  state.charts.plans = new Chart(document.getElementById("plansChart"), {
    type: "bar",
    data: {
      labels: ["Weekly Plan", "Monthly Plan"],
      datasets: [
        { label: "Completed", data: [charts.plans.weekly_done, charts.plans.monthly_done], backgroundColor: "#2563eb" },
        { label: "Pending", data: [charts.plans.weekly_pending, charts.plans.monthly_pending], backgroundColor: "#e2e8f0" },
      ],
    },
    options: { scales: { x: { stacked: true }, y: { stacked: true, beginAtZero: true } } },
  });

  const labels = charts.assessments.length ? charts.assessments.map((a) => a.label) : ["Baseline"];
  const values = charts.assessments.length ? charts.assessments.map((a) => a.score) : [0];
  state.charts.assessments = new Chart(document.getElementById("assessmentsChart"), {
    type: "line",
    data: {
      labels,
      datasets: [{ label: "Score %", data: values, borderColor: "#0d9488", tension: 0.3, fill: false }],
    },
    options: { scales: { y: { min: 0, max: 100 } } },
  });
}

function populateProfileForm() {
  const s = state.student;
  if (!s) return;
  document.getElementById("pfName").value = s.name || "";
  document.getElementById("pfTrack").value = s.track || "college";
  toggleProfileTrackFields(s.track);

  document.getElementById("pfSchoolClass").value = s.school_class || "";
  document.getElementById("pfSchoolBoard").value = s.track === "school" ? (s.board_or_specialization || "") : "";
  document.getElementById("pfSchoolName").value = s.track === "school" ? (s.institution || "") : "";
  document.getElementById("pfSchoolSubjects").value = s.track === "school" ? (s.subjects_or_focus || "") : "";

  document.getElementById("pfCollegeDegree").value = s.college_degree || "";
  document.getElementById("pfCollegeYear").value = s.college_year || "";
  document.getElementById("pfCollegeSem").value = s.college_semester || "";
  document.getElementById("pfCollegeSpec").value = s.track === "college" ? (s.board_or_specialization || "") : "";
  document.getElementById("pfCollegeName").value = s.track === "college" ? (s.institution || "") : "";
  document.getElementById("pfCollegeFocus").value = s.track === "college" ? (s.subjects_or_focus || "") : "";

  document.getElementById("pfCareerGoal").value = s.career_goal || "";
  document.getElementById("pfStrengths").value = s.strengths || "";
  document.getElementById("pfInterests").value = (s.interests || []).join(", ");
  document.getElementById("pfSkills").value = (s.current_skills || []).join(", ");
  document.getElementById("pfProjects").value = s.previous_projects || "";
  document.getElementById("pfHours").value = s.study_hours_per_week || 8;
  document.getElementById("pfPace").value = s.learning_pace || "balanced";
  document.getElementById("pfMode").value = s.learning_mode || "mixed";
  document.getElementById("pfResourcePref").value = s.resource_preference || "free";
}

async function loadCareers() {
  const data = await api("/api/careers/explore", { method: "POST" });
  document.getElementById("careerGuidanceNote").textContent = data.guidance_note;
  const container = document.getElementById("careerCards");
  container.innerHTML = data.recommendations
    .map(
      (c) => `
      <div class="item-card">
        <div class="item-top">
          <strong>${escapeHtml(c.title)}</strong>
          <span class="badge badge-accent">${c.match_score}% Fit</span>
        </div>
        <p class="muted">${escapeHtml(c.tagline)}</p>
        <p>${escapeHtml(c.why_suitable)}</p>
        <div class="pill-row">
          ${c.matched_skills.map((s) => `<span class="badge badge-success">Have: ${escapeHtml(s)}</span>`).join("")}
          ${c.missing_skills.map((s) => `<span class="badge badge-warn">Need: ${escapeHtml(s)}</span>`).join("")}
        </div>
        <p class="muted"><strong>Try first:</strong> ${escapeHtml(c.intro_activity)}</p>
        <button class="btn btn-primary btn-sm select-career-btn" data-goal="${escapeHtml(c.title)}">Select This Career Goal</button>
      </div>`
    )
    .join("");

  container.querySelectorAll(".select-career-btn").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const goal = btn.dataset.goal;
      await api("/api/careers/select", { method: "POST", body: JSON.stringify({ career_goal: goal }) });
      showToast(`Career goal set to ${goal}. Roadmap adapted!`);
      loadDashboard();
      loadCareers();
    })
  );

  const rows = data.recommendations
    .map(
      (c) => `
      <tr>
        <td><strong>${escapeHtml(c.title)}</strong></td>
        <td>${c.match_score}%</td>
        <td>${escapeHtml(c.comparison.coding_intensity || "-")}</td>
        <td>${escapeHtml(c.comparison.math_level || "-")}</td>
        <td>${escapeHtml(c.required_skills.slice(0, 4).join(", "))}</td>
      </tr>`
    )
    .join("");
  document.getElementById("careerCompareTable").innerHTML = `
    <thead><tr><th>Career Path</th><th>Fit</th><th>Coding Intensity</th><th>Math Level</th><th>Core Skills</th></tr></thead>
    <tbody>${rows}</tbody>`;
}

async function startSkillQuiz() {
  const data = await api("/api/skills/assess/start", { method: "POST" });
  document.getElementById("skillResultContainer").innerHTML = "";
  document.getElementById("skillQuizContainer").innerHTML = `
    <form id="skillQuizForm" class="stack-list">
      ${data.questions
        .map(
          (q, idx) => `
          <div class="subcard">
            <p><strong>Q${idx + 1} (${escapeHtml(q.skill)}):</strong> ${escapeHtml(q.prompt)}</p>
            <div class="stack-list">
              ${q.options
                .map(
                  (opt) => `
                  <label><input type="radio" name="${q.id}" value="${escapeHtml(opt)}" required /> ${escapeHtml(opt)}</label>`
                )
                .join("")}
            </div>
          </div>`
        )
        .join("")}
      <button type="submit" class="btn btn-primary">Analyze My Skill Gaps</button>
    </form>`;
  document.getElementById("skillQuizForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const answers = {};
    data.questions.forEach((q) => {
      const checked = e.target.querySelector(`input[name="${q.id}"]:checked`);
      answers[q.id] = checked ? checked.value : "";
    });
    const res = await api("/api/skills/assess/submit", { method: "POST", body: JSON.stringify({ answers }) });
    document.getElementById("skillQuizContainer").innerHTML = "";
    document.getElementById("skillResultContainer").innerHTML = `
      <div class="subcard">
        <h4>Diagnostic Score: ${res.score}%</h4>
        <div class="pill-row">
          ${res.existing_skills.map((s) => `<span class="badge badge-success">Strength: ${escapeHtml(s)}</span>`).join("")}
          ${res.missing_skills.map((s) => `<span class="badge badge-warn">Missing: ${escapeHtml(s)}</span>`).join("")}
        </div>
        <ul>${res.recommendations.map((r) => `<li>${escapeHtml(r)}</li>`).join("")}</ul>
        <div class="pill-row">
          ${res.recommended_resources
            .map((r) => `<a class="resource-link" target="_blank" rel="noopener" href="${escapeHtml(r.url)}">${escapeHtml(r.name)} (${escapeHtml(r.cost)})</a>`)
            .join("")}
        </div>
      </div>`;
    showToast("Skill gap analysis updated!");
  });
}

async function loadRoadmap() {
  document.querySelectorAll(".period-btn").forEach((b) => {
    const active = b.dataset.period === state.activePeriod;
    b.classList.toggle("btn-primary", active);
    b.classList.toggle("btn-outline", !active);
  });
  const data = await api(`/api/roadmap?period=${state.activePeriod}`);

  // Split tasks into regular and adaptive revision
  const revisionTasks = (data.tasks || []).filter((t) => t.phase_title === "Adaptive Revision");
  const regularTasks = (data.tasks || []).filter((t) => t.phase_title !== "Adaptive Revision");

  function renderTaskCard(t) {
    return `
      <div class="item-card">
        <div class="item-top">
          <div>
            <span class="badge ${t.source === "manual" ? "badge-warn" : t.phase_title === "Adaptive Revision" ? "badge-accent" : "badge-primary"}">${t.source === "manual" ? "Manual Task" : t.phase_title === "Adaptive Revision" ? "Revision" : "AI Planned"}</span>
            <span class="badge badge-muted">${escapeHtml(t.phase_title)} • ${escapeHtml(t.due_label)}</span>
            <h4 style="margin:6px 0 2px">${escapeHtml(t.topic)}</h4>
          </div>
          <div class="btn-group">
            <select class="select-input task-status-select" data-task-id="${t.id}">
              <option value="pending" ${t.status === "pending" ? "selected" : ""}>Pending</option>
              <option value="in_progress" ${t.status === "in_progress" ? "selected" : ""}>In Progress</option>
              <option value="completed" ${t.status === "completed" ? "selected" : ""}>Completed</option>
            </select>
            <button class="btn btn-sm btn-danger task-delete-btn" data-task-id="${t.id}">Delete</button>
          </div>
        </div>
        <p>${escapeHtml(t.objective)} <strong>(${t.estimated_minutes} mins)</strong></p>
        <p class="muted"><strong>Practice:</strong> ${escapeHtml(t.practice_activity)} ${t.project_task ? `| <strong>Project:</strong> ${escapeHtml(t.project_task)}` : ""}</p>
        <p class="muted"><strong>Revision:</strong> ${escapeHtml(t.revision_activity)}</p>
        <div class="pill-row">
          ${(t.resources || [])
            .map((r) => `<a class="resource-link" target="_blank" rel="noopener" href="${escapeHtml(r.url || "#")}">${escapeHtml(r.name)} (${escapeHtml(r.kind || r.cost)})</a>`)
            .join("")}
        </div>
      </div>`;
  }

  const el = document.getElementById("roadmapTasksList");
  el.innerHTML = regularTasks.length
    ? regularTasks.map(renderTaskCard).join("")
    : `<p class="muted">No tasks in this ${state.activePeriod} plan yet. Click "Regenerate AI Tasks" or "+ Add Manual Task".</p>`;

  // Show or hide revision card
  const revCard = document.getElementById("revisionTasksCard");
  const revList = document.getElementById("revisionTasksList");
  if (revisionTasks.length) {
    revCard.style.display = "";
    revList.innerHTML = revisionTasks.map(renderTaskCard).join("");
  } else {
    revCard.style.display = "none";
    revList.innerHTML = "";
  }

  // Bind status selects and delete buttons across both lists
  document.querySelectorAll(".task-status-select").forEach((sel) =>
    sel.addEventListener("change", async () => {
      await api(`/api/roadmap/tasks/${sel.dataset.taskId}`, { method: "PATCH", body: JSON.stringify({ status: sel.value }) });
      showToast(`Task marked as ${sel.value}.`);
    })
  );
  document.querySelectorAll(".task-delete-btn").forEach((btn) =>
    btn.addEventListener("click", async () => {
      await api(`/api/roadmap/tasks/${btn.dataset.taskId}`, { method: "DELETE" });
      showToast("Task deleted.");
      loadRoadmap();
    })
  );
}

async function loadProjects() {
  const data = await api("/api/projects");
  const container = document.getElementById("projectsList");
  container.innerHTML = data.projects
    .map(
      (p) => `
      <div class="item-card">
        <div class="item-top">
          <strong>${escapeHtml(p.title)}</strong>
          <span class="badge badge-accent">${escapeHtml(p.difficulty)}</span>
        </div>
        <p>${escapeHtml(p.objectives)}</p>
        <div class="pill-row">
          ${p.required_skills.map((s) => `<span class="badge badge-primary">${escapeHtml(s)}</span>`).join("")}
        </div>
        <ol class="muted">${p.guidance_steps.map((g) => `<li>${escapeHtml(g)}</li>`).join("")}</ol>
        <p class="muted"><strong>Portfolio Tip:</strong> ${escapeHtml(p.portfolio_tip)}</p>
        <select class="select-input project-status-select" data-project-id="${p.id}">
          <option value="suggested" ${p.status === "suggested" ? "selected" : ""}>Suggested</option>
          <option value="in_progress" ${p.status === "in_progress" ? "selected" : ""}>In Progress</option>
          <option value="completed" ${p.status === "completed" ? "selected" : ""}>Completed</option>
        </select>
      </div>`
    )
    .join("");

  container.querySelectorAll(".project-status-select").forEach((sel) =>
    sel.addEventListener("change", async () => {
      await api(`/api/projects/${sel.dataset.projectId}`, { method: "PATCH", body: JSON.stringify({ status: sel.value }) });
      showToast("Project status updated.");
    })
  );
}

async function loadTests() {
  const data = await api("/api/tests");
  state.testsById = {};
  data.tests.forEach((t) => {
    state.testsById[t.id] = t;
  });

  const histEl = document.getElementById("testHistoryArea");
  histEl.innerHTML = data.tests.length
    ? data.tests
        .map(
          (t) => `
          <div class="item-card">
            <div class="item-top">
              <strong>${escapeHtml(t.cadence.toUpperCase())} Test #${t.id}</strong>
              <span class="badge ${t.status === "completed" ? "badge-success" : "badge-warn"}">
                ${t.status === "completed" ? `Score: ${t.score}%` : "Ready to Take"}
              </span>
            </div>
            <p class="muted">Topics: ${escapeHtml((t.topics_covered || []).join(", "))}</p>
            ${
              t.status === "pending"
                ? `<button class="btn btn-primary btn-sm start-test-btn" data-test-id="${t.id}">Start Test</button>`
                : `<p class="muted">Weak Areas: ${escapeHtml((t.weak_areas || []).join(", ") || "None")} | Next: ${escapeHtml((t.revision_suggestions || []).join(" "))}</p>`
            }
          </div>`
        )
        .join("")
    : `<p class="muted">No mock tests yet. Generate a Weekly or Monthly test above!</p>`;

  histEl.querySelectorAll(".start-test-btn").forEach((btn) =>
    btn.addEventListener("click", () => openMockTest(state.testsById[Number(btn.dataset.testId)]))
  );
}

function openMockTest(test) {
  if (!test) return;
  const area = document.getElementById("activeTestArea");
  area.innerHTML = `
    <form id="mockTestForm" class="subcard stack-list">
      <h4>Taking ${escapeHtml(test.cadence.toUpperCase())} Mock Test #${test.id}</h4>
      ${test.questions
        .map((q, idx) => {
          if (q.type === "mcq") {
            return `<div class="item-card">
              <p><strong>Q${idx + 1} (${escapeHtml(q.topic)}):</strong> ${escapeHtml(q.prompt)}</p>
              ${q.options.map((opt) => `<label><input type="radio" name="${q.id}" value="${escapeHtml(opt)}" required /> ${escapeHtml(opt)}</label>`).join("")}
            </div>`;
          }
          if (q.type === "dsa_code") {
            return `<div class="item-card">
              <span class="badge badge-primary">DSA Interview Coding Question</span>
              <p><strong>Q${idx + 1} (${escapeHtml(q.topic)}):</strong> ${escapeHtml(q.prompt)}</p>
              <p class="muted">Sample: ${escapeHtml(q.sample_input)} &rarr; ${escapeHtml(q.sample_output)}</p>
              <textarea class="code-editor" name="${q.id}">${escapeHtml(q.starter_code || "")}</textarea>
            </div>`;
          }
          return `<div class="item-card">
            <span class="badge badge-accent">Concept / Communication</span>
            <p><strong>Q${idx + 1} (${escapeHtml(q.topic)}):</strong> ${escapeHtml(q.prompt)}</p>
            <textarea name="${q.id}" rows="3" required placeholder="Write a concise explanation..."></textarea>
          </div>`;
        })
        .join("")}
      <button type="submit" class="btn btn-primary">Submit &amp; Evaluate Test</button>
    </form>`;

  document.getElementById("mockTestForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const submitBtn = e.target.querySelector("button[type=submit]");
    submitBtn.disabled = true;
    submitBtn.textContent = "Evaluating... (AI grading in progress)";
    const answers = {};
    test.questions.forEach((q) => {
      if (q.type === "mcq") {
        const checked = e.target.querySelector(`input[name="${q.id}"]:checked`);
        answers[q.id] = checked ? checked.value : "";
      } else {
        answers[q.id] = e.target.querySelector(`[name="${q.id}"]`).value;
      }
    });
    const res = await api(`/api/tests/${test.id}/submit`, { method: "POST", body: JSON.stringify({ answers }) });
    const t = res.test;

    // Per-question AI feedback
    const perQFeedback = t.question_feedback || t.results_detail || [];
    const narrativeHtml = t.ai_narrative
      ? `<div class="notice-box" style="margin:0.75rem 0;"><strong>🤖 AI Evaluation:</strong><br/>${escapeHtml(t.ai_narrative)}</div>`
      : "";

    area.innerHTML = `
      <div class="subcard">
        <h4>✅ Test Complete — Score: ${t.score}%</h4>
        <p><strong>Weak Areas:</strong> ${escapeHtml((t.weak_areas || []).join(", ") || "None — Excellent! Ready to advance!")}</p>
        ${narrativeHtml}
        <h5 style="margin-top:1rem;">Per-Question Feedback:</h5>
        <div class="stack-list">
          ${perQFeedback.map((f, idx) => `
            <div class="item-card" style="border-left:3px solid ${(f.earned_percent ?? Math.round((f.earned||0)*100)) >= 60 ? "var(--success)" : "var(--warn)"};">
              <div class="item-top">
                <strong>Q${idx+1}: ${escapeHtml(f.topic || f.id || "")}</strong>
                <span class="badge ${(f.earned_percent ?? Math.round((f.earned||0)*100)) >= 60 ? "badge-success" : "badge-warn"}">${f.earned_percent ?? Math.round((f.earned||0)*100)}%</span>
              </div>
              <p class="muted">${escapeHtml(f.feedback || "")}</p>
            </div>`).join("")}
        </div>
        ${(t.revision_suggestions||[]).length ? `<p class="muted" style="margin-top:0.75rem;"><strong>📚 Revision Suggestions:</strong> ${escapeHtml(t.revision_suggestions.join(", "))}</p>` : ""}
      </div>`;
    showToast("Test graded! Check AI feedback and revision tasks in your Roadmap.");
    loadTests();
    loadRoadmap();
  });
}

async function loadOpportunities() {
  const filter = document.getElementById("oppFilterSelect").value;
  const data = await api(`/api/opportunities?type=${encodeURIComponent(filter)}`);
  document.getElementById("opportunitiesList").innerHTML = data.opportunities
    .map(
      (o) => `
      <div class="item-card">
        <div class="item-top">
          <strong>${escapeHtml(o.title)}</strong>
          <span class="badge ${o.readiness_percent >= 70 ? "badge-success" : "badge-warn"}">${o.readiness_percent}% Readiness</span>
        </div>
        <p class="muted">${escapeHtml(o.organization)} • ${escapeHtml(o.opp_type.replace("_", " ").toUpperCase())} • ${escapeHtml(o.location_or_remote)}</p>
        <div class="progress-bar"><div class="progress-fill" style="width:${o.readiness_percent}%"></div></div>
        <p>${escapeHtml(o.description)}</p>
        <p class="muted"><strong>Eligibility:</strong> ${escapeHtml(o.eligibility_summary)}</p>
        <p class="muted"><strong>Why Match:</strong> ${escapeHtml(o.why_match)}</p>
        <div class="pill-row">
          <span class="badge ${o.deadline_verified ? "badge-success" : "badge-warn"}">${escapeHtml(o.verification_label)}</span>
          ${o.missing_skills.map((s) => `<span class="badge badge-muted">Gap: ${escapeHtml(s)}</span>`).join("")}
        </div>
        <p class="muted"><strong>Deadline:</strong> ${escapeHtml(o.deadline)}</p>
        <a class="resource-link" target="_blank" rel="noopener" href="${escapeHtml(o.official_url)}">Official Portal &rarr;</a>
      </div>`
    )
    .join("");
}

async function loadMindCheck() {
  const data = await api("/api/mind-check");
  document.getElementById("mindCheckMonthBadge").textContent = data.completed_this_month
    ? `${data.current_month} Completed`
    : `${data.current_month} Check-in Open`;
  document.getElementById("mindPrivacyNotice").textContent = data.privacy_notice;
  const box = document.getElementById("mindCheckSummary");
  if (data.latest) {
    box.classList.remove("hidden");
    box.innerHTML = `
      <h4>Latest Reflection (${escapeHtml(data.latest.check_month)}) — Study Load: ${Math.round(data.latest.workload_multiplier * 100)}%</h4>
      <p>${escapeHtml(data.latest.reflection_summary)}</p>
      <ul>${data.latest.recommendations.map((r) => `<li>${escapeHtml(r)}</li>`).join("")}</ul>`;
  } else {
    box.classList.add("hidden");
  }
}

async function loadChat() {
  const data = await api("/api/assistant/chat");
  const el = document.getElementById("chatMessages");
  el.innerHTML = data.messages.length
    ? data.messages.map((m) => `<div class="chat-bubble ${m.role}">${formatSafeMarkdown(m.content)}</div>`).join("")
    : `<div class="chat-bubble assistant">Hi! I know your profile, roadmap, and test history. Ask me what to learn next, how to prepare for internships, or how to balance your workload!</div>`;
  el.scrollTop = el.scrollHeight;
}

document.addEventListener("DOMContentLoaded", async () => {
  // Auth Tabs
  document.querySelectorAll(".auth-tab").forEach((tab) =>
    tab.addEventListener("click", () => {
      const target = tab.dataset.authTab;
      document.querySelectorAll(".auth-tab").forEach((t) => t.classList.toggle("active", t === tab));
      document.getElementById("signInForm").classList.toggle("hidden", target !== "signin");
      document.getElementById("signUpForm").classList.toggle("hidden", target !== "signup");
      showAuthError("");
    })
  );

  // Track radio in Sign Up
  document.querySelectorAll('input[name="suTrack"]').forEach((radio) =>
    radio.addEventListener("change", (e) => {
      state.selectedInterests.clear();
      state.selectedSkills.clear();
      toggleSignUpTrackFields(e.target.value);
    })
  );
  renderSelectableChips("college");

  // Selectable interest/skill chips
  document.getElementById("signUpForm").addEventListener("click", (e) => {
    const chip = e.target.closest(".select-chip");
    if (!chip) return;
    const val = chip.dataset.chipVal;
    const targetSet = chip.dataset.chipGroup === "interest" ? state.selectedInterests : state.selectedSkills;
    if (targetSet.has(val)) {
      targetSet.delete(val);
      chip.classList.remove("selected");
    } else {
      targetSet.add(val);
      chip.classList.add("selected");
    }
  });

  // Custom career goal input toggle
  document.getElementById("suCareerGoalSelect").addEventListener("change", (e) => {
    const customInput = document.getElementById("suCareerGoalCustom");
    const isCustom = e.target.value === "__custom__";
    customInput.classList.toggle("hidden", !isCustom);
    customInput.required = isCustom;
  });

  // Sign In
  document.getElementById("signInForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    showAuthError("");
    try {
      const res = await api("/api/auth/signin", {
        method: "POST",
        body: JSON.stringify({
          email: document.getElementById("siEmail").value,
          password: document.getElementById("siPassword").value,
        }),
      });
      showAppShell(res.user, res.student, true);
    } catch (err) {
      showAuthError(err.message);
    }
  });

  // Optional Demo Logins
  document.getElementById("demoSchoolBtn").addEventListener("click", async () => {
    const res = await api("/api/auth/demo", { method: "POST", body: JSON.stringify({ track: "school" }) });
    showAppShell(res.user, res.student, true);
    showToast("Signed into School Demo account.");
  });
  document.getElementById("demoCollegeBtn").addEventListener("click", async () => {
    const res = await api("/api/auth/demo", { method: "POST", body: JSON.stringify({ track: "college" }) });
    showAppShell(res.user, res.student, true);
    showToast("Signed into College Demo account.");
  });

  // Sign Up
  document.getElementById("signUpForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    showAuthError("");
    const trackRadio = document.querySelector('input[name="suTrack"]:checked');
    if (!trackRadio) {
      showAuthError("Please select whether you are a School Student or College Student.");
      return;
    }
    const track = trackRadio.value;
    const goalSelect = document.getElementById("suCareerGoalSelect").value;
    const careerGoal = goalSelect === "__custom__" ? document.getElementById("suCareerGoalCustom").value : goalSelect;

    const customInterests = document.getElementById("suInterestsCustom").value
      .split(",").map((s) => s.trim()).filter(Boolean);
    const customSkills = document.getElementById("suSkillsCustom").value
      .split(",").map((s) => s.trim()).filter(Boolean);

    const payload = {
      name: document.getElementById("suName").value,
      email: document.getElementById("suEmail").value,
      password: document.getElementById("suPassword").value,
      track,
      school_class: track === "school" ? document.getElementById("suSchoolClass").value : "",
      college_degree: track === "college" ? document.getElementById("suCollegeDegree").value : "",
      college_year: track === "college" ? document.getElementById("suCollegeYear").value : "",
      college_semester: track === "college" ? document.getElementById("suCollegeSem").value : "",
      institution: track === "school" ? document.getElementById("suSchoolName").value : document.getElementById("suCollegeName").value,
      board_or_specialization: track === "school" ? document.getElementById("suSchoolBoard").value : document.getElementById("suCollegeSpec").value,
      subjects_or_focus: track === "school" ? document.getElementById("suSchoolSubjects").value : document.getElementById("suCollegeFocus").value,
      career_goal: careerGoal,
      interests: [...state.selectedInterests, ...customInterests],
      current_skills: [...state.selectedSkills, ...customSkills],
      strengths: document.getElementById("suStrengths").value,
      previous_projects: document.getElementById("suPrevProjects").value,
      study_hours_per_week: document.getElementById("suHours").value,
      learning_pace: document.getElementById("suPace").value,
      learning_mode: document.getElementById("suMode").value,
      resource_preference: document.getElementById("suResourcePref").value,
    };

    try {
      const res = await api("/api/auth/signup", { method: "POST", body: JSON.stringify(payload) });
      showAppShell(res.user, res.student, true);
      showToast("Account created! Your personalized roadmap is ready.");
    } catch (err) {
      showAuthError(err.message);
    }
  });

  // Sign Out
  document.getElementById("signOutBtn").addEventListener("click", async () => {
    await api("/api/auth/signout", { method: "POST" });
    showAuthPortal();
    showToast("Signed out.");
  });

  // App Navigation
  document.querySelectorAll(".nav-item").forEach((btn) =>
    btn.addEventListener("click", () => switchView(btn.dataset.view))
  );
  document.querySelectorAll("[data-jump]").forEach((btn) =>
    btn.addEventListener("click", () => switchView(btn.dataset.jump))
  );
  document.getElementById("menuToggle").addEventListener("click", () =>
    document.getElementById("sidebar").classList.toggle("open")
  );
  document.getElementById("notifBellBtn").addEventListener("click", () => switchView("opportunities"));

  // Profile Edit
  document.getElementById("pfTrack").addEventListener("change", (e) => toggleProfileTrackFields(e.target.value));
  document.getElementById("profileForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const track = document.getElementById("pfTrack").value;
    const payload = {
      name: document.getElementById("pfName").value,
      track,
      school_class: track === "school" ? document.getElementById("pfSchoolClass").value : "",
      college_degree: track === "college" ? document.getElementById("pfCollegeDegree").value : "",
      college_year: track === "college" ? document.getElementById("pfCollegeYear").value : "",
      college_semester: track === "college" ? document.getElementById("pfCollegeSem").value : "",
      institution: track === "school" ? document.getElementById("pfSchoolName").value : document.getElementById("pfCollegeName").value,
      board_or_specialization: track === "school" ? document.getElementById("pfSchoolBoard").value : document.getElementById("pfCollegeSpec").value,
      subjects_or_focus: track === "school" ? document.getElementById("pfSchoolSubjects").value : document.getElementById("pfCollegeFocus").value,
      career_goal: document.getElementById("pfCareerGoal").value,
      strengths: document.getElementById("pfStrengths").value,
      interests: document.getElementById("pfInterests").value,
      current_skills: document.getElementById("pfSkills").value,
      previous_projects: document.getElementById("pfProjects").value,
      study_hours_per_week: Number(document.getElementById("pfHours").value),
      learning_pace: document.getElementById("pfPace").value,
      learning_mode: document.getElementById("pfMode").value,
      resource_preference: document.getElementById("pfResourcePref").value,
    };
    try {
      const res = await api(`/api/profile/${state.student.id}`, { method: "PUT", body: JSON.stringify(payload) });
      state.student = res.student;
      document.getElementById("accountUserPill").textContent = `${state.student.name} (${state.user.email})`;
      showToast("Profile updated!");
      switchView("dashboard");
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("refreshCareersBtn").addEventListener("click", loadCareers);
  document.getElementById("startSkillQuizBtn").addEventListener("click", startSkillQuiz);

  document.querySelectorAll(".period-btn").forEach((b) =>
    b.addEventListener("click", () => {
      state.activePeriod = b.dataset.period;
      loadRoadmap();
    })
  );
  document.getElementById("regenRoadmapBtn").addEventListener("click", async () => {
    await api("/api/roadmap/generate", { method: "POST", body: JSON.stringify({ plan_period: state.activePeriod }) });
    showToast(`AI ${state.activePeriod} plan regenerated (manual tasks preserved).`);
    loadRoadmap();
  });
  document.getElementById("toggleManualTaskBtn").addEventListener("click", () =>
    document.getElementById("manualTaskForm").classList.toggle("hidden")
  );
  document.getElementById("manualTaskForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/roadmap/tasks", {
      method: "POST",
      body: JSON.stringify({
        plan_period: state.activePeriod,
        topic: document.getElementById("mtTopic").value,
        estimated_minutes: Number(document.getElementById("mtMinutes").value),
        objective: document.getElementById("mtObjective").value,
        resource_name: document.getElementById("mtResourceName").value,
        resource_link: document.getElementById("mtResourceUrl").value,
      }),
    });
    e.target.reset();
    e.target.classList.add("hidden");
    showToast("Manual task added!");
    loadRoadmap();
  });

  document.getElementById("refreshProjectsBtn").addEventListener("click", async () => {
    await api("/api/projects/recommend", { method: "POST" });
    loadProjects();
    showToast("Projects refreshed!");
  });

  // Topic picker state
  let pendingTestCadence = "weekly";

  async function showTopicPicker(cadence) {
    pendingTestCadence = cadence;
    const pickerArea = document.getElementById("topicPickerArea");
    const chipsEl = document.getElementById("topicChips");
    const emptyEl = document.getElementById("topicPickerEmpty");

    chipsEl.innerHTML = `<span class="muted">Loading topics…</span>`;
    pickerArea.classList.remove("hidden");
    document.getElementById("activeTestArea").innerHTML = "";

    const data = await api("/api/tests/topics");
    const topics = data.topics || [];

    if (!topics.length) {
      chipsEl.innerHTML = "";
      emptyEl.classList.remove("hidden");
    } else {
      emptyEl.classList.add("hidden");
      const selected = new Set();
      chipsEl.innerHTML = topics.map((t) =>
        `<button type="button" class="chip topic-chip" data-topic="${escapeHtml(t)}">${escapeHtml(t)}</button>`
      ).join("");
      chipsEl.querySelectorAll(".topic-chip").forEach((chip) => {
        chip.addEventListener("click", () => {
          const topic = chip.dataset.topic;
          if (selected.has(topic)) {
            selected.delete(topic);
            chip.classList.remove("chip-selected");
          } else {
            selected.add(topic);
            chip.classList.add("chip-selected");
          }
        });
      });
      // Store reference for confirm button
      pickerArea._selectedTopics = selected;
    }
  }

  document.getElementById("genWeeklyTestBtn").addEventListener("click", () => showTopicPicker("weekly"));
  document.getElementById("genMonthlyTestBtn").addEventListener("click", () => showTopicPicker("monthly"));

  document.getElementById("confirmTopicsBtn").addEventListener("click", async () => {
    const pickerArea = document.getElementById("topicPickerArea");
    const selected = pickerArea._selectedTopics ? [...pickerArea._selectedTopics] : [];
    pickerArea.classList.add("hidden");
    if (!selected.length) {
      showToast("No topics selected — generating test from your recent tasks.");
    }
    const res = await api("/api/tests/generate", {
      method: "POST",
      body: JSON.stringify({ cadence: pendingTestCadence, selected_topics: selected }),
    });
    await loadTests();
    openMockTest(res.test);
  });

  document.getElementById("cancelTopicBtn").addEventListener("click", () => {
    document.getElementById("topicPickerArea").classList.add("hidden");
  });

  document.getElementById("oppFilterSelect").addEventListener("change", loadOpportunities);

  [
    ["mcStress", "valStress"],
    ["mcMotivation", "valMotivation"],
    ["mcBalance", "valBalance"],
    ["mcSleep", "valSleep"],
    ["mcOverwhelmed", "valOverwhelmed"],
    ["mcConfidence", "valConfidence"],
    ["mcWellbeing", "valWellbeing"],
  ].forEach(([inputId, labelId]) => {
    document.getElementById(inputId).addEventListener("input", (e) => {
      document.getElementById(labelId).textContent = e.target.value;
    });
  });

  document.getElementById("mindCheckForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/mind-check", {
      method: "POST",
      body: JSON.stringify({
        stress: Number(document.getElementById("mcStress").value),
        motivation: Number(document.getElementById("mcMotivation").value),
        balance: Number(document.getElementById("mcBalance").value),
        sleep: Number(document.getElementById("mcSleep").value),
        overwhelmed: Number(document.getElementById("mcOverwhelmed").value),
        confidence: Number(document.getElementById("mcConfidence").value),
        wellbeing: Number(document.getElementById("mcWellbeing").value),
      }),
    });
    showToast("Monthly Mind Check saved & study load balanced.");
    loadMindCheck();
  });

  document.querySelectorAll(".chip").forEach((chip) =>
    chip.addEventListener("click", () => {
      document.getElementById("chatInput").value = chip.dataset.prompt;
      document.getElementById("chatForm").requestSubmit();
    })
  );

  document.getElementById("chatForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = document.getElementById("chatInput");
    const msg = input.value.trim();
    if (!msg) return;
    input.value = "";
    const list = document.getElementById("chatMessages");
    list.innerHTML += `<div class="chat-bubble user">${escapeHtml(msg)}</div>`;
    list.scrollTop = list.scrollHeight;
    const res = await api("/api/assistant/chat", { method: "POST", body: JSON.stringify({ message: msg }) });
    list.innerHTML += `<div class="chat-bubble assistant">${formatSafeMarkdown(res.reply)}</div>`;
    list.scrollTop = list.scrollHeight;
  });

  // Initial session check: do NOT auto-login any account
  try {
    const me = await api("/api/auth/me");
    if (me.authenticated && me.student) {
      showAppShell(me.user, me.student, me.ai_enabled);
    } else {
      showAuthPortal();
    }
  } catch {
    showAuthPortal();
  }
});
