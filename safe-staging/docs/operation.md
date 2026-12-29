# 使用与验收操作手册

## 1. 空白部署

Python 3.12+，先运行 README 中的 demo 与测试。以下命令使用彼此独立的私人目录，**不是**现有 Agent 安装目录或真实数据仓库。开始时先用样例。

```powershell
$base=Join-Path $env:LOCALAPPDATA "AI-Memory-Sync-Sandbox"
$hub=Join-Path $base "hub"
$stage=Join-Path $base "stage"
if (Test-Path -LiteralPath $base) { throw "测试目录已存在，先确认内容。" }
New-Item -ItemType Directory -Path $hub,$stage | Out-Null
Set-Content -LiteralPath (Join-Path $stage "example.md") -Value "Synthetic example" -Encoding UTF8
python -X utf8 scripts/sync_core.py sync --hub "$hub" --local "$stage" --host host-a --file example.md
python -X utf8 scripts/sync_core.py sync --hub "$hub" --local "$stage" --host host-a --file example.md --apply
```

第二机给不同主机 ID，指定同一个经授权的共享 hub 和不同本地 stage，运行同样的同步命令。hub 内部布局：markdown/、conflicts/<host>/、snapshots/<host>/。配置、二进制、日志都不在 Markdown 同步列表中。未列出的文件绝不主动发现或处理。同步**仅新增**：双方都有文件且内容不同即产生冲突副本，使用 SHA-256 文件名去重；不会把编辑、删除自动应用到对方。必须确保所有客户端使用相同大小写路径和唯一主机 ID。每个共享目录只允许已授权的写入者，不支持恶意并发修改目录结构；使用本地快照后再通过 NAS 软件同步。如共享传输本身产生重复版本需审查后再应用。

## 2. 只读历史快照

先由用户或客户端自身合法导出筛选过的内容，再转换成一个专用 SQLite 文件（不是直接把原生库传入）。结构如下：

```sql
CREATE TABLE conversations (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  modified_utc TEXT NOT NULL
);
```

时间使用 ISO 8601 UTC/带时区字符串。一台主机最多 10000 条/次、单字段 8 MiB，超限拒绝。真正的客户端导出适配器因版本而异，目前尚未提供，不能把原生数据库当本格式读。快照使用 SQLite 在线 backup 取得一致输入，只导出四个列的新 SQLite；原生客户端路径不触碰，其他表不进入发布文件。源文件必须已审核（即使额外表不会出现在结果中，backup 会在临时私人目录读取源库）。避免把私密正文和秘密写入导出。内容相同不重复发布；文件名带 UTC 时间及内容哈希。仅查询指定主机的最新成功快照。

```powershell
python -X utf8 scripts/sync_core.py snapshot --hub "$hub" --host host-a --source "<reviewed-export.sqlite>"
# 审核后：
python -X utf8 scripts/sync_core.py snapshot --hub "$hub" --host host-a --source "<reviewed-export.sqlite>" --apply
python -X utf8 scripts/query_snapshots.py --hub "$hub" --host host-a --days 3 --limit 50 --term "example"
```

报告 snapshot 文件名和查询时间；如果为空或过期，说明状态不明，不宣称另一台没有新消息。快照目前为独立只读历史文件，不自动清理，保留/删除策略由用户另行决定。

## 3. MCP 配置

手动建立两个独立的最小脱敏 JSON 文件，结构参考 templates/mcp_snippets.md。仅支持 `uvx everos-mcp` 入口及白名单本地环境值，强制添加本地 BASE_URL，其他入口不纳入同步。预览分别显示 accepted/skipped/conflicts，审核后创建新文件；不覆盖已有输出。左侧同名键优先保留供比较，不能直接覆盖真实配置。

```powershell
python -X utf8 scripts/sync_core.py merge-config --left "<left.json>" --right "<right.json>" --output "<review.json>"
# 审核后加 --apply
```

## 4. 官方 EverOS（可选，非 demo）

为此用途新建每机独立私有根，确认 Python、所选 provider、LLM 凭据以及联网/数据处理边界。按 [EverOS v1.8.0 配置](https://github.com/EverMind-AI/EverOS/blob/v1.8.0/docs/configuration.md) 安装你审查过的版本。以下命令只在用户明确准备部署时执行。请先确认 PyPI 对应版本存在并在隔离虚拟环境安装，不要覆盖现有环境。

```powershell
python -m venv "<private-venv>"
# 激活该 venv 后：
python -m pip install "everos==1.8.0"
everos init --root "<private-local-root>"
# 在本机编辑该根目录 everos.toml，选择 provider、密钥和关闭不必要输入日志；不发到聊天。
# 检查 api.host 为 127.0.0.1、port 为 8000；不绑定网络接口。
.\scripts\start_everos.ps1 -LocalRoot "<private-local-root>"
```

另一个终端使用 `Invoke-RestMethod http://127.0.0.1:8000/health` 确认官方服务运行，并核对进程启动参数/根目录。端口占用时脚本拒绝继续，无自动终止/复用。原始指南中的固定全局环境变量、直接共用根及 SSH 权限修改不属于本版本运行流程。不同设备导入暂存记忆前，停本地服务，按照官方存储布局确认 Markdown 路径，做备份和逐文件审查，通过正式服务重新索引；具体导入与索引验收尚未自动化。远程模型选择需单独同意。

## 5. 状态控制台及定时任务

```powershell
python -X utf8 scripts/control_panel_server.py --hub "$hub"
```

打开 http://127.0.0.1:8765/ 查看主机、快照计数和最近时间。该页仅只读，不提供任意文件读取、编辑或执行，不面向公网；Ctrl+C 即停。

按 templates/job.example.json 创一个**私人** JSON 文件，将路径、唯一 host 和 Markdown allowlist 改为你已经同意的具体暂存目录；可选 snapshot_source 只能是明确授权的标准导出文件。先预览：`python -X utf8 scripts/run_job.py --job "<private-job.json>"`。然后在 Windows PowerShell 用以下命令预览计划任务，明确同意定时同步后再加 -Apply：

```powershell
.\scripts\install_sync_task.ps1 -Job "<private-job.json>"
# 经批准才运行：
.\scripts\install_sync_task.ps1 -Job "<private-job.json>" -Apply
# 查看状态：Get-ScheduledTaskInfo -TaskName AI-Memory-Sync-Staging
# 停用：Disable-ScheduledTask -TaskName AI-Memory-Sync-Staging
```

任务每小时执行一次明确配置的暂存文件，同名任务不覆盖。不以管理员权限默认运行。不读取真实 Agent 安装目录，不自动导出历史。正常回执与异常由计划任务退出码检查。若更改输入范围或目的地，需要重新审查。任务文件和目录仅限用户本人写入。真实 Windows 计划任务须本机复测；Linux 环境不能声称已经注册。

## 6. Git / NAS 与发布

同步包源码与私人 hub 是两个完全不同的目录。公共源码只发布明确允许的代码、示例、合成测试；私有配置、所有真实记忆/快照、日志、索引、API key 不进入公共仓库。可选 Git/NAS 同步由用户配置，不由本脚本自动 git push 或创建分支。若用户选择私有 NAS，配置 ACL、加密、传输排除、备份、冲突管理。不要依赖 Git ignore 抵消已经跟踪过的秘密；若误发布，先撤销/轮换相关密钥。正则扫描只是启发式，不能替代人工审核。公共发布前审核完整 zip 文件清单，不打包任何真实 hub。
