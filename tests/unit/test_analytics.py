"""Tests for Beatify analytics storage (custom_components/beatify/analytics.py)."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.analytics import (
    ERROR_SAVE_DEBOUNCE_SECONDS,
    MAX_DETAILED_RECORDS,
    MAX_ERROR_RECORDS,
    PRUNE_INTERVAL,
    RETENTION_DAYS,
    AnalyticsStorage,
    GameRecord,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mock_hass() -> MagicMock:
    """Create a mock hass instance suitable for AnalyticsStorage."""
    hass = MagicMock()
    hass.config.path.return_value = "/tmp/test_beatify/analytics.json"
    hass.async_add_executor_job = AsyncMock(side_effect=lambda fn, *args: fn(*args))
    return hass


def _make_game_record(
    *,
    game_id: str = "game-1",
    ended_at: int | None = None,
    player_count: int = 4,
    rounds_played: int = 5,
    average_score: float = 75.0,
    difficulty: str = "normal",
    error_count: int = 0,
    streak_3_count: int = 0,
    streak_5_count: int = 0,
    streak_10_count: int = 0,
    total_bets: int = 0,
    bets_won: int = 0,
    playlist_names: list[str] | None = None,
) -> GameRecord:
    """Build a GameRecord with sensible defaults."""
    now = ended_at or int(time.time())
    return {
        "game_id": game_id,
        "started_at": now - 600,
        "ended_at": now,
        "duration_seconds": 600,
        "player_count": player_count,
        "playlist_names": playlist_names or ["pop-hits"],
        "rounds_played": rounds_played,
        "average_score": average_score,
        "difficulty": difficulty,
        "error_count": error_count,
        "streak_3_count": streak_3_count,
        "streak_5_count": streak_5_count,
        "streak_10_count": streak_10_count,
        "total_bets": total_bets,
        "bets_won": bets_won,
    }


# ---------------------------------------------------------------------------
# TestEmptyData
# ---------------------------------------------------------------------------


class TestEmptyData:
    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)

    def test_returns_correct_structure(self):
        data = self.storage._empty_data()
        assert data["version"] == 1
        assert data["games"] == []
        assert data["errors"] == []
        assert data["monthly_summaries"] == []

    def test_returns_new_instance_each_call(self):
        a = self.storage._empty_data()
        b = self.storage._empty_data()
        assert a is not b
        assert a["games"] is not b["games"]


# ---------------------------------------------------------------------------
# TestAddGame
# ---------------------------------------------------------------------------


class TestAddGame:
    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)

    @pytest.mark.asyncio
    async def test_appends_game_record(self):
        record = _make_game_record()
        with patch.object(self.storage, "schedule_save"):
            await self.storage.add_game(record)
        assert len(self.storage._data["games"]) == 1
        assert self.storage._data["games"][0]["game_id"] == "game-1"

    @pytest.mark.asyncio
    async def test_multiple_games_appended(self):
        with patch.object(self.storage, "schedule_save"):
            for i in range(3):
                await self.storage.add_game(_make_game_record(game_id=f"game-{i}"))
        assert len(self.storage._data["games"]) == 3

    @pytest.mark.asyncio
    async def test_calls_schedule_save(self):
        with patch.object(self.storage, "schedule_save") as mock_save:
            await self.storage.add_game(_make_game_record())
        mock_save.assert_called_once()

    @pytest.mark.asyncio
    async def test_triggers_prune_at_interval(self):
        with (
            patch.object(self.storage, "schedule_save"),
            patch.object(
                self.storage, "_prune_old_records", new_callable=AsyncMock
            ) as mock_prune,
        ):
            for i in range(PRUNE_INTERVAL):
                await self.storage.add_game(_make_game_record(game_id=f"game-{i}"))
        mock_prune.assert_called_once()

    @pytest.mark.asyncio
    async def test_resets_prune_counter_after_prune(self):
        with (
            patch.object(self.storage, "schedule_save"),
            patch.object(self.storage, "_prune_old_records", new_callable=AsyncMock),
        ):
            for i in range(PRUNE_INTERVAL):
                await self.storage.add_game(_make_game_record(game_id=f"game-{i}"))
        assert self.storage._games_since_prune == 0

    @pytest.mark.asyncio
    async def test_no_prune_before_interval(self):
        with (
            patch.object(self.storage, "schedule_save"),
            patch.object(
                self.storage, "_prune_old_records", new_callable=AsyncMock
            ) as mock_prune,
        ):
            for i in range(PRUNE_INTERVAL - 1):
                await self.storage.add_game(_make_game_record(game_id=f"game-{i}"))
        mock_prune.assert_not_called()


# ---------------------------------------------------------------------------
# TestRecordError
# ---------------------------------------------------------------------------


class TestRecordError:
    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)

    def test_records_error_event(self):
        with patch.object(self.storage, "schedule_save"):
            self.storage.record_error("WEBSOCKET_DISCONNECT", "Connection lost")
        assert len(self.storage._data["errors"]) == 1
        err = self.storage._data["errors"][0]
        assert err["type"] == "WEBSOCKET_DISCONNECT"
        assert err["message"] == "Connection lost"
        assert "timestamp" in err

    def test_increments_session_error_count(self):
        with patch.object(self.storage, "schedule_save"):
            self.storage.record_error("ERR", "msg1")
            self.storage.record_error("ERR", "msg2")
        assert self.storage.session_error_count == 2

    def test_truncates_long_message(self):
        long_msg = "x" * 1000
        with patch.object(self.storage, "schedule_save"):
            self.storage.record_error("ERR", long_msg)
        assert len(self.storage._data["errors"][0]["message"]) == 500

    def test_debounces_save_instead_of_per_event_rewrite(self):
        """Each error schedules a debounced save, not an immediate full rewrite (#1388)."""
        with patch.object(self.storage, "schedule_save") as mock_save:
            self.storage.record_error("ERR", "msg")
        # No immediate per-event save; a debounce timer is armed instead.
        mock_save.assert_not_called()
        self.hass.loop.call_later.assert_called_once()
        # The debounce window is used.
        assert self.hass.loop.call_later.call_args.args[0] == (
            ERROR_SAVE_DEBOUNCE_SECONDS
        )

    def test_debounce_coalesces_burst_into_single_pending_save(self):
        """A burst of errors cancels the prior timer and arms one new one (#1388)."""
        handle1 = MagicMock()
        handle2 = MagicMock()
        handle3 = MagicMock()
        self.hass.loop.call_later.side_effect = [handle1, handle2, handle3]
        self.storage.record_error("ERR", "msg1")
        self.storage.record_error("ERR", "msg2")
        self.storage.record_error("ERR", "msg3")
        # Each new error cancels the previous pending timer (coalescing).
        handle1.cancel.assert_called_once()
        handle2.cancel.assert_called_once()
        handle3.cancel.assert_not_called()
        # Only one save fires when the surviving timer elapses.
        with patch.object(self.storage, "schedule_save") as mock_save:
            fire = self.hass.loop.call_later.call_args.args[1]
            fire()
        mock_save.assert_called_once()

    def test_caps_errors_list_independently_of_game_prune(self):
        """errors list is bounded by MAX_ERROR_RECORDS without any game prune (#1388)."""
        with patch.object(self.storage, "_schedule_error_save"):
            for i in range(MAX_ERROR_RECORDS + 200):
                self.storage.record_error("ERR", f"msg{i}")
        errors = self.storage._data["errors"]
        assert len(errors) == MAX_ERROR_RECORDS
        # Oldest entries are trimmed; the most recent are retained.
        assert errors[0]["message"] == "msg200"
        assert errors[-1]["message"] == f"msg{MAX_ERROR_RECORDS + 199}"


# ---------------------------------------------------------------------------
# TestErrorSaveShutdown
# ---------------------------------------------------------------------------


class TestErrorSaveShutdown:
    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)

    @pytest.mark.asyncio
    async def test_shutdown_cancels_pending_timer_and_flushes(self):
        handle = MagicMock()
        self.hass.loop.call_later.return_value = handle
        self.storage.record_error("ERR", "msg")
        with patch.object(self.storage, "_save", AsyncMock()) as mock_save:
            await self.storage.async_shutdown()
        handle.cancel.assert_called_once()
        mock_save.assert_awaited_once()
        assert self.storage._error_save_handle is None

    @pytest.mark.asyncio
    async def test_shutdown_noop_when_nothing_pending(self):
        with patch.object(self.storage, "_save", AsyncMock()) as mock_save:
            await self.storage.async_shutdown()
        mock_save.assert_not_awaited()


