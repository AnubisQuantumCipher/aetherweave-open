"""Tests for the magnitude / quantity / duration parser.

Covers the three public helpers (``parse_money``, ``parse_duration_years``,
``parse_count``) across the catalog of shapes authored prose realistically
contains: $-prefixed numerics, spelled-out word + multiplier, fractional
qualifiers ("half a million"), bare comma-grouped integers, sentence
durations including "life", and counted-noun phrases.
"""
from __future__ import annotations

from aetherweave.simulation.magnitude import (
    parse_count,
    parse_duration_years,
    parse_money,
)


# ---------------------------------------------------------------------- #
# parse_money                                                            #
# ---------------------------------------------------------------------- #


def test_parse_money_dollar_k_suffix() -> None:
    assert parse_money("$500K") == 500_000.0


def test_parse_money_word_one_billion() -> None:
    assert parse_money("one billion dollars") == 1_000_000_000.0


def test_parse_money_fractional_half_million() -> None:
    assert parse_money("half a million bucks") == 500_000.0


def test_parse_money_none_when_no_match() -> None:
    assert parse_money("she had no money") is None


def test_parse_money_dollar_decimal_m() -> None:
    assert parse_money("$2.5M payout") == 2_500_000.0


def test_parse_money_grand() -> None:
    assert parse_money("500 grand") == 500_000.0


def test_parse_money_comma_grouped_no_dollar() -> None:
    # Bare 1,000,000 should still resolve.
    assert parse_money("she walked away with 1,000,000 in cash") == 1_000_000.0


def test_parse_money_word_ten_million() -> None:
    assert parse_money("ten million dollars") == 10_000_000.0


def test_parse_money_a_hundred_grand() -> None:
    assert parse_money("a hundred grand") == 100_000.0


def test_parse_money_dollar_b_suffix() -> None:
    assert parse_money("$1B exit") == 1_000_000_000.0


def test_parse_money_decimal_numeric_word() -> None:
    assert parse_money("1.5 million in the bank") == 1_500_000.0


def test_parse_money_quarter_million() -> None:
    assert parse_money("quarter million bucks") == 250_000.0


def test_parse_money_first_match_wins() -> None:
    # Two amounts; first textual one wins.
    assert parse_money("got $100 then later $500K") == 100.0


def test_parse_money_empty_string() -> None:
    assert parse_money("") is None


# ---------------------------------------------------------------------- #
# parse_duration_years                                                   #
# ---------------------------------------------------------------------- #


def test_parse_duration_years_word_ten() -> None:
    assert parse_duration_years("sentenced to ten years") == 10


def test_parse_duration_years_numeric_five() -> None:
    assert parse_duration_years("5 year sentence") == 5


def test_parse_duration_years_a_decade() -> None:
    assert parse_duration_years("a decade behind bars") == 10


def test_parse_duration_years_life_sentence() -> None:
    assert parse_duration_years("life sentence") == 99


def test_parse_duration_years_hyphenated() -> None:
    assert parse_duration_years("a 20-year stint") == 20


def test_parse_duration_years_two_decades() -> None:
    assert parse_duration_years("two decades behind bars") == 20


def test_parse_duration_years_none() -> None:
    assert parse_duration_years("she walked free") is None


def test_parse_duration_years_empty() -> None:
    assert parse_duration_years("") is None


# ---------------------------------------------------------------------- #
# parse_count                                                            #
# ---------------------------------------------------------------------- #


def test_parse_count_word_six_kids() -> None:
    assert parse_count("she had six kids", units=["kids", "children"]) == 6


def test_parse_count_digit_two_cars() -> None:
    assert parse_count("two cars", units=["cars"]) == 2


def test_parse_count_no_match() -> None:
    assert parse_count("she had a dog", units=["kids", "children"]) is None


def test_parse_count_digit_form() -> None:
    assert parse_count("12 followers", units=["followers"]) == 12


def test_parse_count_synonym_units() -> None:
    # Either of the listed units should hit.
    assert parse_count("three children", units=["kids", "children"]) == 3


def test_parse_count_empty_text() -> None:
    assert parse_count("", units=["kids"]) is None


def test_parse_count_empty_units() -> None:
    assert parse_count("six kids", units=[]) is None
