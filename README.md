# 新手 Agent 配环境 · Agent Newbie Setup

**版本：1.0.0**  
**一句话介绍：** 告诉 Agent 你做什么业务，它会先盘点本机环境，再按需补齐技能与 MCP，并在你确认后接入自动触发和成长链。

适合第一次使用 Agent、刚换电脑，或不知道“下一步该装什么”的用户。当前重点适配 WorkBuddy、TRAE、Qoder，并可识别 Claude、CodeBuddy、Cursor、Windsurf 的常见目录。

## 你能得到什么

- **先问业务，不盲目安装**：先了解你的主要业务和目标产出，再给出环境建议。
- **盘点现有能力**：检查本机 Harness、技能和 MCP 配置，区分“已有”“缺失”“需人工确认”。
- **下载前逐项确认**：任何外部技能都先说明来源与安装目标，获得确认后才继续。
- **接入长期记忆**：安装完成后追加成长链规则，让新对话能够接续既有进度。
- **保留安全边界**：不擅自执行第三方代码，不读取或回显密钥，不覆盖同名技能。

## 新手怎么用

安装技能后，直接说一句话即可：

> 我刚换电脑，帮我配一下。

也可以说：

> 我是新手，不知道要装哪些技能。

> 我是做带货视频的，帮我把 Agent 配好。

> 帮我看看现在的环境和缺件。

不需要记住技能名，也不需要先学 MCP 或技能目录结构。

## 安装方式

### WorkBuddy

在技能页面选择本地导入，上传：

`growth-chain-onboarding-v1.zip`

导入后启用技能，并新开一个对话验收。公开市场提交需由开发者在 WorkBuddy 开放平台完成实名认证、上传 ZIP、提交审核并发布；本地导入成功不等于已通过市场审核。

### TRAE

在技能设置中选择本地导入，上传 ZIP 或 `growth-chain-onboarding/SKILL.md`，启用后新开对话验收。TRAE 官方当前公开文档明确支持本地导入；是否存在公开市场提交入口，以你账号内的实际页面为准。

### Qoder / 其他支持 Agent Skills 的 Harness

将 `growth-chain-onboarding` 文件夹放入宿主的自定义技能目录，刷新或重启技能列表后启用。不同 Harness 的目录和启动规则可能不同，非标准目录会生成人工绑定文件，不会冒充自动接入。

## 工作流程

```text
建立任务 → 询问业务 → 扫描环境 → 生成缺口计划
→ 确认来源 → 安装已批准项 → 接入静默触发与成长链 → 新会话验收
```

扫描和计划阶段不联网。GitHub 下载只接受干净的仓库地址，并使用 `gh-proxy.org`；技能市场安装优先走宿主内置安装器。

## 安全说明

- 未获得明确确认，不下载、不安装、不修改 Harness 配置。
- 不执行下载包中的初始化脚本。
- 不接受包含账号密码、查询参数或非 `github.com` 地址的自动下载请求。
- 任何密钥只通过环境变量或独立秘密存储传递，不写入状态文件和日志。
- 安装后建议先做技能卫生检查，再启用静默触发。

## 验证状态

- 技能脚本自测：4/4 通过。
- 技能干净度扫描：100/100。
- 17 技能统一清单同步、元数据与依赖校验通过。
- 自然语言结构回归：18/18 通过。
- 隔离市场包流程：`new → business_set → scanned → planned` 通过。

**注意：** 结构测试通过不代表模型已在所有 Harness 中实跑命中。安装或修改技能后，需在 WorkBuddy、TRAE、Qoder 新会话中分别用自然语言复测；未命中时按 S-MISS 记录并修正。

## 文件结构

```text
growth-chain-onboarding-v1.0.0/
├── README.md
├── RELEASE_NOTES.md
├── SUBMISSION_CHECKLIST.md
├── SHA256SUMS.txt
├── growth-chain-onboarding-v1.zip
└── growth-chain-onboarding/
    ├── SKILL.md
    ├── scripts/
    │   ├── onboard.py
    │   └── test_onboard.py
    └── references/
        └── workflow.md
```

## 作者与反馈

- 技能标识：`growth-chain-onboarding`
- 展示名称：新手 Agent 配环境 / Agent Newbie Setup
- 版本：1.0.0
- 作者字段：AIWorkspace

提交公开市场前，请确认作者展示名、开发者主体和联系方式与你准备使用的发布账号一致。
