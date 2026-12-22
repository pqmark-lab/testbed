"""orchestrator.e2_summary: the campaign-file lookup covers campaigns/final/ (2026-11-10)."""

from __future__ import annotations

from tests import needs


def test_e2_summary_finds_a_final_campaign_file_by_its_recorded_hash() -> None:
    """2026-11-10: e2_summary looked only in campaigns/, so every final_e2_main run's index step failed."""
    import hashlib

    from orchestrator import e2_summary
    needs.history("86b1a06466f388dec6eb84b9175ab60b31804bd6")
    raw = e2_summary.campaign_file("86b1a06466f388dec6eb84b9175ab60b31804bd6", "final_e2_main",
                                   "aadc6c2db64d8065dd27fe9ce2acbef2c3690c0bb9ca566d090e0ed456d2207d")
    assert hashlib.sha256(raw).hexdigest() == "aadc6c2db64d8065dd27fe9ce2acbef2c3690c0bb9ca566d090e0ed456d2207d"
