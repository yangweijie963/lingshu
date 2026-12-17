(() => {
  const state = {
    token: "",
    threadId: null,
    lastEventId: 0,
    polling: false,
    status: null,
    connection: null,
    pendingApprovalId: null,
    pendingApprovalReason: "",
    listTimer: null,
    threadStatus: "",
    diffFiles: [],
    selectedDiffPath: null,
    diffRefreshInflight: false,
    diffRefreshPending: false,
    threadsCache: [],
    composing: false,
    streamNode: null,
    streamText: "",
  };

  const el = {
    topMeta: document.getElementById("top-meta"),
    workdirInput: document.getElementById("workdir-input"),
    workdirLabel: document.getElementById("workdir-label"),
    threadList: document.getElementById("thread-list"),
    threadTitle: document.getElementById("thread-title"),
    threadStatus: document.getElementById("thread-status"),
    mainBody: document.getElementById("main-body"),
    mainColumn: document.querySelector(".main-column"),
    chatLog: document.getElementById("chat-log"),
    reviewLog: document.getElementById("review-log"),
    chatInput: document.getElementById("chat-input"),
    btnSend: document.getElementById("btn-send"),
    chatForm: document.getElementById("chat-form"),
    btnNew: document.getElementById("btn-new-thread"),
    btnWorkdir: document.getElementById("btn-workdir"),
    btnConnection: document.getElementById("btn-connection"),
    btnInterrupt: document.getElementById("btn-interrupt"),
    btnRefreshDiff: document.getElementById("btn-refresh-diff"),
    diffFileList: document.getElementById("diff-file-list"),
    diffEmpty: document.getElementById("diff-empty"),
    diffError: document.getElementById("diff-error"),
    diffView: document.getElementById("diff-view"),
    diffViewPath: document.getElementById("diff-view-path"),
    diffViewBody: document.getElementById("diff-view-body"),
    btnDiffClose: document.getElementById("btn-diff-close"),
    connectionDialog: document.getElementById("connection-dialog"),
    approvalDialog: document.getElementById("approval-dialog"),
    approvalReason: document.getElementById("approval-reason"),
    btnApprove: document.getElementById("btn-approve"),
    btnReject: document.getElementById("btn-reject"),
    approvalBanner: document.getElementById("approval-banner"),
    btnReopenApproval: document.getElementById("btn-reopen-approval"),
    truncateBanner: document.getElementById("truncate-banner"),
    qrcode: document.getElementById("qrcode"),
    connHost: document.getElementById("conn-host"),
    connPort: document.getElementById("conn-port"),
    connInvite: document.getElementById("conn-invite"),
    connUri: document.getElementById("conn-uri"),
    connHint: document.getElementById("conn-hint"),
    emptyState: document.getElementById("empty-state"),
    emptyTitle: document.getElementById("empty-title"),
    projectName: document.getElementById("project-name"),
    projectRow: document.getElementById("project-row"),
    workdirEditor: document.getElementById("workdir-editor"),
    btnShowWorkdir: document.getElementById("btn-show-workdir"),
    btnToggleSidebar: document.getElementById("btn-toggle-sidebar"),
    btnToggleReview: document.getElementById("btn-toggle-review"),
    btnCloseReview: document.getElementById("btn-close-review"),
    reviewSummary: document.getElementById("review-summary"),
    diffViewStats: document.getElementById("diff-view-stats"),
    modelSelect: document.getElementById("model-select"),
    composerProject: document.getElementById("composer-project"),
    composerHint: document.getElementById("composer-hint"),
  };

  const KIND_LABEL = {
    user: "用户",
    assistant: "助手",
    delta: "输出",
    tool: "工具调用",
    tool_result: "工具结果",
    approval: "待批准",
    approval_resolved: "审批结果",
    done: "完成",
    error: "错误",
    interrupted: "已中断",
    notice: "提示",
  };

  const STATUS_LABEL = {
    untracked: "新文件",
    added: "新增",
    modified: "修改",
    deleted: "删除",
    renamed: "重命名",
  };

  const MODEL_PRESETS = ["deepseek-chat", "deepseek-reasoner", "gpt-4o", "gpt-4.1"];

  async function api(path, options = {}) {
    const headers = Object.assign(
      { "Content-Type": "application/json" },
      options.headers || {}
    );
    if (state.token) headers["X-Lingshu-Token"] = state.token;
    const res = await fetch(path, { ...options, headers, credentials: "same-origin" });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || `请求失败 (${res.status})`);
    }
    return data;
  }

  function statusLabel(status) {
    return (
      {
        idle: "空闲",
        running: "运行中",
        waiting_approval: "待批准",
        error: "错误",
      }[status] || status || ""
    );
  }

  function projectNameFromPath(workdir) {
    const raw = String(workdir || "").replace(/[\\/]+$/, "");
    if (!raw) return "项目";
    const parts = raw.split(/[\\/]/).filter(Boolean);
    return parts[parts.length - 1] || raw;
  }

  function relativeTime(iso) {
    if (!iso) return "";
    const t = Date.parse(iso);
    if (Number.isNaN(t)) return "";
    const sec = Math.max(0, Math.floor((Date.now() - t) / 1000));
    if (sec < 45) return "刚刚";
    if (sec < 3600) return `${Math.floor(sec / 60)} 分钟`;
    if (sec < 86400) return `${Math.floor(sec / 3600)} 小时`;
    const days = Math.floor(sec / 86400);
    return `${days} 天`;
  }

  function countDiffStats(diffText) {
    let plus = 0;
    let minus = 0;
    for (const line of String(diffText || "").split("\n")) {
      if (line.startsWith("+") && !line.startsWith("+++")) plus += 1;
      else if (line.startsWith("-") && !line.startsWith("---")) minus += 1;
    }
    return { plus, minus };
  }

  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderMarkdown(text) {
    const src = String(text || "");
    const blocks = [];
    let i = 0;
    const replaced = src.replace(/```([^\n`]*)\n?([\s\S]*?)```/g, (_m, lang, code) => {
      const key = `@@BLOCK${i++}@@`;
      blocks.push({ key, lang: String(lang || "").trim(), code: String(code || "").replace(/\n$/, "") });
      return key;
    });
    let html = escapeHtml(replaced);
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
    html = html
      .split(/\n\n+/)
      .map((para) => {
        const lines = para.split("\n");
        if (lines.every((l) => /^[-*]\s+/.test(l))) {
          return `<ul>${lines.map((l) => `<li>${l.replace(/^[-*]\s+/, "")}</li>`).join("")}</ul>`;
        }
        return `<p>${lines.join("<br>")}</p>`;
      })
      .join("");
    for (const b of blocks) {
      const head = `<div class="code-head"><span>${escapeHtml(b.lang || "code")}</span><button type="button" class="code-copy" data-copy="1">复制</button></div>`;
      const block = `<pre class="code-block">${head}<code>${escapeHtml(b.code)}</code></pre>`;
      html = html.split(b.key).join(block);
    }
    return html;
  }

  function payloadText(payload) {
    if (!payload || typeof payload !== "object") return String(payload || "");
    if (payload.text != null) return String(payload.text);
    if (payload.message != null) return String(payload.message);
    if (payload.reason != null) return String(payload.reason);
    if (payload.name != null) {
      const body = payload.preview || payload.output || "";
      return `${payload.name}: ${body}`;
    }
    if (payload.allowed != null) return payload.allowed ? "已批准" : "已拒绝";
    return JSON.stringify(payload, null, 2);
  }

  function toolFoldLabel(kind, payload) {
    const name = (payload && payload.name) || "命令";
    if (kind === "tool") return `运行 ${name}`;
    if (kind === "tool_result") return `已运行 ${name}`;
    return KIND_LABEL[kind] || kind;
  }

  function scrollChatToBottom() {
    const body = el.mainBody;
    if (body) body.scrollTop = body.scrollHeight;
  }

  function bindMarkdownCopy(wrap, fallbackText) {
    wrap.addEventListener("click", (ev) => {
      const btn = ev.target.closest("[data-copy]");
      if (!btn) return;
      const code = btn.parentElement && btn.parentElement.nextElementSibling;
      const value = code ? code.textContent : fallbackText;
      if (navigator.clipboard && value) {
        navigator.clipboard.writeText(value).catch(() => {});
      }
    });
  }

  function setMarkdownBody(node, text) {
    let wrap = node.querySelector(".md-body");
    if (!wrap) {
      const old = node.querySelector("pre");
      if (old) old.remove();
      wrap = document.createElement("div");
      wrap.className = "md-body";
      node.appendChild(wrap);
      bindMarkdownCopy(wrap, text);
    }
    wrap.innerHTML = renderMarkdown(text);
  }

  function appendEvent(target, event) {
    const node = document.createElement("div");
    const kindName = event.kind || "";
    node.className = `event ${kindName}`;
    const kind = document.createElement("div");
    kind.className = "kind";
    if (kindName === "tool" || kindName === "tool_result") {
      kind.textContent = toolFoldLabel(kindName, event.payload);
      node.classList.add("collapsed");
      kind.style.cursor = "pointer";
      kind.addEventListener("click", () => node.classList.toggle("collapsed"));
    } else {
      kind.textContent = KIND_LABEL[kindName] || kindName;
    }
    const body = document.createElement("pre");
    const text = payloadText(event.payload);
    if (kindName === "assistant" || kindName === "delta") {
      const wrap = document.createElement("div");
      wrap.className = "md-body";
      wrap.innerHTML = renderMarkdown(text);
      bindMarkdownCopy(wrap, text);
      node.appendChild(kind);
      node.appendChild(wrap);
    } else {
      body.textContent = text;
      node.appendChild(kind);
      node.appendChild(body);
    }
    target.appendChild(node);
    if (target === el.chatLog) scrollChatToBottom();
  }

  function isSuccessfulDone(payload) {
    if (!payload || typeof payload !== "object") return true;
    if (payload.ok === false) return false;
    if (payload.error) return false;
    return true;
  }

  function appendChatEvent(event) {
    const kindName = event.kind || "";
    // 成功完成只更新状态栏，不在对话流里刷 {"ok": true}
    if (kindName === "done" && isSuccessfulDone(event.payload)) {
      return;
    }
    // 流式 delta 合并到同一气泡；最终 assistant 只刷新该气泡，避免双份回复
    if (kindName === "delta") {
      const piece =
        event.payload && event.payload.text != null
          ? String(event.payload.text)
          : payloadText(event.payload);
      if (!state.streamNode) {
        state.streamNode = document.createElement("div");
        state.streamNode.className = "event assistant streaming";
        const kind = document.createElement("div");
        kind.className = "kind";
        kind.textContent = KIND_LABEL.assistant;
        state.streamNode.appendChild(kind);
        el.chatLog.appendChild(state.streamNode);
        state.streamText = "";
      }
      state.streamText += piece;
      setMarkdownBody(state.streamNode, state.streamText);
      scrollChatToBottom();
      return;
    }
    if (kindName === "assistant") {
      const text = payloadText(event.payload);
      if (state.streamNode) {
        setMarkdownBody(state.streamNode, text);
        state.streamNode.classList.remove("streaming");
        state.streamNode = null;
        state.streamText = "";
        scrollChatToBottom();
        return;
      }
      appendEvent(el.chatLog, event);
      return;
    }
    appendEvent(el.chatLog, event);
  }

  function updateEmptyState() {
    const hasThread = Boolean(state.threadId);
    const hasEvents = el.chatLog.children.length > 0;
    const showEmpty = !hasThread || !hasEvents;
    if (el.emptyState) el.emptyState.hidden = !showEmpty;
    el.chatLog.hidden = showEmpty;
    if (el.mainColumn) el.mainColumn.classList.toggle("is-empty", showEmpty);
    const name = projectNameFromPath(state.status && state.status.workdir);
    if (el.emptyTitle) {
      el.emptyTitle.textContent = hasThread
        ? `要在 ${name} 中构建什么？`
        : "我们该做什么？";
    }
  }

  function renderThreads(threads) {
    state.threadsCache = threads || [];
    el.threadList.innerHTML = "";
    if (!threads.length) {
      const empty = document.createElement("li");
      empty.innerHTML = '<div class="title">暂无会话</div><div class="meta">点击「新建会话」开始</div>';
      el.threadList.appendChild(empty);
      return;
    }
    for (const t of threads) {
      const li = document.createElement("li");
      if (t.id === state.threadId) li.classList.add("active");
      const dot = document.createElement("span");
      dot.className = `status-dot ${t.status || ""}`;
      const title = document.createElement("div");
      title.className = "title";
      title.textContent = t.title || "会话";
      const meta = document.createElement("div");
      meta.className = "meta";
      meta.textContent = relativeTime(t.created_at) || statusLabel(t.status);
      li.appendChild(dot);
      li.appendChild(title);
      li.appendChild(meta);
      li.addEventListener("click", () => selectThread(t.id));
      el.threadList.appendChild(li);
    }
  }

  function setComposerEnabled(on) {
    el.chatInput.disabled = !on;
    el.btnSend.disabled = !on;
    if (el.modelSelect) el.modelSelect.disabled = !on || state.threadStatus === "running";
  }

  function setThreadStatus(status) {
    state.threadStatus = status || "";
    el.threadStatus.textContent = statusLabel(status);
    el.threadStatus.className = `badge ${status || ""}`;
    const busy = status === "running" || status === "waiting_approval";
    if (el.btnInterrupt) {
      el.btnInterrupt.hidden = !(state.threadId && busy);
    }
    const canType = true;
    setComposerEnabled(canType);
    if (el.composerHint) {
      if (status === "running") {
        el.composerHint.textContent = "任务进行中，可先中断后再发送";
      } else if (status === "waiting_approval") {
        el.composerHint.textContent = "等待批准危险命令";
      } else {
        el.composerHint.textContent = "";
      }
    }
    if (el.modelSelect) {
      el.modelSelect.disabled = status === "running";
    }
  }

  function updateApprovalBanner() {
    if (!el.approvalBanner) return;
    if (state.pendingApprovalId) {
      el.approvalBanner.hidden = false;
      el.approvalBanner.querySelector(".text").textContent = "有 1 条待审批";
    } else {
      el.approvalBanner.hidden = true;
    }
  }

  function showTruncationNotice(beforeId) {
    if (el.truncateBanner) {
      el.truncateBanner.hidden = false;
      el.truncateBanner.textContent = `较早的事件已截断（截断点 id=${beforeId}），界面只显示较新记录。`;
    }
    appendEvent(el.chatLog, {
      kind: "notice",
      payload: { message: `较早的事件已截断（截断点 id=${beforeId}）` },
    });
    updateEmptyState();
  }

  function renderDiffLines(text) {
    el.diffViewBody.innerHTML = "";
    const lines = String(text || "").split("\n");
    for (const line of lines) {
      const span = document.createElement("div");
      span.className = "diff-line";
      if (line.startsWith("+") && !line.startsWith("+++")) span.classList.add("diff-line-add");
      else if (line.startsWith("-") && !line.startsWith("---")) span.classList.add("diff-line-del");
      else if (line.startsWith("@@")) span.classList.add("diff-line-hunk");
      span.textContent = line || " ";
      el.diffViewBody.appendChild(span);
    }
  }

  function showDiffFile(path) {
    const file = state.diffFiles.find((f) => f.path === path);
    state.selectedDiffPath = path;
    for (const li of el.diffFileList.querySelectorAll("li")) {
      li.classList.toggle("active", li.dataset.path === path);
    }
    if (!file) {
      el.diffView.hidden = true;
      return;
    }
    el.diffView.hidden = false;
    el.diffViewPath.textContent = file.path;
    const stats = countDiffStats(file.diff || "");
    if (el.diffViewStats) {
      el.diffViewStats.textContent = ` +${stats.plus} −${stats.minus}`;
    }
    renderDiffLines(file.diff || "（无 diff 内容）");
  }

  function updateReviewSummary(files) {
    let plus = 0;
    let minus = 0;
    for (const f of files) {
      const s = countDiffStats(f.diff || "");
      plus += s.plus;
      minus += s.minus;
    }
    if (el.reviewSummary) {
      el.reviewSummary.textContent = files.length
        ? `${files.length} 个文件  +${plus} −${minus}`
        : "";
    }
    if (el.btnToggleReview) {
      el.btnToggleReview.textContent = files.length ? `审阅 · ${files.length}` : "审阅";
    }
  }

  function renderDiffList(payload) {
    const files = payload.files || [];
    state.diffFiles = files;
    el.diffFileList.innerHTML = "";
    if (payload.error) {
      el.diffError.hidden = false;
      el.diffError.textContent = payload.error;
    } else {
      el.diffError.hidden = true;
      el.diffError.textContent = "";
    }
    el.diffEmpty.hidden = files.length > 0;
    updateReviewSummary(files);
    if (!files.length) {
      el.diffView.hidden = true;
      state.selectedDiffPath = null;
      return;
    }
    for (const file of files) {
      const li = document.createElement("li");
      li.dataset.path = file.path;
      if (file.path === state.selectedDiffPath) li.classList.add("active");
      const path = document.createElement("span");
      path.className = "path";
      path.textContent = file.path;
      const tag = document.createElement("span");
      tag.className = `tag ${file.status || ""}`;
      tag.textContent = STATUS_LABEL[file.status] || file.status || "改动";
      const stat = document.createElement("span");
      stat.className = "stat";
      const s = countDiffStats(file.diff || "");
      stat.innerHTML = `<span class="plus">+${s.plus}</span> <span class="minus">−${s.minus}</span>`;
      li.appendChild(path);
      li.appendChild(tag);
      li.appendChild(stat);
      li.addEventListener("click", () => showDiffFile(file.path));
      el.diffFileList.appendChild(li);
    }
    if (state.selectedDiffPath && files.some((f) => f.path === state.selectedDiffPath)) {
      showDiffFile(state.selectedDiffPath);
    } else {
      el.diffView.hidden = true;
      state.selectedDiffPath = null;
    }
  }

  async function refreshDiff() {
    // 并发防重入：进行中的请求只记 pending，结束后最多再补刷一次
    if (state.diffRefreshInflight) {
      state.diffRefreshPending = true;
      return;
    }
    state.diffRefreshInflight = true;
    try {
      do {
        state.diffRefreshPending = false;
        try {
          const data = await api("/v1/workspace/diff");
          renderDiffList(data);
        } catch (err) {
          el.diffError.hidden = false;
          el.diffError.textContent = err.message || "加载改动失败";
        }
      } while (state.diffRefreshPending);
    } finally {
      state.diffRefreshInflight = false;
    }
  }

  function fillModelSelect(current) {
    if (!el.modelSelect) return;
    const cur = String(current || "").trim();
    const options = [];
    if (cur) options.push(cur);
    for (const m of MODEL_PRESETS) {
      if (!options.includes(m)) options.push(m);
    }
    options.push("__custom__");
    el.modelSelect.innerHTML = "";
    for (const m of options) {
      const opt = document.createElement("option");
      if (m === "__custom__") {
        opt.value = "__custom__";
        opt.textContent = "自定义…";
      } else {
        opt.value = m;
        opt.textContent = m;
      }
      el.modelSelect.appendChild(opt);
    }
    el.modelSelect.value = cur || options[0];
  }

  async function bootstrap() {
    const boot = await api("/v1/desktop/bootstrap");
    state.token = boot.token;
    await refreshStatus();
    await refreshThreads();
    await refreshConnection();
    await refreshDiff();
    updateEmptyState();
    setComposerEnabled(true);
    if (!state.listTimer) {
      state.listTimer = setInterval(() => {
        refreshThreads().catch(() => {});
      }, 3000);
    }
  }

  async function refreshStatus() {
    state.status = await api("/v1/status");
    const s = state.status;
    const mockTag = s.mock ? "（mock）" : "";
    // 用 NBSP 绑住「N 台」，避免窄侧栏把「台」挤成孤字换行
    el.topMeta.textContent = `模型 ${s.model}${mockTag} · 密钥 ${
      s.has_api_key ? "已配置" : "未配置"
    } · 手机 ${s.device_count}\u00a0台`;
    el.workdirInput.value = s.workdir || "";
    el.workdirLabel.textContent = `工作目录 · ${s.workdir || ""}`;
    const name = projectNameFromPath(s.workdir);
    if (el.projectName) el.projectName.textContent = name;
    if (el.projectRow) el.projectRow.title = s.workdir || "";
    if (el.composerProject) {
      el.composerProject.textContent = `📁 ${name}`;
      el.composerProject.title = s.workdir || "";
    }
    fillModelSelect(s.model);
    updateEmptyState();
  }

  async function refreshThreads() {
    const data = await api("/v1/threads");
    renderThreads(data.threads || []);
    if (state.threadId) {
      const current = (data.threads || []).find((t) => t.id === state.threadId);
      if (current) setThreadStatus(current.status);
    }
  }

  async function refreshConnection() {
    state.connection = await api("/v1/connection");
    const c = state.connection;
    el.connHost.textContent = c.host;
    el.connPort.textContent = String(c.port);
    el.connInvite.textContent = c.invite;
    el.connUri.textContent = c.pair_uri;
    el.connHint.textContent = c.hint || "";
    el.qrcode.innerHTML = "";
    if (window.QRCode) {
      // eslint-disable-next-line no-new
      new QRCode(el.qrcode, {
        text: c.pair_uri,
        width: 164,
        height: 164,
        correctLevel: QRCode.CorrectLevel.M,
      });
    } else {
      el.qrcode.textContent = c.invite;
    }
  }

  async function selectThread(id) {
    state.threadId = id;
    state.lastEventId = 0;
    state.polling = false;
    state.pendingApprovalId = null;
    state.pendingApprovalReason = "";
    updateApprovalBanner();
    el.chatLog.innerHTML = "";
    el.reviewLog.innerHTML = "";
    state.streamNode = null;
    state.streamText = "";
    if (el.truncateBanner) el.truncateBanner.hidden = true;
    await refreshThreads();
    const detail = await api(`/v1/threads/${id}`);
    el.threadTitle.textContent = detail.title || "会话";
    setThreadStatus(detail.status);
    if (detail.truncated) {
      showTruncationNotice(detail.truncated_before_id || 0);
    }
    for (const event of detail.events || []) {
      handleEvent(event, { initial: true });
      state.lastEventId = Math.max(state.lastEventId, event.id || 0);
    }
    for (const approval of detail.approvals || []) {
      showApproval(approval.id, approval.reason);
    }
    updateEmptyState();
    await refreshDiff();
    startPolling();
  }

  function handleEvent(event, { initial = false } = {}) {
    const kind = event.kind;
    if (kind === "tool" || kind === "tool_result" || kind === "approval" || kind === "approval_resolved") {
      appendEvent(el.reviewLog, event);
    }
    if (kind === "delta") {
      if (!initial) appendChatEvent(event);
    } else {
      appendChatEvent(event);
    }
    if (kind === "approval" && event.payload && event.payload.id) {
      showApproval(event.payload.id, event.payload.reason || "");
    }
    if (kind === "approval_resolved") {
      state.pendingApprovalId = null;
      state.pendingApprovalReason = "";
      updateApprovalBanner();
      if (el.approvalDialog.open) el.approvalDialog.close();
    }
    // 历史回放（initial）不刷 diff：selectThread 末尾会统一 refreshDiff 一次
    if (!initial && (kind === "tool_result" || kind === "done" || kind === "interrupted")) {
      refreshDiff().catch(() => {});
    }
    if (kind === "done" || kind === "error" || kind === "interrupted" || kind === "approval_resolved") {
      refreshThreads().catch(() => {});
      if (state.threadId) {
        api(`/v1/threads/${state.threadId}`)
          .then((detail) => {
            setThreadStatus(detail.status);
          })
          .catch(() => {});
      }
    }
    updateEmptyState();
  }

  function showApproval(id, reason) {
    state.pendingApprovalId = id;
    state.pendingApprovalReason = reason || "危险命令需要确认";
    el.approvalReason.textContent = state.pendingApprovalReason;
    updateApprovalBanner();
    if (!el.approvalDialog.open) el.approvalDialog.showModal();
  }

  async function startPolling() {
    if (state.polling || !state.threadId) return;
    state.polling = true;
    const tid = state.threadId;
    while (state.polling && state.threadId === tid) {
      try {
        const data = await api(`/v1/threads/${tid}/events?after=${state.lastEventId}`);
        if (data.truncated) {
          showTruncationNotice(data.truncated_before_id || 0);
        }
        for (const event of data.events || []) {
          handleEvent(event);
          state.lastEventId = Math.max(state.lastEventId, event.id || 0);
        }
      } catch (err) {
        await sleep(1500);
      }
    }
  }

  function sleep(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  function autosizeInput() {
    const ta = el.chatInput;
    ta.style.height = "auto";
    ta.style.height = `${Math.min(180, Math.max(24, ta.scrollHeight))}px`;
  }

  async function ensureThread() {
    if (state.threadId) return state.threadId;
    const thread = await api("/v1/threads", {
      method: "POST",
      body: JSON.stringify({ title: "新会话" }),
    });
    await refreshThreads();
    await selectThread(thread.id);
    return thread.id;
  }

  async function sendMessage(text) {
    const tid = await ensureThread();
    if (state.threadStatus === "running") {
      alert("任务进行中，可先中断后再发送");
      return;
    }
    el.chatInput.value = "";
    autosizeInput();
    await api(`/v1/threads/${tid}/messages`, {
      method: "POST",
      body: JSON.stringify({ text }),
    });
    setThreadStatus("running");
    updateEmptyState();
    startPolling();
  }

  el.btnNew.addEventListener("click", async () => {
    try {
      const thread = await api("/v1/threads", {
        method: "POST",
        body: JSON.stringify({ title: "新会话" }),
      });
      await refreshThreads();
      await selectThread(thread.id);
      el.chatInput.focus();
    } catch (err) {
      alert(err.message);
    }
  });

  el.chatForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const text = el.chatInput.value.trim();
    if (!text) return;
    try {
      await sendMessage(text);
    } catch (err) {
      alert(err.message);
    }
  });

  el.chatInput.addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter") return;
    if (ev.shiftKey) return;
    if (ev.isComposing || state.composing) return;
    ev.preventDefault();
    el.chatForm.requestSubmit();
  });
  el.chatInput.addEventListener("compositionstart", () => {
    state.composing = true;
  });
  el.chatInput.addEventListener("compositionend", () => {
    state.composing = false;
  });
  el.chatInput.addEventListener("input", autosizeInput);

  el.btnInterrupt.addEventListener("click", async () => {
    if (!state.threadId) return;
    try {
      await api(`/v1/threads/${state.threadId}/interrupt`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setThreadStatus("running"); // 等待 interrupted 事件后刷新为空闲
      startPolling();
    } catch (err) {
      alert(err.message);
    }
  });

  el.btnRefreshDiff.addEventListener("click", () => {
    refreshDiff().catch((err) => alert(err.message));
  });

  el.btnDiffClose.addEventListener("click", () => {
    el.diffView.hidden = true;
    state.selectedDiffPath = null;
    for (const li of el.diffFileList.querySelectorAll("li")) {
      li.classList.remove("active");
    }
  });

  if (el.btnShowWorkdir) {
    el.btnShowWorkdir.addEventListener("click", () => {
      if (!el.workdirEditor) return;
      el.workdirEditor.hidden = !el.workdirEditor.hidden;
      if (!el.workdirEditor.hidden) el.workdirInput.focus();
    });
  }

  el.btnWorkdir.addEventListener("click", async () => {
    const workdir = el.workdirInput.value.trim();
    if (!workdir) return;
    try {
      await api("/v1/settings", {
        method: "PATCH",
        body: JSON.stringify({ workdir }),
      });
      await refreshStatus();
      await refreshDiff();
      if (el.workdirEditor) el.workdirEditor.hidden = true;
      alert("已切换工作目录。已有会话会保留上下文，新任务使用该目录。");
    } catch (err) {
      alert(err.message);
    }
  });

  if (el.modelSelect) {
    el.modelSelect.addEventListener("change", async () => {
      let model = el.modelSelect.value;
      if (model === "__custom__") {
        const typed = window.prompt("输入模型名", (state.status && state.status.model) || "");
        if (!typed || !typed.trim()) {
          fillModelSelect(state.status && state.status.model);
          return;
        }
        model = typed.trim();
      }
      try {
        await api("/v1/settings", {
          method: "PATCH",
          body: JSON.stringify({ model }),
        });
        await refreshStatus();
      } catch (err) {
        alert(err.message);
        fillModelSelect(state.status && state.status.model);
      }
    });
  }

  el.btnConnection.addEventListener("click", async () => {
    try {
      await refreshConnection();
      el.connectionDialog.showModal();
    } catch (err) {
      alert(err.message);
    }
  });

  if (el.btnToggleSidebar) {
    el.btnToggleSidebar.addEventListener("click", () => {
      document.body.classList.toggle("sidebar-collapsed");
    });
  }
  function setReviewOpen(open) {
    document.body.classList.toggle("review-closed", !open);
  }
  if (el.btnToggleReview) {
    el.btnToggleReview.addEventListener("click", () => {
      setReviewOpen(document.body.classList.contains("review-closed"));
    });
  }
  if (el.btnCloseReview) {
    el.btnCloseReview.addEventListener("click", () => setReviewOpen(false));
  }

  async function resolveApproval(allow) {
    if (!state.pendingApprovalId) return;
    const id = state.pendingApprovalId;
    state.pendingApprovalId = null;
    state.pendingApprovalReason = "";
    updateApprovalBanner();
    el.approvalDialog.close();
    try {
      await api(`/v1/approvals/${id}`, {
        method: "POST",
        body: JSON.stringify({ allow }),
      });
    } catch (err) {
      alert(err.message);
    }
  }

  el.btnApprove.addEventListener("click", () => resolveApproval(true));
  el.btnReject.addEventListener("click", () => resolveApproval(false));

  el.approvalDialog.addEventListener("cancel", (ev) => {
    ev.preventDefault();
    el.approvalDialog.close();
    updateApprovalBanner();
  });

  if (el.btnReopenApproval) {
    el.btnReopenApproval.addEventListener("click", () => {
      if (state.pendingApprovalId) {
        el.approvalReason.textContent = state.pendingApprovalReason || "危险命令需要确认";
        if (!el.approvalDialog.open) el.approvalDialog.showModal();
      }
    });
  }

  bootstrap().catch((err) => {
    el.topMeta.textContent = `启动失败：${err.message}`;
  });
})();
