# EverOS 长期记忆自动读写规则模板

> 将下方内容追加到 Antigravity（`~/.gemini/config/AGENTS.md`）与 Codex（`~/.codex/AGENTS.md`）末尾即可。

```markdown
## EverOS 长期记忆
- 本机已接入本地 EverOS 长期记忆服务（`http://127.0.0.1:8000`，MCP 服务名 `everos`）。
- 当用户表达长期偏好、工作流约定、项目架构决策、设备路径约定或明确要求记住某事时，主动调用 `everos.add_memory` 写入跨端长期记忆（不要等待用户每次提醒）。
- 需要回忆跨会话背景、其他电脑快照或跨客户端历史工作时，优先调用 `everos.search_memory` 或 `everos.list_memories` 检索，需要时再只读检索本地快照目录。
```
