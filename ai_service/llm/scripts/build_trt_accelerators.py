"""Explicit GPU-only engine build; never invoked by HTTP startup."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
os.environ.update(USE_TF="0", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")


def main(models=None, scorer_precision="fp16"):
    import torch

    from gardirop_ai_outfits.accelerated_runtime import import_trt, verified_manifest

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required; no CPU engine build/fallback")
    root = PROJECT / ".runtime/accelerators_14"
    manifest_path = root / "manifest.json"
    data = verified_manifest(manifest_path)
    trt = import_trt()
    logger = trt.Logger(trt.Logger.WARNING)
    for name, info in data["models"].items():
        if models and name not in models:
            continue
        precision = scorer_precision if name == "scorer" else "fp16"
        with Path(info["onnx"]).open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != info["sha256"]:
            raise ValueError("ONNX artifact changed")
        builder = trt.Builder(logger)
        network = builder.create_network(1 << int(trt.NetworkDefinitionCreationFlag.EXPLICIT_BATCH))
        parser = trt.OnnxParser(network, logger)
        if not parser.parse_from_file(info["onnx"]):
            raise RuntimeError(
                "ONNX parser: "
                + "; ".join(str(parser.get_error(i)) for i in range(parser.num_errors))
            )
        config = builder.create_builder_config()
        config.set_memory_pool_limit(trt.MemoryPoolType.WORKSPACE, 256 * 1024**2)
        if precision == "fp16":
            config.set_flag(trt.BuilderFlag.FP16)
        else:
            # FP32 without TF32 rounding; keep the original numerical gates.
            config.clear_flag(trt.BuilderFlag.FP16)
            config.clear_flag(trt.BuilderFlag.TF32)
        profile = builder.create_optimization_profile()
        for key in info["inputs"]:
            if name == "marqo":
                shapes = ((1, 64), (5, 64), (5, 64))
            elif key == "query":
                shapes = ((1, 512), (16, 512), (128, 512))
            else:
                shapes = ((1, 1, 512), (16, 7, 512), (128, 16, 512))
            profile.set_shape(key, *shapes)
        config.add_optimization_profile(profile)
        print("Building native TensorRT " + precision.upper() + ":", name, flush=True)
        serialized = builder.build_serialized_network(network, config)
        if serialized is None:
            raise RuntimeError("TensorRT engine build failed: " + name)
        path = root / (name + "_" + precision + ".plan")
        path.write_bytes(bytes(serialized))
        info["tensorrt"] = {
            "path": str(path),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "trtVersion": trt.__version__,
            "gpuName": torch.cuda.get_device_name(0),
            "computeCapability": list(torch.cuda.get_device_capability(0)),
            "precision": precision,
            "tf32Allowed": precision != "fp32",
            "onnxSha256": actual,
        }
    manifest_path.write_text(json.dumps(data, indent=2))
    print("Engines ready; numerical/HTTP acceptance still required", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", choices=["marqo", "scorer"])
    parser.add_argument("--scorer-precision", choices=["fp16", "fp32"], default="fp16")
    args = parser.parse_args()
    main(args.models, args.scorer_precision)
