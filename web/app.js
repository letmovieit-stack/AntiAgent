/**
 * AntiAgent Chat UI — Client-side JavaScript
 * Handles chat messaging, navigation, tool listing, task polling, and health checks.
 */

const API = window.location.origin + "/api";

// ── DOM Elements ────────────────────────────────────────────
const messagesEl = document.getElementById("messages");
const inputEl = document.getElementById("messageInput");
const sendBtn = document.getElementById("sendBtn");
const clearBtn = document.getElementById("clearChat");
const statusDot = document.getElementById("statusDot");
const statusText = document.getElementById("statusText");
const toolsList = document.getElementById("toolsList");
const tasksList = document.getElementById("tasksList");

// ── Navigation ──────────────────────────────────────────────
let _tasksAutoRefresh = null;

document.querySelectorAll(".nav-item").forEach((item) => {
    item.addEventListener("click", (e) => {
        e.preventDefault();
        const view = item.dataset.view;
        // Update nav
        document.querySelectorAll(".nav-item").forEach((n) => n.classList.remove("active"));
        item.classList.add("active");
        // Update views
        document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
        document.getElementById(view + "View").classList.add("active");
        // Load data for the view
        if (view === "tools") loadTools();
        if (view === "tasks") {
            loadTasks();
            // Auto-refresh tasks every 5 seconds while visible
            clearInterval(_tasksAutoRefresh);
            _tasksAutoRefresh = setInterval(loadTasks, 5000);
        } else {
            clearInterval(_tasksAutoRefresh);
            _tasksAutoRefresh = null;
        }
    });
});

// ── Chat ────────────────────────────────────────────────────
sendBtn.addEventListener("click", sendMessage);

inputEl.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
});

// Auto-resize textarea
inputEl.addEventListener("input", () => {
    inputEl.style.height = "auto";
    inputEl.style.height = Math.min(inputEl.scrollHeight, 120) + "px";
});

clearBtn.addEventListener("click", () => {
    messagesEl.innerHTML = "";
    addMessage(
        "system",
        '<p>Chat cleared. How can I help you?</p>'
    );
});

async function sendMessage() {
    const text = inputEl.value.trim();
    if (!text) return;

    // Show user message
    addMessage("user", escapeHtml(text));
    inputEl.value = "";
    inputEl.style.height = "auto";

    // Show typing indicator
    const typing = showTyping();

    // Disable input
    sendBtn.disabled = true;

    try {
        const res = await fetch(API + "/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ message: text }),
        });

        removeTyping(typing);

        if (!res.ok) {
            const err = await res.json().catch(() => ({ detail: "Server error" }));
            addMessage("assistant", `<p style="color: var(--danger);">Error: ${escapeHtml(err.detail || "Unknown error")}</p>`);
            return;
        }

        const data = await res.json();

        // If we got a task_id, show a task tracker and poll for completion
        if (data.task_id) {
            showTaskTracker(data.task_id, data.tool_calls, data.message);
        } else {
            // Direct response — show immediately
            let html = "";

            // Tool call badges
            if (data.tool_calls && data.tool_calls.length > 0) {
                html += '<div style="margin-bottom: 8px;">';
                for (const tc of data.tool_calls) {
                    html += `<span class="tool-badge">🔧 ${escapeHtml(tc.tool)}</span>`;
                }
                html += "</div>";
            }

            // Message text
            html += `<p>${formatMessage(data.message)}</p>`;
            addMessage("assistant", html);
        }
    } catch (err) {
        removeTyping(typing);
        addMessage(
            "assistant",
            `<p style="color: var(--danger);">Connection error: ${escapeHtml(err.message)}</p>`
        );
    } finally {
        sendBtn.disabled = false;
        inputEl.focus();
    }
}

// ── Task Tracker (inline in chat) ───────────────────────────

function showTaskTracker(taskId, toolCalls, initialMessage) {
    const div = document.createElement("div");
    div.className = "message assistant";
    div.id = `task-tracker-${taskId}`;

    let toolBadges = "";
    if (toolCalls && toolCalls.length > 0) {
        toolBadges = '<div style="margin-bottom: 8px;">';
        for (const tc of toolCalls) {
            toolBadges += `<span class="tool-badge">🔧 ${escapeHtml(tc.tool)}</span>`;
        }
        toolBadges += "</div>";
    }

    div.innerHTML = `
        <div class="message-content">
            ${toolBadges}
            <div class="task-tracker">
                <div class="task-tracker-header">
                    <span class="task-spinner"></span>
                    <span class="task-tracker-status">Processing...</span>
                </div>
                <p class="task-tracker-message">${escapeHtml(initialMessage)}</p>
                <span class="task-tracker-id">${escapeHtml(taskId)}</span>
            </div>
        </div>`;
    messagesEl.appendChild(div);
    messagesEl.scrollTop = messagesEl.scrollHeight;

    // Start polling
    pollTask(taskId, div);
}

