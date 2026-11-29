"""Optional ONNX/TensorRT adapters. Verified offline artifacts; no engine building in HTTP."""

import hashlib
import json
import time
from pathlib import Path

import numpy as np

from .errors import CoreError


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified_manifest(path):
    data = json.loads(Path(path).read_text())
    if (
        data.get("format") != "outfit-accelerators-v1"
        or data.get("status") != "ONNX_CPU_PARITY_PASSED"
    ):
        raise CoreError("ACCELERATOR_UNVERIFIED", "Export and CPU parity must pass first")
    return data


def import_trt():
    try:
        import tensorrt as trt
    except ImportError:
        import tensorrt_bindings as trt
    return trt


class NumpyBackend:
    def __init__(self, manifest, model, backend):
        if backend not in {"onnx_cpu", "onnx_cuda", "tensorrt"}:
            raise ValueError("Unknown accelerator backend")
        data = verified_manifest(manifest)
        info = data["models"][model]
        if sha(info["onnx"]) != info["sha256"]:
            raise CoreError("ACCELERATOR_HASH_MISMATCH", "ONNX artifact changed")
        self.backend, self.info = backend, info
        self.details = {
            "backend": backend,
            "model": model,
            "onnxSha256": info["sha256"],
            "engineBuildAllowed": False,
        }
        if backend.startswith("onnx"):
            import onnxruntime as ort

            provider = "CUDAExecutionProvider" if backend == "onnx_cuda" else "CPUExecutionProvider"
            if backend == "onnx_cuda":
                import torch

                if not torch.cuda.is_available():
                    raise CoreError("MODEL_DEVICE_UNAVAILABLE", "ONNX CUDA requires CUDA")
                if hasattr(ort, "preload_dlls"):
                    ort.preload_dlls()
            options = ort.SessionOptions()
            options.intra_op_num_threads = 4
            options.inter_op_num_threads = 1
            self.session = ort.InferenceSession(
                info["onnx"], sess_options=options, providers=[provider]
            )
            if self.session.get_providers()[0] != provider:
                raise CoreError(
                    "MODEL_DEVICE_UNAVAILABLE", "Requested ONNX provider failed to load"
                )
            self.details.update(
                onnxruntime=ort.__version__,
                providers=self.session.get_providers(),
                scope="Provider registration; CUDA may use CPU shape/control operators",
            )
        else:
            import torch

            trt = import_trt()
            engine = info.get("tensorrt")
            if not engine or sha(engine["path"]) != engine["sha256"]:
                raise CoreError("ACCELERATOR_UNVERIFIED", "Verified TensorRT engine required")
            if not torch.cuda.is_available() or engine["trtVersion"] != trt.__version__:
                raise CoreError("ACCELERATOR_INCOMPATIBLE", "TensorRT version or CUDA mismatch")
            if engine["gpuName"] != torch.cuda.get_device_name(0) or engine[
                "computeCapability"
            ] != list(torch.cuda.get_device_capability(0)):
                raise CoreError("ACCELERATOR_INCOMPATIBLE", "TensorRT engine GPU differs")
            self.trt = trt
            self.logger = trt.Logger(trt.Logger.WARNING)
            self.runtime = trt.Runtime(self.logger)
            self.engine = self.runtime.deserialize_cuda_engine(Path(engine["path"]).read_bytes())
            if self.engine is None:
                raise CoreError("ACCELERATOR_INCOMPATIBLE", "TensorRT engine deserialize failed")
            self.context = self.engine.create_execution_context()
            self.stream = torch.cuda.Stream()
            self.details.update(
                engineSha256=engine["sha256"],
                tensorrt=trt.__version__,
                precision=engine["precision"],
            )

    def run(self, arrays):
        if self.backend.startswith("onnx"):
            return self.session.run(
                [self.info["output"]], dict(zip(self.info["inputs"], arrays, strict=True))
            )[0]
        import torch

        trt = self.trt
        types = {
            trt.DataType.FLOAT: torch.float32,
            trt.DataType.HALF: torch.float16,
            trt.DataType.INT32: torch.int32,
            trt.DataType.INT64: torch.int64,
            trt.DataType.BOOL: torch.bool,
        }
        held = []
        with torch.cuda.stream(self.stream):
            for name, array in zip(self.info["inputs"], arrays, strict=True):
                tensor = torch.as_tensor(
                    np.ascontiguousarray(array),
                    device="cuda",
                    dtype=types[self.engine.get_tensor_dtype(name)],
                )
                if not self.context.set_input_shape(name, tuple(tensor.shape)):
                    raise CoreError("ACCELERATOR_SHAPE", "TensorRT input outside verified profile")
                self.context.set_tensor_address(name, tensor.data_ptr())
                held.append(tensor)
            name = self.info["output"]
            shape = tuple(self.context.get_tensor_shape(name))
            if any(x < 0 for x in shape):
                raise CoreError("ACCELERATOR_SHAPE", "TensorRT output shape unresolved")
            output = torch.empty(
                shape, device="cuda", dtype=types[self.engine.get_tensor_dtype(name)]
            )
            self.context.set_tensor_address(name, output.data_ptr())
            if not self.context.execute_async_v3(self.stream.cuda_stream):
                raise CoreError("ACCELERATOR_EXECUTION_FAILED", "TensorRT enqueue failed")
        self.stream.synchronize()
        return output.float().cpu().numpy()


