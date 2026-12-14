import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("check_docs.py")
BASE_RULES = SCRIPT.resolve().parents[1] / "references" / "checks.json"


class RequiredHeadingTests(unittest.TestCase):
    def check_readme(self, text):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "checks.json"
            config.write_text(json.dumps({
                "stages": {"founding": ["README.md"]},
                "files": {"README.md": {"sections": ["# ", "## Required"]}},
            }), encoding="utf-8")
            (root / "README.md").write_text(text, encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(SCRIPT), "-root", str(root), "-config", str(config)],
                capture_output=True, encoding="utf-8",
            )

    def test_accepts_real_headings_after_a_fenced_example(self):
        result = self.check_readme("# Project\n\n```text\n## Other\n```\n\n   ##\tRequired ###\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_rejects_mentions_that_are_not_the_required_heading(self):
        for example in (
            "Example: `## Required`\n",
            "### Required\n",
            "## Required example\n",
            "    ## Required\n",
            "<!--\n## Required\n-->\n",
            "````markdown\n```\n## Required\n````\n",
            "~~~markdown\n## Required\n~~~\n",
        ):
            with self.subTest(example=example):
                result = self.check_readme("# Project\n\n" + example)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("missing section in README.md: ## Required", result.stdout)


class AlternativeTests(unittest.TestCase):
    """A missing default file should name the document that may already cover it."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"], "milestone": ["docs/plan.md"]},
            "files": {
                "README.md": {"sections": ["# "]},
                "docs/plan.md": {"sections": ["## Milestone"]},
            },
            "alternatives": {"docs/plan.md": ["ROADMAP.md"]},
        }))
        self.write("README.md", "# Project\n")

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config), *args],
            capture_output=True, encoding="utf-8",
        )

    def test_missing_default_points_at_an_existing_stand_in(self):
        self.write("ROADMAP.md", "# Roadmap\n")

        result = self.check_project("-stage", "milestone")

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  missing file: docs/plan.md", result.stdout)
        self.assertIn("note  docs/plan.md is missing; existing ROADMAP.md", result.stdout)
        self.assertIn("reuse it via -config", result.stdout)

    def test_no_hint_without_a_stand_in_or_when_the_default_exists(self):
        absent = self.check_project("-stage", "milestone")
        self.assertNotIn("note  docs/plan.md is missing", absent.stdout)

        self.write("ROADMAP.md", "# Roadmap\n")
        self.write("docs/plan.md", "## Milestone\n")
        present = self.check_project("-stage", "milestone")
        self.assertEqual(present.returncode, 0, present.stdout + present.stderr)
        self.assertNotIn("note  docs/plan.md is missing", present.stdout)

    def test_published_hint_only_mentions_published_alternatives(self):
        self.write("ROADMAP.md", "# Roadmap\n")
        self.write(".gitignore", "ROADMAP.md\n")

        ignored = self.check_project("-stage", "milestone", "--published")
        self.assertEqual(ignored.returncode, 1, ignored.stdout + ignored.stderr)
        self.assertIn("FAIL  missing file: docs/plan.md", ignored.stdout)
        self.assertNotIn("ROADMAP.md", ignored.stdout)

        self.write(".gitignore", "# Roadmap is published\n")
        visible = self.check_project("-stage", "milestone", "--published")
        self.assertEqual(visible.returncode, 1, visible.stdout + visible.stderr)
        self.assertIn("note  docs/plan.md is missing; existing ROADMAP.md", visible.stdout)

    def test_published_inventory_considers_a_local_only_default_absent(self):
        self.write(".gitignore", "docs/plan.md\n")
        self.write("ROADMAP.md", "# Roadmap\n")
        self.write("docs/plan.md", "## Milestone\n")

        result = self.check_project("-stage", "milestone", "--published", "--inventory")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"(?m)^  keep\s+ROADMAP\.md\s+plan\b")

    def test_inventory_keeps_the_stand_in_as_the_plan_home(self):
        self.write("ROADMAP.md", "# Roadmap\n")

        result = self.check_project("--inventory")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        rows = [line for line in result.stdout.splitlines() if re.match(r"^  keep\s+ROADMAP\.md\s+plan\b", line)]
        self.assertEqual(len(rows), 1, result.stdout)


class StockConfigTests(unittest.TestCase):
    def test_stock_config_is_used_in_place_with_its_own_extends(self):
        stock = SCRIPT.resolve().parents[1] / "references" / "checks-stock.json"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("# Project\n" + "line\n" * 60, encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs" / "goal.md").write_text("## 目标\n\n## 非目标\n\n## 成功标准\n", encoding="utf-8")
            (root / "AGENTS.md").write_text("## 命令\n\n## 禁止事项\n\n## 完成定义\n", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(SCRIPT), "-root", str(root), "-config", str(stock)],
                capture_output=True, encoding="utf-8",
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("checks-stock.json", result.stdout)
            self.assertNotIn("WARN  length", result.stdout)


class PublishedBoundaryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
        }))
        self.write("README.md", "# Project\n")

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config), *args],
            capture_output=True, encoding="utf-8",
        )

    def test_published_ignores_local_adrs_but_checks_visible_adrs(self):
        self.write(".gitignore", "*-local.md\n")
        self.write("docs/adr/001-visible.md", "# Visible\n")
        self.write("docs/adr/001-local.md", "# Local\n")

        local = self.check_project()
        self.assertEqual(local.returncode, 1, local.stdout + local.stderr)
        self.assertIn("duplicate adr number 1", local.stdout)
        published = self.check_project("--published")
        self.assertEqual(published.returncode, 0, published.stdout + published.stderr)
        self.assertIn("adr numbering contiguous: 1 file(s)", published.stdout)

        self.write("docs/adr/001-second-visible.md", "# Second visible\n")
        published = self.check_project("--published")
        self.assertEqual(published.returncode, 1, published.stdout + published.stderr)
        self.assertIn("duplicate adr number 1", published.stdout)
        self.assertNotIn("001-local.md", published.stdout)

    def test_root_relative_ignore_patterns_warn_only_for_matching_links(self):
        self.write(".gitignore", "docs/drafts/\ndocs/*/scratch/\n")
        ignored = ("docs/drafts/note.md", "docs/team/scratch/note.md")
        visible = ("nested/docs/drafts/note.md", "docs/team/deep/scratch/note.md")
        for path in ignored + visible:
            self.write(path, "# Note\n")
        self.write("README.md", "# Project\n\n" + "\n".join(
            f"[Note]({path})" for path in ignored + visible
        ))

        result = self.check_project("--published")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            [line for line in result.stdout.splitlines() if line.startswith("WARN")],
            [f"WARN  published file README.md links to ignored path: {path}" for path in ignored],
        )


class ScanScopeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md", "docs/goal.md"]},
            "files": {
                "README.md": {"sections": ["# "]},
                "docs/goal.md": {"sections": ["## Goal"]},
            },
        }))
        self.write("README.md", "# Project\n")
        self.write(".gitignore", "docs/\nstudy/\n")

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config), *args],
            capture_output=True, encoding="utf-8",
        )

    def test_founding_checks_architecture_only_when_present(self):
        self.config = BASE_RULES
        self.write("docs/goal.md", "## 目标\n## 非目标\n## 成功标准\n")
        self.write("AGENTS.md", "## 命令\n## 禁止事项\n## 完成定义\n")
        self.write("docs/plan.md", "# Future milestone\n")
        absent = self.check_project()
        self.assertEqual(absent.returncode, 0, absent.stdout + absent.stderr)

        self.write("docs/architecture.md", "## 组件\n")
        invalid = self.check_project()
        self.assertEqual(invalid.returncode, 1, invalid.stdout + invalid.stderr)
        self.assertIn("missing section in docs/architecture.md: ## 数据流", invalid.stdout)
        published = self.check_project("--published")
        self.assertEqual(published.returncode, 0, published.stdout + published.stderr)

        self.write("docs/architecture.md", "## 组件\n## 数据流\n" + "note\n" * 169)
        valid = self.check_project()
        self.assertEqual(valid.returncode, 0, valid.stdout + valid.stderr)
        self.assertIn("WARN  length 171/120 non-blank lines in docs/architecture.md", valid.stdout)

    def test_config_without_stages_can_declare_an_optional_guide(self):
        self.write("checks.json", json.dumps({"files": {
            "README.md": {"sections": ["# "]},
            "guide.md": {"checkIfPresent": True, "sections": ["## Usage"]},
        }}))
        absent = self.check_project()
        self.assertEqual(absent.returncode, 0, absent.stdout + absent.stderr)
        self.write("guide.md", "# Guide\n")
        present = self.check_project()
        self.assertEqual(present.returncode, 1, present.stdout + present.stderr)
        self.assertIn("missing section in guide.md: ## Usage", present.stdout)

    def test_project_can_require_architecture_at_a_later_stage(self):
        self.write("checks.json", json.dumps({
            "extends": str(BASE_RULES),
            "stages": {"founding": ["README.md"], "milestone": ["docs/architecture.md"]},
        }))
        early = self.check_project()
        self.assertEqual(early.returncode, 0, early.stdout + early.stderr)
        required = self.check_project("-stage", "milestone")
        self.assertEqual(required.returncode, 1, required.stdout + required.stderr)
        self.assertIn("missing file: docs/architecture.md", required.stdout)

    def test_local_mode_reads_the_local_doc_set_and_skips_the_rest(self):
        self.write("docs/goal.md", "## Goal\n\n[gone](missing-doc.md)\n")
        self.write("study/note.md", "[noise](missing-study.md)\n")

        result = self.check_project()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARN  broken link in docs/goal.md: missing-doc.md", result.stdout)
        self.assertNotIn("missing-study.md", result.stdout)
        self.assertIn("skip  gitignored (not scanned): 1 path(s) (study/note.md)", result.stdout)
        self.assertIn("local doc set still read: docs", result.stdout)

    def test_published_mode_does_not_read_ignored_docs(self):
        self.write("docs/goal.md", "## Goal\n\n[gone](missing-doc.md)\n")

        result = self.check_project("--published")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("missing-doc.md", result.stdout)
        self.assertIn("skip  local-only (not published): docs/goal.md", result.stdout)


class FenceTests(unittest.TestCase):
    def test_example_links_inside_fences_are_not_checked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "checks.json"
            config.write_text(json.dumps({
                "stages": {"founding": ["README.md"]},
                "files": {"README.md": {"sections": ["# "]}},
            }), encoding="utf-8")
            (root / "README.md").write_text(
                "# Project\n\n```text\n[example](missing-by-example.md)\n```\n\n[real](gone.md)\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "-root", str(root), "-config", str(config)],
                capture_output=True, encoding="utf-8",
            )

            warnings = [line for line in result.stdout.splitlines() if line.startswith("WARN")]
            self.assertEqual(warnings, ["WARN  broken link in README.md: gone.md"])


class StagedTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md", "docs/goal.md"]},
            "files": {
                "README.md": {"sections": ["# "]},
                "docs/goal.md": {"sections": ["## Goal"]},
            },
        }))
        self.write(".gitignore", "docs/\n")
        self.write("README.md", "# Project\n")
        self.git("init")
        self.git("add", "README.md", ".gitignore", "checks.json")

    def git(self, *args):
        result = subprocess.run(
            ["git", *args], cwd=str(self.root), capture_output=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config), *args],
            capture_output=True, encoding="utf-8",
        )

    def test_staged_checks_required_file_deleted_from_worktree(self):
        # The index already has a complete README; deleting it from the worktree
        # is not "missing file" in --staged mode: the index decides existence.
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
        }))
        (self.root / "README.md").unlink()

        staged = self.check_project("--staged")
        self.assertEqual(staged.returncode, 0, staged.stdout + staged.stderr)
        self.assertNotIn("missing file", staged.stdout)
        self.assertIn("ok    sections: README.md", staged.stdout)

        local = self.check_project()
        self.assertEqual(local.returncode, 1, local.stdout + local.stderr)
        self.assertIn("FAIL  missing file: README.md", local.stdout)

    def test_staged_resolves_link_targets_from_the_index(self):
        # A link target that only exists in the index (already deleted from the
        # worktree) still ships, so it is not a broken link.
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
        }))
        self.write("README.md", "# Project\n\n[guide](docs/guide.md)\n[gone](docs/gone.md)\n")
        self.write("docs/guide.md", "# Guide\n")
        self.git("add", "README.md")
        self.git("add", "-f", "docs/guide.md")
        (self.root / "docs" / "guide.md").unlink()

        result = self.check_project("--staged")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        warnings = [line for line in result.stdout.splitlines() if line.startswith("WARN")]
        self.assertEqual(warnings, ["WARN  broken link in README.md: docs/gone.md"])

    def test_staged_link_to_unindexed_worktree_file_is_broken(self):
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
        }))
        self.write("README.md", "# Project\n\n[local](docs/local-only.md)\n")
        self.write("docs/local-only.md", "# Local\n")
        self.git("add", "README.md")

        result = self.check_project("--staged")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARN  broken link in README.md: docs/local-only.md", result.stdout)

    def test_staged_checks_optional_architecture_when_indexed(self):
        self.config = BASE_RULES
        self.write("docs/architecture.md", "## 组件\n")
        untracked = self.check_project("--staged")
        self.assertEqual(untracked.returncode, 0, untracked.stdout + untracked.stderr)
        self.git("add", "-f", "docs/architecture.md")
        tracked = self.check_project("--staged")
        self.assertEqual(tracked.returncode, 1, tracked.stdout + tracked.stderr)
        self.assertIn("missing section in docs/architecture.md: ## 数据流", tracked.stdout)

    def test_index_wins_over_gitignore_for_tracked_files(self):
        self.write("docs/goal.md", "## Goal\n")
        self.git("add", "-f", "docs/goal.md")

        staged = self.check_project("--staged")
        self.assertEqual(staged.returncode, 0, staged.stdout + staged.stderr)
        self.assertNotIn("skip  local-only", staged.stdout)
        self.assertIn("ok    sections: docs/goal.md", staged.stdout)

        published = self.check_project("--published")
        self.assertIn("skip  local-only (not published): docs/goal.md", published.stdout)

    def test_untracked_files_are_reported_but_not_checked(self):
        self.write("notes.md", "[gone](missing.md)\n")

        result = self.check_project("--staged")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("skip  untracked (not in git index): 1 file(s) (notes.md)", result.stdout)
        self.assertNotIn("missing.md", result.stdout)

    def test_worktree_changes_are_announced(self):
        self.write("README.md", "# Project\n\nlocal edit\n")

        result = self.check_project("--staged")

        self.assertIn("note  worktree differs from git index for 1 file(s)", result.stdout)

    def test_staged_requires_a_git_work_tree(self):
        # A subdirectory of a repo *is* inside its work tree, so use a plain
        # directory outside it to stand for "no repository here".
        with tempfile.TemporaryDirectory() as directory:
            plain = Path(directory)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "-root", str(plain), "-config", str(self.config), "--staged"],
                capture_output=True, encoding="utf-8",
            )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("error: --staged needs a git work tree", result.stderr)

    def test_published_and_staged_are_mutually_exclusive(self):
        result = self.check_project("--published", "--staged")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("mutually exclusive", result.stderr)


class SecretScanTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "secrets": {
                "enabled": True,
                "rules": [
                    {"name": "github-token", "pattern": "gh[pousr]_[A-Za-z0-9]{20,}"},
                    {"name": "assigned-credential",
                     "pattern": "(?i)(?:token|password)\\s*[:=]\\s*[\"']?([A-Za-z0-9_\\-]{12,})",
                     "valueGroup": 1},
                ],
                "allow": "(?i)x{3,}|<[^>]*>|your[_-][A-Za-z0-9_-]*|placeholder|example",
            },
        }))

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config), *args],
            capture_output=True, encoding="utf-8",
        )

    def warnings(self, output):
        return [line for line in output.splitlines() if line.startswith("WARN")]

    def test_reports_location_and_rule_only(self):
        token = "ghp_" + "a" * 24
        self.write("README.md", "# Project\n\ntoken: " + token + "\n")

        result = self.check_project()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            self.warnings(result.stdout),
            ["WARN  possible secret (github-token) at README.md:3",
             "WARN  possible secret (assigned-credential) at README.md:3"],
        )
        self.assertNotIn(token, result.stdout)
        self.assertIn("not exhaustive", result.stdout)

    def test_placeholders_are_allowed(self):
        self.write("README.md", "# Project\n\ntoken: ghp_" + "x" * 24 + "\npassword: <your-password>\n")

        result = self.check_project()

        self.assertEqual(self.warnings(result.stdout), [], result.stdout)
        self.assertIn("ok    no obvious secrets", result.stdout)

    def test_strict_turns_secrets_into_failures(self):
        self.write("README.md", "# Project\n\ntoken: ghp_" + "a" * 24 + "\n")

        result = self.check_project("--strict")

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  possible secret (github-token) at README.md:3", result.stdout)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md", "docs/goal.md", "docs/architecture.md"]},
            "files": {
                "README.md": {"sections": ["# "]},
                "docs/goal.md": {"sections": ["## Goal"]},
                "docs/architecture.md": {"sections": ["## Parts"]},
            },
            "scopes": {"api": {"match": ["*_api.md"], "allow": ["docs/api", "API.md"]}},
        }))
        self.write("README.md", "# Project\n")
        self.write("docs/goal.md", "## Goal\n")
        self.write("docs/architecture.md", "## Parts\n")

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def inventory(self, *args):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config), "--inventory", *args],
            capture_output=True, encoding="utf-8",
        )
        return result

    def row(self, output, name):
        for line in output.splitlines():
            match = re.match(r"^  (keep|merge|archive|review)\s+(\S+)", line)
            if match and (match.group(2) == name or match.group(2).endswith("/" + name)):
                return line
        return ""

    def test_proposes_keep_merge_and_archive_without_touching_files(self):
        self.write("modules/user_api.md", "# User API\n")
        self.write("docs/superpowers/plans/2026-11-21-p1.md", "# Plan\n")
        self.write("docs/adr/001-choice.md", "# Choice\n")

        result = self.inventory()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("inventory  6 markdown file(s) in scope", result.stdout)
        self.assertEqual(self.row(result.stdout, "user_api.md").split()[0], "merge")
        self.assertIn("docs/api", self.row(result.stdout, "user_api.md"))
        self.assertEqual(self.row(result.stdout, "2026-11-21-p1.md").split()[0], "archive")
        self.assertEqual(self.row(result.stdout, "001-choice.md").split()[0], "keep")
        self.assertIn("note  inventory is a proposal", result.stdout)
        self.assertTrue((self.root / "modules" / "user_api.md").is_file())

    def test_files_in_a_role_home_keep_even_without_the_name_pattern(self):
        self.write("API.md", "# API\n")
        self.write("docs/api/user.md", "# User API\n")

        result = self.inventory()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.row(result.stdout, "API.md").split()[0], "keep")
        self.assertIn("api", self.row(result.stdout, "API.md"))
        self.assertEqual(self.row(result.stdout, "user.md").split()[0], "keep")

    def test_inventory_respects_published_scope(self):
        self.write(".gitignore", "docs/\n")
        self.write("modules/user_api.md", "# User API\n")

        result = self.inventory("--published")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("skip  local-only (not published): docs/goal.md, docs/architecture.md", result.stdout)
        self.assertNotIn("docs/goal.md", result.stdout.split("inventory", 1)[1])


class ScopeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "scopes": {"api": {"match": ["*_api.md", "api_*.md"], "allow": ["docs/api"]}},
        }))
        self.write("README.md", "# Project\n")

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config), *args],
            capture_output=True, encoding="utf-8",
        )

    def test_api_documents_outside_their_home_are_flagged(self):
        self.write("modules/user_api.md", "# User API\n")
        self.write("docs/api/order_api.md", "# Order API\n")

        result = self.check_project()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        warnings = [line for line in result.stdout.splitlines() if line.startswith("WARN")]
        self.assertEqual(warnings, ["WARN  duplicate scope (api): modules/user_api.md belongs in docs/api"])

    def test_no_warning_when_every_document_is_at_home(self):
        self.write("docs/api/user_api.md", "# User API\n")

        result = self.check_project()

        self.assertIn("ok    one home per document scope", result.stdout)


class BudgetTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "budgets": {"docs": 2},
        }))
        self.write("README.md", "# Project\n")

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config), *args],
            capture_output=True, encoding="utf-8",
        )

    def test_growing_doc_set_warns_and_archives_do_not_count(self):
        for name in ("goal.md", "architecture.md", "notes.md"):
            self.write("docs/" + name, "# Doc\n")
        for name in ("01-first.md", "02-second.md", "03-third.md"):
            self.write("docs/history/" + name, "# Phase\n")

        result = self.check_project()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        warnings = [line for line in result.stdout.splitlines() if line.startswith("WARN")]
        self.assertEqual(
            warnings,
            ["WARN  budget (docs): 3 file(s), limit 2; merge or archive before adding more"],
        )

    def test_budget_within_limit_is_reported_as_ok(self):
        self.write("docs/goal.md", "# Doc\n")

        result = self.check_project()

        self.assertIn("ok    budget (docs): 1/2 file(s)", result.stdout)


class LengthAdvisoryTests(unittest.TestCase):
    """A line budget is a health check, not a writing target."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write_config({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "], "maxLines": 10}},
            "length": {"level": "warn", "tolerance": 0.25, "countBlankLines": False},
        })
        self.write("README.md", "# Project\n")

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def write_config(self, payload, name="checks.json"):
        path = self.root / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def readme(self, note_lines, blank_lines=0):
        self.write("README.md", "# Project\n" + "\n" * blank_lines + "note\n" * note_lines)

    def check(self, *args, config=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(config or self.config), *args],
            capture_output=True, encoding="utf-8",
        )

    def test_reports_only_after_the_tolerance_band(self):
        self.readme(11)  # 12 non-blank lines: inside 10 + 25%, still quiet
        inside = self.check()
        self.assertEqual(inside.returncode, 0, inside.stdout + inside.stderr)
        self.assertNotIn("length", inside.stdout)

        self.readme(12)  # 13 non-blank lines: over the band
        outside = self.check()
        self.assertEqual(outside.returncode, 0, outside.stdout + outside.stderr)
        self.assertIn("WARN  length 13/10 non-blank lines in README.md", outside.stdout)
        self.assertIn("advisory, split or relocate instead of cutting description", outside.stdout)

    def test_blank_lines_are_ignored_by_default(self):
        self.readme(4, blank_lines=30)  # 5 non-blank lines, 35 raw lines
        quiet = self.check()
        self.assertEqual(quiet.returncode, 0, quiet.stdout + quiet.stderr)
        self.assertNotIn("length", quiet.stdout)

        config = self.write_config({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "], "maxLines": 10}},
            "length": {"level": "warn", "tolerance": 0.25, "countBlankLines": True},
        })
        counted = self.check(config=config)
        self.assertIn("WARN  length 35/10 lines in README.md", counted.stdout)

    def test_strict_promotes_the_limit_to_a_failure(self):
        self.readme(9)  # exactly the limit: strict must still pass
        at_limit = self.check("-strict")
        self.assertEqual(at_limit.returncode, 0, at_limit.stdout + at_limit.stderr)

        self.readme(12)  # 13 non-blank lines
        over = self.check("-strict")
        self.assertEqual(over.returncode, 1, over.stdout + over.stderr)
        self.assertIn("FAIL  length 13/10 non-blank lines in README.md (--strict)", over.stdout)

    def test_collections_length_does_not_follow_touched_level(self):
        config = self.write_config({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "collections": {"docs/adr/*.md": {
                "level": "warn", "touchedLevel": "fail",
                "sections": ["## Context"], "maxLines": 10,
            }},
            "length": {"level": "warn", "tolerance": 0.25, "countBlankLines": False},
        })
        adr = self.write("docs/adr/001-topic.md", "## Context\n" + "y\n" * 9)
        for args in (["git", "init"], ["git", "add", "-A"],
                     ["git", "-c", "user.email=a@b.c", "-c", "user.name=t", "commit", "-m", "init"]):
            subprocess.run(args, cwd=str(self.root), capture_output=True)

        adr.write_text("## Context\n" + "y\n" * 29, encoding="utf-8")  # touched and 3x the budget
        over = self.check(config=config)
        self.assertEqual(over.returncode, 0, over.stdout + over.stderr)
        self.assertIn("WARN  length 30/10 non-blank lines in docs/adr/001-topic.md", over.stdout)

        adr.write_text("# Wrong heading\n" + "y\n" * 9, encoding="utf-8")  # structure still follows touchedLevel
        broken = self.check(config=config)
        self.assertEqual(broken.returncode, 1, broken.stdout + broken.stderr)
        self.assertIn("FAIL  missing section in docs/adr/001-topic.md: ## Context", broken.stdout)

    def test_length_section_is_validated(self):
        bad = self.write_config(dict({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "length": {"tolerance": "0.25"},
        }), name="bad.json")
        result = self.check(config=bad)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("error:", result.stderr)
        self.assertIn("length.tolerance must be a non-negative finite number", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

        typo = self.write_config(dict({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "length": {"level": "warn", "tolerance": 0.25, "countBlankLines": False, "tolerence": 0.1},
        }), name="typo.json")
        warned = self.check(config=typo)
        self.assertEqual(warned.returncode, 0, warned.stdout + warned.stderr)
        self.assertIn("unknown config key: length.tolerence", warned.stdout)
        self.assertIn("did you mean tolerance?", warned.stdout)


    def test_missing_length_policy_is_a_skip_not_a_pass(self):
        config = self.write_config({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "], "maxLines": 10}},
        })
        self.readme(30)  # 31 non-blank lines, far past any band
        skipped = self.check(config=config)
        self.assertEqual(skipped.returncode, 0, skipped.stdout + skipped.stderr)
        self.assertIn("skip  length (unverified)", skipped.stdout)
        self.assertNotIn("length 31/10", skipped.stdout)

        refused = self.check("-strict", config=config)
        self.assertEqual(refused.returncode, 2, refused.stdout + refused.stderr)
        self.assertIn("--strict needs a length policy", refused.stderr)
        self.assertNotIn("Traceback", refused.stderr)

    def test_length_policy_must_state_all_three_keys(self):
        config = self.write_config({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "], "maxLines": 10}},
            "length": {"tolerance": 0.1},
        })
        result = self.check(config=config)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("length must define level, tolerance and countBlankLines", result.stderr)
        self.assertIn("missing: level, countBlankLines", result.stderr)

    def test_tolerance_band_is_inclusive(self):
        config = self.write_config({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "], "maxLines": 100}},
            "length": {"level": "warn", "tolerance": 0.15, "countBlankLines": False},
        })
        self.readme(114)  # exactly 115 non-blank lines sits on the edge
        edge = self.check(config=config)
        self.assertEqual(edge.returncode, 0, edge.stdout + edge.stderr)
        self.assertNotIn("length", edge.stdout)

        self.readme(115)  # one line further
        over = self.check(config=config)
        self.assertEqual(over.returncode, 0, over.stdout + over.stderr)
        self.assertIn("WARN  length 116/100 non-blank lines in README.md", over.stdout)

    def test_huge_tolerance_is_accepted_without_crashing(self):
        config = self.write_config({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "], "maxLines": 10}},
            "length": {"level": "warn", "tolerance": 1e308, "countBlankLines": False},
        })
        self.readme(30)
        result = self.check(config=config)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn("WARN  length", result.stdout)

    def test_underscore_file_rule_still_needs_a_policy(self):
        # A leading underscore is metadata for config keys, but a file such as
        # _notes.md can still be a required document: its budget must be gated.
        config = self.write_config({
            "stages": {"founding": ["_notes.md"]},
            "files": {"_notes.md": {"sections": ["# "], "maxLines": 5}},
        })
        self.write("_notes.md", "# Notes\n" + "line\n" * 9)

        skipped = self.check(config=config)
        self.assertEqual(skipped.returncode, 0, skipped.stdout + skipped.stderr)
        self.assertIn("skip  length (unverified)", skipped.stdout)

        refused = self.check("-strict", config=config)
        self.assertEqual(refused.returncode, 2, refused.stdout + refused.stderr)
        self.assertIn("--strict needs a length policy", refused.stderr)

    def test_absurd_exponents_stay_out_of_unrelated_keys(self):
        # Decimal rejects this exponent; metadata must stay ignored instead of
        # turning into "unexpected failure".
        metadata = self.root / "meta.json"
        metadata.write_text(
            '{"_meta": 1e999999999999999999999,'
            ' "stages": {"founding": ["README.md"]},'
            ' "files": {"README.md": {"sections": ["# "]}}}',
            encoding="utf-8")
        ignored = self.check(config=metadata)
        self.assertEqual(ignored.returncode, 0, ignored.stdout + ignored.stderr)

        # The same exponent in length.tolerance must name the key.
        tolerance = self.root / "tol.json"
        tolerance.write_text(
            '{"stages": {"founding": ["README.md"]},'
            ' "files": {"README.md": {"sections": ["# "], "maxLines": 10}},'
            ' "length": {"level": "warn", "tolerance": 1e999999999999999999999,'
            ' "countBlankLines": false}}',
            encoding="utf-8")
        bad = self.check(config=tolerance)
        self.assertEqual(bad.returncode, 2, bad.stdout + bad.stderr)
        self.assertIn("length.tolerance must be a non-negative finite number", bad.stderr)
        self.assertNotIn("unexpected failure", bad.stderr)

    def test_shortcut_threshold_is_exact_at_one_over_limit(self):
        # 1/6 rounded up by Decimal would be 0.1666...7; this tolerance is
        # slightly above the exact 1/6, so 7 lines are inside the band.
        config = self.root / "sixth.json"
        config.write_text(
            '{"stages": {"founding": ["README.md"]},'
            ' "files": {"README.md": {"sections": ["# "], "maxLines": 6}},'
            ' "length": {"level": "fail", "tolerance": 0.16666666666666666666666666668,'
            ' "countBlankLines": false}}',
            encoding="utf-8")
        self.readme(6)  # 7 non-blank lines: 6 * (1 + t) is just above 7
        inside = self.check(config=config)
        self.assertEqual(inside.returncode, 0, inside.stdout + inside.stderr)

        self.readme(7)  # 8 non-blank lines: past the band
        outside = self.check(config=config)
        self.assertEqual(outside.returncode, 1, outside.stdout + outside.stderr)
        self.assertIn("FAIL  length 8/6 non-blank lines in README.md", outside.stdout)

    def test_tiny_tolerance_does_not_expand_the_denominator(self):
        # Written as raw JSON: json.dumps would round 1e-1000000 to 0.0 and the
        # shortcut would never be exercised.
        config = self.root / "tiny.json"
        config.write_text(
            '{"stages": {"founding": ["README.md"]},'
            ' "files": {"README.md": {"sections": ["# "], "maxLines": 10}},'
            ' "length": {"level": "fail", "tolerance": 1e-1000000,'
            ' "countBlankLines": false}}',
            encoding="utf-8")
        self.readme(9)  # exactly 10 non-blank lines
        at_limit = self.check(config=config)
        self.assertEqual(at_limit.returncode, 0, at_limit.stdout + at_limit.stderr)

        self.readme(10)  # 11 non-blank lines
        over = self.check(config=config)
        self.assertEqual(over.returncode, 1, over.stdout + over.stderr)
        self.assertIn("FAIL  length 11/10 non-blank lines in README.md", over.stdout)

    def test_out_of_scope_collection_budget_is_not_validated(self):
        # The pattern itself starts with "_", so config validation treats it as
        # metadata; the budget is only checked once a match is in scope.
        self.write(".gitignore", "_*.md\n")
        self.write("_draft.md", "## Note\n" + "x\n" * 5)
        config = self.write_config({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "collections": {"_*.md": {"sections": ["## Note"], "maxLines": 3.0}},
        })
        local = self.check(config=config)
        self.assertEqual(local.returncode, 2, local.stdout + local.stderr)
        self.assertIn("collections._*.md.maxLines must be a non-negative integer or null", local.stderr)

        published = self.check("-published", config=config)
        self.assertEqual(published.returncode, 0, published.stdout + published.stderr)

    def test_active_underscore_file_rejects_a_bad_budget(self):
        # Validation skips _-prefixed keys as metadata, but this file is in the
        # stage list, so its budget must still be a real integer.
        config = self.write_config({
            "stages": {"founding": ["_notes.md"]},
            "files": {"_notes.md": {"sections": ["# "], "maxLines": 3.0}},
        })
        self.write("_notes.md", "# Notes\n" + "line\n" * 3)
        result = self.check(config=config)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("files._notes.md.maxLines must be a non-negative integer or null", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_tolerance_beyond_decimal_context_still_exact(self):
        # 3 * 1.333...334 is just above 4; the 28-digit Decimal context would
        # round it to just below 4 and reject a four-line file.
        config = self.root / "exact.json"
        config.write_text(
            '{"stages": {"founding": ["README.md"]},'
            ' "files": {"README.md": {"sections": ["# "], "maxLines": 3}},'
            ' "length": {"level": "fail", "tolerance": 0.333333333333333333333333333334,'
            ' "countBlankLines": false}}',
            encoding="utf-8")
        self.readme(3)  # 4 non-blank lines
        inside = self.check(config=config)
        self.assertEqual(inside.returncode, 0, inside.stdout + inside.stderr)

        self.readme(4)  # 5 non-blank lines
        outside = self.check(config=config)
        self.assertEqual(outside.returncode, 1, outside.stdout + outside.stderr)

    def test_json_tolerance_keeps_the_configured_precision(self):
        # json.loads would round 0.333333333333333334 to a float; the band for
        # maxLines 3 is exactly 4.000000000000000002, so 4 lines must pass.
        config = self.root / "precise.json"
        config.write_text(
            '{"stages": {"founding": ["README.md"]},'
            ' "files": {"README.md": {"sections": ["# "], "maxLines": 3}},'
            ' "length": {"level": "fail", "tolerance": 0.333333333333333334,'
            ' "countBlankLines": false}}',
            encoding="utf-8")
        self.readme(3)  # 4 non-blank lines: inside the exact band
        inside = self.check(config=config)
        self.assertEqual(inside.returncode, 0, inside.stdout + inside.stderr)

        self.readme(4)  # 5 non-blank lines: past it
        outside = self.check(config=config)
        self.assertEqual(outside.returncode, 1, outside.stdout + outside.stderr)
        self.assertIn("FAIL  length 5/3 non-blank lines in README.md", outside.stdout)

    def test_collection_metadata_does_not_require_a_policy(self):
        # Underscore keys are metadata: config validation ignores them, so the
        # missing-policy gate must ignore them too (review #1 on 8f596f4).
        for metadata in ("example placeholder", 20):
            with self.subTest(metadata=metadata):
                config = self.write_config({
                    "stages": {"founding": ["README.md"]},
                    "files": {"README.md": {"sections": ["# "]}},
                    "collections": {"_example": {"maxLines": metadata}},
                })
                normal = self.check(config=config)
                self.assertEqual(normal.returncode, 0, normal.stdout + normal.stderr)
                self.assertNotIn("skip  length", normal.stdout)

                strict = self.check("-strict", config=config)
                self.assertEqual(strict.returncode, 0, strict.stdout + strict.stderr)
                self.assertNotIn("needs a length policy", strict.stderr)

    def test_tolerance_band_is_not_widened_by_rounding(self):
        # 100 * 0.149999999995 is 114.9999999995: 115 lines is over the line,
        # so an epsilon that accepts it would silently change the policy.
        config = self.write_config({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "], "maxLines": 100}},
            "length": {"level": "fail", "tolerance": 0.149999999995, "countBlankLines": False},
        })
        self.readme(114)  # 115 non-blank lines
        result = self.check(config=config)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  length 115/100 non-blank lines in README.md", result.stdout)

    def test_unrepresentable_tolerance_is_a_config_error(self):
        config = self.write_config({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "], "maxLines": 10}},
            "length": {"level": "warn", "tolerance": 10 ** 400, "countBlankLines": False},
        })
        result = self.check(config=config)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("length.tolerance must be a non-negative finite number", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


class ConfigExtendsTests(unittest.TestCase):
    def test_child_config_overrides_only_its_own_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "base.json").write_text(json.dumps({
                "stages": {"founding": ["README.md"]},
                "files": {"README.md": {"sections": ["# "], "maxLines": 5}},
                "length": {"level": "warn", "tolerance": 0.25, "countBlankLines": False},
            }), encoding="utf-8")
            child = root / "child.json"
            child.write_text(json.dumps({"extends": "base.json", "files": {"README.md": {"maxLines": 50}}}), encoding="utf-8")
            (root / "README.md").write_text("# Project\n" + "line\n" * 20, encoding="utf-8")

            args = [sys.executable, str(SCRIPT), "-root", str(root), "-config", str(child)]
            relaxed = subprocess.run(args, capture_output=True, encoding="utf-8")
            self.assertEqual(relaxed.returncode, 0, relaxed.stdout + relaxed.stderr)
            self.assertNotIn("WARN", relaxed.stdout)
            self.assertIn("ok    sections: README.md", relaxed.stdout)

            base = subprocess.run(
                [sys.executable, str(SCRIPT), "-root", str(root), "-config", str(root / "base.json")],
                capture_output=True, encoding="utf-8",
            )
            self.assertIn("WARN  length 21/5 non-blank lines in README.md", base.stdout)

    def test_extends_loop_is_a_config_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "a.json").write_text(json.dumps({"extends": "b.json"}), encoding="utf-8")
            (root / "b.json").write_text(json.dumps({"extends": "a.json"}), encoding="utf-8")
            (root / "README.md").write_text("# Project\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "-root", str(root), "-config", str(root / "a.json")],
                capture_output=True, encoding="utf-8",
            )
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("error: config extends loop", result.stderr)

    def test_child_can_replace_one_stage_without_repeating_the_rest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "base.json").write_text(json.dumps({
                "stages": {
                    "founding": ["README.md"],
                    "milestone": ["docs/plan.md"],
                    "release": ["CHANGELOG.md"],
                },
                "files": {"README.md": {"sections": ["# "]}},
            }), encoding="utf-8")
            child = root / "child.json"
            child.write_text(json.dumps({
                "extends": "base.json",
                "stages": {"milestone": ["ROADMAP.md"]},
                "files": {"ROADMAP.md": {"sections": ["## Milestone"]}},
            }), encoding="utf-8")
            (root / "README.md").write_text("# Project\n", encoding="utf-8")
            (root / "ROADMAP.md").write_text("## Milestone\n", encoding="utf-8")
            (root / "CHANGELOG.md").write_text("## 0.1.0\n", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(SCRIPT), "-root", str(root), "-config", str(child), "-stage", "release"],
                capture_output=True, encoding="utf-8",
            )

            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn("missing file: docs/plan.md", result.stdout)
            self.assertIn("ok    sections: ROADMAP.md", result.stdout)

    def test_extends_error_names_the_resolution_rule(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "child.json").write_text(json.dumps({"extends": "missing.json"}), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "-root", str(root), "-config", str(root / "child.json")],
                capture_output=True, encoding="utf-8",
            )
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("resolve from the config file's own directory", result.stderr)



