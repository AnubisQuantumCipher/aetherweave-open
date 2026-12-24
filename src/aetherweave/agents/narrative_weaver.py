"""NarrativeWeaver — templated narration that pulls flavor from memory.

Replaces the engine's bare f-string narrative with a small templating
layer that:

  * Picks an opener from a varied set keyed by an offset deterministic
    in the year (so the same year always reads the same way for a given
    seed, but consecutive years don't all start identically).
  * Names the events for the year in a clause that scales with how many
    landed (no events → reflective sentence; one event → highlight;
    many → comma list).
  * Optionally weaves in one or two recall hits from MemoryAgent so
    the year reads as continuous with what came before, not isolated.
  * Returns a coherent multi-sentence paragraph the UI / save log can
    render as-is.

LLM seasoning is exposed via ``llm_seasoning`` as a passthrough — the
real client lands in the next slice. The interface is fixed now so the
Director never needs to be touched again when the LLM wiring arrives.

The weaver is intentionally NOT a LifeAgent — it does not emit events
or own a tick slice. The Director calls ``templated_narrate`` after
all agents have ticked and the events for the year are settled.
"""
from __future__ import annotations

import json

from collections import deque

from aetherweave.agents.memory import MemoryAgent
from aetherweave.llm import NULL_STUB, LLMClient, NullLLM
from aetherweave.llm.prompts import get_narrator_system_prompt
from aetherweave.models import ActionIntent, Event, Memory, WorldState
from aetherweave.simulation.life_context import LifeContext, derive_life_context
from aetherweave.utils.rng import stable_hash16

# Psychological coping traits surfaced in canonical prose's "Carrying:"
# clause. Duplicated here (house style) so the weaver stays decoupled
# from the coping-cascade agent — crime's in_prison markers + authored
# flavor coping traits are deliberately not listed as a burden.
_PSYCH_COPING_BANDS: frozenset[str] = frozenset({"drunkard", "isolated", "workaholic"})

# Hard truncate on the LLM narrator output. Mirrors the cap embedded in
# the system prompt so a model that ignores the instruction still can't
# blow past the UI budget. ~600 chars ≈ one fluent paragraph.
_NARRATOR_OUTPUT_CAP = 600

# Cap on retrieved memories that get serialised into the user message.
# Six matches the memory-agent ranked-recall default upper bound and
# keeps the prompt small enough for cheap local models.
_NARRATOR_MEMORY_CAP = 6

# Cap on retrieved-memory tag query length so a noisy year with many
# events doesn't blow up the recall call. Ten tags is generous —
# MemoryAgent.recall_ranked treats the tag set as an OR-jaccard signal
# so saturating it past that point doesn't improve ranking.
_NARRATOR_TAG_QUERY_CAP = 10

# Varied openers used to break the monotony of "Year N. You are A."
# The opener offset is computed deterministically per year so a single
# replay never drifts, but consecutive years cycle through them.
_OPENERS: tuple[str, ...] = (
    "That year, ",
    "It came in pieces: ",
    "Through the slow turning of seasons, ",
    "By the time the year had finished with them, ",
    "Looking back, the year would later seem ",
    "Things turned, as they always do — ",
    "The months unfolded unevenly. ",
    "Across the long arc of the year, ",
)

# Reflective clauses used when no events landed. Same deterministic-by-year
# selection rule as openers so the test asserting multi-sentence output
# always has something to anchor on.
_QUIET_REFLECTIONS: tuple[str, ...] = (
    "nothing in particular announced itself, but the small currents kept moving.",
    "the days stacked into months without much fanfare.",
    "the noise of the world stayed at a comfortable distance.",
    "the routines held, and that itself was a kind of news.",
)

# Era boundaries — used by chapter_summary to slice a life into five
# narrative chapters. Ranges are inclusive lower, exclusive upper on age.
# Twilight has no upper bound (open-ended). Kept module-level so the
# postmortem screen and any future analytics can share the same buckets.
ERA_BOUNDS: tuple[tuple[str, int, int | None], ...] = (
    ("childhood", 0, 13),
    ("youth", 13, 26),
    ("midlife", 26, 50),
    ("late", 50, 70),
    ("twilight", 70, None),
)

# Era-keyed flavor leads for chapter_summary. Chosen so even an
# event-empty era reads as a coherent two-to-three sentence chapter
# rather than a blank line. Deterministic indexing keeps replays stable.
_ERA_LEADS: dict[str, tuple[str, ...]] = {
    "childhood": (
        "The earliest years were measured in small wonders.",
        "Childhood arrived as a long, slow unfolding.",
    ),
    "youth": (
        "Youth came in louder; the world began answering back.",
        "The teen and early-adult years pulled in every direction at once.",
    ),
    "midlife": (
        "Midlife settled into a working rhythm of choices and consequences.",
        "The middle years asked for shape and got it, more or less.",
    ),
    "late": (
        "The late years narrowed the focus to what had been built.",
        "By then the life had a recognisable silhouette.",
    ),
    "twilight": (
        "Twilight came on quiet feet.",
        "What remained of the long arc bent toward stillness.",
    ),
}

# Plural label used in operator-facing prose. Matches the era key one-to-one.
ERA_LABELS: dict[str, str] = {
    "childhood": "Childhood",
    "youth": "Youth",
    "midlife": "Midlife",
    "late": "Late years",
    "twilight": "Twilight",
}


