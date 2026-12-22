"""tests/needs.py both ways (ruling 5 of 2026-12-12): a missing requirement skips with an allowed reason in the public
tree and fails in the development repository; a present one does neither."""

import pytest

from tests import needs


def test_present_requirements_pass_in_either_tree(monkeypatch):
    for dev in (True, False):
        monkeypatch.setattr(needs, "development_repo", lambda: dev)
        needs.inputs("README.md")
        needs.history("HEAD")


@pytest.mark.parametrize("call", [lambda: needs.inputs("no/such/file.yaml"),
                                  lambda: needs.history("0000000000000000000000000000000000000001")])
def test_missing_skips_with_an_allowed_reason_in_the_public_tree(monkeypatch, call):
    monkeypatch.setattr(needs, "development_repo", lambda: False)
    with pytest.raises(pytest.skip.Exception) as e:
        call()
    assert str(e.value).startswith("allowed-skip: ")


@pytest.mark.parametrize("call", [lambda: needs.inputs("no/such/file.yaml"),
                                  lambda: needs.history("0000000000000000000000000000000000000001")])
def test_missing_fails_in_the_development_repository(monkeypatch, call):
    monkeypatch.setattr(needs, "development_repo", lambda: True)
    with pytest.raises(pytest.fail.Exception):
        call()


def test_this_is_the_development_repository_or_the_public_tree_by_one_file():
    assert needs.development_repo() == (needs.ROOT / "orchestrator" / "qualification.py").exists()