class ConfigDiagnosticsTests(unittest.TestCase):
    """Unknown config keys warn (or fail under --strict); types are checked per layer."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.write("README.md", "# Project\n")

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def write_config(self, name, payload):
        return self.write(name, json.dumps(payload))

    def minimal(self, **overrides):
        payload = {
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
        }
        payload.update(overrides)
        return payload

    def check(self, config_path, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(config_path), *args],
            capture_output=True, encoding="utf-8",
        )

    def test_unknown_key_warns_and_names_key_file_and_suggestion(self):
        config = self.write_config("checks.json", self.minimal(files={
            "README.md": {"sections": ["# "], "maxLine": 1},
        }))

        result = self.check(config)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARN  unknown config key: files.README.md.maxLine", result.stdout)
        # Windows CI can hand out 8.3 short temp paths (RUNNER~1); the validator
        # prints the resolved path, so compare against the resolved one too.
        self.assertIn(str(config.resolve()), result.stdout)
        self.assertIn("did you mean maxLines?", result.stdout)

    def test_unknown_key_fails_under_strict(self):
        config = self.write_config("checks.json", self.minimal(files={
            "README.md": {"sections": ["# "], "maxLine": 1},
        }))

        result = self.check(config, "-strict")

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  unknown config key: files.README.md.maxLine", result.stdout)

    def test_unknown_key_in_extended_layer_names_that_layer(self):
        base = self.write_config("base.json", self.minimal())
        child = self.write_config("child.json", {
            "extends": "base.json",
            "files": {"README.md": {"sections": ["# "], "maxLine": 1}},
        })

        result = self.check(child)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("unknown config key: files.README.md.maxLine", result.stdout)
        self.assertIn(str(child.resolve()), result.stdout)

    def test_dynamic_keys_are_not_reported_as_unknown(self):
        self.write("CUSTOM.md", "# Custom\n")
        config = self.write_config("checks.json", {
            "stages": {"prototype": ["CUSTOM.md"]},
            "files": {"CUSTOM.md": {"sections": ["# "]}},
            "alternatives": {"CUSTOM.md": ["LEGACY.md"]},
            "scopes": {"custom": {"match": ["*_custom.md"], "allow": ["docs/custom"]}},
            "collections": {"notes/*.md": {"level": "warn", "touchedLevel": "fail", "sections": ["## Note"], "maxLines": 10}},
            "length": {"level": "warn", "tolerance": 0.25, "countBlankLines": False},
            "budgets": {"notes": 3},
            "secrets": {"enabled": False, "rules": [{"name": "x", "pattern": "y", "valueGroup": 1}], "allow": "(?:x)"},
            "lifecycle": {"drift": "off", "next": "off"},
            "lessons": {"file": "AGENTS.md", "section": "## 已踩的坑", "maxItems": 10},
            "skill": {"maxSkillBytes": 20000, "descriptionMaxChars": 500},
            "_note": "ignored",
        })

        result = self.check(config, "-stage", "prototype")

        self.assertNotIn("unknown config key", result.stdout)

    def test_underscore_keys_are_comments(self):
        config = self.write_config("checks.json", self.minimal(
            _note="top-level comment",
            files={"README.md": {"sections": ["# "], "_comment": "rule comment"}},
        ))

        result = self.check(config)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("unknown config key", result.stdout)

    def test_legacy_required_files_config_still_loads(self):
        config = self.write_config("checks.json", {"requiredFiles": {"README.md": ["# "]}})

        result = self.check(config)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("unknown config key", result.stdout)

    def test_legacy_required_files_accepts_alternative_headings(self):
        config = self.write_config("checks.json", {
            "requiredFiles": {"README.md": [["## A", "## B"], "# "]},
        })
        self.write("README.md", "# Project\n\n## B\n")

        accepted = self.check(config)
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        self.assertIn("ok    sections: README.md", accepted.stdout)

        self.write("README.md", "# Project\n\n## C\n")
        rejected = self.check(config)
        self.assertEqual(rejected.returncode, 1, rejected.stdout + rejected.stderr)
        self.assertIn("missing section in README.md: ## A / ## B", rejected.stdout)

    def test_nested_equivalent_headings_are_valid_sections(self):
        config = self.write_config("checks.json", self.minimal(files={
            "README.md": {"sections": ["# ", ["## A", "## B"]]},
        }))
        self.write("README.md", "# Project\n\n## B\n")

        result = self.check(config)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_unknown_secret_rule_key_warns_and_fails_under_strict(self):
        config = self.write_config("checks.json", self.minimal(secrets={
            "enabled": True,
            "rules": [{"name": "custom", "patern": "token"}],
        }))

        warned = self.check(config)
        self.assertEqual(warned.returncode, 0, warned.stdout + warned.stderr)
        self.assertIn("WARN  unknown config key: secrets.rules[0].patern", warned.stdout)
        self.assertIn("did you mean pattern?", warned.stdout)

        strict = self.check(config, "-strict")
        self.assertEqual(strict.returncode, 1, strict.stdout + strict.stderr)
        self.assertIn("FAIL  unknown config key: secrets.rules[0].patern", strict.stdout)

    def test_wrong_types_are_config_errors_not_tracebacks(self):
        cases = [
            (self.minimal(stages=[]), "stages must be a JSON object"),
            (self.minimal(stages={"founding": "README.md"}), "stages.founding must be an array of strings"),
            (self.minimal(files={"README.md": {"sections": "# "}}), "files.README.md.sections must be an array of section names"),
            (self.minimal(files={"README.md": ["# "]}), "files.README.md must be a JSON object"),
            (self.minimal(files={"README.md": 5}), "files.README.md must be a JSON object"),
            (self.minimal(extends=True), "extends must be a string"),
            (self.minimal(files={"README.md": {"sections": ["# "], "maxLines": "5"}}), "files.README.md.maxLines must be a non-negative integer or null"),
            (self.minimal(lifecycle=[]), "lifecycle must be a JSON object"),
            (self.minimal(budgets={"docs": "8"}), "budgets.docs must be a non-negative integer"),
            (self.minimal(collections={"docs/*.md": {"level": 1}}), "collections.docs/*.md.level must be a string"),
            (self.minimal(lessons={"maxItems": "10"}), "lessons.maxItems must be a non-negative integer"),
            (self.minimal(skill={"maxSkillBytes": "20000"}), "skill.maxSkillBytes must be a non-negative integer"),
        ]
        for payload, expected in cases:
            with self.subTest(expected=expected):
                config = self.write_config("checks.json", payload)
                result = self.check(config)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("error:", result.stderr)
                self.assertIn(expected, result.stderr)
                self.assertNotIn("Traceback", result.stderr)


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "lifecycle": {"drift": "warn", "next": "fail"},
        }))
        self.write(".gitignore", "docs/\n")
        self.write("README.md", "# Project\n")
        self.git("init")
        self.git("add", "README.md", ".gitignore", "checks.json")
        self.git("-c", "user.email=a@b.c", "-c", "user.name=t", "commit", "-m", "init")

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=str(self.root), capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config), *args],
            capture_output=True, encoding="utf-8",
        )

    def write_plan(self, statuses, next_section=""):
        rows = "\n".join("| 改动{0} | 验证{0} | {1} |".format(i, status) for i, status in enumerate(statuses))
        self.write("docs/plan.md", (
            "## 当前里程碑\n\n### 本期范围\n\n"
            "| 可独立提交的改动 | 如何验证 | 状态 |\n|---|---|---|\n"
            + rows + "\n\n### 完成定义（DoD）\n\n- 全部通过\n\n"
            "## 下一个里程碑\n\n" + next_section + "\n"
        ))

    def test_clean_worktree_reports_no_pending_changes(self):
        result = self.check_project()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok    no pending changes to compare", result.stdout)
        self.assertNotIn("markdown changes present", result.stdout)

    def test_drift_warns_when_code_changes_without_docs(self):
        self.write("src/app.py", "print(1)\n")
        result = self.check_project()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARN  documentation drift", result.stdout)

    def test_drift_quiet_when_markdown_also_changes(self):
        self.write("src/app.py", "print(1)\n")
        self.write("CHANGELOG.md", "## Added\n")
        result = self.check_project()
        self.assertIn("ok    markdown changes present", result.stdout)

    def test_drift_can_be_disabled(self):
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "lifecycle": {"drift": "off", "next": "off"},
        }))
        self.write("src/app.py", "print(1)\n")
        result = self.check_project()
        self.assertNotIn("documentation drift", result.stdout)

    def test_next_fails_when_all_items_done_and_next_empty(self):
        self.write_plan(["完成", "完成"])
        result = self.check_project()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  planning handoff", result.stdout)

    def test_next_passes_when_open_items_remain(self):
        self.write_plan(["完成", "进行中"])
        result = self.check_project()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok    planning handoff not due", result.stdout)

    def test_fenced_examples_do_not_count_as_scope_rows_or_handoff(self):
        self.write("docs/plan.md", (
            "## 当前里程碑\n\n### 本期范围\n\n"
            "```text\n| 示例 | 示例 | pending |\n```\n\n"
            "| 改动 | 验证 | 状态 |\n|---|---|---|\n| a | b | 完成 |\n\n"
            "### 完成定义（DoD）\n\n- 全部通过\n\n"
            "## 下一个里程碑\n\n"
            "```text\n- 示例候选：导出 PDF\n```\n"
        ))
        result = self.check_project()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  planning handoff", result.stdout)

    def test_next_passes_when_candidates_present(self):
        self.write_plan(["完成"], next_section="- 候选 A：导出 PDF")
        result = self.check_project()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok    planning handoff present", result.stdout)

    def write_plan_without_next_heading(self, statuses):
        rows = "\n".join("| 改动{0} | 验证{0} | {1} |".format(i, status) for i, status in enumerate(statuses))
        self.write("docs/plan.md", (
            "## 当前里程碑\n\n### 本期范围\n\n"
            "| 可独立提交的改动 | 如何验证 | 状态 |\n|---|---|---|\n"
            + rows + "\n\n### 完成定义（DoD）\n\n- 全部通过\n"
        ))

    def test_next_fails_when_heading_is_gone_and_every_item_is_done(self):
        self.write_plan_without_next_heading(["完成", "完成"])
        result = self.check_project()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  planning handoff", result.stdout)

    def test_next_warns_when_heading_is_gone_and_mode_is_warn(self):
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "lifecycle": {"drift": "warn", "next": "warn"},
        }))
        self.write_plan_without_next_heading(["完成"])
        result = self.check_project()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARN  planning handoff", result.stdout)

    def test_next_ignores_tables_under_a_higher_level_heading(self):
        # 本期范围 ends at the next same-or-higher heading.  A pending row in a
        # later ## section must not excuse the missing handoff.
        self.write("docs/plan.md", (
            "## 当前里程碑\n\n### 本期范围\n\n"
            "| 可独立提交的改动 | 如何验证 | 状态 |\n|---|---|---|\n"
            "| 改动0 | 验证0 | 完成 |\n\n"
            "## 附录\n\n| 名字 | 说明 | 状态 |\n|---|---|---|\n"
            "| 后续 | 待排 | 进行中 |\n"
        ))
        result = self.check_project()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  planning handoff", result.stdout)


class LifecycleSkipTests(unittest.TestCase):
    """A check that did not run (or could not decide) is skip(<category>), not ok."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.write("README.md", "# Project\n")
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"], "milestone": ["docs/plan.md"]},
            "files": {
                "README.md": {"sections": []},
                "docs/plan.md": {"sections": []},
            },
        }))

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config), *args],
            capture_output=True, encoding="utf-8",
        )

    def git(self, *args):
        subprocess.run(
            ["git", "-C", str(self.root), *args],
            check=True, capture_output=True, encoding="utf-8",
        )

    def test_plan_outside_index_is_expected_exclusion_not_unverified(self):
        self.write("docs/plan.md", "# Plan\n")
        self.git("init")
        self.git("add", "README.md")

        result = self.check("-stage", "milestone", "--staged")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("skip  local-only (not in git index): docs/plan.md", result.stdout)
        self.assertIn("skip  planning handoff (expected-exclusion): plan document outside the current scope", result.stdout)
        self.assertNotIn("planning handoff (unverified)", result.stdout)

    def test_missing_plan_at_founding_is_an_expected_exclusion(self):
        result = self.check()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("skip  planning handoff (expected-exclusion): no plan document in this stage", result.stdout)
        self.assertNotIn("ok    planning handoff skipped", result.stdout)

    def test_non_git_directory_reports_drift_as_unavailable(self):
        result = self.check()

        self.assertIn("skip  lifecycle drift (unavailable)", result.stdout)
        self.assertIn("check not run", result.stdout)
        self.assertNotIn("ok    lifecycle drift skipped", result.stdout)

    def test_plan_without_scope_table_is_unverified(self):
        self.write("docs/plan.md", "# Plan\n")

        result = self.check("-stage", "milestone")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("skip  planning handoff (unverified): plan has no scope table", result.stdout)
        self.assertNotIn("ok    planning handoff skipped", result.stdout)

    def test_confirmed_not_due_stays_ok(self):
        self.write("docs/plan.md", "# Plan\n\n### 本期范围\n\n| 事项 | 验收 | 状态 |\n|---|---|---|\n| a | 能看到 | 进行中 |\n")

        result = self.check("-stage", "milestone")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok    planning handoff not due (1 item(s) still open)", result.stdout)
        self.assertNotIn("skip  planning handoff", result.stdout)

    def test_missing_plan_at_milestone_fails_required_and_marks_unverified(self):
        result = self.check("-stage", "milestone")

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  missing file: docs/plan.md", result.stdout)
        self.assertIn("skip  planning handoff (unverified): plan document missing at this stage", result.stdout)

    def test_published_plan_outside_scope_is_expected_exclusion(self):
        self.write("docs/plan.md", "# Plan\n")
        self.write(".gitignore", "docs/\n")

        result = self.check("-stage", "milestone", "--published")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("skip  local-only (not published): docs/plan.md", result.stdout)
        self.assertIn("skip  planning handoff (expected-exclusion): plan document outside the current scope", result.stdout)


class SectionAliasTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["## 结论"]}},
        }))
        self.write("README.md", "# P\n\n## 放行结论\n")

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config)],
            capture_output=True, encoding="utf-8",
        )

    def test_alias_accepts_any_equivalent_heading(self):
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": [["## 结论", "## 放行结论"]]}},
        }))
        result = self.check_project()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok    sections: README.md", result.stdout)

    def test_alias_reports_every_candidate(self):
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": [["## 结论", "## 放行结论"]]}},
        }))
        self.write("README.md", "# P\n\n## 其他\n")
        result = self.check_project()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("## 结论 / ## 放行结论", result.stdout)


class CollectionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.write("README.md", "# P\n")
        self.write("docs/adr/001-a.md", "# ADR-001\n\n## 背景\n")

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def config(self, level):
        return self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "collections": {
                "docs/adr/*.md": {
                    "level": level,
                    "sections": ["## 背景", "## 决策", "## 后果"],
                },
            },
        }))

    def check_project(self):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.root / "checks.json")],
            capture_output=True, encoding="utf-8",
        )

    def test_warn_level_keeps_exit_zero(self):
        self.config("warn")
        result = self.check_project()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARN  missing section in docs/adr/001-a.md", result.stdout)

    def test_fail_level_blocks(self):
        self.config("fail")
        result = self.check_project()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  missing section in docs/adr/001-a.md", result.stdout)

    def test_complete_file_reports_ok(self):
        self.config("fail")
        self.write("docs/adr/001-a.md", "# ADR-001\n\n## 背景\n\n## 决策\n\n## 后果\n")
        result = self.check_project()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ok    collections: docs/adr/*.md", result.stdout)

class CollectionTouchedTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config_path = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "collections": {
                "docs/adr/*.md": {
                    "level": "warn",
                    "touchedLevel": "fail",
                    "sections": ["## 背景", "## 决策"],
                },
            },
        }))
        self.write("README.md", "# P\n")
        self.write("docs/adr/001-a.md", "# ADR-001\n\n## 背景\n")
        self.git("init")
        self.git("add", "README.md", "checks.json", "docs/adr/001-a.md")
        self.git("-c", "user.email=a@b.c", "-c", "user.name=t", "commit", "-m", "init")

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=str(self.root), capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config_path)],
            capture_output=True, encoding="utf-8",
        )

    def test_untouched_legacy_file_only_warns(self):
        result = self.check_project()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARN  missing section in docs/adr/001-a.md", result.stdout)

    def test_touched_file_must_comply(self):
        self.write("docs/adr/001-a.md", "# ADR-001\n\n## 背景\n\n补充一段。\n")
        result = self.check_project()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  missing section in docs/adr/001-a.md", result.stdout)


class LessonsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config_path = self.write("checks.json", json.dumps({
            "stages": {"founding": ["AGENTS.md"]},
            "files": {"AGENTS.md": {"sections": ["## 命令"]}},
            "lessons": {
                "file": "AGENTS.md",
                "section": "## 已踩的坑",
                "maxItems": 2,
                "level": "warn",
                "touchedLevel": "fail",
            },
        }))
        self.write("AGENTS.md", "# A\n\n## 命令\n\n## 已踩的坑\n- 现象A -> 规则A\n")
        self.git("init")
        self.git("add", "AGENTS.md", "checks.json")
        self.git("-c", "user.email=a@b.c", "-c", "user.name=t", "commit", "-m", "init")

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=str(self.root), capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config_path)],
            capture_output=True, encoding="utf-8",
        )

    def test_legacy_entry_without_date_only_warns(self):
        result = self.check_project()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARN  AGENTS.md: 1 条缺少来源日期", result.stdout)

    def test_touched_entry_without_date_fails(self):
        self.write("AGENTS.md", "# A\n\n## 命令\n\n## 已踩的坑\n- 现象A -> 规则A（补充）\n")
        result = self.check_project()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  AGENTS.md", result.stdout)

    def test_over_cap_warns(self):
        self.write("AGENTS.md", (
            "# A\n\n## 命令\n\n## 已踩的坑\n"
            "- a -> b（2026-01-01）\n- c -> d（2026-01-02）\n- e -> f（2026-01-03）\n"
        ))
        result = self.check_project()
        self.assertEqual(result.returncode, 2 if False else 1, result.stdout + result.stderr)
        self.assertIn("超过上限", result.stdout)


class StagedScopeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config_path = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"], "community": [".github/SUPPORT.md"]},
            "files": {
                "README.md": {"sections": ["# "]},
                ".github/SUPPORT.md": {"sections": ["## 提问渠道"]},
            },
            "collections": {"docs/adr/*.md": {"level": "fail", "sections": ["## 背景", "## 决策"]}},
        }))
        self.write("README.md", "# P\n")
        self.write("docs/adr/001-a.md", "# ADR-001\n\n## 背景\n")
        self.git("init")
        self.git("add", "README.md", "checks.json", "docs/adr/001-a.md")
        self.git("-c", "user.email=a@b.c", "-c", "user.name=t", "commit", "-m", "init")

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=str(self.root), capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config_path), *args],
            capture_output=True, encoding="utf-8",
        )

    def test_staged_checks_index_content_not_worktree(self):
        self.write("docs/adr/001-a.md", "# ADR-001\n\n补充。\n")
        self.git("add", "docs/adr/001-a.md")
        self.write("docs/adr/001-a.md", "# ADR-001\n\n## 背景\n\n## 决策\n")
        result = self.check_project("--staged")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  missing section in docs/adr/001-a.md", result.stdout)

    def test_community_stage_fails_when_file_missing_from_index(self):
        result = self.check_project("-stage", "community", "--staged")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("missing file (not in git index): .github/SUPPORT.md", result.stdout)


class StagedIndexSourceTests(unittest.TestCase):
    """--staged must scan the index, even when the worktree no longer matches it."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "collections": {
                "docs/adr/*.md": {"level": "warn", "touchedLevel": "fail", "sections": ["## 背景", "## 决策"]},
            },
        }))
        self.write("README.md", "# Project\n")
        self.git("init")
        self.git("add", "README.md", "checks.json")
        self.git("-c", "user.email=a@b.c", "-c", "user.name=t", "commit", "-m", "init")

    def git(self, *args):
        result = subprocess.run(
            ["git", *args], cwd=str(self.root), capture_output=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config), *args],
            capture_output=True, encoding="utf-8",
        )

    def test_staged_strict_placeholder_uses_index_content(self):
        self.write("README.md", "# Project\n\n<!-- fill -->\n")
        self.git("add", "README.md")
        self.write("README.md", "# Project\n")

        result = self.check_project("--staged", "--strict")

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  unfilled placeholder x1 in README.md", result.stdout)

    def test_staged_adr_deleted_from_worktree_is_still_checked(self):
        adr = self.write("docs/adr/001-a.md", "# ADR-001\n\n## 背景\n")
        self.git("add", "docs/adr/001-a.md")
        adr.unlink()

        result = self.check_project("--staged")

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL  missing section in docs/adr/001-a.md: ## 决策", result.stdout)

    def test_staged_plan_and_lessons_keep_index_findings_when_worktree_files_vanish(self):
        # The planning handoff and the lessons check both decided "file exists"
        # from the worktree while reading content from the index.  Deleting the
        # worktree copies must leave both findings untouched.
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "lifecycle": {"drift": "warn", "next": "fail"},
            "lessons": {
                "file": "AGENTS.md",
                "section": "## 已踩的坑",
                "maxItems": 10,
                "level": "warn",
                "touchedLevel": "fail",
            },
        }))
        self.write("AGENTS.md", "# A\n\n## 已踩的坑\n- 现象A -> 规则A（补充）\n")
        self.write("docs/plan.md", (
            "## 当前里程碑\n\n### 本期范围\n\n"
            "| 可独立提交的改动 | 如何验证 | 状态 |\n|---|---|---|\n"
            "| 改动0 | 验证0 | 完成 |\n\n"
            "### 完成定义（DoD）\n\n- 全部通过\n"
        ))
        self.git("add", "checks.json", "AGENTS.md", "docs/plan.md")

        present = self.check_project("--staged", "--strict")
        self.assertEqual(present.returncode, 1, present.stdout + present.stderr)
        self.assertIn("FAIL  planning handoff", present.stdout)
        self.assertIn("FAIL  AGENTS.md", present.stdout)

        (self.root / "AGENTS.md").unlink()
        (self.root / "docs" / "plan.md").unlink()
        absent = self.check_project("--staged", "--strict")

        self.assertEqual(absent.returncode, 1, absent.stdout + absent.stderr)
        self.assertIn("FAIL  planning handoff", absent.stdout)
        self.assertIn("FAIL  AGENTS.md", absent.stdout)
        self.assertEqual(
            [line for line in present.stdout.splitlines() if line.startswith("FAIL")],
            [line for line in absent.stdout.splitlines() if line.startswith("FAIL")],
        )

    def test_staged_link_to_a_directory_with_indexed_files_is_published(self):
        # Existence and "was it shipped" must share one index query: a link to
        # docs/history/ whose files are staged is neither broken nor unindexed.
        self.write("README.md", "# Project\n\n[历史](docs/history/)\n")
        self.write("docs/history/001-note.md", "# Note\n")
        self.git("add", "README.md")
        self.git("add", "-f", "docs/history/001-note.md")

        result = self.check_project("--staged")

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("WARN", result.stdout)
        self.assertIn("ok    relative links resolve", result.stdout)
        self.assertIn("ok    no published file links into unindexed paths", result.stdout)


class CollectionGlobScopeTests(unittest.TestCase):
    """A collection pattern is anchored like Path.glob: ``*`` stays in one directory."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "collections": {
                "docs/adr/*.md": {"level": "fail", "sections": ["## 背景", "## 决策"]},
            },
        }))
        self.write("README.md", "# P\n")
        self.write("docs/adr/001-a.md", "# ADR-001\n\n## 背景\n\n## 决策\n")
        self.write("docs/adr/archive/old.md", "# Old\n\n## 背景\n")
        self.write(".gitignore", "docs/\n")
        self.git("init")
        self.git("add", "README.md", "checks.json", ".gitignore")
        self.git("add", "-f", "docs/adr/001-a.md", "docs/adr/archive/old.md")

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=str(self.root), capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config), *args],
            capture_output=True, encoding="utf-8",
        )

    def test_staged_collection_glob_does_not_match_nested_directories(self):
        result = self.check_project("--staged")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("missing section in docs/adr/archive/old.md", result.stdout)
        self.assertIn("ok    collections: docs/adr/*.md", result.stdout)

    def test_local_collection_glob_does_not_match_nested_directories(self):
        result = self.check_project()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("missing section in docs/adr/archive/old.md", result.stdout)
        self.assertIn("ok    collections: docs/adr/*.md", result.stdout)

    def test_staged_and_local_collection_glob_agree_on_name_case(self):
        # Path.glob compares names the way os.path.normcase does per platform;
        # the staged matcher used case-sensitive fnmatchcase, so sample.MD was
        # silently skipped in --staged mode but flagged in local mode.
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"]},
            "files": {"README.md": {"sections": ["# "]}},
            "collections": {
                "docs/history/*.md": {
                    "level": "warn",
                    "touchedLevel": "fail",
                    "sections": ["## 达成情况"],
                },
            },
        }))
        self.write("docs/history/sample.MD", "# sample\n")
        self.git("add", "-f", "docs/history/sample.MD")

        local = self.check_project()
        staged = self.check_project("--staged")

        problem = "missing section in docs/history/sample.MD"
        self.assertEqual(local.returncode, staged.returncode, local.stdout + staged.stdout)
        self.assertEqual(problem in local.stdout, problem in staged.stdout)
        if sys.platform.startswith("win"):
            self.assertEqual(local.returncode, 1, local.stdout + local.stderr)
            self.assertIn(problem, local.stdout)


class CommunityPublishedScopeTests(unittest.TestCase):
    """The community stage must not silently skip files the published scope hides."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.config = self.write("checks.json", json.dumps({
            "stages": {"founding": ["README.md"], "community": [".github/SUPPORT.md"]},
            "files": {
                "README.md": {"sections": ["# "]},
                ".github/SUPPORT.md": {"sections": ["## 提问渠道"]},
            },
        }))
        self.write("README.md", "# P\n")
        self.write(".github/SUPPORT.md", "## 提问渠道\n")
        self.write(".gitignore", ".github/\n")
        self.git("init")
        self.git("add", "README.md", "checks.json", ".gitignore")

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=str(self.root), capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def write(self, relative_path, text):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def check_project(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "-root", str(self.root), "-config", str(self.config), *args],
            capture_output=True, encoding="utf-8",
        )

    def test_community_stage_reports_files_outside_the_published_scope(self):
        hidden = self.check_project("-stage", "community", "--published", "--strict")
        self.assertEqual(hidden.returncode, 1, hidden.stdout + hidden.stderr)
        self.assertIn("FAIL  missing file (not published): .github/SUPPORT.md", hidden.stdout)

        local = self.check_project("-stage", "community")
        self.assertEqual(local.returncode, 0, local.stdout + local.stderr)
        self.assertIn("ok    sections: .github/SUPPORT.md", local.stdout)

        self.write(".gitignore", "# publish everything\n")
        visible = self.check_project("-stage", "community", "--published", "--strict")
        self.assertEqual(visible.returncode, 0, visible.stdout + visible.stderr)
        self.assertIn("ok    sections: .github/SUPPORT.md", visible.stdout)


if __name__ == "__main__":
    unittest.main()