# ---------------------------------------------------------------------------
# TestSessionErrors
# ---------------------------------------------------------------------------


class TestSessionErrors:
    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)

    def test_initial_count_is_zero(self):
        assert self.storage.session_error_count == 0

    def test_reset_clears_count(self):
        with patch.object(self.storage, "schedule_save"):
            self.storage.record_error("ERR", "msg")
            self.storage.record_error("ERR", "msg")
        assert self.storage.session_error_count == 2
        self.storage.reset_session_errors()
        assert self.storage.session_error_count == 0


# ---------------------------------------------------------------------------
# TestGetGamesAndErrors (filtering)
# ---------------------------------------------------------------------------


class TestGetGamesAndErrors:
    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)
        now = int(time.time())
        # Add games at different timestamps
        self.storage._data["games"] = [
            _make_game_record(game_id="old", ended_at=now - 86400 * 60),
            _make_game_record(game_id="mid", ended_at=now - 86400 * 15),
            _make_game_record(game_id="new", ended_at=now - 3600),
        ]
        self.storage._data["errors"] = [
            {"timestamp": now - 86400 * 60, "type": "ERR", "message": "old"},
            {"timestamp": now - 3600, "type": "ERR", "message": "new"},
        ]
        self.now = now

    def test_get_games_no_filter(self):
        assert len(self.storage.get_games()) == 3

    def test_get_games_with_start_date(self):
        games = self.storage.get_games(start_date=self.now - 86400 * 20)
        ids = [g["game_id"] for g in games]
        assert "old" not in ids
        assert "mid" in ids
        assert "new" in ids

    def test_get_games_with_end_date(self):
        games = self.storage.get_games(end_date=self.now - 86400 * 10)
        ids = [g["game_id"] for g in games]
        assert "new" not in ids
        assert "old" in ids

    def test_get_errors_with_start_date(self):
        errors = self.storage.get_errors(start_date=self.now - 86400)
        assert len(errors) == 1
        assert errors[0]["message"] == "new"


