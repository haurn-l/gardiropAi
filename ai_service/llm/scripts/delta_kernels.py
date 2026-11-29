"""Explicit, audited Qwen3.5 kernel selection in the worker process only."""

import inspect
from importlib.metadata import version

NAMES = (
    "torch_chunk_gated_delta_rule",
    "torch_recurrent_gated_delta_rule",
    "causal_conv1d_fn",
    "causal_conv1d_update",
)


def configure(mode, device):
    if mode not in {"default", "reference", "fla", "fla_conv"}:
        raise ValueError("Unknown DeltaNet kernel mode")
    from transformers.models.qwen3_5 import modeling_qwen3_5 as module

    counts = dict.fromkeys(NAMES, 0)
    proof = {"mode": mode, "completedCalls": counts, "implementations": {}}
    if mode == "default":
        proof["scope"] = "Library dispatch; package availability is not execution proof"
        return proof
    if version("transformers") != "5.24.1":
        raise ValueError("Explicit kernel adapter requires Transformers 5.24.1")
    functions = {name: inspect.unwrap(getattr(module, name)) for name in NAMES}
    implementations = {name: "pytorch_reference" for name in NAMES}
    if mode in {"fla", "fla_conv"}:
        if device != "cuda" or version("fla-core") != "0.6.0":
            raise ValueError("FLA experiment requires CUDA and fla-core 0.6.0")
        from fla.ops.gated_delta_rule import (
            chunk_gated_delta_rule,
            fused_recurrent_gated_delta_rule,
        )

        def chunk(query, key, value, **kwargs):
            kwargs.pop("chunk_size", None)
            return chunk_gated_delta_rule(query, key, value, **kwargs)

        def recurrent(query, key, value, **kwargs):
            return fused_recurrent_gated_delta_rule(query, key, value, **kwargs)

        functions.update(
            torch_chunk_gated_delta_rule=chunk, torch_recurrent_gated_delta_rule=recurrent
        )
        implementations.update(
            torch_chunk_gated_delta_rule="fla_triton_chunk",
            torch_recurrent_gated_delta_rule="fla_triton_recurrent",
        )
    if mode == "fla_conv":
        from fla.modules.causal_conv1d import causal_conv1d, causal_conv1d_update

        def conv(x, weight, bias=None, activation=None, **kwargs):
            if kwargs.get("seq_idx") is not None or kwargs.get("cu_seqlens") is not None:
                raise ValueError("Experimental convolution supports unpacked inference only")
            y, _ = causal_conv1d(
                x.transpose(1, 2).contiguous(),
                weight=weight,
                bias=bias,
                activation=activation,
                backend="triton",
            )
            return y.transpose(1, 2)

        def update(x, state, weight, bias=None, activation=None):
            if x.shape[-1] != 1:
                raise ValueError("Experimental cached convolution expects one token")
            y, _ = causal_conv1d_update(
                x.transpose(1, 2).contiguous(),
                cache=state,
                weight=weight,
                bias=bias,
                activation=activation,
            )
            return y.transpose(1, 2)

        functions.update(causal_conv1d_fn=conv, causal_conv1d_update=update)
        implementations.update(
            causal_conv1d_fn="fla_triton_conv", causal_conv1d_update="fla_triton_conv_update"
        )
    for name, function in functions.items():

        def wrap(fn, key):
            def counted(*args, **kwargs):
                result = fn(*args, **kwargs)
                counts[key] += 1
                return result

            return counted

        setattr(module, name, wrap(function, name))
    proof["implementations"] = implementations
    proof["scope"] = (
        "Counters increment only after the selected implementation returns successfully"
    )
    return proof
