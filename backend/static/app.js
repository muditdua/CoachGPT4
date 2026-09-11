// CoachGPT frontend logic.
// Talks to the FastAPI backend at API_BASE.
// No API keys ever live here.

const API_BASE = ""; // Same-origin because FastAPI serves the frontend.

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
applyTheme(
  window.matchMedia("(prefers-color-scheme: light)").matches
    ? "light"
    : "dark"
);

themeToggle.addEventListener("click", () => {
  const current = root.getAttribute("data-theme");
  applyTheme(current === "dark" ? "light" : "dark");
});

// ---------------------------------------------------------------------
// Onboarding — pill selects
// ---------------------------------------------------------------------

document.querySelectorAll(".pill-select").forEach((group) => {
  group.addEventListener("click", (e) => {
    const btn = e.target.closest(".pill");

    if (!btn) return;

    group.querySelectorAll(".pill").forEach((pill) => {
      pill.classList.remove("selected");
    });

    btn.classList.add("selected");
  });
});

function getSelected(name) {
  const group = document.querySelector(
    `.pill-select[data-name="${name}"]`
  );

  if (!group) return null;

  const selected = group.querySelector(".pill.selected");

  return selected ? selected.dataset.value : null;
}

// ---------------------------------------------------------------------
// Profile / onboarding
// ---------------------------------------------------------------------

document
  .getElementById("profile-form")
  .addEventListener("submit", async (e) => {
    e.preventDefault();

    const goal = getSelected("goal");
    const diet = getSelected("diet");
    const experience = getSelected("experience");
    const equipment = getSelected("equipment");

    // Make sure every required category has been selected
    if (!goal || !diet || !experience || !equipment) {
      alert("Please select an option in every category.");
      return;
    }

    const calorieInput = document.getElementById("calorie-target").value;

    try {
      // ---------------------------------------------------------------
      // Create session
      // ---------------------------------------------------------------

      const sessionRes = await fetch(`${API_BASE}/api/session`, {
        method: "POST",
      });

      if (!sessionRes.ok) {
        throw new Error("Could not create session.");
      }

      const sessionData = await sessionRes.json();

      sessionId = sessionData.session_id;

      // ---------------------------------------------------------------
      // Build profile
      // ---------------------------------------------------------------

      profile = {
        session_id: sessionId,
        goal: goal,
        diet: diet,
        experience: experience,
        equipment: equipment,
        daily_calorie_target: calorieInput
          ? parseInt(calorieInput, 10)
          : null,
      };

      // ---------------------------------------------------------------
      // Save profile
      // ---------------------------------------------------------------

      const profileRes = await fetch(`${API_BASE}/api/profile`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(profile),
      });

      if (!profileRes.ok) {
        throw new Error("Could not save profile.");
      }

      // ---------------------------------------------------------------
      // Enter application
      // ---------------------------------------------------------------

      enterApp();
    } catch (err) {
      console.error("Profile setup error:", err);

      alert(
        "Could not reach the CoachGPT server. " +
        "Make sure the backend is running."
      );
    }
  });

// ---------------------------------------------------------------------
// Enter app
// ---------------------------------------------------------------------

function enterApp() {
  document.getElementById("onboarding").classList.add("hidden");
  document.getElementById("app").classList.remove("hidden");

  const labelMap = {
    weight_loss: "Weight loss",
    weight_gain: "Weight gain",
    maintenance: "Maintenance",

    vegan: "Vegan",
    vegetarian: "Vegetarian",
    non_vegetarian: "Non-veg",

    beginner: "Beginner",
    intermediate: "Intermediate",
    advanced: "Advanced",
  };

  // Profile summary
  document.getElementById("profile-summary").innerHTML =
    `${labelMap[profile.goal]}<br>` +
    `${labelMap[profile.diet]} · ${labelMap[profile.experience]}`;

  // Welcome message
  document.getElementById("welcome-bubble").textContent =
    `Hey! I've set up your plan around ` +
    `${labelMap[profile.goal].toLowerCase()} with a ` +
    `${labelMap[profile.diet].toLowerCase()} diet. ` +
    `Ask me for a workout, a form check, a meal-prep plan, ` +
    `or just say "I need motivation" — I'm here for it.`;

  // Pre-fill meal planner
  document.getElementById("meal-diet").value = profile.diet;
  document.getElementById("meal-goal").value = profile.goal;

  // Load previous progress
  loadHistory();
}

