# ai-memory-sync (v2.0)

一套专为 **Windows 10/11** 打造的多设备、多 AI Agent（Antigravity / Codex / Claude Code / Cursor 等）本地优先无损同步 Skill 与开箱脚本套件。

不入侵客户端软件目录、不合并覆盖对话侧栏、不泄露 API Key，新电脑借助 AI 读取本 Skill 即可一键复现完整体系。

## 核心能力

- **跨 Agent 共享长期记忆（EverOS）**：纯 Markdown 落盘，支持纯关键词模式与向量语义 + 重排模式（`Qwen3-Embedding` / `bge-m3` 等），多客户端通过 `everos-mcp` 读写同一份记忆。
- **按主机名独立只读热快照**：每台电脑定时热备份自己的 Antigravity 对话数据库至 `snapshots/<HOSTNAME>/`，**永不覆盖或弄乱对方侧栏**；支持通过脚本或网页端跨机全文检索。
- **Skills / Plugins / 通用 MCP 双向同步**：只增不删同步全局配置，自动跳过带本地盘符硬编码的 MCP 条目。
- **GitHub 防冲突双备同步**：自动 `pull --rebase` 与 `push`，发生冲突时自动切 `conflict-<HOST>-<TS>` 分支保底不丢数据。
- **本地 Web 控制台（`127.0.0.1:8765`）**：可视化查看 EverOS（含向量模式状态）、快照条数与 Git 状态，支持一键启停服务、一键同步、跨机检索、查看实时日志，并支持通过 `custom_apps.json` 扩展自定义本地服务。

## 目录结构

```text
ai-memory-sync-skill/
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
   > 请读取 `ai-memory-sync` Skill 的 `SKILL.md`，按 Phase 0 到 Phase 5 帮我检查环境并搭建多机同步与 EverOS 控制台。

## 安全与隐私声明

本仓库全部脚本与模板均已彻底脱敏，不含任何个人 API Key、Token、SSH 私钥、真实用户名、主机名或内网地址。实际运行时所有密钥仅留在本地被 `.gitignore` 排除的 `everos.toml` 中。
