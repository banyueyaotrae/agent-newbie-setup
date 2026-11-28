#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

STATE_VERSION = 1
MAX_DOWNLOAD_BYTES = 100 * 1024 * 1024
MAX_EXTRACT_BYTES = 250 * 1024 * 1024
MEMORY_MARKER = "<!-- growth-chain:auto -->"
GROWTH_CHAIN_BLOCK = """
## 共享能力与成长链（自动接入）
- 新任务先执行 S-RECALL：读取 `~/.growth-chain/contracts/growth-chain.md` 与本地待办；命中则报历史坑，未命中报“无相关教训”。
- 技能未命中走 S-MISS；用户纠偏走 S-CORRECT；每轮结束做 S-AUDIT。
- 本地引导状态：`~/.growth-chain/onboarding.json`。追加记忆时不得覆盖用户既有内容。
""".strip()
CONTRACT_TEXT = """# 成长链本地契约

- S-RECALL：新任务先按语义召回本地待办与同域记忆；无命中明确说明。
- S-MISS：技能未命中时逐字记录用户原话，只补对应技能 description，新会话验收前保持未闭合。
- S-CORRECT：用户纠偏先记日志，再判断是否回写长期规则。
- S-NEW：用户明确要求长期记住的规则按作用域写入。
- S-AUDIT：每轮结束检查未闭合项、记忆预算、规则一致性与陈旧条目。
- 下载闸门：GitHub、开源平台与市场安装必须先获得明确来源确认。
"""

