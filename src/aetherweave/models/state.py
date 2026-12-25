"""WorldState, Event, ActionIntent, YearResult, and root simulation state."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, ValidationInfo, field_validator, model_serializer, model_validator

from .aspirations import Aspiration
from .career import CareerState
from .crime import CrimeRecord
from .education import EducationRecord
from .emotion import EmotionVector
from .finances import FinancesState
from .history import WorldHistory
from .health import HealthState
from .hobbies import Hobby
from .location import Location
from .news import NewsItem
from .pets import Pet
from .clocks import Clock
from .relationships import RelationshipGraph
from .reputation import ReputationVector
from .secrets import Hook, Secret
from .skill_progress import SkillProgress
from .substance import SubstanceHabit
from .traits import TraitVector
from .shared_ambition import SharedAmbition
from .relationship_journey import RelationshipJourney
from .npc_agency import NpcAgency


class Memory(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    year: int
    text: str
    valence: float = 0.0  # -1..1
    tags: list[str] = Field(default_factory=list)
    salience: float = 1.0
    embedding: Optional[list[float]] = None
    involved: list[str] = Field(default_factory=list)


class Character(BaseModel):
    """Both protagonist and NPCs. Full persistent sheet."""

    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    id: str
    name: str
    birth_year: int
    death_year: Optional[int] = None
    is_protagonist: bool = False
    traits: TraitVector = Field(default_factory=TraitVector)
    health: HealthState = Field(default_factory=HealthState)
    career: CareerState = Field(default_factory=CareerState)
    reputation: ReputationVector = Field(default_factory=ReputationVector)
    skills: dict[str, float] = Field(default_factory=dict)  # name -> level 0-10
    memories: list[Memory] = Field(default_factory=list)
    values_alignment: dict[str, float] = Field(default_factory=lambda: {"family": 0.5, "achievement": 0.5, "freedom": 0.5, "stability": 0.5})
    goals: list[str] = Field(default_factory=list)
    coping_traits: list[str] = Field(default_factory=list)
    # Append-only record of psychological coping traits the protagonist
    # has RECOVERED from (shed via sustained therapy + low stress). The
    # CopingCascadeAgent appends here the year a trait is shed; the
    # phoenix ribbon + recovery narrative read it. Distinct from
    # ``coping_traits`` (currently-carried) so the arc break→cost→recovery
    # is fully reconstructable from structured state.
    shed_coping_traits: list[str] = Field(default_factory=list)
    # Habituation ledger — what the protagonist actually DID, counted from
    # deeds (events), independent of declared intent. Keys are behavioral
    # axes (cruelty, kindness, violence, deceit, courage, diligence,
    # indulgence); values are lifetime counts. Distinct from ``karma`` (the
    # authored moral tally that decays): habituation is a permanent record
    # of pattern-of-behavior — LLtQ's "AFFECTED BY CRUELTY". HabituationAgent
    # owns it; ribbons + the tombstone epitaph read the dominant axis.
    habituation: dict[str, int] = Field(default_factory=dict)
    # Psyche ledger — the INNER parallel to habituation. Where habituation
    # records what you DID, psyche records what PULLED at you: each year the
    # InnerVoiceAgent tallies which inner voice (Ambition, Dread, the
    # Bottle, the bloodline, a ghost...) was loudest. Over a life it answers
    # "who ruled you from the inside." Keyed by voice id; the tombstone +
    # ribbons read the dominant register.
    psyche: dict[str, int] = Field(default_factory=dict)
    # Quality-Based Narrative qualities (Fallen London-style). Named numeric
    # variables that storylet events GATE on and GRANT — "street_cred",
    # "made", "reformed", etc. Distinct from aspirations (event-count
    # progress), habituation (deed counts), and secrets (kompromat): a
    # quality is a one-shot narrative token the storylet engine reads to
    # unlock branching multi-year arcs. EventCurator owns grants; the
    # has_quality / quality_count_min ribbon operators read them.
    qualities: dict[str, int] = Field(default_factory=dict)
    aspirations: list[Aspiration] = Field(default_factory=list)
    # Running moral-karma tally accumulated from authored player actions.
    # Positive = altruistic / honest / sacrificing; negative = harmful /
    # deceitful / exploitative. Decays slowly toward 0 each tick so a
    # saint can sin (and recover) and a sinner can genuinely repent.
    # Read by mortality.py for a hazard-ratio bias and by event_curator
    # for valence weighting.
    karma: float = Field(default=0.0, ge=-100.0, le=100.0)
    # Fog of Self — the PERCEPTION parallel to the truth ledgers. Where
    # habituation/psyche/karma record who the protagonist IS, self_image
    # records who they BELIEVE they are, on a few normalized [0,1] axes
    # (warmth, control, virtue). FogOfSelfAgent is the ONLY writer: each
    # year it floats self_image toward a self-flattering projection of the
    # truth, biased upward by psychological defendedness (low mental
    # stability + active coping + a guilty conscience). The gap between
    # self_image and truth IS the fog — surfaced via compute_self_fog and
    # read by the perception-channel consequences (therapy gate, biased
    # recall, muted inner voice). Empty until the agent first runs.
    self_image: dict[str, float] = Field(default_factory=dict)
    criminal_history: list[CrimeRecord] = Field(default_factory=list)
    education_record: EducationRecord = Field(default_factory=EducationRecord)
    fame_score: float = Field(default=0.0, ge=0.0, le=1.0)
    # Historical one-shot/cooldown state belongs to the life, not an agent.
    fame_milestone_seen: bool = False
    religion_choice_made: bool = False
    last_reckoning_year: int | None = None
    child_milestones_seen: dict[str, list[int]] = Field(default_factory=dict)
    finances: FinancesState = Field(default_factory=FinancesState)
    hobbies: list[Hobby] = Field(default_factory=list)
    location_id: str = "hometown"
    # Append-only history of every distinct location the protagonist has
    # lived at, in the order moves landed. The TravelAgent (organic
    # relocation) and the authored-move classifier both push onto this
    # list. Read by the_globetrotter / world_traveler ribbons so
    # "travel" gates on actual relocations, not on career titles.
    location_id_history: list[str] = Field(default_factory=list)
    pets: list[Pet] = Field(default_factory=list)
    religion_id: Optional[str] = None
    skills_ladder: dict[str, SkillProgress] = Field(default_factory=dict)
    substances: list[SubstanceHabit] = Field(default_factory=list)
    # Infamy / underground-cred axis, distinct from public fame_score.
    # Used by dark_crime / mafia / cult pattern modules.
    notoriety: float = Field(default=0.0, ge=-1.0, le=1.0)
    political_office: Optional[str] = None
    mafia_rank: Optional[str] = None
    cult_followers: int = Field(default=0, ge=0, le=10_000_000)
    mental_illnesses: list[str] = Field(default_factory=list)
    body_mods: list[str] = Field(default_factory=list)
    gender_identity: Optional[str] = None
    military_service: Optional[str] = None
    lifestyle_path: Optional[str] = None
    paranormal_marks: list[str] = Field(default_factory=list)
    # Idempotency latch for AchievementNotifierAgent. Each ribbon id is
    # appended exactly once, the year its predicate first passes; persisted
    # through save/load so a re-load doesn't re-emit the achievement Event.
    # The legacy postmortem screen reads ribbons independently of this set.
    earned_ribbons: list[str] = Field(default_factory=list)
    # 7-axis Plutchik emotion vector — fast-moving mood state distinct
    # from stress_load (load accumulator) and mental_stability (long-arc
    # cognitive coherence). Each axis ∈ [0,1]; decays exponentially per
    # year (EmotionAgent owns the update); read by dating/therapy/social/
    # crime agents to gate behaviors. Default = all zeros (neutral).
    emotions: "EmotionVector" = Field(default_factory=lambda: EmotionVector())


class Event(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    year: int
    category: Literal["health", "career", "social", "family", "world", "chaos", "decision"]
    title: str
    description: str
    impacts: dict[str, float] = Field(default_factory=dict)
    involved: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    ripple_horizon: int = 3
    # Provenance — answers "where did this event come from?" for audit /
    # debugging (e.g. autoplay sneaking convictions onto NPCs with no trail).
    # 'legacy'           — pre-provenance saves load with this default
    # 'authored'         — author_event tool emitted it
    # 'autoplay'         — background catch-up loop
    # 'agent:<name>'     — Director-registered agent
    # 'rule:<source>'    — core_rules_tick inline (curator, mortality)
    # 'cascade:<idx>'    — ripple/consequence spawned by a prior event
    origin: str = "legacy"
    # event_log index of the originating Event when this is a cascade.
    cause_id: Optional[int] = None
    # Actor is distinct from participants, subjects, victims and witnesses.
    # Legacy records without an explicit actor remain unknown.
    actor_id: Optional[str] = None


def tag_origin(event: Event, origin: str, cause_id: Optional[int] = None) -> Event:
    """Return a new Event with provenance fields set. Does not mutate input."""
    return event.model_copy(update={"origin": origin, "cause_id": cause_id})


class ActionIntent(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    category: str  # "career", "family", "risk", "health", "social", "move", "custom", ...
    description: str
    intensity: float = Field(default=1.0, ge=0.0, le=2.0)
    targets: list[str] = Field(default_factory=list)


class YearResult(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    year: int
    narrative: str = ""
    events: list[Event] = Field(default_factory=list)
    deltas: dict[str, Any] = Field(default_factory=dict)
    new_choices: list[dict[str, Any]] = Field(default_factory=list)
    ui_highlights: list[str] = Field(default_factory=list)
    death_occurred: bool = False


class InnerVoiceBeat(BaseModel):
    """An exact canonical template beat; not a recorded real-person action."""
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    year: int = Field(ge=1800, le=5000)
    voice_id: Literal["climber", "engine", "seeker", "worrier", "dread", "wildfire",
                      "gambler", "ember", "bottle", "open_hand", "light", "hermit",
                      "undertow", "root", "blood", "ghost"]
    line_index: int = Field(ge=0, le=5)


class InnerVoiceRotation(BaseModel):
    """Bounded annual receipt for the last six template beats.

    Silent years advance last_year but do not consume the displayed window.
    Read-only presentation never writes this state.
    """
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    # Descendant IDs include their parent's ID. Retain the full identity
    # through long bounded campaigns; 4096 fits the 1000-revision horizon.
    owner_id: str = Field(min_length=1, max_length=4096)
    last_year: int = Field(ge=1800, le=5000)
    recent: list[InnerVoiceBeat] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def ordered_unique(self):
        years=[beat.year for beat in self.recent]
        keys=[(beat.voice_id, beat.line_index) for beat in self.recent]
        if years!=sorted(set(years)) or any(y>self.last_year for y in years) or len(set(keys))!=len(keys):
            raise ValueError("Invalid annual inner-voice rotation evidence")
        return self


class ReadingHour(BaseModel):
    """Atomic attendance evidence. Absence of this feature keeps the legacy wire format."""
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    step_index: int = Field(ge=1, le=19998)
    actor_id: str = Field(min_length=1, max_length=128)
    year: int
    day: int = Field(ge=1, le=365)
    contact_id: str | None = Field(min_length=1, max_length=128)
    outcome: Literal["solo", "declined", "withdrew", "discussed"]

    @property
    def contact_minutes(self):
        return {"solo": 0, "declined": 0, "withdrew": 30, "discussed": 60}[self.outcome]

    @property
    def shared_minutes(self):
        return 30 if self.outcome == "discussed" else 0


class WorldState(BaseModel):
    """The single source of truth passed around (or snapshotted)."""

    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    seed: int
    current_year: int
    world_econ_mood: float = 0.0  # -1..1
    location: str = "hometown"
    protagonist_id: str
    characters: dict[str, Character] = Field(default_factory=dict)
    graph: RelationshipGraph = Field(default_factory=RelationshipGraph)
    event_log: list[Event] = Field(default_factory=list)
    active_ripples: list[dict[str, Any]] = Field(default_factory=list)
    macro_events: list[dict[str, Any]] = Field(default_factory=list)
    storyteller_bias: dict[str, Any] = Field(default_factory=dict)
    # Version 1 is historical replay; version 2 is the corrected simulation law.
    schema_version: Literal[1, 2] = 1
    # Local-only optimistic save token; never part of a JSON checkpoint.
    _historical_money_replay: bool = PrivateAttr(default=False)
    _historical_replay_advanced: bool = PrivateAttr(default=False)
    _local_authorization: str | None = PrivateAttr(default=None)
    _local_year_span: tuple[int, int] | None = PrivateAttr(default=None)
    _local_save_token: tuple[str, str] | None = PrivateAttr(default=None)
    locations: dict[str, Location] = Field(default_factory=dict)
    news_feed: list[NewsItem] = Field(default_factory=list)
    pandemic_state: Optional[dict[str, Any]] = None
    # Leverage layer (CK3-style kompromat). ``secrets`` are hidden facts
    # about characters (v1: the protagonist's uncaught crimes); ``hooks``
    # are leverage one character holds over another because they know a
    # secret. SecretsAgent owns the derive → discover → use → expire
    # lifecycle. Both are append-mostly; exposure latches on the Secret.
    secrets: list[Secret] = Field(default_factory=list)
    hooks: list[Hook] = Field(default_factory=list)
    # Visible ticking countdowns (Citizen Sleeper / Blades clocks). A pure
    # DREAD LAYER the player can SEE approaching — ClockAgent derives them
    # from world state and ticks them; they never own a consequence (biology
    # owns mortality, finances own bankruptcy), only make the deadline
    # legible. World-level so they never collide with character ledgers.
    active_clocks: list["Clock"] = Field(default_factory=list)
    # Background life progression. When enabled, the LaunchAgent ticks
    # lives forward every autoplay_tick_minutes and the MCP catch-up
    # middleware tops up any missed time on read. paused_at freezes the
    # world without losing accumulated catch-up budget on resume.
    autoplay_enabled: bool = False
    autoplay_tick_minutes: int = Field(default=15, ge=1, le=1440)
    last_autoplay_at: Optional[int] = None
    last_viewed_at: Optional[int] = None
    paused_at: Optional[int] = None
    # Pre-simulated world history — the named figures, civilizational
    # events, and three-generation ancestry that predate the protagonist.
    # Generated once at create_initial_world and carried for the life of
    # the world (and across continue_as_child — the lineage persists).
    # Optional so legacy saves without a prehistory load cleanly.
    world_history: Optional["WorldHistory"] = None

    shared_ambition: SharedAmbition | None = None
    relationship_journey: RelationshipJourney | None = None
    reading_hours_v1: list[ReadingHour] = Field(default_factory=list, max_length=64)
    closed_journeys: list[RelationshipJourney] = Field(default_factory=list, max_length=15)
    npc_agency: NpcAgency | None = None
    inner_voice_rotation: InnerVoiceRotation | None = None

    @model_serializer(mode="wrap")
    def _serialize(self, handler):
        out = handler(self)
        if self.shared_ambition is None:
            out.pop("shared_ambition", None)
        if not self.reading_hours_v1:
            out.pop("reading_hours_v1", None)
        if not self.closed_journeys:
            out.pop("closed_journeys",None)
        if self.relationship_journey is None:
            out.pop("relationship_journey", None)
        if self.npc_agency is None:
            out.pop("npc_agency", None)
        if self.inner_voice_rotation is None:
            out.pop("inner_voice_rotation", None)
        return out

    @model_validator(mode="after")
    def _check_voice_rotation(self, info: ValidationInfo):
        receipt=self.inner_voice_rotation
        if receipt is not None:
            owner=self.characters.get(receipt.owner_id)
            if (self.schema_version!=2 or owner is None or owner.id!=receipt.owner_id
                    or not owner.birth_year<=receipt.last_year<=self.current_year
                    # Assignment during a staged annual turn can temporarily
                    # equal current_year. Committed JSON never can.
                    or (info.mode=="json" and receipt.last_year>=self.current_year)
                    or (owner.death_year is not None and owner.death_year<receipt.last_year)
                    or any(beat.year<owner.birth_year for beat in receipt.recent)):
                raise ValueError("Invalid inner-voice receipt owner or year")
        return self

    @model_validator(mode="after")
    def _check_reading_wire(self, info: ValidationInfo):
        # Ordinary reads can deserialize a life without the full write pipeline.
        # The plan and step must not survive removal of the typed attendance.
        if info.mode == "json" and "reading_hours_v1" in self.model_fields_set and not self.reading_hours_v1:
            raise ValueError("Empty reading evidence must be omitted.")
        if info.mode == "json" and (self.reading_hours_v1 or any(
                e.origin == "rule:everyday_agency" and len(e.tags) == 5
                and ('"kind":"reading_hour_v1"' in e.tags[4] or e.tags[2].startswith("reading_hour_v1:"))
                for e in self.event_log[:20000])):
            from aetherweave.simulation import everyday_agency, living_moments
            everyday_agency.validate_committed_world(self)
            living_moments.validate_committed_world(self)
        return self

    @field_validator("schema_version", mode="before")
    @classmethod
    def _check_ruleset(cls, value):
        if type(value) is not int or value not in (1, 2):
            raise ValueError("Unsupported simulation ruleset version")
        return value

    def protagonist(self) -> Character:
        return self.characters[self.protagonist_id]