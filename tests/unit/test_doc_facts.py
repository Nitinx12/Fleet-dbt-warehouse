"""Unit tests for the README fact regions and doc consistency checks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scripts import check_doc_facts as doc

pytestmark = pytest.mark.unit

DEFINITION_LINE = (
    "- 366 schema tests (the generic tests declared in YAML) plus 1 singular SQL test "
    "make 367 data tests (every dbt test in the manifest), all at 0 warn, packed into "
    "402 manifest entries (398 manifest nodes plus 4 dbt unit tests, which run model "
    "SQL against tiny fixed inputs).\n"
)

FACT_VALUES: dict[str, Any] = {
    "contracts.total": 12,
    "contracts.mysql": 9,
    "contracts.mongodb": 3,
    "dbt.models.total": 28,
    "dbt.models.silver": 12,
    "dbt.models.gold": 9,
    "dbt.models.marts": 7,
    "dbt.tests.total": 367,
    "dbt.tests.schema": 366,
    "dbt.tests.singular": 1,
    "dbt.manifest.total": 402,
    "dbt.nodes.total": 398,
    "dbt.unit_tests": 4,
    "dbt.tests.warn": 0,
    "dbt.snapshots": 3,
    "dbt.tests.silver": 138,
    "dbt.tests.gold": 168,
    "dbt.tests.marts": 51,
    "dbt.tests.snapshots": 9,
    "publish.marts.count": 5,
    "publish.marts.total": 6,
    "tests.collected.combined": 233,
    "tests.collected.total": 189,
    "tests.collected.dashboard": 71,
    "airflow.tests.total": 44,
    "ci.jobs.total": 10,
    "ci.jobs.dashboard": 1,
    "ci.jobs.secret_scan": 1,
    "coverage.min": 80,
}


@pytest.fixture()
def facts() -> dict[str, Any]:
    return {
        key: {"value": value, "source": "test", "how": "test"}
        for key, value in FACT_VALUES.items()
    }


def _checked_in_facts() -> dict[str, Any]:
    raw = json.loads((doc.ROOT / "site" / "facts.json").read_text(encoding="utf-8"))
    return {key: value for key, value in raw.items() if not key.startswith("meta.")}


def test_blocks_render_every_headline_number(facts: dict[str, Any]) -> None:
    glance = doc.glance_block(facts)
    quality = doc.quality_block(facts)

    assert (
        "| dbt tests | 367 data tests (366 schema + 1 singular), 402 manifest entries"
        in glance
    )
    assert "| Dashboard tests | 71 |" in glance
    assert "| CI jobs | 10, plus 1 dashboard job and 1 secret-scan job |" in glance
    assert "367 dbt tests split 138 silver, 168 gold and 51 marts" in quality
    assert "COV_MIN=80" in quality
    assert "12 source contracts are checked and CI has 10 jobs" in quality


def test_value_raises_when_a_fact_is_missing() -> None:
    with pytest.raises(KeyError, match="missing from site_facts"):
        doc._value({}, "dbt.tests.total")


def _region(region_id: str, body: str) -> str:
    return f"<!-- facts:start:{region_id} -->\n{body}\n<!-- facts:end -->"


def test_check_regions_accepts_matching_blocks(facts: dict[str, Any]) -> None:
    text = "\n\n".join(
        [
            _region("glance", doc.glance_block(facts)),
            _region("quality", doc.quality_block(facts)),
        ]
    )

    assert doc.check_regions(text, facts) == []


def test_check_regions_reports_stale_missing_and_unknown(facts: dict[str, Any]) -> None:
    text = "\n\n".join(
        [
            _region("glance", "stale"),
            _region("quality", doc.quality_block(facts)),
            _region("nope", "body"),
        ]
    )

    errors = doc.check_regions(text, facts)

    assert any("glance" in error and "stale" in error for error in errors)
    assert any("unknown facts region" in error for error in errors)


def test_check_regions_reports_a_missing_region(facts: dict[str, Any]) -> None:
    errors = doc.check_regions(_region("glance", doc.glance_block(facts)), facts)

    assert any("missing <!-- facts:start:quality -->" in error for error in errors)


def test_write_regions_rewrites_only_the_generated_bodies(
    facts: dict[str, Any],
) -> None:
    text = "\n\n".join(
        [
            "intro",
            _region("glance", "stale"),
            _region("quality", "stale"),
            _region("nope", "keep me"),
        ]
    )

    written = doc.write_regions(text, facts)

    assert "intro" in written
    assert doc.glance_block(facts) in written
    assert doc.quality_block(facts) in written
    assert _region("nope", "keep me") in written


def test_check_definitions_requires_the_definition_on_first_mention(
    tmp_path: Path,
) -> None:
    good = tmp_path / "good.md"
    good.write_text(DEFINITION_LINE, encoding="utf-8")
    bad = tmp_path / "bad.md"
    bad.write_text("- 366 schema tests are fine\n", encoding="utf-8")

    assert doc.check_definitions(good.read_text(encoding="utf-8")) == []
    errors = doc.check_definitions(bad.read_text(encoding="utf-8"))
    assert len(errors) == 1
    assert "schema tests" in errors[0]


def test_check_stale_flags_only_known_stale_phrases(tmp_path: Path) -> None:
    clean = tmp_path / "clean.md"
    clean.write_text("367 dbt tests inside 402 manifest entries\n", encoding="utf-8")
    stale = tmp_path / "stale.md"
    stale.write_text("357 schema tests in gold (13)\n", encoding="utf-8")

    assert doc.check_stale([clean]) == []
    errors = doc.check_stale([stale])
    assert len(errors) == 2


def test_check_placeholders_ignores_documented_open_items(tmp_path: Path) -> None:
    open_items = tmp_path / "open.md"
    open_items.write_text(
        "> **TODO markers.** Anything marked **TODO** needs a decision.\n"
        "Remove the marker when the work lands.\n",
        encoding="utf-8",
    )
    placeholders = tmp_path / "placeholder.md"
    placeholders.write_text("Date range (TODO)\n", encoding="utf-8")

    assert doc.check_placeholders([open_items]) == []
    errors = doc.check_placeholders([placeholders])
    assert len(errors) == 1
    assert "(TODO)" in errors[0]


def test_check_placeholders_flags_a_number_next_to_a_marker(tmp_path: Path) -> None:
    path = tmp_path / "number.md"
    path.write_text("Estimated total TODO: 42 rows\n", encoding="utf-8")

    errors = doc.check_placeholders([path])

    assert len(errors) == 1
    assert "TODO: 4" in errors[0]
    assert "measured number" in errors[0]


def test_check_links_reports_broken_relative_targets(tmp_path: Path) -> None:
    (tmp_path / "present.md").write_text("ok\n", encoding="utf-8")
    doc_file = tmp_path / "doc.md"
    doc_file.write_text(
        "[present](present.md)\n"
        "[absent](missing.md)\n"
        "[web](https://example.com/missing)\n"
        "[anchor](#section)\n",
        encoding="utf-8",
    )

    errors = doc.check_links([doc_file])

    assert len(errors) == 1
    assert "missing.md" in errors[0]


def test_doc_paths_cover_the_readme_and_the_docs_tree() -> None:
    paths = doc.doc_paths()

    assert doc.README in paths
    assert any(path.name == "DATA_QUALITY.md" for path in paths)
    assert len(paths) > 10


def test_main_checks_the_checked_in_readme_against_facts() -> None:
    assert doc.main(["--skip-facts"]) == 0


def test_main_write_rewrites_the_readme_regions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "README.md"
    target.write_text(
        DEFINITION_LINE
        + "\n"
        + _region("glance", "stale")
        + "\n"
        + _region("quality", "stale")
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(doc, "README", target)

    assert doc.main(["--write", "--skip-facts"]) == 0

    written = target.read_text(encoding="utf-8")
    assert "stale" not in written
    assert doc.check_regions(written, _checked_in_facts()) == []
