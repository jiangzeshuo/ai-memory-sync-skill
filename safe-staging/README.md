# AI Memory Sync · 安全暂存模式

一个本地优先、分层的多 Agent / 多设备记忆同步 Skill。基于原仓库公开提交 `82bb255073123ec74ee3c86f8611965f5b91b522`，本包补齐缺失的运行入口，并采用更保守的冲突和私密数据策略。**独立安全暂存模式，与仓库根部既有 Windows 集成脚本分开。**

## 先验证，再安装

要求 Python 3.12+（无额外 Python 依赖即可运行离线 demo 和单测），在仓库的 `safe-staging` 目录运行：

```powershell
python -X utf8 scripts/demo.py
python -X utf8 -m unittest discover -s tests -v
```

Demo 使用临时目录中的两个虚构主机和合成 SQLite 数据，无真实对话、密钥、网络访问、客户端配置改动。退出时清理自己创建的临时目录。预期 `"demo": "PASS"`。

验证通过后，如需安装个人 Skill，请按仓库根目录 README 安装整个仓库（不要把 safe-staging 子目录单独注册成同名 Skill）。安装 Skill 不等于安装 EverOS 服务，也不会自动启动后台同步。

## 运行包组成

| 文件 | 用途 |
|---|---|
| docs/workflow.md | Agent 可调用的流程和明确边界 |
| scripts/sync_core.py | 明确审核过的 Markdown 文件双向仅新增、冲突留存、可移植 EverOS MCP 配置合并、SQLite 只读快照 |
| scripts/query_snapshots.py | 指定唯一主机查询其最近已导出快照 |
| scripts/control_panel_server.py | 本机只读元数据控制台 |
| scripts/start_everos.ps1 | 使用显式私有本地根目录启动官方 EverOS |
| scripts/install_sync_task.ps1 | 可选：每小时运行明确配置的暂存同步任务；默认预览 |
| scripts/run_job.py / demo.py | 作业执行与离线双主机演示 |
| everos_data/everos.toml.example | 脱敏示例；真实初始化请用官方 CLI |
| templates/ | 配置示例和保守 Git 忽略规则 |
| tests/ | 回归测试 |
| docs/ | 操作说明、流程和验收报告 |

## 安全架构

- 每机独立本地 EverOS 根目录；不共享运行态索引或数据库，不同步整个客户端安装目录。
- **仅将人工审核过的 Markdown 暂存文件纳入同步**。原文件不同则保留两方，不自行选择较新者、不覆盖、不传播冲突为记忆。需要人工处理版本修改/删除。
- 配置仅生成供审核的 JSON（现版本仅白名单 EverOS MCP 入口），不修改真实 Agent 配置，不自动运行同步来的 Skills 或插件。
- 对话快照必须由用户先授权并导出标准 SQLite；不自动扫描任何客户端历史/账号目录，不合并侧栏。快照正文始终属于私密数据。
- 正则扫描只是最后一道防线，并不能识别所有个人信息或密钥。禁止把私人 hub、真实笔记、密钥、配置、历史快照发布到公共仓库。真实同步需配置私有 NAS 权限，并单独备份。
- 暂存写入采用本地独占文件创建（硬链接）。如 NAS 不支持原子硬链接发布，脚本会报错停下；不要改成无条件覆盖。异步 NAS 同步自身发生冲突时须人工审计，不承诺跨网络绝对零冲突。
- 仅回环控制台，限制 Host/Origin、无写 API；同一电脑上其他进程仍可能访问，不应转发到公网。
- EverOS 本地存储不等同完全离线计算。若用远程 LLM/Embedding，记忆输入可能发送到你选择的供应商；仅在明确授权后自行配置。

## 实际部署

详见 [操作手册](docs/operation.md)。安全暂存与既有 Windows 脚本是独立模式，请以本 README、流程及操作手册为准，切勿混用两套入口。EverOS 1.8.0 CLI/配置参考其 [官方文档](https://github.com/EverMind-AI/EverOS/tree/v1.8.0/docs)，未在离线演示中连接实际服务或模型。

## 验收边界

本候选包验证的是本地文件与两个模拟主机的协议行为。实际 Windows PowerShell 计划任务、真实两台物理设备 NAS 同步、真实 EverOS 模型请求及各 Agent 原生会话导出尚须在授权的真实环境复测。**不能把合成测试通过解释为这些能力已经上线。**
