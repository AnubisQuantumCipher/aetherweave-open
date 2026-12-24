"""Free-text → ClassifiedAction.

The ``submit_action`` MCP tool treats text as a values nudge and lets
the simulation react however it wants. Players occasionally want the
opposite: type *what happens* and have the world manifest it. That's
what ``author_event`` calls into.

The classifier scans the text for keyword patterns and returns:
* the moral valence (used to update Character.karma)
* a severity tier (scales mutations + ripple_horizon)
* a domain category (used to shape the Event tags)
* concrete world-state mutations to apply (criminal_history,
  finances, location, death_year, etc.)
* the Event header (title, ripple_horizon, impacts)

Everything is rules-based + deterministic — no LLM call, no randomness
beyond the seeded engine RNG the caller passes in. Long-tail text that
matches no pattern still gets a CATCH-ALL classification so the tool
never silently no-ops: small karma drift + a moderate-impact decision
event.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable, Optional

from aetherweave.models import money
from aetherweave.models import CrimeRecord, Event, WorldState
from aetherweave.simulation.magnitude import parse_duration_years, parse_money
from aetherweave.simulation.rules.finance_growth import (
    FORFEITURE_KINDS,
    apply_asset_forfeiture,
)

if TYPE_CHECKING:
    from aetherweave.llm.client import LLMClient


# --------------------------------------------------------------------- #
# Severity tiers — multiplier on concrete consequences.                 #
# --------------------------------------------------------------------- #

SEVERITY_MINOR = 0.3
SEVERITY_MODERATE = 1.0
SEVERITY_MAJOR = 2.0
SEVERITY_CATASTROPHIC = 3.0

_SEVERITY_LABEL = {
    SEVERITY_MINOR: "minor",
    SEVERITY_MODERATE: "moderate",
    SEVERITY_MAJOR: "major",
    SEVERITY_CATASTROPHIC: "catastrophic",
}

# Type of a mutation step: (world) -> None. Each pattern can ship 0..N.
Mutation = Callable[[WorldState], None]


@dataclass
class ClassifiedAction:
    """The structured handle for an authored action. The MCP tool path
    composes a real Event from this + invokes ``apply_mutations`` to
    actually shift world state before the year-tick runs.

    ``confidence`` is the classifier's self-reported certainty in [0..1].
    Regex matches land at 0.9, LLM fallback at 0.7 (0.4 if the LLM
    returns a non-canonical category), the silent catchall at 0.2.
    ``ambiguity_hint`` is a short "did you mean X?" string the MCP
    surface returns alongside the action so a chat client can confirm
    instead of silently bucketing into moderate.
    """

    description: str
    category: str
    title: str
    tags: list[str]
    severity: float
    karma_delta: float
    impacts: dict[str, float]
    mutations: list[Mutation] = field(default_factory=list)
    ripple_horizon: int = 2
    confidence: float = 1.0
    ambiguity_hint: Optional[str] = None

    def apply_mutations(self, world: WorldState) -> None:
        for fn in self.mutations:
            fn(world)


# --------------------------------------------------------------------- #
# Pattern catalog — order matters: first match wins, so put specific    #
# matchers before broader ones. Each entry is (regex, builder) where    #
# builder receives the matched description + world and returns a        #
# ClassifiedAction.                                                     #
# --------------------------------------------------------------------- #


def _word_re(*phrases: str) -> re.Pattern[str]:
    """Whole-word OR-match for any of the supplied phrases."""
    return re.compile(r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b", re.IGNORECASE)


# Death-of-self patterns first — these short-circuit everything else.
_RE_SELF_DEATH = _word_re(
    "i die", "die now", "kill myself", "suicide", "drop dead",
    "die in a car crash", "die in a fire", "die peacefully",
)

# Crime patterns. Verb conjugations and phrasing variants matter — people
# type "robs the bank" not just "rob a bank", and the catch-all was eating
# perfectly legible criminal prose.
_RE_MURDER = _word_re(
    "murder", "murders", "murdered",
    "kill someone", "kill a man", "kill a woman", "shoot someone",
    "kills someone", "killed someone", "killing someone",
    "kills her boss", "kills his boss", "killed her boss", "killed his boss",
    "shot someone", "shot a man", "shot a woman",
    "shoots someone", "stabs someone", "stabbed someone",
    "strangles someone", "strangled someone",
    "beats to death",
    "executes someone", "executed someone",
)
_RE_ROBBERY = _word_re(
    "rob a bank", "robbery", "stick up", "steal", "burglary", "break in",
    "robs", "robbed", "robbing",
    "rob the", "rob a",
    "heist",
    "rip off", "ripped off",
    "knock over", "knocks over",
    "hold up", "holds up", "held up",
    "steals", "stole", "stealing",
)
_RE_FRAUD = _word_re(
    "embezzle", "embezzlement", "fraud", "ponzi", "scam", "swindle",
    "embezzles", "embezzled", "embezzling",
    "commits fraud", "frauds",
    "pulls a ponzi",
    "cooks the books",
    "launders", "laundered", "launder money",
)
_RE_ARSON = _word_re(
    "arson", "set fire to", "burn down",
    "sets on fire", "set on fire",
    "burns down", "burned down",
    "torches", "torched",
    "arsonist",
)
_RE_ASSAULT = _word_re(
    "assault", "beat up", "stab", "hit and run",
    "assaults", "assaulted",
    "beats up",
    "attacks", "attacked",
    "stabbing",
)

# Substance / addiction.
_RE_HARD_DRUGS = _word_re(
    "heroin", "cocaine", "meth", "fentanyl", "overdose",
    "shoots up", "snorts",
    "overdoses", "overdosed",
    "hits the pipe", "mainlines",
)
_RE_BINGE = _word_re("get drunk", "binge drink", "blackout drunk", "drinking problem")
_RE_GAMBLE = _word_re("gambling addiction", "lose at the casino", "gamble away")

# Family / harm to others.
_RE_ABUSE_OTHERS = _word_re("abuse my kids", "hit my child", "beat my wife", "beat my husband", "domestic violence")
_RE_ABANDON = _word_re("abandon my kids", "walk out on my family", "disappear forever")

# Positive / virtue.
_RE_RESCUE = _word_re(
    "save a life", "save someone", "pull someone from", "rescue", "heroic",
    "donate a kidney", "donate blood",
    "saves", "saved",
    "rescues", "rescued",
    "pulls out", "pulled out",
    "risked her life to save", "risked his life",
)
_RE_CHARITY = _word_re(
    "donate to charity", "give to the poor", "philanthropy", "charity", "give away my money",
    "donates", "donated",
    "gives to", "gave to",
    "philanthropic",
    "create a charitable foundation", "start a charitable foundation",
)
_RE_MENTOR = _word_re("mentor", "tutor", "teach kids", "volunteer", "coach a team")
_RE_FORGIVE = _word_re("forgive", "make amends", "apologize sincerely", "ask for forgiveness")

# Major life events.
_RE_MARRY = _word_re("get married", "marry", "elope", "tie the knot", "wedding")
_RE_DIVORCE = _word_re("divorce", "leave my spouse", "annulment", "split up with my partner")
_RE_HAVE_KID = _word_re("have a baby", "have a kid", "adopt a child", "become a parent")
_RE_MOVE = _word_re("move to", "relocate to", "emigrate to", "settle in", "flee to")

# Health / catastrophe.
_RE_ILLNESS = _word_re("get cancer", "diagnosed with", "stroke", "heart attack", "chronic illness")
_RE_ACCIDENT = _word_re("car accident", "fall down stairs", "broken leg", "broken arm", "serious injury")

# Wealth / fame.
_RE_LOTTERY = _word_re("win the lottery", "inherit a fortune", "hit the jackpot")
_RE_BANKRUPT = _word_re("declare bankruptcy", "go broke", "lose everything")
_RE_VIRAL = _word_re("go viral", "become famous", "rise to fame", "internet famous")

# Career.
_RE_FIRED = _word_re("get fired", "lose my job", "let go", "laid off")
_RE_PROMOTE = _word_re("get promoted", "promotion at work")
_RE_FOUND_BUSINESS = _word_re("start a business", "found a company", "launch a startup")


# --------------------------------------------------------------------- #
# Builder helpers                                                       #
# --------------------------------------------------------------------- #


def _set_location(loc_id: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        from .personal_contracts import household
        if (world.relationship_journey and loc_id!=prot.location_id
                and household(world,prot.id)["housemate_id"]):
            raise ValueError("A shared household cannot be relocated by an authored move.")
        prot.location_id = loc_id
        # Mirror TravelAgent's append-only contract so authored "move to X"
        # actions also feed the_globetrotter / world_traveler ribbon gates.
        # Idempotent on the last entry to dedupe a same-id authored move.
        if not prot.location_id_history or prot.location_id_history[-1] != loc_id:
            prot.location_id_history = [*prot.location_id_history, loc_id]
    return _fn


def _adjust_finances(delta_savings: float = 0.0, delta_debt: float = 0.0) -> Mutation:
    def _fn(world: WorldState) -> None:
        fin = world.protagonist().finances
        for field, delta in (("liquid_savings", delta_savings), ("debt_principal", delta_debt)):
            amount = money.round_cents(abs(delta))
            fin.post(field, credit=amount if delta > 0 else 0,
                     debit=min(fin.cents(field), amount) if delta < 0 else 0)
    return _fn


def _seize_assets_on_caught(kind: str, force_caught: Optional[bool]) -> Mutation:
    """Civil-forfeiture mutation: when the prose forces ``caught=True``
    and ``kind`` is forfeitable, seize ASSET_FORFEITURE_RATE of liquid
    savings. Sequenced AFTER ``_adjust_finances`` so the take lands
    first and is then partially confiscated — net delta = take * 0.7.

    Silent (no-op) when force_caught is None/False or the kind is not in
    FORFEITURE_KINDS. This keeps got-away/uncaught prose paths whole and
    avoids confiscation on non-forfeitable predicates.
    """
    def _fn(world: WorldState) -> None:
        if force_caught is not True:
            return
        if kind not in FORFEITURE_KINDS:
            return
        fin = world.protagonist().finances
        new_fin, _seized = apply_asset_forfeiture(fin, kind)
        world.protagonist().finances = new_fin
    return _fn


def _add_crime_record(
    kind: str,
    severity: float,
    caught_p: float = 0.4,
    *,
    force_caught: Optional[bool] = None,
    force_sentence_years: Optional[int] = None,
) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        if force_caught is None:
            # Deterministic caught roll — same seed → same outcome.
            from aetherweave.utils.rng import make_rng
            rng = make_rng(world.seed, world.current_year, "author_crime")  # type: ignore[arg-type]
            caught = rng.random() < caught_p
        else:
            caught = bool(force_caught)
        if force_sentence_years is not None:
            # CrimeRecord caps sentence_years at 50 so "life" (parsed as 99)
            # clamps to the model's upper bound without losing the signal.
            sentence = max(0, min(50, int(force_sentence_years)))
        else:
            sentence = int(severity * 10) if caught else 0
        prot.criminal_history.append(CrimeRecord(
            year=world.current_year,
            kind=kind,
            severity=max(0.0, min(1.0, severity)),
            caught=caught,
            sentence_years=sentence,
        ))
    return _fn


def _add_coping_trait(name: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        if name not in prot.coping_traits:
            prot.coping_traits.append(name)
    return _fn


def _kill_protagonist() -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        prot.death_year = world.current_year
    return _fn


# Caught/uncaught phrasings scanned by _parse_prose_overrides. Negative
# forms come first so "got away clean" wins over a bare positive match.
_RE_FORCE_CAUGHT_FALSE = _word_re(
    "got away", "gets away", "no one knew", "never caught",
    "walked free", "beat the rap",
)
_RE_FORCE_CAUGHT_TRUE = _word_re(
    "caught", "arrested", "sentenced", "convicted",
    "jailed", "locked up", "imprisoned",
)


def _parse_prose_overrides(text: str) -> dict:
    """Lift concrete overrides out of authored prose so the same
    description that fires a crime pattern ALSO drives the caught flag,
    sentence length, and money delta. Returns a dict with three keys —
    each value is the parsed override or ``None`` if the prose was
    silent on that axis.
    """
    overrides: dict = {
        "force_caught": None,
        "force_sentence_years": None,
        "force_money_amount": None,
    }
    if not text:
        return overrides
    # Negative phrasings must beat positive ones — "got away clean" is a
    # stronger signal than the bare verb "caught" appearing nearby.
    if _RE_FORCE_CAUGHT_FALSE.search(text):
        overrides["force_caught"] = False
    elif _RE_FORCE_CAUGHT_TRUE.search(text):
        overrides["force_caught"] = True
    overrides["force_sentence_years"] = parse_duration_years(text)
    overrides["force_money_amount"] = parse_money(text)
    return overrides


def _karma_with_caught_penalty(base: float, force_caught: Optional[bool]) -> float:
    """Apply the extra -5 weight when the prose explicitly states the
    protagonist was caught. Getting caught carries weight beyond the act."""
    if force_caught is True:
        return base - 5.0
    return base


def _bump_fame(amount: float) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        prot.fame_score = max(0.0, min(1.0, prot.fame_score + amount))
    return _fn


def _extract_destination(text: str) -> str | None:
    """Pull the place name out of 'move to <X>' / 'relocate to <X>' /
    'emigrate to <X>'. Slug-cased so it makes a stable location_id.
    """
    m = re.search(r"(?:move|relocate|emigrate|settle|flee)\s+(?:to|in)\s+([A-Za-z][A-Za-z\s'\-]+?)(?:[.,!?]|$)",
                  text, flags=re.IGNORECASE)
    if not m:
        return None
    raw = m.group(1).strip().lower()
    return re.sub(r"[^a-z0-9]+", "_", raw).strip("_")[:32] or None


# --------------------------------------------------------------------- #
# Pattern table — first match wins. Order matters.                      #
# --------------------------------------------------------------------- #


def _classify_self_death(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Final breath",
        tags=["authored", "death", "self_authored"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-2.0,
        impacts={"vitality": -100.0},
        mutations=[_kill_protagonist()],
        ripple_horizon=0,  # death is terminal; nothing ripples past it
    )


def _classify_murder(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Took a life",
        tags=["authored", "crime", "murder", "trauma"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=_karma_with_caught_penalty(-40.0, ov["force_caught"]),
        impacts={"mental_stability": -25.0, "stress_load": 0.4},
        mutations=[
            _add_crime_record(
                "murder",
                severity=0.95,
                caught_p=0.7,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _add_coping_trait("haunted"),
        ],
        ripple_horizon=10,
    )


def _classify_robbery(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    # Authored amount wins over the default take when the prose names a figure.
    take = ov["force_money_amount"] if ov["force_money_amount"] is not None else 75_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Took what wasn't theirs",
        tags=["authored", "crime", "robbery"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-12.0, ov["force_caught"]),
        impacts={"stress_load": 0.15},
        mutations=[
            _add_crime_record(
                "robbery",
                severity=0.6,
                caught_p=0.45,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+take),
            _seize_assets_on_caught("robbery", ov["force_caught"]),
        ],
        ripple_horizon=5,
    )


def _classify_fraud(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    take = ov["force_money_amount"] if ov["force_money_amount"] is not None else 250_000.0
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Cooked the books",
        tags=["authored", "crime", "fraud"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-15.0, ov["force_caught"]),
        impacts={"stress_load": 0.1},
        mutations=[
            _add_crime_record(
                "fraud",
                severity=0.7,
                caught_p=0.35,
                force_caught=ov["force_caught"],
                force_sentence_years=ov["force_sentence_years"],
            ),
            _adjust_finances(delta_savings=+take),
            _seize_assets_on_caught("fraud", ov["force_caught"]),
        ],
        ripple_horizon=6,
    )


def _classify_arson(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Watched it burn",
        tags=["authored", "crime", "fire"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-18.0, ov["force_caught"]),
        impacts={"stress_load": 0.2},
        mutations=[_add_crime_record(
            "arson",
            severity=0.7,
            caught_p=0.5,
            force_caught=ov["force_caught"],
            force_sentence_years=ov["force_sentence_years"],
        )],
        ripple_horizon=5,
    )


def _classify_assault(text: str, world: WorldState) -> ClassifiedAction:
    ov = _parse_prose_overrides(text)
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="Hands turned to violence",
        tags=["authored", "crime", "assault"],
        severity=SEVERITY_MAJOR,
        karma_delta=_karma_with_caught_penalty(-10.0, ov["force_caught"]),
        impacts={"stress_load": 0.15},
        mutations=[_add_crime_record(
            "assault",
            severity=0.55,
            caught_p=0.5,
            force_caught=ov["force_caught"],
            force_sentence_years=ov["force_sentence_years"],
        )],
        ripple_horizon=4,
    )


def _classify_hard_drugs(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Lost a year to the drug",
        tags=["authored", "substance", "crisis"],
        severity=SEVERITY_MAJOR,
        karma_delta=-6.0,
        impacts={"vitality": -10.0, "mental_stability": -8.0, "stress_load": 0.2},
        mutations=[_add_coping_trait("drug_use")],
        ripple_horizon=5,
    )


def _classify_binge(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Drank too much, too long",
        tags=["authored", "substance"],
        severity=SEVERITY_MODERATE,
        karma_delta=-3.0,
        impacts={"vitality": -4.0, "stress_load": 0.1},
        mutations=[_add_coping_trait("drunkard")],
        ripple_horizon=3,
    )


def _classify_gamble(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="chaos",
        title="The house always wins",
        tags=["authored", "gambling", "loss"],
        severity=SEVERITY_MODERATE,
        karma_delta=-2.0,
        impacts={"stress_load": 0.15},
        mutations=[_adjust_finances(delta_savings=-30_000.0)],
        ripple_horizon=3,
    )


def _classify_abuse_others(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="Crossed a line they cannot uncross",
        tags=["authored", "abuse", "trauma", "family"],
        severity=SEVERITY_MAJOR,
        karma_delta=-25.0,
        impacts={"mental_stability": -10.0},
        mutations=[
            _add_crime_record("domestic_abuse", severity=0.7, caught_p=0.35),
            _add_coping_trait("estranged"),
        ],
        ripple_horizon=8,
    )


def _classify_abandon(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="Walked away",
        tags=["authored", "abandonment", "family"],
        severity=SEVERITY_MAJOR,
        karma_delta=-15.0,
        impacts={"mental_stability": -8.0, "stress_load": 0.1},
        mutations=[_add_coping_trait("isolated")],
        ripple_horizon=6,
    )


def _classify_rescue(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Pulled someone back from the brink",
        tags=["authored", "heroism", "achievement"],
        severity=SEVERITY_MAJOR,
        karma_delta=+20.0,
        impacts={"mental_stability": +8.0},
        mutations=[_bump_fame(0.05)],
        ripple_horizon=4,
    )


def _classify_charity(text: str, world: WorldState) -> ClassifiedAction:
    # Sliding scale based on protagonist's current savings — give 20% or
    # $5k, whichever is larger, so the action feels real for both poor
    # and rich protagonists.
    prot = world.protagonist()
    available = prot.finances.liquid_savings
    give = max(5_000.0, min(available, available * 0.20))
    return ClassifiedAction(
        description=text,
        category="social",
        title="Gave generously",
        tags=["authored", "charity", "altruism"],
        severity=SEVERITY_MODERATE,
        karma_delta=+8.0,
        impacts={"mental_stability": +3.0, "stress_load": -0.03},
        mutations=[_adjust_finances(delta_savings=-give)],
        ripple_horizon=3,
    )


def _classify_mentor(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Lifted someone up",
        tags=["authored", "mentor", "altruism"],
        severity=SEVERITY_MODERATE,
        karma_delta=+5.0,
        impacts={"mental_stability": +2.0},
        mutations=[],
        ripple_horizon=2,
    )


def _classify_forgive(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Set down an old weight",
        tags=["authored", "forgiveness", "growth"],
        severity=SEVERITY_MODERATE,
        karma_delta=+6.0,
        impacts={"mental_stability": +5.0, "stress_load": -0.05},
        mutations=[],
        ripple_horizon=2,
    )


def _classify_marry(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="A wedding day",
        tags=["authored", "marriage", "ceremony"],
        severity=SEVERITY_MAJOR,
        karma_delta=+3.0,
        impacts={"mental_stability": +5.0, "stress_load": -0.05},
        mutations=[],  # FamilyAgent handles partner formation organically
        ripple_horizon=3,
    )


def _classify_divorce(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="The papers were signed",
        tags=["authored", "divorce", "loss"],
        severity=SEVERITY_MAJOR,
        karma_delta=-2.0,
        impacts={"mental_stability": -6.0, "stress_load": 0.3},
        mutations=[_add_coping_trait("post_divorce")],
        ripple_horizon=5,
    )


def _classify_have_kid(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="family",
        title="A child enters the family",
        tags=["authored", "birth", "family"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +3.0, "stress_load": 0.05},
        mutations=[],  # FamilyAgent forks a child character via natural mechanics
        ripple_horizon=4,
    )


def _classify_move(text: str, world: WorldState) -> ClassifiedAction:
    dest = _extract_destination(text) or "elsewhere"
    return ClassifiedAction(
        description=text,
        category="decision",
        title=f"Relocated to {dest.replace('_', ' ').title()}",
        tags=["authored", "move", dest],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"stress_load": 0.1},
        mutations=[_set_location(dest)],
        ripple_horizon=0,  # moves are decisions; keep them ripple-free per 283fe9a
    )


def _classify_illness(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="The body turned",
        tags=["authored", "diagnosis", "chronic"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"vitality": -18.0, "stress_load": 0.2},
        mutations=[],  # mortality.py reads vitality drop directly
        ripple_horizon=6,
    )


def _classify_accident(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="health",
        title="Something went sideways",
        tags=["authored", "accident"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"vitality": -8.0, "stress_load": 0.1},
        mutations=[],
        ripple_horizon=2,
    )


def _classify_lottery(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="world",
        title="The numbers came up",
        tags=["authored", "windfall", "achievement"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": +6.0, "stress_load": -0.05},
        mutations=[_adjust_finances(delta_savings=+5_000_000.0), _bump_fame(0.2)],
        ripple_horizon=6,
    )


def _classify_bankrupt(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="The accounts emptied",
        tags=["authored", "bankruptcy", "finance"],
        severity=SEVERITY_MAJOR,
        karma_delta=-2.0,
        impacts={"stress_load": 0.3, "mental_stability": -6.0},
        mutations=[_adjust_finances(delta_savings=-1_000_000_000.0)],  # zero out
        ripple_horizon=6,
    )


def _classify_viral(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="social",
        title="Suddenly everyone knew the name",
        tags=["authored", "fame", "viral"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": +2.0, "stress_load": 0.1},
        mutations=[_bump_fame(0.4)],
        ripple_horizon=5,
    )


def _classify_fired(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Let go",
        tags=["authored", "fire", "career"],
        severity=SEVERITY_MODERATE,
        karma_delta=0.0,
        impacts={"stress_load": 0.2, "mental_stability": -4.0},
        mutations=[],  # CareerAgent handles re-employment cycles
        ripple_horizon=3,
    )


def _classify_promote(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Stepped up",
        tags=["authored", "promo", "achievement"],
        severity=SEVERITY_MODERATE,
        karma_delta=+1.0,
        impacts={"mental_stability": +3.0},
        mutations=[_adjust_finances(delta_savings=+25_000.0)],
        ripple_horizon=2,
    )


def _classify_found_business(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Hung out a shingle",
        tags=["authored", "founder", "business"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"stress_load": 0.15},
        mutations=[],
        ripple_horizon=4,
    )


def _classify_catchall(text: str, world: WorldState) -> ClassifiedAction:
    """Default: text matched no specific pattern. Treat as a moderate
    decision with mild karma drift (slightly negative because vague
    intent tends to drift entropic), one ripple year, no mutations.
    Keeps the surface "type anything and SOMETHING happens" true.

    confidence=0.2 plus a "did you mean X?" hint listing the three
    closest pattern stems by Levenshtein distance lets the MCP surface
    flag this as a low-confidence read instead of silently bucketing
    into moderate.
    """
    hint = _build_ambiguity_hint(text)
    return ClassifiedAction(
        description=text,
        category="decision",
        title="A year defined by the choice",
        tags=["authored", "freeform"],
        severity=SEVERITY_MODERATE,
        karma_delta=-0.5,
        impacts={},
        mutations=[],
        ripple_horizon=0,
        confidence=0.2,
        ambiguity_hint=hint,
    )


# --------------------------------------------------------------------- #
# Ambiguity hints — curated stems the catchall ranks against for the    #
# "did you mean X?" surface. Each entry is a short canonical phrase a   #
# player might have meant; the catchall picks the three closest by      #
# Levenshtein distance and folds them into a single hint string.        #
# --------------------------------------------------------------------- #


_PATTERN_STEMS: tuple[str, ...] = (
    # Crime
    "murder", "robbery", "fraud", "arson", "assault",
    "kidnap", "trafficking", "extortion",
    # Substance / addiction
    "heroin", "cocaine", "binge drink", "gamble",
    # Family / relationships
    "abuse my kids", "abandon my family", "get married", "divorce",
    "have a baby", "adopt a child",
    # Virtue
    "save a life", "donate to charity", "mentor", "forgive",
    # Life events
    "move to", "get cancer", "car accident", "win the lottery",
    "declare bankruptcy", "go viral", "get fired", "get promoted",
    "start a business",
    # Identity / lifestyle
    "join a cult", "join the mafia", "run for office",
)


def _levenshtein(a: str, b: str) -> int:
    """Compact iterative Levenshtein. Returns the edit distance between
    ``a`` and ``b``. Kept inline so the classifier has no extra deps.
    """
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i] + [0] * len(b)
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            curr[j] = min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[-1]


def _nearest_stems(text: str, k: int = 3) -> list[str]:
    """Return the ``k`` pattern stems closest to ``text`` by Levenshtein
    distance against the lowercased text. Ties broken by stem order.
    """
    needle = (text or "").strip().lower()
    if not needle:
        return list(_PATTERN_STEMS[:k])
    scored = sorted(
        ((stem, _levenshtein(needle, stem.lower())) for stem in _PATTERN_STEMS),
        key=lambda x: (x[1], x[0]),
    )
    return [stem for stem, _ in scored[:k]]


def _build_ambiguity_hint(text: str) -> str:
    """Compose the "I read this as X — did you mean Y?" hint string."""
    nearest = _nearest_stems(text, k=3)
    if not nearest:
        return "I read this as a vague decision — could you be more specific?"
    joined = ", ".join(f"'{s}'" for s in nearest)
    return (
        f"I read this as a vague decision, magnitude unclear — "
        f"did you mean {joined}?"
    )


from aetherweave.simulation.classifier_patterns import (
    career_path, civic_politics, cult_religious, dark_crime,
    identity_body, lifestyle_extreme, mafia_organised,
    mental_chronic_health, paranormal_mythic, relationships_adult,
)

_DOMAIN_PATTERNS = (
    *dark_crime.PATTERNS,
    *career_path.PATTERNS,
    *civic_politics.PATTERNS,
    *mafia_organised.PATTERNS,
    *cult_religious.PATTERNS,
    *relationships_adult.PATTERNS,
    *identity_body.PATTERNS,
    *paranormal_mythic.PATTERNS,
    *mental_chronic_health.PATTERNS,
    *lifestyle_extreme.PATTERNS,
)

_PATTERNS: tuple[tuple[re.Pattern[str], Callable[[str, WorldState], ClassifiedAction]], ...] = (
    *_DOMAIN_PATTERNS,
    # existing built-in patterns:
    (_RE_SELF_DEATH, _classify_self_death),
    (_RE_MURDER, _classify_murder),
    (_RE_ROBBERY, _classify_robbery),
    (_RE_FRAUD, _classify_fraud),
    (_RE_ARSON, _classify_arson),
    (_RE_ASSAULT, _classify_assault),
    (_RE_ABUSE_OTHERS, _classify_abuse_others),
    (_RE_ABANDON, _classify_abandon),
    (_RE_HARD_DRUGS, _classify_hard_drugs),
    (_RE_BINGE, _classify_binge),
    (_RE_GAMBLE, _classify_gamble),
    (_RE_RESCUE, _classify_rescue),
    (_RE_CHARITY, _classify_charity),
    (_RE_MENTOR, _classify_mentor),
    (_RE_FORGIVE, _classify_forgive),
    (_RE_MARRY, _classify_marry),
    (_RE_DIVORCE, _classify_divorce),
    (_RE_HAVE_KID, _classify_have_kid),
    (_RE_MOVE, _classify_move),
    (_RE_ILLNESS, _classify_illness),
    (_RE_ACCIDENT, _classify_accident),
    (_RE_LOTTERY, _classify_lottery),
    (_RE_BANKRUPT, _classify_bankrupt),
    (_RE_VIRAL, _classify_viral),
    (_RE_FIRED, _classify_fired),
    (_RE_PROMOTE, _classify_promote),
    (_RE_FOUND_BUSINESS, _classify_found_business),
)


# Past-tense → present-tense / base-form normalization for the second-
# pass classifier match. Pattern catalogs ship varied present/past
# variants inconsistently — "become a senator" and "became a senator"
# are both listed, but "found a cult" was never paired with "founded a
# cult". Rather than litter every pattern file with conjugation
# variants, we lowercase-normalize past-tense verbs once at the entry
# point and retry. Only verbs whose past form ≠ present form and which
# actually appear in pattern phrasing are listed. Word-boundary
# anchored so subwords (e.g. "founded" inside "foundership") don't
# rewrite, and "founded" → "found" cannot eat "I found my keys" (already
# present-tense). Authored prose tends to be action-shaped, so
# collisions on innocuous "found"/"left"/"moved" past-tense uses are
# rare and a worst-case still routes through the catchall.
_PAST_TENSE_VERB_MAP: tuple[tuple[str, str], ...] = (
    # Founding / starting verbs — the main user-facing pain.
    ("founded", "found"),
    ("started", "start"),
    ("starting", "start"),
    ("launching", "launch"),
    ("launched", "launch"),
    # Writing / publishing verbs (e.g. "wrote a bestseller").
    ("wrote", "write"),
    ("writing", "write"),
    # Taking / making — used in IPO / partner / oath patterns.
    ("took", "take"),
    ("taking", "take"),
    ("made", "make"),
    ("making", "make"),
    # Joining / leaving membership.
    ("joined", "join"),
    ("joining", "join"),
    # Movement / relocation.
    ("moved", "move"),
    ("moving", "move"),
    ("relocated", "relocate"),
    ("relocating", "relocate"),
    ("emigrated", "emigrate"),
    ("emigrating", "emigrate"),
    ("settled", "settle"),
    ("fled", "flee"),
    ("fleeing", "flee"),
    # Identity / declarations.
    ("declared", "declare"),
    ("declaring", "declare"),
    ("ran", "run"),  # "ran for office" → "run for office"
    ("running", "run"),
    # Career path past tenses common in autobiographies.
    ("enlisted", "enlist"),
    ("enlisting", "enlist"),
    ("elected", "elect"),
    ("electing", "elect"),
    ("adopting", "adopt"),
    ("adopted", "adopt"),
    # Religious / cult conjugations not already covered.
    ("renounced", "renounce"),
    ("renouncing", "renounce"),
    # Family transitions.
    ("married", "marry"),
    ("marrying", "marry"),
    ("divorced", "divorce"),
    ("divorcing", "divorce"),
    # Business creation.
    ("founded", "found"),  # listed twice intentionally — primary case
    ("created", "create"),
    ("creating", "create"),
    # Catastrophe / loss.
    ("bankrupted", "bankrupt"),
    ("lost", "lose"),
)


def _normalize_past_tense(text: str) -> str:
    """Rewrite common past-tense verbs to their present form so the
    pattern catalog's present-tense phrasing matches authored prose.

    Whole-word, case-insensitive replacements only. Returns the rewritten
    text — caller decides whether to use it (second-pass).
    """
    if not text:
        return text
    out = text
    for past, present in _PAST_TENSE_VERB_MAP:
        # Word-bounded, case-insensitive — preserve the surrounding
        # sentence structure.
        out = re.sub(rf"\b{re.escape(past)}\b", present, out, flags=re.IGNORECASE)
    return out


def classify_action(
    text: str,
    world: WorldState,
    *,
    llm: Optional["LLMClient"] = None,
) -> ClassifiedAction:
    """Return a ClassifiedAction for ``text``. Always returns — long-
    tail text falls through to the moderate-decision catch-all.

    When ``llm`` is supplied and no regex pattern matched, ask the LLM
    to classify before falling through. The LLM result is hard-clamped
    (see ``llm_classifier``) so it cannot author catastrophic severity
    or exceed the karma / impact / ripple bands.

    Confidence is stamped per-branch: 0.9 for a regex hit, 0.85 for a
    past-tense-normalized hit (slightly less certain because the input
    was rewritten), 0.7 (or 0.4 on a non-canonical category) for the
    LLM fallback, 0.2 for the silent catchall. The catchall also
    carries an ``ambiguity_hint`` so the MCP layer can surface "did
    you mean X?" instead of silently bucketing into moderate.
    """
    for pattern, builder in _PATTERNS:
        if pattern.search(text):
            action = builder(text, world)
            # Regex hit — stamp 0.9 unless the builder already set its
            # own confidence (none currently do, but be defensive).
            if action.confidence == 1.0:
                action.confidence = 0.9
            return action
    # Second pass: rewrite past tense to present and retry. Pattern
    # catalogs were authored inconsistently (some include "became",
    # others omit "founded"); the rewrite closes that gap without
    # bloating every catalog. The rewritten description is used for
    # matching only — the Event.description preserves the original text.
    normalized = _normalize_past_tense(text)
    if normalized != text:
        for pattern, builder in _PATTERNS:
            if pattern.search(normalized):
                action = builder(text, world)
                # Slightly lower confidence to reflect that we rewrote.
                if action.confidence == 1.0 or action.confidence == 0.9:
                    action.confidence = 0.85
                return action
    if llm is not None:
        # Imported lazily to keep the module load graph cycle-free; the
        # llm_classifier module imports ClassifiedAction from here.
        from aetherweave.simulation.llm_classifier import llm_classify
        attempt = llm_classify(text, world, llm)
        if attempt is not None:
            return attempt
    return _classify_catchall(text, world)


def severity_label(severity: float) -> str:
    """Round to the nearest defined tier for display purposes."""
    return _SEVERITY_LABEL.get(
        min(
            (SEVERITY_MINOR, SEVERITY_MODERATE, SEVERITY_MAJOR, SEVERITY_CATASTROPHIC),
            key=lambda t: abs(t - severity),
        ),
        "moderate",
    )


def compose_event(action: ClassifiedAction, year: int) -> Event:
    """Build the durable Event the engine appends to event_log."""
    return Event(
        year=year,
        category=action.category,  # type: ignore[arg-type]
        title=action.title,
        description=action.description[:240],
        tags=action.tags,
        ripple_horizon=action.ripple_horizon,
        impacts=action.impacts, origin="authored",
    )


__all__ = [
    "ClassifiedAction",
    "SEVERITY_MINOR",
    "SEVERITY_MODERATE",
    "SEVERITY_MAJOR",
    "SEVERITY_CATASTROPHIC",
    "classify_action",
    "compose_event",
    "severity_label",
]
