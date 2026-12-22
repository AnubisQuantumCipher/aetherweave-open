"""NewsAgent — world-news flavor slice of the per-year tick.

Each tick the agent draws 1-3 templated headlines from
``data/news_headlines.yaml``, weighted by ``world.world_econ_mood`` so
positive moods bias toward positive-valence headlines and negative
moods bias toward negative ones. Each pick is rendered with the current
year and appended to ``world.news_feed`` as a ``NewsItem`` for the
NarrativeWeaver to read as atmosphere.

This agent is pure flavor: it never touches protagonist stats, NPC
state, the relationship graph, the event log, or the consequence
ledger. It returns ``[]`` from ``tick`` because its output lives on
``news_feed`` rather than ``event_log`` — the NarrativeWeaver reads
the feed directly. ``news_feed`` is trimmed to the most recent
``_FEED_CAP`` entries each tick so the savefile and prompt context
stay bounded across a 100-year life.

Determinism: every draw goes through ``rng_factory("news")``. The
catalog load is cached via ``lru_cache`` keyed on the Path, same as
EventCurator / LegacyAgent.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from aetherweave.catalogs import catalog_path
from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState
from aetherweave.models.news import NewsItem

# Catalog lives next to the other data-driven catalogs at the repo root.
_DEFAULT_CATALOG_PATH = (
    catalog_path("news_headlines.yaml")
)

# Per-tick draw bounds. The lower bound keeps the feed alive every
# year so the narrator always has fresh atmosphere; the upper bound
# stops a single year from dominating the prompt budget.
_MIN_PICKS = 1
_MAX_PICKS = 3

# Trim threshold. Recent 30 keeps roughly a generation of headlines
# available to the narrator while bounding savefile + prompt size.
_FEED_CAP = 30

# Mood-bias coefficient. The per-headline weight is
# ``max(1e-6, 1.0 + mood * valence * _MOOD_WEIGHT)``. With mood and
# valence both in [-1, 1] the multiplicative term is bounded in
# [-_MOOD_WEIGHT, +_MOOD_WEIGHT], so 2.5 means a strongly positive
# mood gives a +0.7 valence headline ~3.5x more weight than a +0
# headline without ever pushing weights negative.
_MOOD_WEIGHT = 2.5
_WEIGHT_FLOOR = 1e-6


class _Headline(BaseModel):
    """One YAML entry. Validated on load."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: str
    template: str
    valence: float = Field(ge=-1.0, le=1.0)
    tags: list[str] = Field(default_factory=list)


@lru_cache(maxsize=4)
def load_news_catalog(path: Path | None = None) -> tuple[_Headline, ...]:
    """Load + cache the headline catalog. Same fail-closed contract as
    ``load_event_catalog`` / ``load_ribbon_catalog`` — duplicate ids and
    a missing top-level key raise ``ValueError``.
    """
    p = path if path is not None else _DEFAULT_CATALOG_PATH
    raw = yaml.safe_load(p.read_text())
    if not isinstance(raw, dict) or "headlines" not in raw:
        raise ValueError(f"news catalog at {p} missing 'headlines' top-level key")
    out: list[_Headline] = []
    seen: set[str] = set()
    for idx, entry in enumerate(raw["headlines"]):
        h = _Headline.model_validate(entry)
        if h.id in seen:
            raise ValueError(f"duplicate headline id '{h.id}' at index {idx}")
        seen.add(h.id)
        out.append(h)
    return tuple(out)


class NewsAgent(AgentBase):
    """Append flavor headlines to ``world.news_feed`` each year.

    Returns ``[]`` from ``tick`` because the contribution is the feed
    mutation, not an Event — the NarrativeWeaver consumes the feed
    directly. NewsAgent does NOT need a skip_slices entry on the
    engine: nothing in ``core_rules_tick`` currently writes
    ``news_feed``, so there is no double-application to avoid.
    """

    name = "news"

    def __init__(
        self,
        name: str | None = None,
        catalog_path: Path | None = None,
    ) -> None:
        super().__init__(name)
        self._catalog_path = catalog_path

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        catalog = load_news_catalog(self._catalog_path)
        if not catalog:
            return []

        rng = rng_factory("news")
        mood = float(world.world_econ_mood)

        weights = [_mood_weight(h.valence, mood) for h in catalog]
        k = rng.randint(_MIN_PICKS, _MAX_PICKS)
        # Cap k at catalog size so ``choices`` with replacement still
        # behaves sensibly on a tiny catalog (k > len is fine for
        # choices but we cap to avoid trivial duplication on test fixtures).
        k = min(k, len(catalog))
        picks = rng.choices(catalog, weights=weights, k=k)

        for h in picks:
            world.news_feed.append(NewsItem(
                year=year,
                headline=h.template.format(year=year),
                valence=h.valence,
                tags=list(h.tags),
            ))

        if len(world.news_feed) > _FEED_CAP:
            del world.news_feed[: len(world.news_feed) - _FEED_CAP]

        return []


def _mood_weight(valence: float, mood: float) -> float:
    """Return a strictly-positive choice weight biased by mood × valence.

    Positive mood with positive valence multiplies up; positive mood
    with negative valence multiplies down. Floor at _WEIGHT_FLOOR so
    ``rng.choices`` never sees a zero/negative weight at extreme mood.
    """
    return max(_WEIGHT_FLOOR, 1.0 + mood * valence * _MOOD_WEIGHT)


__all__ = ["NewsAgent", "load_news_catalog"]
