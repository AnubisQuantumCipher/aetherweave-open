"""Career-path authored-action patterns.

Captures aspirational career milestones the player might type: rock-
star runs, Oscar / Grammy / Nobel wins, billionaire arcs, IPOs,
astronaut / Mars trips, Fortune-500 CEO chairs, cartel kingpin paths,
streamer / YouTuber empires, Super Bowl rings, etc. Karma in this
domain skews mildly positive for clean wins and mildly negative for
amoral / illicit climbs; severity skews MAJOR because these are
year-defining peaks.
"""
from __future__ import annotations

import re
from typing import Callable

from aetherweave.models import WorldState
from aetherweave.models.career import CareerEvent, Occupation
from aetherweave.simulation.action_classifier import (
    ClassifiedAction,
    Mutation,
    SEVERITY_CATASTROPHIC,
    SEVERITY_MAJOR,
    SEVERITY_MODERATE,
    _add_coping_trait,
    _add_crime_record,
    _adjust_finances,
    _bump_fame,
)


# --------------------------------------------------------------------- #
# Local helpers                                                         #
# --------------------------------------------------------------------- #


def _word_re(*phrases: str) -> re.Pattern[str]:
    return re.compile(
        r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b",
        re.IGNORECASE,
    )


def _bump_notoriety(amount: float) -> Mutation:
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        prot.notoriety = max(-1.0, min(1.0, prot.notoriety + amount))
    return _fn


