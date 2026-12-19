"""Exercise the local activation prompt with synthetic data only."""

import pytest

from models import User
from scripts import activate_owner


def answer_prompts(monkeypatch, email, first, second):
    monkeypatch.setattr("builtins.input", lambda prompt: email)
    replies = iter([first, second])
    monkeypatch.setattr(activate_owner, "getpass", lambda prompt: next(replies))


def test_owner_prompt_updates_original_account(session, monkeypatch, capsys):
    phrase = "temporary fixture words"
    answer_prompts(monkeypatch, "OWNER@example.org", phrase, phrase)
    activate_owner.main()
    output = capsys.readouterr().out
    assert phrase not in output
    assert "Account activated" in output
    user = session.get(User, 1)
    assert user.email == "owner@example.org"
    assert activate_owner.hasher.verify(user.password_hash, phrase)
    answer_prompts(monkeypatch, "other@example.org", phrase, phrase)
    with pytest.raises(SystemExit, match="No unclaimed"):
        activate_owner.main()


@pytest.mark.parametrize("a, b", [("short", "short"), ("one value", "different value")])
def test_bad_password_leaves_original_account_unchanged(session, monkeypatch, a, b):
    answer_prompts(monkeypatch, "owner@example.org", a, b)
    with pytest.raises(SystemExit):
        activate_owner.main()
    assert session.get(User, 1).password_hash == "placeholder"


def test_activation_cannot_merge_an_existing_login(session, monkeypatch):
    session.add(User(email="taken@example.org", password_hash="fixture"))
    session.commit()
    phrase = "another fixture phrase"
    answer_prompts(monkeypatch, "taken@example.org", phrase, phrase)
    with pytest.raises(SystemExit, match="unused email"):
        activate_owner.main()
    assert session.get(User, 1).email == "me@test.local"
