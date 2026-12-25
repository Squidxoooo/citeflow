"""CPU inference with the tokenizer, pooling and decoding steps visible."""

import os
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


def low_memory():
    return os.getenv("CITEFLOW_LOW_MEMORY") == "1"


def _session(path):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    if low_memory():
        # Release temporary inference buffers between requests on small CPU hosts.
        options.enable_cpu_mem_arena = False
        options.enable_mem_pattern = False
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def model_path(name: str) -> Path:
    return Path(os.getenv("CITEFLOW_MODELS", "models")) / name


class MiniLM:
    def __init__(self):
        root = model_path("minilm")
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        self.session = _session(root / "model.onnx")
        self.batch_size = 4 if low_memory() else 16

    def encode(self, texts: list[str]) -> np.ndarray:
        batches = []
        for start in range(0, len(texts), self.batch_size):
            records = self.tokenizer.encode_batch(texts[start : start + self.batch_size])
            mask = np.array([r.attention_mask for r in records], dtype=np.int64)
            data = {
                "input_ids": np.array([r.ids for r in records], dtype=np.int64),
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(mask),
            }
            hidden = self.session.run(["last_hidden_state"], data)[0]
            pooled = (hidden * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
            batches.append(pooled.astype("float32"))
        return np.concatenate(batches)


class FlanReader:
    def __init__(self):
        root = model_path("flan-t5-small")
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512)
        self.encoder = _session(root / "encoder_model_quantized.onnx")
        self.decoder = _session(root / "decoder_model_quantized.onnx")

    def generate(self, question: str, context: str) -> str:
        prompt = f"{context}\nAnswer this question based on the passage above: {question}"
        ids = np.array([self.tokenizer.encode(prompt).ids], dtype=np.int64)
        mask = np.ones_like(ids)
        hidden = self.encoder.run(None, {"input_ids": ids, "attention_mask": mask})[0]
        sequence = [0]  # T5 starts decoding with its pad token.
        for _ in range(40):
            logits = self.decoder.run(
                ["logits"],
                {
                    "input_ids": np.array([sequence], dtype=np.int64),
                    "encoder_attention_mask": mask,
                    "encoder_hidden_states": hidden,
                },
            )[0]
            token = int(np.argmax(logits[0, -1]))
            if token == 1:  # EOS
                break
            sequence.append(token)
        return self.tokenizer.decode(sequence, skip_special_tokens=True).strip()


class PassageReranker:
    """Score each question and passage jointly with the CPU MS MARCO cross-encoder."""

    def __init__(self):
        root = model_path("reranker")
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        self.session = _session(root / "model.onnx")

    def scores(self, question: str, passages: list[str]) -> list[float]:
        scores = []
        for start in range(0, len(passages), 4):
            batch = [(question, text) for text in passages[start : start + 4]]
            records = self.tokenizer.encode_batch(batch)
            inputs = {
                "input_ids": np.array([r.ids for r in records], dtype=np.int64),
                "attention_mask": np.array([r.attention_mask for r in records], dtype=np.int64),
                "token_type_ids": np.array([r.type_ids for r in records], dtype=np.int64),
            }
            scores.extend(self.session.run(["logits"], inputs)[0].flatten().tolist())
        return scores
