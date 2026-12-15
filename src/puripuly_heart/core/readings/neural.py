import hashlib
import json
import logging
import threading
import unicodedata
from functools import lru_cache

from puripuly_heart.config.paths import default_models_dir

FILES = {
    "model-int8.onnx": (
        111703810,
        "c080dffd8785b2a8443ddcfe1c268d36145bd4c34a9f9102e6be8017330b0408",
    ),
    "vocab.txt": (236001, "e21d5c1dbce89cc21bf82a9940656214d5313035f7d567f9654aefa320cf64d5"),
    "added_tokens.json": (1155, "d846fd146db3130595997e00f60474e2b451a01cd3c821b8d9ad2a3ea919a700"),
    "label_encoder.json": (
        15084,
        "c3c11255ab759e7af7a53a46fb2ff4026e390df92cbc9422c60c36cf5bf0f4a7",
    ),
}
_lock = threading.Lock()
_logger = logging.getLogger(__name__)


def directory():
    return default_models_dir() / "yomikata-v1"


def verify(path):
    size, digest = FILES[path.name]
    with path.open("rb") as src:
        if path.stat().st_size != size or hashlib.file_digest(src, "sha256").hexdigest() != digest:
            raise ValueError("Invalid Yomikata asset")


@lru_cache(maxsize=1)
def _labels():
    path = directory() / "label_encoder.json"
    if not path.is_file():
        return {}, {}
    verify(path)
    classes = json.loads(path.read_bytes())["class_to_index"]
    labels = {index: tuple(label.split(":")) for label, index in classes.items() if ":" in label}
    choices = {}
    for word, reading in labels.values():
        choices.setdefault(word, set()).add(reading)
    return labels, choices


@lru_cache(maxsize=1)
def _load():
    import onnxruntime as ort

    root = directory()
    for name in FILES:
        verify(root / name)
    vocab = {
        w: i for i, w in enumerate((root / "vocab.txt").read_text(encoding="utf8").splitlines())
    }
    vocab.update(json.loads((root / "added_tokens.json").read_bytes()))
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return vocab, ort.InferenceSession(
        str(root / "model-int8.onnx"), options, providers=["CPUExecutionProvider"]
    )


def _pieces(word, vocab):
    word = unicodedata.normalize("NFKC", word)
    if len(word) > 100:
        return [1]
    pieces = []
    start = 0
    while start < len(word):
        for end in range(len(word), start, -1):
            piece = ("" if not start else "##") + word[start:end]
            if piece in vocab:
                pieces.append(vocab[piece])
                start = end
                break
        else:
            return [1]
    return pieces


@lru_cache(maxsize=128)
def _predict(words, targets):
    import numpy as np

    labels, _ = _labels()
    vocab, model = _load()
    ids = [2]
    offsets = []
    for word in words:
        offsets.append(len(ids))
        ids.extend(_pieces(word, vocab))
    if len(ids) > 127:
        return {}
    ids.append(3)
    inputs = np.array([ids], dtype=np.int64)
    logits = model.run(
        ["logits"],
        {
            "input_ids": inputs,
            "attention_mask": np.ones_like(inputs),
            "token_type_ids": np.zeros_like(inputs),
        },
    )[0][0]
    result = {}
    for i in targets:
        row = logits[offsets[i]]
        best = int(row.argmax())
        if (
            best in labels
            and labels[best][0] == words[i]
            and 1 / np.exp(row - row[best]).sum() >= 0.95
        ):
            result[i] = labels[best][1]
    return result


_disabled = False


def disambiguate(tokens: list[tuple[int, str, str]], eligible: set[int]) -> dict[int, str]:
    global _disabled
    if _disabled or not eligible or not 2 <= len(tokens) <= 126:
        return {}
    try:
        _, choices = _labels()
        if not choices:
            return {}
        targets = tuple(
            i
            for i, (_, word, reading) in enumerate(tokens)
            if i in eligible and reading in choices.get(word, ())
        )
        if not targets or sum(word.isalnum() for _, word, _ in tokens) < 2:
            return {}
        with _lock:
            if not _disabled:
                return _predict(tuple(word for _, word, _ in tokens), targets)
    except Exception:
        _disabled = True
        _logger.warning(
            "Neural Japanese readings unavailable. Using dictionary readings until restart."
        )
    return {}
