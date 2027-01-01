"""Challenge management for Beatify (artist + movie quiz challenges)."""

from __future__ import annotations

import logging
import random
import re
from dataclasses import dataclass, field
from typing import Any

from custom_components.beatify.const import (
    ARTIST_PARTIAL_POINTS,
    ARTIST_POINTS,
    ARTIST_RACE_POINTS,
    CHALLENGE_BONUS_POINTS,
    MAX_GUESS_LEN,
    RACE_FEED_MAX,
    TITLE_PARTIAL_POINTS,
    TITLE_POINTS,
    TITLE_RACE_POINTS,
)
from custom_components.beatify.game.text_match import (
    STATUS_EXACT,
    STATUS_FUZZY,
    STATUS_NEAR_MISS,
    STATUS_SKIPPED,
    STATUS_WRONG,
    classify_field,
    display_title,
    normalize,
)

# Status stored on a near-miss field once a community vote / host override
# accepts it during resolve_title_artist (Issue #1180). Distinct from the
# raw classification STATUS_* values produced at submit time.
STATUS_NEAR_MISS_ACCEPTED = "near_miss_accepted"

_LOGGER = logging.getLogger(__name__)


# ------------------------------------------------------------------
# Data classes
# ------------------------------------------------------------------


@dataclass
class ArtistChallenge:
    """Artist challenge state for bonus points feature (Epic 20)."""

    correct_artist: str
    options: list[str]  # Shuffled: correct + decoys
    winner: str | None = None
    winner_time: float | None = None

    def to_dict(self, include_answer: bool = False) -> dict[str, Any]:
        """
        Convert to JSON-serializable dictionary.

        Args:
            include_answer: If True, include correct_artist (for REVEAL phase).
                           If False, hide answer (for PLAYING phase).

        """
        result: dict[str, Any] = {
            "options": self.options,
            "winner": self.winner,
        }
        if self.winner_time is not None:
            result["winner_time"] = self.winner_time
        if include_answer:
            result["correct_artist"] = self.correct_artist
        return result

    def get_player_bonus(self, player_name: str) -> int:
        """
        Winner-takes-all bonus for a player (Issue #1723).

        The single fastest correct guesser (the ``winner``) earns
        ``CHALLENGE_BONUS_POINTS``; everyone else earns 0. Mirrors
        ``MovieChallenge.get_player_bonus`` so both side challenges share the
        same "first correct by time gets +N" shape.
        """
        return CHALLENGE_BONUS_POINTS if self.winner == player_name else 0


@dataclass
class MovieChallenge:
    """Movie quiz challenge state for bonus points feature (Issue #28)."""

    correct_movie: str
    options: list[str]  # Shuffled: 3 movie choices (correct + 2 decoys)
    correct_guesses: list[dict[str, Any]] = field(
        default_factory=list
    )  # [{name, time}]
    wrong_guesses: list[dict[str, Any]] = field(default_factory=list)  # [{name, guess}]

    def to_dict(self, include_answer: bool = False) -> dict[str, Any]:
        """
        Convert to JSON-serializable dictionary.

        Args:
            include_answer: If True, include correct_movie and results (for REVEAL).
                           If False, only show options (for PLAYING).

        """
        result: dict[str, Any] = {
            "options": self.options,
        }
        if include_answer:
            result["correct_movie"] = self.correct_movie
            result["results"] = self._build_results()
        return result

    def _build_results(self) -> dict[str, Any]:
        """Build movie quiz results for reveal display (Issue #1723).

        Winner-takes-all: only the single fastest correct guesser is surfaced
        as the winner (with ``CHALLENGE_BONUS_POINTS``), mirroring the artist
        challenge. ``correct_guesses`` is kept sorted fastest-first, so index 0
        is the winner; later-correct guessers earned 0 and are not shown.
        """
        winners = []
        if self.correct_guesses:
            fastest = self.correct_guesses[0]
            winners.append(
                {
                    "name": fastest["name"],
                    "time": round(fastest["time"], 2),
                    "bonus": CHALLENGE_BONUS_POINTS,
                }
            )
        return {
            "winners": winners,
            "wrong_guesses": [
                {"name": g["name"], "guess": g["guess"]} for g in self.wrong_guesses
            ],
        }

    def get_player_bonus(self, player_name: str) -> int:
        """
        Winner-takes-all bonus for a player (Issue #1723).

        The single fastest correct guesser (index 0 of the time-sorted
        ``correct_guesses``) earns ``CHALLENGE_BONUS_POINTS``; every later or
        incorrect guesser earns 0. Ties in submission time are broken
        deterministically by insertion order (the stable sort keeps the earlier
        submitter first).

        Args:
            player_name: Name of the player

        Returns:
            Bonus points (CHALLENGE_BONUS_POINTS for the fastest, else 0)

        """
        if self.correct_guesses and self.correct_guesses[0]["name"] == player_name:
            return CHALLENGE_BONUS_POINTS
        return 0

    def has_correct_guess(self, player_name: str) -> bool:
        """Whether the player named the film, fastest or not (#4070)."""
        return any(g["name"] == player_name for g in self.correct_guesses)


