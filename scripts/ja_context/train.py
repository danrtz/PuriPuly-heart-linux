import gzip
import hashlib
import json
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix

from puripuly_heart.core.readings.compact import PAIRS, features

HERE = Path(__file__).resolve().parent


def samples(path):
    with zipfile.ZipFile(path) as archive:
        for member in archive.namelist():
            if not member.endswith(".txt"):
                continue
            for row in archive.read(member).decode().split("行番号: ")[1:]:
                lines = row.splitlines()
                if len(lines) < 4:
                    continue
                text = lines[1].split("\t")[0]
                if not 4 <= len(text) <= 120:
                    continue
                off = 0
                for line in lines[3:]:
                    fields = line.split("\t")
                    if len(fields) != 3:
                        continue
                    word, reading, kind = fields
                    if kind == "分かち書き":
                        continue
                    if not text.startswith(word, off):
                        break
                    if kind == "漢字" and word in PAIRS:
                        yield word, reading, text[max(off - 7, 0) : off], text[
                            off + len(word) : off + len(word) + 7
                        ]
                    off += len(word)


def gather(path):
    data = defaultdict(list)
    for w, r, left, t in samples(path):
        a, b = PAIRS[w]
        if r not in (a, b, a.replace("ほう", "ほー")):
            continue
        if w == "行" and not t.startswith("っ"):
            continue
        data[w].append((left, t, int(r == b)))
    for line in (HERE / "labels.tsv").read_text().splitlines():
        w, left, t, pos = line.split("\t")
        data[w].extend([(left, t, int(pos))] * (55 if w == "方" else 6))
    lines = iter((HERE / "frames.txt").read_text().splitlines())
    for header in lines:
        w, y = header.split()
        left = next(lines).split()
        right = next(lines).split()
        data[w].extend(
            [(left_part, t, int(y)) for left_part in left for t in right] * (6 if w == "方" else 5)
        )
    return data


def train(samples):
    rng = np.random.default_rng(43)
    fs = [tuple(features(left, t)) for left, t, y in samples]
    vocab = {
        s: i
        for i, (s, count) in enumerate(Counter(f for row in fs for f in row).most_common(1700))
        if count >= 4
    }
    idx = [[vocab[f] for f in row if f in vocab] for row in fs]
    indices = np.array([x for row in idx for x in row])
    X = csr_matrix(
        (np.ones(len(indices), dtype=np.float32), indices, np.cumsum([0] + list(map(len, idx)))),
        shape=(len(idx), len(vocab)),
    )
    y = np.array([r[2] for r in samples], dtype=np.float32)
    W = rng.normal(0, 0.035, (len(vocab), 8)).astype("f")
    V = rng.normal(0, 0.3, 8).astype("f")
    for epoch in range(12):
        order = rng.permutation(len(y))
        for i in range(0, len(y), 128):
            ix = order[i : i + 128]
            x = X[ix]
            h = np.tanh(x @ W)
            error = (1 / (1 + np.exp(-(h @ V))) - y[ix]) / 128
            d = error[:, None] * V * (1 - h * h)
            W -= 0.32 * (x.T @ d)
            V -= 0.32 * (h.T @ error)
    scale = float(abs(W).max()) / 127
    return (
        {k: np.rint(W[i] / scale).astype(int).tolist() for k, i in vocab.items()},
        V.tolist(),
        scale,
    )


if __name__ == "__main__":
    source = Path(sys.argv[1])
    with source.open("rb") as archive:
        if (
            hashlib.file_digest(archive, "sha256").hexdigest()
            != "8df5aa0722686cf6c9a2a87f4786ceb5453be8c7a7fe1259c457b1f261215500"
        ):
            raise ValueError("Expected the documented NDL Aozora archive")
    data = gather(source)
    models = {w: train(data[w]) for w in PAIRS}
    path = HERE.parents[1] / "src/puripuly_heart/data/ja_context.json.gz"
    path.write_bytes(
        gzip.compress(
            json.dumps(models, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0
        )
    )
