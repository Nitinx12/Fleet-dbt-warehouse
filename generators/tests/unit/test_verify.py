"""Unit tests for verify result model + report + read-only categories."""

from __future__ import annotations

from generators.verify import report
from generators.verify._result import Result, failed, finding, passed


def test_result_normalises_keys() -> None:
    r = Result(check="c", status="PASS", table="t", keys={"id": 1})
    assert r.keys == [{"id": 1}]
    r2 = Result(check="c", status="PASS", table="t", keys=None)  # type: ignore[arg-type]
    assert r2.keys == []


def test_render() -> None:
    assert passed("c", "t", "ok").render().startswith("PASS")
    assert failed("c", "t", "bad").render().startswith("FAIL")
    assert finding("c", "t", "note").render().startswith("FINDING")
    assert "[pipeline]" in finding("c", "t", "note").render()
    assert "[generator]" in failed("c", "t", "bad").render()


def test_summarize_separates_generator_and_pipeline() -> None:
    results = [
        passed("a", "t"),
        failed("b", "t", "generator issue"),
        finding("c", "t", "pipeline note"),
    ]
    s = report.summarize(results)
    assert s["passed"] == 1 and s["failed"] == 1 and s["findings"] == 1
    assert len(s["generator_problems"]) == 1
    assert len(s["pipeline_findings"]) == 1
    assert report.any_fail(results) is True
    assert report.any_fail([passed("a", "t"), finding("c", "t", "x")]) is False


def test_write_report_only_own_output(tmp_path) -> None:
    results = [finding("c", "t", "x"), passed("a", "t")]
    path = report.write_report(results, manifest_path="m.json", report_dir=tmp_path)
    assert path.parent == tmp_path and path.name.startswith("verify-")
    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    assert "summary" in data and data["manifest"] == "m.json"
