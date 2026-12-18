(() => {
  const THEME_KEY = "lingshu.theme";
  const SIDEBAR_KEY = "lingshu.sidebarCollapsed";
  const REVIEW_KEY = "lingshu.reviewCollapsed";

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
    projectsCache: [],
    searchQuery: "",
    composing: false,
    streamNode: null,
    streamText: "",
    processGroup: null,
    tabs: [],
    activeTabId: null,
    filesPath: "",
    termHistory: [],
    termHistIdx: -1,
    navHistory: [],
    navIndex: -1,
    navSilent: false,
    openMenu: null,
    pendingAttachments: [],
    pendingWorkspacePaths: [],
    composerPlusOpen: false,
    composerPlusMode: "menu",
    atMentionActive: false,
    pickerPath: "",
    pickerQuery: "",
    pickerItems: [],
    pickerActiveIndex: 0,
    plusMenuActiveIndex: 0,
    builtinTools: [
      "run_shell",
      "git_status",
      "git_diff",
      "read_file",
      "write_file",
      "str_replace",
      "glob",
      "grep",
    ],
  };

  const el = {
    app: document.getElementById("app"),
    topMeta: document.getElementById("top-meta"),
    workdirInput: document.getElementById("workdir-input"),
    workdirLabel: document.getElementById("workdir-label"),
    threadList: document.getElementById("thread-list"),
    projectList: document.getElementById("project-list"),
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
    btnFooterConnection: document.getElementById("btn-footer-connection"),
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
    workdirEditor: document.getElementById("workdir-editor"),
    btnShowWorkdir: document.getElementById("btn-show-workdir"),
    btnToggleSidebar: document.getElementById("btn-toggle-sidebar"),
    btnToggleReview: document.getElementById("btn-toggle-review"),
    btnCloseReview: document.getElementById("btn-close-review"),
    btnNavBack: document.getElementById("btn-nav-back"),
    btnNavForward: document.getElementById("btn-nav-forward"),
    btnBrand: document.getElementById("btn-brand"),
    brandMenu: document.getElementById("brand-menu"),
    brandWorkdir: document.getElementById("brand-workdir"),
    brandProjectList: document.getElementById("brand-project-list"),
    brandWrap: document.querySelector(".brand-wrap"),
    reviewSummary: document.getElementById("review-summary"),
    diffViewStats: document.getElementById("diff-view-stats"),
    modelSelect: document.getElementById("model-select"),
    composerProject: document.getElementById("composer-project"),
    composerHint: document.getElementById("composer-hint"),
    approveMode: document.getElementById("approve-mode"),
    btnThemeToggle: document.getElementById("btn-theme-toggle"),
    btnSearch: document.getElementById("btn-search"),
    sidebarSearch: document.getElementById("sidebar-search"),
    searchInput: document.getElementById("search-input"),
    btnNotify: document.getElementById("btn-notify"),
    btnAddProject: document.getElementById("btn-add-project"),
    btnNavLibrary: document.getElementById("btn-nav-library"),
    btnNavReview: document.getElementById("btn-nav-review"),
    btnNavPlugins: document.getElementById("btn-nav-plugins"),
    btnNavMore: document.getElementById("btn-nav-more"),
    moreMenu: document.getElementById("more-menu"),
    btnMenuTheme: document.getElementById("btn-menu-theme"),
    btnMenuRefresh: document.getElementById("btn-menu-refresh"),
    btnComposerPlus: document.getElementById("btn-composer-plus"),
    composerPlusWrap: document.getElementById("composer-plus-wrap"),
    composerPlusMenu: document.getElementById("composer-plus-menu"),
    composerPlusMain: document.getElementById("composer-plus-main"),
    composerPlusPicker: document.getElementById("composer-plus-picker"),
    composerAttachments: document.getElementById("composer-attachments"),
    composerFileInput: document.getElementById("composer-file-input"),
    pickerBack: document.getElementById("picker-back"),
    pickerSearch: document.getElementById("picker-search"),
    pickerList: document.getElementById("picker-list"),
    tabList: document.getElementById("tab-list"),
    btnNewTab: document.getElementById("btn-new-tab"),
    launcherSearch: document.getElementById("launcher-search"),
    launcherResults: document.getElementById("launcher-results"),
    filesList: document.getElementById("files-list"),
    filesPath: document.getElementById("files-path"),
    btnFilesUp: document.getElementById("btn-files-up"),
    fileViewer: document.getElementById("file-viewer"),
    fileViewerName: document.getElementById("file-viewer-name"),
    fileViewerBody: document.getElementById("file-viewer-body"),
    btnFileClose: document.getElementById("btn-file-close"),
    terminalLog: document.getElementById("terminal-log"),
    terminalForm: document.getElementById("terminal-form"),
    terminalInput: document.getElementById("terminal-input"),
    libraryList: document.getElementById("library-list"),
    pluginsPanel: document.getElementById("plugins-panel"),
    sidechatInput: document.getElementById("sidechat-input"),
    helpDialog: document.getElementById("help-dialog"),
    helpTitle: document.getElementById("help-title"),
    helpBody: document.getElementById("help-body"),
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

  const MODEL_PRESETS = [
    "openrouter/free",
    "z-ai/glm-5.3:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "nvidia/nemotron-3.5-lightning:free",
    "google/gemma-4-31b-it:free",
    "google/gemma-4-26b-a4b-it:free",
    "recursive/flint-v1.1:free",
  ];
  const DOC_EXTS = [".md", ".markdown", ".txt", ".rst", ".adoc"];

  const ICONS = {
    folder:
      '<svg class="ico" viewBox="0 0 16 16" aria-hidden="true"><path d="M2.8 4.2h3.2l1.2 1.4h6v6.4H2.8V4.2Z" stroke="currentColor" fill="none" stroke-width="1.6" stroke-linejoin="round"/></svg>',
    file:
      '<svg class="ico" viewBox="0 0 16 16" aria-hidden="true"><path d="M4.2 2.4h5.2L11.8 4.8V13.6H4.2V2.4Z" stroke="currentColor" fill="none" stroke-width="1.6" stroke-linejoin="round"/><path d="M9.2 2.4v2.6h2.6" stroke="currentColor" fill="none" stroke-width="1.6" stroke-linejoin="round"/></svg>',
    moon:
      '<svg class="ico" viewBox="0 0 16 16" aria-hidden="true"><path d="M8.8 2.2A5.8 5.8 0 1 0 13.8 9 4.6 4.6 0 0 1 8.8 2.2Z" stroke="currentColor" fill="none" stroke-width="1.6" stroke-linejoin="round"/></svg>',
    sun:
      '<svg class="ico" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="2.6" stroke="currentColor" fill="none" stroke-width="1.6"/><path d="M8 2.2v1.4M8 12.4v1.4M2.2 8h1.4M12.4 8h1.4M3.9 3.9l1 1M11.1 11.1l1 1M3.9 12.1l1-1M11.1 4.9l1-1" stroke="currentColor" fill="none" stroke-width="1.6" stroke-linecap="round"/></svg>',
  };

  function iconEl(name, className) {
    const wrap = document.createElement("span");
    wrap.className = className || "item-ico";
    wrap.innerHTML = ICONS[name] || ICONS.file;
    return wrap;
  }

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
        waiting_approval: "待审批",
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
    return `${Math.floor(sec / 86400)} 天`;
  }

  function formatTimeLabel(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    const now = new Date();
    const hh = String(d.getHours()).padStart(2, "0");
    const mm = String(d.getMinutes()).padStart(2, "0");
    const sameDay =
      d.getFullYear() === now.getFullYear() &&
      d.getMonth() === now.getMonth() &&
      d.getDate() === now.getDate();
    const yest = new Date(now);
    yest.setDate(now.getDate() - 1);
    const isYest =
      d.getFullYear() === yest.getFullYear() &&
      d.getMonth() === yest.getMonth() &&
      d.getDate() === yest.getDate();
    if (sameDay) return `今天 ${hh}:${mm}`;
    if (isYest) return `昨天 ${hh}:${mm}`;
    return `${d.getMonth() + 1}/${d.getDate()} ${hh}:${mm}`;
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

  function inlineMarkdown(html) {
    html = html.replace(/\*\*([^*]+)\*\*/g, '<strong class="md-strong">$1</strong>');
    html = html.replace(/`([^`]+)`/g, '<code class="md-code">$1</code>');
    html = html.replace(
      /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
      '<a class="md-link" href="$2" target="_blank" rel="noopener noreferrer">$1</a>'
    );
    html = html.replace(
      /(^|[\s(])(https?:\/\/[^\s<]+)/g,
      '$1<a class="md-link" href="$2" target="_blank" rel="noopener noreferrer">$2</a>'
    );
    return html;
  }

  function splitTableRow(line) {
    let s = String(line || "").trim();
    if (s.startsWith("|")) s = s.slice(1);
    if (s.endsWith("|")) s = s.slice(0, -1);
    return s.split("|").map((c) => c.trim());
  }

  function isTableSeparatorRow(line) {
    const cells = splitTableRow(line);
    if (!cells.length) return false;
    return cells.every((c) => /^:?-{3,}:?$/.test(String(c || "").trim()));
  }

  function tableAlignments(sepLine) {
    return splitTableRow(sepLine).map((c) => {
      const t = String(c || "").trim();
      const left = t.startsWith(":");
      const right = t.endsWith(":");
      if (left && right) return "center";
      if (right) return "right";
      if (left) return "left";
      return "";
    });
  }

  function renderMarkdown(text) {
    const src = String(text || "");
    const blocks = [];
    let i = 0;
    const replaced = src.replace(/```([^\n`]*)\n?([\s\S]*?)```/g, (_m, lang, code) => {
      const key = `@@BLOCK${i++}@@`;
      blocks.push({ key, lang: String(lang || "").trim(), code: String(code || "").replace(/\n$/, "") });
      return `\n${key}\n`;
    });
    const lines = replaced.split("\n");
    const out = [];
    let idx = 0;
    while (idx < lines.length) {
      const rawLine = lines[idx];
      const trimmed = rawLine.trim();
      if (!trimmed) {
        idx += 1;
        continue;
      }
      if (trimmed.startsWith("@@BLOCK")) {
        out.push(trimmed);
        idx += 1;
        continue;
      }
      const heading = /^(#{1,6})\s+(.+)$/.exec(rawLine);
      if (heading) {
        const level = heading[1].length;
        const title = inlineMarkdown(escapeHtml(heading[2].trim()));
        out.push(`<h${level} class="md-h${level}">${title}</h${level}>`);
        idx += 1;
        continue;
      }
      if (
        trimmed.includes("|") &&
        idx + 1 < lines.length &&
        isTableSeparatorRow(lines[idx + 1])
      ) {
        const headerCells = splitTableRow(rawLine);
        const aligns = tableAlignments(lines[idx + 1]);
        idx += 2;
        const bodyRows = [];
        while (idx < lines.length) {
          const rowLine = lines[idx];
          const rowTrim = rowLine.trim();
          if (!rowTrim || rowTrim.startsWith("@@BLOCK")) break;
          if (/^#{1,6}\s+/.test(rowLine)) break;
          if (!rowTrim.includes("|")) break;
          if (isTableSeparatorRow(rowLine)) break;
          bodyRows.push(splitTableRow(rowLine));
          idx += 1;
        }
        const th = headerCells
          .map((cell, col) => {
            const align = aligns[col] ? ` style="text-align:${aligns[col]}"` : "";
            return `<th${align}>${inlineMarkdown(escapeHtml(cell))}</th>`;
          })
          .join("");
        const body = bodyRows
          .map((row) => {
            const tds = headerCells
              .map((_h, col) => {
                const cell = row[col] != null ? row[col] : "";
                const align = aligns[col] ? ` style="text-align:${aligns[col]}"` : "";
                return `<td${align}>${inlineMarkdown(escapeHtml(cell))}</td>`;
              })
              .join("");
            return `<tr>${tds}</tr>`;
          })
          .join("");
        out.push(
          `<div class="md-table-wrap"><table class="md-table"><thead><tr>${th}</tr></thead><tbody>${body}</tbody></table></div>`
        );
        continue;
      }
      if (/^[-*]\s+/.test(rawLine)) {
        const items = [];
        while (idx < lines.length && /^[-*]\s+/.test(lines[idx])) {
          items.push(lines[idx].replace(/^[-*]\s+/, ""));
          idx += 1;
        }
        out.push(
          `<ul class="md-ul">${items
            .map((item) => `<li class="md-li">${inlineMarkdown(escapeHtml(item))}</li>`)
            .join("")}</ul>`
        );
        continue;
      }
      if (/^\d+\.\s+/.test(rawLine)) {
        const items = [];
        while (idx < lines.length && /^\d+\.\s+/.test(lines[idx])) {
          items.push(lines[idx].replace(/^\d+\.\s+/, ""));
          idx += 1;
        }
        out.push(
          `<ol class="md-ol">${items
            .map((item) => `<li class="md-li">${inlineMarkdown(escapeHtml(item))}</li>`)
            .join("")}</ol>`
        );
        continue;
      }
      const para = [];
      while (idx < lines.length) {
        const line = lines[idx];
        const t = line.trim();
        if (!t) break;
        if (t.startsWith("@@BLOCK")) break;
        if (/^#{1,6}\s+/.test(line)) break;
        if (/^[-*]\s+/.test(line) || /^\d+\.\s+/.test(line)) break;
        if (
          t.includes("|") &&
          idx + 1 < lines.length &&
          isTableSeparatorRow(lines[idx + 1])
        ) {
          break;
        }
        para.push(line);
        idx += 1;
      }
      const paraHtml = inlineMarkdown(escapeHtml(para.join("\n")).replace(/\n/g, "<br>"));
      out.push(`<p class="md-p">${paraHtml}</p>`);
    }
    let html = out.join("");
    for (const b of blocks) {
      const head = `<div class="md-pre-lang"><span>${escapeHtml(b.lang || "code")}</span><button type="button" class="md-copy" data-copy="1">复制</button></div>`;
      const block = `<div class="md-pre-wrap">${head}<pre class="md-pre"><code>${escapeHtml(b.code)}</code></pre></div>`;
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
      const body = payload.preview || payload.output || payload.command || "";
      return `${payload.name}${body ? `: ${body}` : ""}`;
    }
    if (payload.allowed != null) return payload.allowed ? "已批准" : "已拒绝";
    return JSON.stringify(payload, null, 2);
  }

  function scrollChatToBottom() {
    const body = el.mainBody;
    if (body) body.scrollTop = body.scrollHeight;
  }

  function bindMarkdownCopy(wrap, fallbackText) {
    wrap.addEventListener("click", (ev) => {
      const btn = ev.target.closest("[data-copy]");
      if (!btn) return;
      const pre = btn.closest(".md-pre-wrap");
      const code = pre ? pre.querySelector("code") : null;
      const value = code ? code.textContent : fallbackText;
      if (navigator.clipboard && value) {
        navigator.clipboard.writeText(value).catch(() => {});
      }
      btn.textContent = "已复制";
      setTimeout(() => {
        btn.textContent = "复制";
      }, 1200);
    });
  }

  function setMarkdownBody(node, text) {
    let wrap = node.querySelector(".md-body");
    if (!wrap) {
      wrap = document.createElement("div");
      wrap.className = "md-body";
      const bubble = node.querySelector(".bubble") || node;
      bubble.appendChild(wrap);
      bindMarkdownCopy(wrap, text);
    }
    wrap.innerHTML = renderMarkdown(text);
  }

  function finalizeStreamNode() {
    if (!state.streamNode) return;
    state.streamNode.classList.remove("streaming");
    const frozen = state.streamText;
    const copyBtn = state.streamNode.querySelector(".msg-actions .icon-btn");
    if (copyBtn) {
      copyBtn.onclick = () => {
        if (navigator.clipboard) navigator.clipboard.writeText(frozen).catch(() => {});
      };
    }
    state.streamNode = null;
    state.streamText = "";
  }

  function closeProcessGroup() {
    state.processGroup = null;
  }

  function ensureProcessGroup() {
    if (state.processGroup) return state.processGroup;
    const wrap = document.createElement("div");
    wrap.className = "msg process";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "process-fold";
    btn.textContent = "已执行 0 步 ›";
    const body = document.createElement("div");
    body.className = "process-body";
    body.hidden = true;
    btn.addEventListener("click", () => {
      body.hidden = !body.hidden;
      const n = Number(btn.dataset.steps || 0);
      btn.textContent = body.hidden ? `已执行 ${n} 步 ›` : `已执行 ${n} 步 ⌄`;
    });
    wrap.appendChild(btn);
    wrap.appendChild(body);
    el.chatLog.appendChild(wrap);
    state.processGroup = { wrap, btn, body, steps: 0, started: Date.now() };
    return state.processGroup;
  }

  function appendProcessStep(kind, payload) {
    // 先收束进行中的流式助手气泡，保证工具步骤落在时间线正确位置
    finalizeStreamNode();
    const g = ensureProcessGroup();
    g.steps += 1;
    g.btn.dataset.steps = String(g.steps);
    const elapsed = Math.max(1, Math.round((Date.now() - g.started) / 1000));
    const collapsed = g.body.hidden;
    g.btn.textContent = collapsed
      ? `用时 ${elapsed}s ›`
      : `用时 ${elapsed}s · ${g.steps} 步 ⌄`;
    const step = document.createElement("div");
    step.className = "process-step";
    const label = kind === "tool" ? "调用" : kind === "tool_result" ? "结果" : kind;
    const name = (payload && payload.name) || "";
    // textContent 保留 Windows 路径反斜杠，避免 HTML/Markdown 转义吞掉
    step.textContent = `${label}${name ? ` · ${name}` : ""}\n${payloadText(payload)}`;
    g.body.appendChild(step);
    scrollChatToBottom();
  }

  function appendReadonlyAttachmentChips(host, payload) {
    if (!host || !payload) return;
    const attachments = Array.isArray(payload.attachments) ? payload.attachments : [];
    const workspacePaths = Array.isArray(payload.workspace_paths) ? payload.workspace_paths : [];
    if (!attachments.length && !workspacePaths.length) return;
    const row = document.createElement("div");
    row.className = "msg-attachments";
    for (const att of attachments) {
      const chip = document.createElement("div");
      chip.className = "attach-chip";
      if ((att.kind === "image" || String(att.mime || "").startsWith("image/")) && att.id) {
        const img = document.createElement("img");
        img.className = "attach-thumb";
        img.alt = att.name || "image";
        img.src = `/v1/attachments/${att.id}`;
        chip.appendChild(img);
      } else {
        const icon = document.createElement("span");
        icon.className = "attach-icon";
        icon.textContent = "F";
        chip.appendChild(icon);
      }
      const meta = document.createElement("div");
      meta.className = "attach-meta";
      const name = document.createElement("div");
      name.className = "attach-name";
      name.textContent = att.name || "file";
      meta.appendChild(name);
      if (att.size != null) {
        const sub = document.createElement("div");
        sub.className = "attach-sub";
        sub.textContent = formatBytes(att.size);
        meta.appendChild(sub);
      }
      chip.appendChild(meta);
      row.appendChild(chip);
    }
    for (const path of workspacePaths) {
      const chip = document.createElement("div");
      chip.className = "attach-chip";
      const icon = document.createElement("span");
      icon.className = "attach-icon";
      icon.textContent = "@";
      chip.appendChild(icon);
      const meta = document.createElement("div");
      meta.className = "attach-meta";
      const name = document.createElement("div");
      name.className = "attach-name";
      name.textContent = `@${path}`;
      meta.appendChild(name);
      chip.appendChild(meta);
      row.appendChild(chip);
    }
    host.appendChild(row);
  }

  function appendUserMessage(text, payload) {
    finalizeStreamNode();
    closeProcessGroup();
    const wrap = document.createElement("div");
    wrap.className = "msg user";
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    const display = text == null ? "" : String(text);
    if (display) bubble.textContent = display;
    appendReadonlyAttachmentChips(bubble, payload || {});
    if (!display && !bubble.querySelector(".msg-attachments")) {
      bubble.textContent = "";
    }
    wrap.appendChild(bubble);
    el.chatLog.appendChild(wrap);
    scrollChatToBottom();
  }

  function appendAssistantMessage(text, { streaming = false } = {}) {
    closeProcessGroup();
    const wrap = document.createElement("div");
    wrap.className = `msg assistant${streaming ? " streaming" : ""}`;
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    wrap.appendChild(bubble);
    const actions = document.createElement("div");
    actions.className = "msg-actions";
    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "icon-btn";
    copyBtn.title = "复制全文";
    copyBtn.textContent = "⧉";
    copyBtn.addEventListener("click", () => {
      if (navigator.clipboard) navigator.clipboard.writeText(text).catch(() => {});
    });
    actions.appendChild(copyBtn);
    wrap.appendChild(actions);
    el.chatLog.appendChild(wrap);
    setMarkdownBody(wrap, text);
    scrollChatToBottom();
    return wrap;
  }

  function appendSystemMessage(text) {
    finalizeStreamNode();
    closeProcessGroup();
    const wrap = document.createElement("div");
    wrap.className = "msg system";
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    // 审批原因 / 系统提示一律 textContent，完整保留反斜杠
    bubble.textContent = text == null ? "" : String(text);
    wrap.appendChild(bubble);
    el.chatLog.appendChild(wrap);
    scrollChatToBottom();
  }

  function maybeTimeSep(iso) {
    if (!iso) return;
    const label = formatTimeLabel(iso);
    if (!label) return;
    const last = el.chatLog.querySelector(".time-sep:last-of-type");
    if (last && last.textContent === label) return;
    const sep = document.createElement("div");
    sep.className = "time-sep";
    sep.textContent = label;
    el.chatLog.appendChild(sep);
  }

  function isSuccessfulDone(payload) {
    if (!payload || typeof payload !== "object") return true;
    if (payload.ok === false) return false;
    if (payload.error) return false;
    return true;
  }

  function appendChatEvent(event) {
    const kindName = event.kind || "";
    if (kindName === "done" && isSuccessfulDone(event.payload)) {
      closeProcessGroup();
      return;
    }
    if (kindName === "user") {
      maybeTimeSep(event.created_at);
      const payload = event.payload || {};
      // 只展示用户原文 + 只读附件芯片，绝不把注入的文件正文渲到气泡里
      appendUserMessage(payload.text != null ? String(payload.text) : "", payload);
      return;
    }
    if (kindName === "tool" || kindName === "tool_result") {
      appendProcessStep(kindName, event.payload);
      return;
    }
    if (kindName === "delta") {
      const piece =
        event.payload && event.payload.text != null
          ? String(event.payload.text)
          : payloadText(event.payload);
      if (!state.streamNode) {
        state.streamNode = appendAssistantMessage("", { streaming: true });
        state.streamText = "";
      }
      state.streamText += piece;
      setMarkdownBody(state.streamNode, state.streamText);
      const copyBtn = state.streamNode.querySelector(".msg-actions .icon-btn");
      if (copyBtn) {
        copyBtn.onclick = () => {
          if (navigator.clipboard) navigator.clipboard.writeText(state.streamText).catch(() => {});
        };
      }
      scrollChatToBottom();
      return;
    }
    if (kindName === "assistant") {
      const text = payloadText(event.payload);
      if (state.streamNode) {
        setMarkdownBody(state.streamNode, text);
        state.streamNode.classList.remove("streaming");
        const copyBtn = state.streamNode.querySelector(".msg-actions .icon-btn");
        if (copyBtn) {
          copyBtn.onclick = () => {
            if (navigator.clipboard) navigator.clipboard.writeText(text).catch(() => {});
          };
        }
        state.streamNode = null;
        state.streamText = "";
        scrollChatToBottom();
        return;
      }
      maybeTimeSep(event.created_at);
      appendAssistantMessage(text);
      return;
    }
    if (kindName === "error" || kindName === "interrupted" || kindName === "notice") {
      appendSystemMessage(payloadText(event.payload) || KIND_LABEL[kindName] || kindName);
      return;
    }
    if (kindName === "approval" || kindName === "approval_resolved") {
      // 按事件顺序插入（finalizeStreamNode 在 appendSystemMessage 内），不挪到最终助手回复之后
      appendSystemMessage(payloadText(event.payload) || KIND_LABEL[kindName]);
      return;
    }
    if (kindName === "done") {
      appendSystemMessage(payloadText(event.payload));
    }
  }

  function appendReviewEvent(event) {
    if (!el.reviewLog) return;
    const kindName = event.kind || "";
    const node = document.createElement("div");
    node.className = "review-item";
    const kind = document.createElement("div");
    kind.className = "kind";
    kind.textContent = KIND_LABEL[kindName] || kindName;
    const body = document.createElement("div");
    body.textContent = payloadText(event.payload);
    node.appendChild(kind);
    node.appendChild(body);
    el.reviewLog.appendChild(node);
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
        : "和 灵枢 一起工作";
    }
  }

  function matchesSearch(text) {
    const q = state.searchQuery.trim().toLowerCase();
    if (!q) return true;
    return String(text || "").toLowerCase().includes(q);
  }

  function renderProjects(projects) {
    state.projectsCache = projects || [];
    if (!el.projectList) return;
    el.projectList.innerHTML = "";
    const list = (projects || []).filter((p) => matchesSearch(p.name) || matchesSearch(p.path));
    if (!list.length) {
      const li = document.createElement("li");
      li.innerHTML = '<button type="button" class="project-item muted"><span class="project-name">暂无项目</span></button>';
      el.projectList.appendChild(li);
      return;
    }
    for (const p of list) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "project-item" + (p.current ? " active" : "");
      btn.title = p.path;
      const name = document.createElement("span");
      name.className = "project-name";
      name.textContent = p.name || projectNameFromPath(p.path);
      btn.appendChild(iconEl("folder"));
      btn.appendChild(name);
      if (p.current && state.threadsCache.some((t) => t.status === "waiting_approval")) {
        const pill = document.createElement("span");
        pill.className = "pill-pending";
        pill.textContent = "待审批";
        btn.appendChild(pill);
      }
      btn.addEventListener("click", () => switchProject(p.path));
      li.appendChild(btn);
      el.projectList.appendChild(li);
    }
  }

  function syncActiveThreadHeaderTitle(threads) {
    if (!el.threadTitle || !state.threadId) return;
    const list = threads || state.threadsCache || [];
    const cur = list.find((t) => t.id === state.threadId);
    if (cur && cur.title) {
      el.threadTitle.textContent = cur.title;
    }
  }

  function renderThreads(threads) {
    state.threadsCache = threads || [];
    el.threadList.innerHTML = "";
    const list = (threads || []).filter((t) => matchesSearch(t.title));
    if (!list.length) {
      const li = document.createElement("li");
      li.innerHTML = '<button type="button" class="thread-item muted"><span class="thread-title">暂无会话</span></button>';
      el.threadList.appendChild(li);
      syncActiveThreadHeaderTitle(threads);
      return;
    }
    for (const t of list) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "thread-item" + (t.id === state.threadId ? " active" : "");
      const title = document.createElement("span");
      title.className = "thread-title";
      title.textContent = t.title || "会话";
      btn.appendChild(title);
      if (t.status === "waiting_approval") {
        const pill = document.createElement("span");
        pill.className = "pill-pending";
        pill.textContent = "待审批";
        btn.appendChild(pill);
      }
      btn.addEventListener("click", () => selectThread(t.id));
      li.appendChild(btn);
      el.threadList.appendChild(li);
    }
    syncActiveThreadHeaderTitle(threads);
    renderProjects(state.projectsCache);
  }

  function setComposerEnabled(on) {
    el.chatInput.disabled = !on;
    updateSendButton();
    if (el.modelSelect) el.modelSelect.disabled = !on || state.threadStatus === "running";
  }

  function hasPendingPayload() {
    return (
      Boolean(el.chatInput.value.trim()) ||
      state.pendingAttachments.length > 0 ||
      state.pendingWorkspacePaths.length > 0
    );
  }

  function updateSendButton() {
    const running = state.threadStatus === "running";
    if (running) {
      el.btnSend.disabled = false;
      el.btnSend.classList.add("stop");
      el.btnSend.textContent = "■";
      el.btnSend.title = "停止";
      el.btnSend.type = "button";
    } else {
      el.btnSend.classList.remove("stop");
      el.btnSend.textContent = "↑";
      el.btnSend.title = "发送";
      el.btnSend.type = "submit";
      el.btnSend.disabled = el.chatInput.disabled || !hasPendingPayload();
    }
  }

  function formatBytes(n) {
    let v = Number(n) || 0;
    const units = ["B", "KB", "MB", "GB"];
    for (let i = 0; i < units.length; i += 1) {
      if (v < 1024 || i === units.length - 1) {
        return i === 0 ? `${Math.round(v)} ${units[i]}` : `${v.toFixed(1)} ${units[i]}`;
      }
      v /= 1024;
    }
    return `${Math.round(v)} B`;
  }

  function fileToDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = () => reject(reader.error || new Error("读取文件失败"));
      reader.readAsDataURL(file);
    });
  }

  function dataUrlToB64(dataUrl) {
    const idx = String(dataUrl || "").indexOf(",");
    return idx >= 0 ? dataUrl.slice(idx + 1) : "";
  }

  function renderComposerAttachments() {
    const host = el.composerAttachments;
    if (!host) return;
    host.innerHTML = "";
    const hasAny =
      state.pendingAttachments.length > 0 || state.pendingWorkspacePaths.length > 0;
    host.hidden = !hasAny;
    for (const att of state.pendingAttachments) {
      const chip = document.createElement("div");
      chip.className = "attach-chip";
      chip.dataset.attachId = att.id || "";
      if (att.kind === "image" && (att.previewUrl || att.id)) {
        const img = document.createElement("img");
        img.className = "attach-thumb";
        img.alt = att.name || "image";
        img.src = att.previewUrl || `/v1/attachments/${att.id}`;
        chip.appendChild(img);
      } else {
        const icon = document.createElement("span");
        icon.className = "attach-icon";
        icon.textContent = "F";
        chip.appendChild(icon);
      }
      const meta = document.createElement("div");
      meta.className = "attach-meta";
      const name = document.createElement("div");
      name.className = "attach-name";
      name.textContent = att.name || "file";
      name.title = att.name || "";
      meta.appendChild(name);
      const sub = document.createElement("div");
      sub.className = "attach-sub";
      sub.textContent = formatBytes(att.size || 0);
      meta.appendChild(sub);
      chip.appendChild(meta);
      const rm = document.createElement("button");
      rm.type = "button";
      rm.className = "attach-remove";
      rm.title = "移除";
      rm.textContent = "×";
      rm.addEventListener("click", () => {
        state.pendingAttachments = state.pendingAttachments.filter((x) => x !== att);
        if (att.previewUrl && String(att.previewUrl).startsWith("blob:")) {
          try {
            URL.revokeObjectURL(att.previewUrl);
          } catch (_) {}
        }
        renderComposerAttachments();
        updateSendButton();
      });
      chip.appendChild(rm);
      host.appendChild(chip);
    }
    for (const path of state.pendingWorkspacePaths) {
      const chip = document.createElement("div");
      chip.className = "attach-chip";
      const icon = document.createElement("span");
      icon.className = "attach-icon";
      icon.textContent = "@";
      chip.appendChild(icon);
      const meta = document.createElement("div");
      meta.className = "attach-meta";
      const name = document.createElement("div");
      name.className = "attach-name";
      name.textContent = `@${path}`;
      name.title = path;
      meta.appendChild(name);
      chip.appendChild(meta);
      const rm = document.createElement("button");
      rm.type = "button";
      rm.className = "attach-remove";
      rm.title = "移除";
      rm.textContent = "×";
      rm.addEventListener("click", () => {
        state.pendingWorkspacePaths = state.pendingWorkspacePaths.filter((p) => p !== path);
        renderComposerAttachments();
        updateSendButton();
      });
      chip.appendChild(rm);
      host.appendChild(chip);
    }
    updateSendButton();
  }

  function clearPendingAttachments() {
    for (const att of state.pendingAttachments) {
      if (att.previewUrl && String(att.previewUrl).startsWith("blob:")) {
        try {
          URL.revokeObjectURL(att.previewUrl);
        } catch (_) {}
      }
    }
    state.pendingAttachments = [];
    state.pendingWorkspacePaths = [];
    renderComposerAttachments();
  }

  async function uploadAttachmentPayload({ name, mime, data_b64, previewUrl }) {
    const meta = await api("/v1/attachments", {
      method: "POST",
      body: JSON.stringify({
        name: name || "file",
        mime: mime || "application/octet-stream",
        data_b64,
      }),
    });
    const item = {
      id: meta.id,
      name: meta.name || name || "file",
      size: meta.size || 0,
      mime: meta.mime || mime || "application/octet-stream",
      kind: meta.kind || "binary",
      previewUrl: previewUrl || (meta.kind === "image" ? `/v1/attachments/${meta.id}` : ""),
    };
    state.pendingAttachments.push(item);
    renderComposerAttachments();
    return item;
  }

  async function uploadBrowserFile(file) {
    if (!file) return null;
    if (file.size > 10 * 1024 * 1024) {
      throw new Error(`${file.name || "文件"} 超过 10 MB 上限`);
    }
    const dataUrl = await fileToDataUrl(file);
    const data_b64 = dataUrlToB64(dataUrl);
    let previewUrl = "";
    if ((file.type || "").startsWith("image/")) {
      try {
        previewUrl = URL.createObjectURL(file);
      } catch (_) {
        previewUrl = dataUrl;
      }
    }
    return uploadAttachmentPayload({
      name: file.name || "file",
      mime: file.type || "application/octet-stream",
      data_b64,
      previewUrl,
    });
  }

  async function uploadSelectedFiles(fileList) {
    const files = Array.from(fileList || []);
    for (const file of files) {
      try {
        await uploadBrowserFile(file);
      } catch (err) {
        alert(err.message || String(err));
      }
    }
  }

  function addWorkspacePathChip(path) {
    const rel = String(path || "").replace(/\\/g, "/").replace(/^@/, "").trim();
    if (!rel) return;
    if (!state.pendingWorkspacePaths.includes(rel)) {
      state.pendingWorkspacePaths.push(rel);
      renderComposerAttachments();
    }
  }

  function setThreadStatus(status) {
    state.threadStatus = status || "";
    el.threadStatus.textContent = statusLabel(status);
    el.threadStatus.className = `badge ${status || ""}`;
    if (status === "running") el.threadStatus.classList.add("running");
    if (status === "waiting_approval") el.threadStatus.classList.add("waiting");
    const busy = status === "running" || status === "waiting_approval";
    if (el.btnInterrupt) {
      el.btnInterrupt.hidden = !(state.threadId && busy);
    }
    setComposerEnabled(true);
    if (el.composerHint) {
      if (status === "running") {
        el.composerHint.textContent = "任务进行中，可中断或点 ■ 停止";
      } else if (status === "waiting_approval") {
        el.composerHint.textContent = "等待批准危险命令";
      } else {
        el.composerHint.textContent = "";
      }
    }
    if (el.modelSelect) {
      el.modelSelect.disabled = status === "running";
    }
    updateSendButton();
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
    appendSystemMessage(`较早的事件已截断（截断点 id=${beforeId}）`);
    updateEmptyState();
  }

  function renderDiffLines(text) {
    el.diffViewBody.innerHTML = "";
    const lines = String(text || "").split("\n");
    for (const line of lines) {
      const span = document.createElement("div");
      span.className = "diff-line";
      if (line.startsWith("+") && !line.startsWith("+++")) span.classList.add("add");
      else if (line.startsWith("-") && !line.startsWith("---")) span.classList.add("del");
      else if (line.startsWith("@@")) span.classList.add("hunk");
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
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "diff-file";
      const path = document.createElement("span");
      path.className = "path";
      path.textContent = file.path;
      const tag = document.createElement("span");
      tag.className = "muted";
      tag.textContent = STATUS_LABEL[file.status] || file.status || "改动";
      const stat = document.createElement("span");
      stat.className = "stats";
      const s = countDiffStats(file.diff || "");
      stat.textContent = `+${s.plus} −${s.minus}`;
      btn.appendChild(path);
      btn.appendChild(tag);
      btn.appendChild(stat);
      btn.addEventListener("click", () => showDiffFile(file.path));
      li.appendChild(btn);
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

  /* ---------- theme / layout ---------- */

  function applyTheme(theme) {
    const t = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", t);
    try {
      localStorage.setItem(THEME_KEY, t);
    } catch (_) {}
    if (el.btnThemeToggle) {
      el.btnThemeToggle.innerHTML = t === "dark" ? ICONS.sun : ICONS.moon;
      el.btnThemeToggle.title = t === "dark" ? "切换浅色" : "切换深色";
    }
  }

  function toggleTheme() {
    const cur = document.documentElement.getAttribute("data-theme") || "light";
    applyTheme(cur === "dark" ? "light" : "dark");
  }

  function setSidebarCollapsed(collapsed) {
    if (!el.app) return;
    el.app.classList.toggle("sidebar-collapsed", Boolean(collapsed));
    try {
      localStorage.setItem(SIDEBAR_KEY, collapsed ? "1" : "0");
    } catch (_) {}
  }

  function setReviewCollapsed(collapsed) {
    if (!el.app) return;
    el.app.classList.toggle("review-collapsed", Boolean(collapsed));
    el.app.classList.toggle("review-open", !collapsed);
    try {
      localStorage.setItem(REVIEW_KEY, collapsed ? "1" : "0");
    } catch (_) {}
  }

  /* ---------- workbench tabs ---------- */

  function pageEl(kind) {
    return document.getElementById(`page-${kind}`);
  }

  function renderTabs() {
    if (!el.tabList) return;
    el.tabList.innerHTML = "";
    for (const tab of state.tabs) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "wb-tab" + (tab.id === state.activeTabId ? " active" : "");
      const label = document.createElement("span");
      label.className = "tab-label";
      label.textContent = tab.title;
      const close = document.createElement("span");
      close.className = "tab-close";
      close.textContent = "×";
      close.title = "关闭";
      close.addEventListener("click", (ev) => {
        ev.stopPropagation();
        closeTab(tab.id);
      });
      btn.appendChild(label);
      btn.appendChild(close);
      btn.addEventListener("click", () => activateTab(tab.id));
      el.tabList.appendChild(btn);
    }
  }

  function hideAllPages() {
    for (const id of ["launcher", "review", "files", "terminal", "library", "sidechat", "plugins"]) {
      const p = pageEl(id);
      if (p) p.hidden = true;
    }
  }

  function activateTab(id) {
    const tab = state.tabs.find((t) => t.id === id);
    if (!tab) return;
    state.activeTabId = id;
    hideAllPages();
    const page = pageEl(tab.kind);
    if (page) page.hidden = false;
    renderTabs();
    if (tab.kind === "review") refreshDiff().catch(() => {});
    if (tab.kind === "files") loadFiles(state.filesPath).catch(() => {});
    if (tab.kind === "library") loadLibrary().catch(() => {});
    if (tab.kind === "plugins") renderPlugins();
    if (tab.kind === "file" && tab.path) {
      const filesPage = pageEl("files");
      if (filesPage) filesPage.hidden = false;
      openFileInViewer(tab.path).catch(() => {});
    }
  }

  function openTab(kind, title, extra = {}) {
    setReviewCollapsed(false);
    if (kind !== "launcher" && kind !== "file") {
      const existing = state.tabs.find((t) => t.kind === kind && !t.path);
      if (existing) {
        activateTab(existing.id);
        return existing;
      }
    }
    if (kind === "file" && extra.path) {
      const existing = state.tabs.find((t) => t.kind === "file" && t.path === extra.path);
      if (existing) {
        activateTab(existing.id);
        return existing;
      }
    }
    const id = `tab-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    const tab = { id, kind, title: title || kind, ...extra };
    state.tabs.push(tab);
    activateTab(id);
    return tab;
  }

  function closeTab(id) {
    const idx = state.tabs.findIndex((t) => t.id === id);
    if (idx < 0) return;
    state.tabs.splice(idx, 1);
    if (!state.tabs.length) {
      state.activeTabId = null;
      hideAllPages();
      const launcher = pageEl("launcher");
      if (launcher) launcher.hidden = false;
      renderTabs();
      return;
    }
    const next = state.tabs[Math.max(0, idx - 1)];
    activateTab(next.id);
  }

  function showLauncher({ focusSearch = false } = {}) {
    setReviewCollapsed(false);
    state.activeTabId = null;
    hideAllPages();
    const launcher = pageEl("launcher");
    if (launcher) launcher.hidden = false;
    renderTabs();
    // 仅在用户主动点「+」新标签时聚焦搜索框；启动时勿抢走 #chat-input 焦点
    if (focusSearch && el.launcherSearch) el.launcherSearch.focus();
  }

  /* ---------- files / library / terminal ---------- */

  async function loadFiles(rel = "") {
    state.filesPath = rel || "";
    if (el.filesPath) el.filesPath.textContent = "/" + (state.filesPath || "");
    if (el.fileViewer) el.fileViewer.hidden = true;
    const data = await api(`/v1/workspace/files?path=${encodeURIComponent(state.filesPath)}`);
    if (!el.filesList) return;
    el.filesList.innerHTML = "";
    for (const entry of data.entries || []) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "file-item";
      const name = document.createElement("span");
      name.className = "file-name";
      name.textContent = entry.name;
      btn.appendChild(iconEl(entry.type === "dir" ? "folder" : "file"));
      btn.appendChild(name);
      btn.addEventListener("click", () => {
        if (entry.type === "dir") {
          loadFiles(entry.path).catch((err) => alert(err.message));
        } else {
          openFileTab(entry.path).catch((err) => alert(err.message));
        }
      });
      li.appendChild(btn);
      el.filesList.appendChild(li);
    }
  }

  async function openFileInViewer(relPath) {
    const data = await api(`/v1/workspace/file?path=${encodeURIComponent(relPath)}`);
    if (el.fileViewer) el.fileViewer.hidden = false;
    if (el.fileViewerName) el.fileViewerName.textContent = data.path || relPath;
    if (el.fileViewerBody) el.fileViewerBody.textContent = data.content || "";
    return data;
  }

  async function openFileTab(relPath) {
    const data = await api(`/v1/workspace/file?path=${encodeURIComponent(relPath)}`);
    setReviewCollapsed(false);
    const existing = state.tabs.find((t) => t.kind === "file" && t.path === relPath);
    if (existing) {
      state.activeTabId = existing.id;
    } else {
      const id = `tab-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
      state.tabs.push({ id, kind: "file", title: data.name || relPath, path: relPath });
      state.activeTabId = id;
    }
    hideAllPages();
    const filesPage = pageEl("files");
    if (filesPage) filesPage.hidden = false;
    if (el.fileViewer) el.fileViewer.hidden = false;
    if (el.fileViewerName) el.fileViewerName.textContent = data.path || relPath;
    if (el.fileViewerBody) el.fileViewerBody.textContent = data.content || "";
    renderTabs();
  }

  async function loadLibrary() {
    const data = await api("/v1/workspace/files?q=.");
    if (!el.libraryList) return;
    el.libraryList.innerHTML = "";
    const docs = (data.entries || []).filter((e) => {
      const lower = String(e.name || "").toLowerCase();
      return DOC_EXTS.some((ext) => lower.endsWith(ext));
    });
    if (!docs.length) {
      const li = document.createElement("li");
      li.innerHTML = '<div class="muted" style="padding:10px">未找到 Markdown / 文档文件</div>';
      el.libraryList.appendChild(li);
      return;
    }
    for (const entry of docs) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "file-item";
      const name = document.createElement("span");
      name.className = "file-name";
      name.textContent = entry.path;
      btn.appendChild(iconEl("file"));
      btn.appendChild(name);
      btn.addEventListener("click", () => {
        openFileTab(entry.path).catch((err) => alert(err.message));
      });
      li.appendChild(btn);
      el.libraryList.appendChild(li);
    }
  }

  function renderPlugins() {
    if (!el.pluginsPanel) return;
    const devices = (state.status && state.status.device_count) || 0;
    el.pluginsPanel.innerHTML = `
      <div class="plugin-card">
        <h3>手机遥控</h3>
        <p>当前已连接 ${devices} 台设备。可在左下角扫码配对。</p>
      </div>
      <div class="plugin-card">
        <h3>内置工具</h3>
        <p>灵枢已启用的工作区能力：</p>
        <div>${state.builtinTools.map((t) => `<span class="tool-chip">${escapeHtml(t)}</span>`).join("")}</div>
      </div>
      <div class="plugin-card">
        <h3>工作区终端</h3>
        <p>在右侧「终端」标签页执行命令；Windows 下无黑窗。</p>
      </div>`;
  }

  function termAppend(text, cls) {
    if (!el.terminalLog) return;
    const line = document.createElement("div");
    if (cls) line.className = cls;
    line.textContent = text;
    el.terminalLog.appendChild(line);
    el.terminalLog.scrollTop = el.terminalLog.scrollHeight;
  }

  async function runTerminalCommand(cmd) {
    const command = String(cmd || "").trim();
    if (!command) return;
    if (command === "clear" || command === "cls") {
      el.terminalLog.innerHTML = "";
      return;
    }
    state.termHistory.push(command);
    state.termHistIdx = state.termHistory.length;
    termAppend(`› ${command}`);
    try {
      const data = await api("/v1/workspace/terminal", {
        method: "POST",
        body: JSON.stringify({ command }),
      });
      if (data.stdout) termAppend(data.stdout.replace(/\n$/, ""));
      if (data.stderr) termAppend(data.stderr.replace(/\n$/, ""), "muted");
      termAppend(`exit ${data.exit_code}`, "muted");
    } catch (err) {
      termAppend(String(err.message || err), "muted");
    }
  }

  async function searchLauncher(q) {
    if (!el.launcherResults) return;
    const query = String(q || "").trim();
    if (!query) {
      el.launcherResults.innerHTML = "";
      return;
    }
    try {
      const data = await api(`/v1/workspace/files?q=${encodeURIComponent(query)}`);
      el.launcherResults.innerHTML = "";
      for (const entry of (data.entries || []).slice(0, 40)) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "launcher-hit";
        btn.textContent = entry.path;
        btn.addEventListener("click", () => {
          openFileTab(entry.path).catch((err) => alert(err.message));
        });
        el.launcherResults.appendChild(btn);
      }
      if (!(data.entries || []).length) {
        el.launcherResults.innerHTML = '<div class="muted">无匹配文件</div>';
      }
    } catch (err) {
      el.launcherResults.innerHTML = `<div class="muted">${escapeHtml(err.message)}</div>`;
    }
  }

  /* ---------- bootstrap / data ---------- */

  async function bootstrap() {
    const boot = await api("/v1/desktop/bootstrap");
    state.token = boot.token;
    await refreshStatus();
    await refreshProjects();
    await refreshThreads();
    await refreshConnection();
    await refreshDiff();
    updateEmptyState();
    setComposerEnabled(true);
    // 默认展示「新标签页」启动器（对齐 Codex）；用户再点卡片打开具体页
    // 启动时不聚焦 launcher 搜索框，避免抢走聊天输入焦点
    if (!state.tabs.length) {
      showLauncher({ focusSearch: false });
    }
    if (el.chatInput) el.chatInput.focus();
    if (!state.listTimer) {
      state.listTimer = setInterval(() => {
        refreshThreads().catch(() => {});
        refreshConnectionMeta().catch(() => {});
      }, 3000);
    }
  }

  async function refreshStatus() {
    state.status = await api("/v1/status");
    const s = state.status;
    const name = projectNameFromPath(s.workdir);
    el.workdirInput.value = s.workdir || "";
    el.workdirLabel.textContent = `工作目录 · ${s.workdir || ""}`;
    if (el.composerProject) {
      el.composerProject.textContent = name;
      el.composerProject.title = s.workdir || "";
    }
    fillModelSelect(s.model);
    if (el.approveMode) {
      el.approveMode.value = s.auto_approve ? "auto" : "ask";
    }
    refreshConnectionMeta();
    updateEmptyState();
  }

  function refreshConnectionMeta() {
    const s = state.status || {};
    const n = s.device_count || 0;
    if (el.topMeta) {
      el.topMeta.textContent = n ? `${n}\u00a0台` : "未连接";
      el.topMeta.title = `手机 ${n} 台 · 模型 ${s.model || ""}${s.mock ? "（mock）" : ""}`;
    }
  }

  async function refreshProjects() {
    const data = await api("/v1/projects");
    renderProjects(data.projects || []);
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
    if (state.status) {
      state.status.device_count = c.device_count != null ? c.device_count : state.status.device_count;
    }
    refreshConnectionMeta();
  }

  async function switchProject(path) {
    try {
      await api("/v1/projects", {
        method: "POST",
        body: JSON.stringify({ path }),
      });
      await refreshStatus();
      await refreshProjects();
      await refreshDiff();
      state.filesPath = "";
      if (state.tabs.some((t) => t.kind === "files")) {
        loadFiles("").catch(() => {});
      }
    } catch (err) {
      alert(err.message);
    }
  }

  function updateNavButtons() {
    if (el.btnNavBack) el.btnNavBack.disabled = state.navIndex <= 0;
    if (el.btnNavForward) {
      el.btnNavForward.disabled = state.navIndex < 0 || state.navIndex >= state.navHistory.length - 1;
    }
  }

  function pushNavHistory(entry) {
    if (state.navSilent) return;
    const cur = state.navHistory[state.navIndex];
    if (state.navIndex >= 0 && cur === entry) {
      updateNavButtons();
      return;
    }
    state.navHistory = state.navHistory.slice(0, state.navIndex + 1);
    state.navHistory.push(entry);
    if (state.navHistory.length > 80) {
      state.navHistory = state.navHistory.slice(-80);
    }
    state.navIndex = state.navHistory.length - 1;
    updateNavButtons();
  }

  async function goNavHistory(delta) {
    const next = state.navIndex + delta;
    if (next < 0 || next >= state.navHistory.length) return;
    state.navIndex = next;
    updateNavButtons();
    const entry = state.navHistory[state.navIndex];
    state.navSilent = true;
    try {
      if (entry) await selectThread(entry);
      else clearChatView();
    } finally {
      state.navSilent = false;
      updateNavButtons();
    }
  }

  function clearChatView() {
    state.threadId = null;
    state.lastEventId = 0;
    state.polling = false;
    state.pendingApprovalId = null;
    state.pendingApprovalReason = "";
    state.streamNode = null;
    state.streamText = "";
    closeProcessGroup();
    updateApprovalBanner();
    el.chatLog.innerHTML = "";
    if (el.reviewLog) el.reviewLog.innerHTML = "";
    if (el.truncateBanner) el.truncateBanner.hidden = true;
    el.threadTitle.textContent = "新聊天";
    setThreadStatus("");
    updateEmptyState();
    renderThreads(state.threadsCache);
    pushNavHistory(null);
    clearPendingAttachments();
  }

  async function selectThread(id) {
    state.threadId = id;
    state.lastEventId = 0;
    state.polling = false;
    state.pendingApprovalId = null;
    state.pendingApprovalReason = "";
    updateApprovalBanner();
    el.chatLog.innerHTML = "";
    if (el.reviewLog) el.reviewLog.innerHTML = "";
    state.streamNode = null;
    state.streamText = "";
    closeProcessGroup();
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
    pushNavHistory(id);
  }

  function closeAllMenus() {
    state.openMenu = null;
    document.querySelectorAll(".menu-root.open").forEach((n) => n.classList.remove("open"));
    document.querySelectorAll(".menu-dropdown").forEach((n) => {
      n.hidden = true;
    });
    if (el.brandMenu) el.brandMenu.hidden = true;
    if (el.brandWrap) el.brandWrap.classList.remove("open");
    if (el.btnBrand) el.btnBrand.setAttribute("aria-expanded", "false");
    if (el.moreMenu) el.moreMenu.hidden = true;
  }

  function openMenu(name) {
    closeAllMenus();
    const root = document.querySelector(`.menu-root[data-menu="${name}"]`);
    const dd = root && root.querySelector(".menu-dropdown");
    if (!root || !dd) return;
    state.openMenu = name;
    root.classList.add("open");
    dd.hidden = false;
  }

  function renderBrandProjects() {
    if (!el.brandProjectList) return;
    el.brandProjectList.innerHTML = "";
    const list = (state.projectsCache || []).slice(0, 8);
    if (!list.length) {
      const empty = document.createElement("div");
      empty.className = "muted";
      empty.style.padding = "6px 10px";
      empty.textContent = "暂无最近项目";
      el.brandProjectList.appendChild(empty);
      return;
    }
    for (const p of list) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.title = p.path;
      btn.appendChild(iconEl("folder"));
      const name = document.createElement("span");
      name.className = "project-name";
      name.textContent = p.name || projectNameFromPath(p.path);
      btn.appendChild(name);
      if (p.current) {
        const mark = document.createElement("span");
        mark.className = "muted";
        mark.textContent = "当前";
        btn.appendChild(mark);
      }
      btn.addEventListener("click", () => {
        closeAllMenus();
        switchProject(p.path);
      });
      el.brandProjectList.appendChild(btn);
    }
  }

  function openBrandMenu() {
    closeAllMenus();
    if (!el.brandMenu) return;
    if (el.brandWorkdir) {
      el.brandWorkdir.textContent = (state.status && state.status.workdir) || "未设置工作目录";
    }
    renderBrandProjects();
    el.brandMenu.hidden = false;
    if (el.brandWrap) el.brandWrap.classList.add("open");
    if (el.btnBrand) el.btnBrand.setAttribute("aria-expanded", "true");
  }

  function showHelp(title, body) {
    if (!el.helpDialog) {
      alert(`${title}\n\n${body}`);
      return;
    }
    if (el.helpTitle) el.helpTitle.textContent = title;
    if (el.helpBody) el.helpBody.textContent = body;
    if (!el.helpDialog.open) el.helpDialog.showModal();
  }

  function focusSidebarSearch() {
    setSidebarCollapsed(false);
    if (el.sidebarSearch) el.sidebarSearch.hidden = false;
    if (el.searchInput) {
      el.searchInput.focus();
      el.searchInput.select();
    }
  }

  function copyLatestReply() {
    const nodes = el.chatLog.querySelectorAll(".msg.assistant .md-body, .msg.assistant .bubble");
    const last = nodes[nodes.length - 1];
    const text = last ? last.innerText || last.textContent || "" : "";
    if (!text.trim()) {
      alert("暂无助手回复可复制");
      return;
    }
    if (navigator.clipboard) {
      navigator.clipboard.writeText(text).then(
        () => {},
        () => alert("复制失败")
      );
    } else {
      alert("当前环境不支持剪贴板");
    }
  }

  function runMenuAction(action) {
    closeAllMenus();
    switch (action) {
      case "new-chat":
        clearChatView();
        el.chatInput.focus();
        break;
      case "switch-workdir":
        setSidebarCollapsed(false);
        if (el.workdirEditor) {
          el.workdirEditor.hidden = false;
          el.workdirInput.focus();
        }
        break;
      case "open-files":
        openTab("files", "文件");
        loadFiles(state.filesPath).catch((err) => alert(err.message));
        break;
      case "phone-pair":
        onConnectionClick();
        break;
      case "refresh-workspace":
        Promise.all([refreshStatus(), refreshProjects(), refreshDiff(), refreshThreads()]).catch(
          (err) => alert(err.message)
        );
        break;
      case "copy-last-reply":
        copyLatestReply();
        break;
      case "search-threads":
        focusSidebarSearch();
        break;
      case "clear-input":
        el.chatInput.value = "";
        autosizeInput();
        el.chatInput.focus();
        break;
      case "interrupt":
        if (!state.threadId || state.threadStatus !== "running") {
          alert("当前没有正在运行的任务");
          break;
        }
        interruptThread().catch((err) => alert(err.message));
        break;
      case "toggle-sidebar":
        setSidebarCollapsed(!el.app.classList.contains("sidebar-collapsed"));
        break;
      case "toggle-review":
        setReviewCollapsed(!el.app.classList.contains("review-collapsed"));
        break;
      case "open-review":
        openTab("review", "代码审查");
        break;
      case "open-terminal":
        openTab("terminal", "终端");
        if (el.terminalInput) el.terminalInput.focus();
        break;
      case "toggle-theme":
        toggleTheme();
        break;
      case "help-plugins":
        openTab("plugins", "插件");
        showHelp(
          "已启用工具与插件",
          `内置工具：\n- ${state.builtinTools.join("\n- ")}\n\n手机遥控：已连接 ${(state.status && state.status.device_count) || 0} 台设备。`
        );
        break;
      case "help-status": {
        const s = state.status || {};
        showHelp(
          "工作区与连接信息",
          `工作目录：${s.workdir || "—"}\n模型：${s.model || "—"}${s.mock ? "（mock）" : ""}\nAPI Key：${s.has_api_key ? "已配置" : "未配置"}\n手机设备：${s.device_count || 0} 台\n自动批准：${s.auto_approve ? "开" : "关"}`
        );
        break;
      }
      case "help-shortcuts":
        showHelp(
          "快捷键说明",
          "Ctrl+N    新聊天\nEsc       关闭菜单 / 对话框\nEnter     发送消息（输入框）\nShift+Enter  换行\n↑ / ↓     终端命令历史\n\n顶部菜单：文件 / 编辑 / 视图 / 帮助\n左上角 < > 可在会话访问历史中后退 / 前进。"
        );
        break;
      default:
        break;
    }
  }

  function handleEvent(event, { initial = false } = {}) {
    const kind = event.kind;
    if (kind === "tool" || kind === "tool_result" || kind === "approval" || kind === "approval_resolved") {
      appendReviewEvent(event);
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
            if (detail.title && el.threadTitle) {
              el.threadTitle.textContent = detail.title;
            }
          })
          .catch(() => {});
      }
    }
    updateEmptyState();
  }

  function showApproval(id, reason) {
    state.pendingApprovalId = id;
    // 原样保留 reason 中的反斜杠（如 src\lingshu\*.py），勿做 escape/replace 剥离
    state.pendingApprovalReason =
      reason == null || reason === "" ? "危险命令需要确认" : String(reason);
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
    ta.style.height = `${Math.min(180, Math.max(28, ta.scrollHeight))}px`;
    updateSendButton();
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
    const attachments = state.pendingAttachments.map((a) => ({ id: a.id }));
    const workspace_paths = state.pendingWorkspacePaths.slice();
    const snapshotAttachments = state.pendingAttachments.slice();
    const snapshotWorkspace = workspace_paths.slice();
    const snapshotText = text;
    el.chatInput.value = "";
    clearPendingAttachments();
    autosizeInput();
    const body = { text };
    if (attachments.length) body.attachments = attachments;
    if (workspace_paths.length) body.workspace_paths = workspace_paths;
    try {
      const summary = await api(`/v1/threads/${tid}/messages`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      if (summary && summary.title && el.threadTitle) {
        el.threadTitle.textContent = summary.title;
      }
      setThreadStatus("running");
      updateEmptyState();
      startPolling();
    } catch (err) {
      // 失败时恢复输入与附件
      el.chatInput.value = snapshotText;
      state.pendingAttachments = snapshotAttachments;
      state.pendingWorkspacePaths = snapshotWorkspace;
      renderComposerAttachments();
      autosizeInput();
      throw err;
    }
  }

  async function interruptThread() {
    if (!state.threadId) return;
    await api(`/v1/threads/${state.threadId}/interrupt`, {
      method: "POST",
      body: JSON.stringify({}),
    });
    setThreadStatus("running");
    startPolling();
  }

  async function openConnectionDialog() {
    await refreshConnection();
    el.connectionDialog.showModal();
  }

  /* ---------- events ---------- */

  el.btnNew.addEventListener("click", () => {
    clearChatView();
    el.chatInput.focus();
  });

  el.chatForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (state.threadStatus === "running") return;
    const text = el.chatInput.value.trim();
    if (!text && !state.pendingAttachments.length && !state.pendingWorkspacePaths.length) {
      return;
    }
    try {
      await sendMessage(text);
    } catch (err) {
      alert(err.message);
    }
  });

  el.btnSend.addEventListener("click", async (ev) => {
    if (state.threadStatus === "running") {
      ev.preventDefault();
      try {
        await interruptThread();
      } catch (err) {
        alert(err.message);
      }
    }
  });

  el.chatInput.addEventListener("keydown", (ev) => {
    if (state.composerPlusOpen && state.composerPlusMode === "picker") {
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp" || ev.key === "Escape") {
        return;
      }
      if (ev.key === "Enter" && !ev.shiftKey) {
        // 阻止发送；由 document 级 picker 导航选中工作区文件
        ev.preventDefault();
        return;
      }
    }
    if (ev.key !== "Enter") return;
    if (ev.shiftKey) return;
    if (ev.isComposing || state.composing) return;
    ev.preventDefault();
    if (state.threadStatus === "running") return;
    el.chatForm.requestSubmit();
  });
  el.chatInput.addEventListener("compositionstart", () => {
    state.composing = true;
  });
  el.chatInput.addEventListener("compositionend", () => {
    state.composing = false;
    syncAtMentionFromInput();
  });
  el.chatInput.addEventListener("input", () => {
    autosizeInput();
    if (!state.composing) syncAtMentionFromInput();
  });

  el.btnInterrupt.addEventListener("click", async () => {
    if (!state.threadId) return;
    try {
      await interruptThread();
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
      if (el.moreMenu) el.moreMenu.hidden = true;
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
      await refreshProjects();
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

  if (el.approveMode) {
    el.approveMode.addEventListener("change", async () => {
      const auto = el.approveMode.value === "auto";
      try {
        await api("/v1/settings", {
          method: "PATCH",
          body: JSON.stringify({ auto_approve: auto }),
        });
        await refreshStatus();
      } catch (err) {
        alert(err.message);
      }
    });
  }

  async function onConnectionClick() {
    try {
      await openConnectionDialog();
    } catch (err) {
      alert(err.message);
    }
  }
  el.btnConnection.addEventListener("click", onConnectionClick);
  if (el.btnFooterConnection) el.btnFooterConnection.addEventListener("click", onConnectionClick);

  if (el.btnToggleSidebar) {
    el.btnToggleSidebar.addEventListener("click", () => {
      setSidebarCollapsed(!el.app.classList.contains("sidebar-collapsed"));
    });
  }
  if (el.btnToggleReview) {
    el.btnToggleReview.addEventListener("click", () => {
      setReviewCollapsed(!el.app.classList.contains("review-collapsed"));
    });
  }
  if (el.btnCloseReview) {
    el.btnCloseReview.addEventListener("click", () => setReviewCollapsed(true));
  }

  if (el.btnThemeToggle) el.btnThemeToggle.addEventListener("click", toggleTheme);
  if (el.btnMenuTheme) el.btnMenuTheme.addEventListener("click", () => {
    toggleTheme();
    if (el.moreMenu) el.moreMenu.hidden = true;
  });

  if (el.btnSearch) {
    el.btnSearch.addEventListener("click", () => {
      if (!el.sidebarSearch) return;
      el.sidebarSearch.hidden = !el.sidebarSearch.hidden;
      if (!el.sidebarSearch.hidden && el.searchInput) el.searchInput.focus();
    });
  }
  if (el.searchInput) {
    el.searchInput.addEventListener("input", () => {
      state.searchQuery = el.searchInput.value || "";
      renderThreads(state.threadsCache);
      renderProjects(state.projectsCache);
    });
  }

  if (el.btnNotify) {
    el.btnNotify.addEventListener("click", () => {
      const waiting = state.threadsCache.find((t) => t.status === "waiting_approval");
      if (state.pendingApprovalId) {
        el.approvalReason.textContent = state.pendingApprovalReason || "危险命令需要确认";
        if (!el.approvalDialog.open) el.approvalDialog.showModal();
      } else if (waiting) {
        selectThread(waiting.id).catch((err) => alert(err.message));
      } else {
        alert("当前没有待审批项");
      }
    });
  }

  if (el.btnAddProject) {
    el.btnAddProject.addEventListener("click", () => {
      if (el.workdirEditor) {
        el.workdirEditor.hidden = false;
        el.workdirInput.focus();
      }
    });
  }

  if (el.btnNavLibrary) {
    el.btnNavLibrary.addEventListener("click", () => {
      openTab("library", "资料库");
      loadLibrary().catch((err) => alert(err.message));
    });
  }
  if (el.btnNavReview) {
    el.btnNavReview.addEventListener("click", () => {
      openTab("review", "代码审查");
    });
  }
  if (el.btnNavPlugins) {
    el.btnNavPlugins.addEventListener("click", () => {
      openTab("plugins", "插件");
    });
  }
  if (el.btnNavMore) {
    el.btnNavMore.addEventListener("click", () => {
      if (el.moreMenu) el.moreMenu.hidden = !el.moreMenu.hidden;
    });
  }
  if (el.btnMenuRefresh) {
    el.btnMenuRefresh.addEventListener("click", () => {
      if (el.moreMenu) el.moreMenu.hidden = true;
      Promise.all([refreshStatus(), refreshProjects(), refreshDiff(), refreshThreads()]).catch(
        (err) => alert(err.message)
      );
    });
  }

  if (el.btnNavBack) {
    el.btnNavBack.addEventListener("click", () => {
      goNavHistory(-1).catch((err) => alert(err.message));
    });
  }
  if (el.btnNavForward) {
    el.btnNavForward.addEventListener("click", () => {
      goNavHistory(1).catch((err) => alert(err.message));
    });
  }

  if (el.btnBrand) {
    el.btnBrand.addEventListener("click", (ev) => {
      ev.stopPropagation();
      if (el.brandMenu && !el.brandMenu.hidden) closeAllMenus();
      else openBrandMenu();
    });
  }
  if (el.brandMenu) {
    el.brandMenu.addEventListener("click", (ev) => {
      const btn = ev.target.closest("[data-action]");
      if (!btn) return;
      runMenuAction(btn.getAttribute("data-action"));
    });
  }

  document.querySelectorAll(".menu-root").forEach((root) => {
    const name = root.getAttribute("data-menu");
    const trigger = root.querySelector(".menu-trigger");
    const dd = root.querySelector(".menu-dropdown");
    if (!trigger || !dd || !name) return;
    trigger.addEventListener("click", (ev) => {
      ev.stopPropagation();
      if (state.openMenu === name) closeAllMenus();
      else openMenu(name);
    });
    trigger.addEventListener("mouseenter", () => {
      if (state.openMenu && state.openMenu !== name) openMenu(name);
    });
    dd.addEventListener("click", (ev) => {
      const btn = ev.target.closest("[data-action]");
      if (!btn) return;
      runMenuAction(btn.getAttribute("data-action"));
    });
  });

  document.addEventListener("click", (ev) => {
    if (ev.target.closest(".menu-root") || ev.target.closest(".brand-wrap")) return;
    if (ev.target.closest("#more-menu") || ev.target.closest("#btn-nav-more")) return;
    if (ev.target.closest("#composer-plus-wrap")) return;
    closeAllMenus();
    if (state.composerPlusOpen) closeComposerPlusMenu();
  });

  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") {
      if (state.composerPlusOpen) {
        closeComposerPlusMenu({ focusPlus: true });
        ev.preventDefault();
        return;
      }
      closeAllMenus();
      return;
    }
    if (state.composerPlusOpen && state.composerPlusMode === "menu") {
      const items = plusMenuItems();
      if (!items.length) {
        // fall through
      } else if (ev.key === "ArrowDown") {
        ev.preventDefault();
        state.plusMenuActiveIndex = (state.plusMenuActiveIndex + 1) % items.length;
        highlightPlusMenuItems();
        return;
      } else if (ev.key === "ArrowUp") {
        ev.preventDefault();
        state.plusMenuActiveIndex =
          (state.plusMenuActiveIndex - 1 + items.length) % items.length;
        highlightPlusMenuItems();
        return;
      } else if (ev.key === "Enter") {
        ev.preventDefault();
        const btn = items[state.plusMenuActiveIndex];
        if (btn) {
          runPlusAction(btn.getAttribute("data-plus-action")).catch((err) =>
            alert(err.message)
          );
        }
        return;
      }
    }
    if (state.composerPlusOpen && state.composerPlusMode === "picker") {
      if (ev.key === "ArrowDown") {
        ev.preventDefault();
        if (!state.pickerItems.length) return;
        state.pickerActiveIndex = (state.pickerActiveIndex + 1) % state.pickerItems.length;
        renderWorkspacePicker();
        return;
      }
      if (ev.key === "ArrowUp") {
        ev.preventDefault();
        if (!state.pickerItems.length) return;
        state.pickerActiveIndex =
          (state.pickerActiveIndex - 1 + state.pickerItems.length) % state.pickerItems.length;
        renderWorkspacePicker();
        return;
      }
      if (ev.key === "Enter") {
        const entry = state.pickerItems[state.pickerActiveIndex];
        if (!entry) return;
        ev.preventDefault();
        chooseWorkspacePickerEntry(entry);
        return;
      }
    }
    if ((ev.ctrlKey || ev.metaKey) && (ev.key === "n" || ev.key === "N")) {
      const tag = (ev.target && ev.target.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
        // 仍允许全局新聊天
      }
      ev.preventDefault();
      runMenuAction("new-chat");
    }
  });

  updateNavButtons();

  function closeComposerPlusMenu({ focusPlus = false } = {}) {
    state.composerPlusOpen = false;
    state.composerPlusMode = "menu";
    state.atMentionActive = false;
    if (el.composerPlusMenu) el.composerPlusMenu.hidden = true;
    if (el.composerPlusMain) el.composerPlusMain.hidden = false;
    if (el.composerPlusPicker) el.composerPlusPicker.hidden = true;
    if (el.btnComposerPlus) el.btnComposerPlus.setAttribute("aria-expanded", "false");
    if (focusPlus && el.btnComposerPlus) el.btnComposerPlus.focus();
  }

  function openComposerPlusMenu() {
    closeAllMenus();
    state.atMentionActive = false;
    state.composerPlusOpen = true;
    state.composerPlusMode = "menu";
    state.plusMenuActiveIndex = 0;
    if (el.composerPlusMain) el.composerPlusMain.hidden = false;
    if (el.composerPlusPicker) el.composerPlusPicker.hidden = true;
    if (el.composerPlusMenu) el.composerPlusMenu.hidden = false;
    if (el.btnComposerPlus) el.btnComposerPlus.setAttribute("aria-expanded", "true");
    highlightPlusMenuItems();
  }

  function plusMenuItems() {
    if (!el.composerPlusMain) return [];
    return Array.from(el.composerPlusMain.querySelectorAll("[data-plus-action]"));
  }

  function highlightPlusMenuItems() {
    const items = plusMenuItems();
    items.forEach((btn, i) => {
      btn.classList.toggle("active", i === state.plusMenuActiveIndex);
    });
  }

  function showWorkspacePicker({ query = "", fromAtMention = false } = {}) {
    if (!state.composerPlusOpen) {
      closeAllMenus();
      state.composerPlusOpen = true;
      if (el.composerPlusMenu) el.composerPlusMenu.hidden = false;
      if (el.btnComposerPlus) el.btnComposerPlus.setAttribute("aria-expanded", "true");
    }
    state.composerPlusMode = "picker";
    state.atMentionActive = Boolean(fromAtMention);
    state.pickerPath = "";
    state.pickerQuery = query || "";
    state.pickerActiveIndex = 0;
    if (el.composerPlusMain) el.composerPlusMain.hidden = true;
    if (el.composerPlusPicker) el.composerPlusPicker.hidden = false;
    if (el.pickerSearch) {
      el.pickerSearch.value = query || "";
      if (!fromAtMention) el.pickerSearch.focus();
    }
    loadWorkspacePicker().catch((err) => alert(err.message));
  }

  function atMentionMatch() {
    if (!el.chatInput) return null;
    const val = el.chatInput.value;
    const pos =
      typeof el.chatInput.selectionStart === "number"
        ? el.chatInput.selectionStart
        : val.length;
    const before = val.slice(0, pos);
    const match = before.match(/(^|[\s\n])@([^\s@]*)$/);
    if (!match) return null;
    const token = match[2] || "";
    const atIndex = before.length - token.length - 1;
    return { query: token, atIndex, cursor: pos };
  }

  function stripAtMentionToken() {
    if (!el.chatInput) return;
    const hit = atMentionMatch();
    if (!hit) return;
    const val = el.chatInput.value;
    el.chatInput.value = val.slice(0, hit.atIndex) + val.slice(hit.cursor);
    const next = hit.atIndex;
    el.chatInput.setSelectionRange(next, next);
    autosizeInput();
  }

  let atMentionTimer = null;
  function syncAtMentionFromInput() {
    if (!el.chatInput || state.composing) return;
    const hit = atMentionMatch();
    if (!hit) {
      if (state.atMentionActive) closeComposerPlusMenu();
      return;
    }
    clearTimeout(atMentionTimer);
    atMentionTimer = setTimeout(() => {
      if (!state.atMentionActive || state.composerPlusMode !== "picker") {
        showWorkspacePicker({ query: hit.query, fromAtMention: true });
        return;
      }
      state.pickerQuery = hit.query;
      if (el.pickerSearch) el.pickerSearch.value = hit.query;
      loadWorkspacePicker().catch((err) => alert(err.message));
    }, 80);
  }

  function chooseWorkspacePickerEntry(entry) {
    if (!entry) return;
    if (entry.type === "dir") {
      state.pickerPath = entry.path || entry.name || "";
      state.pickerQuery = "";
      if (el.pickerSearch) el.pickerSearch.value = "";
      loadWorkspacePicker().catch((err) => alert(err.message));
      return;
    }
    addWorkspacePathChip(entry.path || entry.name || "");
    if (state.atMentionActive) stripAtMentionToken();
    closeComposerPlusMenu();
    if (el.chatInput) el.chatInput.focus();
  }

  async function loadWorkspacePicker() {
    if (!el.pickerList) return;
    const params = new URLSearchParams();
    const q = (state.pickerQuery || "").trim();
    if (q) params.set("q", q);
    else if (state.pickerPath) params.set("path", state.pickerPath);
    const data = await api(`/v1/workspace/files?${params.toString()}`);
    state.pickerItems = Array.isArray(data.entries) ? data.entries : [];
    state.pickerActiveIndex = 0;
    renderWorkspacePicker();
  }

  function renderWorkspacePicker() {
    if (!el.pickerList) return;
    el.pickerList.innerHTML = "";
    if (!state.pickerItems.length) {
      const empty = document.createElement("div");
      empty.className = "picker-empty";
      empty.textContent = state.pickerQuery ? "无匹配文件" : "此目录为空";
      el.pickerList.appendChild(empty);
      return;
    }
    state.pickerItems.forEach((entry, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "picker-item" + (idx === state.pickerActiveIndex ? " active" : "");
      const kind = document.createElement("span");
      kind.className = "picker-kind";
      kind.textContent = entry.type === "dir" ? "文件夹" : "文件";
      const name = document.createElement("span");
      name.className = "picker-name";
      name.textContent = entry.path || entry.name || "";
      btn.appendChild(kind);
      btn.appendChild(name);
      btn.addEventListener("click", () => {
        chooseWorkspacePickerEntry(entry);
      });
      el.pickerList.appendChild(btn);
    });
  }

  async function registerProjectFolders(folders) {
    const paths = (folders || []).map((p) => String(p || "").trim()).filter(Boolean);
    if (!paths.length) return;
    for (const folder of paths) {
      await api("/v1/projects", {
        method: "POST",
        body: JSON.stringify({ path: folder }),
      });
    }
    await refreshStatus();
    await refreshProjects();
    alert(paths.length === 1 ? "已添加并切换项目文件夹" : `已添加 ${paths.length} 个项目文件夹`);
  }

  async function pickFilesAndFolders() {
    closeComposerPlusMenu();
    const bridge = window.pywebview && window.pywebview.api;
    if (bridge && typeof bridge.pick_files === "function") {
      try {
        const result = await bridge.pick_files();
        if (result && result.error) {
          alert(result.error);
          return;
        }
        const files = (result && result.files) || [];
        const folders = [...((result && result.folders) || [])];
        const skipped = (result && result.skipped) || [];
        for (const f of files) {
          try {
            await uploadAttachmentPayload({
              name: f.name,
              mime: f.mime,
              data_b64: f.data_b64,
            });
          } catch (err) {
            alert(err.message || String(err));
          }
        }
        if (skipped.length) {
          alert(
            skipped
              .map((s) => `${s.name || "文件"}：${s.reason || "已跳过"}`)
              .join("\n")
          );
        }
        // Windows 等平台 OPEN 对话框通常无法选文件夹：同一菜单项下追加 FOLDER 对话框
        if (
          !files.length &&
          !folders.length &&
          !skipped.length &&
          typeof bridge.pick_folder === "function"
        ) {
          try {
            const folder = await bridge.pick_folder();
            if (folder) folders.push(folder);
          } catch (err) {
            alert(err.message || String(err));
          }
        }
        if (folders.length) {
          try {
            await registerProjectFolders(folders);
          } catch (err) {
            alert(err.message || String(err));
          }
        }
        return;
      } catch (err) {
        alert(err.message || String(err));
        return;
      }
    }
    // 浏览器模式：多选文件；项目文件夹仍可通过侧栏工作区路径添加
    if (el.composerFileInput) {
      el.composerFileInput.value = "";
      el.composerFileInput.click();
    }
  }

  async function runPlusAction(action) {
    if (action === "attach-files-folders") {
      await pickFilesAndFolders();
    }
  }

  if (el.btnComposerPlus) {
    el.btnComposerPlus.addEventListener("click", (ev) => {
      ev.stopPropagation();
      if (state.composerPlusOpen) closeComposerPlusMenu({ focusPlus: true });
      else openComposerPlusMenu();
    });
  }

  if (el.composerPlusMain) {
    el.composerPlusMain.addEventListener("click", (ev) => {
      const btn = ev.target.closest("[data-plus-action]");
      if (!btn) return;
      runPlusAction(btn.getAttribute("data-plus-action")).catch((err) => alert(err.message));
    });
  }

  if (el.pickerBack) {
    el.pickerBack.addEventListener("click", () => {
      if (state.pickerQuery) {
        state.pickerQuery = "";
        if (el.pickerSearch) el.pickerSearch.value = "";
        loadWorkspacePicker().catch((err) => alert(err.message));
        return;
      }
      if (state.pickerPath) {
        const parts = state.pickerPath.split("/").filter(Boolean);
        parts.pop();
        state.pickerPath = parts.join("/");
        loadWorkspacePicker().catch((err) => alert(err.message));
        return;
      }
      if (state.atMentionActive) {
        closeComposerPlusMenu();
        if (el.chatInput) el.chatInput.focus();
        return;
      }
      state.composerPlusMode = "menu";
      if (el.composerPlusPicker) el.composerPlusPicker.hidden = true;
      if (el.composerPlusMain) el.composerPlusMain.hidden = false;
      state.plusMenuActiveIndex = 0;
      highlightPlusMenuItems();
      if (el.btnComposerPlus) el.btnComposerPlus.focus();
    });
  }

  if (el.pickerSearch) {
    let pickerTimer = null;
    el.pickerSearch.addEventListener("input", () => {
      clearTimeout(pickerTimer);
      pickerTimer = setTimeout(() => {
        state.pickerQuery = el.pickerSearch.value || "";
        loadWorkspacePicker().catch((err) => alert(err.message));
      }, 160);
    });
  }

  if (el.composerFileInput) {
    el.composerFileInput.addEventListener("change", async () => {
      try {
        await uploadSelectedFiles(el.composerFileInput.files);
      } catch (err) {
        alert(err.message);
      } finally {
        el.composerFileInput.value = "";
      }
    });
  }

  // 拖放上传
  if (el.chatForm) {
    const setDrag = (on) => el.chatForm.classList.toggle("drag-over", on);
    el.chatForm.addEventListener("dragenter", (ev) => {
      ev.preventDefault();
      setDrag(true);
    });
    el.chatForm.addEventListener("dragover", (ev) => {
      ev.preventDefault();
      setDrag(true);
    });
    el.chatForm.addEventListener("dragleave", (ev) => {
      if (!el.chatForm.contains(ev.relatedTarget)) setDrag(false);
    });
    el.chatForm.addEventListener("drop", async (ev) => {
      ev.preventDefault();
      setDrag(false);
      const files = ev.dataTransfer && ev.dataTransfer.files;
      if (files && files.length) {
        try {
          await uploadSelectedFiles(files);
        } catch (err) {
          alert(err.message);
        }
      }
    });
  }

  // 剪贴板粘贴图片/文件
  if (el.chatInput) {
    el.chatInput.addEventListener("paste", async (ev) => {
      const items = ev.clipboardData && ev.clipboardData.items;
      if (!items || !items.length) return;
      const files = [];
      for (const item of items) {
        if (item.kind === "file") {
          const f = item.getAsFile();
          if (f) files.push(f);
        }
      }
      if (!files.length) return;
      ev.preventDefault();
      try {
        await uploadSelectedFiles(files);
      } catch (err) {
        alert(err.message);
      }
    });
  }

  if (el.btnNewTab) {
    el.btnNewTab.addEventListener("click", () => showLauncher({ focusSearch: true }));
  }

  document.querySelectorAll(".launcher-card").forEach((card) => {
    card.addEventListener("click", () => {
      const kind = card.getAttribute("data-open");
      if (kind === "sidechat") openTab("sidechat", "侧边聊天");
      else if (kind === "terminal") openTab("terminal", "终端");
      else if (kind === "files") {
        openTab("files", "文件");
        loadFiles(state.filesPath).catch((err) => alert(err.message));
      } else if (kind === "review") openTab("review", "代码审查");
    });
  });

  if (el.launcherSearch) {
    let timer = null;
    el.launcherSearch.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(() => searchLauncher(el.launcherSearch.value), 180);
    });
    el.launcherSearch.addEventListener("keydown", (ev) => {
      if (ev.key !== "Enter") return;
      const q = el.launcherSearch.value.trim();
      if (!q) return;
      const first = el.launcherResults && el.launcherResults.querySelector(".launcher-hit");
      if (first) first.click();
      else {
        openFileTab(q).catch((err) => alert(err.message));
      }
    });
  }

  if (el.btnFilesUp) {
    el.btnFilesUp.addEventListener("click", () => {
      const parts = state.filesPath.split("/").filter(Boolean);
      parts.pop();
      loadFiles(parts.join("/")).catch((err) => alert(err.message));
    });
  }
  if (el.btnFileClose) {
    el.btnFileClose.addEventListener("click", () => {
      if (el.fileViewer) el.fileViewer.hidden = true;
    });
  }

  if (el.terminalForm) {
    el.terminalForm.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const cmd = el.terminalInput.value;
      el.terminalInput.value = "";
      await runTerminalCommand(cmd);
    });
  }
  if (el.terminalInput) {
    el.terminalInput.addEventListener("keydown", (ev) => {
      if (ev.key === "ArrowUp") {
        ev.preventDefault();
        if (!state.termHistory.length) return;
        state.termHistIdx = Math.max(0, state.termHistIdx - 1);
        el.terminalInput.value = state.termHistory[state.termHistIdx] || "";
      } else if (ev.key === "ArrowDown") {
        ev.preventDefault();
        state.termHistIdx = Math.min(state.termHistory.length, state.termHistIdx + 1);
        el.terminalInput.value = state.termHistory[state.termHistIdx] || "";
      }
    });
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

  // init theme / layout (default light; review expanded)；菜单默认全部收起
  try {
    applyTheme(localStorage.getItem(THEME_KEY) || "light");
    setSidebarCollapsed(localStorage.getItem(SIDEBAR_KEY) === "1");
    const reviewPref = localStorage.getItem(REVIEW_KEY);
    setReviewCollapsed(reviewPref === "1" ? true : false);
  } catch (_) {
    applyTheme("light");
    setReviewCollapsed(false);
  }
  closeAllMenus();

  bootstrap().catch((err) => {
    const msg = `启动失败：${err.message}`;
    if (el.topMeta) el.topMeta.textContent = msg;
    // 同时在聊天输入区给出可见提示，避免用户只盯着输入框时看不到顶栏错误
    if (el.composerHint) el.composerHint.textContent = msg;
    if (el.chatInput) {
      el.chatInput.placeholder = msg;
      el.chatInput.disabled = true;
    }
  });
})();
