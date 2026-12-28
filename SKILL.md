---
name: ai-memory-sync
description: 多设备、多 AI Agent（Antigravity / Codex / Claude Code / Cursor 等）的本地优先同步架构指南与落地流程。涵盖 EverOS Markdown 长期记忆、按主机名独立只读热快照（不合并覆盖侧栏）、Config 双向只增不删合并、NAS 与 GitHub 私有库分层同步、本地 Web 控制台及脱敏防泄露规范。当用户要求搭建多电脑同步、同步 AI 记忆/Skills/MCP、查阅另一台主机快照或排查同步冲突时触发。
---

# AI Memory Sync（多机多 Agent 无损同步指南）

本 Skill 沉淀了一套经过实测的**零侵入、零冲突、密钥完全本地隔离**的多电脑 / 多 Agent 同步架构。

## 一、核心原则（绝不踩坑）

1. **绝不直接同步客户端安装目录或底层运行库**：
   - 严禁把 `~/.gemini/`、`~/.codex/`、软件安装目录或底层数据库直接放进 NAS/网盘同步，否则跨机绝对路径、文件锁与缓存冲突会损坏客户端。
   - 所有同步围绕一个**独立中立的数据仓**（例如 `<HUB_DIR>`，如 `D:\ai_memory`）展开。
2. **数据分层解耦，各走各的通道**：

| 数据层级 | 存放位置 | 同步通道 | 同步策略 |
| --- | --- | --- | --- |
| **长期记忆（EverOS）** | `<HUB_DIR>/everos_data/` | NAS 同步 + GitHub 私有库 | 纯 Markdown 落盘，各机通过 `EVEROS_ROOT` 直读；`.index/` 本地重建，绝不同步 |
| **配置与能力（Config）** | `<HUB_DIR>/gemini_sync/config/` | NAS 同步（脚本中转） | Skills / Plugins / 规则双向 `robocopy /E /XO` 只增不删；`mcp_config.json` 键级合并，自动跳过含盘符硬编码的条目 |
| **对话历史（History）** | `<HUB_DIR>/gemini_sync/snapshots/<HOSTNAME>/` | NAS 同步（脚本中转） | **按主机名独立导出 SQLite 热快照，只读不合并本机侧栏**，跨机通过只读脚本检索 |
| **产出文本与脚本** | `<HUB_DIR>/outputs/`、`<HUB_DIR>/scripts/` | GitHub 私有库 + NAS | Git 版本回溯 + 冲突自动切 `conflict-<HOST>-<TS>` 分支保底 |
| **大体积产物** | `<HUB_DIR>/large_files/` | 仅 NAS 同步 | `.gitignore` 屏蔽，不占 GitHub 空间 |

---

## 二、安全与防泄露基线（发布/同步前必检）

1. **必须排除出 Git 的路径**（见 `templates/.gitignore.template`）：
   - `everos_data/everos.toml`（含 LLM / Embedding API Key）
   - `everos_data/.index/`、`everos_data/.tmp/`、`everos_data/*.lock`、`*.db*`
   - `gemini_sync/`（含个人历史对话快照、本地插件与第三方 MCP 凭据）
   - `large_files/*`、`__pycache__/`、`*.pyc`
2. **NAS 同步客户端排除规则**：
   - 绑定 `<HUB_DIR>` 时务必排除：`.git`、`.index`、`.tmp`、`*.lock`、`*.db`、`*.db-wal`、`*.db-shm`、`everos.toml`。
3. **发布到 GitHub 前执行密钥与隐私扫描**：
   - 检查所有待提交文件，严禁出现 OpenAI/DeepSeek API 密钥前缀、GitHub PAT 前缀、SSH 私钥文件头、真实用户名、内网 IP 或明文 `api_key` / `token`。

---

## 三、Windows 高频踩坑与标准解法