@dataclass
class TitleArtistChallenge:
    """Title & Artist guessing challenge state (Issue #1180).

    Replaces the year guess for the whole game. Title and artist are matched
    independently. ``guesses`` holds the raw text plus the per-field
    classification (exact/fuzzy/near_miss/skipped, and later
    near_miss_accepted once resolved). ``votes`` and ``overrides`` are the
    per-near-miss aggregation state (wired to WS handlers in Phase 4).
    """

    correct_title: str
    correct_artist: str
    # player_name -> {"title": str, "artist": str,
    #                 "title_status": str, "artist_status": str, "ts": float}
    guesses: dict[str, dict[str, Any]] = field(default_factory=dict)
    # nearmiss_id ("player:field") -> {voter_name: accept_bool}
    votes: dict[str, dict[str, bool]] = field(default_factory=dict)
    # nearmiss_id ("player:field") -> host accept_bool
    overrides: dict[str, bool] = field(default_factory=dict)
    resolved: bool = False

    # #4293: only the title is asked for; the artist takes no input and pays 0.
    title_only: bool = False
    # #4325: tiles to pick from instead of typing. None = text input for that
    # field (typed mode, or fewer than two distinct options this round).
    title_options: list[str] | None = None
    artist_options: list[str] | None = None
    correct_title_option: str | None = None

    def classify(self, field_name: str, guess: str) -> str:
        """Classify one submitted field (#4293, #4325).

        A tile pick is right or wrong, never a near miss: two offered titles
        may share a word, and that must not go to the room's vote.
        """
        if field_name == "artist" and self.title_only:
            return STATUS_SKIPPED
        truth = self.correct_title if field_name == "title" else self.correct_artist
        options = self.title_options if field_name == "title" else self.artist_options
        if not options:
            return classify_field(guess, truth)
        if not guess or not guess.strip():
            return STATUS_SKIPPED
        accepted = [truth]
        if field_name == "title" and self.correct_title_option:
            accepted.append(self.correct_title_option)
        picked = normalize(guess[:MAX_GUESS_LEN])
        if any(picked == normalize(value) for value in accepted):
            return STATUS_EXACT
        return STATUS_WRONG

    def choice_dict(self) -> dict[str, Any]:
        """The title-only flag and the tiles, only the keys that are set."""
        payload: dict[str, Any] = {}
        if self.title_only:
            payload["title_only"] = True
        if self.title_options:
            payload["title_options"] = list(self.title_options)
        if self.artist_options:
            payload["artist_options"] = list(self.artist_options)
        return payload

    # --- Race mode (live buzzer variant) -------------------------------------
    # When True this round runs as a first-correct-wins race: unlimited attempts,
    # a live guess feed, and the first player to land each field banks the points
    # (title and artist are raced independently, possibly by different players).
    race_mode: bool = False
    title_winner: str | None = None
    title_winner_ts: float | None = None
    artist_winner: str | None = None
    artist_winner_ts: float | None = None
    # Rolling live feed of every submitted guess (both fields), newest last:
    # [{"player": str, "field": "title"|"artist", "guess": str,
    #   "correct": bool, "ts": float}]. Capped at RACE_FEED_MAX.
    feed: list[dict[str, Any]] = field(default_factory=list)
    # Server time of each player's last accepted race attempt (throttle).
    last_attempt: dict[str, float] = field(default_factory=dict)

    def race_attempt_allowed(
        self, player_name: str, now: float, min_interval: float
    ) -> bool:
        """Accept at most one race attempt per ``min_interval`` per player.

        Records ``now`` when the attempt is allowed, so a rejected attempt does
        not push the next allowed moment further out.
        """
        last = self.last_attempt.get(player_name)
        if last is not None and now - last < min_interval:
            return False
        self.last_attempt[player_name] = now
        return True

    def race_field_done(self, field_name: str) -> bool:
        """Whether a race field is settled (won, or has no truth to guess).

        A song with an empty title/artist truth can never be "won", so treat an
        empty truth as already-done — otherwise the round could only ever end on
        the timer.
        """
        if field_name == "title":
            return self.title_winner is not None or not self.correct_title.strip()
        if self.title_only:
            return True
        return self.artist_winner is not None or not self.correct_artist.strip()

    def race_complete(self) -> bool:
        """True once both race fields are settled (Race mode end condition)."""
        return (
            self.race_mode
            and self.race_field_done("title")
            and self.race_field_done("artist")
        )


# ------------------------------------------------------------------
# Option builder helpers
# ------------------------------------------------------------------


#: Languages with an optional ``movie_choices_<lang>`` list (#3946).
MOVIE_CHOICES_LANGUAGES = ("de", "es", "fr", "it", "nl")


def localize_movie(song: dict[str, Any], language: str | None) -> tuple[str, Any]:
    """
    Return ``(movie, movie_choices)`` in the game language (#3946).

    ``movie_choices_<lang>`` is an optional, positional translation of
    ``movie_choices``: entry *i* is the localized title of entry *i*. The
    correct answer is identified by position, so the localized list is only
    used when it has exactly the same length, every entry is a non-empty
    string, and the correct ``movie`` appears in ``movie_choices``. Anything
    else (absent, malformed, other language, English) falls back to the
    original ``movie`` / ``movie_choices`` unchanged.
    """
    movie = song.get("movie", "")
    movie_choices = song.get("movie_choices", [])
    if language not in MOVIE_CHOICES_LANGUAGES or not isinstance(movie, str):
        return movie, movie_choices

    localized = song.get(f"movie_choices_{language}")
    if (
        not isinstance(localized, list)
        or not isinstance(movie_choices, list)
        or len(localized) != len(movie_choices)
        or not all(isinstance(c, str) and c.strip() for c in localized)
    ):
        return movie, movie_choices

    stripped = [c.strip() if isinstance(c, str) else c for c in movie_choices]
    if movie.strip() not in stripped:
        return movie, movie_choices

    return localized[stripped.index(movie.strip())].strip(), localized


#: The quoted title slot of the templated "linked to the film / series" fun
#: facts, per language, as ``(opening, closing)`` around the English title.
_FUN_FACT_TITLE_SLOTS = {
    "de": (("Film „", "“"), ("Fernsehserie „", "“")),
    "es": (("la película «", "»"), ("la serie «", "»")),
    "fr": (("au film « ", " »"), ("à la série « ", " »")),
    "it": (("al film «", "»"), ("alla serie televisiva «", "»")),
    "nl": (("de film “", "”"), ("de televisieserie “", "”")),
}


