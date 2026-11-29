"""Prepare local HTTP settings/key offline; do not change original environments or narrator config."""

import json
import os
import secrets
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]


def main():
    cfg = json.loads((PROJECT / "configs/chat_service.json").read_text())
    for k in ["runtime_config", "narrator_config", "api_key_file", "feature_cache"]:
        cfg[k] = str(PROJECT / cfg[k])
    local = PROJECT / "configs/chat_service.local.json"
    if local.exists():
        cfg = json.loads(local.read_text())
    key = Path(cfg["api_key_file"])
    if not key.exists():
        fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(secrets.token_urlsafe(32))
    os.chmod(key, 0o600)
    narrator = Path(cfg["narrator_config"])
    if not narrator.exists():
        source = json.loads((PROJECT / "configs/narrator.local.json").read_text())
        source.update(
            loader="text_only",
            warmup_runs=1,
            optimization_stage="TEXT_ONLY_RESIDENT_WARMUP",
            log_path=str(PROJECT / "outputs/chat_service/narrator.log"),
        )
        narrator.write_text(json.dumps(source, ensure_ascii=False, indent=2))
    local.write_text(json.dumps(cfg, indent=2))
    print("Local HTTP config ready:", local)
    print("Service key exists with mode 0600; key was not printed.")
    print("Next: make check-http; make smoke-chat; make chat-api")


if __name__ == "__main__":
    main()
