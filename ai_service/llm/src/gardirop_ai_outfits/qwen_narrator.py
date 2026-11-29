"""Resident Qwen worker in an isolated environment; the core never imports Transformers."""

import json
import os
import selectors
import subprocess
import threading
from pathlib import Path

from .errors import CoreError


class QwenNarrator:
    neural_inference = True
    output_format = "turkish_narration_title_v3"

    def __init__(self, config_path, worker_path):
        self.config_path = Path(config_path).resolve()
        self.config = json.loads(self.config_path.read_text(encoding="utf-8"))
        self.model_revision = self.config["repo_id"] + "@" + self.config["revision"]
        if self.config.get("backend") == "llama_cpp":
            self.model_revision += ":llama_cpp:" + self.config["gguf_sha256"]
        self.lock, self.process, self.log = threading.RLock(), None, None
        self.ready = {}
        self.timeout = self.config.get("request_timeout_seconds", 180)
        runtime = Path(self.config["runtime_python"])
        if not runtime.is_file():
            raise CoreError("NARRATOR_NOT_PREPARED", "Run make narrator-prepare first")
        log = Path(self.config["log_path"])
        log.parent.mkdir(parents=True, exist_ok=True)
        self.log = log.open("a", encoding="utf-8")
        env = dict(
            os.environ,
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            USE_TF="0",
            PYTHONDONTWRITEBYTECODE="1",
            TOKENIZERS_PARALLELISM="false",
        )
        try:
            self.process = subprocess.Popen(
                [
                    str(runtime),
                    "-u",
                    str(Path(worker_path).resolve()),
                    "--config",
                    str(self.config_path),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=self.log,
                text=True,
                encoding="utf-8",
                bufsize=1,
                env=env,
            )
            self.ready = self._read(self.config.get("startup_timeout_seconds", 240))
            if self.ready.get("status") != "READY":
                raise CoreError(
                    "NARRATOR_STARTUP_FAILED", "See narrator log for model startup error"
                )
        except BaseException:
            self.close()
            raise

    def _read(self, timeout):
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout, selectors.EVENT_READ)
            if not selector.select(timeout):
                self.close()
                raise CoreError("NARRATOR_TIMEOUT", "Narrator response deadline exceeded")
        line = self.process.stdout.readline()
        if not line:
            raise CoreError("NARRATOR_WORKER_EXITED", "See narrator log; worker stopped")
        try:
            return json.loads(line)
        except ValueError as exc:
            raise CoreError("NARRATOR_PROTOCOL_ERROR", "Worker returned invalid JSON") from exc

    def generate(self, messages):
        with self.lock:
            if self.process is None or self.process.poll() is not None:
                raise CoreError("NARRATOR_WORKER_EXITED", "Restart the narrator worker")
            try:
                self.process.stdin.write(
                    json.dumps({"messages": messages}, ensure_ascii=False) + "\n"
                )
                self.process.stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                raise CoreError("NARRATOR_WORKER_EXITED", "Narrator input pipe is closed") from exc
            response = self._read(self.timeout)
            if self.config.get("audit_path"):
                from .embeddings import digest

                audit = Path(self.config["audit_path"])
                audit.parent.mkdir(parents=True, exist_ok=True)
                with audit.open("a", encoding="utf-8") as stream:
                    stream.write(
                        json.dumps(
                            dict(input_sha256=digest(messages), response=response),
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
            if response.get("status") != "GENERATED":
                raise CoreError(
                    response.get("code", "NARRATOR_GENERATION_FAILED"),
                    response.get("message", "Narrator could not generate output"),
                )
            return response

    def close(self):
        if self.process is not None:
            try:
                if self.process.stdin:
                    self.process.stdin.close()
                self.process.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                self.process.terminate()
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            self.process = None
        if self.log is not None:
            self.log.close()
            self.log = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