async function pollTask(taskId, trackerDiv) {
    const statusEl = trackerDiv.querySelector(".task-tracker-status");
    const messageEl = trackerDiv.querySelector(".task-tracker-message");
    const spinnerEl = trackerDiv.querySelector(".task-spinner");

    const poll = setInterval(async () => {
        try {
            const res = await fetch(`${API}/tasks/${taskId}`);
            if (!res.ok) {
                clearInterval(poll);
                statusEl.textContent = "Error fetching status";
                spinnerEl.style.display = "none";
                return;
            }

            const task = await res.json();
            statusEl.textContent = task.status;

            if (task.progress) {
                messageEl.textContent = task.progress;
            }

            if (task.status === "completed") {
                clearInterval(poll);
                spinnerEl.style.display = "none";
                statusEl.classList.add("done");

                // Show the result
                let resultText = "";
                if (task.result && task.result.message) {
                    resultText = task.result.message;
                } else if (task.result) {
                    resultText = typeof task.result === "string" ? task.result : JSON.stringify(task.result);
                }
                messageEl.innerHTML = formatMessage(resultText || "Task completed.");
            } else if (task.status === "failed") {
                clearInterval(poll);
                spinnerEl.style.display = "none";
                statusEl.classList.add("error");
                messageEl.textContent = task.error || "Task failed.";
                messageEl.style.color = "var(--danger)";
            } else if (task.status === "cancelled") {
                clearInterval(poll);
                spinnerEl.style.display = "none";
                statusEl.textContent = "Cancelled";
            }
        } catch {
            // Network error, keep polling
        }
    }, 2000);
}

function addMessage(role, contentHtml) {
    const div = document.createElement("div");
    div.className = `message ${role}`;
    div.innerHTML = `<div class="message-content">${contentHtml}</div>`;
    messagesEl.appendChild(div);
    messagesEl.scrollTop = messagesEl.scrollHeight;
}

function showTyping() {
    const div = document.createElement("div");
    div.className = "message assistant";
    div.innerHTML = `<div class="typing-indicator"><span></span><span></span><span></span></div>`;
    messagesEl.appendChild(div);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return div;
}

function removeTyping(el) {
    if (el && el.parentNode) el.parentNode.removeChild(el);
}

// ── Tools View ──────────────────────────────────────────────
async function loadTools() {
    try {
        const res = await fetch(API + "/tools");
        const tools = await res.json();

        if (tools.length === 0) {
            toolsList.innerHTML = '<p class="loading">No tools registered.</p>';
            return;
        }

        toolsList.innerHTML = tools
            .map(
                (t) => `
            <div class="tool-card">
                <h3>${escapeHtml(t.name)}</h3>
                <p>${escapeHtml(t.description)}</p>
            </div>`
            )
            .join("");
    } catch {
        toolsList.innerHTML = '<p class="loading">Failed to load tools.</p>';
    }
}

// ── Tasks View ──────────────────────────────────────────────
async function loadTasks() {
    try {
        const res = await fetch(API + "/tasks");
        const tasks = await res.json();

        if (tasks.length === 0) {
            tasksList.innerHTML = '<p class="loading">No tasks yet.</p>';
            return;
        }

        tasksList.innerHTML = tasks
            .map(
                (t) => `
            <div class="task-card">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                    <span style="font-size: 12px; color: var(--text-muted); font-family: monospace;">${escapeHtml(t.task_id)}</span>
                    <span class="task-status ${t.status}">${escapeHtml(t.status)}</span>
                </div>
                ${t.user_message ? `<p style="font-size: 13px; color: var(--text-primary); margin-bottom: 4px;">${escapeHtml(t.user_message.substring(0, 100))}</p>` : ""}
                ${t.progress ? `<p style="font-size: 13px; color: var(--text-secondary);">${escapeHtml(t.progress)}</p>` : ""}
                ${t.error ? `<p style="font-size: 13px; color: var(--danger);">${escapeHtml(t.error)}</p>` : ""}
            </div>`
            )
            .join("");
    } catch {
        tasksList.innerHTML = '<p class="loading">Failed to load tasks.</p>';
    }
}

// ── Health Check ────────────────────────────────────────────
async function checkHealth() {
    try {
        const res = await fetch(API + "/health");
        const data = await res.json();

        if (data.ollama === "connected") {
            statusDot.className = "status-dot connected";
            statusText.textContent = "Ollama OK";
        } else {
            statusDot.className = "status-dot disconnected";
            statusText.textContent = "Ollama off";
        }
    } catch {
        statusDot.className = "status-dot disconnected";
        statusText.textContent = "Server off";
    }
}

// Poll health every 30 seconds
checkHealth();
setInterval(checkHealth, 30000);

// ── Utilities ───────────────────────────────────────────────
function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
}

function formatMessage(text) {
    // Convert newlines to <br>, basic formatting
    return escapeHtml(text).replace(/\n/g, "<br>");
}
