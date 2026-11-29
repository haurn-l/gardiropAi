"""Export pinned Marqo text and native scorer; CPU ONNX parity is mandatory before GPU trials."""

import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src"))
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_TF="0")


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main(project=PROJECT):
    import onnx
    import onnxruntime as ort
    import torch
    import torch.nn.functional as functional
    from onnx_native_model import ExportableNative
    from safetensors.torch import load_file

    from gardirop_ai_outfits.native_text_model import NativeText
    from gardirop_ai_outfits.query_runtime import MarqoText

    project = Path(project)
    cfg = json.loads((project / "configs/outfit_demo.local.json").read_text())
    sys.path.insert(0, str(Path(cfg["clothing_project"]) / "src"))
    from gardirop_ai_clothing.config import get_settings

    root = project / ".runtime/accelerators_14"
    root.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(4)
    source = json.loads((project / "configs/decision_model.json").read_text())
    assets = Path(cfg["native_assets"])
    if sha(assets / "text.safetensors") != source["checkpoint_sha256"]:
        raise ValueError("Native scorer checkpoint mismatch")
    text = MarqoText(get_settings().model_manifest_path, cfg["marqo_tokenizer"])
    scorer = NativeText().eval()
    scorer.load_state_dict(load_file(str(assets / "text.safetensors")), strict=True)

    class MarqoOutput(torch.nn.Module):
        def __init__(self, model):
            super().__init__()
            self.model = model

        def forward(self, tokens):
            return functional.normalize(self.model(tokens).float(), dim=-1)

    exported_scorer = ExportableNative(scorer).eval()
    model = MarqoOutput(text.model).eval()
    prompts = [
        "A product photo of an upper garment for a refined comfortable business meeting.",
        "A product photo of trousers for a refined comfortable business meeting.",
        "A product photo of a coat for a cold weather business meeting.",
        "A product photo of shoes for an understated old money dinner.",
        "A product photo of a belt watch or hat for an understated old money dinner.",
    ]
    tokens = text.tokenizer(prompts)
    rng = np.random.default_rng(14)
    bank = np.load(Path(cfg["data"]) / "native_features.npz", allow_pickle=False)

    def score_inputs(batch, items):
        indices = np.arange(batch * items).reshape(batch, items) % len(bank["image"])
        return (
            torch.from_numpy(bank["image"][indices].copy()),
            torch.from_numpy(bank["sentence"][indices].copy()),
            torch.from_numpy(rng.normal(0, 0.1, (batch, 512)).astype(np.float32)),
        )

    manifest = {
        "format": "outfit-accelerators-v1",
        "marqoRevision": text.revision,
        "nativeScorerSha256": source["checkpoint_sha256"],
        "models": {},
        "cpuChecks": [],
        "scope": "Export + numerical parity, not outfit quality or GPU performance",
    }
    old_fastpath = torch.backends.mha.get_fastpath_enabled()
    torch.backends.mha.set_fastpath_enabled(False)
    try:
        definitions = [
            (
                "marqo",
                model,
                (tokens,),
                ["tokens"],
                "vectors",
                {"tokens": {0: "batch"}, "vectors": {0: "batch"}},
            ),
            (
                "scorer",
                exported_scorer,
                score_inputs(4, 5),
                ["images", "item_text", "query"],
                "scores",
                {
                    "images": {0: "batch", 1: "items"},
                    "item_text": {0: "batch", 1: "items"},
                    "query": {0: "batch"},
                    "scores": {0: "batch"},
                },
            ),
        ]
        for name, net, args, inputs, output, dynamic in definitions:
            path = root / (name + ".onnx")
            torch.onnx.export(
                net,
                args,
                str(path),
                input_names=inputs,
                output_names=[output],
                dynamic_axes=dynamic,
                opset_version=17,
                dynamo=False,
                external_data=False,
            )
            onnx.checker.check_model(str(path))
            options = ort.SessionOptions()
            options.intra_op_num_threads = 4
            options.inter_op_num_threads = 1
            session = ort.InferenceSession(
                str(path), sess_options=options, providers=["CPUExecutionProvider"]
            )
            cases = (
                [(tokens[:1],), (tokens,)]
                if name == "marqo"
                else [score_inputs(b, n) for b, n in [(1, 3), (4, 5), (16, 7)]]
            )
            for args in cases:
                with torch.inference_mode():
                    expected = (scorer(*args) if name == "scorer" else net(*args)).numpy()
                actual = session.run(
                    None, {key: value.numpy() for key, value in zip(inputs, args, strict=True)}
                )[0]
                error = float(np.max(np.abs(actual - expected)))
                if not np.allclose(actual, expected, atol=1e-5, rtol=1e-4):
                    raise ValueError(f"ONNX parity failed: {name}: {error}")
                manifest["cpuChecks"].append(
                    {
                        "model": name,
                        "shapes": [list(x.shape) for x in args],
                        "maxAbsError": error,
                        "passed": True,
                    }
                )
            manifest["models"][name] = {
                "onnx": str(path),
                "sha256": sha(path),
                "inputs": inputs,
                "output": output,
            }
            print(name, "ONNX_CPU_PARITY_PASSED", flush=True)
    finally:
        torch.backends.mha.set_fastpath_enabled(old_fastpath)
    manifest["status"] = "ONNX_CPU_PARITY_PASSED"
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print("Accelerator manifest:", root / "manifest.json", flush=True)


if __name__ == "__main__":
    main()
