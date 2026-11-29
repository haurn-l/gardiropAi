"""One model load, offline-only JSON-lines narration worker. No HTTP/backend service."""

import argparse
import contextlib
import hashlib
import json
import os
import resource
import sys
import time
from pathlib import Path

os.environ.update(
    HF_HUB_OFFLINE="1",
    TRANSFORMERS_OFFLINE="1",
    USE_TF="0",
    PYTHONDONTWRITEBYTECODE="1",
    TOKENIZERS_PARALLELISM="false",
    USE_HUB_KERNELS="NO",
)


def send(data):
    print(json.dumps(data, ensure_ascii=False), flush=True)


def load_config(path):
    cfg = json.loads(Path(path).read_text())
    root = Path(cfg["model_dir"])
    manifest = json.loads(Path(cfg["manifest_path"]).read_text())
    if manifest["repo_id"] != cfg["repo_id"] or manifest["revision"] != cfg["revision"]:
        raise ValueError("Model manifest revision mismatch")
    weight = manifest["files"].get("model.safetensors-00001-of-00001.safetensors", {})
    if cfg.get("weight_sha256") and weight.get("sha256") != cfg["weight_sha256"]:
        raise ValueError("Unexpected model weight SHA256")
    for name, info in manifest["files"].items():
        if Path(name).name != name:
            raise ValueError("Invalid manifest path")
        h = hashlib.sha256()
        with (root / name).open("rb") as stream:
            for chunk in iter(lambda: stream.read(8 * 1024**2), b""):
                h.update(chunk)
        if h.hexdigest() != info["sha256"]:
            raise ValueError("Model file changed: " + name)
    return cfg, root


