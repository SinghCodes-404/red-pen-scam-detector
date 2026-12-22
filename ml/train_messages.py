"""Train and judge the message models: a small multilingual transformer against TF-IDF.

    python ml/train_messages.py tfidf|minilm [source to leave out]

The limit for calling something a scam is set on validation data so that 1% of normal
messages are flagged. The real false alarm rate on test data is reported beside it.
"""
import json
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

BASE, OUT = Path("data/minilm_small"), Path("models")
LENGTH, BATCH, EPOCHS = 96, 32, 4
REPEAT = 4  # genuine Indian bank, OTP and delivery texts are rare and matter most


def load(held_out=None):
    data = pd.read_csv("data/messages.csv", keep_default_na=False)
    keep = data[data.source != held_out]
    test = data[data.source == held_out] if held_out else data[data.split == "test"]
    train = keep[keep.split == "train"]
    genuine = train[(train.source == "indian_sms") & (train.label == 0)]
    train = pd.concat([train] + [genuine] * (REPEAT - 1)).sample(frac=1, random_state=0)
    return train, keep[keep.split == "val"], test


def fit_tfidf(train, val):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import SGDClassifier
    from sklearn.pipeline import make_pipeline, make_union
    model = make_pipeline(
        make_union(TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=60_000, sublinear_tf=True),
                   TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=5, max_features=80_000, sublinear_tf=True)),
        SGDClassifier(loss="log_loss", alpha=3e-6, class_weight="balanced", random_state=0))
    model.fit(train.clean, train.label)
    return model, lambda texts: model.predict_proba(texts)


def fit_minilm(train, val):
    import torch
    from tokenizers import Tokenizer
    from transformers import AutoModelForSequenceClassification, get_linear_schedule_with_warmup
    random.seed(0); np.random.seed(0); torch.manual_seed(0)
    tokenizer = Tokenizer.from_file(str(BASE / "tokenizer.json"))
    tokenizer.enable_truncation(LENGTH)
    model = AutoModelForSequenceClassification.from_pretrained(BASE, num_labels=3).cuda()

    def batches(texts, shuffle):
        ids = [e.ids for e in tokenizer.encode_batch(list(texts))]
        order = sorted(range(len(ids)), key=lambda i: len(ids[i]) + (random.random() * 8 if shuffle else 0))
        chunks = [order[i:i + BATCH] for i in range(0, len(order), BATCH)]
        if shuffle:
            random.shuffle(chunks)
        for chunk in chunks:
            padded = torch.nn.utils.rnn.pad_sequence([torch.tensor(ids[i]) for i in chunk], batch_first=True, padding_value=1)
            yield chunk, dict(input_ids=padded.cuda(), attention_mask=(padded != 1).long().cuda())

    def predict(texts):
        model.eval()
        result = np.zeros((len(texts), 3))
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
            for chunk, inputs in batches(texts, False):
                result[chunk] = model(**inputs).logits.float().softmax(-1).cpu().numpy()
        return result

    labels = torch.tensor(train.label.to_numpy())
    counts = np.bincount(train.label, minlength=3)
    weight = torch.tensor(np.sqrt(counts.sum() / (3 * counts)), dtype=torch.float32).cuda()
    steps = EPOCHS * (len(train) // BATCH + 1)
    optimizer = torch.optim.AdamW(model.parameters(), lr=5e-5, weight_decay=0.01)
    schedule = get_linear_schedule_with_warmup(optimizer, steps // 10, steps)
    scaler = torch.amp.GradScaler("cuda")
    for epoch in range(EPOCHS):
        model.train()
        for chunk, inputs in batches(train.clean, True):
            with torch.autocast("cuda", dtype=torch.float16):
                logits = model(**inputs).logits
            loss = torch.nn.functional.cross_entropy(logits.float(), labels[chunk].cuda(), weight=weight, label_smoothing=0.05)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer); scaler.update(); optimizer.zero_grad(); schedule.step()
        print("epoch", epoch + 1, "validation scam PR-AUC",
              round(average_precision_score(val.label == 2, predict(val.clean)[:, 2]), 4), flush=True)
    return (model, tokenizer), predict


def judge(kind, held_out, predict, val, test):
    p_val, p = predict(val.clean), predict(test.clean)
    scam_limit = float(np.quantile(p_val[(val.label == 0).to_numpy(), 2], 0.99))
    indian = ((val.label == 0) & (val.source == "indian_sms")).to_numpy()
    if indian.any():  # these are the hardest normal messages, so they get their own ceiling of 5%
        scam_limit = max(scam_limit, float(np.quantile(p_val[indian, 2], 0.95)))
    junk_limit = float(np.quantile(1 - p_val[(val.label == 0).to_numpy(), 0], 0.99))
    rows = []
    for source, part in [("all", test), *test.groupby("source")]:
        q, y = p[test.index.get_indexer(part.index)], part.label.to_numpy()
        rate = lambda mask, flags: round(float(flags[mask].mean()), 3) if mask.any() else None
        rows.append(dict(model=kind, left_out=held_out or "-", tested_on=source, n=len(part),
                         scams_caught=rate(y == 2, q[:, 2] >= scam_limit),
                         normal_called_scam=rate(y == 0, q[:, 2] >= scam_limit),
                         spam_called_scam=rate(y == 1, q[:, 2] >= scam_limit),
                         unwanted_caught=rate(y > 0, 1 - q[:, 0] >= junk_limit),
                         normal_called_unwanted=rate(y == 0, 1 - q[:, 0] >= junk_limit)))
    return pd.DataFrame(rows), dict(scam=scam_limit, unwanted=junk_limit)


if __name__ == "__main__":
    kind, held_out = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None
    train, val, test = load(held_out)
    model, predict = (fit_tfidf if kind == "tfidf" else fit_minilm)(train, val)
    table, limits = judge(kind, held_out, predict, val, test)
    print(table.to_string(index=False))
    OUT.mkdir(exist_ok=True)
    table.to_csv(OUT / f"messages_{kind}_{held_out or 'full'}.csv", index=False)
    if held_out is None:
        if kind == "tfidf":
            import joblib
            joblib.dump(dict(model=model, limits=limits), OUT / "messages_tfidf.joblib", compress=3)
        else:
            np.save("data/val_probs.npy", predict(val.clean))
            model[0].float().save_pretrained(OUT / "minilm"); model[1].save(str(OUT / "minilm/tokenizer.json"))
            (OUT / "minilm/limits.json").write_text(json.dumps(limits))
