"""Turn the trained transformer into one small file that runs on a plain CPU."""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import onnxruntime
import torch
from onnxruntime.quantization import QuantType, quantize_dynamic
from transformers import AutoModelForSequenceClassification

sys.path.insert(0, str(Path(__file__).parents[1]))
MODELS = Path("models")


class Plain(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, input_ids, attention_mask):
        return self.model(input_ids=input_ids, attention_mask=attention_mask).logits


if __name__ == "__main__":
    model = AutoModelForSequenceClassification.from_pretrained(MODELS / "minilm", attn_implementation="eager").eval()
    ids = torch.ones(2, 16, dtype=torch.long) * 10
    big, small = Path("data/message_full.onnx"), MODELS / "message_model.onnx"
    axes = {0: "batch", 1: "length"}
    torch.onnx.export(Plain(model), (ids, torch.ones_like(ids)), str(big), dynamo=False, opset_version=17,
                      input_names=["input_ids", "attention_mask"], output_names=["logits"],
                      dynamic_axes={"input_ids": axes, "attention_mask": axes, "logits": {0: "batch"}})
    quantize_dynamic(str(big), str(small), weight_type=QuantType.QInt8, per_channel=True)
    shutil.copy(MODELS / "minilm/tokenizer.json", MODELS / "message_tokenizer.json")
    shutil.copy(MODELS / "minilm/limits.json", MODELS / "message_limits.json")

    # The small file must agree with the original, and its limits are set on its own scores.
    import pandas as pd
    from detector.message_model import MessageModel
    data = pd.read_csv("data/messages.csv", keep_default_na=False)
    val = data[data.split == "val"]
    runner = MessageModel(MODELS)
    scores = np.concatenate([runner.predict(val.text[i:i + 32]) for i in range(0, len(val), 32)])
    before = np.load("data/val_probs.npy")
    normal = (val.label == 0).to_numpy()
    indian = normal & (val.source == "indian_sms").to_numpy()
    limits = dict(scam=max(float(np.quantile(scores[normal, 2], 0.99)), float(np.quantile(scores[indian, 2], 0.95))),
                  unwanted=float(np.quantile(1 - scores[normal, 0], 0.99)))
    (MODELS / "message_limits.json").write_text(json.dumps(limits))
    print(f"{small.stat().st_size / 1e6:.0f} MB, mean change in scam score {abs(scores[:, 2] - before[:, 2]).mean():.4f}, limits {limits}")
