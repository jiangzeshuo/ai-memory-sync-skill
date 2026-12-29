# AI Memory Sync

**基于 EverOS + MCP + Markdown + SQLite + NAS + Git/GitHub 的跨设备、跨客户端、跨 Agent AI 记忆与能力同步 Skill。**

> Local-first AI memory and capability sync across devices, clients, and agents, powered by EverOS, MCP, SQLite snapshots, NAS and Git.

让 Codex、Antigravity、Claude Code、Cursor 等支持 MCP 的 AI 客户端，不再各自维护一套孤立的记忆。不同电脑上的 AI 可以通过统一的记忆接口，读取用户已授权同步的长期偏好、项目背景、工作方式和相关历史资料；换设备或换 Agent 时减少重复解释、手动整理和重新配置。

**这不是简单的聊天记录备份，也不是把 AI 客户端安装目录放进网盘。** 项目把 AI 记忆、对话历史、Skills/MCP 配置、项目产出分层管理，让 AI 自己调用工具完成检索、复用与同步，并保留每台设备独立的运行环境。

## 技术架构

| 技术 / 组件 | 在跨端同步中的作用 |
| --- | --- |
| [EverOS](https://github.com/EverMind-AI/EverOS) + Markdown | 长期记忆引擎。将已授权的偏好、项目知识与工作流存成可读、可版本管理的 Markdown；每机独立运行服务和索引。 |
| MCP（Model Context Protocol） + `everos-mcp` | 为不同 AI 客户端提供共同的记忆读写接口；Agent 可调用 `add_memory`、`search_memory`、`list_memories`，而不是各端手动复制记忆。 |
| Python 标准库 + SQLite Online Backup / WAL | 在获授权后导出按主机隔离的只读对话快照，支持跨机查询。既有 Windows 原生快照适配针对 Antigravity；其他客户端需要各自适配或提供标准化导出。 |
| NAS / 私有同步目录 + Git / 私有 GitHub 仓库 | NAS 承载受控的跨设备文件同步；Git 提供获准文本与脚本的版本回溯、冲突审查。真实数据不上传本公开源码仓库。 |
| PowerShell + Robocopy + JSON/TOML 配置 + Windows Task Scheduler | 组成既有 Windows 配置同步、调度与启动脚本；文件按规则增量交换、配置按键处理，路径和密钥需本机隔离。 |
| Python HTTP Server + HTML / 本地 Web 控制台 | 统一展示服务、快照和同步状态；安全暂存模式仅提供只读元数据，既有 Windows 模式提供额外操作入口。 |
| 可选 Embedding / Reranker | EverOS 可配置语义检索与重排（例如 Qwen3-Embedding、Qwen3-Reranker）；使用远程模型前需确认数据处理与费用，不是离线演示必需项。 |

```mermaid
flowchart TB
    subgraph A["设备 A · 独立运行环境"]
        A1["Codex / Antigravity / Claude Code / Cursor"] <-->|MCP| EA["本地 EverOS"]
        EA <--> MA["Markdown 长期记忆"]
        A1 --> SA["授权对话导出 / 配置暂存"]
    end
    subgraph B["设备 B · 独立运行环境"]
        B1["Codex / Antigravity / Claude Code / Cursor"] <-->|MCP| EB["本地 EverOS"]
        EB <--> MB["Markdown 长期记忆"]
        B1 --> SB["授权对话导出 / 配置暂存"]
    end
    MA <-->|审核后增量同步| HUB["私有数据仓：NAS / Git"]
    MB <-->|审核后增量同步| HUB
    SA --> HUB
    SB --> HUB
    HUB --> Q["按主机查询快照 / 配置与冲突审查"]
    HUB --> WEB["本地状态控制台"]
```

### AI 如何更方便地同步与接力？

1. **跨设备**：在电脑 A 保存已授权的项目决策或长期偏好；受控同步完成后，电脑 B 的 AI 可通过本地 EverOS 检索同一份知识。
2. **跨客户端、跨 Agent**：Codex、Antigravity、Claude Code、Cursor 通过统一 MCP 记忆接口共享背景；不要求这些客户端使用相同的模型、对话数据库或侧栏格式。
3. **跨会话与能力复用**：需要追溯历史时，查询指定主机的只读快照；需要迁移 Skills/MCP 配置时，按授权规则生成或审查增量变更，而非覆盖原配置。
4. **AI 自助部署**：把本仓库作为 Skill 交给支持 Skills 的 AI，它可以根据 `SKILL.md` 执行环境检查、离线演示、受控部署和验收，不必让用户手工拼接每一项工具。

以上是架构与使用目标：安全暂存模式已通过合成测试；真实设备之间的自动同步、EverOS 服务及各客户端原生历史适配应按所选功能实机复测。同步不是实时强一致，不等于把所有聊天、凭据或 Agent 内部状态合并成同一份数据库。

## 安全暂存模式（推荐先体验）

新增 [safe-staging/](safe-staging/README.md)：Python 3.12+ 标准库即可运行，无真实账户、密钥或联网依赖。

```powershell
cd safe-staging
python -X utf8 scripts/demo.py
python -X utf8 -m unittest discover -s tests -v
```

已通过 13 项合成回归测试及两个模拟主机的演示：仅新增同步、同名冲突保留、配置白名单合并、SQLite WAL 快照与独立查询、只读控制台、计划任务预览入口。此模式不自动读取真实客户端历史，不覆盖实际配置，不自动推送 GitHub；与下方既有 Windows 集成模式分开，不能混用脚本。真实 Windows 计划任务、原生历史导出和 NAS 尚待实机验收。

## 既有 Windows 集成能力（需要逐项授权与实机验证）

- **跨 Agent 共享长期记忆（EverOS）**：纯 Markdown 落盘，支持纯关键词模式与向量语义 + 重排模式（`Qwen3-Embedding` / `bge-m3` 等），多客户端通过 `everos-mcp` 读写同一份记忆。
- **按主机名独立只读热快照**：每台电脑定时热备份自己的 Antigravity 对话数据库至 `snapshots/<HOSTNAME>/`，**永不覆盖或弄乱对方侧栏**；支持通过脚本或网页端跨机全文检索。
- **Skills / Plugins / 通用 MCP 双向同步**：只增不删同步全局配置，自动跳过带本地盘符硬编码的 MCP 条目。
- **GitHub 防冲突双备同步**：自动 `pull --rebase` 与 `push`，发生冲突时自动切 `conflict-<HOST>-<TS>` 分支保底不丢数据。
- **本地 Web 控制台（`127.0.0.1:8765`）**：可视化查看 EverOS（含向量模式状态）、快照条数与 Git 状态，支持一键启停服务、一键同步、跨机检索、查看实时日志，并支持通过 `custom_apps.json` 扩展自定义本地服务。

## 目录结构

```text
ai-memory-sync-skill/
├── safe-staging/                       # 独立演示、只增同步、快照及测试
├── SKILL.md                              # AI 自动落地执行协议（Phase 0 -> Phase 5）
├── README.md
├── scripts/                              # 全参数化、零硬编码可执行脚本
│   ├── control_panel_server.py           # 本地 Web 控制台后端（Python 标准库，无第三方依赖）
│   ├── panel.html                        # 控制台单页前端
│   ├── start_everos.ps1                  # 自动清洗 NO_PROXY 并防双开启动 EverOS
│   ├── sync_antigravity.ps1              # Config 双向合并 + 按主机名只读热快照
│   ├── sync_github.ps1                   # GitHub 自动同步与冲突保底脚本
│   ├── install_sync_task.ps1             # 注册每小时 Windows 计划任务
│   ├── setup_autostart.ps1               # 写入 Startup 无黑框开机自启
│   └── query_snapshots.py                # 跨主机只读 FTS 全文检索脚本
└── templates/                            # 完全脱敏配置模板
    ├── .gitignore.template               # 严格隔离密钥、数据库、大文件与快照
    ├── mcp_snippets.md                   # Antigravity / Codex / Claude Code 接入模板
    ├── everos_vector_snippet.toml        # 硅基流动（vllm）/ 阿里云百炼向量与重排模板
    ├── AGENTS_memory_snippet.md          # 全局自动记忆读写规则模板
    └── custom_apps.example.json          # 控制台自定义本地服务配置示例
```

## 快速安装

1. 克隆本仓库或下载复制到任意本地 AI 客户端的全局 Skills 目录：
   - **Antigravity**：`C:\Users\<用户名>\.gemini\config\skills\ai-memory-sync\`
   - **Codex**：`C:\Users\<用户名>\.codex\skills\ai-memory-sync\`
2. 在新电脑对你的 AI 说：
   > 请读取 `ai-memory-sync` Skill 的 `SKILL.md`，先运行安全暂存模式的离线演示；实际接入时按 Phase 0 到 Phase 5 逐项确认与验证。

## 安全与隐私声明

公开仓库仅存放源码、脱敏示例与合成测试；私人数据仓必须在独立路径，并使用经授权的私有同步目标。禁止将实际记忆、历史快照、密钥、运行索引或私人配置放入本公开仓库。既有自动 Git 同步脚本会暂存变更，绝对不要对公开源码仓库或未经核实的远端运行；忽略规则不能保护已经跟踪的文件。