class AcceleratedMarqo:
    def __init__(self, manifest, tokenizer_directory, backend, revision):
        from open_clip.tokenizer import HFTokenizer

        data = verified_manifest(manifest)
        if data["marqoRevision"] != revision:
            raise CoreError("ENCODER_MISMATCH", "Accelerator Marqo source revision differs")
        self.runner = NumpyBackend(manifest, "marqo", backend)
        self.tokenizer = HFTokenizer(
            str(tokenizer_directory), context_length=64, clean="canonicalize", local_files_only=True
        )
        self.revision = revision
        self.device = "cpu" if backend == "onnx_cpu" else "cuda"
        self.precision = self.runner.details.get("precision", "fp32")
        self.details = dict(
            self.runner.details,
            device=self.device,
            tokenizerResident=True,
            precision=self.precision,
        )
        self.last_timing = {}

    def text_runner(self, prompts, tokenizer_directory=None):
        t = time.perf_counter()
        cleaned = [self.tokenizer.clean_fn(p) for p in prompts]
        if any(
            len(x) > 64 for x in self.tokenizer.tokenizer(cleaned, truncation=False)["input_ids"]
        ):
            raise CoreError("QUERY_TOO_LONG", "No silent token truncation")
        tokens = self.tokenizer(prompts).numpy()
        token_ms = (time.perf_counter() - t) * 1000
        t = time.perf_counter()
        vectors = self.runner.run([tokens])
        self.last_timing = {
            "tokenizationMs": token_ms,
            "inferenceAndTransferMs": (time.perf_counter() - t) * 1000,
        }
        if vectors.shape != (len(prompts), 768) or not np.isfinite(vectors).all():
            raise CoreError("ENCODER_MISMATCH", "Invalid accelerated Marqo output")
        return vectors.astype(np.float32)


class AcceleratedScorer:
    def __init__(self, manifest, backend, source_sha):
        if verified_manifest(manifest)["nativeScorerSha256"] != source_sha:
            raise CoreError("MODEL_HASH_MISMATCH", "Accelerated scorer source differs")
        self.runner = NumpyBackend(manifest, "scorer", backend)

    def score_arrays(self, images, text, query):
        values = self.runner.run([images, text, query])
        if values.shape != (images.shape[0],) or not np.isfinite(values).all():
            raise CoreError("INVALID_MODEL_SCORES", "Accelerated scorer output invalid")
        return values
