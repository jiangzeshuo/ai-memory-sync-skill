# ai-memory-sync Skill

一套多设备、多 AI Agent（Antigravity / Codex / Claude Code / Cursor 等）的本地优先无损同步工作流 Skill，包含完整的分层架构、Windows 踩坑解法与防密钥泄露模板。

## 目录内容

- `SKILL.md`：完整架构、同步流程、排障手册与新机接入步骤
- `templates/.gitignore.template`：防止本地密钥、索引数据库、大文件与个人快照误传 GitHub 的标准忽略模板
- `templates/mcp_snippets.md`：多客户端接入本地 EverOS MCP 的脱敏配置片段

## 安装方式

将整个 `ai-memory-sync` 文件夹复制到你的全局 Skills 目录即可：

- **Antigravity**：`~/.gemini/config/skills/ai-memory-sync/`
- **Codex**：`~/.codex/skills/ai-memory-sync/`

## 安全说明

本 Skill 全部内容均已脱敏，不含任何个人 API Key、Token、内网 IP、SSH 私钥或私人对话数据。实际部署时请将密钥保留在本地被 `.gitignore` 排除的 `everos.toml` 中。