CATEGORY_KEYWORDS = {
    "software": ["软件", "开发", "编程", "代码", "api", "agent", "自动化", "测试", "审查", "系统"],
    "ecommerce-video": ["电商", "带货", "直播", "短视频", "视频", "产品", "剪辑", "字幕", "口播", "素材"],
    "design": ["设计", "品牌", "ui", "ux", "海报", "配色", "字体", "幻灯片", "ppt", "视觉"],
    "office": ["办公", "文档", "表格", "excel", "word", "汇报", "演示", "方案"],
    "marketing": ["营销", "推广", "文案", "社媒", "朋友圈", "广告", "内容", "投放"],
    "research": ["研究", "调研", "分析", "知识库", "资料", "竞品", "行业"],
}
CATEGORY_SKILLS = {
    "software": ["xaction-code-review", "skill-lint", "agent-harness-architect", "mcp-conform", "skill-mcp"],
    "ecommerce-video": ["video-subtitle-cn", "banner-design", "design", "ui-ux-pro-max"],
    "design": ["design", "brand", "design-system", "ui-styling", "banner-design", "slides", "ui-ux-pro-max"],
    "office": ["slides", "office-docx", "office-excel"],
    "marketing": ["brand", "banner-design", "slides", "find-skills"],
    "research": ["find-skills", "agent-harness-architect"],
    "general": ["find-skills"],
}
CATEGORY_MCP = {
    "software": ["skill-mcp"],
    "office": ["office", "office-docx", "office-excel"],
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def growth_home() -> Path:
    return Path(os.environ.get("GROWTH_CHAIN_HOME", str(Path.home()))).expanduser().resolve()


def default_state_path() -> Path:
    return growth_home() / ".growth-chain" / "onboarding.json"


def load_state(path: Path) -> dict:
    if not path.is_file():
        raise ValueError(f"state not found: {path}; run init first")
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = now()
    staging = path.with_suffix(path.suffix + ".tmp")
    staging.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(staging, path)


def audit(event: str, **details) -> None:
    path = growth_home() / ".growth-chain" / "audit.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"at": now(), "event": event, **details}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def emit(data: dict) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def classify_business(text: str) -> list[str]:
    lowered = text.lower()
    scored = []
    for category, words in CATEGORY_KEYWORDS.items():
        score = sum(1 for word in words if word in lowered)
        if score:
            scored.append((score, category))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [category for _, category in scored] or ["general"]


def server_names(data: object) -> list[str]:
    if not isinstance(data, dict):
        return []
    servers = data.get("mcpServers")
    if isinstance(servers, dict):
        return sorted(str(name) for name in servers)
    if isinstance(servers, list):
        return sorted(str(item.get("name")) for item in servers if isinstance(item, dict) and item.get("name"))
    mcp = data.get("mcp")
    if isinstance(mcp, dict):
        return server_names(mcp)
    return []


def inspect_mcp(path: Path) -> dict:
    if not path.is_file():
        return {"path": path.as_posix(), "exists": False, "servers": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {"path": path.as_posix(), "exists": True, "servers": server_names(data)}
    except (OSError, json.JSONDecodeError):
        return {"path": path.as_posix(), "exists": True, "servers": [], "parse_error": True}


def detect_harnesses(
    project: Path | None = None,
    extra_skills_roots: list[str] | None = None,
    extra_mcp_configs: list[str] | None = None,
) -> list[dict]:
    home = growth_home()
    definitions = {
        "workbuddy": {
            "root": Path(os.environ.get("WB_SKILLS_TARGET", str(home / ".workbuddy" / "skills"))),
            "app_root": home / ".workbuddy",
            "mcp": [home / ".workbuddy" / "mcp.json"],
            "custom": False,
            "installable": True,
        },
        "qoder": {
            "root": Path(os.environ.get("QODER_SKILLS_TARGET", str(home / ".qoder-cn" / "skills"))),
            "app_root": home / ".qoder-cn",
            "mcp": [home / ".qoder-cn" / "settings.json", home / ".qoder-cn" / "mcp.json"],
            "custom": False,
            "installable": True,
        },
        "trae": {
            "root": Path(os.environ.get("TRAE_SKILLS_TARGET", str(home / ".trae-cn" / "skills"))),
            "app_root": home / ".trae-cn",
            "mcp": [home / ".trae-cn" / "mcp.json"],
            "custom": False,
            "installable": True,
        },
    }
    conventional = {
        "claude": (home / ".claude" / "skills", home / ".claude", [home / ".claude.json", home / ".claude" / "mcp.json"]),
        "codebuddy": (home / ".codebuddy" / "skills", home / ".codebuddy", [home / ".codebuddy" / "mcp.json"]),
        "cursor": (home / ".cursor" / "skills", home / ".cursor", [home / ".cursor" / "mcp.json"]),
        "windsurf": (home / ".windsurf" / "skills", home / ".windsurf", [home / ".windsurf" / "mcp.json"]),
    }
    for name, (root, app_root, mcp) in conventional.items():
        if app_root.exists() or root.exists() or any(path.exists() for path in mcp):
            definitions[name] = {"root": root, "app_root": app_root, "mcp": mcp, "custom": True, "installable": True}
    if project:
        for name in (".trae", ".qoder"):
            definitions["trae" if name == ".trae" else "qoder"]["mcp"].append(project / name / "mcp.json")
        definitions["workbuddy"]["mcp"].append(project / ".mcp.json")
    extra_mcp = [Path(item).expanduser().resolve() for item in (extra_mcp_configs or [])]
    for index, value in enumerate(extra_skills_roots or [], start=1):
        root = Path(value).expanduser().resolve()
        name = root.parent.name if root.name == "skills" else root.name
        name = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-") or f"custom-{index}"
        if name in definitions:
            name = f"{name}-{index}"
        definitions[name] = {"root": root, "app_root": root.parent, "mcp": extra_mcp, "custom": True, "installable": True}
    if extra_mcp and not extra_skills_roots:
        definitions["custom-mcp"] = {
            "root": None,
            "app_root": home / ".growth-chain",
            "mcp": extra_mcp,
            "custom": True,
            "installable": False,
        }
    result = []
    for name, info in definitions.items():
        root = info["root"].expanduser().resolve() if info["root"] else None
        skills = sorted(
            item.name for item in root.iterdir() if item.is_dir() and (item / "SKILL.md").is_file()
        ) if root and root.is_dir() else []
        mcp = [inspect_mcp(path) for path in info["mcp"]]
        result.append(
            {
                "name": name,
                "detected": info["app_root"].exists() or bool(root and root.exists()) or any(item["exists"] for item in mcp),
                "app_root": info["app_root"].as_posix(),
                "skills_root": root.as_posix() if root else "",
                "skills_root_exists": bool(root and root.is_dir()),
                "skills": skills,
                "mcp": mcp,
                "custom": info["custom"],
                "installable": info["installable"],
            }
        )
    return result


def build_plan(state: dict) -> dict:
    categories = state.get("categories") or ["general"]
    installed = sorted({skill for harness in state["scan"] for skill in harness["skills"]})
    mcp_names = sorted({server for harness in state["scan"] for config in harness["mcp"] for server in config["servers"]})
    recommended = sorted({skill for category in categories for skill in CATEGORY_SKILLS.get(category, CATEGORY_SKILLS["general"])})
    recommended_mcp = sorted({server for category in categories for server in CATEGORY_MCP.get(category, [])})
    return {
        "categories": categories,
        "detected_harnesses": [item["name"] for item in state["scan"] if item["detected"]],
        "installed_skills": installed,
        "recommended_skills": recommended,
        "missing_skills": sorted(set(recommended) - set(installed)),
        "detected_mcp": mcp_names,
        "recommended_mcp": recommended_mcp,
        "missing_mcp": sorted(set(recommended_mcp) - set(mcp_names)),
        "download_policy": "explicit_confirmation_required",
        "notes": [
            "MCP 缺口只表示未在常见配置中发现同名服务，不代表宿主没有内置能力。",
            "市场技能优先使用宿主内置安装器；自动安装脚本只处理 GitHub 与本地来源。",
        ],
    }


def frontmatter_value(skill_file: Path, key: str) -> str:
    lines = skill_file.read_text(encoding="utf-8-sig").splitlines()
    if not lines or lines[0].strip() != "---":
        return ""
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.startswith(f"{key}:"):
            return line.split(":", 1)[1].strip().strip('"').strip("'")
    return ""


def frontmatter_name(skill_file: Path) -> str:
    return frontmatter_value(skill_file, "name")


def validate_skill(root: Path, expected: str) -> None:
    skill_file = root / "SKILL.md"
    if not skill_file.is_file():
        raise ValueError(f"SKILL.md not found: {root}")
    actual = frontmatter_name(skill_file)
    if actual != expected:
        raise ValueError(f"skill name mismatch: expected {expected}, got {actual or 'missing'}")
    description = frontmatter_value(skill_file, "description")
    if not description:
        raise ValueError(f"missing description: {skill_file}")
    if len(description) > 1024:
        raise ValueError(f"description exceeds 1024 characters: {skill_file}")
    text = skill_file.read_text(encoding="utf-8-sig")
    if "TODO:" in text:
        raise ValueError(f"unresolved TODO in {skill_file}")
    if len(text.splitlines()) > 500:
        raise ValueError(f"SKILL.md exceeds 500 lines: {skill_file}")


def parse_github_repo(value: str) -> tuple[str, str]:
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.hostname != "github.com" or parsed.username or parsed.password:
        raise ValueError("GitHub source must be a clean https://github.com/<owner>/<repo> URL")
    if parsed.query or parsed.fragment:
        raise ValueError("GitHub source URL must not contain query or fragment")
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) != 2 or not all(re.fullmatch(r"[A-Za-z0-9_.-]+", part) for part in parts):
        raise ValueError("GitHub source must point to a repository root")
    return parts[0], parts[1]


def github_archive_candidates(owner: str, repo: str, branch: str | None) -> list[str]:
    branches = [branch] if branch else ["main", "master"]
    return [f"https://gh-proxy.org/https://github.com/{owner}/{repo}/archive/refs/heads/{name}.zip" for name in branches]


def download_github(repo_url: str, destination: Path, branch: str | None = None) -> None:
    owner, repo = parse_github_repo(repo_url)
    errors = []
    for url in github_archive_candidates(owner, repo, branch):
        try:
            request = Request(url, headers={"User-Agent": "growth-chain-onboarding/1.0"})
            with urlopen(request, timeout=60) as response:
                size = 0
                chunks = []
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > MAX_DOWNLOAD_BYTES:
                        raise ValueError("download exceeds 100MB limit")
                    chunks.append(chunk)
            archive = destination / "source.zip"
            archive.write_bytes(b"".join(chunks))
            safe_extract(archive, destination / "source")
            return
        except (HTTPError, URLError, OSError, ValueError, zipfile.BadZipFile) as exc:
            errors.append(str(exc))
    raise ValueError("GitHub download failed: " + "; ".join(errors))


def safe_extract(archive: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as handle:
        infos = handle.infolist()
        if len({item.filename for item in infos}) != len(infos):
            raise ValueError("duplicate path in archive")
        total = sum(item.file_size for item in infos)
        if total > MAX_EXTRACT_BYTES:
            raise ValueError("archive exceeds 250MB extracted limit")
        for item in infos:
            name = item.filename.replace("\\", "/")
            pure = PurePosixPath(name)
            if pure.is_absolute() or ".." in pure.parts:
                raise ValueError("unsafe path in archive")
            mode = item.external_attr >> 16
            if mode and (mode & 0o170000) == 0o120000:
                raise ValueError("symlink in archive is not allowed")
        handle.extractall(destination)


def find_skill_root(source: Path, expected: str) -> Path:
    if (source / "SKILL.md").is_file():
        validate_skill(source, expected)
        return source
    candidates = []
    for skill_file in source.rglob("SKILL.md"):
        if len(candidates) >= 1000:
            raise ValueError("too many SKILL.md files; approve a more specific source")
        try:
            if frontmatter_name(skill_file) == expected or skill_file.parent.name == expected:
                candidates.append(skill_file.parent)
        except OSError:
            continue
    unique = list(dict.fromkeys(candidates))
    if len(unique) != 1:
        raise ValueError(f"expected one skill named {expected}, found {len(unique)}")
    validate_skill(unique[0], expected)
    return unique[0]


def copy_skill(source: Path, target: Path) -> None:
    if target.exists():
        raise ValueError(f"target already exists: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", ".git", ".venv", "node_modules"))


def memory_targets(harnesses: list[dict]) -> list[Path]:
    home = growth_home()
    targets = []
    detected = {item["name"] for item in harnesses if item["detected"]}
    if "qoder" in detected:
        targets.append(home / ".qoder-cn" / "memory" / "MEMORY.md")
    if "trae" in detected:
        targets.append(home / ".trae-cn" / "memory" / "user_profile.md")
    if "workbuddy" in detected:
        existing = sorted((home / ".workbuddy").glob("user-*/MEMORY.md"))
        targets.extend(existing or [home / ".workbuddy" / "memory" / "GROWTH_CHAIN.md"])
    return targets


def binding_targets(harnesses: list[dict]) -> list[Path]:
    root = growth_home() / ".growth-chain" / "harness-bindings"
    return [root / f"{item['name']}.md" for item in harnesses if item["detected"] and item.get("custom") and item.get("installable")]


def append_memory_block(path: Path) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if MEMORY_MARKER in existing:
        return False
    with path.open("a", encoding="utf-8") as handle:
        if existing and not existing.endswith("\n"):
            handle.write("\n")
        handle.write(f"\n{MEMORY_MARKER}\n{GROWTH_CHAIN_BLOCK}\n")
    return True


def command_init(args) -> int:
    path = Path(args.state).expanduser().resolve() if args.state else default_state_path()
    if path.exists():
        state = load_state(path)
        emit({"status": state["status"], "state_file": path.as_posix(), "resumed": True})
        return 0
    state = {
        "version": STATE_VERSION,
        "status": "new",
        "created_at": now(),
        "updated_at": now(),
        "business": None,
        "categories": [],
        "scan": None,
        "plan": None,
        "approvals": [],
        "installed": [],
        "verified_at": None,
    }
    save_state(path, state)
    audit("init", state_file=path.as_posix())
    emit({"status": state["status"], "state_file": path.as_posix(), "next": "ask_business"})
    return 0


def command_status(args) -> int:
    path = Path(args.state).expanduser().resolve() if args.state else default_state_path()
    emit(load_state(path))
    return 0


def command_set_business(args) -> int:
    path = Path(args.state).expanduser().resolve() if args.state else default_state_path()
    state = load_state(path)
    state["business"] = args.text
    state["categories"] = classify_business(args.text)
    state["status"] = "business_set"
    save_state(path, state)
    audit("set_business", categories=state["categories"])
    emit({"status": state["status"], "categories": state["categories"], "next": "scan"})
    return 0


def command_scan(args) -> int:
    path = Path(args.state).expanduser().resolve() if args.state else default_state_path()
    state = load_state(path)
    project = Path(args.project).expanduser().resolve() if args.project else None
    state["extra_skills_roots"] = list(args.extra_skills_root or [])
    state["extra_mcp_configs"] = list(args.extra_mcp_config or [])
    state["scan"] = detect_harnesses(project, state["extra_skills_roots"], state["extra_mcp_configs"])
    state["status"] = "scanned"
    save_state(path, state)
    audit("scan", harnesses=[item["name"] for item in state["scan"] if item["detected"]])
    emit({"status": state["status"], "scan": state["scan"], "next": "plan"})
    return 0


def command_plan(args) -> int:
    path = Path(args.state).expanduser().resolve() if args.state else default_state_path()
    state = load_state(path)
    if not state.get("scan"):
        raise ValueError("scan required before plan")
    state["plan"] = build_plan(state)
    state["status"] = "planned"
    save_state(path, state)
    audit("plan", missing_skills=state["plan"]["missing_skills"], missing_mcp=state["plan"]["missing_mcp"])
    emit({"status": state["status"], "plan": state["plan"], "next": "confirm_sources"})
    return 0


def command_approve(args) -> int:
    path = Path(args.state).expanduser().resolve() if args.state else default_state_path()
    state = load_state(path)
    if not state.get("plan"):
        raise ValueError("plan required before approval")
    if not re.fullmatch(r"[a-z0-9-]+", args.item):
        raise ValueError("item must be a hyphen-case skill name")
    approval = {
        "id": f"appr-{uuid.uuid4().hex[:10]}",
        "source": args.source,
        "item": args.item,
        "url": args.url,
        "local_path": str(Path(args.path).expanduser().resolve()) if args.path else None,
        "branch": args.branch,
        "note": args.note,
        "approved_at": now(),
        "status": "approved",
    }
    if args.source == "github":
        parse_github_repo(args.url or "")
    elif args.source == "local":
        if not args.path or not Path(args.path).expanduser().is_dir():
            raise ValueError("local source requires an existing directory")
    elif args.source in {"skills-sh", "marketplace"}:
        if not args.url:
            raise ValueError("source URL is required for audit")
    state["approvals"].append(approval)
    state["status"] = "awaiting_install"
    save_state(path, state)
    audit("approve", approval_id=approval["id"], source=args.source, item=args.item)
    emit({"status": state["status"], "approval": approval})
    return 0


def command_install(args) -> int:
    path = Path(args.state).expanduser().resolve() if args.state else default_state_path()
    state = load_state(path)
    approval = next((item for item in state["approvals"] if item["id"] == args.approval), None)
    if not approval:
        raise ValueError(f"approval not found: {args.approval}")
    if approval["status"] == "installed":
        emit({"status": "already_installed", "approval": approval})
        return 0
    if approval["source"] not in {"github", "local"}:
        raise ValueError("this source requires the host-native installer; no automatic installation performed")
    harnesses = [item for item in state["scan"] if item["detected"] and item.get("installable", True)]
    if args.target != "all":
        harnesses = [item for item in harnesses if item["name"] == args.target]
        if not harnesses:
            raise ValueError(f"installable target not detected: {args.target}")
    if not harnesses:
        raise ValueError("no target Harness detected")
    with tempfile.TemporaryDirectory(prefix="growth-chain-install-") as temporary:
        temp = Path(temporary)
        if approval["source"] == "github":
            download_github(approval["url"], temp, approval.get("branch"))
            source = find_skill_root(temp / "source", approval["item"])
        else:
            source = find_skill_root(Path(approval["local_path"]), approval["item"])
        installed_targets = []
        planned_targets = [(Path(harness["skills_root"]) / approval["item"], harness["name"]) for harness in harnesses]
        for target, _ in planned_targets:
            if target.exists():
                raise ValueError(f"target already exists: {target}")
        for target, _ in planned_targets:
            copy_skill(source, target)
            installed_targets.append(target.as_posix())
    approval["status"] = "installed"
    approval["installed_targets"] = installed_targets
    state["installed"].append({"item": approval["item"], "approval_id": approval["id"], "targets": installed_targets})
    state["status"] = "installed"
    save_state(path, state)
    audit("install", approval_id=approval["id"], item=approval["item"], targets=installed_targets)
    emit({"status": state["status"], "installed": state["installed"][-1], "next": "activate"})
    return 0


def command_activate(args) -> int:
    path = Path(args.state).expanduser().resolve() if args.state else default_state_path()
    state = load_state(path)
    project = Path(args.project).expanduser().resolve() if args.project else None
    harnesses = detect_harnesses(project, state.get("extra_skills_roots"), state.get("extra_mcp_configs"))
    state["scan"] = harnesses
    contract_path = growth_home() / ".growth-chain" / "contracts" / "growth-chain.md"
    contract_path.parent.mkdir(parents=True, exist_ok=True)
    if not contract_path.exists():
        contract_path.write_text(CONTRACT_TEXT, encoding="utf-8")
    changed = []
    for target in memory_targets(harnesses) + binding_targets(harnesses):
        if append_memory_block(target):
            changed.append(target.as_posix())
    local_manifest = growth_home() / ".growth-chain" / "local-skills.json"
    local_manifest.write_text(
        json.dumps(
            {
                "generated_at": now(),
                "harnesses": harnesses,
                "installed": state["installed"],
                "manual_bindings": [path.as_posix() for path in binding_targets(harnesses)],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    state["status"] = "activated"
    state["activated_at"] = now()
    save_state(path, state)
    audit("activate", memory_files=changed, local_manifest=local_manifest.as_posix())
    emit({"status": state["status"], "memory_files_changed": changed, "manual_bindings": [path.as_posix() for path in binding_targets(harnesses)], "local_manifest": local_manifest.as_posix(), "next": "verify"})
    return 0


def command_verify(args) -> int:
    path = Path(args.state).expanduser().resolve() if args.state else default_state_path()
    state = load_state(path)
    errors = []
    if state["status"] not in {"activated", "verified"}:
        errors.append("activate required before verify")
    for target in memory_targets(state.get("scan") or []) + binding_targets(state.get("scan") or []):
        if not target.is_file() or MEMORY_MARKER not in target.read_text(encoding="utf-8"):
            errors.append(f"memory block missing: {target}")
    for installed in state["installed"]:
        for target in installed["targets"]:
            if not (Path(target) / "SKILL.md").is_file():
                errors.append(f"installed skill missing: {target}")
    manifest = growth_home() / ".growth-chain" / "local-skills.json"
    if not manifest.is_file():
        errors.append("local skills manifest missing")
    if errors:
        emit({"status": "failed", "errors": errors})
        return 1
    state["status"] = "verified"
    state["verified_at"] = now()
    save_state(path, state)
    audit("verify", status="passed")
    emit({"status": state["status"], "runtime_acceptance": "pending_new_session"})
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Growth-chain onboarding state machine")
    parser.add_argument("--state", help="override state file")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("init")
    subparsers.add_parser("status")
    business = subparsers.add_parser("set-business")
    business.add_argument("--text", required=True)
    scan = subparsers.add_parser("scan")
    scan.add_argument("--project")
    scan.add_argument("--extra-skills-root", action="append", default=[])
    scan.add_argument("--extra-mcp-config", action="append", default=[])
    subparsers.add_parser("plan")
    approve = subparsers.add_parser("approve")
    approve.add_argument("--source", required=True, choices=["github", "local", "skills-sh", "marketplace"])
    approve.add_argument("--item", required=True)
    approve.add_argument("--url")
    approve.add_argument("--path")
    approve.add_argument("--branch")
    approve.add_argument("--note")
    install = subparsers.add_parser("install")
    install.add_argument("--approval", required=True)
    install.add_argument("--target", default="all")
    activate = subparsers.add_parser("activate")
    activate.add_argument("--project")
    subparsers.add_parser("verify")
    return parser


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args()
    handlers = {
        "init": command_init,
        "status": command_status,
        "set-business": command_set_business,
        "scan": command_scan,
        "plan": command_plan,
        "approve": command_approve,
        "install": command_install,
        "activate": command_activate,
        "verify": command_verify,
    }
    try:
        return handlers[args.command](args)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        emit({"status": "failed", "error": str(exc)})
        return 1


if __name__ == "__main__":
    sys.exit(main())
