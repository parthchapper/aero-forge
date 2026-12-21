"""P7: which finalists the critic sees, the report's Refine / Wind tunnel / Timings sections."""

from aeroforge.acceptance import critic_ids


def _row(fid: str, refine: str | None) -> dict:
    return {"id": fid, "refine": refine, "feasible": refine is not None}


def test_the_critic_sees_only_repaired_finalists_when_any_exist() -> None:
    rows = [
        _row("f00", "PARTIAL"),
        _row("f01", "REPAIRED"),
        _row("f02", "CANNOT REPAIR"),
        _row("f03", "REPAIRED (LOOK ADJUSTED)"),
    ]
    assert critic_ids(["f00", "f01", "f02", "f03"], rows, 3) == ["f01", "f03"]


def test_without_a_repaired_finalist_the_critic_sees_the_first_preferred() -> None:
    rows = [_row("f00", "PARTIAL"), _row("f01", None), _row("f02", "CANNOT REPAIR")]
    assert critic_ids(["f02", "f00", "f01"], rows, 2) == ["f02", "f00"]


def test_at_most_n_repaired_are_given() -> None:
    rows = [_row(f"f0{i}", "REPAIRED") for i in range(5)]
    assert critic_ids([r["id"] for r in rows], rows, 3) == ["f00", "f01", "f02"]
