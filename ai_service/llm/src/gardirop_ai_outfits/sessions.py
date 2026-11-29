"""Bounded, process-local session store with TTL and atomic revision updates."""

import copy
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field

import networkx as nx

from .contracts import Candidate, Context, PreferenceProfile, TurnResult
from .errors import CoreError


@dataclass
class Session:
    context: Context
    expires_at: float
    graph: nx.MultiGraph = field(default_factory=nx.MultiGraph)
    pending: list[Candidate] = field(default_factory=list)
    receipts: OrderedDict = field(default_factory=OrderedDict)
    events: list[dict] = field(default_factory=list)
    selected: Candidate | None = None
    generation: int = 0
    conversation_title: str | None = None
    conversation_title_source: str | None = None


class SessionStore:
    def __init__(
        self,
        ttl_seconds: float = 1800,
        capacity: int = 128,
        receipt_limit: int = 64,
        clock=time.monotonic,
    ):
        if ttl_seconds <= 0 or capacity < 1 or receipt_limit < 1:
            raise ValueError("Positive TTL/capacity/receipt limit required")
        self.ttl_seconds, self.capacity, self.receipt_limit = ttl_seconds, capacity, receipt_limit
        self.clock = clock
        self._sessions = {}
        self.lock = threading.RLock()

    def create(
        self, owner_id: str, knowledge_version: str, profile: PreferenceProfile | None = None
    ) -> Context:
        if not owner_id or len(owner_id) > 150:
            raise CoreError("INVALID_OWNER", "Owner identity is required")
        if profile is not None and profile.owner_id != owner_id:
            raise CoreError("PROFILE_OWNER_MISMATCH", "Preference profile belongs to another owner")
        with self.lock:
            now = self.clock()
            self._sessions = {k: v for k, v in self._sessions.items() if v.expires_at > now}
            if len(self._sessions) >= self.capacity:
                raise CoreError("SESSION_CAPACITY", "Retry after a session expires")
            context = Context(
                owner_id=owner_id, session_id=uuid.uuid4().hex, knowledge_version=knowledge_version
            )
            if profile is not None:
                context.goal = profile.preferences.apply(context.goal)
                context.intent_sources = {
                    field: {
                        "scope": "user",
                        "source": "EXPLICIT_PREFERENCE_PROFILE",
                        "profile_revision": profile.revision,
                    }
                    for field in profile.preferences.model_fields_set
                }
            self._sessions[context.session_id] = Session(context, now + self.ttl_seconds)
            return context.model_copy(deep=True)

    def _get(self, owner_id: str, session_id: str) -> Session:
        session = self._sessions.get(session_id)
        if session is None or session.context.owner_id != owner_id:
            raise CoreError("SESSION_NOT_FOUND", "Session not found for this owner")
        if session.expires_at <= self.clock():
            del self._sessions[session_id]
            raise CoreError("SESSION_EXPIRED", "Session expired; start a new session")
        return session

    def snapshot(self, owner_id: str, session_id: str) -> Session:
        with self.lock:
            return copy.deepcopy(self._get(owner_id, session_id))

    def commit(self, session: Session, request_id: str, fingerprint: str, result: TurnResult):
        session.generation += 1
        session.receipts[request_id] = (fingerprint, result.model_copy(deep=True))
        while len(session.receipts) > self.receipt_limit:
            session.receipts.popitem(last=False)
        session.events = session.events[-64:]
        session.expires_at = self.clock() + self.ttl_seconds
        self._sessions[session.context.session_id] = session
