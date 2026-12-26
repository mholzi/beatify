"""#3765: direct tests for LateStartGuard, without a strategy or a fake HA.

Each transition has its own test; the regressions the guard grew from
(#3418, #3447, #3628, #3655, #3673, #3678, #3748) are table cases at the end.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from custom_components.beatify.services.playback import late_start_guard as lsg
from custom_components.beatify.services.playback.music_assistant import (
    _normalize_for_match,
)
from custom_components.beatify.services.playback.late_start_guard import (
    MA_ENDGAME_MAX_STOPS,
    MA_STALE_START_MAX_CORRECTIONS,
    MA_STALE_START_WINDOW,
    GuardHooks,
    GuardState,
    LateStartGuard,
)

ENTITY = "media_player.esszimmer"
MEMBER = "media_player.kueche"
CURRENT = "spotify:track:q2h9Au8V"
SKIPPED = "spotify:track:eSZiUGjU"
CURRENT_KEY = "someone|the riddle"
SKIPPED_KEY = "someone|bello e impossibile"
REQUEST = {"media_id": CURRENT, "media_type": "track", "enqueue": "replace"}


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Rig:
    """A guard over recording hooks and a controllable clock."""

    def __init__(self) -> None:
        self.clock = Clock()
        self.audio_wanted = True
        self.subs: list[SimpleNamespace] = []
        self.tasks: list = []
        self.log: list[tuple] = []
        hooks = GuardHooks(
            entity_id=lambda: ENTITY,
            audio_wanted=lambda: self.audio_wanted,
            track_state=self._track,
            schedule=self.tasks.append,
            stop_entity=self._action("stop"),
            correct_stale_landing=self._action("correct"),
            seek_entity=self._action("seek"),
            silence_after_correction=self._action("silence"),
        )
        self.guard = LateStartGuard(hooks)
        self._patch = patch.object(lsg, "time", SimpleNamespace(monotonic=self.clock))
        self._patch.start()

    def close(self) -> None:
        self._patch.stop()
        for task in self.tasks:
            task.close()

    def _track(self, entities, cb):
        sub = SimpleNamespace(entities=list(entities), cb=cb, unsub=MagicMock())
        self.subs.append(sub)
        return sub.unsub

    def _action(self, name):
        async def _record(*args):
            self.log.append((name, *args))

        return _record

    async def drain(self) -> None:
        while self.tasks:
            await self.tasks.pop(0)

    def calls(self, name):
        return [entry[1:] for entry in self.log if entry[0] == name]

    def abandon(self, uri=SKIPPED, key=SKIPPED_KEY, age=0.0) -> None:
        self.guard.on_abandoned(uri, key)
        self.guard.abandoned_starts[uri] = (self.clock.now - age, key)

    def fire(self, cb, state, content_id="", title="", artist="Someone", entity=None):
        new_state = SimpleNamespace(
            state=state,
            attributes={
                "media_content_id": content_id,
                "media_title": title,
                "media_artist": artist,
            },
        )
        data = {"new_state": new_state}
        if entity:
            data["entity_id"] = entity
        cb(SimpleNamespace(data=data))

    def confirm(self) -> None:
        """Round starts and is confirmed, with an abandoned start pending."""
        self.guard.on_play_requested()
        self.guard.on_confirmed(CURRENT, CURRENT_KEY, REQUEST)


@pytest.fixture
def rig():
    r = Rig()
    r.guard.current_song_key = CURRENT_KEY
    yield r
    r.close()


# -- one test per transition --------------------------------------------------


def test_starts_idle(rig):
    assert rig.guard.state is GuardState.IDLE
    assert not rig.guard.game_over
    assert not rig.guard.watching
    assert rig.guard.abandoned_starts == {}


@pytest.mark.asyncio
async def test_play_requested_enters_starting_and_resets(rig):
    rig.abandon()
    rig.confirm()
    rig.guard.corrections = 2
    rig.guard.on_play_requested()
    assert rig.guard.state is GuardState.STARTING
    assert rig.guard.corrections == 0
    assert not rig.guard.watching
    rig.subs[0].unsub.assert_called_once()
    # The abandoned list survives into the next start.
    assert SKIPPED in rig.guard.abandoned_starts


def test_play_requested_clears_game_over(rig):
    rig.guard.on_game_over()
    assert rig.guard.game_over
    rig.guard.on_play_requested()
    assert not rig.guard.game_over
    assert rig.guard.state is GuardState.STARTING


@pytest.mark.asyncio
async def test_play_requested_disarms_endgame_watch(rig):
    rig.abandon()
    rig.guard.arm_endgame(dict(rig.guard.abandoned_starts), [ENTITY])
    assert rig.guard.endgame_watching
    rig.guard.on_play_requested()
    assert not rig.guard.endgame_watching
    rig.subs[0].unsub.assert_called_once()


def test_confirmed_without_abandoned_start_arms_nothing(rig):
    rig.confirm()
    assert rig.guard.state is GuardState.CONFIRMED
    assert not rig.guard.watching
    assert rig.subs == []


@pytest.mark.asyncio
async def test_confirmed_with_abandoned_start_arms_the_watcher(rig):
    rig.abandon()
    rig.confirm()
    assert rig.guard.state is GuardState.CONFIRMED
    assert rig.guard.watching
    assert rig.subs[0].entities == [ENTITY]


def test_confirmed_drops_abandoned_uris_of_the_same_song(rig):
    rig.abandon(uri="spotify:track:altCand1", key=CURRENT_KEY)
    rig.confirm()
    assert rig.guard.abandoned_starts == {}
    assert not rig.guard.watching


def test_confirmed_without_a_request_arms_nothing(rig):
    rig.abandon()
    rig.guard.on_play_requested()
    rig.guard.on_confirmed(CURRENT, CURRENT_KEY, None)
    assert rig.guard.state is GuardState.CONFIRMED
    assert not rig.guard.watching


def test_confirmed_after_game_over_is_a_no_op(rig):
    rig.abandon()
    rig.guard.on_game_over()
    rig.abandon()
    rig.guard.on_confirmed(CURRENT, CURRENT_KEY, REQUEST)
    assert rig.guard.state is GuardState.GAME_OVER
    assert not rig.guard.watching


@pytest.mark.asyncio
async def test_late_landing_enters_correcting_and_reissues(rig):
    rig.abandon()
    rig.confirm()
    rig.fire(rig.subs[0].cb, "playing", SKIPPED, "Bello e impossibile")
    assert rig.guard.state is GuardState.CORRECTING
    await rig.drain()
    assert rig.calls("correct") == [(REQUEST,)]
    # MA is done with that request.
    assert SKIPPED not in rig.guard.abandoned_starts
    assert rig.guard.resume_from is not None


@pytest.mark.asyncio
async def test_own_song_back_returns_to_confirmed_and_seeks(rig):
    rig.abandon()
    rig.confirm()
    rig.fire(rig.subs[0].cb, "playing", SKIPPED, "Bello e impossibile")
    rig.clock.now += 12.0
    rig.fire(rig.subs[0].cb, "playing", CURRENT, "The Riddle")
    assert rig.guard.state is GuardState.CONFIRMED
    assert rig.guard.resume_from is None
    await rig.drain()
    assert rig.calls("seek") == [(12.0,)]


@pytest.mark.asyncio
async def test_own_song_back_within_a_second_does_not_seek(rig):
    rig.abandon()
    rig.confirm()
    rig.fire(rig.subs[0].cb, "playing", SKIPPED, "Bello e impossibile")
    rig.clock.now += 0.5
    rig.fire(rig.subs[0].cb, "playing", CURRENT, "The Riddle")
    await rig.drain()
    assert rig.calls("seek") == []


@pytest.mark.asyncio
async def test_correction_while_silent_is_silenced_once_loaded(rig):
    rig.abandon()
    rig.confirm()
    rig.audio_wanted = False
    rig.fire(rig.subs[0].cb, "playing", SKIPPED, "Bello e impossibile")
    assert rig.guard.stop_after_correction
    assert rig.guard.resume_from is None
    rig.fire(rig.subs[0].cb, "playing", CURRENT, "The Riddle")
    assert rig.guard.state is GuardState.CONFIRMED
    assert not rig.guard.stop_after_correction
    await rig.drain()
    assert len(rig.calls("silence")) == 1
    assert rig.calls("seek") == []


@pytest.mark.asyncio
async def test_corrections_are_capped_per_start(rig):
    rig.confirm()
    for i in range(MA_STALE_START_MAX_CORRECTIONS + 2):
        rig.abandon(uri=f"spotify:track:late{i:04d}", key=SKIPPED_KEY)
    # The watcher was not armed (nothing was abandoned yet): arm it now.
    rig.guard.on_play_requested()
    rig.guard.on_confirmed(CURRENT, CURRENT_KEY, REQUEST)
    for i in range(MA_STALE_START_MAX_CORRECTIONS + 2):
        rig.fire(rig.subs[0].cb, "playing", f"spotify:track:late{i:04d}", "x")
    await rig.drain()
    assert len(rig.calls("correct")) == MA_STALE_START_MAX_CORRECTIONS


@pytest.mark.asyncio
async def test_watcher_expires_into_idle(rig):
    rig.abandon()
    with patch.object(lsg, "MA_STALE_START_WINDOW", 0.02):
        rig.confirm()
        assert rig.guard.watching
        await asyncio.sleep(0.08)
    assert rig.guard.state is GuardState.IDLE
    assert not rig.guard.watching
    rig.subs[0].unsub.assert_called_once()


@pytest.mark.asyncio
async def test_game_over_tears_the_watcher_down_but_keeps_the_endgame_watch(rig):
    rig.abandon()
    rig.confirm()
    rig.guard.arm_endgame(dict(rig.guard.abandoned_starts), [ENTITY])
    rig.guard.on_game_over()
    assert rig.guard.state is GuardState.GAME_OVER
    assert rig.guard.abandoned_starts == {}
    assert not rig.guard.watching
    rig.subs[0].unsub.assert_called_once()
    assert rig.guard.endgame_watching
    rig.subs[1].unsub.assert_not_called()


@pytest.mark.asyncio
async def test_surviving_watcher_never_reissues_after_game_over(rig):
    rig.abandon()
    rig.confirm()
    rig.guard._state = GuardState.GAME_OVER  # a watcher that survived somehow
    rig.abandon()
    rig.fire(rig.subs[0].cb, "playing", SKIPPED, "Bello e impossibile")
    await rig.drain()
    assert rig.calls("correct") == []
    assert rig.guard.state is GuardState.GAME_OVER


def test_on_abandoned_and_forget(rig):
    rig.guard.on_abandoned(SKIPPED, SKIPPED_KEY)
    assert rig.guard.abandoned_starts[SKIPPED] == (rig.clock.now, SKIPPED_KEY)
    rig.guard.forget(SKIPPED)
    rig.guard.forget(SKIPPED)  # idempotent
    assert rig.guard.abandoned_starts == {}


def test_live_starts_drops_entries_past_the_window(rig):
    rig.abandon(uri="spotify:track:old00001", age=MA_STALE_START_WINDOW + 1)
    rig.abandon(uri="spotify:track:new00001", age=1)
    assert set(rig.guard.live_starts()) == {"spotify:track:new00001"}


def test_stale_start_in_ignores_own_track_and_empty_content(rig):
    rig.abandon()
    assert rig.guard.stale_start_in("", ["q2h9Au8V"]) is None
    assert rig.guard.stale_start_in(CURRENT, ["q2h9Au8V"]) is None
    assert rig.guard.stale_start_in(SKIPPED, ["q2h9Au8V"]) == SKIPPED


def test_stale_start_in_skips_the_current_song(rig):
    rig.abandon(uri="spotify:track:altCand1", key=CURRENT_KEY)
    assert rig.guard.stale_start_in("spotify:track:altCand1", ["x"]) is None


@pytest.mark.asyncio
async def test_starting_phase_landing_is_stopped_not_reissued(rig):
    rig.abandon()
    rig.guard.on_play_requested()
    new_state = SimpleNamespace(
        state="playing",
        attributes={"media_content_id": SKIPPED, "media_title": "", "media_artist": ""},
    )
    rig.guard.on_state_while_starting(new_state, ["q2h9Au8V"])
    await rig.drain()
    assert rig.calls("stop") == [(ENTITY,)]
    assert rig.calls("correct") == []
    assert rig.guard.state is GuardState.STARTING


@pytest.mark.asyncio
async def test_starting_phase_does_not_stop_a_silent_landing_3839(rig):
    """An abandoned track that is only loaded (idle) is not stopped.

    The stop would reach the speaker after the round's own play_media loaded
    its song and leave it idle for the whole round. If the same track starts
    playing later it is still stopped.
    """
    rig.abandon()
    rig.guard.on_play_requested()
    for state in ("idle", "buffering"):
        loading = SimpleNamespace(
            state=state,
            attributes={
                "media_content_id": SKIPPED,
                "media_title": "",
                "media_artist": "",
            },
        )
        rig.guard.on_state_while_starting(loading, ["q2h9Au8V"])
    await rig.drain()
    assert rig.calls("stop") == []
    assert rig.guard.corrections == 0
    playing = SimpleNamespace(state="playing", attributes=loading.attributes)
    rig.guard.on_state_while_starting(playing, ["q2h9Au8V"])
    await rig.drain()
    assert rig.calls("stop") == [(ENTITY,)]


@pytest.mark.asyncio
async def test_starting_phase_ignores_game_over_none_and_other_states(rig):
    rig.abandon()
    rig.guard.on_play_requested()
    landing = SimpleNamespace(
        state="playing",
        attributes={"media_content_id": SKIPPED, "media_title": "", "media_artist": ""},
    )
    paused = SimpleNamespace(state="paused", attributes=landing.attributes)
    rig.guard.on_state_while_starting(None, ["x"])
    rig.guard.on_state_while_starting(paused, ["x"])
    rig.guard.on_game_over()
    rig.abandon()
    rig.guard.on_state_while_starting(landing, ["x"])
    await rig.drain()
    assert rig.calls("stop") == []


@pytest.mark.asyncio
async def test_endgame_watch_stops_a_late_landing_capped_and_expires(rig):
    rig.abandon()
    live = dict(rig.guard.abandoned_starts)
    with patch.object(lsg, "MA_STALE_START_WINDOW", 0.05):
        rig.guard.arm_endgame(live, [ENTITY, MEMBER])
        assert rig.subs[0].entities == [ENTITY, MEMBER]
        for _ in range(MA_ENDGAME_MAX_STOPS + 3):
            rig.fire(rig.subs[0].cb, "playing", SKIPPED, "x", entity=MEMBER)
        rig.fire(rig.subs[0].cb, "playing", CURRENT, "The Riddle", entity=MEMBER)
        await rig.drain()
        assert len(rig.calls("stop")) == MA_ENDGAME_MAX_STOPS
        assert all(c == (MEMBER,) for c in rig.calls("stop"))
        await asyncio.sleep(0.1)
    assert not rig.guard.endgame_watching
    rig.subs[0].unsub.assert_called_once()


# -- the seven regressions as table cases ------------------------------------

# phase: how the guard is brought into the situation before the events run.
#   confirmed -> start requested + confirmed, watcher armed
#   starting  -> start requested, nothing confirmed yet
#   endgame   -> game over, post-game watch armed on the group
# events: (state, content_id, title, artist, entity, seconds_before)
# expect: counts of hook calls
REGRESSIONS = [
    pytest.param(
        "confirmed",
        [(SKIPPED, SKIPPED_KEY, 184.0)],
        [("playing", SKIPPED, "Bello e impossibile", "Someone", None, 0.0)],
        {"correct": 1},
        id="3418-landing-184s-after-give-up-is-still-recognised",
    ),
    pytest.param(
        "confirmed",
        [(SKIPPED, SKIPPED_KEY, MA_STALE_START_WINDOW + 1)],
        [("playing", SKIPPED, "Bello e impossibile", "Someone", None, 0.0)],
        {"correct": 0},
        id="3418-past-the-window-it-is-forgotten",
    ),
    pytest.param(
        "confirmed",
        [(SKIPPED, SKIPPED_KEY, 6.0)],
        [
            (
                "playing",
                "spotify:track:relinked2",
                "Bello e impossibile",
                "Someone",
                None,
                0.0,
            )
        ],
        {"correct": 1},
        id="3447-relinked-track-id-is-recognised-by-title-and-artist",
    ),
    pytest.param(
        "endgame",
        [(SKIPPED, SKIPPED_KEY, 30.0)],
        [("playing", SKIPPED, "Bello e impossibile", "Someone", MEMBER, 0.0)],
        {"stop": 1, "correct": 0},
        id="3628-late-landing-after-the-game-is-stopped-on-the-group-member",
    ),
    pytest.param(
        "game_over_watcher_survived",
        [(SKIPPED, SKIPPED_KEY, 5.0)],
        [("playing", SKIPPED, "Bello e impossibile", "Someone", None, 0.0)],
        {"correct": 0, "stop": 0},
        id="3655-nothing-is-reissued-at-the-podium",
    ),
    pytest.param(
        "starting",
        [(SKIPPED, SKIPPED_KEY, 17.0)],
        [("playing", SKIPPED, "Bello e impossibile", "Someone", None, 0.0)],
        {"stop": 1, "correct": 0},
        id="3673-landing-while-the-next-start-is-pending-is-stopped",
    ),
    pytest.param(
        "confirmed",
        [(SKIPPED, SKIPPED_KEY, 7.0)],
        [
            ("playing", SKIPPED, "Bello e impossibile", "Someone", None, 0.0),
            ("playing", CURRENT, "The Riddle", "Someone", None, 8.0),
        ],
        {"correct": 1, "seek": 1},
        id="3678-landing-after-confirm-is-cut-reissued-and-sought",
    ),
    pytest.param(
        "confirmed",
        [(SKIPPED, SKIPPED_KEY, 6.0)],
        [("idle", SKIPPED, "Bello e impossibile", "Someone", None, 0.0)],
        {"correct": 1},
        id="3748-landing-while-still-loading-is-corrected",
    ),
]


@pytest.mark.asyncio
@pytest.mark.parametrize(("phase", "abandoned", "events", "expect"), REGRESSIONS)
async def test_regression_table(rig, phase, abandoned, events, expect):
    for uri, key, age in abandoned:
        rig.abandon(uri=uri, key=key, age=age)
    if phase == "starting":
        rig.guard.on_play_requested()
        sub = None
    elif phase in ("confirmed", "game_over_watcher_survived"):
        rig.confirm()
        if phase == "game_over_watcher_survived":
            rig.guard._state = GuardState.GAME_OVER
        sub = rig.subs[0] if rig.subs else None
    else:
        live = dict(rig.guard.live_starts())
        rig.guard.on_game_over()
        rig.guard.arm_endgame(live, [ENTITY, MEMBER])
        sub = rig.subs[-1]

    for state, content_id, title, artist, entity, wait in events:
        rig.clock.now += wait
        if phase == "starting":
            rig.guard.on_state_while_starting(
                SimpleNamespace(
                    state=state,
                    attributes={
                        "media_content_id": content_id,
                        "media_title": title,
                        "media_artist": artist,
                    },
                ),
                ["q2h9Au8V"],
            )
        elif sub is not None:  # no watcher armed: nothing can react
            rig.fire(sub.cb, state, content_id, title, artist, entity)
    await rig.drain()

    for name in ("correct", "stop", "seek", "silence"):
        assert len(rig.calls(name)) == expect.get(name, 0), name


# -- #3772: Music Assistant reports a library:// alias -------------------------

LIBRARY_ALIAS = "library://track/732"


@pytest.mark.asyncio
@pytest.mark.parametrize("artist", ["Someone", ""])
async def test_library_alias_of_an_abandoned_song_is_corrected_3772(rig, artist):
    rig.abandon()
    rig.confirm()
    rig.fire(rig.subs[0].cb, "playing", LIBRARY_ALIAS, "Bello e impossibile", artist)
    await rig.drain()
    assert len(rig.calls("correct")) == 1
    assert rig.guard.abandoned_starts == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("artist", ["Someone", ""])
async def test_library_alias_of_the_current_song_is_left_alone_3772(rig, artist):
    rig.abandon()
    rig.confirm()
    rig.fire(rig.subs[0].cb, "playing", LIBRARY_ALIAS, "The Riddle", artist)
    await rig.drain()
    assert rig.calls("correct") == []
    assert SKIPPED in rig.guard.abandoned_starts


def test_title_only_match_needs_a_library_alias_and_not_the_current_title_3772(rig):
    rig.abandon()
    own = ["q2h9Au8V"]
    # A plain foreign id with a bare title is not enough on its own.
    assert (
        rig.guard.stale_start_in("spotify:track:zzz", own, "Bello e impossibile")
        is None
    )
    # Same title as the round's own song: never abandoned, even if it also
    # matches the title of an abandoned start by a different artist.
    rig.abandon("spotify:track:other", "other|the riddle")
    assert rig.guard.stale_start_in(LIBRARY_ALIAS, own, "The Riddle") is None


# -- #3814: the abandoned song lands under another id AND another title ------

SPOTIFY_RELINKED = "spotify--UcpG62CQ://track/12dU3vAh6AFoJkisorfoUl"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("abandoned_key", "title", "artist"),
    [
        # Game 1: stored "Don't Look Back In Anger", MA reports the remaster.
        (
            "oasis|don t look back in anger",
            "Don't Look Back In Anger (Remastered)",
            "Oasis",
        ),
        # Game 2: stored "Bad", MA reports "Bad (Edit)".
        ("u2|bad", "Bad (Edit)", "U2"),
    ],
)
async def test_relinked_edition_of_an_abandoned_song_is_corrected_3814(
    rig, abandoned_key, title, artist
):
    rig.abandon(key=abandoned_key)
    rig.confirm()
    rig.fire(rig.subs[0].cb, "playing", SPOTIFY_RELINKED, title, artist)
    await rig.drain()
    assert len(rig.calls("correct")) == 1
    assert rig.guard.state is GuardState.CORRECTING


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("title", "artist"),
    [
        ("The Riddle (Remastered 2011)", "Someone"),  # edition of the round's song
        ("Different Title", "Else"),  # unrelated track: not an abandoned one
        ("Bello e impossibile Reprise", "Someone"),  # not an edition suffix
    ],
)
async def test_only_the_abandoned_song_is_matched_across_editions_3814(
    rig, title, artist
):
    rig.abandon()
    rig.confirm()
    rig.fire(rig.subs[0].cb, "playing", SPOTIFY_RELINKED, title, artist)
    await rig.drain()
    assert rig.calls("correct") == []


# -- #4124: Music Assistant joins several artists with "/" --------------------


def test_slash_joined_artists_on_a_relinked_id_are_detected_4124(rig):
    rig.guard._normalize = _normalize_for_match  # what the strategy injects
    title = "Indiana Jones Theme"
    stored = "John Williams, Philharmonic Symphony Orchestra, Richard Hayman"
    rig.abandon(key=rig.guard.song_key({"artist": stored, "title": title}))

    stale = rig.guard.stale_start_in(
        SPOTIFY_RELINKED,
        ["q2h9Au8V"],
        title,
        "John Williams/Philharmonic Symphony Orchestra/Richard Hayman",
    )

    assert stale == SKIPPED
