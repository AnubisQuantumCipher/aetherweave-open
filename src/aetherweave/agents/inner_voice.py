"""InnerVoiceAgent — the council in your head (the Disco-Elysium move).

This is AetherWeave's thesis made playable: a life sim that renders the
MIND, not the body. Your traits, your moods, your coping mechanisms, the
blood you came from, and the dead you carry are not stat bars — they are
VOICES, and every year they argue in the prose about what you should do.
The Climber urges the risky promotion; Dread counsels retreat; the Bottle
whispers; the outlaw in the blood tempts; a dead parent warns. The player
(a reasoning LLM) reads the chorus and can heed it or defy it.

Why this can only exist here:
  - It needs a hard SSOT: every voice is DERIVED from a structured field
    (TraitVector, EmotionVector, coping_traits, world_history lineage,
    the relationship graph). The voices can never lie about who you are,
    because they ARE who you are, read straight off the state. (The
    AI-Dungeon failure mode — a mind that hallucinates itself — is
    impossible here.)
  - It needs a reasoning model as the PLAYER: a human picks a menu option;
    an LLM can be genuinely *argued with* by its own mind and choose to
    obey or rebel. The internal monologue becomes the interface.

Mechanics:
  - ``summon_council(world)`` is a PURE function of state → the active
    voices right now, each with a register, a stance, an intensity, and a
    deterministically-chosen line. The weaver weaves the loudest into the
    year's prose; the ``inner_voices`` MCP tool returns the whole chorus
    so the player can consult its own mind before acting.
  - The agent tallies the loudest voice each year into ``Character.psyche``
    (the inner parallel to the deeds ledger ``habituation``) — over a life
    this answers "who ruled you from the inside." When two opposed voices
    are BOTH loud, it emits a low-key ``inner_reckoning`` event (the "at
    war with themselves" beat) for the memoir + the at_war_within ribbon.

Determinism: line choice is a stable hash of (seed, year, voice id) —
no RNG draw, fully reproducible. Everything else is a pure read of state.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState
from aetherweave.utils.rng import stable_hash16

# A voice only speaks when its underlying signal clears this intensity.
_SPEAK_FLOOR = 0.30
# Cap how many voices the council surfaces (the loudest few).
_COUNCIL_CAP = 5
# Two opposed voices both above this → an inner reckoning (conflict).
_CONFLICT_FLOOR = 0.55
# Min years between reckoning events so the memoir isn't flooded.
_RECKONING_COOLDOWN = 4

# Fog of Self — the voices that deliver bad news about the self (the
# alarms). A high-fog, self-deluded mind suppresses exactly these: the
# warning that "you are not okay / you are hurting / you are hiding". When
# summon_council is called with fog > 0 (a PERCEPTION surface), these voices
# are damped so the council the player hears skews flattering — "limited
# access to the psyche ledger". The TRUTH call (fog=0, the InnerVoiceAgent
# psyche tally) is untouched, so perception can never corrupt the ledger.
_WARNING_VOICES = frozenset({"worrier", "dread", "undertow", "hermit", "bottle"})
# How hard fog mutes a warning voice (at fog=1 a warning voice loses this
# fraction of its intensity).
_MUTE_STRENGTH = 0.85


@dataclass(frozen=True)
class InnerVoice:
    voice_id: str
    name: str            # display name ("The Climber")
    register: str        # driven / anxious / wild / warm / withdrawn / rooted / haunted
    stance: str          # urge / caution / temptation / lament / affirm / warn / drive
    intensity: float     # 0..1 — how loud
    line: str            # the interjection, this year


# Opposed stances — used to detect inner conflict (a loud urge vs a loud
# caution is a person at war with themselves).
_OPPOSED = {("urge", "caution"), ("caution", "urge"),
            ("temptation", "caution"), ("caution", "temptation"),
            ("drive", "withdraw"), ("affirm", "lament")}


def register_of(voice_id: str) -> str:
    return _VOICE_REGISTER.get(voice_id, "driven")


# voice_id → register
_VOICE_REGISTER: dict[str, str] = {
    "climber": "driven", "engine": "driven", "seeker": "driven",
    "worrier": "anxious", "dread": "anxious",
    "wildfire": "wild", "gambler": "wild", "ember": "wild", "bottle": "wild",
    "open_hand": "warm", "light": "warm",
    "hermit": "withdrawn", "undertow": "withdrawn",
    "root": "rooted",
    "blood": "haunted", "ghost": "haunted",
}

# voice_id → (name, stance, [line pool]). Lines are second-person-ish
# interior monologue — terse, evocative, never explaining the mechanics.
_VOICE_LINES: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "climber": ("The Climber", "urge", (
        "Take it. You were not built to wait your turn.",
        "More. There is always a higher rung, and you know it.",
        "Comfort is a slow death. Reach.",
        "Second place is just the first loser with better manners.",
        "They're not ahead of you. They only started running sooner.",
        "You can rest when you've arrived. You have not arrived.",
    )),
    "engine": ("The Engine", "drive", (
        "Work. The hours are the only thing that never betray you.",
        "Rest is for people with less to prove.",
        "Keep moving. If you stop, you'll have to feel it.",
        "Idle hands, idle mind, and then the thoughts come. Work.",
        "One more hour. The work doesn't care how you feel.",
        "You are what you finish. So finish.",
    )),
    "seeker": ("The Seeker", "urge", (
        "What's on the other side of that door? Go and see.",
        "You've never been here before. Good.",
        "Certainty is boring. Wander.",
        "There's a whole map past the edge of the one you know.",
        "Ask the question everyone's too polite to ask.",
        "The familiar road has nothing left to teach you.",
    )),
    "worrier": ("The Worrier", "caution", (
        "Have you thought about everything that could go wrong? Think again.",
        "Slow down. You're missing the thing that ruins it.",
        "It's never as safe as it looks.",
        "Pack the spare. You'll wish you had.",
        "Did you lock it? Check. Now check it again.",
        "Everyone's fine until the one time they aren't.",
    )),
    "dread": ("Dread", "caution", (
        "And when it falls apart? It always falls apart.",
        "Don't. You can already feel how this ends.",
        "Stay small. Small things don't get hit.",
        "They'll see what you are, and then they'll leave.",
        "The floor is thinner than it looks. Don't stand too hard.",
        "Something is coming. It's always coming.",
    )),
    "wildfire": ("The Wildfire", "temptation", (
        "Rules are for people who lack imagination. Burn one.",
        "Why not? Say yes and find out.",
        "Order is a cage someone else built for you.",
        "Plans are just guesses in a nicer suit. Improvise.",
        "Light the match. See what's actually flammable.",
        "You'll apologize later. Later is a different person's problem.",
    )),
    "gambler": ("The Gambler", "temptation", (
        "Push it all in. Safe never made anyone a legend.",
        "The odds are a suggestion. Defy them.",
        "What's a life without a real bet on it?",
        "Fold now and you'll always wonder. Call.",
        "The house only wins if you stop playing.",
        "Boring is the only way to truly lose.",
    )),
    "ember": ("The Ember", "urge", (
        "They had no right. Make them feel it.",
        "Stop swallowing it. Let it out.",
        "Someone has to answer for this.",
        "Smile at them and sharpen the knife. But sharpen it.",
        "They mistook your patience for weakness. Correct them.",
        "The heat in your chest is information. Listen to it.",
    )),
    "bottle": ("The Bottle", "temptation", (
        "One drink. You've earned the quiet.",
        "Just enough to take the edge off the day.",
        "It's the only thing that's never let you down. Come back.",
        "You're not running from anything. You're just thirsty.",
        "Tomorrow can carry tomorrow. Tonight is yours.",
        "Everyone's a little warmer after one. Join them.",
    )),
    "open_hand": ("The Open Hand", "affirm", (
        "Someone needs you today. Be there.",
        "Give it away. You always feel lighter after.",
        "Be kind. It costs you nothing you'll miss.",
        "The smallest mercy outlives you. Spend it.",
        "They didn't ask, but they're drowning. Reach anyway.",
        "Soften. The hard version of you was never the real one.",
    )),
    "light": ("The Light", "affirm", (
        "This — right now — is good. Let yourself have it.",
        "You made it here. Stand in it a moment.",
        "Not every day has to be a battle. Smile.",
        "Look — the light's doing that thing on the wall again.",
        "You're allowed to be happy without earning it first.",
        "Breathe. This one's a good one. Keep it.",
    )),
    "hermit": ("The Hermit", "withdraw", (
        "You don't owe anyone the room. Close the door.",
        "Quieter alone. Always quieter alone.",
        "Let them go. People are exhausting and you are tired.",
        "The crowd wants a version of you that costs too much.",
        "Solitude isn't loneliness. It's just honest.",
        "Pull the world's plug for a night. It'll still be there.",
    )),
    "undertow": ("The Undertow", "lament", (
        "What was the point of any of it.",
        "You're so tired, under everything, all the time.",
        "It used to feel like more than this.",
        "You go through the motions and the motions go through you.",
        "Some mornings the getting-up is the whole day's work.",
        "You keep waiting to feel like yourself again.",
    )),
    "root": ("The Root", "caution", (
        "Home. Don't drift so far you can't find your way back.",
        "The old ways held for a reason. Hold them.",
        "Family first. The rest is weather.",
        "Remember whose table you learned to eat at.",
        "Roots don't move. That's the entire point of them.",
        "Keep the old word you gave. A name is only as good as that.",
    )),
    "blood": ("The Blood", "temptation", (
        "You come from people who took what they wanted. So take it.",
        "The name in your veins was never gentle. Why are you?",
        "Your blood remembers things you were never told.",
        "Soft is a thing your line could never afford.",
        "They survived worse than this without flinching. So will you.",
        "There's an old hunger in you. Stop pretending it isn't yours.",
    )),
    "ghost": ("A Familiar Voice", "warn", (
        "You know what they would have said about this.",
        "They're still with you, in the back of every choice.",
        "Would they be proud of who you're becoming? Sit with that.",
        "You still set a place for them, somewhere inside.",
        "They'd have had words for this. You can almost hear them.",
        "Don't become someone they wouldn't recognize.",
    )),
}


def _pick_line(world: WorldState, year: int, voice_id: str) -> str:
    pool = _VOICE_LINES[voice_id][2]
    idx = stable_hash16(f"{world.seed}:{year}:{voice_id}") % len(pool)
    return pool[idx]


def rotate_line(
    world: WorldState, year: int, voice_id: str, avoid: set[str]
) -> str:
    """Pick this year's line for a voice, but rotate past any line whose
    lowercased text is in ``avoid`` (the perception channel's recent-lines
    window). Deterministic: starts from the same hash index as _pick_line
    and walks the pool in order, so a given playthrough is reproducible.
    Falls back to the hash-default line if the whole pool was recently used.
    """
    pool = _VOICE_LINES[voice_id][2]
    base = stable_hash16(f"{world.seed}:{year}:{voice_id}") % len(pool)
    for offset in range(len(pool)):
        candidate = pool[(base + offset) % len(pool)]
        if candidate.lower() not in avoid:
            return candidate
    return pool[base]


VOICE_PROSE_FLOOR = 0.5


def record_annual_voice(world: WorldState, year: int) -> None:
    """Commit the annual perception receipt once, inside the staged year.

    A rendered beat uses the final perceived council, not the truth tally.
    Exclude the last five selected beats (not five calendar years), then
    retain the current receipt plus those five. Silence does not age the
    window. Optional LLM prose cannot modify this deterministic template.
    """
    if world.schema_version != 2:
        return
    from aetherweave.agents.fog_of_self import compute_self_fog
    from aetherweave.models.state import InnerVoiceBeat, InnerVoiceRotation

    previous=world.inner_voice_rotation
    recent=[]
    if previous is not None and previous.owner_id==world.protagonist_id:
        if previous.last_year>=year:
            raise ValueError("Inner-voice annual receipt is not strictly advancing")
        recent=list(previous.recent[-5:])
    council=summon_council(world,year,fog=compute_self_fog(world.protagonist()))
    if council and council[0].intensity>=VOICE_PROSE_FLOOR:
        top=council[0]
        avoid={_VOICE_LINES[beat.voice_id][2][beat.line_index].lower() for beat in recent}
        line=rotate_line(world,year,top.voice_id,avoid)
        recent.append(InnerVoiceBeat(year=year,voice_id=top.voice_id,
                                    line_index=_VOICE_LINES[top.voice_id][2].index(line)))
    elif previous is not None and previous.owner_id==world.protagonist_id:
        # Preserve all six available historical receipts on a silent year;
        # next voiced year still excludes the last five.
        recent=list(previous.recent)
    world.inner_voice_rotation=InnerVoiceRotation(
        owner_id=world.protagonist_id,last_year=year,recent=recent)


def annual_voice_sentence(world: WorldState, year: int) -> tuple[bool, str | None]:
    """Read the committed template beat, including a silent year.

    The current year increments immediately after the annual turn. A replay
    using that incremented year still reads the just-completed receipt. An
    older beat that was evicted cannot be reconstructed from current traits.
    """
    receipt=world.inner_voice_rotation
    if receipt is None or receipt.owner_id!=world.protagonist_id:
        return False,None
    actual=receipt.last_year if (year==world.current_year and year==receipt.last_year+1) else year
    if actual>receipt.last_year:
        return False,None
    beat=next((x for x in receipt.recent if x.year==actual),None)
    if beat is None:
        return True,None
    name,_,pool=_VOICE_LINES[beat.voice_id]
    return True,f"“{pool[beat.line_index]}” — {name}, from somewhere underneath."


def _voice(world: WorldState, year: int, voice_id: str, intensity: float) -> InnerVoice:
    name, stance, _pool = _VOICE_LINES[voice_id]
    return InnerVoice(
        voice_id=voice_id,
        name=name,
        register=register_of(voice_id),
        stance=stance,
        intensity=max(0.0, min(1.0, intensity)),
        line=_pick_line(world, year, voice_id),
    )


def _trait_intensity(value: float, *, floor: float = 0.5) -> float:
    """A trait voice's loudness: how far past the floor it is, mapped to
    [0, 1] across the remaining band up to the +/-2 extreme."""
    mag = abs(value)
    if mag < floor:
        return 0.0
    return min(1.0, (mag - floor) / (2.0 - floor))


def summon_council(
    world: WorldState, year: int | None = None, fog: float = 0.0
) -> list[InnerVoice]:
    """Pure derivation: the voices arguing in the protagonist's head right
    now, loudest first, capped. Deterministic function of world state.

    ``fog`` (0..1) is the Fog of Self distortion. At fog=0 the council is the
    TRUTH (what the InnerVoiceAgent tallies into the psyche ledger). At
    fog>0 — every PERCEPTION surface (the narrative beat, the inner_voices
    tool) — the warning voices are damped, so a self-deluded protagonist
    literally cannot hear the alarms. fog never changes which voices EXIST,
    only how loud the player hears them, so it can't corrupt the ledger.
    """
    prot = world.protagonist()
    yr = year if year is not None else world.current_year
    t = prot.traits
    e = prot.emotions
    candidates: list[InnerVoice] = []

    def add(voice_id: str, intensity: float) -> None:
        if intensity >= _SPEAK_FLOOR:
            candidates.append(_voice(world, yr, voice_id, intensity))

    # ---- trait voices ----
    add("climber", _trait_intensity(t.ambition) if t.ambition > 0 else 0.0)
    add("seeker", _trait_intensity(max(t.curiosity, t.openness)) if max(t.curiosity, t.openness) > 0 else 0.0)
    add("worrier", _trait_intensity(t.neuroticism) if t.neuroticism > 0 else 0.0)
    add("wildfire", _trait_intensity(t.conscientiousness, floor=0.5) if t.conscientiousness < 0 else 0.0)
    add("gambler", _trait_intensity(t.risk_tolerance) if t.risk_tolerance > 0 else 0.0)
    add("open_hand", _trait_intensity(t.agreeableness) if t.agreeableness > 0 else 0.0)
    add("root", _trait_intensity(t.traditionalism) if t.traditionalism > 0 else 0.0)

    # ---- emotion voices (axis value is already 0..1) ----
    add("dread", e.fear)
    add("ember", e.anger)
    add("undertow", e.sadness)
    add("light", e.joy)

    # ---- coping voices (presence = loud) ----
    coping = set(prot.coping_traits)
    if "drunkard" in coping:
        add("bottle", 0.65)
    if "isolated" in coping:
        add("hermit", 0.6)
    if "workaholic" in coping:
        add("engine", 0.6)

    # ---- bloodline voice (old blood) ----
    h = world.world_history
    if h is not None and h.lineage_notability > 0.0:
        notable = next((a for a in h.ancestry if a.notable), None)
        if notable is not None:
            add("blood", min(1.0, 0.45 + 0.5 * h.lineage_notability))

    # ---- ghost voice (a salient dead loved one) ----
    if _has_salient_dead_loved_one(world):
        add("ghost", 0.55)

    # Fog of Self: damp the warning voices for the perception channel. This
    # re-orders the council (alarms sink, flattering voices rise) but never
    # removes a voice — the ledger-bearing fog=0 call is untouched.
    if fog > 0.0:
        damp = 1.0 - fog * _MUTE_STRENGTH
        candidates = [
            replace(v, intensity=v.intensity * damp)
            if v.voice_id in _WARNING_VOICES
            else v
            for v in candidates
        ]

    candidates.sort(key=lambda v: (-v.intensity, v.voice_id))
    return candidates[:_COUNCIL_CAP]


def _has_salient_dead_loved_one(world: WorldState) -> bool:
    pid = world.protagonist_id
    for (a, b), rel in world.graph.edges.items():
        if a != pid:
            continue
        if rel.salience < 1.5 or rel.affection < 30.0:
            continue
        other = world.characters.get(b)
        if other is not None and other.death_year is not None:
            return True
    return False


def dominant_psyche_voice(psyche: dict[str, int]) -> tuple[str, int]:
    """The voice that was loudest across the most years. Ties broken by
    voice id for determinism. ('none', 0) when the psyche is empty."""
    best_id, best = "none", 0
    for vid in sorted(psyche):
        c = psyche[vid]
        if c > best:
            best_id, best = vid, c
    return best_id, best


def dominant_psyche_register(psyche: dict[str, int]) -> str:
    vid, count = dominant_psyche_voice(psyche)
    return register_of(vid) if count > 0 else "none"


def _conflict(council: list[InnerVoice]) -> tuple[InnerVoice, InnerVoice] | None:
    """Find the loudest pair of OPPOSED voices both above the conflict
    floor — a person pulled hard in two directions at once."""
    loud = [v for v in council if v.intensity >= _CONFLICT_FLOOR]
    for i, a in enumerate(loud):
        for b in loud[i + 1:]:
            if (a.stance, b.stance) in _OPPOSED:
                return a, b
    return None


class InnerVoiceAgent(AgentBase):
    """Tallies the loudest inner voice each year + emits inner-conflict
    reckonings. The council itself is read on demand (weaver + MCP)."""

    name = "inner_voice"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng_factory("npc")  # reserve a deterministic stream (pure agent)
        prot = world.protagonist()
        council = summon_council(world, year)
        if not council:
            return []

        # Tally the loudest voice into the psyche ledger.
        loudest = council[0]
        ledger = dict(prot.psyche)
        ledger[loudest.voice_id] = ledger.get(loudest.voice_id, 0) + 1
        prot.psyche = ledger

        # Inner reckoning when two opposed voices are both loud.
        events: list[Event] = []
        conflict = _conflict(council)
        if conflict is not None and (
            prot.last_reckoning_year is None
            or year - prot.last_reckoning_year >= _RECKONING_COOLDOWN
        ):
            a, b = conflict
            prot.last_reckoning_year = year
            events.append(Event(
                year=year,
                category="decision",
                title="A reckoning with themselves",
                description=(
                    f"{a.name} and {b.name} pulled {prot.name} in two "
                    f"directions, and for a while neither won."
                ),
                tags=["inner_reckoning", "psyche", a.register, b.register],
                ripple_horizon=1,
                impacts={"stress_load": 0.05},
                origin="agent:inner_voice",
            ))
        return events


__all__ = [
    "InnerVoiceAgent",
    "InnerVoice",
    "summon_council",
    "dominant_psyche_voice",
    "dominant_psyche_register",
    "register_of",
]
