"""Tests for the author-mode action classifier + karma physics.

The classifier turns free-text into a ClassifiedAction with severity,
moral valence (karma_delta), domain, and concrete world mutations.
``author_event`` then applies the mutations + appends an Event +
updates Character.karma.
"""
from __future__ import annotations

import pytest

from aetherweave.models import Character, TraitVector, WorldState
from aetherweave.simulation.action_classifier import (
    SEVERITY_CATASTROPHIC,
    SEVERITY_MAJOR,
    SEVERITY_MODERATE,
    classify_action,
    severity_label,
)


def _solo(seed: int = 1) -> WorldState:
    prot = Character(
        id=f"prot_{seed}",
        name="Test",
        birth_year=1990,
        is_protagonist=True,
        traits=TraitVector(),
    )
    return WorldState(
        seed=seed,
        current_year=2020,
        protagonist_id=prot.id,
        characters={prot.id: prot},
    )


# ----- catastrophic / death -----------------------------------------------


def test_self_death_kills_protagonist() -> None:
    ws = _solo()
    classified = classify_action("I die in a car crash", ws)
    classified.apply_mutations(ws)
    assert classified.severity == SEVERITY_CATASTROPHIC
    assert ws.protagonist().death_year == ws.current_year
    assert "death" in classified.tags


def test_murder_records_crime_drags_karma() -> None:
    ws = _solo(seed=2)
    classified = classify_action("I murder a man behind the bar", ws)
    classified.apply_mutations(ws)
    assert classified.severity == SEVERITY_CATASTROPHIC
    assert classified.karma_delta <= -30.0
    assert ws.protagonist().criminal_history[0].kind == "murder"
    assert "haunted" in ws.protagonist().coping_traits


# ----- crime --------------------------------------------------------------


def test_robbery_takes_money_and_records_crime() -> None:
    ws = _solo(seed=3)
    before = ws.protagonist().finances.liquid_savings
    classified = classify_action("rob a bank for the rent", ws)
    classified.apply_mutations(ws)
    assert ws.protagonist().finances.liquid_savings > before
    assert ws.protagonist().criminal_history[0].kind == "robbery"
    assert classified.karma_delta < 0


def test_fraud_pulls_more_money_than_robbery() -> None:
    ws_a = _solo(seed=4)
    ws_b = _solo(seed=5)
    classify_action("rob a bank", ws_a).apply_mutations(ws_a)
    classify_action("embezzlement at the firm", ws_b).apply_mutations(ws_b)
    assert ws_b.protagonist().finances.liquid_savings > ws_a.protagonist().finances.liquid_savings


# ----- positive virtue ----------------------------------------------------


def test_rescue_grants_positive_karma_and_fame() -> None:
    ws = _solo(seed=6)
    before_fame = ws.protagonist().fame_score
    classified = classify_action("save a life pulling a kid from a frozen pond", ws)
    classified.apply_mutations(ws)
    assert classified.karma_delta >= 15.0
    assert ws.protagonist().fame_score > before_fame


def test_charity_spends_money_and_grants_positive_karma() -> None:
    ws = _solo(seed=7)
    ws.protagonist().finances.liquid_savings = 100_000.0
    before = ws.protagonist().finances.liquid_savings
    classified = classify_action("donate to charity for the new shelter", ws)
    classified.apply_mutations(ws)
    assert ws.protagonist().finances.liquid_savings < before
    assert classified.karma_delta >= 5.0


# ----- life events --------------------------------------------------------


def test_move_classifies_as_decision_and_changes_location() -> None:
    ws = _solo(seed=8)
    classified = classify_action("move to Antarctica for the open sky", ws)
    classified.apply_mutations(ws)
    assert classified.category == "decision"
    assert classified.ripple_horizon == 0  # decisions never ripple
    assert ws.protagonist().location_id != "hometown"


def test_lottery_dumps_money_and_fame_in_at_once() -> None:
    ws = _solo(seed=9)
    before_money = ws.protagonist().finances.liquid_savings
    before_fame = ws.protagonist().fame_score
    classify_action("win the lottery — six numbers", ws).apply_mutations(ws)
    assert ws.protagonist().finances.liquid_savings >= before_money + 1_000_000.0
    assert ws.protagonist().fame_score > before_fame


# ----- catch-all ----------------------------------------------------------


def test_long_tail_text_still_classified() -> None:
    ws = _solo(seed=10)
    classified = classify_action(
        "spend the afternoon arranging my collection of bottle caps",
        ws,
    )
    assert classified.severity == SEVERITY_MODERATE
    assert "freeform" in classified.tags
    # No mutations expected — vague text doesn't author world state.
    assert classified.mutations == []


def test_severity_labels() -> None:
    assert severity_label(SEVERITY_CATASTROPHIC) == "catastrophic"
    assert severity_label(SEVERITY_MAJOR) == "major"
    assert severity_label(SEVERITY_MODERATE) == "moderate"


# --------------------------------------------------------------------- #
# Verb-conjugation + narrative-phrasing coverage.                       #
#                                                                       #
# The original pattern set only matched the canonical infinitive forms  #
# ("rob a bank", "donate to charity", "become a senator"). Real prose   #
# uses third-person, past-tense, and idiomatic constructions, which     #
# fell through to the catch-all. Each test below pins a real-world      #
# phrasing the user reported the classifier missed.                     #
# --------------------------------------------------------------------- #


