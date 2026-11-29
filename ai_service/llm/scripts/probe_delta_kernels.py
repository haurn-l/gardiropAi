"""CUDA numerical and streaming-state gates before any experimental Qwen HTTP run."""

import argparse
import inspect
import json
import os
from pathlib import Path

os.environ.update(USE_HUB_KERNELS="NO", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_TF="0")


def main(mode, output):
    import torch
    import torch.nn.functional as functional
    from delta_kernels import NAMES, configure
    from transformers.models.qwen3_5 import modeling_qwen3_5 as module

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable; kernel acceptance cannot run on CPU")
    torch.manual_seed(29)
    reference = {name: inspect.unwrap(getattr(module, name)) for name in NAMES}
    proof = configure(mode, "cuda")
    rows = []

    def check(name, actual, expected):
        actual, expected = actual.float(), expected.float()
        error = float((actual - expected).abs().max())
        cosine = float(functional.cosine_similarity(actual.flatten(), expected.flatten(), dim=0))
        passed = bool(torch.allclose(actual, expected, atol=0.02, rtol=0.02)) and cosine > 0.999
        rows.append(dict(name=name, maxAbsError=error, cosine=cosine, passed=passed))
        if not passed:
            raise AssertionError("Numerical gate failed: " + name)

    with torch.inference_mode():
        for length in [16, 64, 197]:
            q = torch.randn(1, length, 16, 128, device="cuda", dtype=torch.float16) * 0.1
            k, v = torch.randn_like(q), torch.randn_like(q)
            g = -torch.rand(1, length, 16, device="cuda")
            beta = torch.rand_like(g)
            kwargs = dict(g=g, beta=beta, output_final_state=True, use_qk_l2norm_in_kernel=True)
            expected, state = reference["torch_chunk_gated_delta_rule"](q, k, v, **kwargs)
            actual, fast_state = module.torch_chunk_gated_delta_rule(q, k, v, **kwargs)
            check(f"chunk-output-{length}", actual, expected)
            check(f"chunk-state-{length}", fast_state, state)
            # Multiple cached steps, each implementation consumes its own preceding state.
            for n in range(3):
                inputs = (q[:, :1], k[:, :1], v[:, :1])
                opts = dict(
                    g=g[:, :1],
                    beta=beta[:, :1],
                    output_final_state=True,
                    use_qk_l2norm_in_kernel=True,
                )
                expected, state = reference["torch_recurrent_gated_delta_rule"](
                    *inputs, initial_state=state, **opts
                )
                actual, fast_state = module.torch_recurrent_gated_delta_rule(
                    *inputs, initial_state=fast_state, **opts
                )
                check(f"recurrent-output-{length}-{n}", actual, expected)
                check(f"recurrent-state-{length}-{n}", fast_state, state)
        x = torch.randn(1, 6144, 17, device="cuda", dtype=torch.float16)
        w = torch.randn(6144, 4, device="cuda", dtype=torch.float16) * 0.1
        check(
            "conv-prefill",
            module.causal_conv1d_fn(x, w, activation="silu"),
            reference["causal_conv1d_fn"](x, w, activation="silu"),
        )
        state = x[:, :, -4:].contiguous()
        fast_state = state.clone()
        for n in range(4):
            token = torch.randn_like(x[:, :, :1])
            check(
                f"conv-decode-{n}",
                module.causal_conv1d_update(token, fast_state, w, activation="silu"),
                reference["causal_conv1d_update"](token, state, w, activation="silu"),
            )
            check(f"conv-state-{n}", fast_state, state)
    report = {
        "status": "CUDA_KERNEL_NUMERICAL_GATES_PASSED",
        "mode": mode,
        "rows": rows,
        "execution": proof,
        "scope": "Synthetic pinned dimensions and streaming states; does not measure language quality",
    }
    Path(output).write_text(json.dumps(report, indent=2))
    print(mode, report["status"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["fla", "fla_conv"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    main(args.mode, args.output)
