"""TF-IDF and logistic regression: the model anything bigger has to beat.

Reports recall when at most 1% of normal messages are flagged, on the held-out
split and with each labelled source left out of training in turn.
"""
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline, make_union


def mask(text: str) -> str:
    import re
    text = re.sub(r"(?:https?\s?:\s?/\s?/|www\s?\.)\s?\S+", " URL ", text.lower())
    return re.sub(r"\d+", "0", text)[:2000]


def model():
    return make_pipeline(
        make_union(TfidfVectorizer(preprocessor=mask, ngram_range=(1, 2), min_df=3, max_features=100_000, sublinear_tf=True),
                   TfidfVectorizer(preprocessor=mask, analyzer="char_wb", ngram_range=(3, 4), min_df=5, max_features=100_000, sublinear_tf=True)),
        SGDClassifier(loss="log_loss", alpha=1e-6, class_weight="balanced", random_state=0, max_iter=30))


def score(y, p, threshold):
    """`threshold` comes from validation data, so the real false alarm rate can exceed 1%."""
    y, flagged = np.asarray(y), np.asarray(p) >= threshold
    return dict(n=len(y), positives=int(y.sum()), recall=flagged[y == 1].mean(),
                false_alarms=flagged[y == 0].mean(), pr_auc=average_precision_score(y, p))


def run(held_out):
    data = pd.read_csv("data/messages.csv", keep_default_na=False)
    keep = data[data.source != held_out] if held_out else data
    train, val = keep[keep.split == "train"], keep[keep.split == "val"]
    test = data[data.source == held_out] if held_out else data[data.split == "test"]
    fitted = model().fit(train.text, train.label)
    threshold = np.quantile(fitted.predict_proba(val.text[val.label == 0])[:, 1], 0.99)
    p = fitted.predict_proba(test.text)[:, 1]
    rows = [dict(trained_without=held_out or "-", tested_on="all" if not held_out else held_out, **score(test.label, p, threshold))]
    if not held_out:
        for source, part in test.groupby("source"):
            if part.label.nunique() == 2:
                rows.append(dict(trained_without="-", tested_on=source, **score(part.label, p[test.source == source], threshold)))
    return rows


if __name__ == "__main__":
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 2) as pool:
        jobs = pool.map(run, [None, "enron", "phishing_email", "uci_sms", "jobs"])
        print(pd.DataFrame([row for rows in jobs for row in rows]).round(3).to_string(index=False))