// ---------------------------------------------------------------------
// Navigation
// ---------------------------------------------------------------------

document.querySelectorAll(".nav-item").forEach((item) => {
  item.addEventListener("click", () => {
    document
      .querySelectorAll(".nav-item")
      .forEach((i) => i.classList.remove("active"));

    document
      .querySelectorAll(".view")
      .forEach((view) => view.classList.remove("active"));

    item.classList.add("active");

    const view = document.getElementById(
      `view-${item.dataset.view}`
    );

    if (view) {
      view.classList.add("active");
    }
  });
});

// ---------------------------------------------------------------------
// Chat
// ---------------------------------------------------------------------

const chatWindow = document.getElementById("chat-window");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const connStatus = document.getElementById("conn-status");
const chatSend = document.getElementById("chat-send");

// ---------------------------------------------------------------------
// Append chat message
// ---------------------------------------------------------------------

function appendMessage(role, text) {
  const msg = document.createElement("div");

  msg.className = `msg msg-${role}`;

  msg.innerHTML = `
    <div class="avatar">${role === "user" ? "You" : "CG"}</div>
    <div class="bubble"></div>
  `;

  const bubble = msg.querySelector(".bubble");

  bubble.textContent = text;

  chatWindow.appendChild(msg);

  chatWindow.scrollTop = chatWindow.scrollHeight;

  return bubble;
}

// ---------------------------------------------------------------------
// Format assistant response
// ---------------------------------------------------------------------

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

// ---------------------------------------------------------------------
// Thinking indicator
// ---------------------------------------------------------------------

function showThinkingIndicator(bubble) {
  bubble.innerHTML = `
    <span class="thinking">
      <span></span>
      <span></span>
      <span></span>
      <em>CoachGPT is thinking...</em>
    </span>
  `;
}

// ---------------------------------------------------------------------
// Chat submit
// ---------------------------------------------------------------------

