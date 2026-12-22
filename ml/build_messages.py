"""Build the message dataset from the original source files, using their own labels.

The first version of this project guessed labels from a keyword list whenever it
did not recognise a source's label column. This script never guesses: an unknown
label value stops the build.

    python ml/build_messages.py --raw <folder with the source files> --out data
"""
import argparse
import hashlib
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

LABELS = {
    "enron": {"spam": 1, "ham": 0},
    "phishing_email": {"Phishing Email": 1, "Safe Email": 0},
    "jobs": {1: 1, 0: 0},
    "uci_sms": {"spam": 1, "ham": 0},
}
PRIME = (1 << 31) - 1


def clean(text) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def to_binary(source: str, value) -> int:
    try:
        return LABELS[source][value]
    except KeyError:
        raise ValueError(f"unknown label {value!r} in source {source!r}") from None


def parse_nus_sql(sql: str):
    """Yield (message, country) from the NUS SMS corpus MySQL dump."""
    field = r"'((?:[^'\\]|\\.|'')*)'"
    row = re.compile(r"\(" + ",".join([field] * 18) + r",\d+\)")
    unescape = {"n": " ", "r": " ", "t": " "}
    for match in row.finditer(sql):
        text = re.sub(r"\\(.)", lambda m: unescape.get(m[1], m[1]), match[6])
        yield text.replace("''", "'"), match[8]


def load(raw: Path) -> pd.DataFrame:
    rows = []
    enron = pd.read_csv(raw / "enron_spam_data.csv", low_memory=False).fillna("")
    for subject, body, label in zip(enron["Subject"], enron["Message"], enron["Spam/Ham"]):
        rows.append((f"{subject} {body}", to_binary("enron", label), "enron", ""))
    mail = pd.read_csv(raw / "Phishing_Email.csv").dropna(subset=["Email Text"])
    for text, label in zip(mail["Email Text"], mail["Email Type"]):
        rows.append((text, to_binary("phishing_email", label), "phishing_email", ""))
    jobs = pd.read_csv(raw / "fake_job_postings.csv").fillna("")
    for title, body, label in zip(jobs["title"], jobs["description"], jobs["fraudulent"]):
        rows.append((f"{title} {body}", to_binary("jobs", label), "jobs", ""))
    with open(raw / "SMSSpamCollection", encoding="utf-8") as handle:
        for line in handle:
            label, text = line.rstrip("\n").split("\t", 1)
            rows.append((text, to_binary("uci_sms", label), "uci_sms", ""))
    # The NUS corpus holds donated personal messages and has no spam label: benign.
    sql = (raw / "smsCorpus_en_2015.03.09_all.sql").read_text(encoding="utf-8", errors="replace")
    for text, country in parse_nus_sql(sql):
        rows.append((text, 0, "nus_sms", country))

    data = pd.DataFrame(rows, columns=["text", "label", "source", "country"])
    data["text"] = data["text"].map(clean)
    return data[(data["text"].str.len() >= 3) & (data["text"].str.lower() != "empty")]


def shingles(text: str) -> np.ndarray:
    words = re.sub(r"[^\w]+", " ", re.sub(r"\d+", "0", text.lower())).split()[:300]
    grams = {" ".join(words[i:i + 3]) for i in range(max(1, len(words) - 2))}
    return np.array([int.from_bytes(hashlib.blake2b(g.encode(), digest_size=4).digest(), "big") % PRIME
                     for g in grams], dtype=np.int64)


def near_duplicate_groups(texts, bands: int = 12, rows: int = 5) -> np.ndarray:
    """MinHash LSH and union-find: similar texts receive the same group id."""
    rng = np.random.default_rng(0)
    a = rng.integers(1, PRIME, bands * rows, dtype=np.int64)
    b = rng.integers(0, PRIME, bands * rows, dtype=np.int64)
    parent = list(range(len(texts)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    buckets = [dict() for _ in range(bands)]
    for i, text in enumerate(texts):
        signature = ((np.outer(shingles(text), a) + b) % PRIME).min(axis=0).reshape(bands, rows)
        for band, bucket in zip(signature, buckets):
            j = bucket.setdefault(band.tobytes(), i)
            if j != i:
                parent[find(i)] = find(j)
    return np.array([find(i) for i in range(len(texts))])


def split(data: pd.DataFrame, seed: int = 42) -> pd.Series:
    """80/10/10 by near-duplicate group, stratified by source and label."""
    rng = np.random.default_rng(seed)
    result = pd.Series("train", index=data.index)
    first = data.drop_duplicates("group")
    for _, part in first.groupby(["source", "label"]):
        groups = rng.permutation(part["group"].to_numpy())
        tenth = max(1, round(len(groups) * 0.1))
        result[data["group"].isin(groups[:tenth])] = "test"
        result[data["group"].isin(groups[tenth:2 * tenth])] = "val"
    return result


def build(raw: Path) -> pd.DataFrame:
    data = load(raw).drop_duplicates("text").reset_index(drop=True)
    data["group"] = near_duplicate_groups(data["text"].tolist())
    # A group whose members disagree on the label is unusable.
    data = data[data.groupby("group")["label"].transform("nunique") == 1]
    # Keep one copy of each template so that repeated campaigns do not inflate scores.
    data = data.drop_duplicates("group").reset_index(drop=True)
    data["split"] = split(data)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("data"))
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True)
    result = build(args.raw)
    result.to_csv(args.out / "messages.csv", index=False)
    print(result.groupby(["source", "label", "split"]).size().unstack())
    print(result[result["source"] == "nus_sms"]["country"].value_counts().head(5))
