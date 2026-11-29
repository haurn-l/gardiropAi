"""Reporting must distinguish repeated queries and compare image identity across fixture servers."""

import copy
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "optimization_report", Path(__file__).resolve().parents[1] / "scripts/optimize_chat.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def report():
    def row(repeat, ms):
        return {
            "repeat": repeat,
            "httpMilliseconds": ms,
            "result": {
                "outfit": {
                    "items": [
                        {
                            "itemId": "T1",
                            "category": "upper",
                            "images": {"FRONT": {"url": "http://fixture-1/x", "sha256": "a" * 64}},
                        }
                    ]
                },
                "explanation": "same",
                "narrationStatus": "GENERATED",
                "timingMilliseconds": {"total": ms},
            },
        }

    return {
        "cases": [row(0, 100), row(1, 10)],
        "sampledMemory": {},
        "narrationQuality": {"acceptedQwenOutputs": 2},
    }


def test_summary_keeps_first_and_repeated_query_latency_separate():
    result = module.summary(report())
    assert result["firstQueriesMeanMs"] == 100
    assert result["repeatedQueriesMeanMs"] == 10
    assert result["meanHttpMs"] == 55


def test_quality_comparison_uses_image_sha_and_records_text_changes():
    baseline = report()
    changed = copy.deepcopy(baseline)
    changed["cases"][0]["result"]["outfit"]["items"][0]["images"]["FRONT"]["url"] = (
        "http://fixture-2/x"
    )
    assert module.compare_http(baseline, changed)["sameOutfits"]
    changed["cases"][0]["result"]["outfit"]["items"][0]["images"]["FRONT"]["sha256"] = "b" * 64
    assert not module.compare_http(baseline, changed)["sameOutfits"]
    changed["cases"][1]["result"]["explanation"] = "different"
    assert not module.compare_http(baseline, changed)["sameExplanations"]
    changed["cases"][1]["result"]["narrationStatus"] = "FALLBACK"
    assert not module.compare_http(baseline, changed)["generatedAll"]