chatForm.addEventListener("submit", async (e) => {
  e.preventDefault();

  const text = chatInput.value.trim();

  if (!text) return;

  // ---------------------------------------------------------------
  // Add user's message
  // ---------------------------------------------------------------

  appendMessage("user", text);

  chatHistory.push({
    role: "user",
    content: text,
  });

  // Clear input
  chatInput.value = "";

  // ---------------------------------------------------------------
  // Create assistant message
  // ---------------------------------------------------------------

  const assistantBubble = appendMessage("assistant", "");

  // Show animated thinking indicator immediately
  showThinkingIndicator(assistantBubble);

  // Disable send while CoachGPT is responding
  chatSend.disabled = true;

  try {
    // ---------------------------------------------------------------
    // Send request to backend
    // ---------------------------------------------------------------

    const res = await fetch(`${API_BASE}/api/chat`, {
      method: "POST",

      headers: {
        "Content-Type": "application/json",
      },

      body: JSON.stringify({
        session_id: sessionId,
        messages: chatHistory,
      }),
    });

    // ---------------------------------------------------------------
    // Check HTTP response
    // ---------------------------------------------------------------

    if (!res.ok) {
      throw new Error(
        `Chat request failed with status ${res.status}`
      );
    }

    if (!res.body) {
      throw new Error("Streaming response is not available.");
    }

    // ---------------------------------------------------------------
    // Read SSE stream
    // ---------------------------------------------------------------

    const reader = res.body.getReader();
    const decoder = new TextDecoder();

    let fullText = "";
    let buffer = "";
    let receivedToken = false;

    while (true) {
      const { done, value } = await reader.read();

      if (done) break;

      buffer += decoder.decode(value, {
        stream: true,
      });

      // SSE events are separated by blank lines
      const parts = buffer.split("\n\n");

      // Keep incomplete event for next chunk
      buffer = parts.pop();

      for (const part of parts) {
        if (!part.startsWith("data: ")) {
          continue;
        }

        const rawData = part.slice(6);

        let json;

        try {
          json = JSON.parse(rawData);
        } catch (parseError) {
          console.warn(
            "Could not parse SSE data:",
            rawData
          );
          continue;
        }

        // -----------------------------------------------------------
        // Assistant token
        // -----------------------------------------------------------

        if (json.delta) {
          // First token has arrived
          if (!receivedToken) {
            receivedToken = true;
          }

          fullText += json.delta;

          assistantBubble.innerHTML =
            formatAssistantText(fullText);

          chatWindow.scrollTop =
            chatWindow.scrollHeight;
        }

        // -----------------------------------------------------------
        // Backend error
        // -----------------------------------------------------------

        else if (json.error) {
          assistantBubble.textContent =
            `⚠️ ${json.error}`;

          connStatus.style.background =
            "var(--ember)";
        }

        // -----------------------------------------------------------
        // Stream finished
        // -----------------------------------------------------------

        else if (json.done) {
          // Nothing else needed here.
          // The reader will finish shortly.
        }
      }
    }

    // ---------------------------------------------------------------
    // Save assistant response to conversation history
    // ---------------------------------------------------------------

    if (fullText.trim()) {
      chatHistory.push({
        role: "assistant",
        content: fullText,
      });
    }

    // Connection successful
    connStatus.style.background = "var(--mint)";
  } catch (err) {
    console.error("Chat error:", err);

    assistantBubble.textContent =
      "⚠️ Couldn't reach the server. " +
      "Is the backend running?";

    connStatus.style.background =
      "var(--ember)";
  } finally {
    // Enable send button again
    chatSend.disabled = false;

    // Put cursor back in input
    chatInput.focus();
  }
});

// ---------------------------------------------------------------------
// Meal planner
// ---------------------------------------------------------------------

document
  .getElementById("generate-meal-plan")
  .addEventListener("click", async () => {
    const diet =
      document.getElementById("meal-diet").value;

    const goal =
      document.getElementById("meal-goal").value;

    const output =
      document.getElementById("meal-plan-output");

    output.innerHTML =
      `<p class="muted">Building your plan…</p>`;

    try {
      const res = await fetch(
        `${API_BASE}/api/meal-plan`,
        {
          method: "POST",

          headers: {
            "Content-Type": "application/json",
          },

          body: JSON.stringify({
            session_id: sessionId,
            diet: diet,
            goal: goal,

            calorie_target:
              profile?.daily_calorie_target || null,
          }),
        }
      );

      if (!res.ok) {
        throw new Error(
          `Meal plan request failed: ${res.status}`
        );
      }

      const plan = await res.json();

      renderMealPlan(plan);
    } catch (err) {
      console.error(
        "Meal plan error:",
        err
      );

      output.innerHTML =
        `<p class="muted">
          ⚠️ Couldn't generate a plan right now. Try again.
        </p>`;
    }
  });

// ---------------------------------------------------------------------
// Render meal plan
// ---------------------------------------------------------------------

