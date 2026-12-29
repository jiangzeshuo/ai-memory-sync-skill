# AI Memory Sync

一套专为 **Windows 10/11** 打造的多设备、多 AI Agent（Antigravity / Codex / Claude Code / Cursor 等）本地优先无损同步 Skill 与开箱脚本套件。

目标是不同步客户端运行目录、不合并覆盖对话侧栏，并隔离本地凭据。新设备优先运行独立安全暂存模式的离线演示，再按所需功能部署。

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