# ---------------------------------------------------------------------------
# TestPruneOldData
# ---------------------------------------------------------------------------


class TestPruneOldData:
    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)

    @pytest.mark.asyncio
    async def test_no_prune_when_under_max_records(self):
        """Should not prune when total games <= MAX_DETAILED_RECORDS."""
        self.storage._data["games"] = [
            _make_game_record(game_id=f"g-{i}") for i in range(10)
        ]
        await self.storage._prune_old_records()
        assert len(self.storage._data["games"]) == 10

    @pytest.mark.asyncio
    async def test_prune_removes_old_games_over_limit(self):
        """Old games beyond retention should be pruned into summaries."""
        now = int(time.time())
        old_ts = now - (RETENTION_DAYS + 30) * 86400  # well beyond retention
        recent_ts = now - 3600

        games = []
        # Create enough games to exceed MAX_DETAILED_RECORDS
        for i in range(MAX_DETAILED_RECORDS + 50):
            ts = old_ts if i < 50 else recent_ts
            games.append(_make_game_record(game_id=f"g-{i}", ended_at=ts))
        self.storage._data["games"] = games

        await self.storage._prune_old_records()

        # Old games should be removed, recent ones kept
        assert len(self.storage._data["games"]) == MAX_DETAILED_RECORDS
        # Monthly summaries should be created for old games
        assert len(self.storage._data["monthly_summaries"]) > 0

    @pytest.mark.asyncio
    async def test_prune_creates_correct_monthly_summary(self):
        """Monthly summary should have correct aggregation."""
        now = int(time.time())
        old_ts = now - (RETENTION_DAYS + 10) * 86400

        # Need > MAX_DETAILED_RECORDS to trigger pruning
        games = []
        # 100 old games
        for i in range(100):
            games.append(
                _make_game_record(
                    game_id=f"old-{i}",
                    ended_at=old_ts + i,
                    player_count=3,
                    rounds_played=5,
                    error_count=1,
                )
            )
        # Fill up to exceed limit with recent games
        recent_ts = now - 3600
        for i in range(MAX_DETAILED_RECORDS + 1):
            games.append(
                _make_game_record(
                    game_id=f"recent-{i}",
                    ended_at=recent_ts,
                )
            )
        self.storage._data["games"] = games

        await self.storage._prune_old_records()

        summaries = self.storage._data["monthly_summaries"]
        assert len(summaries) >= 1
        summary = summaries[0]
        assert summary["games_count"] == 100
        assert summary["total_players"] == 300
        assert summary["avg_players_per_game"] == 3.0

    @pytest.mark.asyncio
    async def test_prune_removes_old_errors(self):
        """Errors beyond retention period should be pruned."""
        now = int(time.time())
        old_ts = now - (RETENTION_DAYS + 10) * 86400

        self.storage._data["errors"] = [
            {"timestamp": old_ts, "type": "ERR", "message": "old"},
            {"timestamp": now - 100, "type": "ERR", "message": "recent"},
        ]
        # Need games to exceed limit to trigger pruning logic
        games = []
        for i in range(MAX_DETAILED_RECORDS + 10):
            games.append(
                _make_game_record(
                    game_id=f"g-{i}",
                    ended_at=old_ts if i < 10 else now - 100,
                )
            )
        self.storage._data["games"] = games

        await self.storage._prune_old_records()

        errors = self.storage._data["errors"]
        assert len(errors) == 1
        assert errors[0]["message"] == "recent"