def fun_fact_fields(song: dict[str, Any]) -> dict[str, Any]:
    """
    Return ``fun_fact`` and ``fun_fact_<lang>`` as they go to the screens.

    The templated fun facts quote the English film title, while the movie quiz
    shows the one from ``movie_choices_<lang>`` (#4069). Swap the title in that
    quoted slot only: running text is left alone, because there the same words
    are often a song title ("Help!") or a deliberate original title.
    """
    fields = {"fun_fact": song.get("fun_fact", "")}
    movie = song.get("movie")
    for language, slots in _FUN_FACT_TITLE_SLOTS.items():
        fact = song.get(f"fun_fact_{language}", "")
        if isinstance(fact, str) and isinstance(movie, str) and movie:
            localized = localize_movie(song, language)[0]
            for opening, closing in slots:
                fact = fact.replace(
                    f"{opening}{movie}{closing}", f"{opening}{localized}{closing}"
                )
        fields[f"fun_fact_{language}"] = fact
    return fields


def build_movie_options(
    song: dict[str, Any], language: str | None = None
) -> list[str] | None:
    """
    Build shuffled movie options from song data (Issue #28).

    Args:
        song: Song dictionary with 'movie' and 'movie_choices'
        language: Game language; picks ``movie_choices_<lang>`` when present (#3946)

    Returns:
        Shuffled list of movie options, or None if insufficient data

    """
    movie, movie_choices = localize_movie(song, language)
    if isinstance(movie, str):
        movie = movie.strip()
    else:
        movie = ""

    # Validate required data
    if not movie:
        return None

    if not movie_choices or not isinstance(movie_choices, list):
        return None

    # Filter valid choices and deduplicate while preserving order
    valid_choices = list(
        dict.fromkeys(
            c.strip() for c in movie_choices if isinstance(c, str) and c.strip()
        )
    )

    # Ensure correct movie is included
    if movie not in valid_choices:
        valid_choices.insert(0, movie)

    if len(valid_choices) < 2:
        return None

    # Trim to exactly 3 options (correct + 2 decoys), keeping correct movie
    if len(valid_choices) > 3:
        others = [c for c in valid_choices if c != movie]
        valid_choices = [movie] + others[:2]

    # Shuffle and return
    random.shuffle(valid_choices)

    return valid_choices


def build_artist_options(song: dict[str, Any]) -> list[str] | None:
    """
    Build shuffled artist options from song data (Story 20.2).

    Args:
        song: Song dictionary with 'artist' and optional 'alt_artists'

    Returns:
        Shuffled list of artist options, or None if insufficient data

    """
    artist = song.get("artist", "")
    if isinstance(artist, str):
        artist = artist.strip()
    else:
        artist = ""

    alt_artists = song.get("alt_artists", [])

    # Validate required data
    if not artist:
        return None

    if not alt_artists or not isinstance(alt_artists, list):
        return None

    # Filter valid alternatives, deduplicating case-insensitively and dropping
    # any alt that equals the correct artist (a duplicated correct answer in the
    # options would leak the truth / break the single-correct-choice contract).
    seen = {artist.lower()}
    valid_alts: list[str] = []
    for a in alt_artists:
        if not isinstance(a, str):
            continue
        stripped = a.strip()
        if not stripped or stripped.lower() in seen:
            continue
        seen.add(stripped.lower())
        valid_alts.append(stripped)

    if not valid_alts:
        # No distinct decoy remains after dedup — challenge would be trivial.
        return None

    # Build and shuffle options
    options = [artist] + valid_alts
    random.shuffle(options)

    return options


# ------------------------------------------------------------------
# Title & Artist tiles (#4325)
# ------------------------------------------------------------------

#: Tiles per field, the right answer included.
CHOICE_OPTION_COUNT = 4
#: Wrong titles preferably come from this many years around the song's year.
CHOICE_YEAR_WINDOW = 5

# Where the primary artist ends: "A feat. B", "A ft. B", "A & B", "A with B".
_SECOND_ARTIST_RE = re.compile(
    r"\s+(?:&|with\b|feat\b\.?|ft\b\.?|featuring\b)"
    r"|\s*[(\[](?:with|feat|ft|featuring)\b",
    re.IGNORECASE,
)


def primary_artist(artist: Any) -> str:
    """Return the first-named artist ("" when there is none)."""
    if not isinstance(artist, str):
        return ""
    return _SECOND_ARTIST_RE.split(artist.strip(), maxsplit=1)[0].strip()


def _option_key(value: str) -> str:
    """Two options with the same key look like the same answer."""
    return normalize(value) or value.casefold()


def _pick_options(
    correct: str, preferred: list[str], fallback: list[str]
) -> list[str] | None:
    """Shuffle ``correct`` with up to three distinct wrong answers.

    ``preferred`` is used up before ``fallback``. None when there is no wrong
    answer at all: a single tile would give the round away.
    """
    if not correct:
        return None
    options = [correct]
    seen = {_option_key(correct)}
    for source in (preferred, fallback):
        for value in random.sample(source, len(source)):
            if len(options) >= CHOICE_OPTION_COUNT:
                break
            key = _option_key(value)
            if key not in seen:
                seen.add(key)
                options.append(value)
    if len(options) < 2:
        return None
    random.shuffle(options)
    return options


