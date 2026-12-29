---
name: ai-memory-sync
description: >-
  基于 EverOS、MCP（everos-mcp）、Markdown、SQLite 只读快照、NAS、Git/GitHub 私有仓库、Python 与 PowerShell 的本地优先 AI 记忆与能力同步 Skill。
  Use when users need to share AI long-term memory, project context, approved Skills/MCP config, and host-specific conversation snapshots across devices, clients, or agents (Codex, Antigravity, Claude Code, Cursor), or want AI-assisted deployment and sync conflict review.
---

# AI Memory Sync（跨设备、跨客户端、跨 Agent）

核心技术组合：EverOS / Markdown 负责长期记忆，MCP 负责统一 Agent 调用，SQLite Online Backup 负责独立历史快照，NAS / Git 负责获准数据跨设备传输与版本管理，Python / PowerShell 负责自动化执行与本地控制台。详见 [技术架构与应用场景](README.md#技术架构)。

> **适用平台**：Windows 10 / 11（PowerShell 5.1+、Python 3.12+、Git、`uv` / `uvx`）。macOS/Linux 仅可参考分层思想与 `query_snapshots.py`，不可直接执行 `.ps1` / `robocopy` 脚本。

本 Skill 提供独立安全暂存模式与既有 Windows 集成脚本。默认先使用安全暂存模式；实际部署须经用户明确授权后逐项检查，未经实机验收不能宣称完整部署成功。

## 安全暂存模式（推荐默认入口）

先阅读 [safe-staging/README.md](safe-staging/README.md) 与 [safe-staging/docs/workflow.md](safe-staging/docs/workflow.md)，运行 `python -X utf8 safe-staging/scripts/demo.py` 和 `python -X utf8 -m unittest discover -s safe-staging/tests -v`。此模式只操作明确授权的暂存路径，默认预览，不采集原生数据库、不覆盖真实配置、不推送任何远端。13 项合成测试通过与真实设备集成验收是不同结论。

后续真实 Windows 集成沿用原脚本，必须确认用户明确选择该模式、指定路径与权限。仅在独立私有数据仓运行；绝对不要对本公开源码仓库或未知远端执行 `scripts/sync_github.ps1`，不要用公开仓库保存任何真实记忆、历史、配置或凭据。注册后台任务、启用自启、写入客户端及上传私有数据需逐项确认。每台设备保持独立本地运行根与索引。

---

## 一、四层解耦架构（核心约束）

1. **绝不直接同步客户端目录或运行锁文件**：严禁把 `~/.gemini/`、`~/.codex/`、软件安装目录或底层数据库直接放进 NAS/网盘同步；所有跨机数据统一收口到中立数据仓 `<HUB_DIR>`（如 `D:\ai_memory`）。
2. **数据分层**：

| 层级 | 位置 | 同步通道 | 策略 |
| --- | --- | --- | --- |
| **长期记忆（EverOS）** | `<HUB_DIR>/everos_data/` | NAS 同步 + GitHub 私有库 | 纯 Markdown 落盘，`EVEROS_ROOT` 直读；`.index/` 绝不同步，各机自动重建 |
| **配置与能力（Config）** | `<HUB_DIR>/gemini_sync/config/` | NAS 同步（脚本中转） | Skills / Plugins / 规则双向 `robocopy /E /XO` 只增不删；`mcp_config.json` 按键合并，跳过含盘符硬编码项 |
| **对话历史（History）** | `<HUB_DIR>/gemini_sync/snapshots/<HOSTNAME>/` | NAS 同步（脚本中转） | **按主机名独立导出 SQLite 在线热快照，只读不合并本机侧栏** |
| **文本产出与脚本** | `<HUB_DIR>/outputs/`、`<HUB_DIR>/scripts/` | GitHub 私有库 + NAS | Git 版本回溯，冲突自动切 `conflict-<HOST>-<TS>` 分支保底 |
| **大体积产物** | `<HUB_DIR>/large_files/` | 仅 NAS 同步 | `.gitignore` 屏蔽，不占 GitHub 空间 |

---

## 二、AI 自动落地执行流水线（Phase 0 -> Phase 5）

### Phase 0：只读环境探测与收集变量
执行前先只读检查：`git --version`、`python --version`、`uvx --version`。只有用户同意接入相应客户端和私有 Git 远端后，才检查已选客户端配置路径与 SSH 连接。然后一次性向用户确认 4 项（缺省按推荐值）：
1. **接入类型**：`Day-0 首机初始化` 还是 `新电脑接入已有仓库`？
2. **本地数据仓路径 `<HUB_DIR>`**：推荐 `D:\ai_memory`（或用户工作区目录）。
3. **是否启用 NAS 同步（如飞牛/Syncthing）与 GitHub 私有库**：私有库 SSH 地址（如有）。
4. **是否开启向量语义检索与本地 Web 控制台**：需用户自备 LLM Key（及可选 SiliconFlow / 百炼 Embedding Key）。

### Phase 1：初始化 `<HUB_DIR>` 并部署内置脚本
1. **新电脑接入已有仓库**：`git clone <PRIVATE_REPO_URL> "<HUB_DIR>"`（若尚未有脚本，从本 Skill 的 `scripts/` 复制全套文件到 `<HUB_DIR>\scripts\`）。
2. **Day-0 首机初始化**：
   - 创建 `<HUB_DIR>\` 及其子目录 `everos_data`、`outputs`、`large_files`、`scripts`。
   - 将本 Skill 的 `templates/.gitignore.template` 复制为 `<HUB_DIR>\.gitignore`。
   - 将本 Skill 的 `scripts\*` 全部复制到 `<HUB_DIR>\scripts\`。
   - 初始化 Git（`git init -b main`）并关联私有远端（注意：若修复本机 `.ssh\id_rsa` ACL，需在管理员 PowerShell 单条原子执行 `takeown` + `icacls /inheritance:r /grant:r "${env:USERNAME}:F" "SYSTEM:F"`，禁止单独跑 `/inheritance:r`）。
3. **NAS 同步排除规则（绑定 `<HUB_DIR>` 时必加）**：
   `.git`、`.index`、`.tmp`、`*.lock`、`*.db`、`*.db-wal`、`*.db-shm`、`everos.toml`。

### Phase 2：安装、配置与启动 EverOS（含向量检索升级）
1. 安装并设置持久化环境变量：
   ```powershell
   pip install -U everos
   [Environment]::SetEnvironmentVariable("EVEROS_ROOT", "<HUB_DIR>\everos_data", "User")
   $env:EVEROS_ROOT = "<HUB_DIR>\everos_data"
   ```
2. 初始化配置（每机独立；使用官方 CLI，已存在配置不覆盖）：
   ```powershell
   everos init --root "<HUB_DIR>\everos_data"
   ```
3. 提示用户自行打开 `<HUB_DIR>\everos_data\everos.toml` 填入 `[llm]` API Key（**严禁在聊天中回显或收集用户明文 Key，严禁让 `everos.toml` 进 Git**）。
4. **若需开启向量检索与重排**：引导用户参考本 Skill `templates/everos_vector_snippet.toml` 填写 `[embedding]` 与 `[rerank]`（注意 SiliconFlow 重排必须设 `provider = "vllm"`，维度 `dim = 1024`），在停服状态下运行补算：
   ```powershell
   everos cascade backfill --root "<HUB_DIR>\everos_data" --phase all --yes
   ```
5. 启动服务：运行 `scripts\start_everos.ps1`（内部会自动清洗 `NO_PROXY` 中会导致 `httpx.InvalidURL` 的 `[::1]`，并检查 `/health` 防双开 `EngineLockHeldError`）。

### Phase 3：接入本地客户端 MCP 与自动记忆规则
1. 按本 Skill `templates/mcp_snippets.md` 将 `everos` 写入 `~/.gemini/config/mcp_config.json`（JSON）与 `~/.codex/config.toml`（TOML）：
   - **关键字段**：必须设置 `EVEROS_BASE_URL = "http://127.0.0.1:8000"`（不是 `EVEROS_URL`），并附带 `NO_PROXY = "localhost,127.0.0.1"`。
2. 将本 Skill `templates/AGENTS_memory_snippet.md` 的规则分别追加到 Antigravity 与 Codex 的全局 `AGENTS.md`。
3. **可选增强**：
   - 本机同端管理多个客户端 MCP/Skills 推荐配合开源工具 `farion1231/cc-switch`；
   - Codex 底层自动钩子可通过 `codex plugin marketplace add EverMind-AI/EverOS` + `codex plugin add everos@everos` 安装后在会话内 `/hooks` 授权启用。

### Phase 4：启用 Web 控制台、开机自启与每小时快照同步
1. 在 `<HUB_DIR>\scripts\` 执行开机自启配置（通过 `pythonw.exe` 无黑框运行控制台，默认监听 `http://127.0.0.1:8765/`）：
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "<HUB_DIR>\scripts\setup_autostart.ps1"
   ```
   - 如需在控制台展示自定义本地 Web 服务，复制 `templates/custom_apps.example.json` 为 `<HUB_DIR>\scripts\custom_apps.json` 按需填写即可。
   - 引导用户将 `http://127.0.0.1:8765/` 收藏到 Chrome 书签栏。
2. 管理员 PowerShell 运行一次注册每小时自动同步任务（双向 config + 本机只读热快照）：
   ```powershell
   & "<HUB_DIR>\scripts\install_sync_task.ps1"
   ```

### Phase 5：端到端验收门禁（全部实测通过才可宣称完成）
1. **EverOS 健康检查**：`Invoke-RestMethod http://127.0.0.1:8000/health` 返回 `status = ok`（开启向量时核对 `capabilities.embed = true`）。
2. **MCP 链路实测**：通过 `uvx everos-mcp` 验证 `add_memory` / `list_memories` / `search_memory` 返回正常。
3. **同步与快照验证**：运行 `scripts\sync_antigravity.ps1 -Mode sync -Scope all` 正常退出；运行 `python scripts\query_snapshots.py --days 3` 可只读列出主机快照。
4. **Web 控制台验证**：`Invoke-RestMethod http://127.0.0.1:8765/api/status` 返回 HTTP 200 JSON。
5. **防泄露门禁**：执行 `git -C "<HUB_DIR>" status`，断言 `everos.toml`、`gemini_sync/`、`large_files/`、`.index/` 均未进入追踪列表。