class NarrativeWeaver:
    """Templated narrative builder. Stateless across years — every call
    is a pure function of (world, year, events, action).

    Holds an optional ``MemoryAgent`` reference so the templated path
    can recall flavor from prior years. The reference is supplied at
    construction time (the engine wires it in default_agents). When no
    memory agent is available the weaver gracefully degrades to
    event-only narration — useful for unit tests of the weaver itself.
    """

    name = "narrative_weaver"

    def __init__(self, memory_agent: MemoryAgent | None = None) -> None:
        self._memory = memory_agent
        # Sliding window of recently-recalled memory texts (lowercased,
        # bracket-prefix stripped). When the same high-salience memory
        # would surface in consecutive years, the deque suppresses it so
        # the "Older threads kept tugging: Steady year in arts" litany
        # rotates instead of stuttering. Sized to span a typical handful
        # of consecutive ticks; oldest entry ages out automatically.
        self._recent_recalls: deque[str] = deque(maxlen=6)
        # Sliding window of recently-surfaced inner-voice lines. A voice that
        # rules for many years would otherwise repeat the same line verbatim
        # (small per-voice pool + pigeonhole) — and Fog of Self, which mutes
        # the warning voices, concentrates the council onto fewer flattering
        # voices and so amplifies that stutter. When the loudest voice's
        # line was used recently, _inner_voice_sentence rotates to the next
        # unused line in that voice's pool instead of echoing. Sized to
        # pool-1 (pools hold 6 lines) so a long-dominant voice always has a
        # fresh line and never repeats within the window.
        self._recent_voice_lines: deque[str] = deque(maxlen=5)

    # ------------------------------------------------------------------
    # Templated narration
    # ------------------------------------------------------------------

    def templated_narrate(
        self,
        world: WorldState,
        year: int,
        events: list[Event],
        action: ActionIntent | None,
    ) -> str:
        """Build a multi-sentence paragraph for the given year.

        Structure is always:
          [stat sentence] [opener + body sentence] [optional action
          sentence] [optional recall sentence].

        We always emit at least two sentences so downstream callers
        (tests, UI) can rely on a minimum of structural variety.

        Headline events are picked via :func:`_pick_headline_events` so
        an authored major+ event always wins over agent-emitted noise
        like "Steady year in academia".
        """
        prot = world.protagonist()
        age = year - prot.birth_year

        sentences: list[str] = []

        # 1. Stat anchor — short and factual.
        sentences.append(
            f"Year {year}. {prot.name} is {age}. Vitality {prot.health.vitality:.0f}."
        )

        # 2. Body sentence — opener + event clause or quiet reflection.
        # The picker narrows to the top 1-2 headline events by priority.
        opener = _pick_opener(year)
        headlines = _pick_headline_events(events) if events else []
        body = self._event_clause(headlines) if headlines else _pick_quiet(year)
        # The body sentence is built lower-cased after the opener so the
        # opener's leading capital flows naturally into it.
        sentences.append(f"{opener}{body}".strip())

        # 3. Action sentence — only when an ActionIntent was supplied.
        if action is not None:
            # Truncate long descriptions to keep narrative tight.
            desc = action.description.strip()
            if len(desc) > 80:
                desc = desc[:77] + "..."
            sentences.append(f"They chose to {desc.rstrip('.').lower()}.")
            decision = next((ev for ev in events if ev.category == "decision"
                             and "player_action" in ev.tags), None)
            if decision is not None:
                _, separator, outcome = decision.description.partition("\n")
                if separator and outcome:
                    sentences.append(outcome)

        # 3.5 Inner-voice beat — the loudest voice in the protagonist's
        # head this year, surfaced as an interior interjection when it's
        # genuinely loud. This is the "you hear yourself think" moment that
        # makes reading the world the point. Derived purely from state
        # (traits/emotions/coping/bloodline/ghosts) so it can never lie.
        voice_sentence = self._inner_voice_sentence(world, year)
        if voice_sentence:
            sentences.append(voice_sentence)

        # 4. Recall sentence — weaves one or two recent memories.
        recall_sentence = self._recall_sentence(world, year)
        if recall_sentence:
            sentences.append(recall_sentence)

        # Sentences should always end with terminal punctuation; the
        # event/quiet body might end with a period already, but the
        # opener+body concat doesn't always — normalise here.
        return " ".join(_ensure_terminal(s) for s in sentences)

    # ------------------------------------------------------------------
    # Postmortem chapter narration
    # ------------------------------------------------------------------

    def chapter_summary(
        self,
        world: WorldState,
        era: tuple[str, int, int],
    ) -> str:
        """Render a 2-3 sentence summary of one life era.

        ``era`` is ``(label_key, start_year_inclusive, end_year_exclusive)``.
        Inputs are absolute world years — the caller converts age-band
        bounds to year-band bounds via :func:`era_year_range`. We accept
        years (not ages) here so the function is pure on world state and
        doesn't have to look up the protagonist again.

        Output is always at least one sentence (the era lead) and at most
        three (lead + event clause + closing emphasis). Determinism: the
        same era against the same world snapshot produces the same prose.
        """
        label_key = era[0]
        start, end = int(era[1]), int(era[2])
        events_in_era = [
            ev for ev in world.event_log if start <= ev.year < end
        ]
        # Lead picks deterministically by start year so an empty world
        # still produces stable text — no RNG calls.
        leads = _ERA_LEADS.get(label_key, ("The years passed.",))
        sentences: list[str] = [leads[start % len(leads)]]

        if events_in_era:
            sentences.append(_chapter_event_clause(events_in_era))
            # Add a quiet closing note that gestures at scale: how many
            # threads landed and the prevailing valence.
            sentences.append(_chapter_closing(events_in_era))
        else:
            sentences.append(
                "Little of public record happened; the inner life carried what the outer one did not."
            )
        return " ".join(_ensure_terminal(s) for s in sentences)

    def final_reflection(self, world: WorldState) -> str:
        """Two-sentence synthesis of the whole life.

        Pulls the most salient memories (any era) and the protagonist's
        top value to compose a brief retrospective. When the memory
        agent isn't wired in we still produce a coherent reflection
        from the world snapshot alone.
        """
        prot = world.protagonist()
        end_year = prot.death_year if prot.death_year is not None else world.current_year
        years = max(0, end_year - prot.birth_year)

        # Highest-weighted canonical value — used as a thematic anchor.
        canonical = {"family", "achievement", "freedom", "stability"}
        scored = [
            (k, v) for k, v in prot.values_alignment.items() if k in canonical
        ]
        scored.sort(key=lambda kv: (-kv[1], kv[0]))
        top_value = scored[0][0] if scored else "the long middle"

        first = (
            f"Across {years} year(s), {prot.name} traced an arc weighted toward {top_value}."
        )

        # Second sentence: prefer a salient memory recall when available,
        # otherwise fall back to a structural one keyed off the social
        # graph size so even a memory-less world reads as a sentence.
        if self._memory is not None:
            picks = self._memory.recall(world, max_items=1, recency_window=0)
            if picks:
                fragment = _short_recall(picks[0])
                second = f"What lingered most was {fragment}."
                return " ".join(_ensure_terminal(s) for s in (first, second))

        edges = len(world.graph.edges)
        if edges >= 8:
            second = (
                "The threads they wove with others outlasted any single year of it."
            )
        elif edges >= 1:
            second = "A small circle of others moved through the years alongside them."
        else:
            second = "It was, in the end, a life lived mostly inward."
        return " ".join(_ensure_terminal(s) for s in (first, second))

    # ------------------------------------------------------------------
    # Canonical SSOT snapshot prose
    # ------------------------------------------------------------------

    @staticmethod
    def canonical_summary(world: WorldState) -> str:
        """Pure-function prose of 'what is true right now' from state only.

        Every fact is a FUNCTION of structured fields — this method never
        reads memories or the event log for current claims. If a field is
        None/empty, the prose says so explicitly ("no current occupation",
        "no partner") rather than inventing. Capped at 800 chars so the
        MCP get_canonical payload stays compact.
        """
        prot = world.protagonist()
        ctx = derive_life_context(world)
        age = (prot.death_year if prot.death_year is not None else world.current_year) - prot.birth_year

        # Status verb is the narrative anchor — life_context already
        # collapses death/sentence/age/occupation into one enum, so the
        # prose voice matches whatever the contract asserts.
        if ctx.status == "deceased":
            status_clause = (
                f"{prot.name} is deceased (died "
                f"{prot.death_year}, lived {(prot.death_year or world.current_year) - prot.birth_year} years)"
            )
        elif ctx.status == "incarcerated":
            status_clause = (
                f"{prot.name} is incarcerated, serving year "
                f"{ctx.sentence_year_of_term} of {ctx.sentence_total_years} "
                f"for {ctx.driving_cause or 'an unspecified offense'}"
            )
        elif ctx.status == "hospitalized":
            status_clause = f"{prot.name} is hospitalized due to {ctx.driving_cause or 'a recorded condition'}"
        elif ctx.status == "retired":
            status_clause = f"{prot.name} is retired"
        elif ctx.status == "unemployed":
            status_clause = f"{prot.name} is free but unemployed"
        else:
            status_clause = f"{prot.name} is free"

        # Location is a required ID field on Character (default 'hometown').
        location_clause = f"in {prot.location_id}" if prot.location_id else "in no fixed location"

        # Occupation — strictly from career state.
        occ = prot.career.current_occupation
        if ctx.status == "incarcerated" or ctx.status == "deceased":
            # In these statuses the structured invariant is "no occupation".
            occupation_clause = "no current occupation"
        elif occ is not None:
            occupation_clause = f"works as {occ.title}"
        else:
            occupation_clause = "no current occupation"

        # Partner — scan the graph for an unended romantic_start edge.
        partner_name = _canonical_partner_name(world)
        partner_clause = (
            f"partnered with {partner_name}" if partner_name else "no partner"
        )
        journey = world.relationship_journey
        if journey is not None and journey.protagonist_id == prot.id and partner_name:
            if journey.status == "dating":
                partner_clause = f"dating {partner_name}"
            elif journey.status == "committed":
                partner_clause = f"mutually committed to {partner_name} (not marriage)"

        from aetherweave.simulation.personal_contracts import union_record, household
        union=union_record(world,journey) if journey and journey.protagonist_id==prot.id else None
        if union and union["status"]=="married":
            partner_clause=f"married to {partner_name}"
            if household(world,prot.id)["housemate_id"]:
                partner_clause+=" and sharing a home"
        elif union and not partner_name and union["status"] in {"divorced","widowed"}:
            partner_clause=union["status"]+" with no partner"
        partner_text=partner_clause[:1].upper()+partner_clause[1:] if union else partner_clause.capitalize()

        # Children — count graph-confirmed living direct children.
        child_count = _canonical_child_count(world)
        child_clause = (
            f"{child_count} child(ren)" if child_count > 0 else "no children"
        )

        # Fame / notoriety bands — collapse floats to plain English.
        fame_band = _fame_band(prot.fame_score)
        noto_band = _notoriety_band(prot.notoriety)

        # Karma band — saintly / kind / neutral / troubled / monstrous.
        karma_band = _karma_band(prot.karma)

        # Criminal history summary — only caught crimes are convictions;
        # uncaught ones (the "got away clean" path) are tracked as
        # unsolved incidents. Previously the prose counted every record
        # as a conviction, so a heist with sentence_years=0 and
        # caught=False still rendered as "1 conviction(s), 0 sentence(s)
        # served" — technically self-contradictory and easy to call out.
        caught_records = [c for c in prot.criminal_history if c.caught]
        convictions = len(caught_records)
        served = sum(1 for c in caught_records if c.sentence_years > 0 and world.current_year >= c.year + c.sentence_years)
        unsolved = len(prot.criminal_history) - convictions
        if unsolved > 0:
            crime_clause = (
                f"{convictions} conviction(s), {served} sentence(s) served, "
                f"{unsolved} unsolved"
            )
        else:
            crime_clause = f"{convictions} conviction(s), {served} sentence(s) served"

        # Liquid net worth band — read from FinancesState directly.
        liquid = prot.finances.liquid_savings if prot.finances is not None else 0.0
        wealth_band = _wealth_band(liquid)

        # Religion / mental illnesses / body mods — direct field reads.
        religion_clause = (
            f"religion: {prot.religion_id}" if prot.religion_id else "no religion"
        )
        if prot.mental_illnesses:
            mental_clause = f"mental: {', '.join(prot.mental_illnesses)}"
        else:
            mental_clause = "no mental illnesses"
        if prot.body_mods:
            mods_clause = f"body mods: {', '.join(prot.body_mods)}"
        else:
            mods_clause = "no body mods"

        # Dominant emotion — collapse the 7-axis vector into a one-word
        # mood band derived purely from current state. 'neutral' fires
        # when every axis is below the EMOTION_EPSILON floor.
        dom_axis, dom_intensity = prot.emotions.dominant()
        if dom_axis == "neutral":
            mood_clause = "mood: neutral"
        elif dom_intensity >= 0.6:
            mood_clause = f"mood: {dom_axis} (high)"
        elif dom_intensity >= 0.3:
            mood_clause = f"mood: {dom_axis}"
        else:
            mood_clause = f"mood: faint {dom_axis}"

        # Coping burden — the psychological coping traits the protagonist
        # currently carries (StressAgent mental-break outputs). Surfaced
        # so every MCP client reads the cost of a hard life as a fact, not
        # a narrator flourish. Silent when none are carried.
        _psych = [t for t in prot.coping_traits if t in _PSYCH_COPING_BANDS]
        coping_clause = (
            f" Carrying: {', '.join(dict.fromkeys(_psych))}."
            if _psych else ""
        )

        # Leverage layer — buried vs exposed secrets + live hooks held
        # over the protagonist. Pure counts from world.secrets/hooks so
        # every MCP client sees the kompromat exposure as structured fact.
        # Silent when there's nothing to hide and no leverage in play.
        buried = sum(
            1 for s in world.secrets
            if s.subject_id == prot.id and not s.exposed
        )
        exposed = sum(
            1 for s in world.secrets
            if s.subject_id == prot.id and s.exposed
        )
        hooks_against = sum(1 for h in world.hooks if h.target_id == prot.id)
        if buried or exposed or hooks_against:
            parts: list[str] = []
            if buried:
                parts.append(f"{buried} buried")
            if exposed:
                parts.append(f"{exposed} exposed")
            if hooks_against:
                parts.append(f"{hooks_against} under leverage")
            secrets_clause = f" Secrets: {', '.join(parts)}."
        else:
            secrets_clause = ""

        # Aspiration arc — achieved count + the active (most-progressed,
        # unachieved) long-arc goal with its milestone fraction. Pure reads
        # from Character.aspirations so every MCP client sees the goal the
        # protagonist is chasing as structured fact. Silent before age 16
        # (no aspirations assigned yet).
        achieved_count = sum(1 for a in prot.aspirations if a.achieved)
        active = [a for a in prot.aspirations if not a.achieved]
        active.sort(key=lambda a: (-a.progress, a.id))
        asp_parts: list[str] = []
        if achieved_count:
            asp_parts.append(f"{achieved_count} achieved")
        if active:
            top = active[0]
            pct = int(round(top.progress * 100))
            asp_parts.append(f"pursuing {top.title} ({pct}%)")
        aspiration_clause = (
            f" Aspirations: {', '.join(asp_parts)}." if asp_parts else ""
        )

        # Lineage — one note on where the protagonist comes from, drawn
        # from the pre-simulated world history. Notable blood names the
        # ancestral archetype; otherwise the line reads as self-made.
        # Silent when a legacy save has no prehistory.
        lineage_clause = ""
        hist = world.world_history
        if hist is not None and hist.lineage_notability > 0.0:
            notable = next((a for a in hist.ancestry if a.notable), None)
            fig = None
            if notable is not None and notable.linked_figure_id is not None:
                fig = next(
                    (f for f in hist.figures if f.id == notable.linked_figure_id),
                    None,
                )
            if fig is not None:
                lineage_clause = f" Lineage: notable ({fig.archetype})."
            else:
                lineage_clause = " Lineage: notable."

        # Habituation — the dominant pattern of DEEDS (what they actually
        # did, from the ledger), surfaced once it's an established habit
        # (>= 3 acts). Independent of karma/intent — LLtQ honesty.
        behavior_clause = ""
        if prot.habituation:
            from aetherweave.agents.habituation_agent import dominant_habituation
            axis, count = dominant_habituation(prot.habituation)
            if axis != "none" and count >= 3:
                behavior_clause = f" Known for: {axis}."

        # Inner life — the register of the voice that has ruled the
        # protagonist from the inside the most years (the psyche ledger).
        inner_clause = ""
        if prot.psyche:
            from aetherweave.agents.inner_voice import dominant_psyche_register
            reg = dominant_psyche_register(prot.psyche)
            if reg != "none":
                inner_clause = f" Inner life: {reg}."

        coping_clause = (
            coping_clause + secrets_clause + aspiration_clause
            + lineage_clause + behavior_clause + inner_clause
        )

        prose = (
            f"At age {age}, {status_clause} {location_clause}; {occupation_clause}. "
            f"{partner_text}, {child_clause}. "
            f"Fame: {fame_band}; notoriety: {noto_band}; karma: {karma_band}. "
            f"Record: {crime_clause}. "
            f"Liquid wealth: {wealth_band}. "
            f"{religion_clause.capitalize()}; {mental_clause}; {mods_clause}. "
            f"{mood_clause.capitalize()}.{coping_clause}"
        )
        if len(prose) > 800:
            prose = prose[:797] + "..."
        return prose

    # ------------------------------------------------------------------
    # LLM narrator (Director-side intent → Narrator-side prose)
    # ------------------------------------------------------------------

    def narrate_with_llm(
        self,
        world: WorldState,
        year: int,
        events: list[Event],
        action: ActionIntent | None,
        *,
        llm: LLMClient | None = None,
        memory_agent: MemoryAgent | None = None,
    ) -> str:
        """Render the year's prose via an LLM narrator when one is wired in.

        Rules-first contract:
          * ``llm`` is ``None`` or a ``NullLLM`` → return
            :meth:`templated_narrate` output unchanged. This keeps
            existing tests and snapshots stable in the default config.
          * Real client → retrieve up to ``_NARRATOR_MEMORY_CAP`` ranked
            memories, call :meth:`NarratorClient.narrate`. On ANY
            exception (network, schema, budget) fall back to the
            templated path. The simulation never depends on the LLM.

        The retrieved-memory pool prefers the supplied ``memory_agent``
        argument over the weaver's bound ``self._memory`` so callers can
        pass a per-call agent (useful for tests and for any future
        narrator-only memory strategy).
        """
        if llm is None or isinstance(llm, NullLLM):
            return self.templated_narrate(world, year, events, action)

        agent = memory_agent if memory_agent is not None else self._memory

        # Re-order events so headline-priority ones land at the front of
        # the LLM payload — the model sees the authored major beat before
        # the agent-emitted filler. We pass the full list (not just the
        # top picks) so the LLM still has the year's context.
        ordered_events = _sort_events_by_priority(events) if events else events

        # Collect tag-query from this year's events (truncated). Empty
        # list when no events landed — recall_ranked handles that
        # gracefully (returns memories ranked by recency / importance).
        query_tags = [t for ev in ordered_events for t in ev.tags][:_NARRATOR_TAG_QUERY_CAP]
        retrieved: list[Memory] = []
        if agent is not None:
            # Perception channel: the year's narration recalls through the
            # protagonist's own fog, so a self-deluded narrator remembers
            # rosily. The truth ledger of memories is unchanged.
            from aetherweave.agents.fog_of_self import compute_self_fog

            retrieved = agent.recall_ranked(
                world,
                query_tags=query_tags or None,
                max_items=_NARRATOR_MEMORY_CAP,
                distortion=compute_self_fog(world.protagonist()),
            )

        narrator = NarratorClient(llm)
        try:
            prose = narrator.narrate(
                world=world,
                year=year,
                events=ordered_events,
                action=action,
                retrieved_memories=retrieved,
            )
        except Exception:
            return self.templated_narrate(world, year, events, action)

        if not prose or prose == NULL_STUB:
            return self.templated_narrate(world, year, events, action)
        return prose

    # ------------------------------------------------------------------
    # LLM passthrough
    # ------------------------------------------------------------------

    def llm_seasoning(
        self,
        text: str,
        world: WorldState,
        budget_remaining: float,
        client: LLMClient | None = None,
    ) -> str:
        """Optionally append a single 1-2 sentence LLM enhancement.

        Rules-first contract:
          * No client OR no remaining budget OR empty input → return
            ``text`` unchanged. This preserves the placeholder behavior
            the Director relied on before the real client existed.
          * Client present and budget > 0 → ask for one short flavor
            sentence; on ANY failure (stub response, exception, empty
            string) return the original text. The LLM is flavor only;
            stat-truth never depends on it.
        """
        if client is None or budget_remaining <= 0 or not text:
            return text

        # Tight prompt — the simulator narrative is already complete;
        # the LLM is only adding texture. Keep it short to respect the
        # per-life budget.
        prot = world.protagonist()
        try:
            extra = client.chat(
                [
                    {
                        "role": "system",
                        "content": (
                            "You add a single sentence of literary texture to a life-"
                            "simulator narrative. Keep it under 30 words. Do not "
                            "invent facts; only echo or reflect the existing paragraph."
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Character: {prot.name}.\n\nParagraph:\n{text}",
                    },
                ],
                max_tokens=80,
                temperature=0.7,
            )
        except Exception:
            return text

        if not extra or extra == NULL_STUB:
            return text
        extra = extra.strip()
        if not extra:
            return text
        # Ensure clean join: original text already ends with terminal
        # punctuation via _ensure_terminal; we just guarantee the
        # addition does too.
        if extra[-1] not in ".!?":
            extra += "."
        return f"{text} {extra}"

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    @staticmethod
    def _event_clause(events: list[Event]) -> str:
        """Render the year's events into a single sentence body.

        One event   → "the standout was: <description>"
        Two events  → "two things stood out: <title1>, and <title2>"
        Many events → "several threads came together: <title1>, <title2>, ..."

        Multi-event renderings dedup repeated titles so a year that
        fired the same templated event twice doesn't read as a verbatim
        echo (e.g. two new connections that happened to share a title).
        Single-event rendering uses ``description`` which is already
        unique per event, so no dedup is needed there.
        """
        if len(events) == 1:
            ev = events[0]
            desc = ev.description.strip().rstrip(".")
            return f"the standout was: {desc}"
        deduped = _dedup_titles_preserving_order([ev.title for ev in events])
        if len(deduped) == 1:
            # Collapse to the single-event prose so we don't open with
            # "two things stood out" and then list one title.
            return f"the standout was: {deduped[0]}"
        if len(deduped) == 2:
            return f"two things stood out: {deduped[0]}, and {deduped[1]}"
        titles = ", ".join(deduped[:-1])
        return f"several threads came together: {titles}, and {deduped[-1]}"

    # Only surface the inner-voice beat when the loudest voice clears this
    # bar — a meaningful interjection, not constant chatter.
    _VOICE_PROSE_FLOOR = 0.5

    def _inner_voice_sentence(self, world: WorldState, year: int) -> str | None:
        """Render the loudest inner voice as an interior interjection.

        Perception channel: the beat is summoned through the protagonist's
        own fog, so a self-deluded mind hears the flattering voices and the
        alarms (Dread, the Undertow) sink out of earshot. The psyche ledger
        (InnerVoiceAgent, fog=0) is unaffected.
        """
        from aetherweave.agents.fog_of_self import compute_self_fog
        from aetherweave.agents.inner_voice import _VOICE_LINES, annual_voice_sentence, rotate_line, summon_council

        if world.schema_version >= 2:
            known, receipt_sentence=annual_voice_sentence(world,year)
            if known:
                return receipt_sentence

        council = summon_council(
            world, year, fog=compute_self_fog(world.protagonist())
        )
        if not council:
            return None
        top = council[0]
        if top.intensity < self._VOICE_PROSE_FLOOR:
            return None
        # Rotate past any line this voice used in the recent window so a
        # long-dominant (or fog-concentrated) voice doesn't echo itself.
        if world.schema_version >= 2:
            # Backward-compatible pure preview for an old snapshot without a
            # matching annual receipt. The actual staged annual path records
            # its beat before narration; no read can consume that sequence.
            pool = _VOICE_LINES[top.voice_id][2]
            offset = stable_hash16(f"{world.seed}:{world.protagonist_id}:{top.voice_id}")
            line = pool[(year + offset) % len(pool)]
        else:
            line = rotate_line(world, year, top.voice_id, set(self._recent_voice_lines))
            self._recent_voice_lines.append(line.lower())
        # The line first, then the attribution — ends on a clean terminal
        # (the line's own punctuation sits inside the quotes).
        return f"“{line}” — {top.name}, from somewhere underneath."

    def _recall_sentence(self, world: WorldState, year: int) -> str | None:
        """Pull 1-2 memories from the MemoryAgent and weave them in.

        Returns None when:
          - no memory agent is wired in,
          - the agent has no prior memories to recall,
          - the only available memories are from the current year (we
            specifically want PRIOR context here, not echoes of what
            just happened),
          - every recallable memory is in the recent-recall deque (i.e.
            we already used it within the last few years and don't want
            to repeat it verbatim).

        Window is narrower than the prior 15-year span (now 8) so old
        career events stop pulling forward indefinitely. The
        ``_recent_recalls`` deque additionally suppresses verbatim
        echoes across consecutive ticks — same memory text won't
        resurface for ~6 years even if it remains the highest-salience
        prior. The deque normalizes by lowercased short-recall text so
        cosmetic punctuation drift doesn't fool the dedup.
        """
        if self._memory is None:
            return None
        # Recall a few candidates beyond the headline two so the dedup
        # filter has room to pick a fresh pair when the top is already
        # in the recent deque.
        recalled = self._memory.recall(world, max_items=8, recency_window=8)
        prior = [m for m in recalled if m.year < year]
        if not prior:
            return None

        def _key(memory: Memory) -> str:
            return _short_recall(memory).lower()

        if world.schema_version >= 2:
            # Rotate ranked actual memories by the saved game year, not a
            # transient deque. Keep distinct text and a bounded candidate set.
            distinct = []
            seen = set()
            for memory in prior:
                key = _key(memory)
                if key not in seen:
                    seen.add(key)
                    distinct.append(memory)
            offset = (year + stable_hash16(f"{world.seed}:{world.protagonist_id}:recall")) % len(distinct)
            picks = (distinct[offset:] + distinct[:offset])[:2]
            # The "earlier still" template requires chronological ordering.
            picks.sort(key=lambda m: m.year, reverse=True)
            if len(picks) == 1:
                return f"The shadow of {year - picks[0].year} year(s) ago still moved them — {_short_recall(picks[0])}."
            connector = "and earlier still" if picks[1].year < picks[0].year else "and also"
            return (
                f"Older threads kept tugging: {_short_recall(picks[0])}, "
                f"{connector}, {_short_recall(picks[1])}."
            )
        fresh = [m for m in prior if _key(m) not in self._recent_recalls]
        # If everything was recently recalled, fall back to the freshest
        # by year so we still produce some narrative — but only one
        # pick, and skip the "older threads" framing that requires two
        # distinct threads.
        if not fresh:
            picks = [prior[0]]
        else:
            picks = fresh[:2]
        for pick in picks:
            self._recent_recalls.append(_key(pick))
        if len(picks) == 1:
            return f"The shadow of {year - picks[0].year} year(s) ago still moved them — {_short_recall(picks[0])}."
        return (
            f"Older threads kept tugging: {_short_recall(picks[0])}, "
            f"and earlier still, {_short_recall(picks[1])}."
        )


# ----------------------------------------------------------------------
# Module-level helpers
# ----------------------------------------------------------------------


def era_year_range(
    birth_year: int,
    end_year: int,
    era_key: str,
) -> tuple[int, int]:
    """Convert an era key (e.g. "youth") to absolute (start, end) years.

    Closed-lower / open-upper on the year domain. Twilight (no upper
    age bound) clamps to ``end_year + 1`` so callers can use the same
    half-open scan loop for every era.
    """
    for key, lo, hi in ERA_BOUNDS:
        if key != era_key:
            continue
        start = birth_year + lo
        if hi is None:
            end = end_year + 1
        else:
            end = birth_year + hi
        # Clamp against the actual lifespan so a short life doesn't
        # produce ranges that extend past death_year.
        start = max(birth_year, min(start, end_year + 1))
        end = max(start, min(end, end_year + 1))
        return start, end
    raise ValueError(f"unknown era key: {era_key!r}")


def _chapter_event_clause(events: list[Event]) -> str:
    """Render the year-bucketed events for one era into a single sentence.

    Picks at most three event titles so a noisy era doesn't blow the
    sentence length. Empty input would be a contract violation — the
    caller only invokes this when ``events`` is non-empty.

    Titles are deduped (order preserved, first occurrence wins) before
    the cap is applied so an era with five copies of the same templated
    title doesn't render as a stutter — the era summary should show
    three *distinct* threads when available.
    """
    milestones = [ev for ev in events if ev.category != "decision"] or events
    deduped = _dedup_titles_preserving_order([ev.title for ev in milestones])
    titles = deduped[:3]
    if len(titles) == 1:
        return f"The chapter turned on one event: {titles[0]}"
    if len(titles) == 2:
        return f"Two threads carried it: {titles[0]}, and {titles[1]}"
    return (
        f"Several threads carried it: {titles[0]}, {titles[1]}, and {titles[2]}"
    )


def _chapter_closing(events: list[Event]) -> str:
    """A short closing sentence that registers the era's mood and scale."""
    count = len(events)
    # Net valence proxy: sum of (performance - stress) impacts. Cheap and
    # doesn't require importing the memory agent's valence table here.
    score = 0.0
    for ev in events:
        score += float(ev.impacts.get("performance_score", 0.0))
        score -= float(ev.impacts.get("stress_load", 0.0))
    tone = "bright" if score > 0.4 else "heavy" if score < -0.4 else "mixed"
    if count >= 5:
        return f"On balance the chapter was crowded and {tone}."
    return f"On balance the chapter was {tone}."


def _pick_opener(year: int) -> str:
    """Deterministic opener selection so the same year always reads the
    same way, but consecutive years cycle.
    """
    return _OPENERS[year % len(_OPENERS)]


def _pick_quiet(year: int) -> str:
    return _QUIET_REFLECTIONS[year % len(_QUIET_REFLECTIONS)]


# Tag families used by priority scoring. Matches the canonical tags
# emitted by the action classifier (``authored``) and by agent ribbons
# (``achievement``, ``milestone``, ``ribbon``). Kept module-level so
# tests can import and assert against the same source of truth.
_AUTHORED_TAG = "authored"
_RIBBON_TAGS: frozenset[str] = frozenset({"achievement", "milestone", "ribbon"})
_CAREER_PROMO_FIRE_TAGS: frozenset[str] = frozenset({"promo", "fire"})
_HIGH_PRIORITY_AUTHORED_CATEGORIES: frozenset[str] = frozenset({"chaos", "health", "family"})


def _event_priority(event: Event) -> int:
    """Score one event for headline selection. Higher beats lower.

    The ladder mirrors the operator directive: an authored major-impact
    event (authored + chaos/health/family + ripple_horizon >= 4) always
    wins over agent-emitted filler like "Steady year in academia". A
    quiet authored beat (e.g. category=decision, ripple_horizon=0) drops
    below explicit ribbon/achievement events so the year's headline
    isn't hijacked by a low-impact authored gesture.
    """
    tags = set(event.tags)
    is_authored = _AUTHORED_TAG in tags
    cat = event.category
    horizon = event.ripple_horizon

    if is_authored and cat in _HIGH_PRIORITY_AUTHORED_CATEGORIES and horizon >= 4:
        return 100
    if is_authored and horizon >= 2:
        return 80
    if is_authored:
        return 60
    if tags & _RIBBON_TAGS:
        return 50
    if cat in ("chaos", "health") and horizon >= 3:
        return 40
    if cat == "career" and (tags & _CAREER_PROMO_FIRE_TAGS):
        return 30
    return 10


def _impact_magnitude(event: Event) -> float:
    """Absolute magnitude across the event's impact dictionary.

    Used as a tiebreaker after priority — an event with bigger stat
    swings outranks a same-priority event with no measurable impact.
    """
    return sum(abs(float(v)) for v in event.impacts.values())


def _sort_events_by_priority(events: list[Event]) -> list[Event]:
    """Return ``events`` ordered by (priority desc, impact magnitude desc).

    Ties on both keys preserve the caller's original ordering — the
    list slicing below relies on Python's stable sort to keep that
    contract.
    """
    indexed = list(enumerate(events))
    indexed.sort(
        key=lambda iev: (
            -_event_priority(iev[1]),
            -_impact_magnitude(iev[1]),
            iev[0],
        )
    )
    return [ev for _, ev in indexed]


def _pick_headline_events(events: list[Event], limit: int = 2) -> list[Event]:
    """Pick the top ``limit`` events for headline rendering.

    Used by both the per-year ``templated_narrate`` body sentence and
    (indirectly via ``_sort_events_by_priority``) by the LLM payload.
    """
    if not events:
        return []
    return _sort_events_by_priority(events)[:limit]


def _short_recall(memory: Memory) -> str:
    """Compress a Memory into a fragment fit for inline narration.

    We strip the bracketed category prefix the memory agent writes
    (``"[career] Title. Description"``) so the recall reads as plain
    English rather than a log dump.
    """
    text = memory.text
    if text.startswith("["):
        # Strip leading "[category] " — find the closing bracket+space.
        close = text.find("] ")
        if close != -1:
            text = text[close + 2 :]
    # Drop trailing punctuation so the surrounding sentence punctuates
    # cleanly via _ensure_terminal.
    return text.rstrip(".").strip()


def _ensure_terminal(sentence: str) -> str:
    """Guarantee a sentence ends in . / ! / ? for clean joining."""
    if not sentence:
        return sentence
    if sentence[-1] in ".!?":
        return sentence
    return sentence + "."


def _canonical_partner_name(world: WorldState) -> str | None:
    """Return the protagonist's current partner display name from graph
    state, or None when no unended romantic_start edge exists.

    Current journeys take precedence over legacy graph markers. Mirrors
    the family agent's _current_partner_id rule so the canonical prose
    agrees with the structural truth used by every other agent.
    """
    from aetherweave.models.family import FamilyTree, excludes_romance

    pid = world.protagonist_id
    j = world.relationship_journey
    if j is not None and j.protagonist_id == pid and j.status in {"dating", "committed"}:
        from aetherweave.simulation.personal_contracts import partner_id
        current=partner_id(world,pid)
        return world.characters[current].name if current else None
    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    for (a, b), rel in world.graph.edges.items():
        if a != pid or excludes_romance(world.graph, tree, a, b):
            continue
        kinds = [str(h.get("kind", "")) for h in rel.history]
        if "romantic_start" in kinds and "romantic_end" not in kinds:
            partner = world.characters.get(b)
            return partner.name if partner is not None else None
    return None


def _canonical_child_count(world: WorldState) -> int:
    """Living direct children counted from graph parent_child edges."""
    from aetherweave.models.family import FamilyTree

    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    return sum(world.characters[cid].death_year is None
               for cid in tree.children_of(world.protagonist_id) if cid in world.characters)


def _fame_band(score: float) -> str:
    if score >= 0.6:
        return "famous"
    if score >= 0.2:
        return "local figure"
    return "unknown"


def _notoriety_band(score: float) -> str:
    if score >= 0.4:
        return "notorious"
    if score >= 0.1:
        return "known to the law"
    return "unknown"


def _karma_band(karma: float) -> str:
    if karma >= 50:
        return "saintly"
    if karma >= 15:
        return "kind"
    if karma > -15:
        return "neutral"
    if karma > -50:
        return "troubled"
    return "monstrous"


def _wealth_band(liquid: float) -> str:
    if liquid >= 1_000_000:
        return "wealthy"
    if liquid >= 100_000:
        return "comfortable"
    if liquid >= 10_000:
        return "modest"
    if liquid > 0:
        return "scraping"
    return "broke"


def _dedup_titles_preserving_order(titles: list[str]) -> list[str]:
    """Drop duplicates from a list of event titles, keeping the first
    occurrence's position.

    Used by both the per-year ``_event_clause`` and the per-era
    ``_chapter_event_clause`` to prevent stutter when the simulation
    emits multiple events sharing a templated title (e.g. two
    new-tie events in one year, or several across a childhood era).
    """
    seen: set[str] = set()
    out: list[str] = []
    for t in titles:
        if t in seen:
            continue
        seen.add(t)
        out.append(t)
    return out


class NarratorClient:
    """Thin wrapper that turns Storyteller-shaped intent into prose.

    Stateless wrapper over any ``LLMClient`` (Null or real). The split
    is deliberate: the Director's storyteller is the source of truth
    for what HAPPENED (events, action, retrieved memories); this client
    only renders it.

    The prompt is fixed at construction-time via
    :func:`get_narrator_system_prompt` so tests can replay against a
    stable template, and the OCEAN slot is filled in per-call from the
    protagonist's current :meth:`TraitVector.to_ocean_unit`.
    """

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    def narrate(
        self,
        *,
        world: WorldState,
        year: int,
        events: list[Event],
        action: ActionIntent | None,
        retrieved_memories: list[Memory],
    ) -> str:
        """Build prompt, call the LLM, return a single paragraph.

        Output is post-truncated at :data:`_NARRATOR_OUTPUT_CAP` chars so
        a model ignoring the prompt's soft cap can't break the UI.
        Returns the raw LLM reply (stripped + truncated). The caller is
        responsible for falling back to templated prose on stub /
        exception — this class never silently substitutes.
        """
        ocean = world.protagonist().traits.to_ocean_unit()
        ocean_str = (
            f"({ocean[0]:.2f}, {ocean[1]:.2f}, {ocean[2]:.2f}, "
            f"{ocean[3]:.2f}, {ocean[4]:.2f})"
        )
        system = get_narrator_system_prompt().format(ocean=ocean_str)
        user = _build_user_payload(world, year, events, action, retrieved_memories)
        reply = self._llm.chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=256,
            temperature=0.7,
        )
        if not reply:
            return ""
        reply = reply.strip()
        if len(reply) > _NARRATOR_OUTPUT_CAP:
            # Truncate at the last sentence boundary inside the cap when
            # possible so the prose doesn't end mid-clause; otherwise a
            # hard cut + ellipsis is fine.
            head = reply[:_NARRATOR_OUTPUT_CAP]
            for terminator in (". ", "! ", "? "):
                idx = head.rfind(terminator)
                if idx >= _NARRATOR_OUTPUT_CAP // 2:
                    return head[: idx + 1].strip()
            reply = head.rstrip() + "..."
        return reply


