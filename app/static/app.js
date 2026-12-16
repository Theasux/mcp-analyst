const API = "/api";
const state = {
  sessionId: null,
  sessions: [],
  samples: [],
  trace: [],
  streaming: false,
  runId: null,
};

const $ = (selector) => document.querySelector(selector);
const chatArea = $("#chatArea");
const messages = $("#messages");
const welcomePanel = $("#welcomePanel");
const messageInput = $("#messageInput");
const sendButton = $("#sendButton");
const sessionList = $("#sessionList");
const sampleList = $("#sampleList");
const traceList = $("#traceList");
const traceEmpty = $("#traceEmpty");
const tracePanel = $("#tracePanel");

function escapeHtml(value = "") {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
function inline(value) {
  return escapeHtml(value)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>");
}
function formatTime(value) {
  if (!value) return "";
  return new Intl.DateTimeFormat("zh-CN", { hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}
function shortTime(value) {
  if (!value) return "";
  const date = new Date(value);
  return date.toDateString() === new Date().toDateString()
    ? formatTime(value)
    : `${date.getMonth() + 1}/${date.getDate()}`;
}
function toast(message) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => element.classList.remove("show"), 2600);
}
async function request(path, options = {}) {
  const response = await fetch(`${API}${path}`, options);
  if (!response.ok) {
    let detail = `请求失败 (${response.status})`;
    try { detail = (await response.json()).detail || detail; } catch (_) {}
    throw new Error(detail);
  }
  if (response.status === 204) return null;
  return response.json();
}

async function checkHealth() {
  try {
    const health = await request("/health");
    $("#statusDot").classList.add("online");
    $("#statusText").textContent = health.llm_configured ? "DeepSeek + MCP" : "Demo + MCP";
    $("#modePill").textContent = health.llm_configured ? "DEEPSEEK / LIVE" : "LOCAL / DEMO";
    $("#toolCount").textContent = `${health.tools.length} tools · ${health.mcp_mode}`;
    return health;
  } catch (error) {
    $("#statusText").textContent = "服务不可用";
    toast(error.message);
    return null;
  }
}

async function loadSamples() {
  try {
    state.samples = await request("/sample-questions");
    sampleList.innerHTML = state.samples.map((item, index) =>
      `<button class="sample-item" data-sample-index="${index}">${escapeHtml(item.title)}</button>`
    ).join("");
    sampleList.querySelectorAll("[data-sample-index]").forEach((button) => {
      button.addEventListener("click", () => ask(state.samples[Number(button.dataset.sampleIndex)].question));
    });
    $("#welcomeSuggestions").innerHTML = state.samples.slice(0, 6).map((item, index) =>
      `<button class="suggestion-card" data-welcome-index="${index}">
        <span class="suggestion-number">0${index + 1}</span>
        <strong>${escapeHtml(item.title)}</strong>
        <small>${escapeHtml(item.question)}</small>
      </button>`
    ).join("");
    $("#welcomeSuggestions").querySelectorAll("[data-welcome-index]").forEach((button) => {
      button.addEventListener("click", () => ask(state.samples[Number(button.dataset.welcomeIndex)].question));
    });
  } catch (error) { toast(error.message); }
}

function renderSessions() {
  if (!state.sessions.length) {
    sessionList.innerHTML = '<div class="empty-side">还没有分析记录，发送第一个问题后会自动保存。</div>';
    return;
  }
  sessionList.innerHTML = state.sessions.map((session) =>
    `<button class="session-item ${session.id === state.sessionId ? "active" : ""}" data-session-id="${session.id}">
      <span class="session-title">${escapeHtml(session.title)}</span>
      <span class="session-time">${shortTime(session.updated_at)}</span>
    </button>`
  ).join("");
  sessionList.querySelectorAll("[data-session-id]").forEach((button) => {
    button.addEventListener("click", () => loadSession(button.dataset.sessionId));
  });
}
async function loadSessions() {
  try { state.sessions = await request("/sessions"); renderSessions(); }
  catch (error) { toast(error.message); }
}
async function loadSession(sessionId) {
  try {
    const detail = await request(`/sessions/${sessionId}`);
    state.sessionId = detail.id;
    state.runId = null;
    messages.innerHTML = "";
    chatArea.scrollTop = 0;
    welcomePanel.hidden = detail.messages.length > 0;
    $("#conversationTitle").textContent = detail.title;
    resetTrace();
    detail.messages.forEach((message) => createMessage(message.role, message.content, message.created_at, true));
    renderSessions();
    closeMobilePanels();
    scrollBottom();
  } catch (error) { toast(error.message); }
}
function newChat() {
  state.sessionId = null;
  state.runId = null;
  messages.innerHTML = "";
  welcomePanel.hidden = false;
  $("#conversationTitle").textContent = "新分析";
  resetTrace();
  renderSessions();
  closeMobilePanels();
  messageInput.focus();
}

function renderMarkdown(text = "") {
  const lines = String(text).split("\n");
  const output = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i += 1; continue; }
    if (line.startsWith("## ")) { output.push(`<h2>${inline(line.slice(3))}</h2>`); i += 1; continue; }
    if (line.startsWith("### ")) { output.push(`<h3>${inline(line.slice(4))}</h3>`); i += 1; continue; }
    if (line.trim().startsWith("|") && i + 1 < lines.length && /^\s*\|?[\s:|-]+\|/.test(lines[i + 1])) {
      const headers = splitTableRow(line);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(splitTableRow(lines[i]));
        i += 1;
      }
      output.push(`<div class="table-wrap"><table class="data-table"><thead><tr>${headers.map((cell) => `<th>${inline(cell)}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((cell) => `<td>${inline(cell)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
      continue;
    }
    if (/^[-*] /.test(line.trim())) {
      const items = [];
      while (i < lines.length && /^[-*] /.test(lines[i].trim())) { items.push(lines[i].trim().slice(2)); i += 1; }
      output.push(`<ul>${items.map((item) => `<li>${inline(item)}</li>`).join("")}</ul>`);
      continue;
    }
    const paragraph = [line.trim()];
    i += 1;
    while (i < lines.length && lines[i].trim() && !lines[i].startsWith("#") && !/^[-*] /.test(lines[i].trim()) && !lines[i].trim().startsWith("|")) {
      paragraph.push(lines[i].trim()); i += 1;
    }
    output.push(`<p>${inline(paragraph.join(" "))}</p>`);
  }
  return output.join("");
}
function splitTableRow(line) {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

function createMessage(role, content, createdAt = null, rendered = false) {
  welcomePanel.hidden = true;
  const article = document.createElement("article");
  article.className = `message ${role}`;
  const isAssistant = role === "assistant";
  article.innerHTML = `
    <div class="avatar">${isAssistant ? "M" : "YOU"}</div>
    <div>
      <div class="message-meta"><span class="message-author">${isAssistant ? "MCP Analyst" : "你"}</span><span class="message-time">${formatTime(createdAt || new Date().toISOString())}</span></div>
      <div class="message-content"></div>
      <div class="artifact-grid"></div>
    </div>`;
  const contentNode = article.querySelector(".message-content");
  contentNode.innerHTML = isAssistant && rendered ? renderMarkdown(content) : escapeHtml(content);
  messages.appendChild(article);
  scrollBottom();
  return { article, contentNode, artifacts: article.querySelector(".artifact-grid") };
}
function scrollBottom() {
  requestAnimationFrame(() => { chatArea.scrollTop = chatArea.scrollHeight; });
}

function resetTrace() {
  state.trace = [];
  traceList.innerHTML = "";
  traceEmpty.hidden = false;
}
function addTraceStart(data) {
  state.trace.push({ ...data, status: "running", result: "", duration_ms: null });
  renderTrace();
}
function addTraceResult(data) {
  const step = state.trace.find((item) => item.sequence === data.sequence);
  if (step) Object.assign(step, data);
  renderTrace();
}
function renderTrace() {
  traceEmpty.hidden = state.trace.length > 0;
  traceList.innerHTML = state.trace.map((step) => `
    <article class="trace-step ${step.status === "running" ? "running" : ""} ${step.status === "error" ? "error" : ""}">
      <span class="trace-index">${String(step.sequence).padStart(2, "0")}</span>
      <div class="trace-step-top"><strong>${escapeHtml(step.tool_name)}</strong><span class="trace-duration">${step.duration_ms == null ? "running" : `${step.duration_ms} ms`}</span></div>
      <details>
        <summary>${step.status === "running" ? "正在调用" : step.status === "error" ? "查看错误" : "查看参数与结果"}</summary>
        <pre class="trace-code">arguments\n${escapeHtml(JSON.stringify(step.arguments || {}, null, 2))}\n\nresult\n${escapeHtml(step.result || "等待返回…")}</pre>
      </details>
    </article>`).join("");
}

function renderToolArtifact(container, toolName, resultText) {
  let data;
  try { data = JSON.parse(resultText); } catch (_) { return; }
  if (toolName === "run_readonly_sql" && data.columns && data.rows) {
    const table = document.createElement("div");
    table.className = "artifact-card";
    table.innerHTML = `<div class="artifact-title">Query Result · ${data.row_count || 0} rows</div>
      <div class="table-wrap"><table class="data-table"><thead><tr>${data.columns.map((column) => `<th>${escapeHtml(column)}</th>`).join("")}</tr></thead>
      <tbody>${data.rows.map((row) => `<tr>${data.columns.map((column) => `<td>${escapeHtml(row[column])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
    container.appendChild(table);
  }
  if (toolName === "build_chart_spec" && Array.isArray(data.labels) && Array.isArray(data.values)) {
    const max = Math.max(...data.values.map(Number), 1);
    const card = document.createElement("div");
    card.className = "artifact-card";
    card.innerHTML = `<div class="artifact-title">${escapeHtml(data.title || "Chart")} · ${escapeHtml(data.type || "bar")}</div>
      <div class="chart-wrap"><div class="chart-bars">${data.labels.map((label, index) => {
        const value = Number(data.values[index] || 0);
        const height = Math.max(3, Math.round((value / max) * 100));
        return `<div class="chart-bar-item"><b>${value >= 1000 ? (value / 1000).toFixed(0) + "k" : value}</b><div class="chart-bar" style="height:${height}%"></div><label title="${escapeHtml(label)}">${escapeHtml(label)}</label></div>`;
      }).join("")}</div></div>`;
    container.appendChild(card);
  }
}

async function ask(text) {
  const question = String(text || "").trim();
  if (!question || state.streaming) return;
  state.streaming = true;
  sendButton.disabled = true;
  messageInput.value = "";
  resizeTextarea();
  resetTrace();
  tracePanel.classList.add("open");
  createMessage("user", question);
  const assistant = createMessage("assistant", "", null, false);
  assistant.contentNode.innerHTML = '<span class="typing"><span></span><span></span><span></span></span>';
  let answer = "";

  try {
    const response = await fetch(`${API}/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: question, session_id: state.sessionId }),
    });
    if (!response.ok || !response.body) {
      let detail = "分析请求失败";
      try { detail = (await response.json()).detail || detail; } catch (_) {}
      throw new Error(detail);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let firstDelta = true;
    const handleBlock = (block) => {
      let event = "message";
      let dataText = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        if (line.startsWith("data:")) dataText += line.slice(5).trim();
      }
      if (!dataText) return;
      const data = JSON.parse(dataText);
      if (event === "session") {
        state.sessionId = data.session_id;
      } else if (event === "run") {
        state.runId = data.run_id;
      } else if (event === "tool_start") {
        addTraceStart(data);
      } else if (event === "tool_result") {
        addTraceResult(data);
        if (data.status === "success" && ["run_readonly_sql", "build_chart_spec"].includes(data.tool_name)) {
          renderToolArtifact(assistant.artifacts, data.tool_name, data.result);
        }
      } else if (event === "delta") {
        if (firstDelta) { assistant.contentNode.textContent = ""; firstDelta = false; }
        answer += data.content || "";
        assistant.contentNode.textContent = answer;
        scrollBottom();
      } else if (event === "error") {
        throw new Error(data.message || "分析失败");
      } else if (event === "done") {
        assistant.contentNode.innerHTML = renderMarkdown(answer);
        scrollBottom();
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";
      blocks.forEach(handleBlock);
    }
    if (buffer.trim()) handleBlock(buffer);
    if (answer) assistant.contentNode.innerHTML = renderMarkdown(answer);
    await loadSessions();
    const current = state.sessions.find((session) => session.id === state.sessionId);
    if (current) $("#conversationTitle").textContent = current.title;
  } catch (error) {
    assistant.contentNode.textContent = `分析失败：${error.message}`;
    toast(error.message);
  } finally {
    state.streaming = false;
    sendButton.disabled = false;
    messageInput.focus();
  }
}

function resizeTextarea() {
  messageInput.style.height = "auto";
  messageInput.style.height = `${Math.min(messageInput.scrollHeight, 160)}px`;
}
function closeMobilePanels() {
  $("#sidebar").classList.remove("open");
  tracePanel.classList.remove("open");
}

$("#chatForm").addEventListener("submit", (event) => {
  event.preventDefault();
  ask(messageInput.value);
});
messageInput.addEventListener("input", resizeTextarea);
messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    ask(messageInput.value);
  }
});
$("#newChatButton").addEventListener("click", newChat);
$("#menuButton").addEventListener("click", () => $("#sidebar").classList.add("open"));
$("#traceToggle").addEventListener("click", () => tracePanel.classList.toggle("open"));
$("#closeTraceButton").addEventListener("click", () => tracePanel.classList.remove("open"));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeMobilePanels();
});

async function initialize() {
  await checkHealth();
  await Promise.all([loadSessions(), loadSamples()]);
  messageInput.focus();
}
initialize();
