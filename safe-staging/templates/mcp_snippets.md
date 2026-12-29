# 脱敏 MCP 接入配置模板（本地 EverOS）

> 说明：以下模板仅连接本机 `127.0.0.1:8000`，不含任何远程密钥。`NO_PROXY` 用于防止 Windows 系统代理中的 `[::1]` 触发 `httpx.InvalidURL`。

## 1. Antigravity / Cursor / Claude Desktop（`mcp_config.json`）

```json
{
  "mcpServers": {
    "everos": {
      "command": "uvx",
      "args": [
        "everos-mcp"
      ],
      "env": {
        "EVEROS_BASE_URL": "http://127.0.0.1:8000",
        "NO_PROXY": "localhost,127.0.0.1",
        "no_proxy": "localhost,127.0.0.1"
      }
    }
  }
}
```

## 2. Codex（`~/.codex/config.toml`）

```toml
[mcp_servers.everos]
command = "uvx"
args = ["everos-mcp"]

[mcp_servers.everos.env]
EVEROS_BASE_URL = "http://127.0.0.1:8000"
NO_PROXY = "localhost,127.0.0.1"
no_proxy = "localhost,127.0.0.1"
```

## 3. Claude Code CLI

```bash
claude mcp add everos -e EVEROS_BASE_URL=http://127.0.0.1:8000 -e NO_PROXY=localhost,127.0.0.1 -- uvx everos-mcp
```

