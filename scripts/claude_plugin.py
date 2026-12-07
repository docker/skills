#!/usr/bin/env python3
"""Build the Claude plugin directory package from the canonical skills.

The Claude plugin directory reads a committed folder (here: the root of the
`claude-plugin` branch) without running any build, and refuses scripts,
programs, build and package manager files, dotfiles, and file types other
than Markdown, text, JSON, YAML, and images from organizations that are not
Verified. `skills/` stays the canonical source for every distribution; this
script derives a self-contained plugin folder from it and keeps every
Claude-specific rule in one place:

- `scripts/`, the Codex-only `agents/` metadata, and any `evals/` directory
  (runbooks live in the top-level `evals/`) are left out;
- asset templates without an accepted extension (for example `Dockerfile.go`
  or `dockerignore-example`), and assets named like a build or package file
  (for example `compose-dev.yaml`), get a `.txt` suffix, and references to
  them in the copied text files are rewritten;
- any other refused file fails the build;
- the manifest comes from `.claude-plugin/plugin.json` with the Docker docs
  MCP server from `plugin-mcp.json` declared inline, plus the icon, LICENSE,
  and a README generated from catalog.yaml.

Usage:
    python3 scripts/claude_plugin.py [--out dist/claude-plugin]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

from catalog import load_catalog, load_skill_descriptions

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = "dist/claude-plugin"
MANIFEST = ".claude-plugin/plugin.json"
MARKETPLACE_REPO = "docker/skills"
MARKETPLACE = ".claude-plugin/marketplace.json"
MCP_CONFIG = "plugin-mcp.json"
EXCLUDED_DIRS = {"evals", "scripts", "agents"}
RENAMED_DIRS = {"assets"}
ACCEPTED_SUFFIXES = (".md", ".txt", ".json", ".yaml", ".yml", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico")
ICON_SUFFIXES = (".svg", ".png")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico")
# The directory also refuses build files and package manager files by name,
# such as compose.yaml, Taskfile.yml, requirements.txt, or package-lock.json.
BUILD_FILE_RE = re.compile(
    r"(?i)^(?:(?:docker-)?compose(?:[.-][^/]*)?\.ya?ml|taskfile[^/]*\.ya?ml|requirements[^/]*\.txt|"
    r"package(?:-lock)?\.json|pnpm-[^/]*\.ya?ml|cmakelists\.txt|(?:claude|claude\.local|agents)\.md)$"
)
TEXT_SUFFIXES = (".md", ".txt", ".json", ".yaml", ".yml")
MAX_FILE_SIZE = 256 * 1024
MAX_PLUGIN_FILES = 512
IGNORED_NAMES = {".DS_Store"}


def accepted(name: str) -> bool:
    return not name.startswith(".") and name.lower().endswith(ACCEPTED_SUFFIXES) and not BUILD_FILE_RE.match(name)


def _skill_files(skill_root: Path) -> list[Path]:
    files = []
    for current, dirnames, filenames in os.walk(skill_root):
        current_path = Path(current)
        if current_path == skill_root:
            dirnames[:] = sorted(name for name in dirnames if name not in EXCLUDED_DIRS)
        else:
            dirnames.sort()
        files.extend(current_path / name for name in sorted(filenames) if name not in IGNORED_NAMES)
    return files


def _rewrite_references(content: str, renames: dict[str, str]) -> str:
    for old, new in sorted(renames.items(), key=lambda item: -len(item[0])):
        content = re.sub(r"(?<![\w./-])" + re.escape(old) + r"(?![\w-]|\.\w)", new, content)
    return content


def skill_files(root: Path, catalog: dict[str, Any]) -> tuple[dict[str, bytes], list[str]]:
    """Return ({path under skills/: content}, errors) for every catalogued skill."""
    files: dict[str, bytes] = {}
    errors: list[str] = []
    for skill in catalog["skills"]:
        source = root / skill["path"]
        skill_id = Path(skill["path"]).name
        renames: dict[str, str] = {}
        copies: list[tuple[str, Path]] = []
        for path in _skill_files(source):
            relative = path.relative_to(source).as_posix()
            if path.is_symlink():
                errors.append(f"{skill['path']}/{relative}: symlinks cannot be published to the Claude plugin")
                continue
            target = relative
            if not accepted(path.name):
                if relative.split("/")[0] in RENAMED_DIRS and not path.name.startswith("."):
                    target = relative + ".txt"
                    renames[relative] = target
                else:
                    errors.append(
                        f"{skill['path']}/{relative}: refused by the Claude plugin directory; use Markdown, "
                        "text, JSON, YAML, or an image, or keep it in evals/ or scripts/"
                    )
                    continue
            copies.append((target, path))
        for target, path in copies:
            data = path.read_bytes()
            if renames and target.lower().endswith(TEXT_SUFFIXES):
                data = _rewrite_references(data.decode("utf-8"), renames).encode("utf-8")
            files[f"skills/{skill_id}/{target}"] = data
    return files, errors


def manifest(root: Path) -> tuple[dict[str, Any], str]:
    """Return the Claude plugin manifest for the package and the icon path it names."""
    data = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    data.pop("$schema", None)
    data["skills"] = "./skills/"
    mcp = data.get("mcpServers")
    if isinstance(mcp, str):
        data["mcpServers"] = json.loads((root / mcp).read_text(encoding="utf-8"))["mcpServers"]
    return data, data.get("icon", "")


def _marketplace_name(root: Path) -> str:
    return json.loads((root / MARKETPLACE).read_text(encoding="utf-8"))["name"]


def readme(root: Path, catalog: dict[str, Any], plugin: dict[str, Any]) -> str:
    descriptions = load_skill_descriptions(str(root), catalog)
    lines = [
        "# Docker Skills for Claude Code",
        "",
        plugin["description"],
        "",
        "## Install",
        "",
        "In Claude Code:",
        "",
        "```",
        f"/plugin marketplace add {MARKETPLACE_REPO}",
        f"/plugin install {plugin['name']}@{_marketplace_name(root)}",
        "```",
        "",
        "## Skills",
        "",
        "This plugin installs the following skills. Claude loads each one when a",
        "task matches its description, or when you invoke it by name.",
        "",
    ]
    for skill in catalog["skills"]:
        status = " (experimental)" if skill.get("status") == "experimental" else ""
        lines.append(f"- `{skill['id']}`{status}: {descriptions.get(skill['id'], '')}")
    servers = plugin.get("mcpServers") or {}
    if servers:
        lines += [
            "",
            "## Docker docs MCP server",
            "",
            "The plugin registers a remote, read-only Docker documentation search",
            "server. It needs no account, key, or configuration:",
            "",
        ]
        lines += [f"- `{name}`: {server.get('url', '')}" for name, server in sorted(servers.items())]
    lines += [
        "",
        "## More information",
        "",
        f"- Documentation: {plugin.get('documentationUrl', plugin.get('homepage', ''))}",
        f"- Source and issues: {plugin.get('repository', '')}",
        f"- Privacy: {plugin.get('privacyPolicyUrl', '')}",
        f"- License: {plugin.get('license', '')}",
        "",
        "This folder is generated from the source repository; do not edit it here.",
        "",
    ]
    return "\n".join(lines)


def package_files(root: str | Path = REPO_ROOT) -> tuple[dict[str, bytes], list[str]]:
    """Return ({relative path: content}, errors) for the whole plugin package."""
    root = Path(root)
    catalog = load_catalog(str(root / "catalog.yaml"))
    files, errors = skill_files(root, catalog)
    plugin, icon = manifest(root)
    files[MANIFEST] = (json.dumps(plugin, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if icon:
        icon_path = (root / icon).resolve()
        if not icon.startswith("./.claude-plugin/") or not icon.lower().endswith(ICON_SUFFIXES):
            errors.append(f"{MANIFEST}: icon must be an SVG or PNG under .claude-plugin/")
        else:
            files[icon[2:]] = icon_path.read_bytes()
    files["LICENSE"] = (root / "LICENSE").read_bytes()
    files["README.md"] = readme(root, catalog, plugin).encode("utf-8")
    errors.extend(check_package(files))
    return files, errors


def check_package(files: dict[str, bytes]) -> list[str]:
    """Check a package against the Claude plugin directory file rules."""
    errors = []
    if len(files) > MAX_PLUGIN_FILES:
        errors.append(f"package has {len(files)} files; the Claude plugin directory accepts at most {MAX_PLUGIN_FILES}")
    for path, data in sorted(files.items()):
        name = path.rsplit("/", 1)[-1]
        allowed = path in {"LICENSE", MANIFEST} or (path.startswith(".claude-plugin/") and name.lower().endswith(ICON_SUFFIXES))
        if not allowed and not accepted(name):
            errors.append(f"{path}: refused by the Claude plugin directory")
        if len(data) > MAX_FILE_SIZE:
            errors.append(f"{path}: exceeds 256 KiB")
        if data.startswith(b"#!"):
            errors.append(f"{path}: starts with #!")
        if name.lower().endswith(IMAGE_SUFFIXES):
            continue  # binary images legitimately contain NUL bytes and non-UTF-8 data
        if b"\x00" in data:
            errors.append(f"{path}: contains NUL bytes")
        else:
            try:
                data.decode("utf-8")
            except UnicodeDecodeError:
                errors.append(f"{path}: is not UTF-8")
    return errors


def write_package(out: str | Path, files: dict[str, bytes]) -> None:
    """Replace the contents of out (except a .git folder) with the package files."""
    out = Path(out)
    if out.exists():
        for child in out.iterdir():
            if child.name == ".git":
                continue
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
    for rel, data in files.items():
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        path.chmod(0o644)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=str(REPO_ROOT / DEFAULT_OUT), help="output folder (default: %(default)s)")
    parser.add_argument("--root", default=str(REPO_ROOT), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    files, errors = package_files(args.root)
    if errors:
        for message in errors:
            print("ERROR: " + message, file=sys.stderr)
        return 1
    write_package(args.out, files)
    print(f"wrote {len(files)} files to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
