"""The message model. Uses the transformer when it is present, else the TF-IDF model."""
import json
from pathlib import Path

import numpy as np

from .text import normalize

NORMAL, SPAM, SCAM = 0, 1, 2


class MessageModel:
    def __init__(self, folder: Path):
        onnx = folder / "message_model.onnx"
        if onnx.exists():
            import onnxruntime
            from tokenizers import Tokenizer
            self.name = "transformer"
            options = onnxruntime.SessionOptions()
            options.intra_op_num_threads = 2
            self._session = onnxruntime.InferenceSession(str(onnx), options, providers=["CPUExecutionProvider"])
            self._tokenizer = Tokenizer.from_file(str(folder / "message_tokenizer.json"))
            self._tokenizer.enable_truncation(96)
            self.limits = json.loads((folder / "message_limits.json").read_text())
            self._predict = self._transformer
        else:
            import joblib
            saved = joblib.load(folder / "messages_tfidf.joblib")
            self.name, self.limits, self._predict = "tfidf", saved["limits"], saved["model"].predict_proba

    def _transformer(self, texts):
        self._tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        encoded = self._tokenizer.encode_batch(list(texts))
        logits = self._session.run(None, {
            "input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in encoded], dtype=np.int64)})[0]
        power = np.exp(logits - logits.max(axis=1, keepdims=True))
        return power / power.sum(axis=1, keepdims=True)

    def predict(self, texts) -> np.ndarray:
        """Chances of [normal, spam, scam] for each text."""
        return self._predict([normalize(t) for t in texts])
