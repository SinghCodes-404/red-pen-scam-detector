"""Judge the whole system, and its parts, on held-out messages with their original wording."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1]))
from detector.service import Detector  # noqa: E402
from detector.tactics import find_tactics  # noqa: E402

if __name__ == "__main__":
    detector = Detector(Path("models"))
    data = pd.read_csv("data/messages.csv", keep_default_na=False)
    test = data[data.split == "test"]
    test = test.groupby(["source", "label"]).head(300).copy()
    results = [detector.check(t[:5000]) for t in test.text]
    test["scam"] = [r["level"] == "scam" for r in results]
    test["warned"] = [r["level"] != "clear" for r in results]
    test["model_only"] = [r["checks"]["wording"] == "scam" for r in results]
    test["rules_only"] = [sum(t.points for t, _, _ in find_tactics(x)) >= 1.5 for x in test.text]
    test["kind"] = test.label.map({0: "normal", 1: "spam", 2: "scam"})
    table = test.groupby(["kind", "source"]).agg(n=("scam", "size"), called_scam=("scam", "mean"), warned=("warned", "mean"),
                                                 model_only=("model_only", "mean"), rules_only=("rules_only", "mean")).round(3)
    print(detector.messages.name); print(table.to_string())
    table.to_csv(f"models/system_{detector.messages.name}.csv")
    if "-v" in sys.argv:
        bad = test[(test.label == 0) & test.scam | (test.label == 2) & ~test.warned]
        for _, row in bad.groupby("kind").head(25).iterrows():
            print(row.kind, row.source, "|", row.text[:170])
