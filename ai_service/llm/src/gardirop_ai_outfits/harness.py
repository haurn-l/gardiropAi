"""Atomic orchestration and deterministic acceptance gates, without neural inference."""

import copy

from .contracts import ParsedIntent, PreferenceProfile, RagConfig, TurnRequest, TurnResult
from .embeddings import Catalog, Queries, digest
from .errors import CoreError
from .graph import decorate_graph, expand_graph
from .intent import TurkishIntentProvider, apply_intent
from .knowledge import KnowledgeBase, label
from .prompts import PromptCompiler, explanation_view
from .rag import retrieve, validate_outfit
from .sessions import SessionStore


class OutfitHarness:
    def __init__(
        self,
        knowledge: KnowledgeBase,
        compiler: PromptCompiler,
        store: SessionStore | None = None,
        config: RagConfig | None = None,
        semantic_provider=None,
        intent_provider=None,
        query_provider=None,
    ):
        self.knowledge, self.compiler = knowledge, compiler
        self.store, self.config = store or SessionStore(), config or RagConfig()
        self.semantic_provider = semantic_provider
        self.intent_provider = intent_provider or TurkishIntentProvider()
        self.query_provider = query_provider

    def create_session(self, owner_id: str, profile: PreferenceProfile | None = None):
        return self.store.create(owner_id, self.knowledge.version, profile=profile)

    def policy_fingerprint(self):
        return digest(
            {
                "config": self.config.model_dump(),
                "knowledge": self.knowledge.version,
                "semantic": self.semantic_provider.fingerprint if self.semantic_provider else None,
                "intent": self.intent_provider.revision,
                "query_provider": self.query_provider.revision if self.query_provider else None,
            }
        )

    def handle(
        self, request: TurnRequest, catalog: Catalog, queries: Queries | None = None
    ) -> TurnResult:
        policy = self.policy_fingerprint()
        signature = digest(
            {
                "request": request.model_dump(),
                "policy": policy,
                "catalog": catalog.fingerprint,
                "queries": queries.fingerprint() if queries else None,
                "knowledge": self.knowledge.version,
                "config": self.config.model_dump(),
                "semantic_provider": self.semantic_provider.fingerprint
                if self.semantic_provider
                else None,
            }
        )
        with self.store.lock:
            original = self.store._get(request.owner_id, request.session_id)
            if request.request_id in original.receipts:
                previous_signature, previous_result = original.receipts[request.request_id]
                if previous_signature != signature:
                    raise CoreError(
                        "IDEMPOTENCY_CONFLICT", "Request ID reused with different input"
                    )
                return previous_result.model_copy(deep=True, update={"replayed": True})
            if request.expected_revision != original.context.revision:
                raise CoreError("STALE_REVISION", "Refresh session before another mutation")
            if original.context.status == "CLOSED":
                raise CoreError("SESSION_CLOSED", "Start a new session")
            session = copy.deepcopy(original)
        base_revision = session.context.revision
        base_generation = session.generation
        context = session.context
        action = request.action
        if action not in {"CREATE_OUTFIT", "UPDATE_GOAL", "REPLACE_ITEM", "CLOSE_SESSION"}:
            if context.policy_fingerprint not in {None, policy}:
                raise CoreError(
                    "STALE_POLICY", "Rebuild candidates after changing retrieval policy"
                )
            if (
                context.catalog_fingerprint is not None
                and context.catalog_fingerprint != catalog.fingerprint
            ):
                raise CoreError("STALE_CATALOG", "Rebuild against the current wardrobe snapshot")
            if context.knowledge_version != self.knowledge.version:
                raise CoreError("STALE_KNOWLEDGE", "Rebuild candidates with the current knowledge")
        candidates, packet, reasons, facts = [], None, {}, {}
        diagnostics = {}
        status = "UPDATED"
        if action in {"CREATE_OUTFIT", "UPDATE_GOAL", "REPLACE_ITEM"}:
            previous_edit = context.last_changes
            if action == "CREATE_OUTFIT" and context.revision != 0:
                raise CoreError("ALREADY_STARTED", "Use UPDATE_GOAL on an existing session")
            if action == "CREATE_OUTFIT":
                context.initial_user_text = request.user_text
            if request.user_text:
                context.latest_user_text = request.user_text
            if request.goal_patch and not request.user_text:
                context.latest_user_text = ""
            parsed = self.intent_provider.parse(request.user_text, context.model_copy(deep=True))
            if not isinstance(parsed, ParsedIntent):
                raise CoreError("INVALID_INTENT_PROVIDER", "Return a validated ParsedIntent")
            if parsed.clarification_required and request.goal_patch is None:
                raise CoreError(
                    "INTENT_CLARIFICATION_REQUIRED",
                    "Birden fazla kullanım amacı var; ana amacı belirtin",
                )
            try:
                apply_intent(context, parsed, request.goal_patch, request.request_id)
            except ValueError as exc:
                raise CoreError("INVALID_GOAL", str(exc)) from exc
            current_items = catalog.items_for(context.current_ids)
            if parsed.change_role and action == "UPDATE_GOAL":
                matches = [
                    i
                    for i in context.current_ids
                    if i in current_items
                    and current_items[i].role == parsed.change_role
                    and (
                        not parsed.change_subtypes
                        or label(current_items[i].subtype) in parsed.change_subtypes
                    )
                    and (
                        not parsed.change_accessory_type
                        or current_items[i].accessory_type == parsed.change_accessory_type
                    )
                ]
                if len(matches) != 1:
                    raise CoreError(
                        "INTENT_CLARIFICATION_REQUIRED",
                        "Mevcut kombinde hangi parçayı değiştireyim?",
                    )
                action = "REPLACE_ITEM"
                request = request.model_copy(update={"item_id": matches[0]})
            if request.weather is not None:
                context.weather = request.weather.model_copy(deep=True)
            if queries is None and self.query_provider is not None:
                queries = self.query_provider.encode(context.model_copy(deep=True), catalog.encoder)
            if queries is None:
                raise CoreError("MISSING_QUERY", "Supply versioned vectors or a query provider")
            if queries.context_fingerprint is not None and queries.context_fingerprint != digest(
                {
                    "goal": context.goal.model_dump(),
                    "weather": context.weather.model_dump(),
                    "unresolved_requests": context.unresolved_requests,
                }
            ):
                raise CoreError("STALE_QUERY_CONTEXT", "Re-encode the active goal and weather")
            exclusions = (set(context.excluded_ids) - set(request.remove_excluded_ids)) | set(
                request.add_excluded_ids
            )
            if not exclusions <= catalog.items.keys():
                raise CoreError("UNKNOWN_ITEM", "Exclusion references an unknown item")
            if exclusions & set(context.locked_ids):
                raise CoreError("CONSTRAINT_CONFLICT", "Cannot exclude a locked item")
            context.excluded_ids = sorted(exclusions)
            context.preserved_ids, context.turn_excluded_ids = [], []
            context.turn_required_accessories = list(parsed.add_accessories)
            context.turn_replacement_subtypes = {}
            previously_replaced = []
            if action == "UPDATE_GOAL" and parsed.add_accessories:
                context.preserved_ids = list(context.current_ids)
            if action == "REPLACE_ITEM":
                if request.item_id not in context.current_ids:
                    raise CoreError("NOT_IN_CURRENT_OUTFIT", "Only a current item can be replaced")
                if request.item_id in context.locked_ids:
                    raise CoreError("LOCKED_ITEM", "Unlock before replacing")
                context.preserved_ids = [i for i in context.current_ids if i != request.item_id]
                context.turn_excluded_ids = [request.item_id]
                target = current_items.get(request.item_id)
                if target:
                    replacement_slot = [target.role, target.accessory_type]
                    if previous_edit.get("replacement_slot") == replacement_slot:
                        previously_replaced = previous_edit.get("replaced_item_ids", [])
                    context.last_changes.update(
                        replacement_role=target.role,
                        replacement_slot=replacement_slot,
                        replaced_item_ids=list(dict.fromkeys([*previously_replaced, target.id]))[
                            -12:
                        ],
                    )
                if parsed.change_subtypes and target and target.role == parsed.change_role:
                    context.turn_replacement_subtypes = {target.role: parsed.change_subtypes}
                kind = parsed.change_accessory_type
                if (
                    kind
                    and target
                    and target.accessory_type == kind
                    and kind not in context.turn_required_accessories
                ):
                    context.turn_required_accessories.append(kind)
            context.last_changes["requested_accessories"] = list(parsed.add_accessories)
            context.wardrobe_revision = catalog.revision
            context.catalog_fingerprint = catalog.fingerprint
            context.knowledge_version = self.knowledge.version
            context.policy_fingerprint = policy
            cards = self.knowledge.select(
                context, catalog.items, self.config.max_cards, dense_provider=self.semantic_provider
            )
            context.active_card_ids = [c.id for c in cards]
            context.revision += 1
            session.graph = expand_graph(session.graph, context, catalog.items, cards)
            candidates, reasons, diagnostics = retrieve(
                context,
                catalog,
                queries,
                session.graph,
                self.knowledge.cards,
                self.config,
                self.knowledge.rule_engine,
            )
            if previously_replaced:
                rejected = set(previously_replaced)
                fresh = [c for c in candidates if rejected.isdisjoint(c.item_ids)]
                candidates = fresh or candidates
            if candidates:
                # Cards must apply to an actual complete candidate, not merely to unrelated
                # items spread over the entire wardrobe. Preserve the approved full text.
                cards = self.knowledge.select(
                    context,
                    catalog.items,
                    self.config.max_cards,
                    outfit_ids=[candidate.item_ids for candidate in candidates],
                    dense_provider=self.semantic_provider,
                    evidence_card_ids=sorted(
                        {
                            f["card_id"]
                            for candidate in candidates
                            for f in candidate.findings
                            if f["status"] in {"support", "tension"}
                        }
                    ),
                )
                context.active_card_ids = [card.id for card in cards]
                candidate_items = catalog.items
                for candidate in candidates:
                    subset = {i: candidate_items[i] for i in candidate.item_ids}
                    applicable = [
                        card for card in cards if self.knowledge.applicable(card, context, subset)
                    ]
                    candidate.applicable_card_ids = [card.id for card in applicable]
                    candidate.observations = self.knowledge.observations(
                        applicable, list(subset.values())
                    )
                session.graph = expand_graph(session.graph, context, catalog.items, cards)
                packet = self.compiler.compile(
                    context,
                    catalog,
                    candidates,
                    cards,
                    request.user_text,
                    include_cards=self.config.decision_cards,
                    freeze_candidates=self.config.decision_provider == "text-conditioned-outfit",
                )
                candidates = [c for c in candidates if c.id in packet.candidate_ids]
                for candidate in candidates:
                    candidate.applicable_card_ids = [
                        key for key in candidate.applicable_card_ids if key in packet.sent_card_ids
                    ]
                    candidate.observations = [
                        text
                        for text in candidate.observations
                        if text.split(":", 1)[0] in packet.sent_card_ids
                    ]
                status = "CANDIDATES_READY"
            else:
                status = (
                    "NO_OUTFIT" if diagnostics.get("no_outfit_proven") else "SEARCH_LIMIT_REACHED"
                )
            session.pending = candidates
            session.selected = None
            facts = {
                "selection_source": "pending_decision_model_or_explicit_manual_selection",
                "retrieval_score_is_outfit_quality": False,
                "applicable_card_ids": context.active_card_ids,
                "cards_sent_to_decision": packet.sent_card_ids if packet else [],
                "graph_nodes": session.graph.number_of_nodes(),
                "graph_edges": session.graph.number_of_edges(),
                "styling_rules_considered": len(self.knowledge.rule_engine.rules),
                "graph_ranking_is_learned": False,
                "intent_parser": self.intent_provider.revision,
                "query_context_bound": queries.context_fingerprint is not None,
            }
            diagnostics["card_retrieval"] = (
                "BM25_PLUS_DENSE_RRF" if self.semantic_provider else "BM25_LEXICAL_ONLY"
            )
        elif action == "SELECT_CANDIDATE":
            if context.catalog_fingerprint != catalog.fingerprint:
                raise CoreError("STALE_CATALOG", "Rebuild candidates against the current wardrobe")
            selected = next((c for c in session.pending if c.id == request.candidate_id), None)
            if selected is None:
                raise CoreError(
                    "INVALID_SELECTION", "Candidate is not in the current decision packet"
                )
            validate_outfit(selected.item_ids, context, catalog, self.config)
            context.current_ids = list(selected.item_ids)
            session.selected = selected.model_copy(deep=True)
            context.preserved_ids, context.turn_excluded_ids = [], []
            context.turn_required_accessories = []
            context.turn_replacement_subtypes = {}
            context.revision += 1
            session.pending = []
            status = "READY"
            facts = self._facts(context, catalog)
            # Explanations can only cite cards whose full text was sent to the selector.
            session.selected.findings = [
                f for f in session.selected.findings if f["card_id"] in selected.applicable_card_ids
            ]
            facts["selection_source"] = "explicit_manual_selection_not_model_output"
        elif action in {"LOCK_ITEM", "UNLOCK_ITEM"}:
            if request.item_id not in context.current_ids:
                raise CoreError(
                    "NOT_IN_CURRENT_OUTFIT", "Only current pieces can be locked/unlocked"
                )
            if action == "LOCK_ITEM":
                context.locked_ids = sorted(set(context.locked_ids) | {request.item_id})
            else:
                context.locked_ids = [i for i in context.locked_ids if i != request.item_id]
            context.revision += 1
            session.pending = []
        elif action == "EXPLAIN_OUTFIT":
            if context.current_ids:
                try:
                    validate_outfit(context.current_ids, context, catalog, self.config)
                except CoreError as exc:
                    raise CoreError(
                        "CURRENT_OUTFIT_REQUIRES_RESELECTION",
                        "Current outfit conflicts with the updated request",
                    ) from exc
            facts = self._facts(context, catalog)
            status = "READY" if context.current_ids else "UPDATED"
        elif action == "CLOSE_SESSION":
            context.status = "CLOSED"
            context.revision += 1
            session.pending = []
            session.graph.clear()
            session.selected = None
            status = "CLOSED"
        if action not in {"CREATE_OUTFIT", "UPDATE_GOAL", "REPLACE_ITEM", "CLOSE_SESSION"}:
            cards = [c for c in self.knowledge.cards if c.id in context.active_card_ids]
            session.graph = expand_graph(session.graph, context, catalog.items, cards)
        if action != "CLOSE_SESSION":
            decorate_graph(
                session.graph,
                context,
                catalog,
                queries,
                session.pending or ([session.selected] if session.selected else []),
            )
        if session.selected and action in {"EXPLAIN_OUTFIT", "SELECT_CANDIDATE"}:
            facts["explanation_context"] = explanation_view(
                context, catalog, session.selected, session.selected.applicable_card_ids
            )
            facts["styling_evidence"] = session.selected.findings
            facts["graph_score"] = session.selected.graph_score
            facts["whole_score"] = session.selected.whole_score
            facts["score_semantics"] = "editorial_heuristic_not_probability"
        if "graph_nodes" in facts:
            facts["graph_nodes"] = session.graph.number_of_nodes()
            facts["graph_edges"] = session.graph.number_of_edges()
        session.events.append(
            {
                "action": action,
                "revision": context.revision,
                "status": status,
                "neural_inference": False,
            }
        )
        result = TurnResult(
            status=status,
            context=context.model_copy(deep=True),
            candidates=candidates,
            packet=packet,
            reasons=reasons,
            facts=facts,
            diagnostics=diagnostics,
        )
        with self.store.lock:
            if self.policy_fingerprint() != policy:
                raise CoreError("STALE_POLICY", "Retrieval policy changed during computation")
            current = self.store._get(request.owner_id, request.session_id)
            if request.request_id in current.receipts:
                old_signature, old_result = current.receipts[request.request_id]
                if old_signature != signature:
                    raise CoreError(
                        "IDEMPOTENCY_CONFLICT", "Request ID reused with different input"
                    )
                return old_result.model_copy(deep=True, update={"replayed": True})
            if current.context.revision != base_revision or current.generation != base_generation:
                raise CoreError("STALE_REVISION", "Session changed during computation")
            self.store.commit(session, request.request_id, signature, result)
            return result.model_copy(deep=True)

    @staticmethod
    def _facts(context, catalog):
        if context.current_ids and context.catalog_fingerprint != catalog.fingerprint:
            raise CoreError("STALE_CATALOG", "Current outfit needs wardrobe revalidation")
        items = catalog.items
        return {
            "current_items": [items[i].model_dump() for i in context.current_ids],
            "goal": context.goal.model_dump(),
            "weather": context.weather.model_dump(),
            "locked_ids": context.locked_ids,
            "last_changes": context.last_changes,
            "unknown_item_properties_remain_unknown": True,
            "limits": [
                "Fit/comfort/material not inferred",
                "No generated explanation or learned aesthetic probability",
            ],
        }
