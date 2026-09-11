// CoachGPT frontend logic.
// Talks to the FastAPI backend at API_BASE. No API keys ever live here.

const API_BASE = ""// same-origin in production (backend serves the frontend)

let sessionId = null;
let profile = null;
let chatHistory = [];

// ---------------------------------------------------------------------
// Theme toggle
// ---------------------------------------------------------------------
const root = document.documentElement;
const themeToggle = document.getElementById("theme-toggle");

function applyTheme(theme) {
  root.setAttribute("data-theme", theme);
}
// Respect system preference on first load
applyTheme(window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");

themeToggle.addEventListener("click", () => {
  const current = root.getAttribute("data-theme");
  applyTheme(current === "dark" ? "light" : "dark");
});

// ---------------------------------------------------------------------
// Onboarding ‚?? pill selects
// ---------------------------------------------------------------------
document.querySelectorAll(".pill-select").forEach((group) => {
  group.addEventListener("click", (e) => {
    const btn = e.target.closest(".pill");
    if (!btn) return;
    group.querySelectorAll(".pill").forEach((p) => p.classList.remove("selected"));
    btn.classList.add("selected");
  });
});

function getSelected(name) {
  const group = document.querySelector(`.pill-select[data-name="${name}"]`);
  const sel = group.querySelector(".pill.selected");
  return sel ? sel.dataset.value : null;
}

document.getElementById("profile-form").addEventListener("submit", async (e) => {
  e.preventDefault();

  const goal = getSelected("goal");
  const diet = getSelected("diet");
  const experience = getSelected("experience");
  const equipment = getSelected("equipment");

  if (!goal || !diet || !experience || !equipment) {
    alert("Please select an option in every category.");
    return;
  }

  const calorieInput = document.getElementById("calorie-target").value;

  // Create a session, then save the profile
  try {
    const sessionRes = await fetch(`${API_BASE}/api/session`, { method: "POST" });
    const sessionData = await sessionRes.json();
    sessionId = sessionData.session_id;

    profile = {
      session_id: sessionId,
      goal,
      diet,
      experience,
      equipment,
      daily_calorie_target: calorieInput ? parseInt(calorieInput, 10) : null,
    };

    await fetch(`${API_BASE}/api/profile`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(profile),
    });

    enterApp();
  } catch (err) {
    console.error(err);
    alert("Could not reach the CoachGPT server. Make sure the backend is running.");
  }
});

function enterApp() {
  document.getElementById("onboarding").classList.add("hidden");
  document.getElementById("app").classList.remove("hidden");

  const labelMap = {
    weight_loss: "Weight loss", weight_gain: "Weight gain", maintenance: "Maintenance",
    vegan: "Vegan", vegetarian: "Vegetarian", non_vegetarian: "Non-veg",
    beginner: "Beginner", intermediate: "Intermediate", advanced: "Advanced",
  };
  document.getElementById("profile-summary").innerHTML =
    `${labelMap[profile.goal]}<br>${labelMap[profile.diet]} ¬∑ ${labelMap[profile.experience]}`;

  document.getElementById("welcome-bubble").textContent =
    `Hey! I've set up your plan around ${labelMap[profile.goal].toLowerCase()} with a ` +
    `${labelMap[profile.diet].toLowerCase()} diet. Ask me for a workout, a form check, ` +
    `a meal-prep plan, or just say "I need motivation" ‚?? I'm here for it.`;

  // Pre-fill meal planner selects to match profile
  document.getElementById("meal-diet").value = profile.diet;
  document.getElementById("meal-goal").value = profile.goal;

  loadHistory();
}

// ---------------------------------------------------------------------
// Nav switching
// ---------------------------------------------------------------------
document.querySelectorAll(".nav-item").forEach((item) => {
  item.addEventListener("click", () => {
    document.querySelectorAll(".nav-item").forEach((i) => i.classList.remove("active"));
    document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
    item.classList.add("active");
    document.getElementById(`view-${item.dataset.view}`).classList.add("active");
  });
});

// ---------------------------------------------------------------------
// Chat (SSE streaming)
// ---------------------------------------------------------------------
const chatWindow = document.getElementById("chat-window");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const connStatus = document.getElementById("conn-status");

function appendMessage(role, text) {
  const msg = document.createElement("div");
  msg.className = `msg msg-${role}`;
  msg.innerHTML = `
    <div class="avatar">${role === "user" ? "You" : "CG"}</div>
    <div class="bubble"></div>
  `;
  msg.querySelector(".bubble").textContent = text;
  chatWindow.appendChild(msg);
  chatWindow.scrollTop = chatWindow.scrollHeight;
  return msg.querySelector(".bubble");
}

function formatAssistantText(text) {
  const escaped = text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");

  return escaped
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/_(.+?)_/g, "<em>$1</em>")
    .replace(/\n/g, "<br>");
}

chatForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = chatInput.value.trim();
  if (!text) return;

  appendMessage("user", text);
  chatHistory.push({ role: "user", content: text });
  chatInput.value = "";

  const assistantBubble = appendMessage("assistant", "");
  document.getElementById("chat-send").disabled = true;

  try {
    const res = await fetch(`${API_BASE}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, messages: chatHistory }),
    });

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let fullText = "";
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const parts = buffer.split("\n\n");
      buffer = parts.pop(); // keep incomplete chunk

      for (const part of parts) {
        if (!part.startsWith("data: ")) continue;
        const json = JSON.parse(part.slice(6));
        if (json.delta) {
          fullText += json.delta;
          assistantBubble.innerHTML = formatAssistantText(fullText);
          chatWindow.scrollTop = chatWindow.scrollHeight;
        } else if (json.error) {
          assistantBubble.textContent = `‚?†Ô∏è ${json.error}`;
        }
      }
    }
    chatHistory.push({ role: "assistant", content: fullText });
    connStatus.style.background = "var(--mint)";
  } catch (err) {
    assistantBubble.textContent = "‚?†Ô∏è Couldn't reach the server. Is the backend running?";
    connStatus.style.background = "var(--ember)";
  } finally {
    document.getElementById("chat-send").disabled = false;
  }
});

// ---------------------------------------------------------------------
// Meal planner
// ---------------------------------------------------------------------
document.getElementById("generate-meal-plan").addEventListener("click", async () => {
  const diet = document.getElementById("meal-diet").value;
  const goal = document.getElementById("meal-goal").value;
  const output = document.getElementById("meal-plan-output");
  output.innerHTML = `<p class="muted">Building your plan‚?¶</p>`;

  try {
    const res = await fetch(`${API_BASE}/api/meal-plan`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: sessionId,
        diet,
        goal,
        calorie_target: profile?.daily_calorie_target || null,
      }),
    });
    if (!res.ok) throw new Error("Server error generating meal plan");
    const plan = await res.json();
    renderMealPlan(plan);
  } catch (err) {
    output.innerHTML = `<p class="muted">‚?†Ô∏è Couldn't generate a plan right now. Try again.</p>`;
  }
});

function renderMealPlan(plan) {
  const output = document.getElementById("meal-plan-output");
  const totalProtein = plan.meals.reduce((sum, m) => sum + (m.protein_g || 0), 0);

  output.innerHTML = `
    <div class="meal-summary">
      <span>Daily total: <strong>${plan.calories_total} kcal</strong> ¬∑ ${totalProtein}g protein</span>
      <span>${plan.hydration_tip || ""}</span>
    </div>
    ${plan.meals.map(m => `
      <div class="meal-card">
        <h4>${m.name}</h4>
        <ul>${m.items.map(i => `<li>${i}</li>`).join("")}</ul>
        <div class="meal-meta">${m.calories} kcal ¬∑ ${m.protein_g}g protein</div>
      </div>
    `).join("")}
  `;
}

// ---------------------------------------------------------------------
// Progress tracking
// ---------------------------------------------------------------------
const slider = document.getElementById("progress-slider");
const ringFill = document.getElementById("ring-fill");
const ringPercent = document.getElementById("ring-percent");
const CIRCUMFERENCE = 377; // 2 * PI * 60

function updateRing(pct) {
  const offset = CIRCUMFERENCE - (CIRCUMFERENCE * pct) / 100;
  ringFill.style.strokeDashoffset = offset;
  ringPercent.textContent = `${pct}%`;
  ringFill.style.stroke = pct >= 100
    ? "var(--mint)"
    : "var(--ember)";
}

slider.addEventListener("input", () => updateRing(parseInt(slider.value, 10)));

document.getElementById("save-progress").addEventListener("click", async () => {
  const entry = {
    session_id: sessionId,
    goal_percent_complete: parseInt(slider.value, 10),
    workout_done: document.getElementById("workout-done").checked,
    meal_plan_followed: document.getElementById("meal-followed").checked,
    mood_note: document.getElementById("mood-note").value || null,
  };

  try {
    const res = await fetch(`${API_BASE}/api/progress`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(entry),
    });
    const data = await res.json();
    document.getElementById("save-confirm").textContent = `Saved for ${data.date} ‚??`;
    loadHistory();
  } catch (err) {
    document.getElementById("save-confirm").textContent = "‚?†Ô∏è Couldn't save. Try again.";
  }
});

async function loadHistory() {
  if (!sessionId) return;
  try {
    const res = await fetch(`${API_BASE}/api/progress/${sessionId}`);
    const data = await res.json();
    const list = document.getElementById("history-list");
    const dates = Object.keys(data).sort().reverse();

    if (dates.length === 0) {
      list.innerHTML = `<li class="muted">No entries yet ‚?? log today's progress to start your streak.</li>`;
      return;
    }

    list.innerHTML = dates.map(d => `
      <li>
        <span>${d}</span>
        <span class="hist-pct">${data[d].goal_percent_complete}%</span>
      </li>
    `).join("");
  } catch (err) {
    console.error("Could not load history", err);
  }
}