def _build_user_payload(
    world: WorldState,
    year: int,
    events: list[Event],
    action: ActionIntent | None,
    retrieved_memories: list[Memory],
) -> str:
    """Serialise the year's structured data for the narrator's user message.

    JSON-shaped so the LLM has unambiguous boundaries between facts
    (the simulation's authoritative state) and the prose request. Only
    the fields the narrator actually needs are included — name, age,
    vitality, the event triples, the optional action, and a compact
    memory list — keeping the prompt small.
    """
    prot = world.protagonist()
    payload = {
        "year": year,
        "protagonist": {
            "name": prot.name,
            "age": year - prot.birth_year,
            "vitality": round(prot.health.vitality, 1),
        },
        "events": [
            {
                "title": ev.title,
                "valence": _quick_valence(ev),
                "tags": list(ev.tags),
            }
            for ev in events
        ],
        "action": (
            {
                "category": action.category,
                "description": action.description,
                "intensity": action.intensity,
            }
            if action is not None
            else None
        ),
        "retrieved_memories": [
            {
                "year": m.year,
                "text": m.text,
                "tags": list(m.tags),
            }
            for m in retrieved_memories
        ],
    }
    return (
        "Render this year as one fluent paragraph. The JSON below is the "
        "authoritative simulation state — do not invent anything outside "
        "it:\n\n" + json.dumps(payload, ensure_ascii=False)
    )


def _quick_valence(ev: Event) -> float:
    """Cheap proxy for event valence used in the narrator payload.

    The memory agent owns the canonical tag-valence table, but importing
    it here would couple the weaver to that module's internals. The
    narrator only needs a rough sign-and-magnitude hint to colour the
    prose, so we derive it from the event's existing impact dictionary
    (performance - stress) clamped to [-1, 1].
    """
    perf = float(ev.impacts.get("performance_score", 0.0))
    stress = float(ev.impacts.get("stress_load", 0.0))
    raw = perf - stress
    if raw > 1.0:
        return 1.0
    if raw < -1.0:
        return -1.0
    return round(raw, 2)


__all__ = [
    "NarrativeWeaver",
    "NarratorClient",
    "ERA_BOUNDS",
    "ERA_LABELS",
    "era_year_range",
]