# ---------------------------------------------------------------------------
# TestLoadResilience (#1385)
# ---------------------------------------------------------------------------


class TestLoadResilience:
    """A single corrupt/schema-drifted record must not wipe the whole file."""

    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)

    @pytest.mark.asyncio
    async def test_schema_drifted_record_does_not_wipe_valid_records(self):
        """One record missing required keys is tolerated; valid history survives.

        Forces a prune (games > MAX_DETAILED_RECORDS) so the prune path that
        previously did ``game["ended_at"]`` runs against a record missing that
        key. The whole store must NOT be reset to empty.
        """
        now = int(time.time())
        recent_ts = now - 3600
        old_ts = now - (RETENTION_DAYS + 30) * 86400

        games = [
            _make_game_record(game_id=f"recent-{i}", ended_at=recent_ts)
            for i in range(MAX_DETAILED_RECORDS)
        ]
        # Enough old games to push over the limit and trigger summarization.
        for i in range(20):
            games.append(_make_game_record(game_id=f"old-{i}", ended_at=old_ts))
        # A schema-drifted record: missing 'ended_at', 'player_count', etc.
        games.append({"game_id": "broken", "started_at": old_ts})

        payload = {
            "version": 1,
            "games": games,
            "errors": [{"timestamp": now - 100, "type": "ERR", "message": "keep"}],
            "monthly_summaries": [],
        }

        save_mock = AsyncMock()
        with (
            patch.object(self.storage, "_save", save_mock),
            patch.object(self.storage, "_get_playlist_display_names", return_value={}),
        ):
            self.storage._path = MagicMock()
            self.storage._path.exists.return_value = True
            self.storage._path.read_text.return_value = json.dumps(payload)
            self.hass.async_add_executor_job = AsyncMock(
                side_effect=lambda fn, *args: fn(*args)
            )
            await self.storage.load()

        # The store was NOT wiped: recent games survive.
        assert len(self.storage._data["games"]) == MAX_DETAILED_RECORDS
        assert any(
            g.get("game_id", "").startswith("recent-")
            for g in self.storage._data["games"]
        )
        # Old + broken records were summarized, not discarded as a full reset.
        assert len(self.storage._data["monthly_summaries"]) > 0
        # Valid error record preserved.
        assert len(self.storage._data["errors"]) == 1

    @pytest.mark.asyncio
    async def test_bad_json_quarantines_instead_of_destroying(self):
        """Unparseable JSON renames the file to .corrupt rather than wiping it."""
        save_mock = AsyncMock()
        replace_calls: list[tuple] = []

        def _exec(fn, *args):
            # Intercept os.replace so we don't touch the real filesystem.
            if getattr(fn, "__name__", "") == "replace":
                replace_calls.append(args)
                return None
            return fn(*args)

        with patch.object(self.storage, "_save", save_mock):
            self.storage._path = MagicMock()
            self.storage._path.exists.return_value = True
            self.storage._path.read_text.return_value = "{not valid json"
            self.storage._path.suffix = ".json"
            self.storage._path.with_suffix.return_value = "analytics.json.corrupt"
            self.hass.async_add_executor_job = AsyncMock(side_effect=_exec)
            await self.storage.load()

        # File was moved aside (quarantined), not silently overwritten.
        assert len(replace_calls) == 1
        # Fresh empty store in memory + persisted.
        assert self.storage._data == self.storage._empty_data()
        save_mock.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_non_dict_root_quarantines(self):
        """A JSON file whose root is a list (not dict) is treated as corrupt."""
        save_mock = AsyncMock()
        replace_calls: list[tuple] = []

        def _exec(fn, *args):
            if getattr(fn, "__name__", "") == "replace":
                replace_calls.append(args)
                return None
            return fn(*args)

        with patch.object(self.storage, "_save", save_mock):
            self.storage._path = MagicMock()
            self.storage._path.exists.return_value = True
            self.storage._path.read_text.return_value = "[1, 2, 3]"
            self.storage._path.suffix = ".json"
            self.storage._path.with_suffix.return_value = "analytics.json.corrupt"
            self.hass.async_add_executor_job = AsyncMock(side_effect=_exec)
            await self.storage.load()

        assert len(replace_calls) == 1
        assert self.storage._data == self.storage._empty_data()

    @pytest.mark.asyncio
    async def test_prune_tolerates_record_missing_keys(self):
        """_prune_old_records skips bad records without raising KeyError."""
        now = int(time.time())
        recent_ts = now - 3600
        old_ts = now - (RETENTION_DAYS + 30) * 86400

        games = [
            _make_game_record(game_id=f"recent-{i}", ended_at=recent_ts)
            for i in range(MAX_DETAILED_RECORDS)
        ]
        for i in range(10):
            games.append(_make_game_record(game_id=f"old-{i}", ended_at=old_ts))
        # Record missing every aggregated field.
        games.append({"game_id": "broken"})
        self.storage._data["games"] = games

        # Must not raise.
        await self.storage._prune_old_records()

        assert len(self.storage._data["games"]) == MAX_DETAILED_RECORDS


