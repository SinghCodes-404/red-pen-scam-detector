"""Build the message dataset from the original source files, using their own labels.

Three classes: 0 normal, 1 spam (unwanted advertising and junk), 2 scam.
Old "spam" labels stay spam. Only sources that say scam or fraud give class 2.

The first version of this project guessed labels from a keyword list whenever it
did not recognise a source's label column. This script never guesses: an unknown
label value stops the build.

    python ml/build_messages.py --raw <folder with the old source files> --new data/raw --out data
"""
import argparse
import hashlib
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1]))
from detector.text import normalize  # noqa: E402

LABELS = {
    "enron": {"spam": 1, "ham": 0},
    "phishing_email": {"Phishing Email": 1, "Safe Email": 0},
    "jobs": {1: 2, 0: 0},
    "uci_sms": {"spam": 1, "ham": 0},
    "indian_sms": {"spam": 1, "ham": 0},
    "synthetic": {"scam": 2, "safe": 0},
    "smishing": {"spam": 1, **{kind: 2 for kind in (
        "banking", "delivery", "government", "telecom", "others", "wrong number", "hey mum/dad")}},
}
# Languages that also have normal messages in the data. Others would teach "foreign means scam".
SMISHING_LANGUAGES = ("English", "Hindi")
# Large sources are capped so that no single one dominates.
CAPS = {("nus_sms", 0): 12_000, ("enron", 0): 5_000, ("enron", 1): 5_000, ("jobs", 0): 5_000}
PRIME = (1 << 31) - 1


def clean(text) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def to_class(source: str, value) -> int:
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


def load(raw: Path, new: Path) -> pd.DataFrame:
    rows = []
    enron = pd.read_csv(raw / "enron_spam_data.csv", low_memory=False).fillna("")
    for subject, body, label in zip(enron["Subject"], enron["Message"], enron["Spam/Ham"]):
        rows.append((f"{subject} {body}", to_class("enron", label), "enron", ""))
    mail = pd.read_csv(raw / "Phishing_Email.csv").dropna(subset=["Email Text"])
    for text, label in zip(mail["Email Text"], mail["Email Type"]):
        rows.append((text, to_class("phishing_email", label), "phishing_email", ""))
    jobs = pd.read_csv(raw / "fake_job_postings.csv").fillna("")
    for title, body, label in zip(jobs["title"], jobs["description"], jobs["fraudulent"]):
        rows.append((f"{title} {body}", to_class("jobs", label), "jobs", ""))
    with open(raw / "SMSSpamCollection", encoding="utf-8") as handle:
        for line in handle:
            label, text = line.rstrip("\n").split("\t", 1)
            rows.append((text, to_class("uci_sms", label), "uci_sms", ""))
    # The NUS corpus holds donated personal messages and has no spam label: benign.
    sql = (raw / "smsCorpus_en_2015.03.09_all.sql").read_text(encoding="utf-8", errors="replace")
    for text, country in parse_nus_sql(sql):
        rows.append((text, 0, "nus_sms", country))

    indian = pd.read_excel(new / "indian/revisedindiandataset.xls").dropna(subset=["msg", "label"])
    for text, label in zip(indian["msg"], indian["label"]):
        rows.append((text, to_class("indian_sms", label), "indian_sms", "India"))
    smishing = pd.read_csv(new / "imc25/final_dataset_output.csv", low_memory=False)
    smishing = smishing[smishing["language"].isin(SMISHING_LANGUAGES)].dropna(subset=["text", "scam_type"])
    for text, kind in zip(smishing["text"], smishing["scam_type"]):
        text = re.sub(r"^\[['\"]|['\"]\]$", "", str(text).strip())
        rows.append((text, to_class("smishing", kind), "smishing", ""))
    synthetic = pd.read_csv(new / "synthetic/synthetic_audited.csv")
    for text, label in zip(synthetic["text"], synthetic["label"]):
        rows.append((text, to_class("synthetic", label), "synthetic", "India"))

    data = pd.DataFrame(rows, columns=["text", "label", "source", "country"])
    data["text"] = data["text"].map(clean)
    data = data[(data["text"].str.len() >= 3) & (data["text"].str.lower() != "empty")]
    data["clean"] = data["text"].map(normalize)
    # A text that is only a link or a number says nothing about the wording.
    return data[data["clean"].str.replace(r"linkmark|phonemark|emailmark|[\W\d_]", "", regex=True).str.len() >= 2]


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


def build(raw: Path, new: Path) -> pd.DataFrame:
    data = load(raw, new).drop_duplicates("clean").reset_index(drop=True)
    data["group"] = near_duplicate_groups(data["clean"].tolist())
    # A group whose members disagree on the label is unusable.
    data = data[data.groupby("group")["label"].transform("nunique") == 1]
    # Keep one copy of each template so that repeated campaigns do not inflate scores.
    data = data.drop_duplicates("group").reset_index(drop=True)
    part = [data[(data["source"] == source) & (data["label"] == label)].sample(frac=1, random_state=0).head(
        CAPS.get((source, label), len(data))) for source, label in data.groupby(["source", "label"]).groups]
    data = pd.concat(part).sample(frac=1, random_state=0).reset_index(drop=True)
    data["split"] = split(data)
    data.loc[data["source"] == "synthetic", "split"] = "train"  # written by AI: never used for testing
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--new", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, default=Path("data"))
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True)
    result = build(args.raw, args.new)
    result.to_csv(args.out / "messages.csv", index=False)
    print(result.groupby(["source", "label", "split"]).size().unstack())
