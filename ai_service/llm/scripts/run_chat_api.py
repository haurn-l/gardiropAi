"""Run the real AI service on loopback. Backend supplies the filtered clothes inline."""

import argparse
import json
import os
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
os.environ.update(
    HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_TF="0", PYTHONDONTWRITEBYTECODE="1"
)


def main(path):
    import uvicorn

    from gardirop_ai_outfits.http_api import create_app
    from gardirop_ai_outfits.service_runtime import ChatRuntime

    cfg = json.loads(Path(path).read_text())
    app = create_app(
        lambda: ChatRuntime(PROJECT, cfg), Path(cfg["api_key_file"]).read_text().strip()
    )
    uvicorn.run(app, host=cfg["host"], port=cfg["port"], workers=1, access_log=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=str(PROJECT / "configs/chat_service.local.json"))
    main(parser.parse_args().config)