# ---------------------------------------------------------------------------
# TestComputeMetrics
# ---------------------------------------------------------------------------


class TestComputeMetrics:
    def setup_method(self):
        self.hass = _mock_hass()
        self.hass.config.path.side_effect = lambda *parts: (
            "/tmp/test_beatify/" + "/".join(parts)
        )
        self.storage = AnalyticsStorage(self.hass)
        self.now = int(time.time())

    def _add_recent_games(self, count: int = 5, days_ago: int = 3, **kwargs):
        ts = self.now - 86400 * days_ago
        for i in range(count):
            self.storage._data["games"].append(
                _make_game_record(game_id=f"g-{i}", ended_at=ts + i, **kwargs)
            )

    def test_empty_data_returns_zero_metrics(self):
        metrics = self.storage.compute_metrics("30d")
        assert metrics["total_games"] == 0
        assert metrics["avg_players_per_game"] == 0
        assert metrics["avg_score"] == 0
        assert metrics["error_rate"] == 0

    def test_correct_total_games(self):
        self._add_recent_games(count=5)
        metrics = self.storage.compute_metrics("30d")
        assert metrics["total_games"] == 5

    def test_correct_avg_players(self):
        self._add_recent_games(count=2, player_count=6)
        metrics = self.storage.compute_metrics("30d")
        assert metrics["avg_players_per_game"] == 6.0

    def test_correct_avg_score(self):
        self._add_recent_games(count=1, player_count=2, average_score=80.0)
        metrics = self.storage.compute_metrics("30d")
        # avg_score = sum(avg_score * player_count) / total_players
        # = (80 * 2) / 2 = 80
        assert metrics["avg_score"] == 80.0

    def test_period_7d_filters_correctly(self):
        self._add_recent_games(count=3, days_ago=2)  # within 7d
        self._add_recent_games(count=2, days_ago=10)  # outside 7d
        metrics = self.storage.compute_metrics("7d")
        assert metrics["total_games"] == 3

    def test_period_all_includes_everything(self):
        self._add_recent_games(count=3, days_ago=2)
        self._add_recent_games(count=2, days_ago=200)
        metrics = self.storage.compute_metrics("all")
        assert metrics["total_games"] == 5

    def test_peak_players(self):
        self.storage._data["games"].append(
            _make_game_record(game_id="g1", ended_at=self.now - 100, player_count=3)
        )
        self.storage._data["games"].append(
            _make_game_record(game_id="g2", ended_at=self.now - 50, player_count=8)
        )
        metrics = self.storage.compute_metrics("30d")
        assert metrics["peak_players"] == 8

    def test_avg_rounds(self):
        self._add_recent_games(count=2, rounds_played=10)
        metrics = self.storage.compute_metrics("30d")
        assert metrics["avg_rounds"] == 10.0

    def test_metrics_contain_expected_keys(self):
        self._add_recent_games(count=1)
        metrics = self.storage.compute_metrics("30d")
        expected_keys = {
            "period",
            "total_games",
            "avg_players_per_game",
            "avg_score",
            "error_rate",
            "peak_players",
            "avg_rounds",
            "streak_stats",
            "bet_stats",
            "trends",
            "playlists",
            "chart_data",
            "error_stats",
            "generated_at",
        }
        assert expected_keys.issubset(set(metrics.keys()))

    def test_trends_present(self):
        self._add_recent_games(count=2)
        metrics = self.storage.compute_metrics("30d")
        assert "games" in metrics["trends"]
        assert "players" in metrics["trends"]
        assert "score" in metrics["trends"]
        assert "errors" in metrics["trends"]
        assert "rounds" in metrics["trends"]


# ---------------------------------------------------------------------------
# TestComputeStreakStats
# ---------------------------------------------------------------------------


