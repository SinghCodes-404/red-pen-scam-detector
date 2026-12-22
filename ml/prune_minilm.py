"""Shrink the base model's vocabulary from 250,037 word pieces to those this app can meet.

Four fifths of the original model is a table of word pieces for about 100 languages.
Keeping Latin and Devanagari pieces makes training faster and the final file small.
"""
import json
import re
from pathlib import Path

import pandas as pd
import torch
from tokenizers import Tokenizer
from transformers import AutoModelForSequenceClassification, XLMRobertaTokenizerFast

RAW, OUT = Path("data/raw/minilm"), Path("data/minilm_small")

if __name__ == "__main__":
    tokenizer = XLMRobertaTokenizerFast.from_pretrained(RAW)
    spec = json.loads(tokenizer.backend_tokenizer.to_str())
    vocab = spec["model"]["vocab"]
    data = pd.read_csv("data/messages.csv", keep_default_na=False)
    texts = data.clean[data.split == "train"].str[:600].tolist()
    seen = set()
    for i in range(0, len(texts), 2000):
        for ids in tokenizer(texts[i:i + 2000])["input_ids"]:
            seen.update(ids)
    plain = re.compile(r"^[▁\x20-\x7e£€₹।\u0900-\u097f]+$")
    keep = [i for i, (piece, _) in enumerate(vocab) if i < 4 or i in seen or (i < 60_000 and plain.match(piece))]
    if vocab[-1][0] == "<mask>" and len(vocab) - 1 not in keep:
        keep.append(len(vocab) - 1)
    new_id = {vocab[i][0]: n for n, i in enumerate(keep)}
    spec["model"]["vocab"] = [vocab[i] for i in keep]
    for token in spec["added_tokens"]:
        token["id"] = new_id[token["content"]]
    for special in spec["post_processor"].get("special_tokens", {}).values():
        special["ids"] = [new_id[t] for t in special["tokens"]]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "tokenizer.json").write_text(json.dumps(spec, ensure_ascii=False))
    small = Tokenizer.from_file(str(OUT / "tokenizer.json"))
    model = AutoModelForSequenceClassification.from_pretrained(RAW, num_labels=3)
    table = model.get_input_embeddings().weight.data[torch.tensor(keep)]
    model.resize_token_embeddings(len(keep))
    model.get_input_embeddings().weight.data.copy_(table)
    model.save_pretrained(OUT)
    sample = "dear customer, aapka bank khata band ho jayega. आपका बिजली कनेक्शन"
    before, after = tokenizer.tokenize(sample), [t for t in small.encode(sample).tokens if t not in ("<s>", "</s>")]
    print(len(vocab), "->", len(keep), "| same pieces:", before == after, "|", sum(p.numel() for p in model.parameters()) / 1e6, "M parameters")
