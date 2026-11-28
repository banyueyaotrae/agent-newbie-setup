---
name: growth-chain-onboarding
display_name: 新手 Agent 配环境
display_name_en: Agent Newbie Setup
version: 1.0.0
author: AIWorkspace
category: 办公效率
tags: [新手引导, 技能配置, MCP, 成长链, 换机迁移]
examples_zh:
  - "我刚换电脑，帮我配一下。"
  - "我是新手，不知道要装哪些技能。"
  - "我是做带货视频的，帮我把 Agent 配好。"
examples_en:
  - "I just moved to a new computer. Help me set it up."
  - "I'm new to agents and don't know which skills to install."
  - "I create product videos. Set up my agent for this business."
description: 新手配环境助手——当你第一次用 Agent、刚换电脑、不知道缺哪些技能，或想快速把 WorkBuddy、TRAE、Qoder 配成会自动调用技能的工作台时命中。自然表达如「我刚换电脑，帮我配一下」「我是新手，不知道要装哪些技能」「帮我按业务把环境搭好」。先问主营业务，再检查本机已有技能和 MCP，列出缺什么；下载任何外部技能前都会先确认，装好后接入静默触发和成长链。只做新手引导与经确认的安装，不代替 find-skills 搜索技能，不代替 skill-mcp 管理技能，不擅自下载或执行第三方代码。
description_zh: 新手配环境助手——当你第一次用 Agent、刚换电脑、不知道缺哪些技能，或想快速把 WorkBuddy、TRAE、Qoder 配成会自动调用技能的工作台时命中。自然表达如「我刚换电脑，帮我配一下」「我是新手，不知道要装哪些技能」「帮我按业务把环境搭好」。先问主营业务，再检查本机已有技能和 MCP，列出缺什么；下载任何外部技能前都会先确认，装好后接入静默触发和成长链。只做新手引导与经确认的安装，不代替 find-skills 搜索技能，不代替 skill-mcp 管理技能，不擅自下载或执行第三方代码。
description_en: Newbie environment setup assistant—use when someone is trying Agent for the first time, just moved to a new computer, does not know which skills are missing, or wants WorkBuddy, TRAE, and Qoder configured as a workspace that invokes skills automatically. It asks about the user's business, inspects installed skills and MCP servers, explains gaps, asks before any external download, then connects silent triggering and the growth chain. It only guides onboarding and approved installs; it does not replace find-skills or skill-mcp and never downloads or executes third-party code without confirmation.
---

# 新手 Agent 配环境

## 你会得到什么

- 先弄清楚你做什么业务，再决定需要哪些能力。
- 检查电脑上已经装了什么，还缺什么。
- 下载任何外部技能前，都会先问你确认。
- 装好后把技能接入自动触发和成长链，下次开新对话也能继续使用。

## 新手只需说一句话

你可以直接说：

- “我刚换电脑，帮我配一下。”
- “我是新手，不知道要装哪些技能。”
- “我是做带货视频的，帮我把 Agent 配好。”
- “帮我看看现在的环境和缺件。”

## 执行流程

1. **建立任务**
   ```bash
   python scripts/onboard.py init
   ```
   已存在状态文件时只恢复进度，不覆盖用户数据。

2. **问业务**
   只问一个核心问题：`你主要做什么业务，平时最希望 Agent 帮你完成哪类产出？`
   给出少量例子帮助理解，不要一次追问多个字段。得到回答后运行：
   ```bash
   python scripts/onboard.py set-business --text "用户原话"
   ```
   分类只是初判；若用户回答跨多个领域，列出分类并请其确认主要方向。

3. **扫描环境**
   ```bash
   python scripts/onboard.py scan --project "<当前项目路径>"
   ```
   扫描 WorkBuddy、TRAE、Qoder，并自动识别 Claude、CodeBuddy、Cursor、Windsurf 的常见技能目录。其他 Harness 可追加：
   ```bash
   python scripts/onboard.py scan --project "<项目路径>" \
     --extra-skills-root "<技能目录>" --extra-mcp-config "<MCP 配置文件>"
   ```
   只记录服务器名称和命令类型，不读取、不回显环境变量或密钥。

4. **生成缺口计划**
   ```bash
   python scripts/onboard.py plan
   ```
   向用户展示：已检测 Harness、已有技能、缺失技能、MCP 能力缺口、建议安装来源。此步骤不联网。

5. **确认来源**
   逐项确认来源：`GitHub`、`skills.sh/其他开源平台`、`Harness 内置市场`、`本地文件夹`。明确告知将安装到哪些 Harness。
   ```bash
   python scripts/onboard.py approve --source github --item "<skill-name>" --url "https://github.com/<owner>/<repo>"
   ```
   本地来源使用 `--source local --path "<文件夹>"`。市场来源优先使用宿主内置安装器，本脚本不冒充市场安装器。

6. **安装已批准项**
   ```bash
   python scripts/onboard.py install --approval "<approval-id>" --target all
   ```
   仅 GitHub 与本地来源可自动安装；GitHub 归档经 `gh-proxy.org` 下载，绝不执行下载包中的脚本。其他来源返回明确的人工安装指引。

7. **接入静默触发与成长链**
   ```bash
   python scripts/onboard.py activate --project "<当前项目路径>"
   python scripts/onboard.py verify
   ```
   激活会重新扫描安装后的环境，向已检测 Harness 的记忆入口追加短块，不覆盖既有内容，并生成本地技能清单。非标准 Harness 会生成 `~/.growth-chain/harness-bindings/<name>.md`，需将其加入该 Harness 的启动规则。

8. **新会话验收**
   用不含技能名的自然语言复测，例如“我刚换电脑，帮我看看缺什么技能”。只有实际命中才记录行为验收；未命中走 S-MISS。

## 安全边界

- 未获得明确确认，不下载、不安装、不修改 Harness 配置。
- 不接受带用户名密码、查询参数或非 `github.com` 的自动下载地址。
- 不执行第三方技能的初始化脚本；安装后先检查 `SKILL.md` 与脚本卫生。
- 任何密钥只通过环境变量或独立秘密存储传递，不写入状态文件或审计日志。

## 资源

- 状态机、来源策略与目录说明：`references/workflow.md`
- 主脚本：`scripts/onboard.py`
- 自测：`scripts/test_onboard.py`