class TestComputeStreakStats:
    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)
        self.now = int(time.time())

    def test_no_games_returns_empty(self):
        stats = self.storage.compute_streak_stats("30d")
        assert stats["total_streaks"] == 0
        assert stats["has_data"] is False

    def test_aggregates_streak_counts(self):
        ts = self.now - 3600
        self.storage._data["games"] = [
            _make_game_record(
                ended_at=ts, streak_3_count=2, streak_5_count=1, streak_10_count=0
            ),
            _make_game_record(
                ended_at=ts + 1, streak_3_count=3, streak_5_count=0, streak_10_count=1
            ),
        ]
        stats = self.storage.compute_streak_stats("30d")
        assert stats["streak_3_count"] == 5
        assert stats["streak_5_count"] == 1
        assert stats["streak_10_count"] == 1
        assert stats["total_streaks"] == 7
        assert stats["has_data"] is True

    def test_renderer_reads_only_keys_the_server_sends(self):
        """#3716: analytics.js read streak_7_count; the server sends streak_10_count."""
        import re
        from pathlib import Path

        www = Path(__file__).parents[2] / "custom_components" / "beatify" / "www"
        js = (www / "js" / "analytics.js").read_text(encoding="utf-8")
        html = (www / "analytics.html").read_text(encoding="utf-8")
        start = js.index("function renderStreakStats")
        block = js[start : js.index("function updateStreakCard", start)]
        read = set(re.findall(r"streakStats\.(streak_\w+)", block))
        ts = self.now
        self.storage._data["games"] = [
            _make_game_record(ended_at=ts - 60, streak_10_count=1)
        ]
        sent = self.storage.compute_streak_stats("30d")
        assert read, "renderer reads no streak keys"
        assert read <= set(sent)
        assert "streak-10-value" in html
        assert "streak-7" not in html


# ---------------------------------------------------------------------------
# TestComputeBetStats
# ---------------------------------------------------------------------------


class TestComputeBetStats:
    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)
        self.now = int(time.time())

    def test_no_games_returns_empty(self):
        stats = self.storage.compute_bet_stats("30d")
        assert stats["total_bets"] == 0
        assert stats["has_data"] is False
        assert stats["win_rate"] == 0.0

    def test_aggregates_bet_counts(self):
        ts = self.now - 3600
        self.storage._data["games"] = [
            _make_game_record(ended_at=ts, total_bets=10, bets_won=6),
            _make_game_record(ended_at=ts + 1, total_bets=5, bets_won=2),
        ]
        stats = self.storage.compute_bet_stats("30d")
        assert stats["total_bets"] == 15
        assert stats["bets_won"] == 8
        assert stats["win_rate"] == pytest.approx(53.3, abs=0.1)
        assert stats["has_data"] is True


# ---------------------------------------------------------------------------
# TestTotalProperties
# ---------------------------------------------------------------------------


class TestTotalProperties:
    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)

    def test_total_games_includes_summaries(self):
        self.storage._data["games"] = [_make_game_record()]
        self.storage._data["monthly_summaries"] = [
            {
                "month": "2025-01",
                "games_count": 20,
                "total_players": 80,
                "avg_players_per_game": 4.0,
                "total_rounds": 100,
                "avg_rounds_per_game": 5.0,
                "error_rate": 0.1,
            }
        ]
        assert self.storage.total_games == 21


# ---------------------------------------------------------------------------
# TestPlaylistStats
# ---------------------------------------------------------------------------


class TestPlaylistStats:
    def setup_method(self):
        self.hass = _mock_hass()
        self.hass.config.path.side_effect = lambda *parts: (
            "/tmp/test_beatify/" + "/".join(parts)
        )
        self.storage = AnalyticsStorage(self.hass)

    def test_empty_games(self):
        result = self.storage.compute_playlist_stats([])
        assert result == []

    def test_aggregates_playlist_counts(self):
        games = [
            _make_game_record(playlist_names=["pop-hits", "rock-classics"]),
            _make_game_record(playlist_names=["pop-hits"]),
        ]
        result = self.storage.compute_playlist_stats(games)
        names = {r["name"] for r in result}
        assert "pop-hits" in names
        # pop-hits appears 2 times
        pop = next(r for r in result if r["name"] == "pop-hits")
        assert pop["play_count"] == 2

    def test_top_5_limit(self):
        games = [_make_game_record(playlist_names=[f"playlist-{i}"]) for i in range(10)]
        result = self.storage.compute_playlist_stats(games)
        assert len(result) <= 5


# ---------------------------------------------------------------------------
# TestLoadPrewarm — playlist display names must be pre-warmed via the executor
# on EVERY load path, so later sync callers never block the event loop (#1387)
# ---------------------------------------------------------------------------


