# 新手引导状态机与安全策略

## 状态机

```text
new -> awaiting_business -> business_set -> scanned -> planned
    -> awaiting_install -> installed -> activated -> verified
```

- `init` 只创建或恢复状态，不覆盖已有任务。
- `set-business` 保存用户原话与初步分类；跨领域时由 Agent 请求用户确认主方向。
- `scan` 只读本机常见 Harness 目录与 MCP 配置。
- `plan` 只生成建议，不联网。
- `approve` 是下载闸门；没有批准记录不得安装。
- `install` 只处理 GitHub 与本地文件夹，不执行第三方代码。
- `activate` 追加成长链记忆并生成本地技能清单。
- `verify` 只证明结构与文件落盘；静默触发仍需新会话行为验收。

## 业务分类

| 分类 | 典型业务 | 优先能力 |
|---|---|---|
| `software` | 软件开发、API、Agent、自动化 | 代码审查、技能卫生、Harness 架构、MCP |
| `ecommerce-video` | 带货、直播、短视频、口播 | 字幕、物料、设计编排、风格参考 |
| `design` | 品牌、UI、海报、演示 | 设计总包、品牌、设计系统、前端、物料 |
| `office` | 文档、表格、汇报 | 演示、Word、Excel |
| `marketing` | 文案、社媒、广告投放 | 品牌、海报、演示、技能发现 |
| `research` | 调研、分析、知识库 | 技能发现、Harness 架构 |
| `general` | 未分类 | 技能发现 |

分类由透明关键词评分产生，仅用于缩小盘点范围，不替代用户确认。

## Harness 目录

| Harness | 技能目录 | MCP 常见配置 |
|---|---|---|
| WorkBuddy | `~/.workbuddy/skills` | `~/.workbuddy/mcp.json`、项目 `.mcp.json` |
| TRAE | `~/.trae-cn/skills` | `~/.trae-cn/mcp.json`、项目 `.trae/mcp.json` |
| Qoder | `~/.qoder-cn/skills` | `~/.qoder-cn/settings.json`、`~/.qoder-cn/mcp.json`、项目 `.qoder/mcp.json` |
| Claude | `~/.claude/skills` | `~/.claude.json`、`~/.claude/mcp.json` |
| CodeBuddy | `~/.codebuddy/skills` | `~/.codebuddy/mcp.json` |
| Cursor | `~/.cursor/skills` | `~/.cursor/mcp.json` |
| Windsurf | `~/.windsurf/skills` | `~/.windsurf/mcp.json` |

可用环境变量覆盖：`WB_SKILLS_TARGET`、`TRAE_SKILLS_TARGET`、`QODER_SKILLS_TARGET`。其他 Harness 使用 `scan --extra-skills-root <目录> --extra-mcp-config <配置文件>`。测试或隔离环境可用 `GROWTH_CHAIN_HOME` 覆盖用户主目录。

非标准 Harness 无法可靠自动定位启动记忆入口时，`activate` 会生成 `~/.growth-chain/harness-bindings/<name>.md`，由 Agent 引导用户将该文件加入对应 Harness 的启动规则；不得声称已完成该 Harness 的自动接入。

## 来源确认

- `github`：只接受纯 `https://github.com/<owner>/<repo>`；归档经 `gh-proxy.org` 下载。
- `local`：只接受用户明确批准的本地目录。
- `skills-sh`：记录来源后使用开放生态安装器或 `find-skills` 流程。
- `marketplace`：记录来源后使用宿主内置市场；不绕过市场审核。

批准记录包含来源、技能名、地址、时间与安装目标；审计日志不记录密钥或环境变量值。

## 限制

- 自动安装不覆盖已存在的同名技能，避免破坏用户现有配置。
- MCP 缺口是“未在常见配置中发现”，不等于宿主没有内置能力。
- 安装第三方技能后，应先运行 `skill-lint` 或人工检查，再启用静默触发。
- 结构验收通过后，必须在新会话中用自然语言复测；未命中按 S-MISS 闭环。
