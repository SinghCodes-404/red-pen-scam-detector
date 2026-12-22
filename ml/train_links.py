"""Train and judge the link model.

Learned from the data audit: normal links in PhreshPhish nearly always have a path and
phishing links often do not, while PhiUSIIL is the exact opposite. So scheme and "www."
are dropped, and half of the normal links are cut down to their home page in training.
"""
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline

sys.path.insert(0, str(Path(__file__).parents[1]))
from detector.url_features import features, host_text, split_url  # noqa: E402

OLD = Path("../phishguard")
rng = np.random.default_rng(0)


def add_owner(frame):
    parts = [split_url(u) for u in frame.url]
    return frame.assign(owner=[p.owner if p else "" for p in parts])[lambda d: d.owner != ""]


def cap(frame, n):
    """At most n links per registered domain, so big sites do not dominate."""
    return frame.sample(frac=1, random_state=0).groupby(["y", "owner"]).head(n)


def home_pages(frame, share):
    pick = (frame.y == 0) & (rng.random(len(frame)) < share)
    return frame.assign(url=np.where(pick, [split_url(u).host for u in frame.url], frame.url))


def load():
    d = pd.read_csv("data/raw/phresh/urls.csv", keep_default_na=False)
    d["y"] = (d.label == "phish").astype(int)
    d = d.groupby(["split", "y"]).sample(60_000, random_state=0)
    d = add_owner(d)
    train, late = cap(d[d.split == "train"], 3), cap(d[d.split == "test"], 3)
    late = late[~late.owner.isin(set(train.owner))]  # new domains only, all later in time
    han = pd.read_csv(OLD / "ai-application-datasets/DATA/dataset_phishing.csv", usecols=["url", "status"])
    han = cap(add_owner(han.assign(y=(han.status == "phishing").astype(int))), 3)
    phi = pd.read_csv(OLD / "ai-application-datasets/DATA/phiusiil+phishing+url+dataset/PhiUSIIL_Phishing_URL_Dataset.csv",
                      usecols=["URL", "label"]).rename(columns={"URL": "url"})
    phi = phi.assign(y=1 - phi.label).groupby("y").sample(8_000, random_state=0)
    phi = cap(add_owner(phi), 3)
    phi = phi.assign(url=[split_url(u).host for u in phi.url])  # its paths are not trustworthy
    tank = pd.read_csv(OLD / "ai-application-datasets/Data 2/final_dataset_B.csv").rename(columns={"label": "y"})
    train = train[~train.owner.isin(set(han.owner) | set(phi.owner))]
    tests = {"PhreshPhish, later dates": late, "PhreshPhish, home pages only": home_pages(late, 1.0),
             "Hannousse 2020": han, "PhiUSIIL, domains only": phi, "PhishTank Nov 2025": add_owner(tank)}
    return train, tests


def table(urls):
    return pd.DataFrame([features(u) for u in urls])


def report(name, p, y, threshold):
    y = np.asarray(y)
    return dict(model=name, n=len(y), phishing=int(y.sum()), recall=(p[y == 1] >= threshold).mean(),
                false_alarms=(p[y == 0] >= threshold).mean(), auc=roc_auc_score(y, p))


if __name__ == "__main__":
    train, tests = load()
    owners = train.owner.drop_duplicates().sample(frac=1, random_state=1)
    held = set(owners[: len(owners) // 6])
    val, fit = home_pages(train[train.owner.isin(held)], 0.5), home_pages(train[~train.owner.isin(held)], 0.5)
    print("fit", len(fit), "val", len(val), {k: len(v) for k, v in tests.items()}, flush=True)

    boost = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, max_leaf_nodes=31, l2_regularization=1.0,
                                           min_samples_leaf=40, random_state=0).fit(table(fit.url), fit.y)
    grams = make_pipeline(TfidfVectorizer(preprocessor=host_text, analyzer="char", ngram_range=(2, 5), min_df=5,
                                          max_features=150_000, sublinear_tf=True),
                          SGDClassifier(loss="log_loss", alpha=3e-6, random_state=0)).fit(fit.url, fit.y)
    logit = lambda p: np.log(np.clip(p, 1e-6, 1 - 1e-6) / np.clip(1 - p, 1e-6, 1))
    scorers = {"boosting": lambda u: boost.predict_proba(table(u))[:, 1],
               "n-grams": lambda u: grams.predict_proba(u)[:, 1]}
    scorers["both"] = lambda u: 1 / (1 + np.exp(-(logit(scorers["boosting"](u)) + logit(scorers["n-grams"](u))) / 2))
    sys.path.insert(0, str(OLD / "github"))
    from feature_engineering import URL_FEATURE_COLS, extract_url_features
    import train_model  # retrained here with its own seeds: the saved file needs an older scikit-learn
    old = train_model.train(train_model.build_dataset())
    scorers["old forest"] = lambda u: old.predict_proba(pd.DataFrame([extract_url_features(x) for x in u])[URL_FEATURE_COLS])[:, 1]

    rows, limits = [], {}
    for name, scorer in scorers.items():
        limits[name] = 0.5 if name == "old forest" else np.quantile(scorer(val.url[val.y == 0]), 0.99)
        for test, frame in tests.items():
            rows.append(dict(test=test, **report(name, scorer(frame.url), frame.y, limits[name])))
    result = pd.DataFrame(rows).round(3)
    print(result.sort_values(["test", "model"]).to_string(index=False))
    calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0.01, y_max=0.99).fit(scorers["both"](val.url), val.y)
    Path("models").mkdir(exist_ok=True)
    joblib.dump(dict(boosting=boost, grams=grams, calibrator=calibrator, threshold=float(limits["both"])), "models/links.joblib", compress=3)
    result.to_csv("models/links_results.csv", index=False)