def main(config_path):
    start = time.perf_counter()
    cfg, root = load_config(config_path)
    backend = cfg.get("backend", "transformers")
    if backend == "llama_cpp":
        from llama_narrator_worker import main as llama_main

        return llama_main(cfg, root, process_started=start)
    if backend != "transformers":
        raise ValueError("Unknown narrator backend")
    with contextlib.redirect_stdout(sys.stderr):
        import torch
        import transformers
        from transformers import (
            AutoConfig,
            AutoModelForMultimodalLM,
            AutoTokenizer,
            Qwen3_5ForCausalLM,
            StoppingCriteria,
        )

        torch.set_num_threads(cfg.get("cpu_threads", 4))
        device = cfg.get("device", "auto")
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        if device == "cuda" and not torch.cuda.is_available():
            raise ValueError("CUDA unavailable; explicit cuda request will not silently fall back")
        precision = cfg.get("precision", "auto")
        if precision == "auto":
            precision = "fp16" if device == "cuda" else "fp32"
        dtype = {"fp16": torch.float16, "bf16": torch.bfloat16, "fp32": torch.float32}[precision]
        tokenizer = AutoTokenizer.from_pretrained(
            root, local_files_only=True, trust_remote_code=False
        )
        from delta_kernels import configure

        kernel_proof = configure(cfg.get("delta_kernels", "default"), device)
        loader = cfg.get("loader", "multimodal")
        common = dict(
            local_files_only=True,
            trust_remote_code=False,
            use_safetensors=True,
            dtype=dtype,
            attn_implementation="sdpa",
            output_loading_info=True,
        )
        if loader == "text_only":
            full_config = AutoConfig.from_pretrained(
                root, local_files_only=True, trust_remote_code=False
            )
            model, info = Qwen3_5ForCausalLM.from_pretrained(
                root,
                config=full_config.text_config,
                key_mapping={r"^model.language_model\.": "model."},
                **common,
            )
        elif loader == "multimodal":
            model, info = AutoModelForMultimodalLM.from_pretrained(root, **common)
        else:
            raise ValueError("Unknown narrator loader")
        if info.get("missing_keys") or info.get("mismatched_keys") or info.get("error_msgs"):
            raise ValueError("Incomplete narrator checkpoint load: " + str(info))
        unexpected = info.get("unexpected_keys", [])
        if any(not k.startswith(("model.visual.", "mtp.")) for k in unexpected):
            raise ValueError("Unexpected narrator checkpoint keys: " + str(unexpected[:5]))
        model = model.to(device).eval()
        if model.config.model_type not in {"qwen3_5", "qwen3_5_text"}:
            raise ValueError("Expected the pinned Qwen3.5 architecture")
        warmup_start = time.perf_counter()
        with torch.inference_mode():
            for _ in range(cfg.get("warmup_runs", 0)):
                inp = tokenizer("Merhaba", return_tensors="pt").to(device)
                model.generate(
                    **inp, max_new_tokens=2, do_sample=False, pad_token_id=tokenizer.eos_token_id
                )
        if device == "cuda":
            torch.cuda.synchronize()
        warmup_seconds = time.perf_counter() - warmup_start
        parameters_bytes = sum(p.numel() * p.element_size() for p in model.parameters())
    send(
        dict(
            status="READY",
            repo_id=cfg["repo_id"],
            revision=cfg["revision"],
            device=device,
            precision=precision,
            transformers=transformers.__version__,
            torch=torch.__version__,
            startup_seconds=time.perf_counter() - start,
            thinking=False,
            image_inference=False,
            optimization_applied=loader == "text_only" or cfg.get("warmup_runs", 0) > 0,
            loader=loader,
            warmup_seconds=warmup_seconds,
            parameter_bytes=parameters_bytes,
            rss_bytes=int(Path("/proc/self/status").read_text().split("VmRSS:")[1].split()[0])
            * 1024,
            pid=os.getpid(),
            delta_kernel_execution=kernel_proof,
            fast_delta_kernels=any(
                "fla_triton" in impl and kernel_proof["completedCalls"].get(name, 0) > 0
                for name, impl in kernel_proof["implementations"].items()
            ),
            cuda_allocated_bytes=torch.cuda.memory_allocated() if device == "cuda" else None,
            cuda_reserved_bytes=torch.cuda.memory_reserved() if device == "cuda" else None,
        )
    )

    class FirstToken(StoppingCriteria):
        first = None

        def __call__(self, input_ids, scores, **kwargs):
            if self.first is None:
                if device == "cuda":
                    torch.cuda.synchronize()
                self.first = time.perf_counter()
            return False

    for line in sys.stdin:
        try:
            request = json.loads(line)
            messages = request["messages"]
            if not isinstance(messages, list) or not messages or len(messages) > 12:
                raise ValueError("Invalid messages")
            if request.get("seed") is not None:
                torch.manual_seed(int(request["seed"]))
            t = time.perf_counter()
            text = tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
            )
            inputs = tokenizer(text, return_tensors="pt", add_special_tokens=False)
            count = inputs["input_ids"].shape[1]
            if count > cfg["max_input_tokens"]:
                send(
                    dict(
                        status="ERROR",
                        code="NARRATOR_CONTEXT_TOO_LARGE",
                        message="No silent context truncation",
                        input_tokens=count,
                    )
                )
                continue
            inputs = {k: v.to(device) for k, v in inputs.items()}
            if device == "cuda":
                torch.cuda.reset_peak_memory_stats()
            clock = FirstToken()
            with torch.inference_mode(), contextlib.redirect_stdout(sys.stderr):
                generated = model.generate(
                    **inputs,
                    max_new_tokens=cfg["max_new_tokens"],
                    do_sample=cfg.get("do_sample", True),
                    temperature=cfg["temperature"],
                    top_p=cfg["top_p"],
                    top_k=cfg["top_k"],
                    repetition_penalty=cfg["repetition_penalty"],
                    stopping_criteria=[clock],
                    pad_token_id=tokenizer.eos_token_id,
                )
            if device == "cuda":
                torch.cuda.synchronize()
            output = generated[0, count:]
            result = tokenizer.decode(output, skip_special_tokens=True)
            seconds = time.perf_counter() - t
            eos = model.generation_config.eos_token_id or tokenizer.eos_token_id
            eos = eos if isinstance(eos, list) else [eos]
            truncated = len(output) >= cfg["max_new_tokens"] and int(output[-1]) not in eos
            metrics = dict(
                delta_kernel_execution=kernel_proof,
                input_tokens=count,
                output_tokens=len(output),
                total_ms=seconds * 1000,
                first_token_ms=(clock.first - t) * 1000 if clock.first else None,
                output_tokens_per_total_second=len(output) / seconds,
                device=device,
                precision=precision,
                model_executed=True,
                rss_bytes=int(Path("/proc/self/status").read_text().split("VmRSS:")[1].split()[0])
                * 1024,
                lifetime_peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
                scope="Local model call including tokenization; excludes model startup, RAG and network",
            )
            if device == "cuda":
                metrics["torch_peak_allocated_bytes"] = torch.cuda.max_memory_allocated()
                metrics["torch_reserved_bytes"] = torch.cuda.memory_reserved()
            send(dict(status="GENERATED", text=result, truncated=truncated, metrics=metrics))
        except Exception as exc:
            print(type(exc).__name__ + ": " + str(exc), file=sys.stderr, flush=True)
            send(
                dict(status="ERROR", code="NARRATOR_GENERATION_FAILED", message=type(exc).__name__)
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    try:
        main(parser.parse_args().config)
    except Exception as exc:
        print(type(exc).__name__ + ": " + str(exc), file=sys.stderr, flush=True)
        send(dict(status="ERROR", code="NARRATOR_STARTUP_FAILED", message=type(exc).__name__))
        raise SystemExit(1) from exc
