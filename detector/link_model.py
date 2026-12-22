"""The link model: how much a link's own text resembles known phishing links."""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .url_features import features


def _logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


class LinkModel:
    def __init__(self, folder: Path):
        saved = joblib.load(folder / "links.joblib")
        self._boost, self._grams = saved["boosting"], saved["grams"]
        self.threshold = saved["threshold"]

    def predict(self, urls) -> np.ndarray:
        table = pd.DataFrame([features(u) for u in urls])
        joined = _logit(self._boost.predict_proba(table)[:, 1]) + _logit(self._grams.predict_proba(urls)[:, 1])
        return 1 / (1 + np.exp(-joined / 2))
