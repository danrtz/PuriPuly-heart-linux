from unittest.mock import Mock

import numpy as np
import pytest

from puripuly_heart.core.readings import neural
from puripuly_heart.core.readings.japanese import adjusted_tokens


@pytest.fixture
def model(monkeypatch):
    neural._predict.cache_clear()
    monkeypatch.setattr(neural, "_disabled", False)
    labels = {1: ("今日", "こんにち"), 2: ("表", "おもて")}
    choices = {"今日": {"きょう", "こんにち"}, "表": {"ひょう", "おもて"}}
    monkeypatch.setattr(neural, "_labels", lambda: (labels, choices))
    session = Mock()
    vocab = {"今日": 5, "の": 6, "表": 7}
    monkeypatch.setattr(neural, "_load", lambda: (vocab, session))
    yield session
    neural._predict.cache_clear()


TOKENS = [(0, "今日", "きょう"), (2, "の", ""), (3, "表", "ひょう")]


def test_skips_clear_or_contextless_tokens(model):
    assert not neural.disambiguate([(0, "桜", "さくら"), (1, "が", "")], {0})
    assert not neural.disambiguate([(0, "表", "ひょう"), (1, "。", "")], {0})
    assert not neural.disambiguate(TOKENS, set())
    assert not neural.disambiguate(TOKENS * 43, {0})
    model.run.assert_not_called()


def test_shared_pass_and_cache(model):
    logits = np.zeros((1, 5, 3))
    logits[0, 1, 1] = 12
    logits[0, 3, 2] = 12
    model.run.return_value = [logits]
    for _ in range(2):
        assert list(adjusted_tokens("今日の表", TOKENS)) == [
            (0, "今日", "こんにち"),
            (2, "の", ""),
            (3, "表", "おもて"),
        ]
    model.run.assert_called_once()
    assert model.run.call_args.args[1]["input_ids"].tolist() == [[2, 5, 6, 7, 3]]


def test_uncertain_and_wrong_surface_keep_dictionary(model):
    logits = np.zeros((1, 5, 3))
    logits[0, 1, 1] = 1
    logits[0, 3, 1] = 12
    model.run.return_value = [logits]
    assert list(adjusted_tokens("今日の表", TOKENS)) == TOKENS


def test_failure_disables_retries_and_preserves_text(model):
    model.run.side_effect = RuntimeError()
    for _ in range(2):
        assert list(adjusted_tokens("今日の表", TOKENS)) == TOKENS
    model.run.assert_called_once()


def test_bad_asset(tmp_path):
    asset = tmp_path / "label_encoder.json"
    asset.write_bytes(b"{}")
    with pytest.raises(ValueError):
        neural.verify(asset)
