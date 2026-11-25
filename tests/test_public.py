"""Public smoke tests for Cache-Control handling."""

from __future__ import annotations

from cachectl import merge, parse


def test_quoted_commas_do_not_split_directives() -> None:
    assert parse('private="a, b"') == {"private": '"a, b"'}


def test_duplicate_directives_keep_the_first_value() -> None:
    assert parse("max-age=60, max-age=30") == {"max-age": "60"}


def test_directive_names_are_folded_to_lowercase() -> None:
    assert parse("NO-STORE") == {"no-store": None}


def test_merging_takes_the_smallest_lifetime() -> None:
    assert merge("max-age=600", "max-age=60") == {"max-age": "60"}


def test_merging_keeps_values_from_the_first_segment() -> None:
    assert merge("stale-while-revalidate=60", "stale-while-revalidate=30") == {
        "stale-while-revalidate": "60"
    }