function renderMealPlan(plan) {
  const output =
    document.getElementById("meal-plan-output");

  const totalProtein =
    Array.isArray(plan.meals)
      ? plan.meals.reduce(
          (sum, meal) =>
            sum + (Number(meal.protein_g) || 0),
          0
        )
      : 0;

  if (!Array.isArray(plan.meals)) {
    output.innerHTML =
      `<p class="muted">
        ⚠️ The meal plan returned an invalid format.
      </p>`;

    return;
  }

  output.innerHTML = `
    <div class="meal-summary">
      <span>
        Daily total:
        <strong>${plan.calories_total || 0} kcal</strong>
        · ${totalProtein}g protein
      </span>

      <span>
        ${plan.hydration_tip || ""}
      </span>
    </div>

    ${plan.meals
      .map(
        (meal) => `
          <div class="meal-card">

            <h4>${meal.name || "Meal"}</h4>

            <ul>
              ${(meal.items || [])
                .map(
                  (item) =>
                    `<li>${item}</li>`
                )
                .join("")}
            </ul>

            <div class="meal-meta">
              ${meal.calories || 0} kcal
              ·
              ${meal.protein_g || 0}g protein
            </div>

          </div>
        `
      )
      .join("")}
  `;
}

// ---------------------------------------------------------------------
// Progress tracking
// ---------------------------------------------------------------------

const slider =
  document.getElementById("progress-slider");

const ringFill =
  document.getElementById("ring-fill");

const ringPercent =
  document.getElementById("ring-percent");

const CIRCUMFERENCE = 377;

// ---------------------------------------------------------------------
// Update progress ring
// ---------------------------------------------------------------------

function updateRing(pct) {
  const offset =
    CIRCUMFERENCE -
    (CIRCUMFERENCE * pct) / 100;

  ringFill.style.strokeDashoffset =
    offset;

  ringPercent.textContent =
    `${pct}%`;

  ringFill.style.stroke =
    pct >= 100
      ? "var(--mint)"
      : "var(--ember)";
}

// Set initial ring value
updateRing(parseInt(slider.value, 10));

// Update while sliding
slider.addEventListener("input", () => {
  updateRing(
    parseInt(slider.value, 10)
  );
});

// ---------------------------------------------------------------------
// Save progress
// ---------------------------------------------------------------------

document
  .getElementById("save-progress")
  .addEventListener("click", async () => {
    const entry = {
      session_id: sessionId,

      goal_percent_complete:
        parseInt(slider.value, 10),

      workout_done:
        document.getElementById(
          "workout-done"
        ).checked,

      meal_plan_followed:
        document.getElementById(
          "meal-followed"
        ).checked,

      mood_note:
        document.getElementById(
          "mood-note"
        ).value || null,
    };

    try {
      const res = await fetch(
        `${API_BASE}/api/progress`,
        {
          method: "POST",

          headers: {
            "Content-Type": "application/json",
          },

          body: JSON.stringify(entry),
        }
      );

      if (!res.ok) {
        throw new Error(
          `Progress request failed: ${res.status}`
        );
      }

      const data = await res.json();

      document.getElementById(
        "save-confirm"
      ).textContent =
        `Saved for ${data.date} ✓`;

      // Refresh progress history
      loadHistory();
    } catch (err) {
      console.error(
        "Progress save error:",
        err
      );

      document.getElementById(
        "save-confirm"
      ).textContent =
        "⚠️ Couldn't save. Try again.";
    }
  });

// ---------------------------------------------------------------------
// Load progress history
// ---------------------------------------------------------------------

async function loadHistory() {
  if (!sessionId) return;

  try {
    const res = await fetch(
      `${API_BASE}/api/progress/${sessionId}`
    );

    if (!res.ok) {
      throw new Error(
        `History request failed: ${res.status}`
      );
    }

    const data = await res.json();

    const list =
      document.getElementById(
        "history-list"
      );

    const dates =
      Object.keys(data).sort().reverse();

    // No history yet
    if (dates.length === 0) {
      list.innerHTML =
        `<li class="muted">
          No entries yet — log today's progress to start your streak.
        </li>`;

      return;
    }

    // Render history
    list.innerHTML = dates
      .map(
        (date) => `
          <li>
            <span>${date}</span>
            <span class="hist-pct">
              ${data[date].goal_percent_complete}%
            </span>
          </li>
        `
      )
      .join("");
  } catch (err) {
    console.error(
      "Could not load history:",
      err
    );
  }
}