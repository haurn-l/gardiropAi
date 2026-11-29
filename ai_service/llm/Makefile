UV ?= uv
PYTHON ?= $(UV) run python
RUFF ?= $(UV) run ruff
MODEL_PYTHON ?= ../clothing_pipeline/.venv/bin/python
NARRATOR_CONFIG ?= configs/narrator.local.json
NARRATION_DEMO_CONFIG ?= configs/narration_demo.local.json
export PYTHONPATH := src
export PYTHONDONTWRITEBYTECODE := 1

.DEFAULT_GOAL := help
.PHONY: help lock setup check knowledge-check lint format-check test smoke-core research-status

help:
	@echo "make lock             Resolve the small core environment (no model packages)"
	@echo "make setup            Install core dependencies"
	@echo "make check            Knowledge, lint, formatting and tests"
	@echo "make smoke-core       Technical session/RAG smoke; no neural models"
	@echo "make smoke-context    Context update and matched cards/no-cards smoke"
	@echo "make rule-audit       Forty cards, metadata coverage and full prose report"
	@echo "make smoke-graph      Synthetic causal graph comparison (no neural model)"
	@echo "make research-status  Selected provider and research gates"
	@echo "make demo-outfits     Rehearse the two approved wardrobe/weather requests"
	@echo "make narrator-prepare Prepare pinned Qwen in an isolated environment"
	@echo "make narrator-check   Verify local model files and environment offline"
	@echo "make smoke-narration  Core narration gates, no neural model"
	@echo "make demo-narration   Real RAG + native outfit selection + Qwen explanation"

lock:
	$(UV) lock

setup:
	$(UV) sync

knowledge-check:
	$(PYTHON) scripts/validate_knowledge.py

lint:
	$(RUFF) check src tests scripts

format-check:
	$(RUFF) format --check src tests scripts

test:
	$(PYTHON) -m pytest -q

check: knowledge-check lint format-check test

smoke-core:
	$(PYTHON) scripts/smoke_core.py

.PHONY: smoke-context
smoke-context:
	$(PYTHON) scripts/smoke_context.py

research-status:
	$(PYTHON) scripts/research_status.py

.PHONY: rule-audit smoke-graph semantic-setup cards-prepare smoke-card-search
rule-audit:
	$(PYTHON) scripts/audit_rules.py $(if $(CATALOG),--catalog "$(CATALOG)")

smoke-graph:
	$(PYTHON) scripts/smoke_graph.py

semantic-setup:
	$(UV) sync --extra semantic

cards-prepare:
	$(UV) run --extra semantic python scripts/prepare_card_encoder.py $(if $(CARD_REVISION),--revision "$(CARD_REVISION)")

smoke-card-search:
	$(UV) run --extra semantic python scripts/smoke_card_search.py --encoder "$(CARD_ENCODER)"

.PHONY: demo-outfits
demo-outfits:
	$(MODEL_PYTHON) scripts/demo_outfits.py --config configs/outfit_demo.local.json

.PHONY: narrator-prepare narrator-check smoke-narration demo-narration
narrator-prepare:
	$(PYTHON) scripts/prepare_narrator.py --torch-python "$(MODEL_PYTHON)"

narrator-check:
	$(PYTHON) scripts/prepare_narrator.py --torch-python "$(MODEL_PYTHON)" --offline

smoke-narration:
	$(PYTHON) scripts/smoke_narration.py

demo-narration:
	$(MODEL_PYTHON) scripts/demo_outfits.py --config "$(NARRATION_DEMO_CONFIG)" --narrator-config "$(NARRATOR_CONFIG)"

# HTTP uses the already prepared vision Python; no changes to its environment.
CHAT_CONFIG ?= configs/chat_service.local.json
DEVICE ?= cuda
REPEATS ?= 3
.PHONY: chat-prepare check-http chat-api smoke-chat benchmark-chat
chat-prepare:
	$(PYTHON) scripts/prepare_chat.py

check-http:
	$(MODEL_PYTHON) -m pytest -q

chat-api:
	$(MODEL_PYTHON) scripts/run_chat_api.py --config "$(CHAT_CONFIG)"

smoke-chat:
	$(MODEL_PYTHON) scripts/smoke_chat.py --config "$(CHAT_CONFIG)" --repeats "$(REPEATS)"

benchmark-chat:
	$(PYTHON) scripts/benchmark_chat.py --device "$(DEVICE)" --repeats "$(REPEATS)"

.PHONY: gpu-report
gpu-report:
	$(PYTHON) scripts/gpu_report.py --repeats "$(REPEATS)"


.PHONY: fast-narrator-prepare optimize-report
fast-narrator-prepare:
	$(PYTHON) scripts/prepare_fast_narrator.py

optimize-report:
	$(PYTHON) scripts/optimize_chat.py --repeats "$(REPEATS)"

.PHONY: query-gpu-report
query-gpu-report:
	$(PYTHON) scripts/finish_query_optimization.py --repeats "$(REPEATS)"

.PHONY: advanced-prepare export-chat-accelerators advanced-gpu-report
advanced-prepare:
	$(PYTHON) scripts/prepare_advanced_backends.py $(ADVANCED_FLAGS)

export-chat-accelerators:
	./.runtime/onnx_trt14/env/bin/python scripts/export_accelerators.py

advanced-gpu-report:
	$(PYTHON) scripts/advanced_gpu_report.py --repeats "$(REPEATS)"

.PHONY: advanced-gpu-retry
advanced-gpu-retry:
	$(PYTHON) scripts/advanced_gpu_report.py --repeats "$(REPEATS)" --focused

.PHONY: natural-gpu-report
natural-gpu-report:
	$(PYTHON) scripts/finish_natural_chat.py --repeats "$(REPEATS)"
