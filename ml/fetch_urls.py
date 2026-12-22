"""Read only the small columns of PhreshPhish over HTTP. The 36 GB of saved pages stay remote."""
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import duckdb

BASE = "https://huggingface.co/datasets/phreshphish/phreshphish/resolve/main/"


def fetch(name):
    for attempt in range(4):
        try:
            con = duckdb.connect()
            con.execute("install httpfs; load httpfs; set http_timeout=60; set threads=2; set memory_limit='400MB'")
            frame = con.execute(f"select url, label, target, date from read_parquet('{BASE + name}')").df()
            frame["split"] = "test" if "test-" in name else "train"
            return frame
        except duckdb.Error as error:
            last = error
    raise last


if __name__ == "__main__":
    import pandas as pd
    info = json.load(urllib.request.urlopen("https://huggingface.co/api/datasets/phreshphish/phreshphish"))
    names = [s["rfilename"] for s in info["siblings"] if s["rfilename"].endswith(".parquet")]
    with ThreadPoolExecutor(5) as pool:
        data = pd.concat(pool.map(fetch, names), ignore_index=True)
    data.to_csv(sys.argv[1], index=False)
    print(len(data), data.groupby(["split", "label"]).agg(n=("url", "size"), first=("date", "min"), last=("date", "max")))
