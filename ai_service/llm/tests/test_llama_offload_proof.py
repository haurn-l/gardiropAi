"""Native loader proof survives verbose templates and split callback messages."""

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "llama_offload_worker", Path(__file__).resolve().parents[1] / "scripts/llama_narrator_worker.py"
)
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


def test_offload_proof_survives_long_chat_template_and_callback_fragmentation():
    proof = worker.NativeOffloadProof()
    for chunk in ["load_tensors: offload", "ed 25/", "25 layers to G", "PU\n"]:
        proof.feed(chunk)
    for index in range(2000):
        proof.feed(f"chat template line {index}\n")
    assert proof.complete
    assert proof.matches == [("25", "25")]
    assert len(proof.tail) <= 256


@pytest.mark.parametrize(
    "line",
    [
        "",
        "CUDA0 model buffer allocated",
        "offloaded 0/0 layers to GPU",
        "offloaded 24/25 layers to GPU",
    ],
)
def test_absent_or_partial_offload_still_rejected(line):
    proof = worker.NativeOffloadProof()
    proof.feed(line)
    assert not proof.complete


def test_partial_offload_not_erased_by_later_complete_load():
    proof = worker.NativeOffloadProof()
    proof.feed("offloaded 24/25 layers to GPU\n")
    proof.feed("offloaded 25/25 layers to GPU\n")
    assert not proof.complete
