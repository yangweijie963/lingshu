# Windows 电脑端桌面 App

灵枢电脑端：在 Windows 上打开**独立应用窗口**（标题「灵枢」），Agent 仍在本机运行；手机通过局域网或 USB 遥控同一批会话。

交付物是原生窗口（pywebview），**不是**让你去系统浏览器里打开网页。

## 分工（对齐 Codex）

| 端 | 职责 |
|----|------|
| **Windows 电脑端** | 跑 Agent、改文件、持有密钥；三栏界面（项目/会话、对话、审阅）；开启手机遥控并显示二维码 |
| **安卓手机端** | 遥控同伴：扫码配对、会话列表、下任务、看进度、批准/拒绝危险命令、切换模型 |

不做：公网中继、OpenAI 账号、操作 Windows 桌面应用（Computer Use）、iOS / macOS 桌面。

## 安装到 E:\software（推荐）

在 **Windows 11** 上：

```bat
mkdir E:\software
cd /d E:\software
git clone https://github.com/yangweijie963/lingshu.git
cd lingshu

python -m venv .venv
.venv\Scripts\activate
pip install -e .
pip install -e ".[desktop]"
```

`".[desktop]"` 会安装 **pywebview**，用于打开独立应用窗口；缺少它时电脑端会报错提示，而不会改用浏览器凑合。

配置 API Key（任选）：

```bat
set LINGSHU_API_KEY=sk-...
set LINGSHU_BASE_URL=https://api.openai.com/v1
set LINGSHU_MODEL=gpt-4o
```

也可复制 `lingshu.toml.example` 为 `lingshu.toml`。

验证：

```bat
lingshu --version
python -m lingshu.smoke
```

## 双击启动（无控制台黑窗）

安装完成后，在 `E:\software\lingshu` 下：

| 文件 | 说明 |
|------|------|
| **`启动灵枢电脑端.vbs`** | **推荐日常入口**。无控制台黑窗；关闭「灵枢」窗口后本地服务一并退出。文件名可含中文，**文件内容为纯 ASCII**（中文 Windows 的 WSH 按系统 ANSI/GBK 解析 `.vbs`，UTF-8 中文会导致「未结束的字符串常量」） |
| `启动灵枢电脑端.bat` | 调试用；可能闪一下控制台。内容同样为纯 ASCII。正式使用请双击 `.vbs` |
| `.venv\Scripts\lingshu-desktop.exe` | 安装后可选的无控制台入口（gui-scripts） |

也可在已激活的虚拟环境里命令行启动（会带控制台，适合排错）：

```bat
lingshu desktop -w E:\software\lingshu
lingshu desktop --mock
lingshu desktop --no-open
```

`--no-open` 只起同伴服务、不打开窗口（仍可用浏览器访问 `/app/` 做调试；**日常交付路径是原生窗口**）。

关闭应用窗口后，占用 `17820` 的本地服务会停止。

界面说明：

- **左侧**：工作目录与会话列表（运行中 / 待批准 / 空闲）
- **中间**：当前会话对话，发送任务，查看回复与工具调用；运行中可点「中断」
- **右侧**：审阅面板 — 按文件列出工作区改动并展开 diff（含未跟踪新文件）；下方可展开工具与审批记录
- **手机遥控**：显示局域网地址、端口、6 位邀请码与二维码（内容为 `lingshu://pair?host=...&port=...&invite=...`）；手机「改动」页与电脑端共用 `/v1/workspace/diff`

电脑端窗口与手机 App 共用同一 `lingshu` 同伴服务与会话。

## 手机扫码配对

1. 电脑端点击「手机遥控」，保持二维码可见；电脑需醒着、程序在线。
2. 安卓 App 打开配对页 → **扫描二维码**（也可手动填 IP / 端口 / 邀请码）。
3. 办公室 Wi-Fi 常隔离设备时，插 USB 并另开终端：

```bat
lingshu phone-link
```

手机填 `127.0.0.1` / `17820`，或直接扫码（扫码里的 host 若是局域网 IP，USB 场景请改成 `127.0.0.1` 再配对）。

## 仅 CLI 同伴服务

若不需要图形界面，仍可用：

```bat
lingshu serve
```

桌面 UI 同样挂在 `/app/`（供调试；日常请用 `启动灵枢电脑端.vbs`）。

## 故障排查

- **报错 `pywebview must be run on a main thread`**：请更新到包含本修复的版本；窗口必须在主线程启动。
- **提示未安装 pywebview**：`pip install -e ".[desktop]"`
- **双击 `.vbs` 报「未结束的字符串常量」**：说明脚本被写成了 UTF-8 中文；请更新到本仓库当前版本（启动脚本须为纯 ASCII）。
- **双击后没有窗口、只有黑窗或 cmd 乱码**：请改用 `启动灵枢电脑端.vbs`，不要依赖控制台里的 `lingshu.exe` / `.bat` 作为日常入口。
- **关掉窗口后 17820 仍被占用**：确认用的是本仓库启动脚本 / `lingshu desktop`；旧版可能只起服务不开窗。可用「任务管理器」结束残留的 `pythonw.exe` / `python.exe`。
- **中文乱码**：Windows Terminal 下执行 `chcp 65001`
- **手机连不上**：确认防火墙放行 17820；优先 USB + `phone-link`
