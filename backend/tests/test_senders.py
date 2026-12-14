import pytest

from app.senders import best_match, match_rank, normalize_sender


@pytest.mark.parametrize(
    ("sender", "pattern", "matches"),
    [
        ("bank@test.example.com", "bank@test.example.com", True),
        ("Bank Test <BANK@Test.Example.com>", "bank@test.example.com", True),
        ("other@test.example.com", "bank@test.example.com", False),
        ("bank@test.example.com", "test.example.com", True),
        ("info@mail.test.example.com", "test.example.com", True),
        ("info@nottest.example.com", "test.example.com", False),
        ("BCA", "bca", True),
        ("BCA", "bca.co.id", False),
        ("bca", "BCA ", True),
        (None, "bca", False),
        ("bca", None, False),
    ],
)
def test_match_rules(sender, pattern, matches):
    assert (match_rank(sender, pattern) is not None) is matches


def test_display_name_form():
    assert normalize_sender(' "Bank" <a@b.c> ') == "a@b.c"


def test_most_specific_wins():
    candidates = [
        ("domain", "example.com"),
        ("sub", "test.example.com"),
        ("exact", "a@test.example.com"),
    ]
    assert best_match("a@test.example.com", candidates) == "exact"
    assert best_match("b@test.example.com", candidates) == "sub"
    assert best_match("b@x.example.com", candidates) == "domain"
    assert best_match("b@elsewhere.com", candidates) is None
