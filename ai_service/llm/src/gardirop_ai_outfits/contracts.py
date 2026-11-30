"""Explicit contracts; unknown garment properties stay unknown."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Role = Literal["upper", "lower", "outer", "shoes", "accessory"]
AccessoryType = Literal["watch", "belt", "hat"]
Action = Literal[
    "CREATE_OUTFIT",
    "UPDATE_GOAL",
    "REPLACE_ITEM",
    "LOCK_ITEM",
    "UNLOCK_ITEM",
    "SELECT_CANDIDATE",
    "EXPLAIN_OUTFIT",
    "CLOSE_SESSION",
]
Identifier = str


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, validate_assignment=True)


class Attributes(Contract):
    pattern_family: str | None = None
    pattern_scale: Literal["small", "medium", "large"] | None = None
    material: str | None = None
    cuff_type: Literal["single", "double"] | None = None
    personal_fit: str | None = None
    personal_comfort: bool | None = None
    pattern_prominence: Literal["subtle", "dominant"] | None = None
    garment_volume: Literal["slim", "regular", "relaxed", "wide"] | None = None
    length_category: Literal["short", "regular", "long"] | None = None
    collar_type: str | None = None
    collar_opening: Literal["small", "medium", "large"] | None = None
    lapel_width: Literal["small", "medium", "large"] | None = None
    tie_width: Literal["small", "medium", "large"] | None = None
    hem_width: Literal["narrow", "regular", "wide"] | None = None
    hem_length: Literal["cropped", "regular", "long"] | None = None
    shoe_visual_weight: Literal["light", "medium", "heavy"] | None = None
    surface_texture: str | None = None
    surface_finish: Literal["matte", "lustrous"] | None = None
    thermal_weight: Literal["light", "medium", "heavy"] | None = None
    headwear_style: Literal["flat_cap", "baseball_cap", "other"] | None = None


class Item(Contract):
    id: str = Field(min_length=1, max_length=150)
    role: Role
    title: str = Field(min_length=1, max_length=400)
    subtype: str | None = Field(default=None, max_length=100)
    colors: list[str] = Field(default_factory=list, max_length=12)
    activities: list[str] = Field(default_factory=list, max_length=12)
    accessory_type: str | None = None
    attributes: Attributes = Field(default_factory=Attributes)
    temperature_min: float | None = Field(default=None, allow_inf_nan=False)
    temperature_max: float | None = Field(default=None, allow_inf_nan=False)
    metadata_source: str = Field(min_length=1, max_length=400)
    attribute_sources: dict[str, str] = Field(default_factory=dict)
    style_tags: list[str] = Field(default_factory=list, max_length=12)
    formality: Literal["casual", "smart", "formal"] | None = None

    @model_validator(mode="after")
    def valid_range(self):
        if (
            self.temperature_min is not None
            and self.temperature_max is not None
            and self.temperature_min > self.temperature_max
        ):
            raise ValueError("temperature_min exceeds temperature_max")
        if self.accessory_type and self.role != "accessory":
            raise ValueError("accessory_type requires accessory role")
        return self


class Weather(Contract):
    temperature_c: float | None = Field(default=None, allow_inf_nan=False)
    # Supplied by an upstream policy/user; never inferred from book palette seasons.
    thermal_context: Literal["hot", "cold", "mild"] | None = None
    condition: str | None = None


class Goal(Contract):
    occasion: str | None = Field(default=None, max_length=150)
    dress_code: str | None = Field(default=None, max_length=150)
    style_goals: list[str] = Field(default_factory=list, max_length=12)
    activities: list[str] = Field(default_factory=list, max_length=12)
    # Explicit structured intent; missing text interpretation must remain unknown.
    activity_mode: Literal["sport", "relaxed", "polished"] | None = None
    comfort_priority: bool | None = None
    preferred_palette: list[str] = Field(default_factory=list, max_length=12)
    excluded_colors: list[str] = Field(default_factory=list, max_length=12)
    required_roles: list[Role] = Field(default_factory=lambda: ["upper", "lower", "shoes"])
    optional_roles: list[Role] = Field(default_factory=lambda: ["outer", "accessory"])

    @model_validator(mode="after")
    def distinct_roles(self):
        if not self.required_roles:
            raise ValueError("At least one required role is needed")
        if len(set(self.required_roles)) != len(self.required_roles):
            raise ValueError("Duplicate required role")
        if len(set(self.optional_roles)) != len(self.optional_roles):
            raise ValueError("Duplicate optional role")
        if set(self.required_roles) & set(self.optional_roles):
            raise ValueError("Required and optional roles overlap")
        return self


class GoalPatch(Contract):
    occasion: str | None = None
    dress_code: str | None = None
    style_goals: list[str] | None = None
    activities: list[str] | None = None
    activity_mode: Literal["sport", "relaxed", "polished"] | None = None
    comfort_priority: bool | None = None
    preferred_palette: list[str] | None = None
    excluded_colors: list[str] | None = None
    required_roles: list[Role] | None = None
    optional_roles: list[Role] | None = None

    def apply(self, goal: Goal) -> Goal:
        data = goal.model_dump()
        for key in self.model_fields_set:
            value = getattr(self, key)
            if value is None and key not in {
                "occasion",
                "dress_code",
                "activity_mode",
                "comfort_priority",
            }:
                raise ValueError(f"{key} cannot be null; use an empty list when allowed")
            data[key] = value
        return Goal.model_validate(data)


class TurnRequest(Contract):
    owner_id: str = Field(min_length=1, max_length=150)
    session_id: str = Field(min_length=1, max_length=150)
    request_id: str = Field(min_length=1, max_length=150)
    expected_revision: int = Field(ge=0)
    action: Action
    user_text: str = Field(default="", max_length=8000)
    goal_patch: GoalPatch | None = None
    weather: Weather | None = None
    item_id: str | None = None
    candidate_id: str | None = None
    add_excluded_ids: list[str] = Field(default_factory=list, max_length=100)
    remove_excluded_ids: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def action_fields(self):
        if self.action in {"LOCK_ITEM", "UNLOCK_ITEM", "REPLACE_ITEM"} and not self.item_id:
            raise ValueError("item_id is required for this action")
        if self.action == "SELECT_CANDIDATE" and not self.candidate_id:
            raise ValueError("candidate_id is required")
        if self.action not in {"CREATE_OUTFIT", "UPDATE_GOAL", "REPLACE_ITEM"}:
            if (
                self.goal_patch is not None
                or self.weather is not None
                or self.add_excluded_ids
                or self.remove_excluded_ids
            ):
                raise ValueError("This action cannot change goal/weather/exclusions")
        if self.action not in {"LOCK_ITEM", "UNLOCK_ITEM", "REPLACE_ITEM"} and self.item_id:
            raise ValueError("Unexpected item_id")
        if self.action != "SELECT_CANDIDATE" and self.candidate_id:
            raise ValueError("Unexpected candidate_id")
        if set(self.add_excluded_ids) & set(self.remove_excluded_ids):
            raise ValueError("Conflicting exclusion patch")
        return self


class Context(Contract):
    owner_id: str
    session_id: str
    revision: int = 0
    status: Literal["OPEN", "CLOSED"] = "OPEN"
    initial_user_text: str = ""
    latest_user_text: str = ""
    goal: Goal = Field(default_factory=Goal)
    weather: Weather = Field(default_factory=Weather)
    locked_ids: list[str] = Field(default_factory=list)
    excluded_ids: list[str] = Field(default_factory=list)
    preserved_ids: list[str] = Field(default_factory=list)
    turn_excluded_ids: list[str] = Field(default_factory=list)
    turn_required_accessories: list[AccessoryType] = Field(default_factory=list)
    turn_replacement_subtypes: dict[Role, list[str]] = Field(default_factory=dict)
    current_ids: list[str] = Field(default_factory=list)
    active_card_ids: list[str] = Field(default_factory=list)
    wardrobe_revision: str | None = None
    catalog_fingerprint: str | None = None
    knowledge_version: str
    policy_fingerprint: str | None = None
    intent_sources: dict[str, dict] = Field(default_factory=dict)
    last_changes: dict = Field(default_factory=dict)
    superseded_goals: list[dict] = Field(default_factory=list)
    unresolved_requests: list[str] = Field(default_factory=list)


class PreferenceProfile(Contract):
    owner_id: str
    revision: str
    preferences: GoalPatch


class ParsedIntent(Contract):
    patch: GoalPatch = Field(default_factory=GoalPatch)
    source: str
    evidence: dict[str, str] = Field(default_factory=dict)
    change_role: Role | None = None
    change_accessory_type: AccessoryType | None = None
    change_subtypes: list[str] = Field(default_factory=list)
    add_accessories: list[AccessoryType] = Field(default_factory=list)
    supersede_occasion: bool = False
    unresolved: list[str] = Field(default_factory=list)
    clarification_required: bool = False


class Candidate(Contract):
    id: str
    item_ids: list[str]
    retrieval_score: float = Field(allow_inf_nan=False)
    observations: list[str] = Field(default_factory=list)
    applicable_card_ids: list[str] = Field(default_factory=list)
    graph_score: float = Field(default=0.0, ge=-1, le=1, allow_inf_nan=False)
    whole_score: float = Field(default=0.0, ge=-1, le=1, allow_inf_nan=False)
    ranking_score: float = Field(default=0.0, allow_inf_nan=False)
    evidence_coverage: float = Field(default=0.0, ge=0, le=1, allow_inf_nan=False)
    findings: list[dict] = Field(default_factory=list)

    @field_validator("item_ids")
    @classmethod
    def unique_items(cls, value):
        if not value or len(set(value)) != len(value):
            raise ValueError("Empty/duplicate candidate items")
        return value


class RagConfig(Contract):
    combination_policy: Literal["enes-styling-preferences-v2"] = "enes-styling-preferences-v2"
    combination_scope: Literal["application"] = "application"
    enforce_styling_completion: bool = True
    decision_provider: Literal["manual", "laya", "text-conditioned-outfit"] = "manual"
    decision_cards: bool = True
    context_revision: Literal["context-core04-v1"] = "context-core04-v1"
    top_per_role: int = Field(default=4, ge=1, le=32)
    max_role_pool: int = Field(default=8, ge=1, le=64)
    beam_width: int = Field(default=32, ge=1, le=256)
    candidate_limit: int = Field(default=16, ge=1, le=128)
    max_accessories: int = Field(default=3, ge=0, le=6)
    accessory_type_limit: Literal[1] = 1
    max_cards: int = Field(default=8, ge=1, le=40)
    mode: Literal["graph", "baseline"] = "graph"
    graph_neighbors: int = Field(default=4, ge=0, le=32)
    use_whole_rules: bool = True
    use_diversity: bool = True
    exact_search_limit: int = Field(default=2048, ge=0, le=100_000)
    max_expansions: int = Field(default=20_000, ge=1, le=1_000_000)
    max_pair_evaluations: int = Field(default=4000, ge=1, le=100_000)
    relevance_weight: float = Field(default=0.6, ge=0, le=1, allow_inf_nan=False)
    graph_weight: float = Field(default=0.25, ge=0, le=1, allow_inf_nan=False)
    whole_weight: float = Field(default=0.15, ge=0, le=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def coherent_limits(self):
        if self.max_role_pool < self.top_per_role:
            raise ValueError("max_role_pool must cover top_per_role")
        if self.beam_width < self.candidate_limit:
            raise ValueError("beam_width must cover candidate_limit")
        if abs(self.relevance_weight + self.graph_weight + self.whole_weight - 1) > 1e-6:
            raise ValueError("Ranking weights must sum to one")
        return self


class BudgetUsage(Contract):
    count: int = Field(ge=0)
    limit: int = Field(gt=0)
    tokenizer_id: str
    verified_for_model: bool
    model_revision: str | None = None
    input_sha256: str | None = None
    serialization_revision: str | None = None

    @model_validator(mode="after")
    def pinned_verification(self):
        if self.verified_for_model and (not self.model_revision or not self.tokenizer_id):
            raise ValueError("Verified budgets require the actual checkpoint and tokenizer IDs")
        return self


class DecisionPacket(Contract):
    state: str
    questions: dict
    candidate_ids: list[str]
    sent_card_ids: list[str]
    omitted_card_ids: list[str]
    budget: BudgetUsage | None = None
    warnings: list[str] = Field(default_factory=list)
    input_sha256: str | None = None
    view: Literal["cards", "no_cards"] = "cards"
    candidate_order: list[str] = Field(default_factory=list)
    packing_trace: list[dict] = Field(default_factory=list)


class TurnResult(Contract):
    status: Literal[
        "CANDIDATES_READY", "NO_OUTFIT", "SEARCH_LIMIT_REACHED", "READY", "UPDATED", "CLOSED"
    ]
    context: Context
    candidates: list[Candidate] = Field(default_factory=list)
    packet: DecisionPacket | None = None
    reasons: dict[str, int] = Field(default_factory=dict)
    facts: dict = Field(default_factory=dict)
    replayed: bool = False
    neural_inference: bool = False
    diagnostics: dict = Field(default_factory=dict)
