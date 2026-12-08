"""Download a local embedding model once, as a deliberate step outside any run.

Runs never download anything: the scorer loads models with local_files_only and the egress guard blocks the network.
This script is the one place a model is fetched, from Hugging Face, into models/hf (gitignored). Only models whose
licence was checked are allowed.

    python scripts/fetch_models.py                       # the default scorer model
    python scripts/fetch_models.py BAAI/bge-base-en-v1.5
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWED = {  # model id -> licence (checked on the model card)
    "sentence-transformers/all-MiniLM-L6-v2": "Apache-2.0",
    "sentence-transformers/all-MiniLM-L12-v2": "Apache-2.0",
    "sentence-transformers/all-mpnet-base-v2": "Apache-2.0",
    "BAAI/bge-small-en-v1.5": "MIT",
    "BAAI/bge-base-en-v1.5": "MIT",
    "BAAI/bge-large-en-v1.5": "MIT",
    "intfloat/e5-base-v2": "MIT",
    "thenlper/gte-base": "MIT",
    "mixedbread-ai/mxbai-embed-large-v1": "Apache-2.0",
    "Alibaba-NLP/gte-modernbert-base": "Apache-2.0",
}
DEFAULT = "mixedbread-ai/mxbai-embed-large-v1"  # the model src/ideasim/data/scorer.json selects
PATTERNS = ["*.json", "*.txt", "*.safetensors", "*.model", "1_Pooling/*"]


def main(argv=None) -> int:
    ids = (argv if argv is not None else sys.argv[1:]) or [DEFAULT]
    bad = [m for m in ids if m not in ALLOWED]
    if bad:
        print(f"not on the licence-checked list: {', '.join(bad)}", file=sys.stderr)
        return 2
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    from huggingface_hub import snapshot_download
    for mid in ids:
        path = snapshot_download(mid, cache_dir=str(ROOT / "models" / "hf"), allow_patterns=PATTERNS)
        print(f"{mid} ({ALLOWED[mid]}) -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
