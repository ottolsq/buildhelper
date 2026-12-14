#!/usr/bin/env python3
"""Validate a project's documentation set.

Checks required files, required sections, page-length warnings, relative links,
ADR numbering and leftover template placeholders. Rules live in
``references/checks.json`` next to this script, so the script carries no project
knowledge.

Stages are cumulative: ``milestone`` also requires everything ``founding``
requires, ``release`` requires all three.

Exit codes
    0  clean (warnings allowed)
    1  findings: at least one FAIL
    2  usage or configuration error: never a traceback

Runs on Windows, macOS and Linux with the Python 3.8+ standard library only.
"""

import argparse
import difflib
import fnmatch
import json
import math
import os
import re
from decimal import Decimal, InvalidOperation, localcontext
from fractions import Fraction
import subprocess
import sys
from pathlib import Path, PurePosixPath

SKIP_DIRS = {".git", "node_modules", ".dsh", ".agents", ".venv", "dist", "build", "__pycache__"}
LINK_RE = re.compile(r"\[[^\]]*\]\(\s*<?([^)>\s]+)")
INLINE_CODE_RE = re.compile(r"`[^`\r\n]*`")
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
COMMENT_START_RE = re.compile(r"^ {0,3}<!--")
HEADING_RE = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*)$")
HEADING_END_RE = re.compile(r"(?:^|[ \t]+)#+[ \t]*$")
ADR_NAME_RE = re.compile(r"^(\d{3})-")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
DATED_NAME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[-_]")
DESIGN_NAME_RE = re.compile(r"(?:^|[-_])design\.md$|^design\.md$")
OVERVIEW_NAME_RE = re.compile(r"(?:^|[-_])(?:modules?|overview)\.md$")
PROCESS_DIRS = {"superpowers", "plans", "specs", "drafts", "scratch", "tmp", "temp", "old", "wip"}
ARCHIVE_DIRS = {"adr", "history", "postmortems"}
CORE_ROLES = {
    "README.md": "entry",
    "AGENTS.md": "agent",
    "CHANGELOG.md": "changes",
    "docs/goal.md": "goal",
    "docs/architecture.md": "architecture",
    "docs/plan.md": "plan",
    "docs/test-records.md": "records",
}

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2


class ConfigError(Exception):
    pass


class Report:
    def __init__(self):
        self.failures = 0
        self.warnings = 0
        self.skips = 0
        self.length_policy_noted = False

    def fail(self, message):
        print("FAIL  " + message)
        self.failures += 1

    def warn(self, message):
        print("WARN  " + message)
        self.warnings += 1

    def skip(self, subject, category, reason):
        """A check that did not run, or could not decide, is not a pass."""
        print("skip  {0} ({1}): {2}".format(subject, category, reason))
        self.skips += 1

    def ok(self, message):
        print("ok    " + message)


