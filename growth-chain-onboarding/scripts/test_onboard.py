#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("onboard.py")


class OnboardingTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.home = self.root / "home"
        self.home.mkdir()
        for relative in (".workbuddy/skills", ".qoder-cn/skills", ".trae-cn/skills"):
            (self.home / relative).mkdir(parents=True)
        self.env = dict(os.environ, GROWTH_CHAIN_HOME=str(self.home))
        self.skill = self.root / "demo-skill"
        self.skill.mkdir()
        (self.skill / "SKILL.md").write_text(
            "---\nname: demo-skill\ndescription: Demo skill for onboarding tests.\n---\n\n# Demo\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def run_cli(self, *arguments: str, ok: bool = True) -> dict:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *arguments],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=self.env,
        )
        if ok:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_full_local_flow(self) -> None:
        self.assertEqual(self.run_cli("init")["status"], "new")
        business = self.run_cli("set-business", "--text", "我做带货视频和直播")
        self.assertIn("ecommerce-video", business["categories"])
        scan = self.run_cli("scan", "--project", str(self.root))
        self.assertEqual(len([item for item in scan["scan"] if item["detected"]]), 3)
        plan = self.run_cli("plan")["plan"]
        self.assertIn("video-subtitle-cn", plan["missing_skills"])
        approval = self.run_cli(
            "approve", "--source", "local", "--item", "demo-skill", "--path", str(self.skill)
        )["approval"]
        installed = self.run_cli("install", "--approval", approval["id"], "--target", "all")
        self.assertEqual(len(installed["installed"]["targets"]), 3)
        activated = self.run_cli("activate")
        self.assertEqual(activated["status"], "activated")
        local_manifest = json.loads((self.home / ".growth-chain/local-skills.json").read_text(encoding="utf-8"))
        self.assertIn("demo-skill", local_manifest["harnesses"][0]["skills"])
        verified = self.run_cli("verify")
        self.assertEqual(verified["status"], "verified")
        for relative in (".workbuddy/skills", ".qoder-cn/skills", ".trae-cn/skills"):
            self.assertTrue((self.home / relative / "demo-skill" / "SKILL.md").is_file())
        self.assertIn("S-RECALL", (self.home / ".qoder-cn/memory/MEMORY.md").read_text(encoding="utf-8"))

    def test_detects_additional_harness_and_creates_binding(self) -> None:
        (self.home / ".claude" / "skills").mkdir(parents=True)
        self.run_cli("init")
        self.run_cli("set-business", "--text", "软件开发")
        scan = self.run_cli("scan")
        self.assertIn("claude", [item["name"] for item in scan["scan"] if item["detected"]])
        self.run_cli("plan")
        approval = self.run_cli(
            "approve", "--source", "local", "--item", "demo-skill", "--path", str(self.skill)
        )["approval"]
        self.run_cli("install", "--approval", approval["id"], "--target", "all")
        activated = self.run_cli("activate")
        binding = self.home / ".growth-chain" / "harness-bindings" / "claude.md"
        self.assertIn(binding.as_posix(), activated["manual_bindings"])
        self.assertTrue((self.home / ".claude/skills/demo-skill/SKILL.md").is_file())
        self.assertEqual(self.run_cli("verify")["status"], "verified")

    def test_rejects_skill_without_description(self) -> None:
        bad = self.root / "bad-skill"
        bad.mkdir()
        (bad / "SKILL.md").write_text("---\nname: bad-skill\n---\n\n# Bad\n", encoding="utf-8")
        self.run_cli("init")
        self.run_cli("set-business", "--text", "软件开发")
        self.run_cli("scan")
        self.run_cli("plan")
        approval = self.run_cli(
            "approve", "--source", "local", "--item", "bad-skill", "--path", str(bad)
        )["approval"]
        result = self.run_cli("install", "--approval", approval["id"], "--target", "qoder", ok=False)
        self.assertIn("missing description", result["error"])

    def test_rejects_unapproved_github_shape(self) -> None:
        self.run_cli("init")
        self.run_cli("set-business", "--text", "软件开发")
        self.run_cli("scan")
        self.run_cli("plan")
        result = self.run_cli(
            "approve",
            "--source",
            "github",
            "--item",
            "demo-skill",
            "--url",
            "https://github.com/owner/repo?token=secret",
            ok=False,
        )
        self.assertIn("query", result["error"])


if __name__ == "__main__":
    unittest.main()