def _set_mafia_rank(rank: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().mafia_rank = rank
    return _fn


def _set_political(office: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().political_office = office
    return _fn


def _set_lifestyle(path: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().lifestyle_path = path
    return _fn


def _set_military(branch: str) -> Mutation:
    def _fn(world: WorldState) -> None:
        world.protagonist().military_service = branch
    return _fn


def _set_occupation(
    title: str,
    sector: str,
    income: float,
    prestige: float,
) -> Mutation:
    """Set the protagonist's current_occupation AND append a 'pivot'
    CareerEvent so later ticks read the new title and downstream
    narrators don't print the stale role.

    Author-mode career milestones (senator, surgeon, CEO, etc.) were
    being labelled and narrated but never mutated Character.career —
    so the per-year career agent kept emitting "Steady year in arts"
    for a protagonist the player had explicitly moved to politics.
    This helper closes the loop: same Occupation contract the career
    agent itself writes, same CareerEvent provenance.

    Sector must be one of the CareerState literal union: trades,
    service, tech, finance, arts, academia, healthcare, entrepreneur,
    none. Picking ``service`` for public-service roles (senator,
    judge, astronaut, general) is the closest current bucket — adding
    a ``public_service`` sector would touch the model schema.
    """
    def _fn(world: WorldState) -> None:
        prot = world.protagonist()
        prev_title = (
            prot.career.current_occupation.title
            if prot.career.current_occupation is not None
            else "none"
        )
        prot.career.current_occupation = Occupation(
            title=title,
            sector=sector,  # type: ignore[arg-type]
            income=income,
            income_unit="thousands",
            prestige=max(0.0, min(1.0, prestige)),
        )
        prot.career.history.append(CareerEvent(
            year=world.current_year,
            kind="pivot",
            title=title,
            delta_wealth=income,
            delta_reputation=0.05,
            notes=f"authored pivot from {prev_title} to {title}",
        ))
    return _fn


# --------------------------------------------------------------------- #
# Regex constants — ordered specific → broad downstream.                #
# --------------------------------------------------------------------- #


_RE_ROCK_STAR = _word_re(
    "become a rock star", "rock star", "drop a hit album", "platinum album",
    "headline a stadium",
    "becomes a rock star", "became a rock star",
    "rises to rock stardom", "climbs to rock stardom",
)
_RE_WIN_OSCAR = _word_re(
    "win the oscar", "win an oscar", "academy award", "best picture oscar",
    "wins the oscar", "won the oscar",
    "lands the role",
)
_RE_WIN_GRAMMY = _word_re(
    "win the grammy", "win a grammy", "grammy award",
    "wins the grammy", "won the grammy",
)
_RE_WIN_NOBEL = _word_re(
    "win the nobel", "nobel prize", "nobel laureate", "become a nobel laureate",
    "wins the nobel", "won the nobel",
    "becomes a nobel laureate", "became a nobel laureate",
)
_RE_WIN_EMMY = _word_re(
    "win the emmy", "win an emmy", "emmy award",
    "wins the emmy", "won the emmy",
)
_RE_WIN_PULITZER = _word_re(
    "win the pulitzer", "pulitzer prize",
    "wins the pulitzer", "won the pulitzer",
)
_RE_YOUTUBE_INFLUENCER = _word_re(
    "become a youtube influencer", "10m subs", "10 million subs",
    "1m subs", "1 million subs", "youtuber empire",
    "becomes a youtube influencer", "became a youtube influencer",
)
_RE_STREAMER = _word_re(
    "become a streamer", "twitch streamer", "1m followers", "1 million followers",
    "build a stream empire",
    "becomes a streamer", "became a streamer",
    "gets the gig as a streamer",
)
_RE_RECORD_DEAL = _word_re(
    "sign a record deal", "land a record deal", "label signs me",
    "signs a record deal", "signed a record deal",
    "lands the gig",
)
_RE_ASTRONAUT = _word_re(
    "become an astronaut", "go to mars", "mission to mars", "first on mars",
    "launch to orbit", "spacewalk",
    "becomes an astronaut", "became an astronaut",
)
_RE_FORTUNE_500_CEO = _word_re(
    "become a ceo of a fortune 500", "fortune 500 ceo", "ceo of a fortune 500",
    "ceo of fortune 500",
    "becomes a ceo of a fortune 500", "became a ceo of a fortune 500",
    "rises to ceo", "climbs to ceo",
)
_RE_CARTEL_BOSS = _word_re(
    "become a cartel boss", "cartel boss", "kingpin", "run the cartel",
    "becomes a cartel boss", "became a cartel boss",
)
_RE_MAFIA_DON = _word_re(
    "become a mafia don", "mafia don", "made man", "underboss",
    "becomes a mafia don", "became a mafia don",
    "rises to don", "climbs to don",
)
_RE_BILLIONAIRE = _word_re(
    "become a billionaire", "first billion", "join the three-comma club",
    "becomes a billionaire", "became a billionaire",
)
_RE_MOVIE_DIRECTOR = _word_re(
    "become a movie director", "direct a film", "direct a feature", "film director",
    "becomes a movie director", "became a movie director",
)
_RE_SUPER_BOWL = _word_re(
    "win the super bowl", "super bowl ring", "lift the lombardi",
    "wins the super bowl", "won the super bowl",
)
_RE_WORLD_CUP = _word_re(
    "win the world cup", "world cup final", "world cup champion",
    "wins the world cup", "won the world cup",
)
_RE_OLYMPIC_GOLD = _word_re(
    "win olympic gold", "olympic gold medal", "olympic champion",
    "wins olympic gold", "won olympic gold",
)
_RE_IPO = _word_re(
    "ipo my startup", "take my company public", "ring the bell", "ipo day",
    "ipos the startup", "takes the company public",
)
_RE_UNICORN = _word_re(
    "become a unicorn", "unicorn startup", "billion-dollar valuation",
    "becomes a unicorn", "became a unicorn",
)
_RE_BESTSELLER = _word_re(
    "write a bestseller", "new york times bestseller", "nyt bestseller", "hit bestseller list",
    "writes a bestseller", "wrote a bestseller",
)
_RE_PRESIDENT = _word_re(
    "become president", "win the presidency", "elected president", "oval office",
    "becomes president", "became president",
    "rises to the presidency", "climbs to the presidency",
)
_RE_SENATOR = _word_re(
    "become a senator", "win a senate seat", "elected senator",
    # Tense + person variants — narrative tools want "she becomes a senator",
    # not just "I become a senator".
    "becomes a senator", "became a senator",
    "rises to senator", "climbs to senator",
    "lands the senate seat", "lands the job as senator",
)
_RE_MAYOR = _word_re(
    "become mayor", "win the mayor's race", "elected mayor",
    "becomes mayor", "became mayor",
)
_RE_GENERAL = _word_re(
    "become a general", "four-star general", "join the army", "enlist in the marines",
    "join the navy", "join the air force",
    "becomes a general", "became a general",
    "rises to general", "climbs to general",
)
_RE_SURGEON = _word_re(
    "become a surgeon", "lead surgeon", "chief of surgery", "world-class surgeon",
    "becomes a surgeon", "became a surgeon",
)
_RE_PROFESSOR = _word_re(
    "become a professor", "tenured professor", "tenure-track", "endowed chair",
    "becomes a professor", "became a professor",
)
_RE_JUDGE = _word_re(
    "become a judge", "supreme court justice", "federal judge",
    "becomes a judge", "became a judge",
)
_RE_FOUNDING_PARTNER = _word_re(
    "make partner", "founding partner", "named partner", "law firm partner",
    "makes partner", "made partner",
    "lands the job as partner",
)
_RE_HEDGE_FUND = _word_re(
    "start a hedge fund", "launch a hedge fund", "run a hedge fund", "found a hedge fund",
    "starts a hedge fund", "launches a hedge fund",
)
_RE_VC_PARTNER = _word_re(
    "become a vc partner", "venture capital partner", "make partner at sequoia",
    "make partner at a16z",
    "becomes a vc partner", "became a vc partner",
)


# --------------------------------------------------------------------- #
# Builders                                                              #
# --------------------------------------------------------------------- #


def _b_rock_star(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="The crowd knew every word",
        tags=["authored", "career_path", "music", "fame"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +5.0, "stress_load": 0.1},
        mutations=[
            _bump_fame(0.45),
            _adjust_finances(delta_savings=+2_500_000.0),
            _set_lifestyle("rock_star"),
            _set_occupation("rock star", "arts", income=350.0, prestige=0.75),
        ],
        ripple_horizon=6,
    )


def _b_oscar(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="They called the name from the envelope",
        tags=["authored", "career_path", "film", "award"],
        severity=SEVERITY_MAJOR,
        karma_delta=+3.0,
        impacts={"mental_stability": +8.0},
        mutations=[
            _bump_fame(0.5),
            _adjust_finances(delta_savings=+1_500_000.0),
        ],
        ripple_horizon=7,
    )


def _b_grammy(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Held the gold gramophone",
        tags=["authored", "career_path", "music", "award"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"mental_stability": +7.0},
        mutations=[
            _bump_fame(0.4),
            _adjust_finances(delta_savings=+750_000.0),
        ],
        ripple_horizon=6,
    )


def _b_nobel(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Stockholm called",
        tags=["authored", "career_path", "science", "award", "legacy"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=+5.0,
        impacts={"mental_stability": +10.0},
        mutations=[
            _bump_fame(0.6),
            _adjust_finances(delta_savings=+1_000_000.0),
        ],
        ripple_horizon=10,
    )


def _b_emmy(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="The Emmy on the mantel",
        tags=["authored", "career_path", "television", "award"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"mental_stability": +6.0},
        mutations=[
            _bump_fame(0.3),
            _adjust_finances(delta_savings=+400_000.0),
        ],
        ripple_horizon=5,
    )


def _b_pulitzer(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="A Pulitzer with their name on it",
        tags=["authored", "career_path", "writing", "award"],
        severity=SEVERITY_MAJOR,
        karma_delta=+3.0,
        impacts={"mental_stability": +7.0},
        mutations=[
            _bump_fame(0.3),
            _adjust_finances(delta_savings=+250_000.0),
        ],
        ripple_horizon=6,
    )


def _b_youtube(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Ten million subs and counting",
        tags=["authored", "career_path", "creator", "internet"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +3.0, "stress_load": 0.15},
        mutations=[
            _bump_fame(0.35),
            _adjust_finances(delta_savings=+3_000_000.0),
            _set_lifestyle("creator"),
        ],
        ripple_horizon=5,
    )


def _b_streamer(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="The stream went mainstream",
        tags=["authored", "career_path", "creator", "streaming"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +2.0, "stress_load": 0.15},
        mutations=[
            _bump_fame(0.3),
            _adjust_finances(delta_savings=+1_500_000.0),
            _set_lifestyle("creator"),
        ],
        ripple_horizon=5,
    )


def _b_record_deal(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Signed the contract under the studio lights",
        tags=["authored", "career_path", "music"],
        severity=SEVERITY_MODERATE,
        karma_delta=+1.0,
        impacts={"mental_stability": +3.0, "stress_load": 0.1},
        mutations=[
            _bump_fame(0.15),
            _adjust_finances(delta_savings=+250_000.0),
        ],
        ripple_horizon=4,
    )


def _b_astronaut(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Left the atmosphere behind",
        tags=["authored", "career_path", "space", "achievement"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=+4.0,
        impacts={"mental_stability": +10.0, "stress_load": 0.2},
        mutations=[
            _bump_fame(0.5),
            _set_lifestyle("astronaut"),
            _set_occupation("astronaut", "service", income=180.0, prestige=0.95),
        ],
        ripple_horizon=10,
    )


def _b_ceo_500(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Took the corner office",
        tags=["authored", "career_path", "executive", "wealth"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +5.0, "stress_load": 0.2},
        mutations=[
            _bump_fame(0.25),
            _adjust_finances(delta_savings=+10_000_000.0),
            _set_lifestyle("executive"),
            _set_occupation("Fortune 500 CEO", "finance", income=2500.0, prestige=0.95),
        ],
        ripple_horizon=7,
    )


def _b_cartel_boss(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="The whole route answered to one name",
        tags=["authored", "career_path", "crime", "cartel"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=-2.0,
        impacts={"stress_load": 0.4, "mental_stability": -5.0},
        mutations=[
            _bump_notoriety(0.6),
            _adjust_finances(delta_savings=+50_000_000.0),
            _add_crime_record("organized_crime", severity=0.95, caught_p=0.25),
            _add_coping_trait("hardened"),
            _set_lifestyle("kingpin"),
            _set_occupation("cartel boss", "entrepreneur", income=5000.0, prestige=0.2),
        ],
        ripple_horizon=10,
    )


def _b_mafia_don(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Kissed the ring",
        tags=["authored", "career_path", "crime", "mafia"],
        severity=SEVERITY_MAJOR,
        karma_delta=-1.0,
        impacts={"stress_load": 0.3, "mental_stability": -3.0},
        mutations=[
            _set_mafia_rank("don"),
            _bump_notoriety(0.4),
            _adjust_finances(delta_savings=+5_000_000.0),
            _add_coping_trait("vigilant"),
        ],
        ripple_horizon=8,
    )


def _b_billionaire(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Crossed the ten-figure line",
        tags=["authored", "career_path", "wealth"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=+1.0,
        impacts={"mental_stability": +6.0, "stress_load": 0.1},
        mutations=[
            _bump_fame(0.35),
            _adjust_finances(delta_savings=+1_000_000_000.0),
            _set_lifestyle("ultra_wealthy"),
        ],
        ripple_horizon=8,
    )


def _b_director(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Called action on a feature film",
        tags=["authored", "career_path", "film"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +4.0, "stress_load": 0.15},
        mutations=[
            _bump_fame(0.2),
            _adjust_finances(delta_savings=+800_000.0),
            _set_occupation("film director", "arts", income=400.0, prestige=0.7),
        ],
        ripple_horizon=5,
    )


def _b_super_bowl(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Held up the Lombardi Trophy",
        tags=["authored", "career_path", "sports", "championship"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"mental_stability": +9.0},
        mutations=[
            _bump_fame(0.45),
            _adjust_finances(delta_savings=+2_000_000.0),
        ],
        ripple_horizon=6,
    )


def _b_world_cup(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Lifted the World Cup",
        tags=["authored", "career_path", "sports", "championship"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"mental_stability": +9.0},
        mutations=[
            _bump_fame(0.5),
            _adjust_finances(delta_savings=+3_000_000.0),
        ],
        ripple_horizon=7,
    )


def _b_olympic_gold(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Stood on the top step of the podium",
        tags=["authored", "career_path", "sports", "olympic"],
        severity=SEVERITY_MAJOR,
        karma_delta=+3.0,
        impacts={"mental_stability": +8.0},
        mutations=[
            _bump_fame(0.4),
            _adjust_finances(delta_savings=+500_000.0),
        ],
        ripple_horizon=6,
    )


def _b_ipo(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="The opening bell rang for them",
        tags=["authored", "career_path", "startup", "wealth"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +5.0, "stress_load": 0.2},
        mutations=[
            _bump_fame(0.2),
            _adjust_finances(delta_savings=+50_000_000.0),
            _set_lifestyle("founder"),
            _set_occupation("startup founder", "entrepreneur", income=1500.0, prestige=0.8),
        ],
        ripple_horizon=7,
    )


def _b_unicorn(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Crossed the billion-dollar valuation",
        tags=["authored", "career_path", "startup"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +4.0, "stress_load": 0.2},
        mutations=[
            _bump_fame(0.15),
            _adjust_finances(delta_savings=+25_000_000.0),
            _set_lifestyle("founder"),
            _set_occupation("startup founder", "entrepreneur", income=800.0, prestige=0.75),
        ],
        ripple_horizon=6,
    )


def _b_bestseller(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="A name on the bestseller list",
        tags=["authored", "career_path", "writing"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"mental_stability": +5.0},
        mutations=[
            _bump_fame(0.25),
            _adjust_finances(delta_savings=+600_000.0),
        ],
        ripple_horizon=5,
    )


def _b_president(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Sworn in on the steps",
        tags=["authored", "career_path", "politics", "executive"],
        severity=SEVERITY_CATASTROPHIC,
        karma_delta=+2.0,
        impacts={"mental_stability": +4.0, "stress_load": 0.4},
        mutations=[
            _set_political("president"),
            _bump_fame(0.7),
            _set_occupation("President", "service", income=400.0, prestige=1.0),
        ],
        ripple_horizon=10,
    )


def _b_senator(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Took the oath in the Senate chamber",
        tags=["authored", "career_path", "politics"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +3.0, "stress_load": 0.25},
        mutations=[
            _set_political("senator"),
            _bump_fame(0.3),
            _set_occupation("Senator", "service", income=200.0, prestige=0.85),
        ],
        ripple_horizon=7,
    )


def _b_mayor(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Sworn in at city hall",
        tags=["authored", "career_path", "politics", "local"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +2.0, "stress_load": 0.2},
        mutations=[
            _set_political("mayor"),
            _bump_fame(0.15),
            _set_occupation("Mayor", "service", income=140.0, prestige=0.7),
        ],
        ripple_horizon=5,
    )


def _b_general(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Took the stars",
        tags=["authored", "career_path", "military"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +3.0, "stress_load": 0.25},
        mutations=[
            _set_military("army"),
            _bump_fame(0.1),
            _set_occupation("General", "service", income=180.0, prestige=0.85),
        ],
        ripple_horizon=6,
    )


def _b_surgeon(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Scrubbed in as the lead",
        tags=["authored", "career_path", "medicine"],
        severity=SEVERITY_MAJOR,
        karma_delta=+3.0,
        impacts={"mental_stability": +4.0, "stress_load": 0.2},
        mutations=[
            _adjust_finances(delta_savings=+600_000.0),
            _set_lifestyle("surgeon"),
            _set_occupation("lead surgeon", "healthcare", income=600.0, prestige=0.9),
        ],
        ripple_horizon=5,
    )


def _b_professor(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Tenure came through",
        tags=["authored", "career_path", "academia"],
        severity=SEVERITY_MODERATE,
        karma_delta=+2.0,
        impacts={"mental_stability": +4.0, "stress_load": -0.05},
        mutations=[
            _adjust_finances(delta_savings=+150_000.0),
            _set_lifestyle("academic"),
            _set_occupation("tenured professor", "academia", income=120.0, prestige=0.75),
        ],
        ripple_horizon=4,
    )


def _b_judge(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Donned the robe",
        tags=["authored", "career_path", "law", "judiciary"],
        severity=SEVERITY_MAJOR,
        karma_delta=+2.0,
        impacts={"mental_stability": +3.0, "stress_load": 0.15},
        mutations=[
            _bump_fame(0.1),
            _adjust_finances(delta_savings=+300_000.0),
            _set_occupation("judge", "service", income=200.0, prestige=0.85),
        ],
        ripple_horizon=6,
    )


def _b_founding_partner(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Their name went on the door",
        tags=["authored", "career_path", "law"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +4.0, "stress_load": 0.15},
        mutations=[
            _adjust_finances(delta_savings=+1_500_000.0),
            _set_lifestyle("partner"),
            _set_occupation("law partner", "service", income=500.0, prestige=0.85),
        ],
        ripple_horizon=5,
    )


def _b_hedge_fund(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Opened the fund",
        tags=["authored", "career_path", "finance", "wealth"],
        severity=SEVERITY_MAJOR,
        karma_delta=0.0,
        impacts={"mental_stability": +3.0, "stress_load": 0.25},
        mutations=[
            _adjust_finances(delta_savings=+5_000_000.0),
            _set_lifestyle("hedge_fund"),
            _set_occupation("hedge fund manager", "finance", income=1500.0, prestige=0.85),
        ],
        ripple_horizon=5,
    )


def _b_vc_partner(text: str, world: WorldState) -> ClassifiedAction:
    return ClassifiedAction(
        description=text,
        category="career",
        title="Made partner at the fund",
        tags=["authored", "career_path", "venture"],
        severity=SEVERITY_MAJOR,
        karma_delta=+1.0,
        impacts={"mental_stability": +4.0, "stress_load": 0.15},
        mutations=[
            _adjust_finances(delta_savings=+3_000_000.0),
            _set_lifestyle("venture"),
            _set_occupation("VC partner", "finance", income=900.0, prestige=0.85),
        ],
        ripple_horizon=5,
    )


# --------------------------------------------------------------------- #
# Pattern table — first match wins; ordered specific → broad.           #
# --------------------------------------------------------------------- #


PATTERNS: tuple[tuple[re.Pattern[str], Callable[[str, WorldState], ClassifiedAction]], ...] = (
    (_RE_WIN_NOBEL, _b_nobel),
    (_RE_WIN_OSCAR, _b_oscar),
    (_RE_WIN_GRAMMY, _b_grammy),
    (_RE_WIN_EMMY, _b_emmy),
    (_RE_WIN_PULITZER, _b_pulitzer),
    (_RE_ROCK_STAR, _b_rock_star),
    (_RE_RECORD_DEAL, _b_record_deal),
    (_RE_YOUTUBE_INFLUENCER, _b_youtube),
    (_RE_STREAMER, _b_streamer),
    (_RE_ASTRONAUT, _b_astronaut),
    (_RE_FORTUNE_500_CEO, _b_ceo_500),
    (_RE_CARTEL_BOSS, _b_cartel_boss),
    (_RE_MAFIA_DON, _b_mafia_don),
    (_RE_BILLIONAIRE, _b_billionaire),
    (_RE_MOVIE_DIRECTOR, _b_director),
    (_RE_SUPER_BOWL, _b_super_bowl),
    (_RE_WORLD_CUP, _b_world_cup),
    (_RE_OLYMPIC_GOLD, _b_olympic_gold),
    (_RE_IPO, _b_ipo),
    (_RE_UNICORN, _b_unicorn),
    (_RE_BESTSELLER, _b_bestseller),
    (_RE_PRESIDENT, _b_president),
    (_RE_SENATOR, _b_senator),
    (_RE_MAYOR, _b_mayor),
    (_RE_GENERAL, _b_general),
    (_RE_SURGEON, _b_surgeon),
    (_RE_PROFESSOR, _b_professor),
    (_RE_JUDGE, _b_judge),
    (_RE_FOUNDING_PARTNER, _b_founding_partner),
    (_RE_HEDGE_FUND, _b_hedge_fund),
    (_RE_VC_PARTNER, _b_vc_partner),
)


__all__ = ["PATTERNS"]