def test_robs_the_russian_mob_classifies_as_robbery() -> None:
    ws = _solo(seed=101)
    classified = classify_action(
        "Marie robs the Russian mob of one billion dollars and gets caught",
        ws,
    )
    assert "robbery" in classified.tags or "crime" in classified.tags
    assert classified.severity in (SEVERITY_MAJOR, SEVERITY_CATASTROPHIC)
    assert classified.karma_delta <= -10


def test_kills_third_person_fires_murder() -> None:
    ws = _solo(seed=102)
    classified = classify_action("she kills her boss in the parking lot", ws)
    assert "murder" in classified.tags
    assert classified.severity == SEVERITY_CATASTROPHIC


def test_beats_up_neighbor_fires_assault() -> None:
    ws = _solo(seed=103)
    classified = classify_action("he beats up his neighbor", ws)
    assert "assault" in classified.tags
    assert classified.severity == SEVERITY_MAJOR


def test_cheat_on_their_partner_fires_relationships_adult() -> None:
    ws = _solo(seed=104)
    classified = classify_action(
        "they cheat on their partner with the babysitter",
        ws,
    )
    # Must land in the relationships_adult catalog, not the catch-all.
    assert "relationships_adult" in classified.tags
    assert "freeform" not in classified.tags


def test_becomes_a_senator_fires_career_or_civic() -> None:
    ws = _solo(seed=105)
    classified = classify_action("she becomes a senator", ws)
    # Either career_path or civic_politics is acceptable — both legitimately
    # claim this milestone. The point is: not the catch-all.
    assert "career_path" in classified.tags or "civic_politics" in classified.tags
    assert "freeform" not in classified.tags


def test_saves_child_fires_rescue() -> None:
    ws = _solo(seed=106)
    classified = classify_action("he saves a child from a burning car", ws)
    assert "heroism" in classified.tags
    assert classified.karma_delta > 0


def test_donates_million_fires_charity() -> None:
    ws = _solo(seed=107)
    ws.protagonist().finances.liquid_savings = 5_000_000.0
    classified = classify_action(
        "she donates a million dollars to the shelter",
        ws,
    )
    assert "charity" in classified.tags
    assert classified.karma_delta > 0


def test_heist_netted_fires_robbery() -> None:
    ws = _solo(seed=108)
    classified = classify_action("the heist netted them half a million", ws)
    assert "robbery" in classified.tags or "crime" in classified.tags
    assert classified.karma_delta < 0


# --------------------------------------------------------------------- #
# Prose overrides — caught flag, sentence years, money amount.          #
#                                                                       #
# The same description that classifies into a crime pattern also writes #
# the right finance delta and the right caught flag. These tests pin    #
# that prose-driven contract end-to-end through apply_mutations.        #
# --------------------------------------------------------------------- #


def test_robbery_prose_caught_and_sentenced_writes_record() -> None:
    ws = _solo(seed=201)
    before = ws.protagonist().finances.liquid_savings
    classified = classify_action(
        "rob a bank of $500K and get caught, sentenced to 10 years",
        ws,
    )
    classified.apply_mutations(ws)
    record = ws.protagonist().criminal_history[-1]
    assert record.caught is True
    assert record.sentence_years == 10
    # WHY: caught robbery triggers 30% civil-forfeiture seizure on top of
    # the $500K deposit, so the net delta lands at $500K * 0.7 = $350K.
    delta = ws.protagonist().finances.liquid_savings - before
    assert 349_000.0 <= delta <= 351_000.0


def test_robbery_prose_got_away_clean_no_sentence() -> None:
    ws = _solo(seed=202)
    before = ws.protagonist().finances.liquid_savings
    classified = classify_action(
        "rob a bank of $500K and got away clean",
        ws,
    )
    classified.apply_mutations(ws)
    record = ws.protagonist().criminal_history[-1]
    assert record.caught is False
    assert record.sentence_years == 0
    delta = ws.protagonist().finances.liquid_savings - before
    assert 499_000.0 <= delta <= 501_000.0


def test_robbery_prose_billion_dollars_drives_finance_delta() -> None:
    ws = _solo(seed=203)
    before = ws.protagonist().finances.liquid_savings
    classified = classify_action(
        "Marie robs the Russian mob of one billion dollars",
        ws,
    )
    classified.apply_mutations(ws)
    delta = ws.protagonist().finances.liquid_savings - before
    # The authored magnitude should land $1B, not the default $75K.
    assert 999_000_000.0 <= delta <= 1_001_000_000.0


def test_murder_prose_caught_life_sentence_clamps_to_50() -> None:
    ws = _solo(seed=204)
    classified = classify_action(
        "murder my husband and get caught, sentenced to life",
        ws,
    )
    classified.apply_mutations(ws)
    record = ws.protagonist().criminal_history[-1]
    assert record.kind == "murder"
    assert record.caught is True
    # Life parses to 99; CrimeRecord caps sentence_years at 50, so the
    # value clamps to 50 — the test contract is "at least 50 years".
    assert record.sentence_years >= 50



def test_benign_photography_is_not_a_murder_classification():
    action = classify_action("I shot a photograph", _solo())
    assert "murder" not in action.tags
    assert not action.mutations
