"""campaign.file_of: a campaign file in campaigns/ or campaigns/final/ (2026-11-11)."""

from __future__ import annotations

import pytest

from orchestrator import campaign
from tests import needs


def test_file_of_finds_both_locations_and_refuses_an_unknown_name() -> None:
    needs.inputs("campaigns/e3_main.yaml")
    assert campaign.file_of("final_e3_main").parent.name == "final"
    assert campaign.file_of("e3_main").parent.name == "campaigns"
    with pytest.raises(FileNotFoundError):
        campaign.file_of("no_such_campaign")