class TestLoadPrewarm:
    def setup_method(self):
        self.hass = _mock_hass()
        self.hass.config.path.side_effect = lambda *parts: (
            "/tmp/test_beatify/" + "/".join(parts)
        )
        self.storage = AnalyticsStorage(self.hass)

    @pytest.mark.asyncio
    async def test_fresh_install_prewarms_via_executor(self):
        """On a fresh install (no analytics.json) load() must still pre-warm
        the playlist display names through async_add_executor_job, so the first
        sync compute_playlist_stats() is a pure cache hit (no event-loop I/O)."""
        # No analytics file -> else branch.
        with patch(
            "custom_components.beatify.analytics.Path.exists", return_value=False
        ):
            await self.storage.load()

        # The pre-warm ran through the executor (not directly in the loop) and
        # populated the cache.
        assert self.storage._playlist_display_names is not None
        prewarm_calls = [
            c
            for c in self.hass.async_add_executor_job.await_args_list
            if c.args
            and getattr(c.args[0], "__name__", "") == "_get_playlist_display_names"
        ]
        assert prewarm_calls, "load() must pre-warm playlist names via the executor"

    @pytest.mark.asyncio
    async def test_corruption_recovery_prewarms_via_executor(self):
        """After corruption recovery (JSONDecodeError branch) the cache must
        still be pre-warmed via the executor."""

        def _raise_corrupt(_content):
            raise json.JSONDecodeError("corrupt", "doc", 0)

        with (
            patch("custom_components.beatify.analytics.Path.exists", return_value=True),
            patch(
                "custom_components.beatify.analytics.Path.read_text",
                return_value="{ corrupt",
            ),
            patch(
                "custom_components.beatify.analytics.json.loads",
                side_effect=_raise_corrupt,
            ),
            patch.object(self.storage, "_save", new_callable=AsyncMock),
            # _get_playlist_display_names globs playlist JSON; an empty glob
            # keeps it from touching json.loads on real files.
            patch("custom_components.beatify.analytics.Path.glob", return_value=[]),
        ):
            await self.storage.load()

        prewarm_calls = [
            c
            for c in self.hass.async_add_executor_job.await_args_list
            if c.args
            and getattr(c.args[0], "__name__", "") == "_get_playlist_display_names"
        ]
        assert prewarm_calls, (
            "load() must pre-warm playlist names via the executor even after "
            "corruption recovery"
        )
        assert self.storage._playlist_display_names is not None

    def test_missing_playlist_dir_caches_empty_result(self):
        """When the playlist dir is absent, the empty result must be cached so
        the blocking exists() stat does not run on every subsequent call."""
        with patch(
            "custom_components.beatify.analytics.Path.exists", return_value=False
        ) as mock_exists:
            first = self.storage._get_playlist_display_names()
            assert first == {}
            calls_after_first = mock_exists.call_count
            # Second call must be a pure cache hit -> no further exists() stat.
            second = self.storage._get_playlist_display_names()
            assert second == {}
            assert mock_exists.call_count == calls_after_first


# ---------------------------------------------------------------------------
# TestMonthlySummaryErrorRate — updating a summary must update error_rate (#1402)
# ---------------------------------------------------------------------------


