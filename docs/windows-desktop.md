# Windows 电脑端桌面 App

灵枢电脑端：在 Windows 上打开**独立应用窗口**（标题「灵枢」），Agent 仍在本机运行；手机通过局域网或 USB 遥控同一批会话。

交付物是原生窗口（安装包内嵌 WebView2 / pywebview），**不是**让你去系统浏览器里打开网页。

## 分工（对齐 Codex）

| 端 | 职责 |
|----|------|
| **Windows 电脑端** | 跑 Agent、改文件、持有密钥；三栏界面（项目/会话、对话、审阅）；开启手机遥控并显示二维码 |
| **安卓手机端** | 遥控同伴：扫码配对、会话列表、下任务、看进度、批准/拒绝危险命令、切换模型 |

不做：公网中继、OpenAI 账号、操作 Windows 桌面应用（Computer Use）、iOS / macOS 桌面。

## 安装（推荐：独立安装包，无需 Python）

1. 打开 [GitHub Releases](https://github.com/yangweijie963/lingshu/releases)，下载最新：
   - **`Lingshu-Setup-<version>-x64.exe`** — 正式安装包（推荐）
   - 或 **`Lingshu-<version>-windows-x64-portable.zip`** — 便携版（解压后运行 `Lingshu.exe`）
2. 运行安装包：默认**按当前用户安装**（无需管理员 / UAC）；如需装到所有用户，可在向导中选择。
3. 开始菜单会出现「**灵枢**」；默认勾选创建桌面快捷方式。
4. 安装结束可直接启动。关闭「灵枢」窗口后本地服务一并退出。

卸载：通过「应用和功能」或开始菜单卸载程序即可。默认**保留**用户配置目录 `%USERPROFILE%\.lingshu`（邀请码、配对与会话等）。

配置 API Key（任选）：

```bat
setx LINGSHU_API_KEY "sk-..."
setx LINGSHU_BASE_URL "https://api.openai.com/v1"
setx LINGSHU_MODEL "gpt-4o"
```

也可在工作目录放置 `lingshu.toml`（参见仓库内 `lingshu.toml.example`）。

校验下载（可选）：Release 附带 `SHA256SUMS.txt`。

## 开发者 / 源码安装（可选）

需要改代码或调试时，再使用 Python 源码安装：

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

`".[desktop]"` 会安装 **pywebview**，用于打开独立应用窗口。

验证：

```bat
lingshu --version
python -m lingshu.smoke
```

### 源码树内双击启动（无控制台黑窗）

| 文件 | 说明 |
|------|------|
| **`启动灵枢电脑端.vbs`** | **源码安装后的日常入口**。无控制台黑窗；关闭「灵枢」窗口后本地服务一并退出。文件名可含中文，**文件内容为纯 ASCII** |
| `启动灵枢电脑端.bat` | 调试用；可能闪一下控制台 |
| `.venv\Scripts\lingshu-desktop.exe` | 安装后可选的无控制台入口（gui-scripts） |

```bat
lingshu desktop -w E:\software\lingshu
lingshu desktop --mock
lingshu desktop --no-open
```

`--no-open` 只起同伴服务、不打开窗口（仍可用浏览器访问 `/app/` 做调试；**日常交付路径是原生窗口**）。

## 本地自行打包（维护者）

在已安装 Python 3.11+ 的 Windows 上：

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build_windows.ps1
```

产物：

- `dist\Lingshu\Lingshu.exe`（PyInstaller onedir）
- `dist\Lingshu-<version>-windows-x64-portable.zip`
- `dist\Lingshu-Setup-<version>-x64.exe`（需 [Inno Setup 6](https://jrsoftware.org/isinfo.php) 的 `ISCC.exe`）

CI：推送 `main` / PR（相关路径变更）或打 `v*` 标签时，[`.github/workflows/build-windows-installer.yml`](../.github/workflows/build-windows-installer.yml) 会在 `windows-latest` 上构建并上传制品；打 tag 时自动挂到 GitHub Release。

## 界面说明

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

（安装包用户若未装 Python CLI，请用源码环境或另行安装 `lingshu` 命令。）

手机填 `127.0.0.1` / `17820`，或直接扫码（扫码里的 host 若是局域网 IP，USB 场景请改成 `127.0.0.1` 再配对）。

## 仅 CLI 同伴服务

若不需要图形界面，仍可用：

```bat
lingshu serve
```

桌面 UI 同样挂在 `/app/`。

## 故障排查

- **安装包 / 便携版无法启动**：确认系统已安装 [WebView2 运行时](https://developer.microsoft.com/microsoft-edge/webview2/)（Win10/11 通常已预装）；杀毒软件是否拦截；查看是否有「灵枢」错误对话框。
- **报错 `pywebview must be run on a main thread`**（源码安装）：请更新到包含本修复的版本；窗口必须在主线程启动。
- **提示未安装 pywebview**（源码安装）：`pip install -e ".[desktop]"`
- **双击 `.vbs` 报「未结束的字符串常量」**：说明脚本被写成了 UTF-8 中文；请更新到本仓库当前版本（启动脚本须为纯 ASCII）。
- **关掉窗口后 17820 仍被占用**：用「任务管理器」结束残留的 `Lingshu.exe` / `pythonw.exe` / `python.exe`。
- **中文乱码**（CLI）：Windows Terminal 下执行 `chcp 65001`
- **手机连不上**：确认防火墙放行 17820；优先 USB + `phone-link`
