"""Verify local Markdown links, heading anchors, and 4-language README parity."""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
READMES = ("README.md", "README.es.md", "README.fr.md", "README.de.md")


def slugify(heading):
    """Return GitHub-style heading slug."""
    s = heading.strip().lower()
    s = re.sub(r"[^\w\s-]", "", s, flags=re.UNICODE)
    return s.replace(" ", "-")


def collect_headings(path):
    """Collect heading slugs outside fenced code blocks."""
    slugs = set()
    in_fence = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence and re.match(r"^#{1,6}\s+", line):
            text = re.sub(r"^#{1,6}\s+", "", line).replace("`", "")
            slugs.add(slugify(text))
    return slugs


def check_links(md_files):
    """Verify relative links and anchors across all curated Markdown files."""
    headings_cache = {f.resolve(): collect_headings(f) for f in md_files}
    errors = []
    for f in md_files:
        text = f.read_text(encoding="utf-8")
        for label, target in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", text):
            if target.startswith(("http://", "https://")):
                continue
            if target.startswith("#"):
                path_part, anchor = f.resolve(), target[1:]
            else:
                parts = target.split("#", 1)
                path_part = (f.parent / parts[0]).resolve()
                anchor = parts[1] if len(parts) > 1 else None
            if not path_part.exists():
                errors.append(f"{f.relative_to(ROOT)}: broken link [{label}]({target})")
                continue
            if anchor and path_part.suffix == ".md":
                if anchor not in headings_cache.get(path_part, set()):
                    errors.append(f"{f.relative_to(ROOT)}: missing anchor [{label}]({target})")
    return errors


def parse_readme_structure(path):
    """Extract headings topology, table count, sh count, asm blocks, and links."""
    text = path.read_text(encoding="utf-8")
    in_fence = False
    heading_levels = []
    for line in text.splitlines():
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        m = re.match(r"^(#{1,3})\s+", line)
        if not in_fence and m:
            heading_levels.append(len(m.group(1)))
    asm_blocks = re.findall(r"```asm\n(.*?)```", text, re.S)
    sh_blocks = re.findall(r"```sh\n(.*?)```", text, re.S)
    tables = len(re.findall(r"^\|---", text, re.M))
    links = set(re.findall(r"\]\(([^)#]+(?:#[^)]+)?)\)", text))
    return {
        "lines": len(text.splitlines()),
        "heading_levels": heading_levels,
        "tables": tables,
        "asm_blocks": asm_blocks,
        "sh_count": len(sh_blocks),
        "links": links,
    }


def check_readme_parity():
    """Ensure EN/ES/FR/DE READMEs share structure, examples, tables, and cross-links."""
    errors = []
    structs = {name: parse_readme_structure(ROOT / name) for name in READMES}
    base = structs["README.md"]
    for name in READMES:
        s = structs[name]
        for other in READMES:
            if other != name and other not in s["links"]:
                errors.append(f"{name}: missing language cross-link to {other}")
        if name == "README.md":
            continue
        if s["heading_levels"] != base["heading_levels"]:
            errors.append(f"{name}: heading topology differs from README.md")
        if s["tables"] != base["tables"]:
            errors.append(f"{name}: table count {s['tables']} != {base['tables']}")
        if s["sh_count"] != base["sh_count"]:
            errors.append(f"{name}: shell block count {s['sh_count']} != {base['sh_count']}")
        if s["asm_blocks"] != base["asm_blocks"]:
            errors.append(f"{name}: ```asm blocks differ from README.md")
    return errors, structs


def main():
    md_files = (
        [ROOT / name for name in READMES]
        + [ROOT / "CHANGELOG.md", ROOT / "bindings" / "z88dk" / "README.md"]
        + sorted((ROOT / "docs").glob("*.md"))
    )
    errors = check_links(md_files)
    parity_errors, structs = check_readme_parity()
    errors.extend(parity_errors)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print(
        f"Docs check OK: {len(md_files)} files, 0 broken links/anchors, "
        f"4-language README parity ({structs['README.md']['lines']} lines, "
        f"{len(structs['README.md']['heading_levels'])} headings, "
        f"{structs['README.md']['tables']} tables, "
        f"{len(structs['README.md']['asm_blocks'])} asm blocks)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