class TestMonthlySummaryErrorRate:
    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)

    def _old_games(self, count, *, ended_at, error_count):
        return [
            _make_game_record(
                game_id=f"old-{ended_at}-{i}",
                ended_at=ended_at + i,
                player_count=3,
                rounds_played=5,
                error_count=error_count,
            )
            for i in range(count)
        ]

    @pytest.mark.asyncio
    async def test_new_summary_records_total_errors(self):
        now = int(time.time())
        old_ts = now - (RETENTION_DAYS + 10) * 86400
        games = self._old_games(10, ended_at=old_ts, error_count=2)
        recent_ts = now - 3600
        games += [
            _make_game_record(game_id=f"recent-{i}", ended_at=recent_ts)
            for i in range(MAX_DETAILED_RECORDS + 1)
        ]
        self.storage._data["games"] = games

        await self.storage._prune_old_records()

        summary = self.storage._data["monthly_summaries"][0]
        assert summary["total_errors"] == 20
        assert summary["error_rate"] == 2.0  # 20 errors / 10 games

    @pytest.mark.asyncio
    async def test_existing_summary_error_rate_recomputed(self):
        """A second prune into the same month must update error_rate, not freeze
        it at the first-write value (#1402)."""
        now = int(time.time())
        # Two distinct old months so each prune targets the same summary on the
        # second pass. Use one fixed old month and prune twice.
        old_ts = now - (RETENTION_DAYS + 40) * 86400

        # First batch: 10 games, 0 errors -> error_rate 0.0
        games = self._old_games(10, ended_at=old_ts, error_count=0)
        recent = [
            _make_game_record(game_id=f"r1-{i}", ended_at=now - 3600)
            for i in range(MAX_DETAILED_RECORDS + 1)
        ]
        self.storage._data["games"] = games + recent
        await self.storage._prune_old_records()

        summary = next(
            s
            for s in self.storage._data["monthly_summaries"]
            if s["month"]
            == datetime.fromtimestamp(old_ts, tz=timezone.utc).strftime("%Y-%m")
        )
        assert summary["error_rate"] == 0.0
        first_count = summary["games_count"]

        # Second batch into the SAME month: 10 games, 5 errors each = 50 errors.
        games2 = self._old_games(10, ended_at=old_ts + 100, error_count=5)
        recent2 = [
            _make_game_record(game_id=f"r2-{i}", ended_at=now - 3600)
            for i in range(MAX_DETAILED_RECORDS + 1)
        ]
        self.storage._data["games"] = games2 + recent2
        await self.storage._prune_old_records()

        summary = next(
            s
            for s in self.storage._data["monthly_summaries"]
            if s["month"]
            == datetime.fromtimestamp(old_ts, tz=timezone.utc).strftime("%Y-%m")
        )
        # 0 + 50 errors over 20 games = 2.5
        assert summary["games_count"] == first_count + 10
        assert summary["total_errors"] == 50
        assert summary["error_rate"] == 2.5

    @pytest.mark.asyncio
    async def test_existing_summary_without_total_errors_field_tolerated(self):
        """Legacy summary lacking total_errors must not raise on merge (#1402)."""
        now = int(time.time())
        old_ts = now - (RETENTION_DAYS + 40) * 86400
        month_key = datetime.fromtimestamp(old_ts, tz=timezone.utc).strftime("%Y-%m")
        # Pre-seed a legacy summary with NO total_errors key.
        self.storage._data["monthly_summaries"] = [
            {
                "month": month_key,
                "games_count": 5,
                "total_players": 15,
                "avg_players_per_game": 3.0,
                "total_rounds": 25,
                "avg_rounds_per_game": 5.0,
                "error_rate": 0.0,
            }
        ]
        games = self._old_games(5, ended_at=old_ts, error_count=4)
        recent = [
            _make_game_record(game_id=f"r-{i}", ended_at=now - 3600)
            for i in range(MAX_DETAILED_RECORDS + 1)
        ]
        self.storage._data["games"] = games + recent

        await self.storage._prune_old_records()

        summary = next(
            s
            for s in self.storage._data["monthly_summaries"]
            if s["month"] == month_key
        )
        # 0 (legacy) + 20 new errors over 10 games = 2.0
        assert summary["total_errors"] == 20
        assert summary["error_rate"] == 2.0


# ---------------------------------------------------------------------------
# TestLoadUnreadableFile — OSError on read must not destroy the file (#1402)
# ---------------------------------------------------------------------------


class TestLoadUnreadableFile:
    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)

    @pytest.mark.asyncio
    async def test_oserror_on_read_starts_fresh_without_quarantine_or_save(self):
        save_mock = AsyncMock()
        replace_calls: list[tuple] = []

        def _exec(fn, *args):
            if getattr(fn, "__name__", "") == "replace":
                replace_calls.append(args)
                return None
            return fn(*args)

        def _boom():
            raise OSError("permission denied")

        with (
            patch.object(self.storage, "_save", save_mock),
            patch.object(self.storage, "_get_playlist_display_names", return_value={}),
        ):
            self.storage._path = MagicMock()
            self.storage._path.exists.return_value = True
            self.storage._path.read_text.side_effect = _boom
            self.hass.async_add_executor_job = AsyncMock(side_effect=_exec)
            # Must not raise.
            await self.storage.load()

        # Fresh in-memory store, but the file was NOT quarantined or overwritten.
        assert self.storage._data == self.storage._empty_data()
        assert replace_calls == []
        save_mock.assert_not_awaited()


# ---------------------------------------------------------------------------
# TestGamesOverTimeWeeklyClamp — old games folded into oldest bucket (#1402)
# ---------------------------------------------------------------------------


class TestGamesOverTimeWeeklyClamp:
    def setup_method(self):
        self.hass = _mock_hass()
        self.storage = AnalyticsStorage(self.hass)

    def test_weekly_chart_sum_matches_total_games(self):
        """No game in the period may be silently dropped from the weekly chart.

        A game older than the oldest week bucket previously vanished; it must
        now be clamped into the oldest bucket so sum(values) == len(games)."""
        now = int(time.time())
        # One recent game (this week) and one game well before the oldest of
        # the 13 weekly buckets for the 90d period.
        recent = _make_game_record(game_id="recent", ended_at=now - 3600)
        very_old = _make_game_record(game_id="veryold", ended_at=now - 200 * 86400)
        games = [recent, very_old]

        chart = self.storage.compute_games_over_time(games, "90d")

        assert chart["granularity"] == "week"
        assert sum(chart["values"]) == len(games)
        # The very-old game landed in the oldest (first) bucket.
        assert chart["values"][0] >= 1