def read_text(path):
    """Decode a file without ever raising: utf-8 first, then gb18030, then latin-1."""
    data = Path(path).read_bytes()
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def content_text(root, name, staged_index):
    """Read the version under test: the git index in --staged mode, otherwise the worktree."""
    if staged_index is None:
        return read_text(root / name)
    top, prefix = repo_location(root)
    relative = prefix + "/" + name if prefix else name
    try:
        result = subprocess.run(
            ["git", "-C", str(top), "show", ":" + relative],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
    except (OSError, ValueError):
        raise ConfigError("--staged needs git on PATH: show failed")
    if result.returncode != 0:
        raise ConfigError("git show failed for " + name)
    data = result.stdout
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def make_reader(root, index):
    """Return ``read(name)`` for the version under test.

    ``--staged`` reads ``git show :<path>`` so the index decides what is
    checked, even when the worktree already differs; otherwise the worktree is
    read.  Results are cached per path so one document is read once per run.
    """
    if index is None:
        return lambda name: read_text(root / name)
    cache = {}

    def read(name):
        if name not in cache:
            cache[name] = content_text(root, name, index)
        return cache[name]

    return read


def file_exists(root, name, index):
    """Whether ``name`` exists in the version under test: the index in ``--staged`` mode."""
    if index is not None:
        return name in index
    return (root / name).is_file()


KNOWN_TOP_LEVEL = {
    "placeholderMarker", "extends", "requiredFiles", "stages", "files",
    "budgets", "lifecycle", "alternatives", "scopes", "secrets",
    "collections", "lessons", "skill", "length",
}
KNOWN_FILE_RULE = {"sections", "maxLines", "checkIfPresent"}
KNOWN_LIFECYCLE = {"drift", "next", "scopeHeading", "nextHeading", "codeExtensions", "doneValues"}
KNOWN_SECRETS = {"enabled", "rules", "allow"}
KNOWN_SECRET_RULE = {"name", "pattern", "valueGroup"}
KNOWN_SCOPE_RULE = {"match", "allow"}
KNOWN_COLLECTION_RULE = {"level", "touchedLevel", "sections", "maxLines"}
KNOWN_LESSONS = {"file", "section", "maxItems", "level", "touchedLevel"}
KNOWN_SKILL = {"maxSkillBytes", "descriptionMaxChars"}
KNOWN_LENGTH = {"level", "tolerance", "countBlankLines"}


def _config_float(text):
    """Parse a config float exactly when possible.

    ``Decimal`` keeps the digits the file wrote, but it rejects exponents beyond
    its limits.  Such a value becomes ``inf``/``nan`` instead, so ``length``
    validation reports it against its own key and ignored metadata stays ignored.
    """
    try:
        return Decimal(text)
    except InvalidOperation:
        return float(text)


def layer_configs(config_path, seen=None):
    """Return every raw config layer, base first, without merging.

    Validation runs per layer so a diagnostic can name the file that actually
    contains a key; merging first would lose that provenance.
    """
    path = Path(config_path).resolve()
    seen = set(seen or ())
    if path in seen:
        raise ConfigError("config extends loop at {0}".format(path))
    seen.add(path)
    try:
        settings = json.loads(read_text(path), parse_float=_config_float)
    except (json.JSONDecodeError, ValueError) as exc:
        raise ConfigError("invalid JSON in {0}: {1}".format(path, exc))
    if not isinstance(settings, dict):
        raise ConfigError("config must be a JSON object: " + str(path))
    layers = []
    base = settings.get("extends")
    if base is not None and not isinstance(base, str):
        raise ConfigError("{0}: extends must be a string".format(path))
    if base:
        base_path = (path.parent / base).resolve()
        if not base_path.is_file():
            raise ConfigError(
                "config extends missing file: {0} (from {1}); extends paths resolve from the config file's own directory".format(
                    base_path, path))
        layers.extend(layer_configs(base_path, seen))
    layers.append((path, settings))
    return layers


def load_config_file(config_path, seen=None):
    """Read a config, merging ``extends`` so a project can override only what differs.

    ``files`` entries merge per file and ``stages`` per stage, so a project can
    replace one required file without repeating the rest of the stage list.
    Other keys replace the inherited value.
    """
    settings = {}
    for path, layer in layer_configs(config_path, seen):
        merged = dict(settings)
        for key, value in layer.items():
            if key != "extends":
                merged[key] = value
        parent_files = settings.get("files")
        base_files = dict(parent_files) if isinstance(parent_files, dict) else {}
        for name, rule in (layer.get("files") or {}).items() if isinstance(layer.get("files"), dict) else ():
            combined = dict(base_files.get(name) or {})
            combined.update(rule or {})
            base_files[name] = combined
        if "files" in layer:
            merged["files"] = base_files
        parent_stages = settings.get("stages")
        base_stages = dict(parent_stages) if isinstance(parent_stages, dict) else {}
        for stage, required in (layer.get("stages") or {}).items() if isinstance(layer.get("stages"), dict) else ():
            base_stages[stage] = required
        if "stages" in layer:
            merged["stages"] = base_stages
        settings = merged
    return settings


def _is_non_negative_int(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_non_negative_int_or_none(value):
    return value is None or _is_non_negative_int(value)


def _is_non_negative_number(value):
    return isinstance(value, (int, float, Decimal)) and not isinstance(value, bool) and value >= 0


def _is_finite_non_negative_number(value):
    """Tolerance must survive ``float()``: a huge int would raise OverflowError later."""
    if not _is_non_negative_number(value):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


def _is_str_list(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _is_str_or_str_list(value):
    return isinstance(value, str) or _is_str_list(value)


def _is_sections(value):
    """Required sections: a list whose items are a heading or equivalent headings."""
    if not isinstance(value, list):
        return False
    for item in value:
        if isinstance(item, str):
            continue
        if isinstance(item, list) and all(isinstance(alternative, str) for alternative in item):
            continue
        return False
    return True


def _config_error(path, key_path, expected):
    raise ConfigError("{0}: {1} must be {2}".format(path, key_path, expected))


def _config_object(value, path, key_path):
    if not isinstance(value, dict):
        _config_error(path, key_path, "a JSON object")
    return value


def _config_str_list(value, path, key_path):
    if not _is_str_list(value):
        _config_error(path, key_path, "an array of strings")


def _config_unknown_keys(path, raw, known, prefix, report, strict):
    for key in sorted(raw):
        if str(key).startswith("_"):
            continue
        if key in known:
            continue
        key_path = prefix + str(key)
        suggestion = difflib.get_close_matches(str(key), sorted(known), n=1)
        hint = "; did you mean {0}?".format(suggestion[0]) if suggestion else ""
        message = "unknown config key: {0} (in {1}){2}".format(key_path, path, hint)
        if strict:
            report.fail(message)
        else:
            report.warn(message)


def _validate_config_layer(path, raw, report, strict):
    _config_unknown_keys(path, raw, KNOWN_TOP_LEVEL, "", report, strict)
    if "extends" in raw and not isinstance(raw["extends"], str):
        _config_error(path, "extends", "a string")
    if "placeholderMarker" in raw and not isinstance(raw["placeholderMarker"], str):
        _config_error(path, "placeholderMarker", "a string")
    if "stages" in raw:
        stages = _config_object(raw["stages"], path, "stages")
        for stage, required in stages.items():
            if str(stage).startswith("_"):
                continue
            _config_str_list(required, path, "stages." + str(stage))
    if "files" in raw:
        files = _config_object(raw["files"], path, "files")
        for name, rule in files.items():
            if str(name).startswith("_"):
                continue
            key = "files." + str(name)
            rule = _config_object(rule, path, key)
            _config_unknown_keys(path, rule, KNOWN_FILE_RULE, key + ".", report, strict)
            if "sections" in rule and not _is_sections(rule["sections"]):
                _config_error(path, key + ".sections", "an array of section names (strings, or arrays of equivalent headings)")
            if "maxLines" in rule and not _is_non_negative_int_or_none(rule["maxLines"]):
                _config_error(path, key + ".maxLines", "a non-negative integer or null")
            if "checkIfPresent" in rule and not isinstance(rule["checkIfPresent"], bool):
                _config_error(path, key + ".checkIfPresent", "true or false")
    if "requiredFiles" in raw:
        legacy = _config_object(raw["requiredFiles"], path, "requiredFiles")
        for name, sections in legacy.items():
            if not _is_sections(sections):
                _config_error(path, "requiredFiles." + str(name),
                              "an array of section names (strings, or arrays of equivalent headings)")
    if "budgets" in raw:
        budgets = _config_object(raw["budgets"], path, "budgets")
        for name, value in budgets.items():
            if str(name).startswith("_"):
                continue
            if not _is_non_negative_int(value):
                _config_error(path, "budgets." + str(name), "a non-negative integer")
    if "length" in raw:
        length = _config_object(raw["length"], path, "length")
        _config_unknown_keys(path, length, KNOWN_LENGTH, "length.", report, strict)
        if "level" in length and not isinstance(length["level"], str):
            _config_error(path, "length.level", "a string")
        if "tolerance" in length and not _is_finite_non_negative_number(length["tolerance"]):
            _config_error(path, "length.tolerance", "a non-negative finite number")
        if "countBlankLines" in length and not isinstance(length["countBlankLines"], bool):
            _config_error(path, "length.countBlankLines", "true or false")
    if "lifecycle" in raw:
        lifecycle = _config_object(raw["lifecycle"], path, "lifecycle")
        _config_unknown_keys(path, lifecycle, KNOWN_LIFECYCLE, "lifecycle.", report, strict)
        for key in ("drift", "next"):
            if key in lifecycle and not isinstance(lifecycle[key], str):
                _config_error(path, "lifecycle." + key, "a string")
        for key in ("scopeHeading", "nextHeading"):
            if key in lifecycle and not _is_str_or_str_list(lifecycle[key]):
                _config_error(path, "lifecycle." + key, "a string or an array of strings")
        for key in ("codeExtensions", "doneValues"):
            if key in lifecycle:
                _config_str_list(lifecycle[key], path, "lifecycle." + key)
    if "alternatives" in raw:
        alternatives = _config_object(raw["alternatives"], path, "alternatives")
        for name, candidates in alternatives.items():
            if str(name).startswith("_"):
                continue
            _config_str_list(candidates, path, "alternatives." + str(name))
    if "scopes" in raw:
        scopes = _config_object(raw["scopes"], path, "scopes")
        for name, rule in scopes.items():
            if str(name).startswith("_"):
                continue
            key = "scopes." + str(name)
            rule = _config_object(rule, path, key)
            _config_unknown_keys(path, rule, KNOWN_SCOPE_RULE, key + ".", report, strict)
            for field in ("match", "allow"):
                if field in rule:
                    _config_str_list(rule[field], path, key + "." + field)
    if "secrets" in raw:
        secrets = _config_object(raw["secrets"], path, "secrets")
        _config_unknown_keys(path, secrets, KNOWN_SECRETS, "secrets.", report, strict)
        if "enabled" in secrets and not isinstance(secrets["enabled"], bool):
            _config_error(path, "secrets.enabled", "true or false")
        if "allow" in secrets and not isinstance(secrets["allow"], str):
            _config_error(path, "secrets.allow", "a string")
        if "rules" in secrets:
            if not isinstance(secrets["rules"], list):
                _config_error(path, "secrets.rules", "an array of objects")
            for index, rule in enumerate(secrets["rules"]):
                key = "secrets.rules[{0}]".format(index)
                rule = _config_object(rule, path, key)
                _config_unknown_keys(path, rule, KNOWN_SECRET_RULE, key + ".", report, strict)
                for field in ("name", "pattern"):
                    if field in rule and not isinstance(rule[field], str):
                        _config_error(path, "secrets.rules[{0}].{1}".format(index, field), "a string")
                if "valueGroup" in rule and not _is_non_negative_int(rule["valueGroup"]):
                    _config_error(path, "secrets.rules[{0}].valueGroup".format(index), "a non-negative integer")
    if "collections" in raw:
        collections = _config_object(raw["collections"], path, "collections")
        for pattern, rule in collections.items():
            if str(pattern).startswith("_"):
                continue
            key = "collections." + str(pattern)
            rule = _config_object(rule, path, key)
            _config_unknown_keys(path, rule, KNOWN_COLLECTION_RULE, key + ".", report, strict)
            for field in ("level", "touchedLevel"):
                if field in rule and not isinstance(rule[field], str):
                    _config_error(path, key + "." + field, "a string")
            if "sections" in rule and not _is_sections(rule["sections"]):
                _config_error(path, key + ".sections", "an array of section names (strings, or arrays of equivalent headings)")
            if "maxLines" in rule and not _is_non_negative_int_or_none(rule["maxLines"]):
                _config_error(path, key + ".maxLines", "a non-negative integer or null")
    if "lessons" in raw:
        lessons = _config_object(raw["lessons"], path, "lessons")
        _config_unknown_keys(path, lessons, KNOWN_LESSONS, "lessons.", report, strict)
        for field in ("file", "section", "level", "touchedLevel"):
            if field in lessons and not isinstance(lessons[field], str):
                _config_error(path, "lessons." + field, "a string")
        if "maxItems" in lessons and not _is_non_negative_int(lessons["maxItems"]):
            _config_error(path, "lessons.maxItems", "a non-negative integer")
    if "skill" in raw:
        skill = _config_object(raw["skill"], path, "skill")
        _config_unknown_keys(path, skill, KNOWN_SKILL, "skill.", report, strict)
        for field in ("maxSkillBytes", "descriptionMaxChars"):
            if field in skill and not _is_non_negative_int(skill[field]):
                _config_error(path, "skill." + field, "a non-negative integer")


def validate_config(config_path, report, strict):
    """Validate every config layer before merge; unknown keys are findings, not ignores."""
    for path, raw in layer_configs(config_path):
        _validate_config_layer(path, raw, report, strict)


def load_rules(config_path):
    settings = load_config_file(config_path)

    stages = settings.get("stages")
    files = settings.get("files")
    if isinstance(files, dict) and files:
        if not stages:
            required = [name for name, rule in files.items() if not (rule or {}).get("checkIfPresent")]
            stages = {"founding": sorted(required)}
        return settings, stages, files

    legacy = settings.get("requiredFiles")
    if isinstance(legacy, dict) and legacy:
        files = {}
        for name, sections in legacy.items():
            files[name] = {"sections": sections or [], "maxLines": None}
        return settings, {"founding": sorted(files)}, files

    raise ConfigError("config has neither 'stages'+'files' nor 'requiredFiles': " + str(config_path))


def required_files(stages, stage):
    order = list(stages)
    if stage not in stages:
        raise ConfigError("unknown stage {0!r}; known: {1}".format(stage, ", ".join(order)))
    names = []
    for current in order[: order.index(stage) + 1]:
        for name in stages[current]:
            if name not in names:
                names.append(name)
    return names


def load_gitignore(root):
    """Read the target's .gitignore into (pattern, dir_only, anchored) rules.

    A leading or internal slash anchors a rule at the root; a trailing slash
    makes it directory-only. ``*`` and ``?`` match within one path component.
    Negations (``!pattern``) and recursive ``**`` matching are not supported.
    """
    path = Path(root) / ".gitignore"
    if not path.is_file():
        return []
    rules = []
    for line in read_text(path).splitlines():
        item = line.strip()
        if not item or item.startswith("#") or item.startswith("!"):
            continue
        dir_only = item.endswith("/")
        item = item.rstrip("/")
        anchored = "/" in item
        item = item.lstrip("/")
        if item:
            rules.append((item, dir_only, anchored))
    return rules


def is_ignored(relative_path, rules):
    if not rules:
        return False
    parts = relative_path.split("/")
    for pattern, dir_only, anchored in rules:
        candidates = parts[:-1] if dir_only else parts
        if anchored:
            pattern_parts = pattern.split("/")
            if len(pattern_parts) <= len(candidates) and all(
                fnmatch.fnmatchcase(name, part_pattern)
                for name, part_pattern in zip(candidates, pattern_parts)
            ):
                return True
        elif any(fnmatch.fnmatchcase(name, pattern) for name in candidates):
            return True
    return False


def mask_fenced(text):
    """Blank out fenced code blocks, keeping line numbers.

    Example links and template markers live inside fences on purpose: they are
    illustrations, not real links or unfilled placeholders.
    """
    out = []
    fence = ""
    for line in text.splitlines(True):
        match = FENCE_RE.match(line.rstrip("\r\n"))
        if fence:
            if match and match.group(1).startswith(fence) and not match.group(2).strip(" \t"):
                fence = ""
            out.append(re.sub(r"[^\r\n]", " ", line))
            continue
        if match and (match.group(1).startswith("~") or "`" not in match.group(2)):
            fence = match.group(1)
            out.append(re.sub(r"[^\r\n]", " ", line))
            continue
        out.append(line)
    return "".join(out)


def repo_location(root):
    """Return (repository top, ``root`` prefix inside it) for the git work tree."""
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
    except (OSError, ValueError):
        raise ConfigError("--staged needs git on PATH: rev-parse --show-toplevel failed")
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ConfigError("--staged needs a git work tree at {0}: {1}".format(
            root, detail[-1] if detail else result.returncode))
    top = Path(result.stdout.decode("utf-8", "replace").strip()).resolve()
    here = Path(root).resolve()
    if os.path.normcase(str(top)) == os.path.normcase(str(here)):
        return top, ""
    prefix = os.path.relpath(str(here), str(top))
    if prefix.startswith(".."):
        raise ConfigError("-root is not inside its git work tree: {0}".format(root))
    return top, prefix.replace("\\", "/")


def git_paths(top, args, what, prefix=""):
    """Run a command at the repository top and keep only paths under ``prefix``."""
    try:
        result = subprocess.run(
            ["git", "-C", str(top)] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
    except (OSError, ValueError):
        raise ConfigError("--staged needs git on PATH: " + what)
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ConfigError("--staged git {0}: {1}".format(what, detail[-1] if detail else result.returncode))
    paths = []
    for item in result.stdout.split(b"\0"):
        if not item:
            continue
        path = item.decode("utf-8", "replace").replace("\\", "/")
        if prefix:
            if not path.startswith(prefix + "/"):
                continue
            path = path[len(prefix) + 1:]
        paths.append(path)
    return paths


def index_paths(root):
    """Files in the git index: what a commit made now would contain."""
    top, prefix = repo_location(root)
    return set(git_paths(top, ["ls-files", "-z"], "ls-files failed", prefix=prefix))


def worktree_changes(root):
    """Tracked files whose worktree content differs from the index."""
    top, prefix = repo_location(root)
    return sorted(git_paths(top, ["diff", "--name-only", "-z"], "diff failed", prefix=prefix))


def under_roots(relative_posix, roots):
    return any(relative_posix == root or relative_posix.startswith(root + "/") for root in roots)


def collect_markdown(root, material_root, ignore_rules, scan_ignored_roots=()):
    """Return (files to scan, gitignored paths skipped).

    Local mode still reads documentation that the project keeps out of git (its
    ``docs/`` tree): the required files decide which ignored directory is the
    local document set, so build outputs and archived studies stay out.
    """
    files = []
    skipped = []
    for path in sorted(root.rglob("*.md")):
        if not path.is_file():
            continue
        try:
            rel = path.relative_to(root)
        except ValueError:
            continue
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        posix = rel.as_posix()
        if is_ignored(posix, ignore_rules) and not under_roots(posix, scan_ignored_roots):
            skipped.append(posix)
            continue
        try:
            if material_root is not None and material_root in path.resolve().parents:
                continue
        except OSError:
            continue
        files.append(path)
    return files, skipped


def is_markdown(name):
    """True if the last path component matches ``*.md`` the way ``Path.glob`` does here."""
    return fnmatch.fnmatch(name.rsplit("/", 1)[-1], "*.md")


def glob_matches(relative_path, pattern):
    """Match a root-relative posix path against a root-relative glob.

    Mirrors ``Path.glob`` on the project root: ``*`` never crosses a ``/``
    (``docs/adr/*.md`` does not match ``docs/adr/archive/old.md``) and ``**``
    spans directories.  Name comparison goes through ``os.path.normcase`` like
    ``Path.glob`` does per platform, so ``sample.MD`` matches ``*.md`` on
    Windows in ``--staged`` mode exactly as the worktree scan does.
    """
    path_parts = PurePosixPath(relative_path).parts
    pattern_parts = PurePosixPath(pattern).parts

    def match_from(path_index, part_index):
        if part_index == len(pattern_parts):
            return path_index == len(path_parts)
        part = pattern_parts[part_index]
        if part == "**":
            return any(match_from(next_path, part_index + 1)
                       for next_path in range(path_index, len(path_parts) + 1))
        if path_index == len(path_parts):
            return False
        name = os.path.normcase(path_parts[path_index])
        return fnmatch.fnmatchcase(name, os.path.normcase(part)) and match_from(path_index + 1, part_index + 1)

    return match_from(0, 0)


def collect_indexed_markdown(root, index, material_root):
    """Return markdown paths from the git index, not from the worktree.

    ``--staged`` must scan what a commit made now would contain, so a file that
    is indexed but already deleted from the worktree is still checked.
    """
    files = []
    for name in sorted(index):
        if not is_markdown(name):
            continue
        if any(part in SKIP_DIRS for part in name.split("/")):
            continue
        path = root / name
        try:
            if material_root is not None and material_root in path.resolve().parents:
                continue
        except OSError:
            continue
        files.append(path)
    return files


def markdown_headings(text):
    headings = set()
    active_fence = ""
    in_comment = False
    for line in text.splitlines():
        if in_comment:
            in_comment = "-->" not in line
            continue

        fence = FENCE_RE.match(line)
        if active_fence:
            if fence and fence[1].startswith(active_fence) and not fence[2].strip(" \t"):
                active_fence = ""
            continue
        if fence and (fence[1].startswith("~") or "`" not in fence[2]):
            active_fence = fence[1]
            continue
        if COMMENT_START_RE.match(line):
            in_comment = "-->" not in line
            continue

        heading = HEADING_RE.match(line)
        if heading:
            title = HEADING_END_RE.sub("", heading[2]).strip()
            if title:
                prefix = heading[1] + " "
                headings.update((prefix, prefix + title))
    return headings


def existing_alternatives(root, name, settings, in_scope, index=None):
    """Documents in the current file scope that may stand in for a default file."""
    mapping = settings.get("alternatives") or {}
    if not isinstance(mapping, dict):
        return []
    return [item for item in mapping.get(name) or [] if in_scope(item) and file_exists(root, item, index)]


def section_ok(section, headings):
    """A required section may be a string or a list of equivalent headings."""
    if isinstance(section, (list, tuple)):
        return any(alternative in headings for alternative in section)
    return section in headings


def section_label(section):
    if isinstance(section, (list, tuple)):
        return " / ".join(str(item) for item in section)
    return str(section)


LENGTH_KEYS = ("level", "tolerance", "countBlankLines")


def resolve_length_policy(settings):
    """Return the explicit length policy, or ``None`` when the config has none.

    There is deliberately no built-in default: a policy that also lives in the
    script is a second rule source that a project config cannot override or even
    see (ADR-006).  A config that sets ``maxLines`` must state all three keys, so
    "how long is too long" is answered in exactly one file.
    """
    raw = settings.get("length")
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ConfigError("length must be a JSON object")
    missing = [key for key in LENGTH_KEYS if key not in raw]
    if missing:
        raise ConfigError(
            "length must define level, tolerance and countBlankLines (missing: {0})".format(
                ", ".join(missing)))
    return {key: raw[key] for key in LENGTH_KEYS}


def _check_budget_value(limit, where):
    """An active rule must state a real budget; ``_``-prefixed rules skip config
    validation, so the same guard has to run where the rule is applied."""
    if limit is None:
        return
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise ConfigError("{0}.maxLines must be a non-negative integer or null".format(where))


def _tolerance_is_below_one_line(tolerance, limit):
    """True when ``limit * (1 + tolerance)`` cannot reach ``limit + 1``.

    Computed at the exact working precision of the operands, so the shortcut
    itself never rounds: a tolerance of 1/6 for maxLines 6 must not take the
    shortcut, while 1e-1000000 must, without building a million-digit integer.
    """
    if isinstance(tolerance, bool):
        tolerance = 0
    if isinstance(tolerance, int):
        tol = Decimal(tolerance)
    elif isinstance(tolerance, Decimal):
        tol = tolerance
    else:
        tol = Decimal(str(tolerance))
    digits = len(tol.as_tuple().digits) + len(str(limit)) + 2
    with localcontext() as context:
        context.prec = digits
        return tol * Decimal(limit) < 1


def counted_lines(text, count_blank):
    lines = text.splitlines()
    if count_blank:
        return len(lines)
    return sum(1 for line in lines if line.strip())


def report_length(report, name, text, limit, rule, strict):
    """Report an over-length document; stays quiet inside the tolerance band.

    A budget that shows up in every run becomes a number to hit, and the cheapest
    way to hit it is to delete the prose that made the document useful.  So the
    check is advisory by default: it speaks only once the file is clearly over,
    and what it says is where the content should go instead of what to cut.
    Returns True when it reported a failure or a warning.
    """
    if not isinstance(limit, int) or limit <= 0:
        return False
    if rule is None:
        # A rule with a budget but no policy: do not invent a default.  Raise
        # only when a real document reaches this point, so metadata keys and
        # rules outside the current scope never demand a policy.
        if strict:
            raise ConfigError(
                "--strict needs a length policy: add a \"length\" section with level, "
                "tolerance and countBlankLines")
        if not report.length_policy_noted:
            report.skip("length", "unverified",
                        "config sets maxLines without a length section; over-length checks did not run")
            report.length_policy_noted = True
        return False
    count_blank = bool(rule.get("countBlankLines"))
    lines = counted_lines(text, count_blank)
    kind = "lines" if count_blank else "non-blank lines"
    if strict:
        if lines > limit:
            report.fail("length {0}/{1} {2} in {3} (--strict)".format(lines, limit, kind, name))
            return True
        return False
    # The band is inclusive.  Float arithmetic makes 100 * 1.15 come out as
    # 114.99999999999999, so a file sitting exactly on 115 lines would warn;
    # Decimal(str(...)) gives the decimal value the config wrote without
    # widening the band (an epsilon would accept 115 for 0.149999999995 too).
    tolerance = rule.get("tolerance", 0)
    try:
        tol = tolerance if isinstance(tolerance, Decimal) else Decimal(str(tolerance))
    except (InvalidOperation, ValueError):
        tol = Decimal(0)
    # A tolerance below 1/maxLines cannot move an integer cutoff: limit+1 lines
    # still exceed limit*(1+t).  Testing that first stops a tiny exponent from
    # expanding Fraction into an enormous denominator (e.g. 1e-1000000).
    if _tolerance_is_below_one_line(tol, limit):
        inside = lines <= limit
    else:
        try:
            inside = Fraction(lines) <= Fraction(limit) * (1 + Fraction(tol))
        except (ValueError, ZeroDivisionError):
            inside = lines <= limit
    if inside:
        return False
    message = "length {0}/{1} {2} in {3} (+{4}; advisory, split or relocate instead of cutting description)".format(
        lines, limit, kind, name, lines - limit)
    level = str(rule.get("level") or "warn").lower()
    if level == "fail":
        report.fail(message)
        return True
    if level == "note":
        print("note  " + message)
        return False
    report.warn(message)
    return True


def check_required(root, files, names, settings, report, in_scope, index, strict=False, length=None):
    if not names:
        report.warn("no files required by this stage")
        return
    for name in names:
        rule = files.get(name) or {}
        if not file_exists(root, name, index):
            report.fail("missing file: " + name)
            found = existing_alternatives(root, name, settings, in_scope, index)
            if found:
                print("note  {0} is missing; existing {1} may already cover it (reuse it via -config instead of creating a second document)".format(
                    name, ", ".join(found)))
            continue
        _check_budget_value(rule.get("maxLines"), "files." + name)
        text = content_text(root, name, index)
        sections = rule.get("sections") or []
        headings = markdown_headings(text) if sections else set()
        missing = [section for section in sections if not section_ok(section, headings)]
        if missing:
            report.fail("missing section in {0}: {1}".format(name, ", ".join(section_label(item) for item in missing)))
        else:
            report.ok("sections: " + name)

        report_length(report, name, text, rule.get("maxLines"), length, strict)


def warn_if_container(root, report):
    """A directory without a README but with nested repositories is a workspace, not a project."""
    if (root / "README.md").is_file():
        return
    try:
        nested = sorted(p.name for p in root.iterdir() if p.is_dir() and (p / ".git").exists())
    except OSError:
        return
    if nested:
        report.warn(
            "looks like a workspace container, not a project: {0} nested repo(s) here ({1}); rerun with -root pointing at one of them".format(
                len(nested), ", ".join(nested)
            )
        )


def index_has_path(indexed, relative_path):
    """Whether the index holds ``relative_path``; ``indexed`` is normcase-d.

    The single query shared by "does this link target exist" and "was this
    target shipped": a directory counts when the index holds files under it,
    so a link to a staged directory is neither broken nor unindexed.
    """
    name = os.path.normcase(relative_path.rstrip("/").replace("/", os.sep))
    if not name or name == ".":
        return True
    if name in indexed:
        return True
    return any(item.startswith(name + os.sep) for item in indexed)


def link_target_exists(candidate, root, index, indexed):
    """Whether a relative link target exists in the version under test.

    ``--staged`` resolves targets against the git index, like every other
    existence question in that mode: a target that is indexed but already
    deleted from the worktree resolves, and a directory counts when the index
    holds files under it.
    """
    if index is None:
        return candidate.exists()
    try:
        relative_path = candidate.resolve().relative_to(root).as_posix()
    except (ValueError, OSError):
        # Outside the project root the index cannot answer: keep the disk answer.
        return candidate.exists()
    return index_has_path(indexed, relative_path)


def check_links(root, files, report, read, unpublished=None, label="ignored path", clean_message="no published file links into ignored paths", index=None, indexed=None):
    root = Path(root).resolve()
    if indexed is None and index is not None:
        indexed = {os.path.normcase(name) for name in index}
    broken = 0
    leaked = 0
    for path in files:
        source_rel = relative(path, root)
        for target in LINK_RE.findall(mask_fenced(read(source_rel))):
            target = target.strip()
            if not target or SCHEME_RE.match(target):
                continue
            if target.startswith("#") or target.startswith("/"):
                continue
            clean = target.split("#", 1)[0].strip("<>")
            if not clean:
                continue
            candidate = path.parent / clean
            if not link_target_exists(candidate, root, index, indexed):
                broken += 1
                report.warn("broken link in {0}: {1}".format(source_rel, target))
                continue
            try:
                target_rel = candidate.resolve().relative_to(root).as_posix()
            except (ValueError, OSError):
                continue
            if unpublished is not None and unpublished(source_rel, target_rel):
                leaked += 1
                report.warn("published file {0} links to {1}: {2}".format(source_rel, label, target))
    if broken == 0:
        report.ok("relative links resolve")
    if leaked == 0:
        report.ok(clean_message)


def adr_files(root, ignore_rules, tracked=None):
    """Return ``(relative path, file name)`` for every ADR under docs/adr.

    ``tracked`` is the git index in ``--staged`` mode: the ADR list then comes
    from the index, so an ADR deleted from the worktree is still checked.
    """
    if tracked is not None:
        found = []
        for rel in sorted(tracked):
            parts = rel.split("/")
            if len(parts) != 3 or parts[0] != "docs" or parts[1] != "adr":
                continue
            if not is_markdown(parts[2]) or is_ignored(rel, ignore_rules):
                continue
            found.append((rel, parts[2]))
        return found
    adr_dir = root / "docs" / "adr"
    if not adr_dir.is_dir():
        return []
    found = []
    for path in sorted(adr_dir.glob("*.md")):
        rel = path.relative_to(root).as_posix()
        if is_ignored(rel, ignore_rules):
            continue
        found.append((rel, path.name))
    return found


def check_adr(root, ignore_rules, report, tracked=None):
    seen = {}
    for rel, name in adr_files(root, ignore_rules, tracked=tracked):
        match = ADR_NAME_RE.match(name)
        if not match:
            report.warn("adr without number: " + name)
            continue
        number = int(match.group(1))
        if number in seen:
            report.fail("duplicate adr number {0}: {1} and {2}".format(number, seen[number], name))
        else:
            seen[number] = name
    if not seen:
        return
    highest = max(seen)
    if highest != len(seen):
        report.warn("adr numbering has gaps: {0} file(s), highest number {1}".format(len(seen), highest))
    else:
        report.ok("adr numbering contiguous: {0} file(s)".format(len(seen)))


def check_placeholders(root, files, settings, strict, report, read):
    marker = settings.get("placeholderMarker") or "<!-- fill"
    hits = 0
    for path in files:
        source_rel = relative(path, root)
        body = INLINE_CODE_RE.sub("", mask_fenced(read(source_rel)))
        count = body.count(marker)
        if count <= 0:
            continue
        hits += count
        message = "unfilled placeholder x{0} in {1}".format(count, source_rel)
        if strict:
            report.fail(message)
        else:
            report.warn(message)
    if hits == 0:
        report.ok("no unfilled placeholders")


def relative(path, root):
    try:
        return str(path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return str(path)


def load_secret_rules(settings):
    section = settings.get("secrets") or {}
    if not section.get("enabled", True):
        return [], None
    allow = section.get("allow") or ""
    allow_re = None
    if allow:
        try:
            allow_re = re.compile(allow)
        except re.error as exc:
            raise ConfigError("invalid secrets allow pattern: {0}".format(exc))
    rules = []
    for item in section.get("rules") or []:
        pattern = item.get("pattern")
        name = item.get("name") or "secret"
        if not pattern:
            continue
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise ConfigError("invalid secrets rule {0!r}: {1}".format(name, exc))
        group = int(item.get("valueGroup", 0) or 0)
        if group > (regex.groups or 0):
            group = 0
        rules.append((name, regex, group))
    return rules, allow_re


def check_secrets(root, files, rules, allow_re, strict, report, read):
    """Report the location and rule name only; never echo the matched value."""
    if not rules:
        return
    hits = 0
    for path in files:
        source_rel = relative(path, root)
        for number, line in enumerate(read(source_rel).splitlines(), 1):
            for name, regex, group in rules:
                for match in regex.finditer(line):
                    value = match.group(group) if group else match.group(0)
                    if allow_re is not None and allow_re.search(value):
                        continue
                    hits += 1
                    message = "possible secret ({0}) at {1}:{2}".format(name, source_rel, number)
                    if strict:
                        report.fail(message)
                    else:
                        report.warn(message)
    if hits == 0:
        report.ok("no obvious secrets")
    print("note  secret scan: patterns only; git history and untracked files are not scanned; not exhaustive")


def alternative_roles(root, settings, in_scope, index=None):
    """Assign stand-ins the role of a default document absent from this scope."""
    roles = {}
    mapping = settings.get("alternatives") or {}
    if not isinstance(mapping, dict):
        return roles
    for name in mapping:
        if in_scope(name) and file_exists(root, name, index):
            continue
        role = CORE_ROLES.get(name, "core")
        for candidate in existing_alternatives(root, name, settings, in_scope, index):
            roles[candidate] = role
    return roles


def classify_document(relative_path, core_names, scopes, stand_in_roles=None):
    """Guess a document's role and the action that would consolidate it.

    The answer is a proposal for a human to confirm, never something the
    validator acts on: moving or deleting files is the user's decision.
    """
    name = relative_path.rsplit("/", 1)[-1]
    parts = relative_path.split("/")[:-1]
    if relative_path in core_names or relative_path in CORE_ROLES:
        return "keep", CORE_ROLES.get(relative_path, "core"), ""
    if stand_in_roles and relative_path in stand_in_roles:
        return "keep", stand_in_roles[relative_path], ""
    if "adr" in parts:
        return "keep", "decision", ""
    if "history" in parts or "postmortems" in parts:
        return "keep", "archive", ""
    if name.startswith("README"):
        return "keep", "entry", ""
    if name == "SKILL.md":
        return "keep", "skill", ""
    if name in ("AGENTS.md", "CLAUDE.md"):
        return "keep", "agent", ""
    if name.startswith("CHANGELOG"):
        return "keep", "changes", ""
    if name.startswith("INSTALL"):
        return "keep", "install", ""
    if name.startswith(("DEPLOY", "DEPLOYMENT")):
        return "keep", "ops", ""
    for role, rule in scopes.items():
        allow = [item.rstrip("/") for item in (rule.get("allow") or [])]
        if allow and under_roots(relative_path, allow):
            return "keep", role, ""
    for role, rule in scopes.items():
        patterns = rule.get("match") or []
        if not any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns):
            continue
        allow = [item.rstrip("/") for item in (rule.get("allow") or [])]
        if under_roots(relative_path, allow):
            return "keep", role, ""
        return "merge", role, allow[0] if allow else ""
    if any(part in PROCESS_DIRS for part in parts) or DATED_NAME_RE.match(name):
        return "archive", "process", "docs/history/"
    if DESIGN_NAME_RE.search(name) or OVERVIEW_NAME_RE.search(name):
        return "merge", "architecture", "docs/architecture.md"
    return "review", "other", ""


def inventory_report(root, markdown, settings, files, index, in_scope, read, scope_index=None):
    """Print one row per document: what it is, and what would consolidate it."""
    core_names = set(files)
    scopes = settings.get("scopes") or {}
    stand_in_roles = alternative_roles(root, settings, in_scope, scope_index)
    rows = []
    for path in markdown:
        rel = relative(path, root)
        action, role, target = classify_document(rel, core_names, scopes, stand_in_roles)
        if index is None:
            source = "?"
        else:
            source = "git" if rel in index else "local"
        rows.append((action, rel, role, len(read(rel).splitlines()), target, source))
    order = {"merge": 0, "archive": 1, "review": 2, "keep": 3}
    rows.sort(key=lambda row: (order.get(row[0], 9), row[1]))
    counts = {}
    for row in rows:
        counts[row[0]] = counts.get(row[0], 0) + 1
    summary = ", ".join(
        "{0} {1}".format(counts[key], key) for key in ("keep", "merge", "archive", "review") if key in counts
    )
    print("")
    print("inventory  {0} markdown file(s) in scope; {1}".format(len(rows), summary))
    print("  {0:<8} {1:<52} {2:<13} {3:>5}  {4:<5} {5}".format("action", "path", "role", "lines", "src", "target"))
    for action, rel, role, lines, target, source in rows:
        shown = rel if len(rel) <= 52 else "..." + rel[-49:]
        print("  {0:<8} {1:<52} {2:<13} {3:>5}  {4:<5} {5}".format(action, shown, role, lines, source, target))
    if counts.get("merge") or counts.get("archive") or counts.get("review"):
        print("note  inventory is a proposal: confirm it before moving, merging, or deleting anything")


def check_scopes(root, markdown, settings, report):
    """Every document belongs in exactly one place; near-duplicates get flagged."""
    scopes = settings.get("scopes") or {}
    if not scopes:
        return
    hits = 0
    for path in markdown:
        rel = relative(path, root)
        name = rel.rsplit("/", 1)[-1]
        for role, rule in scopes.items():
            patterns = rule.get("match") or []
            if not any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns):
                continue
            allow = [item.rstrip("/") for item in (rule.get("allow") or [])]
            if under_roots(rel, allow):
                continue
            hits += 1
            report.warn("duplicate scope ({0}): {1} belongs in {2}".format(role, rel, ", ".join(allow) or "one place"))
    if hits == 0:
        report.ok("one home per document scope")


def check_budget(root, markdown, settings, report):
    """Archives may grow; the working doc set may not."""
    budgets = settings.get("budgets") or {}
    for directory, limit in budgets.items():
        if not isinstance(limit, int) or limit <= 0:
            continue
        prefix = directory.strip("/") + "/"
        count = 0
        for path in markdown:
            rel = relative(path, root)
            if not rel.startswith(prefix):
                continue
            nested = rel[len(prefix):].split("/")[:-1]
            if any(part in ARCHIVE_DIRS for part in nested):
                continue
            count += 1
        if count > limit:
            report.warn("budget ({0}): {1} file(s), limit {2}; merge or archive before adding more".format(directory, count, limit))
        else:
            report.ok("budget ({0}): {1}/{2} file(s)".format(directory, count, limit))


DEFAULT_LIFECYCLE = {
    "codeExtensions": [
        ".py", ".js", ".jsx", ".ts", ".tsx", ".vue", ".java", ".go", ".rs",
        ".cs", ".rb", ".php", ".sql", ".sh", ".ps1",
    ],
    "doneValues": ["完成", "已完成", "done"],
    "drift": "warn",
    "next": "fail",
}


def lifecycle_settings(settings):
    merged = dict(DEFAULT_LIFECYCLE)
    raw = settings.get("lifecycle")
    if isinstance(raw, dict):
        merged.update(raw)
    return merged


def git_records(top, args, what):
    try:
        result = subprocess.run(
            ["git", "-C", str(top)] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
    except (OSError, ValueError):
        raise ConfigError("lifecycle checks need git on PATH: " + what)
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ConfigError("git {0}: {1}".format(what, detail[-1] if detail else result.returncode))
    return [item.decode("utf-8", "replace").replace("\\", "/") for item in result.stdout.split(b"\0") if item]


def pending_paths(root, staged):
    """本次改动集合：--staged 看索引相对 HEAD，否则看工作树的未提交与未跟踪改动。"""
    top, prefix = repo_location(root)
    if staged:
        raw = git_records(top, ["diff", "--cached", "--name-only", "-z"], "diff --cached failed")
        paths = raw
    else:
        raw = git_records(top, ["status", "--porcelain", "-z", "--untracked-files=all"], "status failed")
        paths = [item[3:] for item in raw if len(item) > 3]
    kept = set()
    for path in paths:
        if prefix:
            if not path.startswith(prefix + "/"):
                continue
            path = path[len(prefix) + 1:]
        kept.add(path)
    return sorted(kept)


def heading_matches(stripped, heading):
    if isinstance(heading, (list, tuple)):
        return any(stripped.startswith(item) for item in heading)
    return stripped.startswith(heading)


def heading_level(stripped):
    match = HEADING_RE.match(stripped)
    return len(match.group(1)) if match else 0


def subsection_body(text, heading):
    """Return the body under ``heading``, up to the next same-or-higher heading.

    A ``##`` section that follows ``### 本期范围`` is a different section: the old
    stop-at-``###`` rule let its tables leak into the scope table, so a pending
    row elsewhere in the plan silently excused a missing handoff.  Headings
    below the matched level stay part of the body.
    """
    lines = text.splitlines()
    probes = mask_fenced(text).splitlines()
    body = []
    active = False
    level = 0
    for line, probe in zip(lines, probes):
        stripped = probe.strip()
        current = heading_level(stripped)
        if current:
            if active and current <= level:
                break
            if not active and heading_matches(stripped, heading):
                active = True
                level = current
            continue
        if active:
            body.append(line)
    return body


def table_statuses(lines):
    statuses = []
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) < 3:
            continue
        if all(set(cell) <= set("-: ") for cell in cells if cell):
            continue
        if "如何验证" in "".join(cells) or "状态" in cells[-1]:
            continue
        if "<!-- fill" in "".join(cells):
            continue
        status = cells[-1].strip("`* ")
        statuses.append(status)
    return statuses


def plan_candidates(settings):
    """Every file that may be the plan home: the default plus configured alternatives."""
    candidates = ["docs/plan.md"]
    mapping = settings.get("alternatives") or {}
    if isinstance(mapping, dict):
        candidates += list(mapping.get("docs/plan.md") or [])
    return candidates


def plan_document(root, settings, in_scope, index):
    """Return the plan document under test: the index in ``--staged`` mode.

    Existence must come from the same version as the content, otherwise a plan
    deleted from the worktree but still staged silently skips the next-milestone
    handoff.
    """
    candidates = plan_candidates(settings)
    for name in candidates:
        if file_exists(root, name, index) and in_scope(name):
            return root / name, content_text(root, name, index)
    return None, ""


def report_by(mode, report, message):
    if mode == "fail":
        report.fail(message)
    else:
        report.warn(message)


def check_lifecycle(root, settings, stages, report, staged, in_scope, index, stage):
    cfg = lifecycle_settings(settings)
    extensions = tuple(str(item).lower() for item in cfg.get("codeExtensions") or ())
    done = {str(item).strip().lower() for item in cfg.get("doneValues") or ()}

    drift_mode = str(cfg.get("drift", "warn")).lower()
    if drift_mode != "off":
        try:
            changed = pending_paths(root, staged)
        except ConfigError as exc:
            detail = str(exc)
            for prefix in ("--staged ", "lifecycle checks "):
                if detail.startswith(prefix):
                    detail = detail[len(prefix):]
            report.skip("lifecycle drift", "unavailable", "check not run; " + detail)
            changed = None
        if changed is not None:
            if not changed:
                report.ok("no pending changes to compare")
                changed = None
        if changed is not None:
            code = [p for p in changed if p.lower().endswith(extensions)]
            docs = [p for p in changed if p.lower().endswith(".md")]
            if code and not docs:
                report_by(drift_mode, report,
                          "documentation drift: {0} code file(s) changed without any markdown change ({1})".format(
                              len(code), ", ".join(code[:3])))
            else:
                report.ok("markdown changes present ({0} changed file(s)); 请核对对应文档是否已同步".format(len(changed)))

    next_mode = str(cfg.get("next", "fail")).lower()
    if next_mode != "off":
        path, text = plan_document(root, settings, in_scope, index)
        if path is None:
            candidates = plan_candidates(settings)
            required = required_files(stages, stage)
            if any(name in required and in_scope(name) for name in candidates):
                report.skip("planning handoff", "unverified",
                            "plan document missing at this stage; required-file check reports the gap")
            elif any(not in_scope(name) for name in candidates):
                report.skip("planning handoff", "expected-exclusion",
                            "plan document outside the current scope (--published/--staged)")
            else:
                report.skip("planning handoff", "expected-exclusion",
                            "no plan document in this stage")
            return
        # Parse the masked copy everywhere: example tables and sample milestones
        # inside fenced blocks are illustrations, not real scope rows or plans.
        parsed = mask_fenced(text)
        statuses = table_statuses(subsection_body(parsed, cfg.get("scopeHeading") or "### 本期范围"))
        if not statuses:
            report.skip("planning handoff", "unverified",
                        "plan has no scope table; cannot determine whether the handoff is due")
            return
        open_items = [item for item in statuses if item.strip().lower() not in done]
        if open_items:
            report.ok("planning handoff not due ({0} item(s) still open)".format(len(open_items)))
            return
        next_heading = cfg.get("nextHeading") or "## 下一个里程碑"
        # A missing next-milestone heading is not a reason to skip: every item
        # is done, so the handoff is due and lifecycle.next decides how loud the
        # finding is.
        next_body = []
        active = False
        for line in parsed.splitlines():
            stripped = line.strip()
            if stripped.startswith("## "):
                if active:
                    break
                active = heading_matches(stripped, next_heading)
                continue
            if active:
                next_body.append(line)
        filled = [
            line for line in next_body
            if line.strip() and "<!-- fill" not in line
            and line.strip().strip("-* ").strip() not in ("待定", "TBD", "待办", "暂无")
        ]
        if filled:
            report.ok("planning handoff present")
        else:
            report_by(next_mode, report,
                      "planning handoff: every scope item is done but 下一个里程碑 is empty; "
                      "propose 1-3 candidate milestones for the user to choose")


def check_collections(root, settings, report, in_scope, staged_index, strict=False, length=None):
    """Validate every file matched by a glob pattern (ADRs, phase records, postmortems)."""
    collections = settings.get("collections") or {}
    if not isinstance(collections, dict):
        return
    try:
        changed = set(pending_paths(root, staged_index is not None))
    except ConfigError:
        changed = set()
    for pattern, rule in sorted(collections.items()):
        rule = rule or {}
        level = str(rule.get("level", "warn")).lower()
        touched_level = str(rule.get("touchedLevel", "fail")).lower()
        sections = rule.get("sections") or []
        limit = rule.get("maxLines")
        if staged_index is not None:
            # The index is the source of truth: a matched file that was deleted
            # from the worktree must still be validated.  Match the pattern the
            # same way ``Path.glob`` does in local mode, so ``*`` stays inside
            # one directory instead of matching recursively.
            matched = [root / name for name in sorted(staged_index) if glob_matches(name, pattern)]
        else:
            matched = [path for path in sorted(root.glob(pattern)) if path.is_file()]
        if not matched:
            continue
        problems = 0
        for path in matched:
            name = relative(path, root)
            if not in_scope(name):
                continue
            if staged_index is not None and name not in staged_index:
                continue
            _check_budget_value(limit, "collections." + pattern)
            text = content_text(root, name, staged_index)
            headings = markdown_headings(text)
            missing = [section for section in sections if not section_ok(section, headings)]
            if missing:
                problems += 1
                message = "missing section in {0}: {1}".format(
                    name, ", ".join(section_label(item) for item in missing))
                effective = touched_level if name in changed else level
                if effective == "fail":
                    report.fail(message)
                else:
                    report.warn(message)
            # Length is advisory and independent of `touchedLevel`: editing an ADR
            # must not turn "this got long" into a failed build to be fixed by
            # deleting the reasoning that made the ADR worth writing.
            if report_length(report, name, text, limit, length, strict):
                problems += 1
        if not problems:
            report.ok("collections: " + pattern)


LESSON_DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


def lesson_has_date(text):
    for match in LESSON_DATE_RE.finditer(text):
        year, month, day = (int(part) for part in match.groups())
        if 1 <= month <= 12 and 1 <= day <= 31:
            return True
    return False


def check_lessons(root, settings, report, in_scope, staged_index):
    """Lessons in AGENTS.md must carry a source date and stay under the cap."""
    config = settings.get("lessons") or {}
    if not isinstance(config, dict):
        return
    name = config.get("file", "AGENTS.md")
    section = config.get("section", "## 已踩的坑")
    max_items = config.get("maxItems", 10)
    level = str(config.get("level", "warn")).lower()
    touched_level = str(config.get("touchedLevel", "fail")).lower()
    # Same source as the content: a lessons file deleted from the worktree but
    # still staged must keep its findings.
    if not file_exists(root, name, staged_index) or not in_scope(name):
        return

    body = []
    active = False
    for line in content_text(root, name, staged_index).splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            if active:
                break
            active = stripped.startswith(section)
            continue
        if active:
            body.append(line)
    items = [line.strip() for line in body if line.strip().startswith(("- ", "* "))]
    if not items:
        if [line for line in body if line.strip()]:
            report.warn("{0}: 「已踩的坑」有内容但未识别到条目（只支持 - 或 * 开头）".format(name))
        return

    try:
        changed = set(pending_paths(root, staged_index is not None))
    except ConfigError:
        changed = set()
    effective = touched_level if name in changed else level

    problems = []
    invalid = [item for item in items if not lesson_has_date(item)]
    if invalid:
        problems.append("{0} 条缺少来源日期（YYYY-MM-DD）".format(len(invalid)))
    if isinstance(max_items, int) and max_items > 0 and len(items) > max_items:
        problems.append("共 {0} 条，超过上限 {1}，先合并或淘汰".format(len(items), max_items))
    if not problems:
        report.ok("lessons: {0} ({1} 条)".format(name, len(items)))
        return
    message = "{0}: {1}".format(name, "；".join(problems))
    if effective == "fail":
        report.fail(message)
    else:
        report.warn(message)


def run(args):
    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        raise ConfigError("-root is not a directory: " + str(root))

    config = Path(args.config).expanduser().resolve() if args.config else Path(__file__).resolve().parent.parent / "references" / "checks.json"
    if not config.is_file():
        raise ConfigError("config not found: " + str(config))
    if args.published and args.staged:
        raise ConfigError("--published and --staged are mutually exclusive")

    print("config " + str(config))
    report = Report()
    # Validate every layer before merging or resolving extends: a wrong type as
    # early as this must name the file and key, not surface as a TypeError.
    validate_config(config, report, args.strict)

    settings, stages, files = load_rules(config)
    all_names = required_files(stages, args.stage)
    material_root = Path(__file__).resolve().parent.parent / "references"
    ignore_rules = load_gitignore(root)
    index = index_paths(root) if args.staged else None
    reader = make_reader(root, index)
    for name, rule in files.items():
        if name in all_names or not (rule or {}).get("checkIfPresent"):
            continue
        present = name in index if index is not None else (root / name).is_file()
        if present:
            all_names.append(name)

    # One policy, one place: resolved once, then enforced where a rule actually
    # runs (see ``report_length``), so scope and metadata never invent a gate.
    length = resolve_length_policy(settings)

    inventory_index = index
    if args.inventory and inventory_index is None:
        try:
            inventory_index = index_paths(root)
        except ConfigError:
            inventory_index = None

    def in_scope(name):
        if index is not None:
            return name in index
        return not args.published or not is_ignored(name, ignore_rules)

    names = [name for name in all_names if in_scope(name)]
    scan_ignored_roots = ()
    if args.published or args.staged:
        skipped = [name for name in all_names if name not in names]
        if skipped:
            scope_label = "not published" if args.published else "not in git index"
            print("skip  local-only ({0}): {1}".format(scope_label, ", ".join(skipped)))
    else:
        scan_ignored_roots = sorted({name.split("/")[0] for name in all_names if "/" in name and is_ignored(name, ignore_rules)})

    indexed = None
    if index is not None:
        # The index decides what ships: tracked-but-ignored files are included,
        # untracked files are not, whatever .gitignore says.  The worktree is
        # only consulted to report files that the index would not commit.
        worktree_markdown, _ = collect_markdown(root, material_root, (), ())
        untracked = [relative(path, root) for path in worktree_markdown if relative(path, root) not in index]
        markdown = collect_indexed_markdown(root, index, material_root)
        if untracked:
            sample = ", ".join(untracked[:3]) + (", ..." if len(untracked) > 3 else "")
            print("skip  untracked (not in git index): {0} file(s) ({1})".format(len(untracked), sample))
        changed = worktree_changes(root)
        if changed:
            sample = ", ".join(changed[:3]) + (", ..." if len(changed) > 3 else "")
            print("note  worktree differs from git index for {0} file(s); checked content is the git index ({1})".format(len(changed), sample))
        indexed = {os.path.normcase(name) for name in index}
        unpublished = lambda source, target: not index_has_path(indexed, target)
        label = "unindexed path"
        clean_message = "no published file links into unindexed paths"
        skipped_paths = len(untracked)
    else:
        markdown, ignored_paths = collect_markdown(root, material_root, ignore_rules, scan_ignored_roots)
        # Only the local mode lists ignored paths: otherwise --published would
        # echo every local-only file back at someone checking a release.
        if ignored_paths and not args.published:
            sample = ", ".join(ignored_paths[:3]) + (", ..." if len(ignored_paths) > 3 else "")
            print("skip  gitignored (not scanned): {0} path(s) ({1})".format(len(ignored_paths), sample))
        unpublished = lambda source, target: is_ignored(target, ignore_rules) and not is_ignored(source, ignore_rules)
        label = "ignored path"
        clean_message = "no published file links into ignored paths"
        skipped_paths = len(ignored_paths)

    if args.stage == "community" and (args.staged or args.published):
        # The community stage exists to publish those four files: when they are
        # out of the current scope's reach they are missing, not excused.
        reason = "not in git index" if args.staged else "not published"
        for name in stages.get(args.stage) or []:
            if name not in names:
                report.fail("missing file ({0}): {1}".format(reason, name))
    if args.inventory:
        inventory_report(root, markdown, settings, files, inventory_index, in_scope, reader, index)
    check_required(root, files, names, settings, report, in_scope, index, args.strict, length)
    check_scopes(root, markdown, settings, report)
    check_budget(root, markdown, settings, report)
    check_lifecycle(root, settings, stages, report, args.staged, in_scope, index, args.stage)
    check_collections(root, settings, report, in_scope, index, args.strict, length)
    check_lessons(root, settings, report, in_scope, index)
    check_links(root, markdown, report, reader, unpublished, label, clean_message, index, indexed)
    check_adr(root, ignore_rules if args.published else (), report, tracked=index)
    check_placeholders(root, markdown, settings, args.strict, report, reader)
    secret_rules, secret_allow = load_secret_rules(settings)
    check_secrets(root, markdown, secret_rules, secret_allow, args.strict, report, reader)
    warn_if_container(root, report)

    scope = "{0} markdown file(s) scanned".format(len(markdown))
    if args.staged:
        scope += " from the git index"
    if scan_ignored_roots:
        scope += "; local doc set still read: " + ", ".join(scan_ignored_roots)
    if skipped_paths:
        scope += "; {0} path(s) skipped".format(skipped_paths)
    print("scan  " + scope)
    print("")
    modes = []
    if args.published:
        modes.append("published only")
    if args.staged:
        modes.append("git index only")
    suffix = ", " + ", ".join(modes) if modes else ""
    print("{0} failure(s), {1} warning(s) under {2} (stage: {3}{4})".format(report.failures, report.warnings, root, args.stage, suffix))
    return EXIT_FINDINGS if report.failures else EXIT_OK


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate a project's documentation set.")
    parser.add_argument("-root", "--root", default=".", help="project root (default: current directory)")
    parser.add_argument("-config", "--config", default=None, help="path to checks.json (default: ../references/checks.json)")
    parser.add_argument("-stage", "--stage", default="founding", help="founding (default) / milestone / release; stages are cumulative")
    parser.add_argument("-published", "--published", action="store_true", help="check only files that a clone would receive (skips gitignored ones)")
    parser.add_argument("-staged", "--staged", action="store_true", help="check exactly what the git index would commit (needs a git work tree)")
    parser.add_argument("-inventory", "--inventory", action="store_true", help="list every document with its role and a consolidation proposal (reads only)")
    parser.add_argument("-strict", "--strict", action="store_true", help="treat unfilled placeholders, possible secrets, unknown config keys and over-length documents as failures")
    args = parser.parse_args(argv)

    try:
        return run(args)
    except ConfigError as exc:
        print("error: " + str(exc), file=sys.stderr)
        return EXIT_USAGE
    except KeyboardInterrupt:
        print("error: interrupted", file=sys.stderr)
        return EXIT_USAGE
    except Exception as exc:  # never leak a traceback at the user
        print("error: unexpected failure: {0}: {1}".format(type(exc).__name__, exc), file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass
    sys.exit(main())