def _other_songs(
    song: dict[str, Any], pool: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """The other songs of the playlist ``song`` came from."""
    source = song.get("_playlist_source")
    return [s for s in pool if s is not song and s.get("_playlist_source") == source]


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def build_title_choices(
    song: dict[str, Any], pool: list[dict[str, Any]]
) -> tuple[list[str] | None, str]:
    """Return ``(title tiles or None, the right tile's text)`` for ``song``."""
    title = _text(song.get("title"))
    correct = display_title(title) if title else ""
    year = song.get("year")
    near: list[str] = []
    other: list[str] = []
    for entry in _other_songs(song, pool):
        name = _text(entry.get("title"))
        if not name:
            continue
        their_year = entry.get("year")
        close = (
            isinstance(year, int)
            and isinstance(their_year, int)
            and abs(year - their_year) <= CHOICE_YEAR_WINDOW
        )
        (near if close else other).append(display_title(name))
    return _pick_options(correct, near, other), correct


def build_artist_choices(
    song: dict[str, Any], pool: list[dict[str, Any]]
) -> list[str] | None:
    """Artist tiles: ``alt_artists`` first, then the playlist's other artists."""
    artist = _text(song.get("artist"))
    own = primary_artist(artist).casefold()

    def _others(values: list[Any]) -> list[str]:
        return [
            v for v in map(_text, values) if v and primary_artist(v).casefold() != own
        ]

    alt = song.get("alt_artists")
    return _pick_options(
        artist,
        _others(alt if isinstance(alt, list) else []),
        _others([s.get("artist") for s in _other_songs(song, pool)]),
    )


# ------------------------------------------------------------------
# ChallengeManager
# ------------------------------------------------------------------


class ChallengeManager:
    """Manages artist challenge and movie quiz challenge state."""

    def __init__(self) -> None:
        """Initialize challenge manager with default state."""
        self.artist_challenge: ArtistChallenge | None = None
        self.artist_challenge_enabled: bool = False

        self.movie_challenge: MovieChallenge | None = None
        self.movie_quiz_enabled: bool = False
        # Game language, set by the game state before each round (#3946).
        self.language: str = "en"

        # Issue #1180: Title & Artist guessing mode
        self.title_artist_mode: bool = False
        # Race variant of Title & Artist mode (live buzzer, first-correct-wins).
        # Implies title_artist_mode (the round still needs the title/artist
        # challenge built), so it is never enabled on its own.
        self.title_artist_race_mode: bool = False
        self.title_artist_challenge: TitleArtistChallenge | None = None
        # #4293 / #4325: Title only, and picking tiles instead of typing. Both
        # only count while title_artist_mode is on.
        self.title_only_mode: bool = False
        self.title_artist_choice_mode: bool = False
        # The game's songs, for wrong answers. Set before each round.
        self.song_pool: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------

    def configure(
        self,
        *,
        artist_challenge_enabled: bool = True,
        movie_quiz_enabled: bool = True,
        title_artist_mode: bool = False,
        title_artist_race_mode: bool = False,
        title_only_mode: bool = False,
        title_artist_choice_mode: bool = False,
    ) -> None:
        """
        Set challenge configuration for a new game.

        Args:
            artist_challenge_enabled: Whether to enable artist guessing
            movie_quiz_enabled: Whether to enable movie quiz bonus
            title_artist_mode: Whether title/artist guessing replaces the year guess
            title_artist_race_mode: Whether the title/artist round runs as a live
                first-correct-wins race. Implies title_artist_mode.
            title_only_mode: Ask for the title only (#4293)
            title_artist_choice_mode: Pick from tiles instead of typing (#4325).
                A race wins over it.

        """
        # Race mode is a variant of title/artist mode — it still needs the
        # title/artist challenge built each round, so enabling it forces the
        # base mode on regardless of the base flag.
        self.title_artist_race_mode = title_artist_race_mode
        title_artist_mode = title_artist_mode or title_artist_race_mode

        # Title & Artist mode already asks players for the artist directly, so
        # the artist multiple-choice challenge must never run alongside it —
        # otherwise the broadcast options leak the correct artist (and the +5
        # ack path is dead anyway). Enforce this server-side, not just in the
        # admin UI, so the options never reach clients in TA mode.
        self.artist_challenge_enabled = (
            artist_challenge_enabled and not title_artist_mode
        )
        self.artist_challenge = None

        self.movie_quiz_enabled = movie_quiz_enabled
        self.movie_challenge = None

        self.title_artist_mode = title_artist_mode
        self.title_artist_challenge = None
        self.title_only_mode = title_only_mode
        self.title_artist_choice_mode = title_artist_choice_mode

    def reset(self) -> None:
        """Reset challenge state (for game reset / end)."""
        self.artist_challenge = None
        self.artist_challenge_enabled = True  # Reset to default (Story 20.7)

        self.movie_challenge = None
        self.movie_quiz_enabled = True  # Reset to default

        # Issue #1180: Title & Artist mode is opt-in, default off
        self.title_artist_challenge = None
        self.title_artist_mode = False
        self.title_artist_race_mode = False
        self.title_only_mode = False
        self.title_artist_choice_mode = False
        self.song_pool = []

    # ------------------------------------------------------------------
    # Round initialization
    # ------------------------------------------------------------------

    def init_round(self, song: dict[str, Any]) -> None:
        """
        Initialize challenges for a new round.

        Args:
            song: Song dict with artist/movie info from playlist

        """
        self.artist_challenge = self._init_artist_challenge(song)
        self.movie_challenge = self._init_movie_challenge(song)
        self.title_artist_challenge = self._init_title_artist_challenge(song)

    def _init_title_artist_challenge(
        self, song: dict[str, Any]
    ) -> TitleArtistChallenge | None:
        """
        Initialize the title/artist challenge for a round (Issue #1180).

        Args:
            song: Song dict with title/artist info from playlist

        Returns:
            TitleArtistChallenge instance or None if mode disabled.

        """
        if not self.title_artist_mode:
            return None

        title = song.get("title", "")
        title = title.strip() if isinstance(title, str) else ""
        artist = song.get("artist", "")
        artist = artist.strip() if isinstance(artist, str) else ""

        challenge = TitleArtistChallenge(
            correct_title=title,
            correct_artist=artist,
            guesses={},
            votes={},
            overrides={},
            race_mode=self.title_artist_race_mode,
            title_only=self.title_only_mode,
        )
        if self.title_artist_choice_mode and not self.title_artist_race_mode:
            options, correct = build_title_choices(song, self.song_pool)
            challenge.title_options = options
            if options:
                challenge.correct_title_option = correct
            if not self.title_only_mode:
                challenge.artist_options = build_artist_choices(song, self.song_pool)
        return challenge

    def _init_artist_challenge(self, song: dict[str, Any]) -> ArtistChallenge | None:
        """
        Initialize artist challenge for a round (Story 20.2).

        Args:
            song: Song dict with artist info from playlist

        Returns:
            ArtistChallenge instance or None if artist challenge disabled
            or song lacks alt_artists data.

        """
        if not self.artist_challenge_enabled:
            return None

        options = build_artist_options(song)

        if not options or len(options) < 2:
            _LOGGER.debug("Skipping artist challenge: insufficient options")
            return None

        artist = song.get("artist", "")
        if isinstance(artist, str):
            artist = artist.strip()
        else:
            artist = ""

        return ArtistChallenge(
            correct_artist=artist,
            options=options,
            winner=None,
            winner_time=None,
        )

    def _init_movie_challenge(self, song: dict[str, Any]) -> MovieChallenge | None:
        """
        Initialize movie quiz challenge for a round (Issue #28).

        Args:
            song: Song dict with movie info from playlist

        Returns:
            MovieChallenge instance or None if movie quiz disabled
            or song lacks movie_choices data.

        """
        if not self.movie_quiz_enabled:
            return None

        options = build_movie_options(song, self.language)

        if not options or len(options) < 2:
            _LOGGER.debug("Skipping movie quiz: insufficient options")
            return None

        movie, _choices = localize_movie(song, self.language)
        if isinstance(movie, str):
            movie = movie.strip()
        else:
            movie = ""

        if not movie:
            return None

        return MovieChallenge(
            correct_movie=movie,
            options=options,
            correct_guesses=[],
            wrong_guesses=[],
        )

    # ------------------------------------------------------------------
    # Guess submission
    # ------------------------------------------------------------------

    def submit_artist_guess(
        self, player_name: str, artist: str, guess_time: float
    ) -> dict[str, Any]:
        """
        Submit artist guess for bonus points (Story 20.3).

        Args:
            player_name: Name of player guessing
            artist: Artist name guessed
            guess_time: Timestamp of guess

        Returns:
            Dict with keys: correct (bool), first (bool), winner (str|None)

        Raises:
            ValueError: If no artist challenge active

        """
        if not self.artist_challenge:
            raise ValueError("No artist challenge active")

        # Case-insensitive comparison
        correct = artist.strip().lower() == self.artist_challenge.correct_artist.lower()

        result: dict[str, Any] = {
            "correct": correct,
            "first": False,
            "winner": self.artist_challenge.winner,
        }

        if correct and not self.artist_challenge.winner:
            # First correct guess!
            self.artist_challenge.winner = player_name
            self.artist_challenge.winner_time = guess_time
            result["first"] = True
            result["winner"] = player_name
            _LOGGER.info("Artist challenge won by %s", player_name)

        return result

    def submit_movie_guess(
        self,
        player_name: str,
        movie: str,
        guess_time: float,
        round_start_time: float | None,
    ) -> dict[str, Any]:
        """
        Submit movie guess for bonus points (Issue #28).

        Uses server-side timing. Correct guesses are ranked by speed, but only
        the single fastest correct guesser earns CHALLENGE_BONUS_POINTS —
        winner-takes-all (Issue #1723). ``rank`` is still reported so the client
        can tell the winner from later-correct players.

        Args:
            player_name: Name of player guessing
            movie: Movie title guessed
            guess_time: Server timestamp of guess (time.time())
            round_start_time: Round start timestamp for elapsed time calculation

        Returns:
            Dict with keys: correct (bool), rank (int|None),
            bonus (int), already_guessed (bool)

        Raises:
            ValueError: If no movie challenge active

        """
        if not self.movie_challenge:
            raise ValueError("No movie challenge active")

        # Check if player already guessed
        for g in self.movie_challenge.correct_guesses:
            if g["name"] == player_name:
                return {
                    "correct": True,
                    "already_guessed": True,
                    "rank": None,
                    "bonus": 0,
                }
        for g in self.movie_challenge.wrong_guesses:
            if g["name"] == player_name:
                return {
                    "correct": False,
                    "already_guessed": True,
                    "rank": None,
                    "bonus": 0,
                }

        # Calculate elapsed time from round start (server-side timing)
        elapsed = 0.0
        if round_start_time is not None:
            elapsed = guess_time - round_start_time

        # Case-insensitive comparison
        correct = movie.strip().lower() == self.movie_challenge.correct_movie.lower()

        result: dict[str, Any] = {
            "correct": correct,
            "already_guessed": False,
            "rank": None,
            "bonus": 0,
        }

        if correct:
            self.movie_challenge.correct_guesses.append(
                {"name": player_name, "time": elapsed}
            )
            # Sort by time (fastest first) - ensures ranking is consistent
            self.movie_challenge.correct_guesses.sort(key=lambda g: g["time"])
            # Determine rank (0-indexed position)
            rank = next(
                i
                for i, g in enumerate(self.movie_challenge.correct_guesses)
                if g["name"] == player_name
            )
            # Winner-takes-all: only the fastest correct guess (rank 0) pays.
            bonus = CHALLENGE_BONUS_POINTS if rank == 0 else 0
            result["rank"] = rank + 1  # 1-indexed for display
            result["bonus"] = bonus
            _LOGGER.info(
                "Movie quiz correct by %s (rank #%d, +%d bonus, %.2fs)",
                player_name,
                rank + 1,
                bonus,
                elapsed,
            )
        else:
            self.movie_challenge.wrong_guesses.append(
                {"name": player_name, "guess": movie.strip()}
            )
            _LOGGER.debug(
                "Movie quiz wrong by %s: '%s' (correct: '%s')",
                player_name,
                movie.strip(),
                self.movie_challenge.correct_movie,
            )

        return result

    # ------------------------------------------------------------------
    # Title & Artist guess submission + voting (Issue #1180)
    # ------------------------------------------------------------------

    def submit_title_artist_guess(
        self, player_name: str, title: str, artist: str, ts: float
    ) -> dict[str, str]:
        """
        Submit a title + artist guess; classify each field independently.

        Args:
            player_name: Name of the player guessing
            title: Raw title guess (may be empty)
            artist: Raw artist guess (may be empty)
            ts: Server timestamp of the submission

        Returns:
            Dict with keys: title_status, artist_status
            (each in exact|fuzzy|near_miss|skipped)

        Raises:
            ValueError: If no title/artist challenge active

        """
        if not self.title_artist_challenge:
            raise ValueError("No title/artist challenge active")

        if self.title_artist_challenge.title_only:
            artist = ""
        title_status = self.title_artist_challenge.classify("title", title)
        artist_status = self.title_artist_challenge.classify("artist", artist)

        self.title_artist_challenge.guesses[player_name] = {
            "title": title,
            "artist": artist,
            "title_status": title_status,
            "artist_status": artist_status,
            "ts": ts,
        }

        return {"title_status": title_status, "artist_status": artist_status}

    def submit_race_guess(
        self, player_name: str, title: str, artist: str, ts: float
    ) -> dict[str, Any]:
        """Submit one attempt in Race mode; classify each field and race for it.

        Unlimited attempts: a player may call this repeatedly. Each non-empty
        field is classified and pushed to the live feed. The FIRST player to
        land a field (exact/fuzzy) claims it — later correct guesses on an
        already-won field do not steal it. Title and artist are raced
        independently, so different players can win them.

        Args:
            player_name: Name of the player guessing
            title: Raw title guess (may be empty to guess only the artist)
            artist: Raw artist guess (may be empty to guess only the title)
            ts: Server timestamp of the submission

        Returns:
            Dict with keys: title_status, artist_status (each an exact|fuzzy|
            near_miss|wrong|skipped classification of THIS attempt), won_title,
            won_artist (bool — whether THIS attempt claimed the field).

        Raises:
            ValueError: If no title/artist challenge active

        """
        if not self.title_artist_challenge:
            raise ValueError("No title/artist challenge active")

        ch = self.title_artist_challenge
        if ch.title_only:
            artist = ""
        result: dict[str, Any] = {
            "title_status": STATUS_SKIPPED,
            "artist_status": STATUS_SKIPPED,
            "won_title": False,
            "won_artist": False,
        }

        for field_name, raw, truth in (
            ("title", title, ch.correct_title),
            ("artist", artist, ch.correct_artist),
        ):
            if not raw or not raw.strip():
                continue
            value = raw.strip()[:MAX_GUESS_LEN]
            status = classify_field(value, truth)
            result[f"{field_name}_status"] = status
            correct = status in (STATUS_EXACT, STATUS_FUZZY)

            winner_attr = f"{field_name}_winner"
            if correct and getattr(ch, winner_attr) is None:
                setattr(ch, winner_attr, player_name)
                setattr(ch, f"{field_name}_winner_ts", ts)
                result[f"won_{field_name}"] = True
                _LOGGER.info("Race: %s won the %s (%r)", player_name, field_name, value)

            ch.feed.append(
                {
                    "player": player_name,
                    "field": field_name,
                    "guess": value,
                    "correct": correct,
                    "ts": ts,
                }
            )

        # Keep only the most recent RACE_FEED_MAX entries so a spammer cannot
        # grow the broadcast state frame without bound.
        if len(ch.feed) > RACE_FEED_MAX:
            del ch.feed[:-RACE_FEED_MAX]

        return result

    def race_complete(self) -> bool:
        """Whether the current Race round is over (both fields settled)."""
        if not self.title_artist_challenge:
            return False
        return self.title_artist_challenge.race_complete()

    def register_title_artist_vote(
        self,
        voter_name: str,
        nearmiss_id: str,
        accept: bool,  # noqa: FBT001
    ) -> None:
        """
        Record one player's vote on a near-miss (Issue #1180).

        Wired to the WS vote handler in Phase 4. A no-op if there is no
        active challenge.

        Args:
            voter_name: Name of the voting player
            nearmiss_id: "player:field" identifier of the near-miss
            accept: True for 👍 (accept), False for 👎 (reject)

        """
        if not self.title_artist_challenge:
            return
        self.title_artist_challenge.votes.setdefault(nearmiss_id, {})[voter_name] = (
            accept
        )

    def set_title_artist_override(
        self,
        nearmiss_id: str,
        accept: bool,  # noqa: FBT001
    ) -> None:
        """
        Record a host override for a near-miss (Issue #1180).

        Wired to the WS override handler in Phase 4. A no-op if there is no
        active challenge.

        Args:
            nearmiss_id: "player:field" identifier of the near-miss
            accept: True to accept, False to reject

        """
        if not self.title_artist_challenge:
            return
        self.title_artist_challenge.overrides[nearmiss_id] = accept

    def get_near_misses(self) -> list[dict[str, Any]]:
        """
        Return every near-miss field across all players (Issue #1180).

        Returns:
            List of dicts: {id, player, field, guess, votes_yes, votes_no}.
            ``field`` is "title" or "artist". Empty list if no active
            challenge or no near-misses.

        """
        if not self.title_artist_challenge:
            return []

        near_misses: list[dict[str, Any]] = []

        for player_name, guess in self.title_artist_challenge.guesses.items():
            for field_name in ("title", "artist"):
                if guess[f"{field_name}_status"] != STATUS_NEAR_MISS:
                    continue
                nearmiss_id = f"{player_name}:{field_name}"
                cast = self.title_artist_challenge.votes.get(nearmiss_id, {})
                votes_yes = sum(1 for v in cast.values() if v)
                votes_no = sum(1 for v in cast.values() if not v)
                near_misses.append(
                    {
                        "id": nearmiss_id,
                        "player": player_name,
                        "field": field_name,
                        "guess": guess[field_name],
                        "votes_yes": votes_yes,
                        "votes_no": votes_no,
                    }
                )
        return near_misses

    def has_near_misses(self) -> bool:
        """Whether any field is currently a near-miss (Issue #1180)."""
        return bool(self.get_near_misses())

    def get_near_miss_outcomes(self) -> list[dict[str, Any]]:
        """Return the resolved verdict for every near-miss that went to a vote.

        Only populated AFTER the challenge is resolved — while voting is open the
        live tally lives in ``get_near_misses`` instead. Accepted near-misses flip
        to ``near_miss_accepted`` (and drop out of ``get_near_misses``), so without
        this the client can't show "accepted ✓ +5"; rejected fields stay
        ``near_miss``. Both are surfaced here with their final tally and points
        (Issue #1180, #1243).

        Returns:
            List of dicts: {id, player, field, guess, votes_yes, votes_no,
            accepted, points}. Empty list if there is no challenge, it is not
            yet resolved, or nothing went to a vote.

        """
        if not self.title_artist_challenge or not self.title_artist_challenge.resolved:
            return []

        outcomes: list[dict[str, Any]] = []
        for player_name, guess in self.title_artist_challenge.guesses.items():
            for field_name in ("title", "artist"):
                status = guess[f"{field_name}_status"]
                # exact / fuzzy / skipped were never near-misses — skip them.
                if status not in (STATUS_NEAR_MISS, STATUS_NEAR_MISS_ACCEPTED):
                    continue
                nearmiss_id = f"{player_name}:{field_name}"
                cast = self.title_artist_challenge.votes.get(nearmiss_id, {})
                accepted = status == STATUS_NEAR_MISS_ACCEPTED
                if field_name == "title":
                    points = TITLE_PARTIAL_POINTS if accepted else 0
                else:
                    points = ARTIST_PARTIAL_POINTS if accepted else 0
                outcomes.append(
                    {
                        "id": nearmiss_id,
                        "player": player_name,
                        "field": field_name,
                        "guess": guess[field_name],
                        "votes_yes": sum(1 for v in cast.values() if v),
                        "votes_no": sum(1 for v in cast.values() if not v),
                        "accepted": accepted,
                        "points": points,
                    }
                )
        return outcomes

    def resolve_title_artist(self, *, accept_unvoted: bool = False) -> None:
        """
        Finalize all near-misses and mark the challenge resolved (Issue #1180).

        Per near-miss field, accept if:
          * a host override is present -> use the override value; else
          * cast votes exist and 👍 / (👍 + 👎) >= 0.5 (majority of cast).
        Default with no votes and no override -> reject, unless
        ``accept_unvoted`` (#3491: nobody was allowed to vote, a solo game)
        -> accept.

        Accepted fields get their status set to "near_miss_accepted" so
        title_artist_points awards partial credit. Idempotent: a no-op if
        there is no active challenge or it is already resolved.

        """
        if not self.title_artist_challenge or self.title_artist_challenge.resolved:
            return

        for near_miss in self.get_near_misses():
            nearmiss_id = near_miss["id"]
            override = self.title_artist_challenge.overrides.get(nearmiss_id)
            if override is not None:
                accepted = override
            else:
                yes = near_miss["votes_yes"]
                no = near_miss["votes_no"]
                total = yes + no
                if total == 0:
                    accepted = accept_unvoted
                else:
                    accepted = (yes / total) >= 0.5

            if accepted:
                player = near_miss["player"]
                field_name = near_miss["field"]
                self.title_artist_challenge.guesses[player][f"{field_name}_status"] = (
                    STATUS_NEAR_MISS_ACCEPTED
                )

        self.title_artist_challenge.resolved = True

    def title_artist_points(self, player_name: str) -> tuple[int, int]:
        """
        Return (title_pts, artist_pts) for a player (Issue #1180).

        exact/fuzzy -> full points; near_miss_accepted -> partial points;
        anything else (near_miss/skipped/unknown) -> 0.

        Args:
            player_name: Name of the player

        Returns:
            (title_pts, artist_pts)

        """
        if not self.title_artist_challenge:
            return 0, 0

        # Race mode: only the first correct guesser of each field banks points,
        # and both fields are worth the same. There is no partial credit.
        if self.title_artist_challenge.race_mode:
            title_pts = (
                TITLE_RACE_POINTS
                if self.title_artist_challenge.title_winner == player_name
                else 0
            )
            artist_pts = (
                ARTIST_RACE_POINTS
                if self.title_artist_challenge.artist_winner == player_name
                else 0
            )
            return title_pts, artist_pts

        guess = self.title_artist_challenge.guesses.get(player_name)
        if not guess:
            return 0, 0

        title_pts = self._field_points(
            guess["title_status"], TITLE_POINTS, TITLE_PARTIAL_POINTS
        )
        artist_pts = self._field_points(
            guess["artist_status"], ARTIST_POINTS, ARTIST_PARTIAL_POINTS
        )
        return title_pts, artist_pts

    def title_artist_status(self, player_name: str, field: str = "title") -> str:
        """
        Return the stored field status for a player (Issue #1180).

        Defaults to the title field (used by scoring to decide streak
        "correct"); pass field="artist" for the artist status. Returns
        "skipped" if the player has no stored guess.

        """
        if not self.title_artist_challenge:
            return STATUS_SKIPPED

        # Race mode has no stored per-player guess; a field "counts" only for the
        # player who won it. This keeps the streak/superlative machinery (which
        # reads these statuses) coherent — the winner is EXACT, everyone else
        # skipped for that field.
        if self.title_artist_challenge.race_mode:
            winner = getattr(self.title_artist_challenge, f"{field}_winner", None)
            return STATUS_EXACT if winner == player_name else STATUS_SKIPPED

        guess = self.title_artist_challenge.guesses.get(player_name)
        if not guess:
            return STATUS_SKIPPED
        return guess[f"{field}_status"]

    def title_artist_round_result(self, player_name: str) -> str:
        """Classify a player's title/artist round for the share grid (#1373).

        Returns one of "exact" / "scored" / "close" / "missed" from the stored
        field statuses, mirroring _field_points scoring:

        * "exact"  — both fields exact.
        * "scored" — at least one field earned full points (exact or fuzzy).
        * "close"  — only accepted near-miss(es) earned partial points.
        * "missed" — nothing earned points.

        In title/artist mode player.years_off is always None, so the year-mode
        round_results classifier in _score_round marks every round "missed".
        This routes round_results off the field statuses instead.
        """
        title_status = self.title_artist_status(player_name, "title")
        artist_status = self.title_artist_status(player_name, "artist")
        full = (STATUS_EXACT, STATUS_FUZZY)
        challenge = self.title_artist_challenge
        if challenge and challenge.title_only:
            artist_status = title_status
        if title_status == STATUS_EXACT and artist_status == STATUS_EXACT:
            return "exact"
        if title_status in full or artist_status in full:
            return "scored"
        if STATUS_NEAR_MISS_ACCEPTED in (title_status, artist_status):
            return "close"
        return "missed"

    @staticmethod
    def _field_points(status: str, full: int, partial: int) -> int:
        """Map a stored field status to awarded points."""
        if status in (STATUS_EXACT, STATUS_FUZZY):
            return full
        if status == STATUS_NEAR_MISS_ACCEPTED:
            return partial
        return 0

    def _race_dict(self, *, include_answer: bool) -> dict[str, Any]:
        """Build the Race-mode payload for the broadcast state.

        Always carries the live guess feed and who has solved each field so far.
        The correct answer is included only at REVEAL (``include_answer``); during
        PLAYING it must stay hidden or the race is spoiled. Assumes a race
        challenge is active (callers guard on ``race_mode``).
        """
        ch = self.title_artist_challenge
        assert ch is not None  # noqa: S101 — callers guard on race_mode
        # A correct guess IS the answer (or a fuzzy spelling of it). During
        # PLAYING its text is withheld from the room — the feed only says who
        # landed which field — or a solved title would hand everyone the
        # artist. The text comes back at REVEAL with the answer (#3557).
        if include_answer:
            feed = [dict(entry) for entry in ch.feed]
        else:
            feed = [
                {**entry, "guess": None} if entry["correct"] else dict(entry)
                for entry in ch.feed
            ]
        payload: dict[str, Any] = {
            "title_winner": ch.title_winner,
            "artist_winner": ch.artist_winner,
            "title_solved": ch.race_field_done("title"),
            "artist_solved": ch.race_field_done("artist"),
            "feed": feed,
            "points": {"title": TITLE_RACE_POINTS, "artist": ARTIST_RACE_POINTS},
        }
        if ch.title_only:
            payload["title_only"] = True
        if include_answer:
            payload["correct_title"] = ch.correct_title
            payload["correct_artist"] = ch.correct_artist
        return payload

    # ------------------------------------------------------------------
    # State serialization helpers
    # ------------------------------------------------------------------

    def get_artist_challenge_dict(
        self, *, include_answer: bool
    ) -> dict[str, Any] | None:
        """
        Get artist challenge state for broadcast, or None if inactive.

        Args:
            include_answer: If True, include correct_artist (for REVEAL phase).

        """
        if self.artist_challenge_enabled and self.artist_challenge:
            return self.artist_challenge.to_dict(include_answer=include_answer)
        return None

    def get_movie_challenge_dict(
        self, *, include_answer: bool
    ) -> dict[str, Any] | None:
        """
        Get movie challenge state for broadcast, or None if inactive.

        Args:
            include_answer: If True, include correct_movie and results (for REVEAL).

        """
        if self.movie_quiz_enabled and self.movie_challenge:
            return self.movie_challenge.to_dict(include_answer=include_answer)
        return None

    def get_title_artist_challenge_dict(
        self, *, include_answer: bool
    ) -> dict[str, Any] | None:
        """
        Get title/artist challenge state for broadcast, or None if inactive (#1180).

        PLAYING (include_answer=False): ``{"active": True}`` with NO truth, or
        None when the mode/challenge is inactive. REVEAL (include_answer=True):
        truth + per-player results + (Phase 4) voting state. ``near_misses`` and
        ``voting_open`` are emitted as empty/False here and filled by Phase 4.

        Args:
            include_answer: If True, include the truth + results (for REVEAL).

        """
        if not self.title_artist_mode or self.title_artist_challenge is None:
            return None

        if not include_answer:
            payload: dict[str, Any] = {
                "active": True,
                **self.title_artist_challenge.choice_dict(),
            }
            # Race mode broadcasts a live view mid-round: the guess feed and who
            # has solved each field so far — but never the correct answer yet.
            if self.title_artist_challenge.race_mode:
                payload["race"] = self._race_dict(include_answer=False)
            return payload

        if self.title_artist_challenge.race_mode:
            # Race mode has no per-player near-miss results / vote cards; the
            # REVEAL just shows the answer and who won each field.
            return {
                **self.title_artist_challenge.choice_dict(),
                "correct_title": self.title_artist_challenge.correct_title,
                "correct_artist": self.title_artist_challenge.correct_artist,
                "results": [],
                "near_misses": [],
                "near_miss_outcomes": [],
                "voting_open": False,
                "vote_seconds_remaining": 0,
                "race": self._race_dict(include_answer=True),
            }

        results = [
            {
                "player": name,
                "title": g.get("title", ""),
                "artist": g.get("artist", ""),
                "title_status": g.get("title_status", ""),
                "artist_status": g.get("artist_status", ""),
            }
            for name, g in self.title_artist_challenge.guesses.items()
        ]
        payload = self.title_artist_challenge.choice_dict()
        if self.title_artist_challenge.correct_title_option:
            payload["correct_title_option"] = (
                self.title_artist_challenge.correct_title_option
            )
        return {
            **payload,
            "correct_title": self.title_artist_challenge.correct_title,
            "correct_artist": self.title_artist_challenge.correct_artist,
            "results": results,
            "near_misses": [],
            "near_miss_outcomes": [],
            "voting_open": False,
            "vote_seconds_remaining": 0,
        }
