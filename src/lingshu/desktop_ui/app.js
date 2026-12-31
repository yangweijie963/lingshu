(() => {
  const THEME_KEY = "lingshu.theme";
  const SIDEBAR_KEY = "lingshu.sidebarCollapsed";
  const REVIEW_KEY = "lingshu.reviewCollapsed";


  const DRAFT_KEY = "lingshu.drafts";
  const SEND_KEY = "lingshu.sendKey";
  const THEME_PREF_KEY = "lingshu.themePref";
  const REASONING_KEY = "lingshu.reasoningEffort";
  const LAST_PROMPT_KEY = "lingshu.lastPrompts";

  const SHORTCUTS = [
    { keys: "Ctrl+N", desc: "新聊天" },
    { keys: "Ctrl+K / Ctrl+Shift+P", desc: "命令面板" },
    { keys: "Ctrl+,", desc: "设置" },
    { keys: "Ctrl+/", desc: "快捷键" },
    { keys: "Ctrl+B", desc: "显示/隐藏左侧栏" },
    { keys: "Ctrl+[ / Ctrl+]", desc: "后退 / 前进" },
    { keys: "Ctrl+O", desc: "打开文件夹（添加项目）" },
    { keys: "Ctrl+Shift+G", desc: "代码审查" },
    { keys: "Ctrl+Shift+E", desc: "文件" },
    { keys: "Ctrl+` / Ctrl+J", desc: "终端" },
    { keys: "Ctrl+Shift+B", desc: "浏览器" },
    { keys: "Ctrl+M", desc: "语音输入" },
    { keys: "Shift+Tab", desc: "切换计划模式" },
    { keys: "Ctrl+Alt+S", desc: "侧边聊天" },
    { keys: "Ctrl+Alt+U", desc: "活动面板" },
    { keys: "Ctrl+P", desc: "搜索文件" },
    { keys: "Ctrl+W", desc: "关闭标签页" },
    { keys: "Ctrl+Alt+P", desc: "置顶/取消置顶" },
    { keys: "Ctrl+Alt+R", desc: "重命名会话" },
    { keys: "Ctrl+Shift+A", desc: "归档会话" },
    { keys: "Ctrl+Shift+U", desc: "标记未读" },
    { keys: "Ctrl+Alt+Shift+O", desc: "选择项目" },
    { keys: "Ctrl+Shift+M", desc: "推理强度" },
    { keys: "Enter / Esc", desc: "批准 / 拒绝审批" },
  ];

  const SLASH_COMMANDS = [
    { cmd: "/new", desc: "新聊天", action: "new-chat" },
    { cmd: "/plan", desc: "进入计划模式", action: "toggle-plan-mode" },
    { cmd: "/goal", desc: "开启目标模式", action: "start-goal" },
    { cmd: "/worktree", desc: "新建 Worktree 会话", action: "new-worktree" },
    { cmd: "/review", desc: "打开代码审查", action: "open-review" },
    { cmd: "/side", desc: "打开侧边聊天", action: "open-sidechat" },
    { cmd: "/model", desc: "聚焦模型选择", action: "focus-model" },
    { cmd: "/rename", desc: "重命名当前会话", action: "rename-thread" },
    { cmd: "/pin", desc: "置顶/取消置顶", action: "pin-thread" },
    { cmd: "/archive", desc: "归档当前会话", action: "archive-thread" },
    { cmd: "/status", desc: "工作区状态", action: "show-status" },
  ];

  function showToast(message, opts = {}) {
    const host = document.getElementById("toast-host");
    if (!host) return;
    const error = Boolean(opts.error);
    // Errors get a close button but still auto-dismiss so they cannot permanently
    // cover the code-review panel. Only opts.sticky=true stays until closed.
    const sticky = Boolean(opts.sticky);
    const item = document.createElement("div");
    item.className = "toast" + (error ? " error" : "");
    const msg = document.createElement("div");
    msg.className = "toast-msg";
    msg.textContent = String(message || "");
    item.appendChild(msg);
    if (sticky || error) {
      const close = document.createElement("button");
      close.type = "button";
      close.className = "toast-close";
      close.setAttribute("aria-label", "关闭");
      close.textContent = "×";
      close.addEventListener("click", () => item.remove());
      item.appendChild(close);
    }
    host.appendChild(item);
    if (!sticky) {
      setTimeout(() => {
        if (item.isConnected) item.remove();
      }, opts.duration || (error ? 8000 : 3500));
    }
  }

  function showConfirm(title, body, { okText = "确定", cancelText = "取消", danger = false } = {}) {
    return new Promise((resolve) => {
      const dialog = document.getElementById("confirm-dialog");
      const titleEl = document.getElementById("confirm-title");
      const bodyEl = document.getElementById("confirm-body");
      const okBtn = document.getElementById("btn-confirm-ok");
      const cancelBtn = document.getElementById("btn-confirm-cancel");
      if (!dialog || !okBtn || !cancelBtn) {
        resolve(false);
        return;
      }
      if (titleEl) titleEl.textContent = title || "确认";
      if (bodyEl) bodyEl.textContent = body || "";
      okBtn.textContent = okText;
      cancelBtn.textContent = cancelText;
      okBtn.className = danger ? "btn danger" : "btn primary";
      const cleanup = () => {
        okBtn.onclick = null;
        cancelBtn.onclick = null;
        dialog.onclose = null;
      };
      okBtn.onclick = (ev) => {
        ev.preventDefault();
        cleanup();
        dialog.close();
        resolve(true);
      };
      cancelBtn.onclick = (ev) => {
        ev.preventDefault();
        cleanup();
        dialog.close();
        resolve(false);
      };
      dialog.onclose = () => {
        cleanup();
        resolve(false);
      };
      if (!dialog.open) dialog.showModal();
    });
  }

  function showPromptDialog(title, { label = "内容", body = "", initial = "", placeholder = "" } = {}) {
    return new Promise((resolve) => {
      const dialog = document.getElementById("prompt-dialog");
      const form = document.getElementById("prompt-form");
      const titleEl = document.getElementById("prompt-title");
      const bodyEl = document.getElementById("prompt-body");
      const labelEl = document.getElementById("prompt-label");
      const input = document.getElementById("prompt-input");
      const cancelBtn = document.getElementById("btn-prompt-cancel");
      if (!dialog || !form || !input) {
        resolve(null);
        return;
      }
      if (titleEl) titleEl.textContent = title || "输入";
      if (bodyEl) bodyEl.textContent = body || "";
      if (labelEl) labelEl.textContent = label;
      input.value = initial || "";
      input.placeholder = placeholder || "";
      const finish = (value) => {
        form.onsubmit = null;
        cancelBtn.onclick = null;
        dialog.onclose = null;
        if (dialog.open) dialog.close();
        resolve(value);
      };
      form.onsubmit = (ev) => {
        ev.preventDefault();
        finish(input.value.trim());
      };
      cancelBtn.onclick = (ev) => {
        ev.preventDefault();
        finish(null);
      };
      dialog.onclose = () => finish(null);
      if (!dialog.open) dialog.showModal();
      setTimeout(() => {
        input.focus();
        input.select();
      }, 0);
    });
  }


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
    busyWatchTimer: null,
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
    planMode: false,
    sessionMode: "local",
    gitInfo: null,
    xterm: null,
    xtermFit: null,
    termEs: null,
    pluginsTab: "skills",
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
    diffScope: "unstaged",
    queueItems: [],
    showArchived: false,
    activityOpen: false,
    slashOpen: false,
    slashIndex: 0,
    slashFilter: "",
    commandPaletteOpen: false,
    commandPaletteIndex: 0,
    sidechatLastId: 0,
    sidechatPolling: false,
    drafts: {},
    lastPrompts: {},
    sendKey: "enter",
    themePref: "light",
    reasoningEffort: "medium",
    threadMenu: null,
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
    btnOpenSettings: document.getElementById("btn-open-settings"),
    btnRefreshDiff: document.getElementById("btn-refresh-diff"),
    diffFileList: document.getElementById("diff-file-list"),
    diffEmpty: document.getElementById("diff-empty"),
    diffError: document.getElementById("diff-error"),
    diffView: document.getElementById("diff-view"),
    diffViewPath: document.getElementById("diff-view-path"),
    diffViewBody: document.getElementById("diff-view-body"),
    btnDiffClose: document.getElementById("btn-diff-close"),
    settingsDialog: document.getElementById("settings-dialog"),
    approvalDialog: null,
    approvalReason: null,
    btnApprove: null,
    btnReject: null,
    approvalBanner: null,
    btnReopenApproval: null,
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
    btnToggleSidebar: document.getElementById("btn-toggle-sidebar"),
    btnToggleReview: document.getElementById("btn-toggle-review"),
    btnCloseReview: document.getElementById("btn-close-review"),
    btnNavBack: document.getElementById("btn-nav-back"),
    btnNavForward: document.getElementById("btn-nav-forward"),
    brandWrap: document.querySelector(".brand-wrap"),
    reviewSummary: document.getElementById("review-summary"),
    diffViewStats: document.getElementById("diff-view-stats"),
    modelSelect: document.getElementById("model-select"),
    composerProject: document.getElementById("composer-project"),
    composerHint: document.getElementById("composer-hint"),
    approveMode: document.getElementById("approve-mode"),
    btnSearch: document.getElementById("btn-search"),
    sidebarSearch: document.getElementById("sidebar-search"),
    searchInput: document.getElementById("search-input"),
    btnNotify: document.getElementById("btn-notify"),
    btnAddProject: document.getElementById("btn-add-project"),
    btnNavPlugins: document.getElementById("btn-nav-plugins"),
    btnNavAutomations: document.getElementById("btn-nav-automations"),
    btnToggleBrowser: document.getElementById("btn-toggle-browser"),
    btnVoiceMic: document.getElementById("btn-voice-mic"),
    voiceStatus: document.getElementById("voice-status"),
    goalBar: document.getElementById("goal-bar"),
    btnToggleTerminal: document.getElementById("btn-toggle-terminal"),
    planModeBadge: document.getElementById("plan-mode-badge"),
    planModeBar: document.getElementById("plan-mode-bar"),
    btnExitPlan: document.getElementById("btn-exit-plan"),
    btnPlanBarExit: document.getElementById("btn-plan-bar-exit"),
    btnModeLocal: document.getElementById("btn-mode-local"),
    btnModeWorktree: document.getElementById("btn-mode-worktree"),
    xtermHost: document.getElementById("xterm-host"),
    settingDefaultTerminal: document.getElementById("setting-default-terminal"),
    pluginsSkills: document.getElementById("plugins-skills"),
    pluginsMcp: document.getElementById("plugins-mcp"),
    pluginsInstalled: document.getElementById("plugins-installed"),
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
    pluginsPanel: document.getElementById("plugins-panel"),
    sidechatInput: document.getElementById("sidechat-input"),
    sidechatLog: document.getElementById("sidechat-log"),
    sidechatForm: document.getElementById("sidechat-form"),
    btnSidechatClear: document.getElementById("btn-sidechat-clear"),
    btnSidechatSend: document.getElementById("btn-sidechat-send"),
    queueBar: document.getElementById("queue-bar"),
    pinnedList: document.getElementById("pinned-list"),
    pinnedSection: document.getElementById("pinned-section"),
    activityPanel: document.getElementById("activity-panel"),
    activityList: document.getElementById("activity-list"),
    activityEmpty: document.getElementById("activity-empty"),
    btnActivityReadAll: document.getElementById("btn-activity-read-all"),
    slashMenu: document.getElementById("slash-menu"),
    reasoningSelect: document.getElementById("reasoning-select"),
    commandPalette: document.getElementById("command-palette"),
    commandPaletteInput: document.getElementById("command-palette-input"),
    commandPaletteList: document.getElementById("command-palette-list"),
    projectPicker: document.getElementById("project-picker"),
    projectPickerList: document.getElementById("project-picker-list"),
    btnProjectPickerAdd: document.getElementById("btn-project-picker-add"),
    btnShowArchived: document.getElementById("btn-show-archived"),
    helpDialog: document.getElementById("help-dialog"),
    helpTitle: document.getElementById("help-title"),
    helpBody: document.getElementById("help-body"),
    modelCustomDialog: document.getElementById("model-custom-dialog"),
    modelCustomInput: document.getElementById("model-custom-input"),
    btnModelCustomCancel: document.getElementById("btn-model-custom-cancel"),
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
    "scaledown/toolcall:free",
    "scaledown/toolcall-fast:free",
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

  /** 完整标题：`# 标题`；流式半截 `### ` / `###` 不算完整，避免渲染死循环。 */
  function isCompleteMarkdownHeading(line) {
    return /^(#{1,6})[ \t]+\S/.test(String(line || ""));
  }

  /** 流式过程中仅有 `#`/`### `/`##\t` 尚无标题正文。 */
  function isStreamingHeadingPrefix(line) {
    return /^(#{1,6})([ \t]*)$/.test(String(line || ""));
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
    // 硬护栏：任何分支都不得让 idx 停滞（流式 `### ` 曾导致死循环卡死「运行中」）
    let guard = 0;
    const guardLimit = Math.max(64, lines.length * 4 + 64);
    while (idx < lines.length) {
      if (++guard > guardLimit) {
        while (idx < lines.length) {
          const rest = lines[idx];
          if (String(rest || "").trim()) {
            out.push(`<p class="md-p">${escapeHtml(rest)}</p>`);
          }
          idx += 1;
        }
        break;
      }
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
      // 流式半截标题：先按段落展示，等后续 delta 补全后再变成真正 h1–h6
      if (isStreamingHeadingPrefix(rawLine)) {
        out.push(`<p class="md-p">${escapeHtml(rawLine)}</p>`);
        idx += 1;
        continue;
      }
      const heading = /^(#{1,6})[ \t]+(.+)$/.exec(rawLine);
      if (heading && String(heading[2] || "").trim()) {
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
          if (isCompleteMarkdownHeading(rowLine) || isStreamingHeadingPrefix(rowLine)) break;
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
      const paraStart = idx;
      const para = [];
      while (idx < lines.length) {
        const line = lines[idx];
        const t = line.trim();
        if (!t) break;
        if (t.startsWith("@@BLOCK")) break;
        // 只在「完整标题」处断开段落；半截 `### ` 已在上方单独处理
        if (isCompleteMarkdownHeading(line) || isStreamingHeadingPrefix(line)) break;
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
      if (!para.length) {
        // 保底：绝不停滞（历史上 `### ` 会在此空转）
        out.push(`<p class="md-p">${escapeHtml(lines[paraStart] || "")}</p>`);
        idx = Math.max(idx, paraStart + 1);
        continue;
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
    try {
      wrap.innerHTML = renderMarkdown(text);
    } catch (err) {
      // 单条渲染异常不得中断流式接收 / done 状态切换
      wrap.textContent = String(text || "");
    }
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
    if (kindName === "plan") {
      appendPlanActions(event.payload || {});
      return;
    }
    if (kindName === "plan_mode") {
      setPlanModeUi(!!(event.payload && event.payload.enabled));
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
    if (kindName === "auto_review") {
      const msg =
        (event.payload && (event.payload.message || event.payload.reason)) ||
        "自动审查事件";
      appendSystemMessage(String(msg));
      return;
    }
    if (kindName === "goal") {
      const g = event.payload;
      if (g && g.description) {
        appendSystemMessage(
          `目标：${g.description} · ${g.status_label || g.status || ""} · ${g.round || 0}/${
            g.max_rounds || 5
          }`
        );
      } else {
        appendSystemMessage("目标已清除");
      }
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
    closeThreadMenu();
    const all = threads || [];
    const pinned = all.filter((t) => t.pinned && !t.archived && matchesSearch(t.title));
    const recent = all.filter(
      (t) => !t.pinned && (state.showArchived ? t.archived : !t.archived) && matchesSearch(t.title)
    );
    if (el.pinnedSection) el.pinnedSection.hidden = pinned.length === 0;
    if (el.pinnedList) {
      el.pinnedList.innerHTML = "";
      for (const t of pinned) el.pinnedList.appendChild(buildThreadItem(t));
    }
    el.threadList.innerHTML = "";
    if (!recent.length) {
      const li = document.createElement("li");
      li.innerHTML = `<button type="button" class="thread-item muted"><span class="thread-title">${
        state.showArchived ? "暂无归档会话" : "暂无会话"
      }</span></button>`;
      el.threadList.appendChild(li);
    } else {
      for (const t of recent) el.threadList.appendChild(buildThreadItem(t));
    }
    if (el.btnShowArchived) {
      const hasArchived = all.some((t) => t.archived);
      el.btnShowArchived.hidden = !hasArchived && !state.showArchived;
      el.btnShowArchived.textContent = state.showArchived ? "最近" : "已归档";
    }
    syncActiveThreadHeaderTitle(threads);
    renderProjects(state.projectsCache);
    if (state.activityOpen) renderActivityPanel();
  }

  function buildThreadItem(t) {
    const li = document.createElement("li");
    li.className = "thread-item-row" + (t.unread ? " thread-unread" : "");
    li.style.position = "relative";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "thread-item thread-main" + (t.id === state.threadId ? " active" : "");
    if (t.unread) {
      const dot = document.createElement("span");
      dot.className = "thread-unread-dot";
      dot.title = "未读";
      dot.setAttribute("aria-label", "未读");
      btn.appendChild(dot);
    }
    const title = document.createElement("span");
    title.className = "thread-title";
    title.textContent = t.title || "会话";
    btn.appendChild(title);
    if (t.worktree) {
      const tag = document.createElement("span");
      tag.className = "thread-wt-tag";
      tag.textContent = t.worktree_branch ? `WT · ${t.worktree_branch}` : "Worktree";
      tag.title = t.worktree_path || "";
      btn.appendChild(tag);
    }
    if (t.plan_mode) {
      const tag = document.createElement("span");
      tag.className = "thread-wt-tag";
      tag.textContent = "计划";
      btn.appendChild(tag);
    }
    if (t.status === "waiting_approval") {
      const pill = document.createElement("span");
      pill.className = "pill-pending";
      pill.textContent = "待审批";
      btn.appendChild(pill);
    } else if (t.status === "running") {
      const pill = document.createElement("span");
      pill.className = "pill-pending";
      pill.textContent = "运行中";
      btn.appendChild(pill);
    }
    btn.addEventListener("click", () => selectThread(t.id));
    const more = document.createElement("button");
    more.type = "button";
    more.className = "thread-more";
    more.title = "更多";
    more.textContent = "…";
    more.addEventListener("click", (ev) => {
      ev.stopPropagation();
      openThreadMenu(t, more);
    });
    li.appendChild(btn);
    li.appendChild(more);
    return li;
  }

  function closeThreadMenu() {
    if (state.threadMenu && state.threadMenu.isConnected) state.threadMenu.remove();
    state.threadMenu = null;
  }

  function openThreadMenu(thread, anchor) {
    closeThreadMenu();
    const menu = document.createElement("div");
    menu.className = "thread-menu";
    const items = [
      { label: thread.pinned ? "取消置顶" : "置顶", run: () => patchThread(thread.id, { pinned: !thread.pinned }) },
      { label: "重命名", run: () => renameThread(thread.id, thread.title) },
      { label: thread.archived ? "取消归档" : "归档", run: () => patchThread(thread.id, { archived: !thread.archived }) },
      {
        label: thread.unread ? "标为已读" : "标记未读",
        run: () => patchThread(thread.id, { unread: !thread.unread }),
      },
    ];
    for (const item of items) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = item.label;
      b.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        closeThreadMenu();
        try {
          await item.run();
        } catch (err) {
          showToast(err.message || String(err), { error: true });
        }
      });
      menu.appendChild(b);
    }
    const rect = anchor.getBoundingClientRect();
    menu.style.position = "fixed";
    menu.style.top = `${rect.bottom + 4}px`;
    menu.style.left = `${Math.max(8, rect.right - 160)}px`;
    document.body.appendChild(menu);
    state.threadMenu = menu;
  }

  async function patchThread(id, body) {
    await api(`/v1/threads/${id}`, { method: "PATCH", body: JSON.stringify(body) });
    await refreshThreads();
  }

  async function renameThread(id, current) {
    const next = await showPromptDialog("重命名会话", {
      label: "标题",
      initial: current || "",
      placeholder: "会话标题",
    });
    if (next == null || !String(next).trim()) return;
    await patchThread(id, { title: String(next).trim() });
    if (id === state.threadId && el.threadTitle) el.threadTitle.textContent = String(next).trim();
  }

  function renderActivityPanel() {
    if (!el.activityPanel) return;
    const items = (state.threadsCache || []).filter(
      (t) => t.status === "running" || t.status === "waiting_approval" || t.unread
    );
    if (el.activityEmpty) el.activityEmpty.hidden = items.length > 0;
    if (el.activityList) {
      el.activityList.innerHTML = "";
      for (const t of items) {
        const li = document.createElement("li");
        const btn = document.createElement("button");
        btn.type = "button";
        const title = document.createElement("span");
        title.className = "act-title";
        title.textContent = t.title || "会话";
        const meta = document.createElement("span");
        meta.className = "act-meta";
        meta.textContent = statusLabel(t.status) + (t.unread ? " · 未读" : "");
        btn.appendChild(title);
        btn.appendChild(meta);
        btn.addEventListener("click", () => {
          setActivityOpen(false);
          selectThread(t.id).catch((err) => showToast(err.message, { error: true }));
        });
        li.appendChild(btn);
        el.activityList.appendChild(li);
      }
    }
  }

  function setActivityOpen(open) {
    state.activityOpen = Boolean(open);
    if (el.activityPanel) el.activityPanel.hidden = !state.activityOpen;
    if (state.activityOpen) {
      if (el.sidebarSearch) el.sidebarSearch.hidden = true;
      renderActivityPanel();
    }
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
    const running =
      state.threadStatus === "running" || state.threadStatus === "waiting_approval";
    const hasPayload = hasPendingPayload();
    if (running && !hasPayload) {
      el.btnSend.disabled = false;
      el.btnSend.classList.add("stop");
      el.btnSend.textContent = "■";
      el.btnSend.title = "停止";
      el.btnSend.type = "button";
    } else if (running && hasPayload) {
      el.btnSend.disabled = false;
      el.btnSend.classList.remove("stop");
      el.btnSend.textContent = "↑";
      el.btnSend.title = "加入队列";
      el.btnSend.type = "submit";
    } else {
      el.btnSend.classList.remove("stop");
      el.btnSend.textContent = "↑";
      el.btnSend.title = "发送";
      el.btnSend.type = "submit";
      el.btnSend.disabled = el.chatInput.disabled || !hasPayload;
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
        showToast(err.message || String(err), { error: true });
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
    setComposerEnabled(true);
    if (el.composerHint) {
      if (status === "running") {
        el.composerHint.textContent = "任务进行中，可继续发送后续指令或点 ■ 停止";
      } else if (status === "waiting_approval") {
        el.composerHint.textContent = "等待批准；可继续输入后续指令（将暂存）";
      } else {
        el.composerHint.textContent = "";
      }
    }
    if (el.modelSelect) {
      el.modelSelect.disabled = !state.threadId;
    }
    updateSendButton();
    // 运行中/待审批：启动轻量校准，防止 SSE/长轮询漏收 done 后永远卡在「运行中」
    if (status === "running" || status === "waiting_approval") {
      ensureBusyWatchdog();
    } else {
      clearBusyWatchdog();
    }
  }

  function clearBusyWatchdog() {
    if (state.busyWatchTimer) {
      clearInterval(state.busyWatchTimer);
      state.busyWatchTimer = null;
    }
  }

  function ensureBusyWatchdog() {
    if (state.busyWatchTimer) return;
    state.busyWatchTimer = setInterval(() => {
      const tid = state.threadId;
      if (!tid) return;
      if (state.threadStatus !== "running" && state.threadStatus !== "waiting_approval") {
        clearBusyWatchdog();
        return;
      }
      syncThreadFromServer(tid).catch(() => {});
    }, 2500);
  }

  /**
   * 断线/漏事件兜底：拉取会话详情状态，并按 after=lastEventId 补齐缺失事件。
   * 一旦后端已是 idle，立刻退出「运行中」并渲染最终 assistant。
   */
  async function syncThreadFromServer(tid) {
    if (!tid || state.threadId !== tid) return;
    const detail = await api(`/v1/threads/${tid}`);
    if (state.threadId !== tid) return;
    if (detail && detail.status) {
      setThreadStatus(detail.status);
    }
    if (detail && detail.title && el.threadTitle) {
      el.threadTitle.textContent = detail.title;
    }
    const data = await api(`/v1/threads/${tid}/events?after=${state.lastEventId}`);
    if (state.threadId !== tid) return;
    if (data.truncated) {
      showTruncationNotice(data.truncated_before_id || 0);
    }
    for (const event of data.events || []) {
      try {
        handleEvent(event);
      } catch (err) {
        console.error("syncThreadFromServer handleEvent failed", err);
      }
      state.lastEventId = Math.max(state.lastEventId, event.id || 0);
    }
    refreshThreads().catch(() => {});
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

  function splitDiffHunks(diffText) {
    const lines = String(diffText || "").split("\n");
    const header = [];
    const hunks = [];
    let current = null;
    for (const line of lines) {
      if (line.startsWith("diff ") || line.startsWith("index ") || line.startsWith("--- ") || line.startsWith("+++ ")) {
        if (!current) header.push(line);
        else current.lines.push(line);
        continue;
      }
      if (line.startsWith("@@")) {
        current = { header: line, lines: [line] };
        hunks.push(current);
        continue;
      }
      if (current) current.lines.push(line);
      else header.push(line);
    }
    return { header, hunks };
  }

  function buildHunkPatch(filePath, headerLines, hunkLines) {
    const path = String(filePath || "").replace(/\\/g, "/");
    const hasGitHeader = headerLines.some((l) => l.startsWith("diff --git"));
    const parts = [];
    if (hasGitHeader) {
      parts.push(...headerLines);
    } else {
      parts.push(`diff --git a/${path} b/${path}`);
      parts.push(`--- a/${path}`);
      parts.push(`+++ b/${path}`);
    }
    parts.push(...hunkLines);
    return parts.join("\n") + "\n";
  }

  function renderDiffLines(text, filePath) {
    el.diffViewBody.innerHTML = "";
    const { header, hunks } = splitDiffHunks(text);
    if (!hunks.length) {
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
      return;
    }
    for (const hunk of hunks) {
      const block = document.createElement("div");
      block.className = "diff-hunk-block";
      const bar = document.createElement("div");
      bar.className = "diff-hunk-actions";
      const mkBtn = (label, action, danger) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "btn ghost tiny" + (danger ? " danger" : "");
        b.textContent = label;
        b.addEventListener("click", async (ev) => {
          ev.stopPropagation();
          const patch = buildHunkPatch(filePath, header, hunk.lines);
          try {
            if (action === "revert") {
              const ok = await showConfirm("还原改动块", "确定还原此改动块？此操作不可撤销。", {
                okText: "还原",
                danger: true,
              });
              if (!ok) return;
            }
            await gitAction(action, [], patch);
            showToast(action === "stage" ? "已暂存改动块" : action === "unstage" ? "已取消暂存改动块" : "已还原改动块");
          } catch (err) {
            showToast(err.message || String(err), { error: true });
          }
        });
        return b;
      };
      const scope = state.diffScope || "unstaged";
      if (scope === "staged") {
        bar.appendChild(mkBtn("取消暂存块", "unstage"));
      } else {
        bar.appendChild(mkBtn("暂存块", "stage"));
        bar.appendChild(mkBtn("还原块", "revert", true));
      }
      block.appendChild(bar);
      for (const line of hunk.lines) {
        const span = document.createElement("div");
        span.className = "diff-line";
        if (line.startsWith("+") && !line.startsWith("+++")) span.classList.add("add");
        else if (line.startsWith("-") && !line.startsWith("---")) span.classList.add("del");
        else if (line.startsWith("@@")) span.classList.add("hunk");
        span.textContent = line || " ";
        block.appendChild(span);
      }
      el.diffViewBody.appendChild(block);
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
    renderDiffLines(file.diff || "（无 diff 内容）", file.path);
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
          const scope = state.diffScope || "unstaged";
          const data = await api(
            `/v1/workspace/diff?scope=${encodeURIComponent(scope)}&_=${Date.now()}${
              state.threadId ? `&thread_id=${encodeURIComponent(state.threadId)}` : ""
            }`
          );
          renderDiffList(data);
        } catch (err) {
          if (el.diffError) {
            el.diffError.hidden = false;
            el.diffError.textContent = err.message || "加载改动失败";
          }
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

  function promptCustomModel(initial) {
    return new Promise((resolve) => {
      const dialog = el.modelCustomDialog;
      const input = el.modelCustomInput;
      if (!dialog || !input) {
        resolve(null);
        return;
      }
      input.value = String(initial || "");
      const onClose = () => {
        dialog.removeEventListener("close", onClose);
        if (dialog.returnValue === "ok") {
          const typed = String(input.value || "").trim();
          resolve(typed || null);
        } else {
          resolve(null);
        }
      };
      dialog.addEventListener("close", onClose);
      if (!dialog.open) dialog.showModal();
      input.focus();
      input.select();
    });
  }

  if (el.btnModelCustomCancel) {
    el.btnModelCustomCancel.addEventListener("click", () => {
      if (el.modelCustomDialog && el.modelCustomDialog.open) {
        el.modelCustomDialog.close("cancel");
      }
    });
  }

  /* ---------- theme / layout ---------- */

  function resolveTheme(pref) {
    if (pref === "system") {
      try {
        return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
          ? "dark"
          : "light";
      } catch (_) {
        return "light";
      }
    }
    return pref === "dark" ? "dark" : "light";
  }

  function applyTheme(themeOrPref, { asPref = false, persist = true } = {}) {
    let pref = themeOrPref;
    if (asPref || themeOrPref === "system" || themeOrPref === "dark" || themeOrPref === "light") {
      state.themePref =
        themeOrPref === "system" ? "system" : themeOrPref === "dark" ? "dark" : "light";
      pref = state.themePref;
      try {
        localStorage.setItem(THEME_PREF_KEY, pref);
      } catch (_) {}
    }
    const t = resolveTheme(state.themePref || pref || "light");
    document.documentElement.setAttribute("data-theme", t);
    try {
      localStorage.setItem(THEME_KEY, t);
    } catch (_) {}
    if (persist) {
      api("/v1/settings", {
        method: "PATCH",
        body: JSON.stringify({ theme: state.themePref || "light" }),
      }).catch(() => {});
    }
  }

  function toggleTheme() {
    const cur = state.themePref || "light";
    const next = cur === "dark" ? "light" : cur === "light" ? "dark" : "light";
    applyTheme(next, { asPref: true });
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
    for (const id of ["launcher", "review", "files", "terminal", "sidechat", "plugins", "automations", "browser"]) {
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
    if (tab.kind === "terminal") ensurePtyTerminal().catch((err) => showToast(err.message, { error: true }));
    if (tab.kind === "plugins") refreshPluginsPanel().catch((err) => showToast(err.message, { error: true }));
    if (tab.kind === "automations") refreshAutomationsPanel().catch((err) => showToast(err.message, { error: true }));
    if (tab.kind === "browser") {
      /* preview ready */
    }
    if (tab.kind === "sidechat") {
      startSidechatPolling();
      if (el.sidechatInput) el.sidechatInput.focus();
    }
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
    const data = await api(
      `/v1/workspace/files?path=${encodeURIComponent(state.filesPath)}${
        state.threadId ? `&thread_id=${encodeURIComponent(state.threadId)}` : ""
      }`
    );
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
          loadFiles(entry.path).catch((err) => showToast(err.message, { error: true }));
        } else {
          openFileTab(entry.path).catch((err) => showToast(err.message, { error: true }));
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
        openFileTab(entry.path).catch((err) => showToast(err.message, { error: true }));
      });
      li.appendChild(btn);
      el.libraryList.appendChild(li);
    }
  }

  function renderPlugins() {
    openTab("plugins", "插件");
    refreshPluginsPanel().catch((err) => showToast(err.message, { error: true }));
  }

  async function refreshPluginsPanel() {
    const tab = state.pluginsTab || "skills";
    document.querySelectorAll(".plugins-tab").forEach((b) => {
      b.classList.toggle("active", b.getAttribute("data-plugins-tab") === tab);
    });
    if (el.pluginsSkills) el.pluginsSkills.hidden = tab !== "skills";
    if (el.pluginsMcp) el.pluginsMcp.hidden = tab !== "mcp";
    if (el.pluginsInstalled) el.pluginsInstalled.hidden = tab !== "installed";
    if (tab === "skills") await renderSkillsPane();
    else if (tab === "mcp") await renderMcpPane();
    else await renderInstalledPluginsPane();
  }

  async function renderSkillsPane() {
    if (!el.pluginsSkills) return;
    const data = await api("/v1/skills");
    const skills = data.skills || [];
    el.pluginsSkills.innerHTML = "";
    const actions = document.createElement("div");
    actions.className = "row";
    actions.innerHTML = "";
    const btnNew = document.createElement("button");
    btnNew.type = "button";
    btnNew.className = "btn";
    btnNew.textContent = "新建 Skill";
    btnNew.addEventListener("click", async () => {
      const name = await showPromptDialog("新建 Skill", { label: "名称", initial: "my-skill" });
      if (!name) return;
      const desc = await showPromptDialog("新建 Skill", { label: "简介", initial: "" });
      await api("/v1/skills", { method: "POST", body: JSON.stringify({ name, description: desc || name }) });
      showToast("已创建 Skill");
      await renderSkillsPane();
    });
    const btnImport = document.createElement("button");
    btnImport.type = "button";
    btnImport.className = "btn ghost";
    btnImport.textContent = "导入本地目录";
    btnImport.addEventListener("click", async () => {
      const path = await showPromptDialog("导入 Skill", { label: "本地目录路径（含 SKILL.md）", initial: "" });
      if (!path) return;
      await api("/v1/skills/import", { method: "POST", body: JSON.stringify({ path }) });
      showToast("已导入 Skill");
      await renderSkillsPane();
    });
    actions.appendChild(btnNew);
    actions.appendChild(btnImport);
    el.pluginsSkills.appendChild(actions);
    for (const s of skills) {
      const card = document.createElement("div");
      card.className = "plugin-card";
      const h = document.createElement("h3");
      h.textContent = `$${s.name}`;
      const p = document.createElement("p");
      p.textContent = `${s.description || ""} · ${s.source}`;
      const row = document.createElement("div");
      row.className = "row";
      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "btn";
      toggle.textContent = s.enabled ? "停用" : "启用";
      toggle.addEventListener("click", async () => {
        await api(`/v1/skills/${encodeURIComponent(s.name)}/enabled`, {
          method: "POST",
          body: JSON.stringify({ enabled: !s.enabled }),
        });
        await renderSkillsPane();
      });
      const view = document.createElement("button");
      view.type = "button";
      view.className = "btn ghost";
      view.textContent = "查看 SKILL.md";
      view.addEventListener("click", async () => {
        const detail = await api(`/v1/skills/${encodeURIComponent(s.name)}`);
        let pre = card.querySelector(".skill-preview");
        if (!pre) {
          pre = document.createElement("pre");
          pre.className = "skill-preview";
          card.appendChild(pre);
        }
        pre.textContent = detail.body || "";
      });
      row.appendChild(toggle);
      row.appendChild(view);
      card.appendChild(h);
      card.appendChild(p);
      card.appendChild(row);
      el.pluginsSkills.appendChild(card);
    }
  }

  async function renderMcpPane() {
    if (!el.pluginsMcp) return;
    const data = await api("/v1/mcp/servers");
    const servers = data.servers || [];
    el.pluginsMcp.innerHTML = "";
    const add = document.createElement("button");
    add.type = "button";
    add.className = "btn";
    add.textContent = "新增 MCP 服务器";
    add.addEventListener("click", async () => {
      const name = await showPromptDialog("MCP 服务器", { label: "名称", initial: "local" });
      if (!name) return;
      const command = await showPromptDialog("MCP STDIO", { label: "command（留空则用 HTTP url）", initial: "" });
      let config = {};
      if (command && command.trim()) {
        const args = await showPromptDialog("MCP STDIO", { label: "args（空格分隔）", initial: "" });
        config = { command: command.trim(), args: (args || "").trim() ? args.trim().split(/\s+/) : [] };
      } else {
        const url = await showPromptDialog("MCP HTTP", {
          label: "url",
          initial: "http://127.0.0.1:8080/mcp",
        });
        if (!url) return;
        config = { url: url.trim() };
      }
      await api("/v1/mcp/servers", { method: "POST", body: JSON.stringify({ name, config }) });
      showToast("已保存 MCP 配置");
      await renderMcpPane();
    });
    el.pluginsMcp.appendChild(add);
    for (const s of servers) {
      const card = document.createElement("div");
      card.className = "plugin-card";
      const h = document.createElement("h3");
      h.textContent = s.name;
      const p = document.createElement("p");
      const tools = (s.tools || []).map((t) => t.name).join(", ");
      p.textContent = `${s.transport} · ${s.status}${s.error ? " · " + s.error : ""}${tools ? " · 工具: " + tools : ""}`;
      const row = document.createElement("div");
      row.className = "row";
      const test = document.createElement("button");
      test.type = "button";
      test.className = "btn";
      test.textContent = "测试连接";
      test.addEventListener("click", async () => {
        const r = await api(`/v1/mcp/servers/${encodeURIComponent(s.name)}/test`, { method: "POST", body: "{}" });
        showToast(r.ok ? `已连接，发现 ${(r.tools || []).length} 个工具` : r.error || "失败", { error: !r.ok });
        await renderMcpPane();
      });
      const en = document.createElement("button");
      en.type = "button";
      en.className = "btn ghost";
      en.textContent = s.enabled ? "停用" : "启用";
      en.addEventListener("click", async () => {
        await api(`/v1/mcp/servers/${encodeURIComponent(s.name)}/enabled`, {
          method: "POST",
          body: JSON.stringify({ enabled: !s.enabled }),
        });
        await renderMcpPane();
      });
      const del = document.createElement("button");
      del.type = "button";
      del.className = "btn ghost";
      del.textContent = "删除";
      del.addEventListener("click", async () => {
        const ok = await showConfirm("删除 MCP", `确定删除服务器「${s.name}」？`, { danger: true });
        if (!ok) return;
        await api(`/v1/mcp/servers/${encodeURIComponent(s.name)}`, { method: "DELETE" });
        await renderMcpPane();
      });
      row.appendChild(test);
      row.appendChild(en);
      row.appendChild(del);
      card.appendChild(h);
      card.appendChild(p);
      card.appendChild(row);
      el.pluginsMcp.appendChild(card);
    }
  }

  async function renderInstalledPluginsPane() {
    if (!el.pluginsInstalled) return;
    const data = await api("/v1/plugins");
    const items = data.plugins || [];
    el.pluginsInstalled.innerHTML = "";
    const imp = document.createElement("button");
    imp.type = "button";
    imp.className = "btn";
    imp.textContent = "从本地文件夹导入插件包";
    imp.addEventListener("click", async () => {
      const path = await showPromptDialog("导入插件", {
        label: "插件目录（含 .lingshu-plugin/plugin.json）",
        initial: "",
      });
      if (!path) return;
      await api("/v1/plugins/import", { method: "POST", body: JSON.stringify({ path }) });
      showToast("已导入插件");
      await renderInstalledPluginsPane();
    });
    el.pluginsInstalled.appendChild(imp);
    if (!items.length) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = "尚未安装本地插件包。";
      el.pluginsInstalled.appendChild(empty);
      return;
    }
    for (const p of items) {
      const card = document.createElement("div");
      card.className = "plugin-card";
      card.innerHTML = `<h3></h3><p></p>`;
      card.querySelector("h3").textContent = `${p.name}${p.version ? " · " + p.version : ""}`;
      card.querySelector("p").textContent = p.description || p.path || "";
      const row = document.createElement("div");
      row.className = "row";
      const en = document.createElement("button");
      en.type = "button";
      en.className = "btn";
      en.textContent = p.enabled ? "停用" : "启用";
      en.addEventListener("click", async () => {
        await api(`/v1/plugins/${encodeURIComponent(p.id)}/enabled`, {
          method: "POST",
          body: JSON.stringify({ enabled: !p.enabled }),
        });
        await renderInstalledPluginsPane();
      });
      const un = document.createElement("button");
      un.type = "button";
      un.className = "btn ghost";
      un.textContent = "卸载";
      un.addEventListener("click", async () => {
        const ok = await showConfirm("卸载插件", `确定卸载「${p.name}」？`, { danger: true });
        if (!ok) return;
        await api(`/v1/plugins/${encodeURIComponent(p.id)}`, { method: "DELETE" });
        await renderInstalledPluginsPane();
      });
      row.appendChild(en);
      row.appendChild(un);
      card.appendChild(row);
      el.pluginsInstalled.appendChild(card);
    }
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
          openFileTab(entry.path).catch((err) => showToast(err.message, { error: true }));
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
      const mode = s.approval_mode || (s.auto_approve ? "full" : "ask");
      el.approveMode.value = ["ask", "approve_for_me", "full"].includes(mode) ? mode : "ask";
      syncApproveModeLabel();
    }
    if (s.theme && ["light", "dark", "system"].includes(s.theme)) {
      applyTheme(s.theme, { asPref: true, persist: false });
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
      // 168×168 落入 200×200 + 16px 白边静区内，避免圆角/overflow 裁切定位角
      // eslint-disable-next-line no-new
      new QRCode(el.qrcode, {
        text: c.pair_uri,
        width: 168,
        height: 168,
        colorDark: "#000000",
        colorLight: "#ffffff",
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
      showToast(err.message, { error: true });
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

  function clearComposerInput() {
    if (el.chatInput) el.chatInput.value = "";
    clearPendingAttachments();
    autosizeInput();
    updateSendButton();
  }

  function clearChatView() {
    state.threadId = null;
    state.lastEventId = 0;
    state.polling = false;
    state.pendingApprovalId = null;
    state.pendingApprovalReason = "";
    state.streamNode = null;
    state.streamText = "";
    // 切到「新聊天」时清掉上一会话的排队条，避免残留「已排队」提示。
    state.queueItems = [];
    renderQueueBar();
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
    // 必须清空输入框：否则会把上一会话草稿带进「新聊天」（清单第 19 项）。
    // 上一会话草稿已在调用方 persistCurrentDraft() 中按 threadId 保存，不会丢。
    clearComposerInput();
  }

  function loadDrafts() {
    try {
      state.drafts = JSON.parse(localStorage.getItem(DRAFT_KEY) || "{}") || {};
    } catch (_) {
      state.drafts = {};
    }
    try {
      state.lastPrompts = JSON.parse(localStorage.getItem(LAST_PROMPT_KEY) || "{}") || {};
    } catch (_) {
      state.lastPrompts = {};
    }
    try {
      state.sendKey = localStorage.getItem(SEND_KEY) || "enter";
    } catch (_) {
      state.sendKey = "enter";
    }
    try {
      state.themePref = localStorage.getItem(THEME_PREF_KEY) || localStorage.getItem(THEME_KEY) || "light";
    } catch (_) {
      state.themePref = "light";
    }
    try {
      state.reasoningEffort = localStorage.getItem(REASONING_KEY) || "medium";
    } catch (_) {
      state.reasoningEffort = "medium";
    }
  }

  function saveDrafts() {
    try {
      localStorage.setItem(DRAFT_KEY, JSON.stringify(state.drafts || {}));
    } catch (_) {}
  }

  function persistCurrentDraft() {
    if (!state.threadId) return;
    const draft = {
      text: el.chatInput ? el.chatInput.value : "",
      attachments: (state.pendingAttachments || []).map((a) => ({ ...a })),
      workspace_paths: (state.pendingWorkspacePaths || []).slice(),
    };
    state.drafts[state.threadId] = draft;
    saveDrafts();
    // 同步写入服务端 threads.json，避免 Alt+F4 / 关窗来不及跑卸载事件
    const tid = state.threadId;
    const empty = !String(draft.text || "").trim() && !(draft.attachments || []).length && !(draft.workspace_paths || []).length;
    api(`/v1/threads/${tid}`, {
      method: "PATCH",
      body: JSON.stringify({ draft: empty ? null : draft }),
    }).catch(() => {});
  }

  function flushDraftSync() {
    if (!state.threadId || !state.token) return;
    persistCurrentDraft();
    try {
      const draft = state.drafts[state.threadId] || {
        text: el.chatInput ? el.chatInput.value : "",
        attachments: (state.pendingAttachments || []).map((a) => ({ ...a })),
        workspace_paths: (state.pendingWorkspacePaths || []).slice(),
      };
      const empty =
        !String(draft.text || "").trim() &&
        !(draft.attachments || []).length &&
        !(draft.workspace_paths || []).length;
      const xhr = new XMLHttpRequest();
      xhr.open("PATCH", `/v1/threads/${state.threadId}`, false);
      xhr.setRequestHeader("Content-Type", "application/json");
      xhr.setRequestHeader("X-Lingshu-Token", state.token);
      xhr.send(JSON.stringify({ draft: empty ? null : draft }));
    } catch (_) {}
  }

  function restoreDraft(id, serverDraft) {
    const draft =
      (serverDraft && typeof serverDraft === "object" ? serverDraft : null) ||
      (state.drafts && state.drafts[id]) ||
      null;
    clearPendingAttachments();
    if (!draft) {
      if (el.chatInput) el.chatInput.value = "";
      autosizeInput();
      return;
    }
    if (el.chatInput) el.chatInput.value = draft.text || "";
    state.pendingAttachments = Array.isArray(draft.attachments) ? draft.attachments.slice() : [];
    state.pendingWorkspacePaths = Array.isArray(draft.workspace_paths)
      ? draft.workspace_paths.slice()
      : [];
    state.drafts[id] = {
      text: draft.text || "",
      attachments: state.pendingAttachments.slice(),
      workspace_paths: state.pendingWorkspacePaths.slice(),
    };
    saveDrafts();
    renderComposerAttachments();
    autosizeInput();
  }

  function clearDraft(id) {
    if (!id || !state.drafts) return;
    delete state.drafts[id];
    saveDrafts();
    api(`/v1/threads/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ draft: null }),
    }).catch(() => {});
  }

  async function selectThread(id, { restoreComposer = true } = {}) {
    if (state.threadId && state.threadId !== id) {
      persistCurrentDraft();
    }
    state.threadId = id;
    state.lastEventId = 0;
    state.polling = false;
    clearBusyWatchdog();
    state.pendingApprovalId = null;
    state.pendingApprovalReason = "";
    state.queueItems = [];
    updateApprovalBanner();
    renderQueueBar();
    el.chatLog.innerHTML = "";
    if (el.reviewLog) el.reviewLog.innerHTML = "";
    state.streamNode = null;
    state.streamText = "";
    closeProcessGroup();
    if (el.truncateBanner) el.truncateBanner.hidden = true;
    await refreshThreads();
    const detail = await api(`/v1/threads/${id}`);
    // ensureThread 创建会话后立刻发消息时，不能 restoreDraft(空) 清掉用户刚选的附件。
    if (restoreComposer) {
      restoreDraft(id, detail.draft || null);
    }
    el.threadTitle.textContent = detail.title || "会话";
    setThreadStatus(detail.status);
    setPlanModeUi(!!detail.plan_mode);
    state.queueItems = Array.isArray(detail.queue) ? detail.queue : [];
    renderQueueBar();
    if (detail.truncated) {
      showTruncationNotice(detail.truncated_before_id || 0);
    }
    for (const event of detail.events || []) {
      try {
        handleEvent(event, { initial: true });
      } catch (err) {
        console.error("selectThread handleEvent failed", err);
      }
      state.lastEventId = Math.max(state.lastEventId, event.id || 0);
    }
    for (const approval of detail.approvals || []) {
      showApproval(approval.id, approval.reason);
    }
    if (detail.unread) {
      patchThread(id, { unread: false }).catch(() => {});
    }
    updateEmptyState();
    await refreshDiff();
    startPolling();
    pushNavHistory(id);
    if (el.chatInput) el.chatInput.focus();
  }


  function closeAllMenus() {
    state.openMenu = null;
    document.querySelectorAll(".menu-root.open").forEach((n) => n.classList.remove("open"));
    document.querySelectorAll(".menu-dropdown").forEach((n) => {
      n.hidden = true;
    });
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

  function showHelp(title, body) {
    if (!el.helpDialog) {
      showToast(`${title}\n\n${body}`, { error: true });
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
      showToast("暂无助手回复可复制", { error: true });
      return;
    }
    if (navigator.clipboard) {
      navigator.clipboard.writeText(text).then(
        () => {},
        () => showToast("复制失败", { error: true })
      );
    } else {
      showToast("当前环境不支持剪贴板", { error: true });
    }
  }

  function runMenuAction(action) {
    closeAllMenus();
    switch (action) {
      case "new-chat":
        persistCurrentDraft();
        clearChatView();
        createNewThread()
          .then(() => el.chatInput && el.chatInput.focus())
          .catch((err) => showToast(err.message, { error: true }));
        break;
      case "new-window": {
        try {
          const bridge = window.pywebview && window.pywebview.api;
          if (bridge && typeof bridge.new_window === "function") {
            Promise.resolve(bridge.new_window())
              .then((result) => {
                const r = result || {};
                if (!r.ok) showToast(r.error || "新建窗口失败", { error: true });
              })
              .catch((err) => showToast(err.message || String(err), { error: true }));
            break;
          }
        } catch (_) {}
        showToast("仅电脑端原生窗口支持新建窗口", { error: true });
        break;
      }
      case "open-folder":
        addProjectFolderFromSidebar().catch((err) =>
          showToast(err.message || String(err), { error: true })
        );
        break;
      case "open-files":
        openTab("files", "文件");
        loadFiles(state.filesPath).catch((err) => showToast(err.message, { error: true }));
        break;
      case "edit-cut":
        document.execCommand("cut");
        break;
      case "edit-copy":
        document.execCommand("copy");
        break;
      case "edit-paste":
        document.execCommand("paste");
        break;
      case "open-settings":
        openSettings().catch((err) => showToast(err.message, { error: true }));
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
        ensurePtyTerminal().catch((err) => showToast(err.message, { error: true }));
        break;
      case "open-plugins":
        renderPlugins();
        break;
      case "toggle-plan-mode":
        togglePlanMode().catch((err) => showToast(err.message, { error: true }));
        break;
      case "start-goal":
        startGoalFromUi().catch((err) => showToast(err.message, { error: true }));
        break;
      case "open-browser":
        openTab("browser", "浏览器");
        break;
      case "open-automations":
        openTab("automations", "定时任务");
        break;
      case "new-worktree":
        state.sessionMode = "worktree";
        syncSessionModeToggle();
        createNewThread().catch((err) => showToast(err.message, { error: true }));
        break;
      case "open-sidechat":
        openTab("sidechat", "侧边聊天");
        break;
      case "window-minimize":
        try {
          const bridge = window.pywebview && window.pywebview.api;
          if (bridge && typeof bridge.minimize_window === "function") bridge.minimize_window();
        } catch (_) {}
        break;
      case "window-close":
        try {
          flushDraftSync();
          const bridge = window.pywebview && window.pywebview.api;
          if (bridge && typeof bridge.close_window === "function") bridge.close_window();
          else window.close();
        } catch (_) {
          window.close();
        }
        break;
      case "help-shortcuts":
        openSettingsTab("shortcuts");
        openSettings().catch(() => {});
        break;
      case "focus-model":
        if (el.modelSelect) el.modelSelect.focus();
        break;
      case "rename-thread":
        if (state.threadId) {
          const cur = (state.threadsCache || []).find((t) => t.id === state.threadId);
          renameThread(state.threadId, (cur && cur.title) || el.threadTitle.textContent).catch(
            (err) => showToast(err.message, { error: true })
          );
        }
        break;
      case "pin-thread":
        if (state.threadId) {
          const cur = (state.threadsCache || []).find((t) => t.id === state.threadId);
          patchThread(state.threadId, { pinned: !(cur && cur.pinned) }).catch((err) =>
            showToast(err.message, { error: true })
          );
        }
        break;
      case "archive-thread":
        if (state.threadId) {
          const cur = (state.threadsCache || []).find((t) => t.id === state.threadId);
          const archiving = !(cur && cur.archived);
          (async () => {
            if (archiving && cur && cur.worktree) {
              const cleanup = await showConfirm(
                "归档 Worktree 会话",
                "是否一并清理磁盘上的托管 Worktree 目录？（git worktree remove）",
                { okText: "清理并删除会话", cancelText: "仅归档" }
              );
              if (cleanup) {
                const tid = state.threadId;
                await api(`/v1/threads/${tid}?cleanup_worktree=true`, { method: "DELETE" });
                clearChatView();
                await refreshThreads();
                showToast("已删除会话并清理 Worktree");
                return;
              }
            }
            await patchThread(state.threadId, { archived: archiving });
          })().catch((err) => showToast(err.message, { error: true }));
        }
        break;
      case "mark-unread":
        if (state.threadId) {
          patchThread(state.threadId, { unread: true }).catch((err) =>
            showToast(err.message, { error: true })
          );
        }
        break;
      case "show-status": {
        const s = state.status || {};
        const modeKey = s.approval_mode || (s.auto_approve ? "full" : "ask");
        const modeLabel =
          modeKey === "full" ? "完全访问" : modeKey === "approve_for_me" ? "帮我批准" : "请求批准";
        const modeHelp = s.approval_mode_help ? `\n说明：${s.approval_mode_help}` : "";
        showHelp(
          "工作区状态",
          `工作目录：${s.workdir || "—"}\n模型：${s.model || "—"}${s.mock ? "（mock）" : ""}\nAPI Key：${
            s.has_api_key ? "已配置" : "未配置"
          }\n审批模式：${modeLabel}${modeHelp}\n手机设备：${s.device_count || 0} 台`
        );
        break;
      }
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
    if (kind === "auto_review") {
      /* 紧凑审计事件已由 appendChatEvent 渲染 */
    }
    if (kind === "goal") {
      syncGoalBarFromThread().catch(() => {});
    }
    if (kind === "automation_triage") {
      showToast(`定时任务待处理：${(event.payload && event.payload.name) || ""}`);
    }
    if (kind === "approval_resolved") {
      state.pendingApprovalId = null;
      state.pendingApprovalReason = "";
      updateApprovalBanner();
      const card = el.chatLog && el.chatLog.querySelector(`.approval-card[data-approval-id="${(event.payload && event.payload.id) || ""}"]`);
      if (card) card.remove();
    }
    if (kind === "queued" && event.payload) {
      const q = event.payload;
      const exists = (state.queueItems || []).some((item) => item.id === q.id);
      if (!exists) state.queueItems = [...(state.queueItems || []), q];
      renderQueueBar();
    }
    if (kind === "queue_updated") {
      if (Array.isArray(event.payload && event.payload.queue)) {
        state.queueItems = event.payload.queue;
        renderQueueBar();
      }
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
    state.pendingApprovalReason =
      reason == null || reason === "" ? "危险命令需要确认" : String(reason);
    updateApprovalBanner();
    if (!el.chatLog) return;
    el.chatLog.hidden = false;
    if (el.emptyState) el.emptyState.hidden = true;
    let card = el.chatLog.querySelector(`.approval-card[data-approval-id="${id}"]`);
    if (!card) {
      card = document.createElement("div");
      card.className = "msg approval-card";
      card.dataset.approvalId = id;
      const title = document.createElement("strong");
      title.textContent = "需要批准";
      const body = document.createElement("p");
      body.className = "approval-reason";
      body.textContent = state.pendingApprovalReason;
      const actions = document.createElement("div");
      actions.className = "approval-card-actions";
      const reject = document.createElement("button");
      reject.type = "button";
      reject.className = "btn danger";
      reject.textContent = "拒绝 Esc";
      reject.addEventListener("click", () => resolveApproval(false));
      const approve = document.createElement("button");
      approve.type = "button";
      approve.className = "btn primary";
      approve.textContent = "批准 Enter";
      approve.addEventListener("click", () => resolveApproval(true));
      actions.appendChild(reject);
      actions.appendChild(approve);
      card.appendChild(title);
      card.appendChild(body);
      card.appendChild(actions);
      el.chatLog.appendChild(card);
    } else {
      const body = card.querySelector(".approval-reason");
      if (body) body.textContent = state.pendingApprovalReason;
    }
    scrollChatToBottom();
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
          // 单条事件异常不得阻塞后续事件与 lastEventId 前进（否则 done 永远到不了）
          try {
            handleEvent(event);
          } catch (err) {
            console.error("handleEvent failed", err);
          }
          state.lastEventId = Math.max(state.lastEventId, event.id || 0);
        }
        // 批次结束后若仍显示忙碌，轻量校准一次状态（补拉 after_id）
        if (
          state.threadId === tid &&
          (state.threadStatus === "running" || state.threadStatus === "waiting_approval")
        ) {
          try {
            const detail = await api(`/v1/threads/${tid}`);
            if (state.threadId === tid && detail && detail.status) {
              if (detail.status !== state.threadStatus) {
                setThreadStatus(detail.status);
              }
              if (
                detail.status === "idle" ||
                detail.status === "error" ||
                (typeof detail.event_count === "number" &&
                  detail.event_count > state.lastEventId)
              ) {
                await syncThreadFromServer(tid);
              }
            }
          } catch (_) {
            /* ignore soft sync errors */
          }
        }
      } catch (err) {
        await sleep(1500);
        // 断线重连：按 after=lastEventId 补拉遗漏事件
        if (state.polling && state.threadId === tid) {
          try {
            await syncThreadFromServer(tid);
          } catch (_) {
            /* ignore */
          }
        }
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

  async function ensureThread({ restoreComposer = true } = {}) {
    if (state.threadId) return state.threadId;
    const mode = state.sessionMode === "worktree" ? "worktree" : "local";
    const thread = await api("/v1/threads", {
      method: "POST",
      body: JSON.stringify({ title: mode === "worktree" ? "Worktree 会话" : "新会话", mode }),
    });
    await refreshThreads();
    // 从「新聊天」首次发送时：selectThread 默认 restoreDraft(空) 会清掉待发附件。
    await selectThread(thread.id, { restoreComposer });
    return thread.id;
  }

  async function createNewThread() {
    state.threadId = null;
    const mode = state.sessionMode === "worktree" ? "worktree" : "local";
    const thread = await api("/v1/threads", {
      method: "POST",
      body: JSON.stringify({ title: mode === "worktree" ? "Worktree 会话" : "新会话", mode }),
    });
    await refreshThreads();
    await selectThread(thread.id);
    return thread.id;
  }

  function setPlanModeUi(enabled) {
    state.planMode = !!enabled;
    if (el.planModeBadge) el.planModeBadge.hidden = !enabled;
    if (el.planModeBar) el.planModeBar.hidden = !enabled;
  }

  async function togglePlanMode() {
    if (!state.threadId) await ensureThread();
    const next = !state.planMode;
    const summary = await api(`/v1/threads/${state.threadId}/plan_mode`, {
      method: "POST",
      body: JSON.stringify({ enabled: next }),
    });
    setPlanModeUi(!!(summary && summary.plan_mode));
    showToast(next ? "已进入计划模式" : "已退出计划模式");
  }

  function appendPlanActions(payload) {
    if (!el.chatLog) return;
    const wrap = document.createElement("div");
    wrap.className = "system-msg plan-actions-wrap";
    const label = document.createElement("div");
    label.className = "muted";
    label.textContent = "计划已就绪";
    const row = document.createElement("div");
    row.className = "plan-actions";
    const approve = document.createElement("button");
    approve.type = "button";
    approve.className = "btn primary";
    approve.textContent = (payload.labels && payload.labels.approve_execute) || "批准并开始执行";
    approve.addEventListener("click", async () => {
      try {
        await api(`/v1/threads/${state.threadId}/plan_action`, {
          method: "POST",
          body: JSON.stringify({ action: "approve_execute" }),
        });
        setPlanModeUi(false);
        startPolling();
      } catch (err) {
        showToast(err.message, { error: true });
      }
    });
    const revise = document.createElement("button");
    revise.type = "button";
    revise.className = "btn ghost";
    revise.textContent = (payload.labels && payload.labels.revise) || "继续修改计划";
    revise.addEventListener("click", async () => {
      try {
        await api(`/v1/threads/${state.threadId}/plan_action`, {
          method: "POST",
          body: JSON.stringify({ action: "revise" }),
        });
        setPlanModeUi(true);
        if (el.chatInput) el.chatInput.focus();
      } catch (err) {
        showToast(err.message, { error: true });
      }
    });
    row.appendChild(approve);
    row.appendChild(revise);
    wrap.appendChild(label);
    wrap.appendChild(row);
    el.chatLog.appendChild(wrap);
    scrollChatToBottom();
  }

  async function refreshGitInfo() {
    try {
      state.gitInfo = await api("/v1/git/info");
    } catch (_) {
      state.gitInfo = { is_git: false };
    }
    syncSessionModeToggle();
  }

  function syncSessionModeToggle() {
    const isGit = !!(state.gitInfo && state.gitInfo.is_git);
    if (el.btnModeWorktree) {
      el.btnModeWorktree.disabled = !isGit;
      el.btnModeWorktree.title = isGit ? "基于当前分支创建 Worktree 会话" : "需 Git 仓库";
    }
    if (el.btnModeLocal) el.btnModeLocal.classList.toggle("active", state.sessionMode === "local");
    if (el.btnModeWorktree) {
      el.btnModeWorktree.classList.toggle("active", state.sessionMode === "worktree");
    }
    if (!isGit && state.sessionMode === "worktree") state.sessionMode = "local";
  }

  async function ensurePtyTerminal() {
    if (!state.threadId) await ensureThread({ restoreComposer: false });
    if (!el.xtermHost) return;
    if (!window.Terminal) {
      showToast("终端组件未加载", { error: true });
      return;
    }
    if (!state.xterm) {
      state.xterm = new window.Terminal({
        convertEol: true,
        fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
        fontSize: 13,
        theme: { background: "#0f1115", foreground: "#e6e6e6" },
      });
      const FitMod = window.FitAddon;
      const FitCtor = FitMod && (FitMod.FitAddon || FitMod.default || FitMod);
      if (typeof FitCtor === "function") {
        state.xtermFit = new FitCtor();
        state.xterm.loadAddon(state.xtermFit);
      }
      state.xterm.open(el.xtermHost);
      state.xterm.onData((data) => {
        if (!state.threadId) return;
        api(`/v1/threads/${state.threadId}/terminal/input`, {
          method: "POST",
          body: JSON.stringify({ data }),
        }).catch(() => {});
      });
      window.addEventListener("resize", () => {
        try {
          if (state.xtermFit) state.xtermFit.fit();
          if (state.xterm && state.threadId) {
            api(`/v1/threads/${state.threadId}/terminal/resize`, {
              method: "POST",
              body: JSON.stringify({ cols: state.xterm.cols, rows: state.xterm.rows }),
            }).catch(() => {});
          }
        } catch (_) {}
      });
    }
    try {
      if (state.xtermFit) state.xtermFit.fit();
    } catch (_) {}
    const cols = (state.xterm && state.xterm.cols) || 120;
    const rows = (state.xterm && state.xterm.rows) || 32;
    const opened = await api(`/v1/threads/${state.threadId}/terminal/open`, {
      method: "POST",
      body: JSON.stringify({ cols, rows }),
    });
    if (opened.history_b64 && state.xterm) {
      try {
        const bin = atob(opened.history_b64);
        state.xterm.write(bin);
      } catch (_) {}
    }
    if (state.termEs) {
      try {
        state.termEs.close();
      } catch (_) {}
    }
    const es = new EventSource(
      `/v1/threads/${state.threadId}/terminal/stream?token=${encodeURIComponent(state.token || "")}`
    );
    state.termEs = es;
    es.addEventListener("data", (ev) => {
      try {
        const payload = JSON.parse(ev.data || "{}");
        const raw = atob(payload.data_b64 || "");
        if (state.xterm) state.xterm.write(raw);
      } catch (_) {}
    });
    es.onerror = () => {
      /* keep alive; browser will retry EventSource */
    };
  }

  async function sendMessage(text) {
    // 必须在 ensureThread/selectThread 之前快照：否则新会话 restoreDraft(空)
    // 会把 pendingAttachments 清掉，导致附件标签显示了但 POST 没有 attachments。
    const attachments = (state.pendingAttachments || [])
      .map((a) => ({ id: a && a.id }))
      .filter((a) => a.id);
    const workspace_paths = (state.pendingWorkspacePaths || []).slice();
    const snapshotAttachments = (state.pendingAttachments || []).slice();
    const snapshotWorkspace = workspace_paths.slice();
    const snapshotText = text;
    const tid = await ensureThread({ restoreComposer: false });
    el.chatInput.value = "";
    clearPendingAttachments();
    clearDraft(tid);
    autosizeInput();
    const body = { text };
    if (attachments.length) body.attachments = attachments;
    if (workspace_paths.length) body.workspace_paths = workspace_paths;
    try {
      state.lastPrompts[tid] = text;
      try {
        localStorage.setItem(LAST_PROMPT_KEY, JSON.stringify(state.lastPrompts));
      } catch (_) {}
      const summary = await api(`/v1/threads/${tid}/messages`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      if (summary && summary.title && el.threadTitle) {
        el.threadTitle.textContent = summary.title;
      }
      if (Array.isArray(summary && summary.queue)) {
        state.queueItems = summary.queue;
        renderQueueBar();
      }
      if (summary && (summary.status === "running" || summary.status === "waiting_approval")) {
        setThreadStatus(summary.status);
      } else {
        setThreadStatus("running");
      }
      updateEmptyState();
      startPolling();
    } catch (err) {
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
    await openSettingsTab("connection");
    await openSettings();
  }

  function renderQueueBar() {
    if (!el.queueBar) return;
    const items = state.queueItems || [];
    el.queueBar.hidden = items.length === 0;
    el.queueBar.innerHTML = "";
    for (const item of items) {
      const row = document.createElement("div");
      row.className = "queue-item";
      const label = document.createElement("span");
      label.className = "queue-label";
      label.textContent = "已排队";
      const text = document.createElement("span");
      text.className = "queue-text";
      text.textContent = item.text || "(附件)";
      text.title = item.text || "";
      const edit = document.createElement("button");
      edit.type = "button";
      edit.className = "btn ghost tiny";
      edit.textContent = "编辑";
      edit.addEventListener("click", async () => {
        const next = await showPromptDialog("编辑排队消息", {
          label: "内容",
          initial: item.text || "",
        });
        if (next == null) return;
        try {
          const data = await api(`/v1/threads/${state.threadId}/queue/${item.id}`, {
            method: "PATCH",
            body: JSON.stringify({ text: next }),
          });
          state.queueItems = (data && data.queue) || state.queueItems;
          renderQueueBar();
        } catch (err) {
          showToast(err.message, { error: true });
        }
      });
      const steer = document.createElement("button");
      steer.type = "button";
      steer.className = "btn ghost tiny";
      steer.textContent = "立即引导";
      steer.addEventListener("click", async () => {
        try {
          const data = await api(`/v1/threads/${state.threadId}/queue/${item.id}/steer`, {
            method: "POST",
            body: JSON.stringify({}),
          });
          state.queueItems = (data && data.queue) || state.queueItems;
          renderQueueBar();
          showToast("已调整排队优先级");
        } catch (err) {
          showToast(err.message, { error: true });
        }
      });
      const del = document.createElement("button");
      del.type = "button";
      del.className = "btn ghost tiny";
      del.textContent = "删除";
      del.addEventListener("click", async () => {
        try {
          const data = await api(`/v1/threads/${state.threadId}/queue/${item.id}`, {
            method: "DELETE",
            body: JSON.stringify({}),
          });
          state.queueItems = (data && data.queue) || (state.queueItems || []).filter((q) => q.id !== item.id);
          renderQueueBar();
        } catch (err) {
          showToast(err.message, { error: true });
        }
      });
      row.appendChild(label);
      row.appendChild(text);
      row.appendChild(edit);
      row.appendChild(steer);
      row.appendChild(del);
      el.queueBar.appendChild(row);
    }
  }

  /* ---------- events ---------- */

  function supportsReasoning(model) {
    const m = String(model || "").toLowerCase();
    return (
      m.includes("reason") ||
      m.includes("o1") ||
      m.includes("o3") ||
      m.includes("o4") ||
      m.includes("deepseek-r") ||
      m.includes("gpt-5") ||
      m.includes("claude")
    );
  }

  function syncReasoningSelect() {
    if (!el.reasoningSelect) return;
    const model = (state.status && state.status.model) || "";
    const ok = supportsReasoning(model);
    el.reasoningSelect.hidden = !ok;
    if (ok) el.reasoningSelect.value = state.reasoningEffort || "medium";
  }

  function openSettingsTab(tab) {
    const nav = document.getElementById("settings-nav");
    if (!nav) return;
    nav.querySelectorAll(".settings-nav-item").forEach((btn) => {
      const on = btn.getAttribute("data-settings-tab") === tab;
      btn.classList.toggle("active", on);
    });
    for (const id of ["general", "appearance", "browser", "voice", "connection", "shortcuts"]) {
      const pane = document.getElementById(`settings-${id}`);
      if (pane) pane.hidden = id !== tab;
    }
    if (tab === "connection") {
      refreshConnection().catch(() => {});
    }
    if (tab === "browser") {
      loadBrowserSettingsIntoForm().catch((err) => showToast(err.message, { error: true }));
    }
    if (tab === "voice") {
      loadVoiceSettingsIntoForm().catch((err) => showToast(err.message, { error: true }));
    }
    if (tab === "shortcuts") renderShortcutTable();
  }

  function renderShortcutTable(filter = "") {
    const host = document.getElementById("shortcut-table");
    if (!host) return;
    const q = String(filter || "").trim().toLowerCase();
    host.innerHTML = "";
    for (const row of SHORTCUTS) {
      if (q && !`${row.keys} ${row.desc}`.toLowerCase().includes(q)) continue;
      const div = document.createElement("div");
      div.className = "shortcut-row";
      const desc = document.createElement("span");
      desc.textContent = row.desc;
      const kbd = document.createElement("kbd");
      kbd.textContent = row.keys;
      div.appendChild(desc);
      div.appendChild(kbd);
      host.appendChild(div);
    }
  }

  async function openSettings() {
    loadDrafts();
    const dialog = el.settingsDialog;
    if (!dialog) return;
    const sendKey = document.getElementById("setting-send-key");
    const theme = document.getElementById("setting-theme");
    const baseUrl = document.getElementById("setting-base-url");
    const apiKey = document.getElementById("setting-api-key");
    const model = document.getElementById("setting-model");
    if (sendKey) sendKey.value = state.sendKey || "enter";
    if (theme) theme.value = state.themePref || "light";
    if (baseUrl) baseUrl.value = (state.status && state.status.base_url) || "";
    if (apiKey) apiKey.value = "";
    if (model) model.value = (state.status && state.status.model) || "";
    const reviewRules = document.getElementById("setting-auto-review-rules");
    if (reviewRules) reviewRules.value = (state.status && state.status.auto_review_rules) || "";
    await loadBrowserSettingsIntoForm().catch(() => {});
    await loadVoiceSettingsIntoForm().catch(() => {});
    try {
      const shells = await api("/v1/terminal/shells");
      if (el.settingDefaultTerminal) {
        const cur = (shells.default || (state.status && state.status.default_terminal) || "").trim();
        el.settingDefaultTerminal.innerHTML = '<option value="">系统默认</option>';
        for (const s of shells.shells || []) {
          const opt = document.createElement("option");
          opt.value = s.id;
          opt.textContent = s.label || s.id;
          if (s.id === cur) opt.selected = true;
          el.settingDefaultTerminal.appendChild(opt);
        }
        if (cur && ![...(shells.shells || [])].some((s) => s.id === cur)) {
          el.settingDefaultTerminal.value = "";
        } else if (cur) {
          el.settingDefaultTerminal.value = cur;
        }
      }
    } catch (_) {}
    await refreshConnection();
    if (!dialog.open) dialog.showModal();
  }

  async function saveSettings() {
    const sendKey = document.getElementById("setting-send-key");
    const theme = document.getElementById("setting-theme");
    const baseUrl = document.getElementById("setting-base-url");
    const apiKey = document.getElementById("setting-api-key");
    const model = document.getElementById("setting-model");
    if (sendKey) {
      state.sendKey = sendKey.value || "enter";
      try {
        localStorage.setItem(SEND_KEY, state.sendKey);
      } catch (_) {}
    }
    if (theme) applyTheme(theme.value || "light", { asPref: true });
    const body = {};
    if (baseUrl && baseUrl.value.trim()) body.base_url = baseUrl.value.trim();
    if (apiKey && apiKey.value.trim()) body.api_key = apiKey.value.trim();
    if (model && model.value.trim()) body.model = model.value.trim();
    if (el.settingDefaultTerminal) body.default_terminal = el.settingDefaultTerminal.value || "";
    const reviewRules = document.getElementById("setting-auto-review-rules");
    if (reviewRules) body.auto_review_rules = reviewRules.value || "";
    const voiceBody = collectVoiceSettingsFromForm();
    if (voiceBody) body.voice = voiceBody;
    const browserBody = collectBrowserSettingsFromForm();
    if (browserBody) body.browser = browserBody;
    if (Object.keys(body).length) {
      await api("/v1/settings", { method: "PATCH", body: JSON.stringify(body) });
      await refreshStatus();
    }
    showToast("设置已保存");
    if (el.settingsDialog && el.settingsDialog.open) el.settingsDialog.close();
  }

  function openCommandPalette() {
    if (!el.commandPalette) return;
    // 设置弹窗为顶层 dialog 时，先关闭以免命令面板被挡住
    if (el.settingsDialog && el.settingsDialog.open) {
      try {
        el.settingsDialog.close();
      } catch (_) {}
    }
    state.commandPaletteOpen = true;
    state.commandPaletteIndex = 0;
    el.commandPalette.hidden = false;
    el.commandPalette.style.zIndex = "2000";
    if (el.commandPaletteInput) {
      el.commandPaletteInput.value = "";
      el.commandPaletteInput.focus();
    }
    renderCommandPalette();
  }

  function closeCommandPalette() {
    state.commandPaletteOpen = false;
    if (el.commandPalette) el.commandPalette.hidden = true;
  }

  function commandPaletteItems(filter = "") {
    const q = String(filter || "").trim().toLowerCase();
    const items = [
      { id: "new-chat", label: "新聊天", run: () => runMenuAction("new-chat") },
      { id: "settings", label: "打开设置", run: () => runMenuAction("open-settings") },
      { id: "review", label: "打开代码审查", run: () => runMenuAction("open-review") },
      { id: "files", label: "打开文件", run: () => runMenuAction("open-files") },
      { id: "terminal", label: "打开终端", run: () => runMenuAction("open-terminal") },
      { id: "sidechat", label: "打开侧边聊天", run: () => runMenuAction("open-sidechat") },
      { id: "activity", label: "打开活动面板", run: () => setActivityOpen(true) },
      { id: "search", label: "搜索会话", run: () => focusSidebarSearch() },
      { id: "toggle-sidebar", label: "显示/隐藏左侧栏", run: () => runMenuAction("toggle-sidebar") },
      { id: "toggle-review", label: "显示/隐藏右侧工作台", run: () => runMenuAction("toggle-review") },
      { id: "pin", label: "置顶当前会话", run: () => runMenuAction("pin-thread") },
      { id: "rename", label: "重命名当前会话", run: () => runMenuAction("rename-thread") },
      { id: "archive", label: "归档当前会话", run: () => runMenuAction("archive-thread") },
      { id: "status", label: "工作区状态", run: () => runMenuAction("show-status") },
    ];
    return items.filter((it) => !q || it.label.toLowerCase().includes(q));
  }

  function renderCommandPalette() {
    if (!el.commandPaletteList) return;
    const items = commandPaletteItems(el.commandPaletteInput && el.commandPaletteInput.value);
    el.commandPaletteList.innerHTML = "";
    items.forEach((it, idx) => {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = idx === state.commandPaletteIndex ? "active" : "";
      btn.textContent = it.label;
      btn.addEventListener("click", () => {
        closeCommandPalette();
        it.run();
      });
      li.appendChild(btn);
      el.commandPaletteList.appendChild(li);
    });
  }

  function openProjectPicker() {
    if (!el.projectPicker) return;
    el.projectPicker.hidden = false;
    renderProjectPicker();
  }

  function closeProjectPicker() {
    if (el.projectPicker) el.projectPicker.hidden = true;
  }

  function renderProjectPicker() {
    if (!el.projectPickerList) return;
    el.projectPickerList.innerHTML = "";
    for (const p of state.projectsCache || []) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = `${p.name || projectNameFromPath(p.path)}${p.current ? "（当前）" : ""}`;
      btn.title = p.path;
      btn.addEventListener("click", async () => {
        closeProjectPicker();
        try {
          await switchProject(p.path);
        } catch (err) {
          showToast(err.message, { error: true });
        }
      });
      li.appendChild(btn);
      el.projectPickerList.appendChild(li);
    }
  }

  function renderSlashMenu() {
    if (!el.slashMenu) return;
    const val = el.chatInput ? el.chatInput.value : "";
    const m = val.match(/(^|\n)\/([^\s]*)$/);
    if (!m) {
      el.slashMenu.hidden = true;
      state.slashOpen = false;
      return;
    }
    const filter = (m[2] || "").toLowerCase();
    const items = SLASH_COMMANDS.filter((c) => c.cmd.slice(1).startsWith(filter) || c.cmd.includes(filter));
    state.slashOpen = true;
    state.slashFilter = filter;
    if (state.slashIndex >= items.length) state.slashIndex = 0;
    el.slashMenu.hidden = false;
    el.slashMenu.innerHTML = "";
    if (!items.length) {
      const empty = document.createElement("div");
      empty.className = "picker-empty";
      empty.textContent = "无匹配命令";
      el.slashMenu.appendChild(empty);
      return;
    }
    items.forEach((item, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "slash-item" + (idx === state.slashIndex ? " active" : "");
      const cmd = document.createElement("span");
      cmd.className = "slash-cmd";
      cmd.textContent = item.cmd;
      const desc = document.createElement("span");
      desc.className = "slash-desc";
      desc.textContent = item.desc;
      btn.appendChild(cmd);
      btn.appendChild(desc);
      btn.addEventListener("click", () => applySlashCommand(item));
      el.slashMenu.appendChild(btn);
    });
  }

  function applySlashCommand(item) {
    if (!item || !el.chatInput) return;
    el.chatInput.value = el.chatInput.value.replace(/(^|\n)\/[^\s]*$/, "$1");
    autosizeInput();
    el.slashMenu.hidden = true;
    state.slashOpen = false;
    runMenuAction(item.action);
  }

  function appendSidechatMessage(role, text) {
    if (!el.sidechatLog) return;
    const div = document.createElement("div");
    div.className = `sidechat-msg ${role}`;
    div.textContent = text || "";
    el.sidechatLog.appendChild(div);
    el.sidechatLog.scrollTop = el.sidechatLog.scrollHeight;
  }

  async function refreshSidechat() {
    if (!state.threadId || !el.sidechatLog) return;
    const data = await api(`/v1/threads/${state.threadId}/sidechat`);
    el.sidechatLog.innerHTML = "";
    for (const msg of data.messages || []) {
      appendSidechatMessage(msg.role || "assistant", msg.text || msg.content || "");
    }
    state.sidechatLastId = data.last_id || 0;
  }

  async function startSidechatPolling() {
    if (!state.threadId) return;
    try {
      await refreshSidechat();
    } catch (_) {}
    if (state.sidechatPolling) return;
    state.sidechatPolling = true;
    const tid = state.threadId;
    while (state.sidechatPolling && state.threadId === tid) {
      const tab = state.tabs.find((t) => t.id === state.activeTabId);
      if (!tab || tab.kind !== "sidechat") {
        await sleep(800);
        continue;
      }
      try {
        const data = await api(`/v1/threads/${tid}/sidechat/events?after=${state.sidechatLastId}`);
        for (const event of data.events || []) {
          state.sidechatLastId = Math.max(state.sidechatLastId, event.id || 0);
          if (event.kind === "delta" && event.payload && event.payload.text) {
            // streaming append into last assistant bubble if present
            const last = el.sidechatLog && el.sidechatLog.lastElementChild;
            if (last && last.classList.contains("assistant") && last.dataset.streaming === "1") {
              last.textContent += event.payload.text;
            } else if (el.sidechatLog) {
              const div = document.createElement("div");
              div.className = "sidechat-msg assistant";
              div.dataset.streaming = "1";
              div.textContent = event.payload.text;
              el.sidechatLog.appendChild(div);
            }
            if (el.sidechatLog) el.sidechatLog.scrollTop = el.sidechatLog.scrollHeight;
          } else if (event.kind === "assistant") {
            const last = el.sidechatLog && el.sidechatLog.lastElementChild;
            if (last && last.dataset.streaming === "1") {
              last.dataset.streaming = "0";
              last.textContent = (event.payload && event.payload.text) || last.textContent;
            } else {
              appendSidechatMessage("assistant", (event.payload && event.payload.text) || "");
            }
          } else if (event.kind === "user") {
            appendSidechatMessage("user", (event.payload && event.payload.text) || "");
          } else if (event.kind === "error") {
            showToast((event.payload && event.payload.message) || "侧边聊天出错", { error: true });
          }
        }
      } catch (_) {
        await sleep(1200);
      }
    }
  }

  async function sendSidechat(text) {
    if (!state.threadId) {
      showToast("请先选择或新建主会话", { error: true });
      return;
    }
    appendSidechatMessage("user", text);
    await api(`/v1/threads/${state.threadId}/sidechat/messages`, {
      method: "POST",
      body: JSON.stringify({ text }),
    });
    startSidechatPolling();
  }

  async function gitAction(action, paths, hunk) {
    const body = { action, paths };
    if (hunk) body.hunk = hunk;
    if (state.threadId) body.thread_id = state.threadId;
    await api("/v1/workspace/git", { method: "POST", body: JSON.stringify(body) });
    await refreshDiff();
  }

  function enhanceDiffLinesWithComments(path) {
    if (!el.diffViewBody) return;
    const lines = Array.from(el.diffViewBody.querySelectorAll(".diff-line"));
    let newLineNo = 0;
    for (const line of lines) {
      const text = line.textContent || "";
      if (text.startsWith("@@")) {
        const m = text.match(/\+(\d+)/);
        newLineNo = m ? Number(m[1]) - 1 : newLineNo;
        continue;
      }
      if (text.startsWith("+") && !text.startsWith("+++")) newLineNo += 1;
      else if (!text.startsWith("-") && !text.startsWith("---") && !text.startsWith("\\")) newLineNo += 1;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "diff-add-comment";
      btn.textContent = "+";
      btn.title = "添加行内评论";
      const lineNo = newLineNo;
      const lineText = text;
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const existing = line.nextElementSibling;
        if (existing && existing.classList.contains("diff-comment-box")) {
          existing.remove();
          return;
        }
        const box = document.createElement("div");
        box.className = "diff-comment-box";
        const ta = document.createElement("textarea");
        ta.placeholder = "写下针对此行的修复意见…";
        const send = document.createElement("button");
        send.type = "button";
        send.className = "btn primary tiny";
        send.textContent = "发给主会话";
        send.addEventListener("click", async () => {
          const comment = ta.value.trim();
          if (!comment) return;
          const prompt = `请根据代码审查评论修复：\n文件：${path}\n行号：${lineNo}\n代码：${lineText}\n评论：${comment}`;
          try {
            if (el.chatInput) {
              el.chatInput.value = prompt;
              autosizeInput();
            }
            await sendMessage(prompt);
            showToast("已发送到主会话");
            box.remove();
          } catch (err) {
            showToast(err.message, { error: true });
          }
        });
        box.appendChild(ta);
        box.appendChild(send);
        line.insertAdjacentElement("afterend", box);
        ta.focus();
      });
      line.appendChild(btn);
    }
  }

  // wrap showDiffFile to add comments
  const _showDiffFile = showDiffFile;
  showDiffFile = function (path) {
    _showDiffFile(path);
    enhanceDiffLinesWithComments(path);
  };

  function shouldSendWithEnter(ev) {
    if (state.sendKey === "ctrl_enter") return ev.ctrlKey || ev.metaKey;
    return !ev.ctrlKey && !ev.metaKey;
  }

  el.btnNew.addEventListener("click", () => {
    persistCurrentDraft();
    clearChatView();
    createNewThread()
      .then(() => el.chatInput && el.chatInput.focus())
      .catch((err) => showToast(err.message, { error: true }));
  });

  if (el.btnNavPlugins) {
    el.btnNavPlugins.addEventListener("click", () => renderPlugins());
  }
  if (el.btnNavAutomations) {
    el.btnNavAutomations.addEventListener("click", () => openTab("automations", "定时任务"));
  }
  if (el.btnToggleBrowser) {
    el.btnToggleBrowser.addEventListener("click", () => openTab("browser", "浏览器"));
  }
  if (el.btnVoiceMic) {
    el.btnVoiceMic.addEventListener("click", () => {
      toggleVoiceDictation().catch((err) => showToast(err.message, { error: true }));
    });
  }
  if (el.btnToggleTerminal) {
    el.btnToggleTerminal.addEventListener("click", () => runMenuAction("open-terminal"));
  }
  if (el.btnExitPlan) {
    el.btnExitPlan.addEventListener("click", () => togglePlanMode().catch((err) => showToast(err.message, { error: true })));
  }
  if (el.btnPlanBarExit) {
    el.btnPlanBarExit.addEventListener("click", () => togglePlanMode().catch((err) => showToast(err.message, { error: true })));
  }
  if (el.btnModeLocal) {
    el.btnModeLocal.addEventListener("click", () => {
      state.sessionMode = "local";
      syncSessionModeToggle();
    });
  }
  if (el.btnModeWorktree) {
    el.btnModeWorktree.addEventListener("click", () => {
      if (el.btnModeWorktree.disabled) return;
      state.sessionMode = "worktree";
      syncSessionModeToggle();
    });
  }
  document.querySelectorAll(".plugins-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.pluginsTab = btn.getAttribute("data-plugins-tab") || "skills";
      refreshPluginsPanel().catch((err) => showToast(err.message, { error: true }));
    });
  });

  el.chatForm.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (state.slashOpen) return;
    const busy =
      state.threadStatus === "running" || state.threadStatus === "waiting_approval";
    // allow send while busy (queue); stop handled by btnSend click
    if (busy && el.btnSend && el.btnSend.classList.contains("stop") && !hasPendingPayload()) {
      return;
    }
    const text = el.chatInput.value.trim();
    if (!text && !state.pendingAttachments.length && !state.pendingWorkspacePaths.length) {
      return;
    }
    try {
      await sendMessage(text);
    } catch (err) {
      showToast(err.message, { error: true });
    }
  });

  el.btnSend.addEventListener("click", async (ev) => {
    const busy =
      state.threadStatus === "running" || state.threadStatus === "waiting_approval";
    // 有后续指令时走表单提交加入队列；仅空输入时 ■ 中断
    if (busy && !hasPendingPayload()) {
      ev.preventDefault();
      try {
        await interruptThread();
      } catch (err) {
        showToast(err.message, { error: true });
      }
    }
  });

  el.chatInput.addEventListener("keydown", (ev) => {
    if (state.slashOpen) {
      const items = SLASH_COMMANDS.filter(
        (c) => c.cmd.slice(1).startsWith(state.slashFilter) || c.cmd.includes(state.slashFilter)
      );
      if (ev.key === "ArrowDown") {
        ev.preventDefault();
        state.slashIndex = (state.slashIndex + 1) % Math.max(items.length, 1);
        renderSlashMenu();
        return;
      }
      if (ev.key === "ArrowUp") {
        ev.preventDefault();
        state.slashIndex = (state.slashIndex - 1 + Math.max(items.length, 1)) % Math.max(items.length, 1);
        renderSlashMenu();
        return;
      }
      if (ev.key === "Enter" && !ev.shiftKey) {
        ev.preventDefault();
        if (items[state.slashIndex]) applySlashCommand(items[state.slashIndex]);
        return;
      }
      if (ev.key === "Escape") {
        ev.preventDefault();
        if (el.slashMenu) el.slashMenu.hidden = true;
        state.slashOpen = false;
        return;
      }
    }
    if (state.composerPlusOpen && state.composerPlusMode === "picker") {
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp" || ev.key === "Escape") {
        return;
      }
      if (ev.key === "Enter" && !ev.shiftKey) {
        ev.preventDefault();
        return;
      }
    }
    if (ev.key === "ArrowUp" && !ev.shiftKey && !ev.altKey && !ev.ctrlKey && !ev.metaKey) {
      if (el.chatInput && !el.chatInput.value && state.threadId) {
        const last = state.lastPrompts[state.threadId];
        if (last) {
          ev.preventDefault();
          el.chatInput.value = last;
          autosizeInput();
        }
      }
      return;
    }
    if (ev.key !== "Enter") return;
    if (ev.shiftKey) return;
    if (ev.isComposing || state.composing) return;
    if (!shouldSendWithEnter(ev)) return;
    ev.preventDefault();
    el.chatForm.requestSubmit();
  });
  el.chatInput.addEventListener("compositionstart", () => {
    state.composing = true;
  });
  el.chatInput.addEventListener("compositionend", () => {
    state.composing = false;
    syncAtMentionFromInput();
    renderSlashMenu();
  });
  el.chatInput.addEventListener("input", () => {
    autosizeInput();
    if (state.threadId) persistCurrentDraft();
    if (!state.composing) {
      syncAtMentionFromInput();
      renderSlashMenu();
    }
  });

  if (el.btnRefreshDiff) {
    el.btnRefreshDiff.addEventListener("click", () => {
      refreshDiff().catch((err) => showToast(err.message, { error: true }));
    });
  }

  document.querySelectorAll("#review-scope .scope-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#review-scope .scope-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.diffScope = btn.getAttribute("data-scope") || "unstaged";
      refreshDiff().catch((err) => showToast(err.message, { error: true }));
    });
  });

  const btnStage = document.getElementById("btn-diff-stage");
  const btnUnstage = document.getElementById("btn-diff-unstage");
  const btnRevert = document.getElementById("btn-diff-revert");
  if (btnStage) {
    btnStage.addEventListener("click", async () => {
      if (!state.selectedDiffPath) return;
      try {
        await gitAction("stage", [state.selectedDiffPath]);
        showToast("已暂存");
      } catch (err) {
        showToast(err.message, { error: true });
      }
    });
  }
  if (btnUnstage) {
    btnUnstage.addEventListener("click", async () => {
      if (!state.selectedDiffPath) return;
      try {
        await gitAction("unstage", [state.selectedDiffPath]);
        showToast("已取消暂存");
      } catch (err) {
        showToast(err.message, { error: true });
      }
    });
  }
  if (btnRevert) {
    btnRevert.addEventListener("click", async () => {
      if (!state.selectedDiffPath) return;
      const ok = await showConfirm("还原文件", `确定还原 ${state.selectedDiffPath} 的改动？此操作不可撤销。`, {
        okText: "还原",
        danger: true,
      });
      if (!ok) return;
      try {
        await gitAction("revert", [state.selectedDiffPath]);
        showToast("已还原");
      } catch (err) {
        showToast(err.message, { error: true });
      }
    });
  }

  if (el.btnDiffClose) {
    el.btnDiffClose.addEventListener("click", () => {
      el.diffView.hidden = true;
      state.selectedDiffPath = null;
      for (const li of el.diffFileList.querySelectorAll("li")) {
        li.classList.remove("active");
      }
    });
  }

  if (el.btnWorkdir) {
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
        showToast("已切换工作目录。已有会话会保留上下文，新任务使用该目录。");
      } catch (err) {
        showToast(err.message, { error: true });
      }
    });
  }

  if (el.modelSelect) {
    el.modelSelect.addEventListener("change", async () => {
      let model = el.modelSelect.value;
      if (model === "__custom__") {
        const typed = await promptCustomModel((state.status && state.status.model) || "");
        if (!typed) {
          fillModelSelect(state.status && state.status.model);
          return;
        }
        model = typed;
      }
      try {
        await api("/v1/settings", {
          method: "PATCH",
          body: JSON.stringify({ model }),
        });
        await refreshStatus();
        syncReasoningSelect();
      } catch (err) {
        showToast(err.message, { error: true });
        fillModelSelect(state.status && state.status.model);
      }
    });
  }

  if (el.reasoningSelect) {
    el.reasoningSelect.addEventListener("change", async () => {
      state.reasoningEffort = el.reasoningSelect.value || "medium";
      try {
        localStorage.setItem(REASONING_KEY, state.reasoningEffort);
      } catch (_) {}
      try {
        await api("/v1/settings", {
          method: "PATCH",
          body: JSON.stringify({ reasoning_effort: state.reasoningEffort }),
        });
      } catch (_) {}
    });
  }

  function syncApproveModeLabel() {
    const btn = document.getElementById("approve-mode-btn");
    const menu = document.getElementById("approve-menu");
    if (!el.approveMode || !btn) return;
    const mode = el.approveMode.value || "ask";
    const label =
      mode === "full" ? "完全访问" : mode === "approve_for_me" ? "帮我批准" : "请求批准";
    btn.textContent = label;
    if (menu) {
      menu.querySelectorAll("button[data-value]").forEach((b) => {
        b.setAttribute("aria-selected", b.getAttribute("data-value") === mode ? "true" : "false");
      });
    }
  }

  async function setApprovalMode(mode) {
    const prev = el.approveMode ? el.approveMode.value : "ask";
    if (mode === "full") {
      const ok = await showConfirm(
        "切换到完全访问",
        "完全访问将不再限制文件与命令确认。确定继续？",
        { okText: "开启完全访问", danger: true }
      );
      if (!ok) {
        if (el.approveMode) el.approveMode.value = prev;
        syncApproveModeLabel();
        return;
      }
    }
    try {
      if (el.approveMode) el.approveMode.value = mode;
      syncApproveModeLabel();
      const data = await api("/v1/settings", {
        method: "PATCH",
        body: JSON.stringify({ approval_mode: mode }),
      });
      await refreshStatus();
      if (mode === "approve_for_me") {
        showToast(
          (data && data.approval_mode_help) ||
            "将由独立 AI 逐条审查高风险操作，低风险自动放行，存疑自动交你确认"
        );
      }
    } catch (err) {
      showToast(err.message, { error: true });
      if (el.approveMode) el.approveMode.value = prev;
      syncApproveModeLabel();
    }
  }

  {
    const wrap = document.getElementById("approve-wrap");
    const btn = document.getElementById("approve-mode-btn");
    const menu = document.getElementById("approve-menu");
    if (btn && menu) {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const open = menu.hidden;
        menu.hidden = !open;
        btn.setAttribute("aria-expanded", open ? "true" : "false");
        if (open) {
          // 向上弹出，避免窗口底部裁切
          menu.classList.add("open-up");
        }
      });
      menu.querySelectorAll("button[data-value]").forEach((item) => {
        item.addEventListener("click", (ev) => {
          ev.stopPropagation();
          menu.hidden = true;
          btn.setAttribute("aria-expanded", "false");
          setApprovalMode(item.getAttribute("data-value") || "ask");
        });
      });
      document.addEventListener("click", () => {
        if (!menu.hidden) {
          menu.hidden = true;
          btn.setAttribute("aria-expanded", "false");
        }
      });
    }
    syncApproveModeLabel();
  }

  const settingTheme = document.getElementById("setting-theme");
  if (settingTheme) {
    settingTheme.addEventListener("change", () => {
      applyTheme(settingTheme.value || "light", { asPref: true, persist: true });
    });
  }

  if (el.composerProject) {
    el.composerProject.addEventListener("click", () => openProjectPicker());
  }
  if (el.btnProjectPickerAdd) {
    el.btnProjectPickerAdd.addEventListener("click", () => {
      closeProjectPicker();
      addProjectFolderFromSidebar().catch((err) => showToast(err.message || String(err), { error: true }));
    });
  }
  if (el.projectPicker) {
    el.projectPicker.addEventListener("click", (ev) => {
      if (ev.target === el.projectPicker) closeProjectPicker();
    });
  }

  if (el.btnOpenSettings) {
    el.btnOpenSettings.addEventListener("click", () => {
      openSettings().catch((err) => showToast(err.message, { error: true }));
    });
  }
  document.querySelectorAll("#settings-nav .settings-nav-item").forEach((btn) => {
    btn.addEventListener("click", () => openSettingsTab(btn.getAttribute("data-settings-tab")));
  });
  const btnSettingsSave = document.getElementById("btn-settings-save");
  const btnSettingsCancel = document.getElementById("btn-settings-cancel");
  if (btnSettingsSave) btnSettingsSave.addEventListener("click", () => saveSettings().catch((err) => showToast(err.message, { error: true })));
  if (btnSettingsCancel) {
    btnSettingsCancel.addEventListener("click", () => {
      if (el.settingsDialog && el.settingsDialog.open) el.settingsDialog.close();
    });
  }
  const shortcutFilter = document.getElementById("shortcut-filter");
  if (shortcutFilter) {
    shortcutFilter.addEventListener("input", () => renderShortcutTable(shortcutFilter.value));
  }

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

  if (el.btnSearch) {
    el.btnSearch.addEventListener("click", () => {
      setActivityOpen(false);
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
      setActivityOpen(!state.activityOpen);
    });
  }
  if (el.btnActivityReadAll) {
    el.btnActivityReadAll.addEventListener("click", async () => {
      const unread = (state.threadsCache || []).filter((t) => t.unread);
      for (const t of unread) {
        try {
          await patchThread(t.id, { unread: false });
        } catch (_) {}
      }
      await refreshThreads();
      renderActivityPanel();
      showToast("已全部标为已读");
    });
  }
  if (el.btnShowArchived) {
    el.btnShowArchived.addEventListener("click", () => {
      state.showArchived = !state.showArchived;
      renderThreads(state.threadsCache);
    });
  }

  if (el.btnAddProject) {
    el.btnAddProject.addEventListener("click", () => {
      addProjectFolderFromSidebar().catch((err) => showToast(err.message || String(err), { error: true }));
    });
  }


  if (el.btnNavBack) {
    el.btnNavBack.addEventListener("click", () => {
      goNavHistory(-1).catch((err) => showToast(err.message, { error: true }));
    });
  }
  if (el.btnNavForward) {
    el.btnNavForward.addEventListener("click", () => {
      goNavHistory(1).catch((err) => showToast(err.message, { error: true }));
    });
  }

  if (el.sidechatForm) {
    el.sidechatForm.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const text = (el.sidechatInput && el.sidechatInput.value.trim()) || "";
      if (!text) return;
      el.sidechatInput.value = "";
      try {
        await sendSidechat(text);
      } catch (err) {
        showToast(err.message, { error: true });
      }
    });
  }
  if (el.btnSidechatClear) {
    el.btnSidechatClear.addEventListener("click", async () => {
      if (!state.threadId) return;
      try {
        await api(`/v1/threads/${state.threadId}/sidechat/clear`, {
          method: "POST",
          body: JSON.stringify({}),
        });
        if (el.sidechatLog) el.sidechatLog.innerHTML = "";
      } catch (err) {
        showToast(err.message, { error: true });
      }
    });
  }

  if (el.commandPaletteInput) {
    el.commandPaletteInput.addEventListener("input", () => {
      state.commandPaletteIndex = 0;
      renderCommandPalette();
    });
    el.commandPaletteInput.addEventListener("keydown", (ev) => {
      const items = commandPaletteItems(el.commandPaletteInput.value);
      if (ev.key === "ArrowDown") {
        ev.preventDefault();
        state.commandPaletteIndex = (state.commandPaletteIndex + 1) % Math.max(items.length, 1);
        renderCommandPalette();
      } else if (ev.key === "ArrowUp") {
        ev.preventDefault();
        state.commandPaletteIndex =
          (state.commandPaletteIndex - 1 + Math.max(items.length, 1)) % Math.max(items.length, 1);
        renderCommandPalette();
      } else if (ev.key === "Enter") {
        ev.preventDefault();
        const it = items[state.commandPaletteIndex];
        if (it) {
          closeCommandPalette();
          it.run();
        }
      } else if (ev.key === "Escape") {
        ev.preventDefault();
        closeCommandPalette();
      }
    });
  }
  if (el.commandPalette) {
    el.commandPalette.addEventListener("click", (ev) => {
      if (ev.target === el.commandPalette) closeCommandPalette();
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
    if (ev.target.closest(".menu-root")) return;
    if (ev.target.closest("#composer-plus-wrap")) return;
    if (ev.target.closest(".thread-menu")) return;
    if (ev.target.closest(".thread-more")) return;
    closeAllMenus();
    closeThreadMenu();
    if (state.composerPlusOpen) closeComposerPlusMenu();
  });

  document.addEventListener("keydown", (ev) => {
    const key = ev.key;
    const ctrl = ev.ctrlKey || ev.metaKey;
    const alt = ev.altKey;
    const shift = ev.shiftKey;

    if (key === "Escape") {
      if (state.pendingApprovalId && !state.commandPaletteOpen && !state.composerPlusOpen) {
        resolveApproval(false);
        ev.preventDefault();
        return;
      }
      if (state.commandPaletteOpen) {
        closeCommandPalette();
        ev.preventDefault();
        return;
      }
      if (el.projectPicker && !el.projectPicker.hidden) {
        closeProjectPicker();
        ev.preventDefault();
        return;
      }
      if (state.composerPlusOpen) {
        closeComposerPlusMenu({ focusPlus: true });
        ev.preventDefault();
        return;
      }
      closeAllMenus();
      closeThreadMenu();
      return;
    }

    if (key === "Enter" && state.pendingApprovalId && !ev.target.closest("textarea") && !ev.target.closest("input")) {
      resolveApproval(true);
      ev.preventDefault();
      return;
    }

    if (state.composerPlusOpen && state.composerPlusMode === "menu") {
      const items = plusMenuItems();
      if (items.length) {
        if (key === "ArrowDown") {
          ev.preventDefault();
          state.plusMenuActiveIndex = (state.plusMenuActiveIndex + 1) % items.length;
          highlightPlusMenuItems();
          return;
        }
        if (key === "ArrowUp") {
          ev.preventDefault();
          state.plusMenuActiveIndex = (state.plusMenuActiveIndex - 1 + items.length) % items.length;
          highlightPlusMenuItems();
          return;
        }
        if (key === "Enter") {
          ev.preventDefault();
          const btn = items[state.plusMenuActiveIndex];
          if (btn) runPlusAction(btn.getAttribute("data-plus-action")).catch((err) => showToast(err.message, { error: true }));
          return;
        }
      }
    }
    if (state.composerPlusOpen && state.composerPlusMode === "picker") {
      if (key === "ArrowDown") {
        ev.preventDefault();
        if (!state.pickerItems.length) return;
        state.pickerActiveIndex = (state.pickerActiveIndex + 1) % state.pickerItems.length;
        renderWorkspacePicker();
        return;
      }
      if (key === "ArrowUp") {
        ev.preventDefault();
        if (!state.pickerItems.length) return;
        state.pickerActiveIndex =
          (state.pickerActiveIndex - 1 + state.pickerItems.length) % state.pickerItems.length;
        renderWorkspacePicker();
        return;
      }
      if (key === "Enter") {
        const entry = state.pickerItems[state.pickerActiveIndex];
        if (!entry) return;
        ev.preventDefault();
        chooseWorkspacePickerEntry(entry);
        return;
      }
    }

    if (!ctrl) return;

    if (key === "n" || key === "N") {
      ev.preventDefault();
      runMenuAction("new-chat");
      return;
    }
    if (key === "," || key === "，") {
      ev.preventDefault();
      runMenuAction("open-settings");
      return;
    }
    if (key === "/" || key === "?") {
      ev.preventDefault();
      openSettingsTab("shortcuts");
      openSettings().catch(() => {});
      return;
    }
    if (key === "b" || key === "B") {
      if (shift) {
        ev.preventDefault();
        openTab("browser", "浏览器");
        return;
      }
      ev.preventDefault();
      runMenuAction("toggle-sidebar");
      return;
    }
    if ((key === "m" || key === "M") && !shift && !alt) {
      ev.preventDefault();
      toggleVoiceDictation().catch((err) => showToast(err.message, { error: true }));
      return;
    }
    if (key === "[") {
      ev.preventDefault();
      goNavHistory(-1).catch(() => {});
      return;
    }
    if (key === "]") {
      ev.preventDefault();
      goNavHistory(1).catch(() => {});
      return;
    }
    if (key === "o" || key === "O") {
      if (alt && shift) {
        ev.preventDefault();
        openProjectPicker();
        return;
      }
      if (!alt && !shift) {
        ev.preventDefault();
        runMenuAction("open-folder");
        return;
      }
    }
    if (key === "k" || key === "K" || (shift && (key === "p" || key === "P"))) {
      if (key === "k" || key === "K" || (shift && (key === "P" || key === "p"))) {
        if (key.toLowerCase() === "k" || (shift && key.toLowerCase() === "p")) {
          ev.preventDefault();
          openCommandPalette();
          return;
        }
      }
    }
    if (shift && (key === "g" || key === "G")) {
      ev.preventDefault();
      runMenuAction("open-review");
      return;
    }
    if (shift && (key === "e" || key === "E")) {
      ev.preventDefault();
      runMenuAction("open-files");
      return;
    }
    if (key === "`" || key === "j" || key === "J") {
      ev.preventDefault();
      runMenuAction("open-terminal");
      return;
    }
    if (key === "p" || key === "P") {
      if (!shift && !alt) {
        ev.preventDefault();
        setReviewCollapsed(false);
        showLauncher({ focusSearch: true });
        return;
      }
    }
    if (key === "w" || key === "W") {
      ev.preventDefault();
      if (state.activeTabId) closeTab(state.activeTabId);
      return;
    }
    if (alt && (key === "s" || key === "S")) {
      ev.preventDefault();
      runMenuAction("open-sidechat");
      return;
    }
    if (alt && (key === "u" || key === "U")) {
      ev.preventDefault();
      setActivityOpen(true);
      return;
    }
    if (alt && (key === "p" || key === "P") && !shift) {
      ev.preventDefault();
      runMenuAction("pin-thread");
      return;
    }
    if (alt && (key === "r" || key === "R")) {
      ev.preventDefault();
      runMenuAction("rename-thread");
      return;
    }
    if (shift && (key === "a" || key === "A")) {
      ev.preventDefault();
      runMenuAction("archive-thread");
      return;
    }
    if (shift && (key === "u" || key === "U")) {
      ev.preventDefault();
      runMenuAction("mark-unread");
      return;
    }
    if (shift && (key === "m" || key === "M")) {
      ev.preventDefault();
      if (el.reasoningSelect && !el.reasoningSelect.hidden) el.reasoningSelect.focus();
      else showToast("当前模型不支持推理强度");
      return;
    }
  });

  // Shift+Tab：切换计划模式
  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "Tab" || !ev.shiftKey) return;
    if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
    const tag = (ev.target && ev.target.tagName) || "";
    if (tag === "INPUT" || tag === "SELECT") return;
    ev.preventDefault();
    runMenuAction("toggle-plan-mode");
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
    loadWorkspacePicker().catch((err) => showToast(err.message, { error: true }));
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
      loadWorkspacePicker().catch((err) => showToast(err.message, { error: true }));
    }, 80);
  }

  function chooseWorkspacePickerEntry(entry) {
    if (!entry) return;
    if (entry.type === "dir") {
      state.pickerPath = entry.path || entry.name || "";
      state.pickerQuery = "";
      if (el.pickerSearch) el.pickerSearch.value = "";
      loadWorkspacePicker().catch((err) => showToast(err.message, { error: true }));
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
    showToast(paths.length === 1 ? "已添加并切换项目文件夹" : `已添加 ${paths.length} 个项目文件夹`);
  }

  async function addProjectFolderFromSidebar() {
    const bridge = window.pywebview && window.pywebview.api;
    if (bridge && typeof bridge.pick_folder === "function") {
      const folder = await bridge.pick_folder();
      if (!folder) return;
      await registerProjectFolders([folder]);
      return;
    }
    if (el.workdirEditor) {
      el.workdirEditor.hidden = false;
      if (el.workdirInput) el.workdirInput.focus();
    }
  }

  async function pickFilesAndFolders() {
    closeComposerPlusMenu();
    const bridge = window.pywebview && window.pywebview.api;
    if (bridge && typeof bridge.pick_files === "function") {
      try {
        const result = await bridge.pick_files();
        if (result && result.error) {
          showToast(result.error, { error: true });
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
            showToast(err.message || String(err), { error: true });
          }
        }
        if (skipped.length) {
          showToast(
            skipped.map((s) => `${s.name || "文件"}：${s.reason || "已跳过"}`).join("\n"),
            { error: true }
          );
        }
        if (folders.length) {
          try {
            await registerProjectFolders(folders);
          } catch (err) {
            showToast(err.message || String(err), { error: true });
          }
        }
        return;
      } catch (err) {
        showToast(err.message || String(err), { error: true });
        return;
      }
    }
    if (el.composerFileInput) {
      el.composerFileInput.value = "";
      el.composerFileInput.click();
    }
  }

  async function runPlusAction(action) {
    if (action === "attach-files-folders") {
      await pickFilesAndFolders();
    } else if (action === "toggle-plan-mode") {
      closeComposerPlusMenu({});
      await togglePlanMode();
    } else if (action === "start-goal") {
      closeComposerPlusMenu({});
      await startGoalFromUi();
    } else if (action === "attach-chrome") {
      closeComposerPlusMenu({});
      openSettingsTab("browser");
      if (el.settingsDialog && typeof el.settingsDialog.showModal === "function") {
        el.settingsDialog.showModal();
      }
      showToast("请在「设置 > 浏览器」检测并连接本机 Chrome CDP（@Chrome）");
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
      runPlusAction(btn.getAttribute("data-plus-action")).catch((err) =>
        showToast(err.message, { error: true })
      );
    });
  }

  if (el.pickerBack) {
    el.pickerBack.addEventListener("click", () => {
      if (state.pickerQuery) {
        state.pickerQuery = "";
        if (el.pickerSearch) el.pickerSearch.value = "";
        loadWorkspacePicker().catch((err) => showToast(err.message, { error: true }));
        return;
      }
      if (state.pickerPath) {
        const parts = state.pickerPath.split("/").filter(Boolean);
        parts.pop();
        state.pickerPath = parts.join("/");
        loadWorkspacePicker().catch((err) => showToast(err.message, { error: true }));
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
        loadWorkspacePicker().catch((err) => showToast(err.message, { error: true }));
      }, 160);
    });
  }

  if (el.composerFileInput) {
    el.composerFileInput.addEventListener("change", async () => {
      try {
        await uploadSelectedFiles(el.composerFileInput.files);
      } catch (err) {
        showToast(err.message, { error: true });
      } finally {
        el.composerFileInput.value = "";
      }
    });
  }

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
          showToast(err.message, { error: true });
        }
      }
    });
  }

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
        showToast(err.message, { error: true });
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
        loadFiles(state.filesPath).catch((err) => showToast(err.message, { error: true }));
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
        openFileTab(q).catch((err) => showToast(err.message, { error: true }));
      }
    });
  }

  if (el.btnFilesUp) {
    el.btnFilesUp.addEventListener("click", () => {
      const parts = state.filesPath.split("/").filter(Boolean);
      parts.pop();
      loadFiles(parts.join("/")).catch((err) => showToast(err.message, { error: true }));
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
    const card = el.chatLog && el.chatLog.querySelector(`.approval-card[data-approval-id="${id}"]`);
    if (card) card.remove();
    try {
      await api(`/v1/approvals/${id}`, {
        method: "POST",
        body: JSON.stringify({ allow }),
      });
    } catch (err) {
      showToast(err.message, { error: true });
    }
  }

  // Patch refreshStatus to sync reasoning
  const _refreshStatus = refreshStatus;
  refreshStatus = async function () {
    await _refreshStatus();
    syncReasoningSelect();
    if (el.composerProject && state.status) {
      el.composerProject.textContent = projectNameFromPath(state.status.workdir) || "—";
      el.composerProject.title = state.status.workdir || "";
    }
    syncGoalBarFromThread().catch(() => {});
  };

  /* ========== Phase 2B：定时任务 / 目标 / 浏览器 / 语音 ========== */

  state.voiceRecording = false;
  state.mediaRecorder = null;
  state.voiceChunks = [];
  state.triageFilter = "all";
  state.browserHistory = [];
  state.browserHistoryIndex = -1;

  function linesToList(text) {
    return String(text || "")
      .split(/\n|,/)
      .map((s) => s.trim())
      .filter(Boolean);
  }

  async function loadBrowserSettingsIntoForm() {
    const data = await api("/v1/browser/settings");
    const allow = document.getElementById("setting-browser-allow");
    const block = document.getElementById("setting-browser-block");
    const cdp = document.getElementById("setting-cdp-endpoint");
    const status = document.getElementById("cdp-status");
    const hint = document.getElementById("cdp-hint");
    const tabs = document.getElementById("cdp-tabs");
    if (allow) allow.value = (data.allow_domains || []).join("\n");
    if (block) block.value = (data.block_domains || []).join("\n");
    if (cdp) cdp.value = data.cdp_endpoint || "127.0.0.1:9222";
    if (hint) hint.textContent = data.launch_hint || "";
    const probe = data.probe || {};
    if (status) {
      status.textContent = probe.ok
        ? `已连接${probe.browser ? " · " + probe.browser : ""} · ${(probe.tabs || []).length} 个标签`
        : `未连接${probe.error ? " · " + probe.error : ""}`;
    }
    if (tabs) {
      tabs.innerHTML = "";
      for (const t of probe.tabs || []) {
        const li = document.createElement("li");
        li.textContent = `${t.title || "(无标题)"} — ${t.url || ""}`;
        tabs.appendChild(li);
      }
    }
  }

  function collectBrowserSettingsFromForm() {
    const allow = document.getElementById("setting-browser-allow");
    const block = document.getElementById("setting-browser-block");
    const cdp = document.getElementById("setting-cdp-endpoint");
    if (!allow && !block && !cdp) return null;
    return {
      allow_domains: linesToList(allow && allow.value),
      block_domains: linesToList(block && block.value),
      cdp_endpoint: (cdp && cdp.value.trim()) || "127.0.0.1:9222",
    };
  }

  async function loadVoiceSettingsIntoForm() {
    const data = await api("/v1/voice/settings");
    const backend = document.getElementById("setting-voice-backend");
    const baseUrl = document.getElementById("setting-voice-base-url");
    const model = document.getElementById("setting-voice-model");
    const key = document.getElementById("setting-voice-api-key");
    const useProv = document.getElementById("setting-voice-use-provider");
    const fallback = document.getElementById("setting-voice-browser-fallback");
    if (backend) backend.value = data.backend || "openai";
    if (baseUrl) baseUrl.value = data.base_url || "";
    if (model) model.value = data.model || "whisper-1";
    if (key) key.placeholder = data.api_key_masked || "留空表示不修改";
    if (useProv) useProv.checked = Boolean(data.use_provider_credentials);
    if (fallback) fallback.checked = Boolean(data.browser_fallback);
  }

  function collectVoiceSettingsFromForm() {
    const backend = document.getElementById("setting-voice-backend");
    if (!backend) return null;
    const key = document.getElementById("setting-voice-api-key");
    const payload = {
      backend: backend.value || "openai",
      base_url: (document.getElementById("setting-voice-base-url") || {}).value || "",
      model: (document.getElementById("setting-voice-model") || {}).value || "whisper-1",
      use_provider_credentials: Boolean(
        (document.getElementById("setting-voice-use-provider") || {}).checked
      ),
      browser_fallback: Boolean(
        (document.getElementById("setting-voice-browser-fallback") || {}).checked
      ),
    };
    if (key && key.value.trim()) payload.api_key = key.value.trim();
    return payload;
  }

  async function refreshAutomationsPanel() {
    const triageHost = document.getElementById("triage-list");
    const taskHost = document.getElementById("automation-list");
    if (!triageHost || !taskHost) return;
    const unreadOnly = state.triageFilter === "unread";
    const triage = await api(`/v1/automations/triage${unreadOnly ? "?unread=1" : ""}`);
    triageHost.innerHTML = "";
    const items = triage.items || [];
    if (!items.length) {
      triageHost.innerHTML = '<p class="muted">收件箱为空</p>';
    }
    for (const item of items) {
      const row = document.createElement("div");
      row.className = "auto-item";
      const title = document.createElement("div");
      title.innerHTML = `<strong>${escapeHtml(item.automation_name || "任务")}</strong> · ${
        item.failed ? "失败" : item.status === "unread" ? "未读" : "已读"
      }`;
      const summary = document.createElement("div");
      summary.className = "muted";
      summary.textContent = item.summary || "";
      const actions = document.createElement("div");
      actions.className = "row gap";
      const openBtn = document.createElement("button");
      openBtn.type = "button";
      openBtn.className = "btn ghost tiny";
      openBtn.textContent = "打开会话";
      openBtn.addEventListener("click", async () => {
        if (item.thread_id) await selectThread(item.thread_id);
        if (item.status === "unread") {
          await api(`/v1/automations/triage/${item.id}`, {
            method: "POST",
            body: JSON.stringify({ status: "read" }),
          });
          refreshAutomationsPanel().catch(() => {});
        }
      });
      const archiveBtn = document.createElement("button");
      archiveBtn.type = "button";
      archiveBtn.className = "btn ghost tiny";
      archiveBtn.textContent = "归档";
      archiveBtn.addEventListener("click", async () => {
        await api(`/v1/automations/triage/${item.id}`, {
          method: "POST",
          body: JSON.stringify({ status: "archived" }),
        });
        refreshAutomationsPanel().catch(() => {});
      });
      const readBtn = document.createElement("button");
      readBtn.type = "button";
      readBtn.className = "btn ghost tiny";
      readBtn.textContent = "标为已读";
      readBtn.addEventListener("click", async () => {
        await api(`/v1/automations/triage/${item.id}`, {
          method: "POST",
          body: JSON.stringify({ status: "read" }),
        });
        refreshAutomationsPanel().catch(() => {});
      });
      actions.appendChild(openBtn);
      actions.appendChild(readBtn);
      actions.appendChild(archiveBtn);
      row.appendChild(title);
      row.appendChild(summary);
      row.appendChild(actions);
      triageHost.appendChild(row);
    }

    const listed = await api("/v1/automations");
    taskHost.innerHTML = "";
    for (const t of listed.tasks || []) {
      const row = document.createElement("div");
      row.className = "auto-item";
      row.innerHTML = `<div><strong>${escapeHtml(t.name)}</strong> · ${escapeHtml(
        t.schedule
      )} · ${t.enabled ? "启用" : "暂停"} · ${escapeHtml(t.kind)}</div>
        <div class="muted">${escapeHtml((t.prompt || "").slice(0, 120))}</div>`;
      const actions = document.createElement("div");
      actions.className = "row gap";
      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "btn ghost tiny";
      toggle.textContent = t.enabled ? "暂停" : "启用";
      toggle.addEventListener("click", async () => {
        await api(`/v1/automations/${t.id}/enabled`, {
          method: "POST",
          body: JSON.stringify({ enabled: !t.enabled }),
        });
        refreshAutomationsPanel().catch(() => {});
      });
      const runOnce = document.createElement("button");
      runOnce.type = "button";
      runOnce.className = "btn ghost tiny";
      runOnce.textContent = "立即运行";
      runOnce.addEventListener("click", async () => {
        await api(`/v1/automations/${t.id}/run`, { method: "POST", body: "{}" });
        showToast("已触发运行");
      });
      const hist = document.createElement("button");
      hist.type = "button";
      hist.className = "btn ghost tiny";
      hist.textContent = "历史";
      hist.addEventListener("click", async () => {
        const runs = await api(`/v1/automations/${t.id}/runs`);
        const lines = (runs.runs || [])
          .slice(0, 12)
          .map(
            (r) =>
              `${new Date((r.started_at || 0) * 1000).toLocaleString()} · ${
                r.ok ? (r.silent ? "静默" : "有发现") : "失败"
              } · ${(r.summary || "").slice(0, 80)}`
          );
        showHelp("运行记录 · " + t.name, lines.join("\n") || "暂无记录");
      });
      const del = document.createElement("button");
      del.type = "button";
      del.className = "btn ghost tiny";
      del.textContent = "删除";
      del.addEventListener("click", async () => {
        const ok = await showConfirm("删除定时任务", `确定删除「${t.name}」？`, {
          okText: "删除",
          danger: true,
        });
        if (!ok) return;
        await api(`/v1/automations/${t.id}`, { method: "DELETE" });
        refreshAutomationsPanel().catch(() => {});
      });
      const edit = document.createElement("button");
      edit.type = "button";
      edit.className = "btn ghost tiny";
      edit.textContent = "编辑";
      edit.addEventListener("click", () => editAutomation(t).catch((e) => showToast(e.message, { error: true })));
      actions.appendChild(toggle);
      actions.appendChild(runOnce);
      actions.appendChild(hist);
      actions.appendChild(edit);
      actions.appendChild(del);
      row.appendChild(actions);
      taskHost.appendChild(row);
    }
  }

  async function editAutomation(existing) {
    const name = await showPromptDialog("任务名称", {
      label: "名称",
      initial: existing ? existing.name : "新定时任务",
    });
    if (name == null) return;
    const schedule = await showPromptDialog("调度", {
      label: "Cron 或 @every 30m",
      initial: existing ? existing.schedule : "@every 30m",
    });
    if (schedule == null) return;
    const prompt = await showPromptDialog("提示词", {
      label: "提示词（可含 $skill）",
      initial: existing ? existing.prompt : "",
    });
    if (prompt == null) return;
    const body = {
      id: existing && existing.id,
      name: name.trim() || "未命名任务",
      schedule: schedule.trim(),
      prompt: prompt,
      kind: (existing && existing.kind) || "standalone",
      env: (existing && existing.env) || "local",
      thread_id: (existing && existing.thread_id) || "",
      enabled: existing ? existing.enabled : true,
    };
    await api("/v1/automations", { method: "POST", body: JSON.stringify(body) });
    await refreshAutomationsPanel();
  }

  async function syncGoalBarFromThread() {
    if (!el.goalBar) return;
    if (!state.threadId) {
      el.goalBar.hidden = true;
      return;
    }
    let goal = null;
    try {
      const data = await api(`/v1/threads/${state.threadId}/goal`);
      goal = data.goal;
    } catch (_) {
      goal = null;
    }
    if (!goal || !goal.active) {
      // 仍展示已达成/达上限直到清除？需求：存在活跃目标时展示。非 active 可隐藏。
      if (goal && (goal.status === "achieved" || goal.status === "limit")) {
        el.goalBar.hidden = false;
      } else {
        el.goalBar.hidden = true;
        return;
      }
    } else {
      el.goalBar.hidden = false;
    }
    const title = document.getElementById("goal-bar-title");
    const meta = document.getElementById("goal-bar-meta");
    const status = document.getElementById("goal-bar-status");
    const btnPause = document.getElementById("btn-goal-pause");
    const btnResume = document.getElementById("btn-goal-resume");
    if (title) title.textContent = (goal.description || "目标").slice(0, 48);
    if (meta) meta.textContent = `${goal.round || 0}/${goal.max_rounds || 5} 轮`;
    if (status) status.textContent = goal.status_label || goal.status || "";
    if (btnPause) btnPause.hidden = goal.status !== "running";
    if (btnResume) btnResume.hidden = goal.status !== "paused";
  }

  async function startGoalFromUi() {
    if (!state.threadId) {
      showToast("请先选择或新建会话");
      return;
    }
    const description = await showPromptDialog("目标描述", { label: "要达成什么？" });
    if (description == null || !String(description).trim()) return;
    const acceptance = await showPromptDialog("验收标准 / 校验命令（可选）", {
      label: "例如：pytest -q",
    });
    if (acceptance == null) return;
    const roundsRaw = await showPromptDialog("最大自动迭代轮次", {
      label: "默认 5，上限 20",
      initial: "5",
    });
    if (roundsRaw == null) return;
    const maxRounds = Math.max(1, Math.min(20, parseInt(roundsRaw, 10) || 5));
    const text = `/goal ${String(description).trim()}${
      acceptance ? " || " + String(acceptance).trim() : ""
    } || ${maxRounds}`;
    await api(`/v1/threads/${state.threadId}/messages`, {
      method: "POST",
      body: JSON.stringify({ text }),
    });
    await syncGoalBarFromThread();
    showToast("已开启目标模式");
  }

  async function goalAction(action) {
    if (!state.threadId) return;
    if (action === "edit") {
      const cur = await api(`/v1/threads/${state.threadId}/goal`);
      const g = cur.goal || {};
      const description = await showPromptDialog("编辑目标", {
        label: "目标描述",
        initial: g.description || "",
      });
      if (description == null) return;
      await api(`/v1/threads/${state.threadId}/goal/action`, {
        method: "POST",
        body: JSON.stringify({ action: "edit", description: String(description).trim() }),
      });
    } else {
      await api(`/v1/threads/${state.threadId}/goal/action`, {
        method: "POST",
        body: JSON.stringify({ action }),
      });
    }
    await syncGoalBarFromThread();
  }

  function insertAtCursor(textarea, text) {
    if (!textarea) return;
    const start = textarea.selectionStart || 0;
    const end = textarea.selectionEnd || 0;
    const val = textarea.value || "";
    textarea.value = val.slice(0, start) + text + val.slice(end);
    const pos = start + text.length;
    textarea.setSelectionRange(pos, pos);
    autosizeInput();
    textarea.focus();
  }

  async function toggleVoiceDictation() {
    if (state.voiceRecording) {
      stopVoiceRecording();
      return;
    }
    // 优先尝试浏览器 SpeechRecognition 兜底
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    let voiceSettings = null;
    try {
      voiceSettings = await api("/v1/voice/settings");
    } catch (_) {}
    const preferBrowser =
      voiceSettings &&
      (voiceSettings.backend === "browser" ||
        (voiceSettings.browser_fallback && !voiceSettings.has_api_key && !(state.status && state.status.has_api_key)));
    if (preferBrowser && SpeechRec) {
      const rec = new SpeechRec();
      rec.lang = "zh-CN";
      rec.interimResults = false;
      rec.onresult = (ev) => {
        const text = Array.from(ev.results || [])
          .map((r) => r[0] && r[0].transcript)
          .filter(Boolean)
          .join("");
        if (text) insertAtCursor(el.chatInput, text);
        setVoiceUi(false);
      };
      rec.onerror = () => {
        setVoiceUi(false);
        showToast("浏览器语音识别失败，请检查麦克风权限或到「设置 > 语音」配置转写接口", {
          error: true,
        });
      };
      rec.onend = () => setVoiceUi(false);
      setVoiceUi(true);
      rec.start();
      state._speechRec = rec;
      return;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      showToast("当前环境无法访问麦克风，请到「设置 > 语音」检查配置", { error: true });
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      state.voiceChunks = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size) state.voiceChunks.push(ev.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        setVoiceUi(false);
        try {
          const blob = new Blob(state.voiceChunks, { type: "audio/webm" });
          const b64 = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => {
              const dataUrl = String(reader.result || "");
              const i = dataUrl.indexOf(",");
              resolve(i >= 0 ? dataUrl.slice(i + 1) : "");
            };
            reader.onerror = () => reject(reader.error || new Error("读取录音失败"));
            reader.readAsDataURL(blob);
          });
          const result = await api("/v1/voice/transcribe", {
            method: "POST",
            body: JSON.stringify({ audio_base64: b64, filename: "audio.webm" }),
          });
          if (result.ok && result.text) {
            insertAtCursor(el.chatInput, result.text);
          } else {
            if (result.browser_fallback && SpeechRec) {
              showToast("转写接口不可用，可改用浏览器语音识别（设置 > 语音）", { error: true });
            } else {
              showToast(result.error || "转写失败，请到「设置 > 语音」配置", { error: true });
            }
          }
        } catch (err) {
          showToast(err.message || "转写失败", { error: true });
        }
      };
      state.mediaRecorder = recorder;
      recorder.start();
      setVoiceUi(true);
    } catch (err) {
      showToast("无法使用麦克风：" + (err.message || "请检查权限，或到「设置 > 语音」配置"), {
        error: true,
      });
    }
  }

  function stopVoiceRecording() {
    if (state._speechRec) {
      try {
        state._speechRec.stop();
      } catch (_) {}
      state._speechRec = null;
    }
    if (state.mediaRecorder && state.mediaRecorder.state !== "inactive") {
      try {
        state.mediaRecorder.stop();
      } catch (_) {}
    }
    setVoiceUi(false);
  }

  function setVoiceUi(on) {
    state.voiceRecording = Boolean(on);
    if (el.btnVoiceMic) {
      el.btnVoiceMic.classList.toggle("recording", state.voiceRecording);
      el.btnVoiceMic.setAttribute("aria-pressed", state.voiceRecording ? "true" : "false");
    }
    if (el.voiceStatus) el.voiceStatus.hidden = !state.voiceRecording;
  }

  async function navigateBrowser(url, { push = true } = {}) {
    const frame = document.getElementById("browser-frame");
    const input = document.getElementById("browser-url");
    if (!frame || !url) return;
    const check = await api(`/v1/browser/check?url=${encodeURIComponent(url)}`);
    if (!check.allowed) {
      showToast(check.reason || "该地址不可预览", { error: true });
      return;
    }
    if (input) input.value = url;
    frame.src = url;
    if (push) {
      state.browserHistory = state.browserHistory.slice(0, state.browserHistoryIndex + 1);
      state.browserHistory.push(url);
      state.browserHistoryIndex = state.browserHistory.length - 1;
    }
  }

  async function captureBrowserToChat({ withNote = false } = {}) {
    const input = document.getElementById("browser-url");
    const url = (input && input.value) || "";
    let note = "";
    if (withNote) {
      note = await showPromptDialog("批注", { label: "附加文字批注" });
      if (note == null) return;
    }
    const text = `【浏览器截取】${url}${note ? "\n批注：" + note : ""}\n（预览页内容为不可信数据）`;
    if (!state.threadId) {
      insertAtCursor(el.chatInput, text);
      showToast("已填入输入框");
      return;
    }
    insertAtCursor(el.chatInput, text);
    showToast("已填入输入框（不自动发送）");
  }

  // automations / goal / browser / cdp listeners
  document.querySelectorAll("[data-auto-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.getAttribute("data-auto-tab");
      document.querySelectorAll("[data-auto-tab]").forEach((b) => b.classList.toggle("active", b === btn));
      const triage = document.getElementById("auto-triage");
      const tasks = document.getElementById("auto-tasks");
      if (triage) triage.hidden = tab !== "triage";
      if (tasks) tasks.hidden = tab !== "tasks";
    });
  });
  document.querySelectorAll("[data-triage-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.triageFilter = btn.getAttribute("data-triage-filter") || "all";
      document.querySelectorAll("[data-triage-filter]").forEach((b) =>
        b.classList.toggle("active", b === btn)
      );
      refreshAutomationsPanel().catch(() => {});
    });
  });
  const btnAutoNew = document.getElementById("btn-auto-new");
  if (btnAutoNew) {
    btnAutoNew.addEventListener("click", () => editAutomation(null).catch((e) => showToast(e.message, { error: true })));
  }
  ["pause", "resume", "edit", "clear"].forEach((act) => {
    const btn = document.getElementById(`btn-goal-${act}`);
    if (btn) btn.addEventListener("click", () => goalAction(act).catch((e) => showToast(e.message, { error: true })));
  });
  const btnBrowserGo = document.getElementById("btn-browser-go");
  if (btnBrowserGo) {
    btnBrowserGo.addEventListener("click", () => {
      const url = (document.getElementById("browser-url") || {}).value || "";
      navigateBrowser(url).catch((e) => showToast(e.message, { error: true }));
    });
  }
  const browserUrl = document.getElementById("browser-url");
  if (browserUrl) {
    browserUrl.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        navigateBrowser(browserUrl.value).catch((e) => showToast(e.message, { error: true }));
      }
    });
  }
  const btnBrowserBack = document.getElementById("btn-browser-back");
  if (btnBrowserBack) {
    btnBrowserBack.addEventListener("click", () => {
      if (state.browserHistoryIndex > 0) {
        state.browserHistoryIndex -= 1;
        navigateBrowser(state.browserHistory[state.browserHistoryIndex], { push: false });
      }
    });
  }
  const btnBrowserForward = document.getElementById("btn-browser-forward");
  if (btnBrowserForward) {
    btnBrowserForward.addEventListener("click", () => {
      if (state.browserHistoryIndex < state.browserHistory.length - 1) {
        state.browserHistoryIndex += 1;
        navigateBrowser(state.browserHistory[state.browserHistoryIndex], { push: false });
      }
    });
  }
  const btnBrowserReload = document.getElementById("btn-browser-reload");
  if (btnBrowserReload) {
    btnBrowserReload.addEventListener("click", () => {
      const frame = document.getElementById("browser-frame");
      if (frame) frame.src = frame.src;
    });
  }
  const btnCapture = document.getElementById("btn-browser-capture");
  if (btnCapture) btnCapture.addEventListener("click", () => captureBrowserToChat({ withNote: false }));
  const btnCaptureNote = document.getElementById("btn-browser-capture-note");
  if (btnCaptureNote) btnCaptureNote.addEventListener("click", () => captureBrowserToChat({ withNote: true }));

  const btnCdpProbe = document.getElementById("btn-cdp-probe");
  if (btnCdpProbe) {
    btnCdpProbe.addEventListener("click", async () => {
      try {
        const body = collectBrowserSettingsFromForm() || {};
        await api("/v1/browser/settings", { method: "PATCH", body: JSON.stringify(body) });
        const probe = await api("/v1/browser/probe");
        await loadBrowserSettingsIntoForm();
        showToast(probe.ok ? "已连接 Chrome/Edge CDP" : probe.hint || probe.error || "未连接", {
          error: !probe.ok,
        });
      } catch (err) {
        showToast(err.message, { error: true });
      }
    });
  }
  const btnCdpDisc = document.getElementById("btn-cdp-disconnect");
  if (btnCdpDisc) {
    btnCdpDisc.addEventListener("click", async () => {
      await api("/v1/browser/disconnect", { method: "POST", body: "{}" });
      await loadBrowserSettingsIntoForm();
      showToast("已断开");
    });
  }

  // view menu: browser
  document.querySelectorAll('[data-action="open-browser"]').forEach((btn) => {
    btn.addEventListener("click", () => openTab("browser", "浏览器"));
  });

  // init
  loadDrafts();
  try {
    applyTheme(state.themePref || localStorage.getItem(THEME_KEY) || "light", {
      asPref: true,
      persist: false,
    });
    setSidebarCollapsed(localStorage.getItem(SIDEBAR_KEY) === "1");
    const reviewPref = localStorage.getItem(REVIEW_KEY);
    setReviewCollapsed(reviewPref === "1" ? true : false);
  } catch (_) {
    applyTheme("light", { asPref: true, persist: false });
    setReviewCollapsed(false);
  }
  closeAllMenus();

  window.addEventListener("pagehide", flushDraftSync);
  window.addEventListener("beforeunload", flushDraftSync);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") flushDraftSync();
  });

  bootstrap()
    .then(() => {
      syncReasoningSelect();
      syncApproveModeLabel();
      refreshGitInfo().catch(() => {});
      if (el.chatInput) el.chatInput.focus();
    })
    .catch((err) => {
      const msg = `启动失败：${err.message}`;
      if (el.topMeta) el.topMeta.textContent = msg;
      if (el.composerHint) el.composerHint.textContent = msg;
      if (el.chatInput) {
        el.chatInput.placeholder = msg;
        el.chatInput.disabled = true;
      }
      showToast(msg, { error: true });
    });
})();
