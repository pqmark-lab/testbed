"""The error type of a campaign check and its message form. Split out of orchestrator/campaign.py at the clean-up (the decision of 2026-11-29); campaign.py imports
every name below under the same name, so `campaign.<name>` still resolves."""

from __future__ import annotations



class CampaignError(ValueError):
    pass



def _err(where: str, msg: str) -> CampaignError:
    return CampaignError(f"{where}: {msg}")
