"""#3783: only rank 1 (and tied winners) get the crown in the share text."""

from __future__ import annotations

from types import SimpleNamespace

from custom_components.beatify.game.share import build_share_data


def _player(name: str, score: int) -> SimpleNamespace:
    return SimpleNamespace(
        name=name,
        score=score,
        round_results=["exact", "missed"],
        best_streak=1,
        bets_won=0,
        bets_placed=0,
        collection=[],
    )


def _grids(*players: SimpleNamespace) -> dict[str, str]:
    state = SimpleNamespace(
        playlists=["70s-hits.json"],
        round=2,
        players={p.name: p for p in players},
    )
    return build_share_data(state)["emoji_grids"]


def test_rank_one_gets_crown_rank_two_does_not() -> None:
    grids = _grids(_player("Second", 245), _player("Backend", 110))
    assert "👑 Second: 245pts" in grids["Second"]
    assert "👑" not in grids["Backend"]
    assert "🎮 Backend: 110pts" in grids["Backend"]


def test_tied_winners_both_get_crown() -> None:
    grids = _grids(_player("A", 100), _player("B", 100), _player("C", 40))
    assert "👑 A: 100pts" in grids["A"]
    assert "👑 B: 100pts" in grids["B"]
    assert "👑" not in grids["C"]
