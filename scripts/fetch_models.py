"""Download the CPU models into CITEFLOW_MODELS, verifying each immutable artifact."""

import hashlib
import os
import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen

MINILM = "sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
FLAN = "Xenova/flan-t5-small/resolve/311454e83bc784267fd7eef5940ee854144abbec"
RANKER = "Xenova/ms-marco-MiniLM-L-6-v2/resolve/a09144355adeed5f58c8ed011d209bf8ee5a1fec"
FILES = [
    (
        RANKER,
        "tokenizer.json",
        "reranker/tokenizer.json",
        "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    ),
    (
        RANKER,
        "onnx/model_quantized.onnx",
        "reranker/model.onnx",
        "e9d8ebf845c413e981c175bfe49a3bfa9b3dcce2a3ba54875ee5df5a58639fbe",
    ),
    (
        MINILM,
        "tokenizer.json",
        "minilm/tokenizer.json",
        "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    ),
    (
        MINILM,
        "onnx/model_quint8_avx2.onnx",
        "minilm/model.onnx",
        "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
    ),
    (
        FLAN,
        "tokenizer.json",
        "flan-t5-small/tokenizer.json",
        "d7af4599a1914d04aaf44839418757f40ccca4c78033edeba369484978378335",
    ),
    (
        FLAN,
        "onnx/encoder_model_quantized.onnx",
        "flan-t5-small/encoder_model_quantized.onnx",
        "968ce399b8dcdfd4c36833db51e9f78f327f7272ee9e2777fc2b3c8693208e90",
    ),
    (
        FLAN,
        "onnx/decoder_model_quantized.onnx",
        "flan-t5-small/decoder_model_quantized.onnx",
        "7f090cbd1281a9c896a070b424ceb18df45da6e78d16895a14c72387708db216",
    ),
]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    root = Path(os.getenv("CITEFLOW_MODELS", "models"))
    for model, remote, local, expected in FILES:
        path = root / local
        if path.is_file() and digest(path) == expected:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
            tmp = Path(output.name)
        try:
            with urlopen(f"https://huggingface.co/{model}/{remote}", timeout=120) as source:
                with tmp.open("wb") as output:
                    shutil.copyfileobj(source, output)
            if digest(tmp) != expected:
                raise ValueError(f"Checksum mismatch for {local}")
            tmp.chmod(0o644)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