1. **SSH 私钥权限被沙箱规则继承导致 `Permission denied`**：
   - Windows 上若沙箱给用户目录追加了继承权限，OpenSSH 会报 `UNPROTECTED PRIVATE KEY FILE`。
   - **正确修法**（在管理员 PowerShell 单条原子执行，切勿先单独 `/inheritance:r` 导致自锁）：
     ```powershell
     takeown /f "$env:USERPROFILE\.ssh\id_rsa"
     icacls "$env:USERPROFILE\.ssh\id_rsa" /inheritance:r /grant:r "${env:USERNAME}:F" "SYSTEM:F"
     ssh -T git@github.com
     ```
2. **`NO_PROXY` 含 `[::1]` 导致 `httpx.InvalidURL: Invalid port: ':1]'`**：
   - Windows 系统代理常把 `[::1]` 写入 `NO_PROXY`，导致 EverOS 启动崩溃。
   - 启动服务前和 MCP 环境变量中必须显式覆盖清洗：
     ```powershell
     $env:NO_PROXY = "localhost,127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"
     $env:no_proxy = $env:NO_PROXY
     ```
3. **`everos-mcp` 本地端点环境变量名**：
   - 必须使用 `EVEROS_BASE_URL=http://127.0.0.1:8000`（而非 `EVEROS_URL`），否则 `everos-mcp` 会回落请求云端并因无云端密钥退出。
4. **防双开文件锁 `EngineLockHeldError`**：
   - 同一个 `everos_data` 目录同一时间只允许一个 `everos` 进程持有 `.index\sqlite\ome.db.lock`；启动前先探测 `/health`，已运行则直接复用。
5. **同机跨客户端共享 MCP（Antigravity + Codex）**：
   - 两端分别使用 JSON（`mcp_config.json`）与 TOML（`config.toml`），不要手改互抄。使用 `CC Switch` 统一纳管或通过脚本按键合并，避免覆盖 Codex 运行时配置。

---

## 四、新电脑接入 5 步标准流程

1. **拉取仓库并绑定 NAS 同步**：
   - 配置新电脑 SSH Key 至 GitHub，执行 `git clone git@github.com:<GITHUB_USER>/<REPO>.git <HUB_DIR>`；
   - 如使用 NAS 同步，将远端同一目录绑定到 `<HUB_DIR>` 并加上第二章的排除规则。
2. **安装并初始化 EverOS**：
   ```powershell
   pip install -U everos
   [Environment]::SetEnvironmentVariable("EVEROS_ROOT", "<HUB_DIR>\everos_data", "User")
   Copy-Item "<HUB_DIR>\everos_data\everos.toml.example" "<HUB_DIR>\everos_data\everos.toml"
   ```
   编辑本地 `<HUB_DIR>\everos_data\everos.toml` 填入你自己的 `[llm]` API Key（该文件永不上传）。
3. **启动 EverOS 与本地 Web 控制台**：
   - 运行 `scripts/start_everos.ps1`（验证 `http://127.0.0.1:8000/health` 返回 `status: ok`）。
   - 如需网页端一键操作，运行 `scripts/control_panel_server.py`（访问 `http://127.0.0.1:8765/`），并在 Chrome 书签栏收藏该地址。
4. **接入本地 Agent**：
   - 按 `templates/mcp_snippets.md` 将 `everos` 写入 Antigravity / Codex / Claude Code 配置；
   - 在全局 `AGENTS.md` 中约定“偏好与决策主动调用 `everos.add_memory`，跨机回忆先调用 `everos.search_memory` / `list_memories`”。
5. **开启定时只读快照与配置同步**：
   - 管理员 PowerShell 运行一次 `scripts/install_sync_task.ps1` 注册每小时任务（双向同步 config + 热备份本机快照至 `snapshots/<HOSTNAME>/`）。
   - 需在其他电脑查询某主机近期对话时，运行：
     ```powershell
     python "<HUB_DIR>\scripts\query_snapshots.py" --host <TARGET_HOST> --days 3
     ```
