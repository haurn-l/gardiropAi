"""Pinned llama-cpp-python GGUF worker with the exact original HF prompt tokenizer."""

import hashlib
import json
import os
import re
import resource
import subprocess
import sys
import time
from importlib.metadata import version
from pathlib import Path


class NativeOffloadProof:
    """Keep loader evidence independently of the size of subsequent native logs."""

    def __init__(self):
        self.tail = ""
        self.matches = []

    def feed(self, text):
        combined = self.tail + text
        for match in re.findall(r"offloaded (\d+)/(\d+) layers to GPU", combined):
            if not self.matches or self.matches[-1] != match:
                self.matches.append(match)
        self.tail = combined[-256:]

    @property
    def complete(self):
        return bool(self.matches) and all(int(a) == int(b) and int(a) > 0 for a, b in self.matches)


def main(cfg, root, process_started=None):
    # Tokenizer only: do not import Torch/CUDA 13 into the independent CUDA 12 llama worker.
    os.environ["USE_TORCH"] = "0"
    import llama_cpp
    from transformers import AutoTokenizer

    started = process_started if process_started is not None else time.perf_counter()
    model_path = Path(cfg["gguf_path"])
    actual_sha = hashlib.file_digest(model_path.open("rb"), "sha256").hexdigest()
    if actual_sha != cfg["gguf_sha256"] or version("llama-cpp-python") != "0.3.38":
        raise ValueError("GGUF hash or llama-cpp-python version mismatch")
    proof = json.loads(Path(cfg["gguf_manifest"]).read_text())
    if (
        proof["sourceRevision"] != cfg["revision"]
        or proof["sourceWeightSha256"] != cfg["weight_sha256"]
    ):
        raise ValueError("GGUF source differs from the approved model")
    if proof["models"][cfg["quantization"]]["sha256"] != actual_sha:
        raise ValueError("GGUF quantization manifest mismatch")
    device = cfg["device"]
    if device not in {"cpu", "cuda"}:
        raise ValueError("Explicit cpu/cuda is required for llama acceptance")
    if device == "cuda":
        subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            check=True,
            capture_output=True,
            timeout=10,
        )
        if not llama_cpp.llama_supports_gpu_offload():
            raise ValueError("llama-cpp-python was built without GPU offload")
    tokenizer = AutoTokenizer.from_pretrained(root, local_files_only=True, trust_remote_code=False)
    offload = NativeOffloadProof()

    @llama_cpp.llama_log_callback
    def logger(level, text, user_data):
        line = text.decode("utf-8", errors="replace")
        offload.feed(line)
        sys.stderr.write(line)

    llama_cpp.llama_log_set(logger, None)
    model = llama_cpp.Llama(
        model_path=str(model_path),
        n_ctx=cfg["max_input_tokens"] + cfg["max_new_tokens"],
        n_batch=512,
        n_ubatch=512,
        n_gpu_layers=-1 if device == "cuda" else 0,
        n_threads=cfg.get("cpu_threads", 4),
        n_threads_batch=cfg.get("cpu_threads", 4),
        flash_attn=cfg.get("flash_attn", True),
        last_n_tokens_size=cfg["max_input_tokens"] + cfg["max_new_tokens"],
        seed=42,
        verbose=True,
    )
    matches = offload.matches
    if device == "cuda" and not offload.complete:
        model.close()
        raise ValueError("Full GPU layer offload could not be proved from native loader logs")
    if model.metadata.get("general.architecture") != "qwen35":
        raise ValueError("Expected Qwen3.5 GGUF architecture")

    def generate(messages, max_tokens):
        text = tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
        )
        ids = tokenizer(text, add_special_tokens=False)["input_ids"]
        gguf_ids = model.tokenize(text.encode("utf-8"), add_bos=False, special=True)
        if ids != gguf_ids:
            raise ValueError("GGUF and pinned HF prompt tokenizers disagree")
        if len(ids) > cfg["max_input_tokens"]:
            raise ValueError("No silent context truncation")
        first = None

        def clock(input_ids, scores):
            nonlocal first
            if first is None:
                first = time.perf_counter()
            return False

        model.reset()  # Disable cross-request prefix-cache acceleration in the comparison.
        response = model.create_completion(
            prompt=ids,
            max_tokens=max_tokens,
            temperature=0.0,
            top_k=1,
            top_p=1.0,
            min_p=0.0,
            repeat_penalty=cfg["repetition_penalty"],
            stop=["<|im_end|>", "<|endoftext|>"],
            seed=42,
            stopping_criteria=llama_cpp.StoppingCriteriaList([clock]),
        )
        return response, first

    for _ in range(cfg.get("warmup_runs", 1)):
        generate([{"role": "user", "content": "Merhaba"}], 2)
    send(
        dict(
            status="READY",
            repo_id=cfg["repo_id"],
            revision=cfg["revision"],
            device=device,
            precision=cfg["quantization"],
            backend="llama_cpp",
            response_format="turkish_narration_title_v3",
            loader="gguf_text_only",
            thinking=False,
            image_inference=False,
            model_sha256=actual_sha,
            model_file_bytes=model_path.stat().st_size,
            pid=os.getpid(),
            startup_seconds=time.perf_counter() - started,
            llama_cpp_python=version("llama-cpp-python"),
            full_gpu_offload_proved=bool(matches) if device == "cuda" else False,
            offloaded_layers=matches[-1] if matches else None,
            prompt_tokenizer_parity=True,
            scope="GGUF backend, same pinned source; CUDA allocator memory sampled externally",
        )
    )
    for line in sys.stdin:
        try:
            request = json.loads(line)
            t = time.perf_counter()
            result, first = generate(request["messages"], cfg["max_new_tokens"])
            ms = (time.perf_counter() - t) * 1000
            choice = result["choices"][0]
            send(
                dict(
                    status="GENERATED",
                    text=choice["text"],
                    truncated=choice["finish_reason"] == "length",
                    metrics=dict(
                        total_ms=ms,
                        first_token_ms=(first - t) * 1000 if first else None,
                        input_tokens=result["usage"]["prompt_tokens"],
                        output_tokens=result["usage"]["completion_tokens"],
                        device=device,
                        precision=cfg["quantization"],
                        backend="llama_cpp",
                        model_executed=True,
                        full_gpu_offload_proved=bool(matches) if device == "cuda" else False,
                        rss_bytes=int(
                            Path("/proc/self/status").read_text().split("VmRSS:")[1].split()[0]
                        )
                        * 1024,
                        lifetime_peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                        * 1024,
                        scope="Resident model call including identical prompt tokenization; no output/prefix cache",
                    ),
                )
            )
        except Exception as exc:
            print(type(exc).__name__ + ": " + str(exc), file=sys.stderr, flush=True)
            send(
                dict(status="ERROR", code="NARRATOR_GENERATION_FAILED", message=type(exc).__name__)
            )
    model.close()


def send(data):
    print(json.dumps(data, ensure_ascii=False), flush=True)
