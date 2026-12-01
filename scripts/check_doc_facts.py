"""Recompute README figures from repository sources and compare the generated regions.

Every number inside a `<!-- facts:start:id -->` block is rewritten from
`site/scripts/site_facts.py`, so the README never carries a hand-typed figure.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
REGION = re.compile(
    r"<!-- facts:start:(?P<id>[\w-]+) -->\n(?P<body>.*?)<!-- facts:end -->",
    re.DOTALL,
)

sys.path.insert(0, str(ROOT / "site" / "scripts"))

from site_facts import build_facts

DEFINITIONS: dict[str, str] = {
    "schema tests": r"generic tests declared in YAML",
    "data tests": r"every dbt test in the manifest",
    "manifest entries": r"manifest entries \(\d+ manifest nodes plus \d+ dbt unit tests",
    "unit tests": r"dbt unit tests, which run model SQL against tiny fixed inputs",
}

STALE: list[tuple[str, str]] = [
    (r"\b357 schema tests\b", "357 schema tests is the pre-consolidation count"),
    (r"\b401 manifest nodes\b", "401 predates the fourth unit test"),
    (r"seven dimensions", "gold has six dimensions"),
    (r"\bgold \(13\)", "gold has nine models"),
    (r"\b26 (?:isolated )?tests\b", "dashboard suite collects 71 tests"),
    (r"\b3 dbt unit tests\b", "the suite has four unit tests"),
    (r"\blicence\b", "the LICENSE file is US English: license"),
    (r"\bbehaviour\b", "US English: behavior"),
    (r"\bcolour\b", "US English: color"),
]

PLACEHOLDER_VALUE = re.compile(r"\((?:TODO|TBD)\)|\|\s*(?:TODO|TBD)\s*\|")
PLACEHOLDER_NUMBER = re.compile(
    r"(?:\b(?:TODO|TBD|FIXME|XXX)\b[^\n]{0,12}\b\d"
    r"|\b\d[^\n]{0,12}\b(?:TODO|TBD|FIXME|XXX)\b)"
)
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def _is_external(target: str) -> bool:
    return (
        target.startswith(("http://", "https://", "mailto:", "#", "ftp://"))
        or "://" in target
    )


def _value(facts: dict[str, Any], key: str) -> Any:
    entry = facts.get(key)
    if entry is None:
        raise KeyError(f"fact {key} is missing from site_facts.build_facts()")
    return entry["value"]


def glance_block(facts: dict[str, Any]) -> str:
    return (
        "| Metric | Value | Source |\n"
        "|---|---|---|\n"
        f"| Source tables / collections | {_value(facts, 'contracts.total')} "
        f"({_value(facts, 'contracts.mysql')} MySQL, "
        f"{_value(facts, 'contracts.mongodb')} MongoDB) | `contracts/sources/*.yml` |\n"
        f"| dbt models | {_value(facts, 'dbt.models.total')} "
        f"({_value(facts, 'dbt.models.silver')} silver, "
        f"{_value(facts, 'dbt.models.gold')} gold, "
        f"{_value(facts, 'dbt.models.marts')} marts) | `dbt/target/manifest.json` |\n"
        f"| dbt tests | {_value(facts, 'dbt.tests.total')} data tests "
        f"({_value(facts, 'dbt.tests.schema')} schema + "
        f"{_value(facts, 'dbt.tests.singular')} singular), "
        f"{_value(facts, 'dbt.manifest.total')} manifest entries "
        f"({_value(facts, 'dbt.nodes.total')} nodes + "
        f"{_value(facts, 'dbt.unit_tests')} unit tests), "
        f"{_value(facts, 'dbt.tests.warn')} warn | `dbt/target/manifest.json` |\n"
        f"| dbt snapshots / unit tests | {_value(facts, 'dbt.snapshots')} snapshots, "
        f"{_value(facts, 'dbt.unit_tests')} unit tests | `dbt/target/manifest.json` |\n"
        f"| Published marts | {_value(facts, 'publish.marts.count')} of "
        f"{_value(facts, 'publish.marts.total')} `mart_*` models | "
        "`scripts/publish_marts.py` |\n"
        f"| Python/Airflow tests | {_value(facts, 'tests.collected.combined')} "
        f"collected ({_value(facts, 'tests.collected.total')} + "
        f"{_value(facts, 'airflow.tests.total')}) | pytest collection |\n"
        f"| Dashboard tests | {_value(facts, 'tests.collected.dashboard')} | "
        "`make dashboard-test` |\n"
        f"| CI jobs | {_value(facts, 'ci.jobs.total')}, plus "
        f"{_value(facts, 'ci.jobs.dashboard')} dashboard job and "
        f"{_value(facts, 'ci.jobs.secret_scan')} secret-scan job | "
        "`.github/workflows/` |"
    )


def quality_block(facts: dict[str, Any]) -> str:
    return (
        "Schema tests are the generic tests declared in YAML; data tests are every dbt "
        "test in the manifest, that is the schema tests plus the "
        f"{_value(facts, 'dbt.tests.singular')} singular SQL test. "
        f"{_value(facts, 'dbt.tests.total')} dbt tests split "
        f"{_value(facts, 'dbt.tests.silver')} silver, "
        f"{_value(facts, 'dbt.tests.gold')} gold and "
        f"{_value(facts, 'dbt.tests.marts')} marts, plus "
        f"{_value(facts, 'dbt.tests.snapshots')} snapshot tests and "
        f"{_value(facts, 'dbt.tests.singular')} singular test, inside "
        f"{_value(facts, 'dbt.manifest.total')} manifest entries "
        f"({_value(facts, 'dbt.nodes.total')} nodes + "
        f"{_value(facts, 'dbt.unit_tests')} unit tests) at "
        f"{_value(facts, 'dbt.tests.warn')} warn severity; all contracts are enforced "
        "and all relationships are error severity. Python has "
        f"{_value(facts, 'tests.collected.total')} collected tests and Airflow "
        f"{_value(facts, 'airflow.tests.total')}; coverage is gated at "
        f"`COV_MIN={_value(facts, 'coverage.min')}`. "
        f"{_value(facts, 'contracts.total')} source contracts are checked and CI has "
        f"{_value(facts, 'ci.jobs.total')} jobs plus Gitleaks. Full gate table: "
        "[data quality](docs/DATA_QUALITY.md); inventory: [testing](docs/TESTING.md); "
        "site numbers: [site facts](site/SITE.md)."
    )


BLOCKS: dict[str, Any] = {"glance": glance_block, "quality": quality_block}


def _regions(text: str) -> list[re.Match[str]]:
    return list(REGION.finditer(text))


def check_regions(text: str, facts: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for match in _regions(text):
        region_id = match.group("id")
        seen.add(region_id)
        if region_id not in BLOCKS:
            errors.append(f"README: unknown facts region {region_id!r}")
            continue
        want = BLOCKS[region_id](facts)
        have = match.group("body").strip("\n")
        if have != want:
            errors.append(
                f"README: facts region {region_id!r} is stale; run `make docs-facts`"
            )
    missing = set(BLOCKS) - seen
    for region_id in sorted(missing):
        errors.append(f"README: missing <!-- facts:start:{region_id} --> region")
    return errors


def check_definitions(text: str) -> list[str]:
    errors: list[str] = []
    lines = text.splitlines()
    for term, pattern in DEFINITIONS.items():
        for line in lines:
            if term.lower() not in line.lower():
                continue
            if not re.search(pattern, line, re.IGNORECASE):
                errors.append(
                    f"README: first mention of {term!r} has no definition "
                    f"(expected {pattern!r} on that line)"
                )
            break
    return errors


def _label(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def check_stale(paths: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for pattern, why in STALE:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                line = text.count("\n", 0, match.start()) + 1
                errors.append(f"{_label(path)}:{line}: {why}")
    return errors


def check_placeholders(paths: list[Path]) -> list[str]:
    """Flag marker words that stand in for a number, never a documented open item."""
    errors: list[str] = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for pattern in (PLACEHOLDER_VALUE, PLACEHOLDER_NUMBER):
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                errors.append(
                    f"{_label(path)}:{line}: placeholder "
                    f"{match.group(0)!r} must be replaced by a measured number"
                )
    return errors


def check_links(paths: list[Path]) -> list[str]:
    errors: list[str] = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for match in LINK.finditer(text):
            target = match.group(1)
            if _is_external(target):
                continue
            target = target.split("#", 1)[0]
            if not target:
                continue
            resolved = (path.parent / target).resolve()
            if not resolved.exists():
                line = text.count("\n", 0, match.start()) + 1
                errors.append(f"{_label(path)}:{line}: broken link {target!r}")
    return errors


def doc_paths() -> list[Path]:
    paths = sorted(ROOT.glob("*.md"))
    paths.extend(sorted((ROOT / "docs").rglob("*.md")))
    paths.extend(sorted((ROOT / "reports").glob("*.md")))
    paths.extend(sorted((ROOT / "site").glob("*.md")))
    paths.extend(sorted((ROOT / "airflow").glob("*.md")))
    paths.extend(sorted((ROOT / "dbt").glob("*.md")))
    paths.extend(sorted((ROOT / "kafka").glob("*.md")))
    paths.extend(sorted((ROOT / "dashboard").glob("*.md")))
    return [path for path in paths if path.exists()]


def write_regions(text: str, facts: dict[str, Any]) -> str:
    def replace(match: re.Match[str]) -> str:
        region_id = match.group("id")
        if region_id not in BLOCKS:
            return match.group(0)
        return (
            f"<!-- facts:start:{region_id} -->\n"
            f"{BLOCKS[region_id](facts)}\n"
            "<!-- facts:end -->"
        )

    return REGION.sub(replace, text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="rewrite the README regions in place"
    )
    parser.add_argument(
        "--skip-facts",
        action="store_true",
        help="use the checked-in site/facts.json instead of recomputing",
    )
    args = parser.parse_args(argv)

    if args.skip_facts:
        import json

        raw = json.loads((ROOT / "site" / "facts.json").read_text(encoding="utf-8"))
        facts = {
            key: value for key, value in raw.items() if not key.startswith("meta.")
        }
    else:
        facts = build_facts()

    paths = doc_paths()
    text = README.read_text(encoding="utf-8")

    if args.write:
        README.write_text(write_regions(text, facts), encoding="utf-8")
        text = README.read_text(encoding="utf-8")
        print("README facts regions rewritten")
        errors: list[str] = []
    else:
        errors = check_regions(text, facts)

    errors.extend(check_definitions(text))
    errors.extend(check_stale(paths))
    errors.extend(check_placeholders(paths))
    errors.extend(check_links(paths))

    for error in errors:
        print(f"ERROR {error}")
    if errors:
        print(f"docs-check: {len(errors)} error(s)")
        return 1
    print(f"docs-check: {len(_regions(text))} regions, {len(paths)} files, 0 errors")
    return 0


if __name__ == "__main__":
    sys.exit(main())
