# Changelog

All notable changes to Beatify are documented here. For detailed release notes, see the individual files in `docs/` or the [Releases page](https://github.com/mholzi/beatify/releases).

## [Unreleased]

## [5.1.8-rc2] - 2027-01-02

Second candidate for 5.1.8: five fixes from the rc1 live test.

### Fixed
- **Waiting names on the TV** (#4352): with two players still guessing in a "♪ Song" round, each name is only shortened as far as needed and a short one stays whole.
- **Title only on the admin page** (#4353): a correct title now reads "Nailed it!" in "All Guesses", as on the player's phone, instead of "Got one!".
- **Choose tiles on the phone** (#4354): the title and artist tiles in Title & Artist sit centred, with the same margin on both sides.
- **Tour in Choose and Title only games** (#4355): the "Name that tune" card now says to pick from tiles and drops the room-vote line in Choose games, and leaves out the artist in Title only games.
- **Photo finish highlight** (#4356): the end-of-game "Photo finish" line now compares the running totals, so it only appears when the scores really are close.

## [5.1.8-rc1] - 2027-01-02

First candidate for 5.1.8: pick answers from tiles in Title & Artist, and long names that stay readable on the TV.

### Added
- **Tiles and Title only in Title & Artist** (#4325, #4293): players can choose the title and artist from tiles instead of typing, and the artist can be left out. Title only switches itself on when every selected song is by one artist. Thanks to **@Dingosworld** for asking.

### Fixed
- **Long names on the TV** (#4345): in a "♪ Song" round at 1280x800, "· thinking" now moves under a long name instead of squeezing it to a few letters, and the "Waiting for" line no longer leaves a gap before the comma.

## [5.1.7] - 2027-01-01

Guess at your own pace, and a lobby that follows your choices.

### ♪ A round timer that lets the whole song play

Pick "♪ Song" as the time to guess and nobody watches a countdown: the round ends when everyone has answered or the song is over, even if Music Assistant keeps playing. The TV shows who is still thinking. On TV screen and This phone rounds stay at 30 seconds, and the setup now says why. Thanks to **@olgru** and **@Dingosworld** for asking.

### 🎵 The lobby keeps up with you

Switching an open lobby to My Music plays your library. Alexa speakers show the right cover, the Beatify sensors speak your language, thanks to **@the-cyberspace**, and Latin Night joins the playlists.

## [5.1.7-rc3] - 2027-01-01

Third candidate for 5.1.7: two fixes from the rc2 live test for the new "♪ Song" round.

### Fixed
- **"♪ Song" round with autoplay** (#4340): when Music Assistant goes on with similar tracks ("Don't stop the music"), the round now ends as soon as the speaker moves to another track, and Beatify stops that track before the reveal. Before, the round waited for the 6-minute cap.
- **Waiting names on the TV** (#4341): in a "♪ Song" round every waiting player's name is shown, each shortened on its own if needed, and "· thinking" in the leaderboard stays visible.

## [5.1.7-rc2] - 2027-01-01

Second candidate for 5.1.7: play the whole song, clearer speaker limits, and the right cover on Alexa.

### Added
- **"♪ Song" round timer** (#4299): a new "Time to guess" choice next to the seconds, in the setup wizard, on the admin page and under "Change for the next round". The song plays to the end and the round ends once everyone has answered, or when the song ends; the host can still end it early. Phones show a ♪ instead of a countdown, the TV shows who is still thinking. The speed bonus counts as in a 60-second round, sabotage rolls Freeze or Bet instead of Timer cut, and an intro round stays a normal 15-second countdown round.
- **Translated sensor names** (#4334): the five Beatify sensors and the "game active" binary sensor are named in your Home Assistant language. Existing installs keep their entity IDs; new installs get `sensor.beatify_*` instead of `sensor.beatify_beatify_*`. Thanks to **@the-cyberspace**.

### Fixed
- **Album art on Alexa speakers** (#4336): the cover of the previous song is no longer shown for the current one. Beatify waits for the speaker to report a new cover and shows the placeholder if none arrives.
- **Preview speakers cap the timer** (#4294): with TV screen or This phone, rounds last at most 30 seconds; 45, 60 and "♪ Song" are greyed out with the reason, and a longer choice falls back to 30.
- **Year-limit test after New Year** (#4331): the test reads the highest allowed year from the game instead of a fixed 2026.

### Playlists
- New playlist Latin Night: Merengue, Bachata & Ballads with 96 tracks (#4329)
- Amor De Papel (Sentidos Opuestos) now shows 1998 (#4332)

## [5.1.7-rc1] - 2026-12-31

First candidate for 5.1.7: a lobby that follows your choices and tidier screens after a rematch.

### Fixed
- **My Music in an open lobby** (#4300): switching an open lobby to My Music plays your library instead of the service the lobby started with.
- **Lobby option checks** (#4313): lobby changes are validated like a game start, including whether the speaker can play the chosen service.
- **Rank arrows after a rematch** (#4305): a new game starts without the previous game's rank arrows.
- **Screen-reader timer** (#4309): the countdown cue is cleared at the start of every round.
- **TV leaderboard names** (#4303): long player names truncate with an ellipsis.
- **Phone Top Guesses** (#4306): the "You" badge stays visible next to long names.
- **TV closing chart heading** (#4304): the heading uses the muted neon colour.
- **Artist Challenge penalty switch** (#4307): the minus-points option sits on its own line in the setup wizard.
- **Song titles** (#4308): a dangling dash before a bracketed qualifier is removed.

### Playlists
- Added 108 tracks to Greatest Hits of All Time (#4311)

## [5.1.6] - 2026-12-31

A sturdier party and a fairer Artist Challenge.

### 🎤 Minus points for wrong artist guesses

A new Artist Challenge option, off by default: a wrong guess costs 2 points, scores never drop below 0, and nobody pays once the artist is found. Thanks to **@dekiesel** for the idea.

### 📺 TV sound with any key, full names on the closing chart

The TV Dashboard turns its sound on with any click or key, so a laptop on HDMI works without a remote. Round time keeps your choice after a rematch, and the closing chart shows full names. Thanks to **@olgru** for reporting. Sign-in and player connections shrug off bad requests, and the movie quiz shows film titles in five more languages.

## [5.1.6-rc6] - 2026-12-31

Sixth candidate for 5.1.6: small fixes from the rc5 live test and a round timer that keeps its setting.

### Fixed
- **Player names on the closing chart** (#4287): the TV's "The game turned in round N" chart keeps full player names next to the line ends, also long ones.
- **Round time keeps your choice** (#4291): after a rematch or a change in the lobby, a game on a real speaker no longer falls back to 30 seconds. The 30-second limit for "TV screen" and "This phone" stays.
- **Readable minus-points switch** (#4295): the "Minus points for wrong guesses" label in the setup wizard is readable again.
- **Negative round totals in red** (#4296): a round that costs points shows its total in red on phone, TV and host page; zero stays neutral.

## [5.1.6-rc5] - 2026-12-31

Fifth candidate for 5.1.6: the Artist Challenge can now cost points for a wrong guess.

### Added
- **Minus points in the Artist Challenge** (#4284): a new host option, off by default. A wrong artist guess costs 2 points, a score never drops below 0, and no one pays once the challenge is won. Phones show -2 next to +5 and explain the rule before the first guess; the TV shows the -2 on the artist chip and in the standings.

## [5.1.6-rc4] - 2026-12-30

Fourth candidate for 5.1.6: a second TV Dashboard now says why it has no sound.

### Fixed
- **Second TV Dashboard** (#4278): when another screen already plays the sound, the TV Dashboard shows "Sound is playing on another screen" with Try again and Show without sound, instead of a card that ignored clicks. After a refused try, the next click or key press tries again.

## [5.1.6-rc3] - 2026-12-30

Third candidate for 5.1.6: the TV Dashboard turns its sound on with any click or key press.

### Fixed
- **TV sound without a remote** (#4278): while the "Sound on" card shows, any click, tap or key press on the TV Dashboard turns the sound on, so a laptop on HDMI works without a TV remote. The hint now says so in all six languages.

## [5.1.6-rc2] - 2026-12-30

Second candidate for 5.1.6: award cards on the end screen now use the singular for a count of one.

### Fixed
- **Singular on end-screen awards** (#4270): a count of one now reads "1 movie song", "1 intro bonus" and "1 pt in final 3" instead of the plural, in all six languages.

## [5.1.6-rc1] - 2026-12-30

First candidate for 5.1.6: hardened sign-in and player connections, plus film titles in every language for the movie quiz.

### Changed
- **Movie quiz film choices in all languages** (#4262): 287 songs across five playlists now show their film choices in German, Spanish, French, Italian and Dutch, using the official local titles.

### Security
- **Hardened sign-in endpoints** (#4264): the sign-in callback and token refresh check their input locally and are rate limited per address, so a flood of bad requests can no longer get Home Assistant to block sign-ins for everyone.
- **Hardened player connections** (#4265): malformed WebSocket messages are refused quietly at the door, and each connection has a message budget; a phone that keeps flooding is disconnected.

## [5.1.5] - 2026-12-29

The end of the game now looks as good as the rest of it.

### 🏆 A proper finish

Ties are shared on every screen: joint winners stand together on the TV podium, and the phone and host screens list tied places the same way. Awards count the points they promise, long titles and fun facts fit the TV, and the emoji bar on the phone no longer covers your cards. Thanks to **@ysfce** for five of these fixes.

### 🏠 Closer to Home Assistant

A dashboard button, an NFC tag or an automation can now open a lobby with your last setup. Beatify opens inside Home Assistant with your existing sign-in (thanks **@myTselectionPublic**). Switching speakers mid-game no longer leaves the old one playing, and after the game your speaker returns quietly to what it played before.

## [5.1.5-rc18] - 2026-12-29

Eighteenth candidate for 5.1.5: two fixes from the live test of rc17, for the phone reaction bar and the service API.

### Fixed
- **Reaction bar docked to the bottom** (#4249): on the player phone the emoji reaction bar is now a full-width bar fixed to the bottom edge, and the content ends above it, so it never covers the collectible cards or other content.
- **max_rounds minimum is reported** (#4256): when a game started through the service asks for fewer rounds than the minimum, Beatify logs a warning and the response says the value was raised; the service description states the minimum.

## [5.1.5-rc17] - 2026-12-29

Seventeenth candidate for 5.1.5: three fixes from the live test of rc16, for end-of-game highlights, the phone reveal and the speaker restore after a game.

### Fixed
- **One "Photo finish" at most** (#4248): the end-of-game highlights show a single Photo finish (the earliest), so other highlights get their places.
- **Collectible cards can be scrolled clear of the reaction bar** (#4249, partial): the phone reveal reserves space at the bottom, so the floating emoji bar no longer hides the last cards once you scroll down.
- **Silent speaker restore** (#4250): the speaker is muted while Beatify restores the previous queue after a game and unmuted once the pause holds, so the old song is no longer heard for a moment. Speakers that were already muted stay muted.

## [5.1.5-rc16] - 2026-12-29

Sixteenth candidate for 5.1.5: five fixes from the live test of rc15, for the phone reveal, the TV end screen, the Speed Demon award and the end-of-game speaker restore.

### Fixed
- **Phone reveal stays in place** (#4237): a newly collected card no longer scrolls the whole reveal sideways ("OUND 10 OF 10"); only the card row scrolls.
- **Speed Demon counts only scoring guesses** (#4238): like "Lightning fast", the award ignores guesses that scored 0 points, so a player who only guessed wrong cannot win it.
- **TV podium stays out of the award row** (#4239): the rising podium stands no longer show behind the award cards at the start of the end screen.
- **One decimal in the TV average lines** (#4240): whole values show as "8.0", matching the other lines.
- **One pause holds after the game** (#4241): when Music Assistant starts the restored track late (for example while Spotify throttles), Beatify waits for it and pauses once, instead of letting it play until a second pause.

## [5.1.5-rc15] - 2026-12-29

Fifteenth candidate for 5.1.5: seven fixes from the live test of rc14, for the TV reveal, the end screen and the end-of-game speaker restore.

### Fixed
- **Streak badge and score change together** (#4219): on the TV reveal the streak badge now appears with the new score instead of before the count-up.
- **Same average on reveal and end screen** (#4220): the end screen compares against the all-time average from before this game was recorded, so it matches the last reveal ("4.9 below" on both).
- **Compact round pill on the TV** (#4222): during a round the round pill stays in the middle of the header instead of stretching to about 700 px.
- **Equal award cards on the phone** (#4223): all award cards on the phone end screen have the same width.
- **Clearer share heading** (#4224): the phone end screen heading now names what is shared ("Your result card"); the button still says "Share".
- **"Lightning fast" needs points** (#4226): the highlight only goes to a fast guess that scored.
- **No pause on an empty speaker** (#4228): the end-of-game queue restore waits for the restored track before pausing, so Music Assistant no longer logs ERROR_PLAYBACK_NO_CONTENT.

## [5.1.5-rc14] - 2026-12-29

Fourteenth candidate for 5.1.5: six fixes from the live test of rc13, for awards, the end screen, party lights and lobbies started from outside the admin page.

### Fixed
- **Clutch Player and Comeback King count bonuses** (#4205): both awards now use the full round total, streak and other bonuses included, so "points in final 3" matches the score.
- **End screen with party lights** (#4206): the light celebration runs in the background, so the TV goes straight to the end screen instead of showing "Starting…" for about 5 seconds.
- **"1 light selected"** (#4207): the party lights picker and its summary use the singular form in all six languages.
- **Artist challenge answer on the phone** (#4208): the answer wraps instead of being cut to "Adriano C…".
- **Shared second and third place on the TV** (#4209): every tied player now gets a podium card, like on the phone and the host screen, instead of a small chip.
- **Lobbies started by an automation** (#4210): a lobby created through the API or `beatify.start_game` keeps its playlists, round time and speaker when the host presses Start game on the admin page; the admin home card shows its real settings. Finishing the setup wizard still applies the new setup.

## [5.1.5-rc13] - 2026-12-29

Thirteenth candidate for 5.1.5: Beatify opens inside Home Assistant, four game fixes, smaller host and TV polish, and two playlist updates.

### Added
- **Open in Home Assistant** (#4186): the sidebar offers "Open in Home Assistant" next to "Open Beatify"; the embedded host uses the signed-in Home Assistant session. Lights and text-to-speech settings now load after sign-in, so the Companion app no longer shows a login error over a working session.
- New community playlist Italian Hits Through the Decades: 99 Italian songs from the 1960s to the 2020s (#4191).
- Added 77 tracks to Top 100 Dutch Classics (#4181).

### Fixed
- **Intro round whose song never played** (#4192): the round is no longer scored; it is dropped without points, stats or a broken streak.
- **Final tie-break after a speaker error** (#4194): the game pauses instead of ending, and nobody stays marked as spectator.
- **Song stats in title & artist rounds** (#4193): those guesses no longer count as exact year hits.
- **TV end-screen chart and highlights** (#4177): they now include streak and other bonuses, so each line ends at the leaderboard score.
- **Long titles on the TV reveal** (#4187): song titles and artist names wrap and shrink to fit.
- **Mobile host screen** (#4188, #4189): less empty space, and larger party light checkboxes.
- **Playlist data** (#4182, #4195, #4201): broken URIs in Greatest Hits of All Time fixed, missing fun facts added to Best of Pinkpop, year of Höhner "Echte Fründe" corrected to 1984.

## [5.1.5-rc12] - 2026-12-28

Twelfth candidate for 5.1.5: one fix from the live test of rc11, for the round points on the host screen and the TV.

### Fixed
- **Round points on the host screen and the TV** (#4167): "All Guesses", the host's own result, "Top Guesses" and the guess line on the phone now show the same round total as the phone, streak and other bonuses included, and the two lists rank by that total. The artist badge on the host cards shows only the microphone, since its points are already in the total.

## [5.1.5-rc11] - 2026-12-28

Eleventh candidate for 5.1.5: four fixes from the live test of rc9, for speaker switches, the reveal and the TV podium.

### Fixed
- **Old speaker playing along after a switch** (#4159): switching the speaker while a round starts now stops the old one at once instead of waiting for it, keeps it silent if the song arrives late, and no longer logs an error when it does not answer.
- **Warning when players leave** (#4170): a broadcast to a connection that is just closing is now logged at debug level, not as a warning.
- **Missing cover on the reveal** (#4168): when everyone guesses before the album art arrives, the reveal on TV, host page and phone now switches to the real cover.
- **Fourth and fifth joint winner on the TV** (#4165): every player sharing first place now gets a winner card with crown, like on the phone and the host screen, instead of a small chip.

## [5.1.5-rc10] - 2026-12-28

Tenth candidate for 5.1.5: seven fixes from the live test of rc9, all on the game-over and reveal screens.

### Fixed
- **Round points on the host screen and the TV** (#4167): "All Guesses", the host's own result, "Top Guesses" and the guess line on the phone now show the same round total as the phone, streak and other bonuses included.
- **A single winner's long name on the TV** (#4160): the end podium shrinks and wraps it like joint winners' names instead of cutting it to "Bartholomä…".
- **Crowns over the statistics line on the TV** (#4161): when the end screen is full, the podium is scaled down to stay below the header.
- **Award names on the TV** (#4162): long and shared names are shown in full, in a smaller font, and wrap only at spaces or hyphens.
- **Long fun facts on the TV reveal** (#4169): the fact is no longer cut off after one or two lines.
- **Tie cards on the host's game-over screen** (#4163): players sharing a place now get one name size, and every second-place card has the teal frame, like on the phone.
- **Leaderboard on the host's game-over screen** (#4164): the box now ends on a whole row, shows up to eight players without scrolling and scrolls row by row beyond that.
- **Name size in a tie** (#4166): one long name no longer shrinks every tied name to the smallest size; the size follows the longest part a name can wrap to.
- **Fourth and fifth joint winner on the TV** (#4165): every player sharing first place now gets a winner card with crown, like on the phone and the host screen, instead of a small chip.

## [5.1.5-rc9] - 2026-12-28

Ninth candidate for 5.1.5: two fixes from the live test of rc6 and rc8.

### Fixed
- **Tied places on the host's game-over screen** (#4144): the admin podium now shows every player who shares a podium place, like the phone, and joint winners get the winner card.
- **Switching the speaker while a round starts** (#4151): the round start now picks up the new speaker after every wait instead of failing with an error.

## [5.1.5-rc8] - 2026-12-27

Eighth candidate for 5.1.5: three fixes from the live test of rc6.

### Fixed
- **Joint winners on the TV** (#4145): long names on the end podium are no longer cut to "Bartholom…"; they get a smaller font and wrap only at spaces or hyphens.
- **Tie cards on the phone game-over screen** (#4147): players sharing a place now get one name size, and every second-place card has the teal frame, not only the one on stand 2.
- **Leaderboard on the phone game-over screen** (#4148): the box now ends on a whole row, shows up to eight players without scrolling and scrolls row by row beyond that.

## [5.1.5-rc7] - 2026-12-27

Seventh candidate for 5.1.5: a fix from the live test of rc6.

### Fixed
- **Slow-start warning in the log** (#4146): a later round no longer reads "first start of the game" after the speaker was set up again mid-game.
- **Changing a setting while a round starts** (#4151): a speaker switch during the start now plays the song on the new speaker instead of failing the round, and re-sending the same speaker no longer sets it up again.

## [5.1.5-rc6] - 2026-12-27

Sixth candidate for 5.1.5: one more fix from the nightly live test of rc4.

### Fixed
- **Tied places on the phone game-over screen** (#4135): when more players share a podium place than there are stands, every one of them now gets a card instead of being left off.

## [5.1.5-rc5] - 2026-12-27

Fifth candidate for 5.1.5: fixes from the nightly live test of rc4.

### Fixed
- **Walking On Sunshine fun fact** (#4134): in 80s Hits it now says the 1985 re-recording is the version played and that the 1983 original was a different recording.
- **Closing a lobby from Home Assistant** (#4132): `beatify.end_game` now also closes a lobby that has not started, such as one opened by `beatify.start_game`.
- **Game-over screen** (#4133): a long winner name like "Maximiliane" no longer breaks in the middle of the word; it gets a smaller font, for joint winners too.
- **Song already loaded on the speaker** (#4131): when the drawn song is the track the speaker already holds (idle or paused), its restart now counts as started, so the round no longer waits 45 seconds and drops the song.

## [5.1.5-rc4] - 2026-12-26

Fourth candidate for 5.1.5: start a game from Home Assistant, a sturdier admin page and a lighter footprint.

### Added
- **Start a game from Home Assistant** (#4111): `beatify.start_game` opens a lobby with the last saved setup, for a dashboard button or an NFC tag.

### Changed
- **Memory use** (#4113): only playlist metadata stays in memory, songs are loaded when a game needs them.

### Fixed
- **Admin page after a Wi-Fi drop** (#4112): a dead connection is now detected and reconnected, so Next, Pause and End keep working.
- **Library scans during a game** (#4114): saving scan progress merges the pool in a background thread instead of on the event loop.
- **Game-over screen** (#4125): runner-up names like "Christopher" no longer break in the middle of the word; the medal sits above the name and longer names get a smaller font.
- **Movie playlist fun facts** (#4102): the themes from Magnum, P.I., Airwolf, Charlie's Angels and Dallas are now called TV series instead of films, and both Jaws main title tracks score as 1975.

## [5.1.5-rc3] - 2026-12-26

Third candidate for 5.1.5: one fix from the rc2 live test.

### Fixed
- **Late song starts** (#4124): a song Beatify had already given up on is now recognised when Music Assistant relinks its track id and it has several artists, so it no longer keeps playing over the replacement.

## [5.1.5-rc2] - 2026-12-26

Second candidate for 5.1.5: a calmer host flow, a lobby that stays current, and fixes to result screens and movie data. Thanks to **@ysfce** for five of these fixes.

### Fixed
- **Streak shield** (#4107): a held shield now absorbs a missed round, not only a wrong answer.
- **Sitting out the last guest** (#4108): the round ends at once instead of running out the timer.
- **End round on the host's phone** (#4109): the phone shows what ending the round costs, like the admin page.
- **Lobby settings** (#4110): TV and phones follow every change to rounds, difficulty, game mode and playlists.
- **Final round banner** (#4098): when nobody answered, it announces the results instead of a next round.
- **Game-over screen** (#4087): short runner-up names are no longer cut off.
- **TV podium** (#4088): players tied for second stand at the same height.
- **Film Buff award** (#4089): the clapper emoji appears once.
- **Round statistics** (#4097): a distance of one year reads in the singular.
- **Abandoned song starts** (#4095): they stay guarded when another game is created.
- **Movie playlist** (#4096, #4090): fun facts call films films, and the M\*A\*S\*H theme title loses its doubled quotes.

## [5.1.5-rc1] - 2026-12-26

First candidate for 5.1.5: two fixes from the 5.1.4 live test.

### Fixed
- **Times on the phone** (#4082): the movie winner and speed champion times use the decimal separator of the chosen language.
- **Speaker takeover** (#4083): when another app grabs the speaker at round start, the log names the takeover instead of blaming Music Assistant ownership.

## [5.1.4] - 2026-12-25

Fewer moments where someone waits without knowing why.

### 📺 The TV keeps up

Song facts, chart positions, awards and cover hints now show on the TV in the game's language, decimals included, and the end screen says what comes next.

### 🤝 No one stuck

A phone dropping off Wi-Fi no longer freezes the host, and a host's phone dropping out no longer pauses the lobby for everyone else. Big parties over Nabu Casa no longer stall at the door. Sonos speakers set up in Music Assistant work as native players again (thanks **@Scribblerman**), and the setup now speaks Turkish (thanks **@aktastarik**).

## [5.1.4-rc13] - 2026-12-25

Thirteenth candidate for 5.1.4: the fixes from the rc12 live test, so nobody is left waiting when the host drops out, and result lines read right in every language.

### Fixed
- **Host disconnect in the lobby** (#4067): the lobby no longer pauses when the host's phone drops out; the others can keep joining.
- **Submit after a reconnect** (#4071): once the phone is back online, the submit button no longer asks for a reload.
- **Decimals on TV and phone** (#4068): result lines use the decimal separator of the chosen language.
- **Film fun facts** (#4069): templated fun facts name the film, like the movie pill does.
- **Film Buff award** (#4070): the award shows the number of films, not bonus points.
- **French and Italian fun facts** (#4077): a doubled preposition is gone from the movie facts.
- **Playlist data** (#4065, #4079): three broken links in Funk Carioca fixed, and No Doubt's "Don't Speak" now sits in 1995.

## [5.1.4-rc12] - 2026-12-24

Twelfth candidate for 5.1.4: native Sonos speakers are selectable again next to Music Assistant, and a song that never starts no longer plays on while the game is paused.

### Fixed
- **Native Sonos next to Music Assistant** (#4060): a Sonos speaker that is also in Music Assistant stays selectable as a native Sonos player, folded into the short list (thanks **@Scribblerman**).
- **Paused on a speaker error** (#4058): when the game pauses because the speaker reports a playback error, a start that was already given up is silenced instead of playing on.

## [5.1.4-rc11] - 2026-12-23

Eleventh candidate for 5.1.4: the song difficulty row is visible again, and the setup speaks Turkish.

### Added
- **Turkish setup** (#4000): the Home Assistant setup and options screens are translated into Turkish (thanks **@aktastarik**).

### Fixed
- **Song difficulty row** (#4050): the row on the reveal and the TV dashboard fades in again instead of staying invisible.

## [5.1.4-rc10] - 2026-12-22

Tenth candidate for 5.1.4, with one fix on top of rc9.

### Fixed
- **Post-game watch** (#4047): starting a new game or a rematch now ends the previous game's late-start watch, so it can no longer stop a song in the next game.

## [5.1.4-rc9] - 2026-12-22

Ninth candidate for 5.1.4: German fun facts get their umlauts back, and the TV shows titles in full.

### Fixed
- **German fun facts** (#4037): umlauts and ß are back in about 800 fun facts that were written in plain ASCII.
- **TV reveal song card** (#4031): the card no longer clips its content.
- **TV end screen** (#4032): award titles are no longer truncated.

## [5.1.4-rc8] - 2026-12-22

Eighth candidate for 5.1.4: richer TV reveals, film titles in five languages and steadier rounds.

### Added
- **TV reveal pills** (#4001): chart position, certification and awards of a song are shown on the TV.
- **Movie quiz in Spanish, French, Italian and Dutch** (#4005): games in these languages show local film titles where they differ.

### Fixed
- **Abandoned song starts** (#4033): a start that lands after the game ended is stopped.
- **Round number** (#4027): it stays put while a song is replaced.
- **Admin reload** (#4036): the setup wizard no longer opens over a running game.
- **Queue restore** (#4030): a refused pause or seek at the end of a game is handled.
- **TV lobby after a game without points** (#4034): no "Last time" line instead of a tie on 0 points.
- **Connection-lost error** (#4028): the message stays until the next action.
- **Cover hint** (#4026): shown only for songs that are really covers.
- **Cast to TV button** (#4035): stray colon removed.

### Internal
- CI requires a playlist version bump when playlist data changes (#4029).

## [5.1.4-rc7] - 2026-12-22

Seventh candidate for 5.1.4: the TV remembers past games and tells more on the reveal.

### Added
- **Last winner and game history** (#4009): the TV lobby shows who won last time, and the last games are listed with their winners.
- **Cover hint on the TV** (#4003): when a song is a cover, the TV reveal names the year of the original above the fun fact, as the phone already did.
- **Sabotage refill on the TV** (#4002): the reveal header shows when sabotage charges are refilled.
- **Italian fun facts** (#4006): every song now has an Italian fun fact.

### Fixed
- **Guest lobby** (#4007): only the host sees Cast to TV, and the invite hint matches the QR code.
- **Submit errors** (#4008): error messages stay readable long enough, scaled to their length.
- **Licence notices** (#4004): the MIT/ISC copyright notices in the bundled QR code and confetti libraries are kept.
- **Eurovision Winners**: three broken song links fixed.
- **Playlist updates** (#4024): 27 playlists that changed since 5.1.3 now carry a higher version, so existing installations receive the new fun facts and film titles.

## [5.1.4-rc6] - 2026-12-21

Sixth candidate for 5.1.4, with one fix on top of rc5.

### Fixed
- **Admin page** (#3990): the Amazon Music icon is drawn in full again. Its outline had invalid path data, so the browser cut it off.

## [5.1.4-rc5] - 2026-12-20

Fifth candidate for 5.1.4, with one fix on top of rc4.

### Fixed
- **Setup wizard** (#3987): the "How long?" step always shows the song count, time and round options of the current service and playlist. Until now it kept the numbers of an earlier selection.

## [5.1.4-rc4] - 2026-12-19

Fourth candidate for 5.1.4: the reveal tells you how big a hit was, and the setup wizard describes My Music correctly.

### Added
- **Song facts in the reveal** (#3982): best chart position, highest certification and number of awards appear above the fun fact, in the game language. Songs without this data look as before.

### Fixed
- **My Music in the setup wizard** (#3983): the rounds step and the "Ready to play" card no longer show the playlist picked earlier for another service.

## [5.1.4-rc3] - 2026-12-19

Third candidate for 5.1.4, with one fix on top of rc2.

### Fixed
- **My Music** (#3979): a game from the full library starts again. The setup wizard no longer saves a built-in playlist for My Music, and setups that already contain one play from the scanned library. Thanks to **@jansen10** for the report.

## [5.1.4-rc2] - 2026-12-19

Second candidate for 5.1.4: host controls where they are needed, and connections that no longer stall the room.

### Added
- **Host controls on the admin page** (#3947): close calls, party lights and the next playlist appear at their moment, as on the host's phone.
- **Streak shield** (#3937): players see their own shield in the reveal standings.
- **TV end screen** (#3950): one line under the podium says what happens next.

### Fixed
- **Stalled phones** (#3938): a client that stops reading no longer blocks the room or the host's taps.
- **Shared address** (#3940): a full party behind one proxied address can join.
- **Lost connection** (#3941): a host tap without a connection shows the reconnect screen at once.
- **Certifications** (#3948) follow the game language.
- **Starting screen** (#3942) no longer tells guests to grab a buzzer.
- **Sudden Death end screen** (#3971): the header no longer overlaps the podium.
- **Playlist updates** (#3976): playlists changed since 5.1.3 now reach existing installations.

## [5.1.4-rc1] - 2026-12-19

First candidate for 5.1.4: more of the game in your language, and steadier rounds.

### Changed
- **Movie quiz in German** (#3946): German games show German film titles where they differ (Vaiana, not Moana).
- **Italian fun facts** (#3944): 5,956 songs gained an Italian fun fact.
- **TV dashboard language** (#3949): the TV follows the game or household language instead of the browser.

### Fixed
- **Round end** (#3945): only the server's round timer ends a round; a phone's timer can no longer end it early.
- **Wrong-year reports** (#3943) no longer carry the player's name.
- **TV playback** (#3939): hardened who can take over TV playback.
- **Playlist data** (#3973): 23 Apple Music region links in Disco Funk Classics.

### Internal
- README scoring numbers and player limit corrected (#3934), vendored JS libraries recorded (#3935), CI actions pinned to commit SHAs (#3936).

## [5.1.3] - 2026-12-18

A calmer screen for hosts and guests, and a way back into every game.

### 👆 Less on the screen

The round view on the phone drops the ±5 buttons and the mid-round leaderboard. The host page has one pink Start button; everything else sits in a ⋯ menu.

### 🚪 Everyone stays in the game

"Join again" leads into the open game, and guests on the podium follow the host into the next one. Removed guests are told so. Players who tie for first share the top step, crown included. Stealing now works in Title & Artist mode, and hosts can hand out a fresh sabotage every 7 songs. Thanks to **@Anonyzer0** for reporting the first and suggesting the second.

## [5.1.3-rc14] - 2026-12-14

Fourteenth candidate for 5.1.3, with the fixes from the rc13 live test and a round of small fixes.

### Fixed
- **Podium guests rejoin** (#3903): players still on the podium screen follow the host into the new game.
- **Reveal countdown** (#3904): the auto-advance countdown after a reveal no longer depends on the device clock.
- **Pause text** (#3905): phone and TV explain the pause correctly when no songs are left to play.
- **Share card** (#3906): the share card shows the playlist's real display name.
- **Sabotage refill reachable** (#3887): the setup wizard's More settings now offers Off / 1 per game / Refill every 7 songs.
- **Lobby brief** (#3891): the briefing mentions the sabotage refill when it is on.
- **Joint winners on the phone** (#3888): every tied winner gets the hero card on the game-over screen.
- **Joint award holders** (#3889): end awards name every player who shares the top value.
- **Ending during a start** (#3890): start-gameplay answers 409 instead of an error when the host ends the game mid-start.
- **Playlist data** (#3885, #3909, #3919): one Apple Music region link and one dead Tidal link in Hitster Brasil, five wrong tracks in Wiesn Party Hits.

### Internal
- Removed dead code (#3907, #3908) and made the pending-start tests independent of timing (#3897).

## [5.1.3-rc13] - 2026-12-14

Thirteenth candidate for 5.1.3, with two changes from a player's report (#3881).

### Fixed
- **Steal in Title & Artist mode** (#3882): stealing now copies the target's whole title and artist answer instead of failing every time.

### Added
- **Sabotage refill** (#3883): a new admin option hands every player a fresh sabotage every 7 songs, one at a time. The default stays one per game.

## [5.1.3-rc12] - 2026-12-14

Twelfth candidate for 5.1.3, with the fix from testing rc11.

### Fixed
- **Clean game end** (#3877): ending a game while the next round is still starting now stops that round start, so no song begins after the game is over.

### Dev tooling
- Ruff 0.17.7 (#3879).

## [5.1.3-rc11] - 2026-12-14

Eleventh candidate for 5.1.3, with the fix from testing rc10.

### Fixed
- **Equal winner stands** (#3872): players tied for first get stands of the same width on the TV end podium, wherever they sit.
- **Playlist data** (#3874): one dead Apple Music region link in Hitster 100 Français replaced.

## [5.1.3-rc10] - 2026-12-13

Tenth candidate for 5.1.3, with the fixes from testing rc9.

### Fixed
- **Shared podium, same size** (#3865): a joint winner on the TV podium gets the full first-place name, score and crown, not the runner-up size.
- **Clearer logs** (#3866, #3867): a throttled start is no longer blamed on the catalog, and the silent-round note says what was actually measured.

## [5.1.3-rc9] - 2026-12-13

Ninth candidate for 5.1.3, with the fix from testing rc8.

### Fixed
- **Shared podium** (#3862): players tied for first stand on the top step of the TV end podium, each with the winner crown.

## [5.1.3-rc8] - 2026-12-13

Eighth candidate for 5.1.3, with the fix from testing rc7.

### Fixed
- **No false overtake** (#3859): when two players finish level, the TV end card no longer claims one overtook the other; a tie at the top never counts as a lead.

## [5.1.3-rc7] - 2026-12-13

Seventh candidate for 5.1.3, with the fixes from testing rc6.

### Fixed
- **Admin lobby** (#3854): the "still learning the rules" note disappears when the lobby is ended from outside, instead of staying until a reload.
- **Ties at the reveal** (#3855): "Top Guesses This Round" numbers an exact tie the same way as the leaderboard (1, 1, 3).

## [5.1.3-rc6] - 2026-12-13

Sixth candidate for 5.1.3, with the fixes from testing rc5.

### Fixed
- **No silent rounds** (#3839, #3849): the late-start guard no longer stops a song that is only loaded, and a speaker that stays idle after a confirmed start gets the round's song once more.
- **Reveal keeps its time** (#3850): a speaker that never played this round no longer counts as "song finished", so the reveal is not cut to 2 s.
- **Late joiners at the reveal** (#3840): no green "0 years" badge for a guess they never made.
- **Ties** (#3841): "Your Result" no longer flashes #2 when you share first place.
- **Honest goodbye** (#3842): when the host ends the lobby, guests are told so instead of "after a restart".
- **Admin page** (#3843): after a game is ended elsewhere, the admin page returns to its start view.

## [5.1.3-rc5] - 2026-12-12

Fifth candidate for 5.1.3, with the fixes from testing rc4.

### Fixed
- **Bracketed titles** (#3834): a correct Title & Artist guess counts as exact when the title ends in a note like "[feat. …]" or "[Movie Version]".
- **Late joiners at the reveal** (#3831): guests who join during a reveal no longer see "Missed it" for that round.
- **Clearer log** (#3830): a slow first speaker start is logged with a hint about throttling instead of blaming a cold speaker.

## [5.1.3-rc4] - 2026-12-12

Fourth candidate for 5.1.3, with the fixes from testing rc3.

### Fixed
- **Ended lobby, second path** (#3823): guests also see the game-stopped view with "Join again" when the lobby ends via game_ended.
- **Start screen stays put** (#3825): a lobby update right after the game starts no longer throws phones back to the lobby view.
- **Quieter log** (#3824): a slow speaker start is logged as a warning that names throttling, not as an error.

## [5.1.3-rc3] - 2026-12-12

Third candidate for 5.1.3, with the fixes from testing rc2.

### Fixed
- **Right song at the reveal** (#3814): after a dropped start, a late "Remastered" or "Edit" version of the dropped song no longer takes over the speaker; the guard re-plays the scored song.
- **Onboarding tour after Rematch** (#3815): a tour cut short by the game start counts as seen, so it doesn't come back and hold up the host.
- **Ended empty lobby** (#3816): guests see the game-stopped view with "Join again" instead of an empty podium.
- **Leaderboard on the game-over screens** (#3817), like everywhere else.

## [5.1.3-rc2] - 2026-12-12

Second candidate for 5.1.3, with one fix from testing rc1.

### Fixed
- **Next and Skip while a song loads** (#3811): the host buttons stay locked until the song has started, instead of unlocking again after about four seconds.

## [5.1.3-rc1] - 2026-12-11

First candidate for 5.1.3: fewer taps, no dead ends.

### Changed
- **Round view on the phone** (#3799): no ±5 buttons, no leaderboard during the round, no chips that repeat a button.
- **Host start page** (#3800): one pink Start button; Stats, Install app, End game and Reset sit in a ⋯ menu.
- **One word for the ranking** (#3798) in every language, and no German fallbacks in English screens.

### Fixed
- **Join again** (#3794) after a stopped game leads into the open game instead of "Game Not Found".
- **Removed guests** (#3795) are told the host removed them instead of staying in the lobby as a ghost.
- **Host page while a song loads** (#3796) shows "Song loading" or "Couldn't start" and holds Next until it is ready.
- **Onboarding tour** (#3797) no longer flips the phone back to "waiting for host" after the game starts.

## [5.1.2] - 2026-12-11

A shorter setup and a fairer finish.

### 🧭 Setup in fewer taps

The playlist step opens on a few suggestions, Christmas and New Year's Eve included, with the full library behind "Browse all". Step four asks three questions. Everything else sits in a "More settings" sheet.

### 🏆 Fair ends, quiet speakers

Only the winner wears the crown on the share card. A song that starts too late stays off the speaker. Steals show up on the TV, and Crate Digger keeps its round limit on a rematch. Only Home Assistant admins can host by default. Thanks to **@andriyor** for spotting the wrong "Guess the year" line in Title & Artist.

## [5.1.2-rc10] - 2026-12-10

Tenth candidate for 5.1.2: the setup wizard's More settings sheet is simpler.

### Changed
- **Wizard More settings** (#3788): the sheet is now three groups instead of one long list.

## [5.1.2-rc9] - 2026-12-10

Ninth candidate for 5.1.2: a simpler setup wizard and a share-text fix.

### Changed
- **Wizard playlist step** (#3785): opens on three suggestions, the full hub sits behind Browse all.
- **Wizard step 4** (#3786): shrinks to three questions and a summary line.

### Fixed
- **Share crown** (#3783, #3784): only rank 1 and tied winners get the crown in the share text.

## [5.1.2-rc8] - 2026-12-09

Eighth candidate for 5.1.2: fixes from the rc7 night test and playlist repairs.

### Fixed
- **70s Hits artist names** (#3777, #3781): four truncated artist names restored.
- **Dead links in 70s Hits** (#3769, #3770): five dead Apple Music, YouTube Music and Tidal links replaced.
- **Status rate limit** (#3779, #3780): the 429 answer of the status endpoint now carries a Retry-After header.

## [5.1.2-rc7] - 2026-12-08

Seventh candidate for 5.1.2: hardening of the status endpoint.

### Security
- **Status endpoint hardened** (#3775): callers without host rights get a reduced payload and are rate limited; the admin page, the wizard and the playlist hub send the host token.

## [5.1.2-rc6] - 2026-12-08

Sixth candidate for 5.1.2: one fix from the rc5 night test.

### Fixed
- **Late-start guard with library links** (#3772, #3773): a song start that timed out is now also recognised when the speaker reports it as a library link without an artist, so it no longer cuts into the next round.

## [5.1.2-rc5] - 2026-12-07

Fifth candidate for 5.1.2: playlist repairs and an internal cleanup of song playback.

### Fixed
- **Apple Music links in 40s-50s Classics** (#3766, #3767): 36 dead regional links replaced, so those songs play again.

### Changed
- **Late-start guard** (#3765, #3768): the logic that stops a late song start from cutting into the next round moved into its own module. No behaviour change.

## [5.1.2-rc4] - 2026-12-07

Fourth candidate for 5.1.2: fixes from the rc3 night test.

### Fixed
- **False watchdog warning** (#3758, #3759): a round nobody answered no longer logs a warning; the server timer gets a short grace window before the client watchdog ends the round.
- **One share URL** (#3757, #3762): the share text and the share card image now point to the same site.

## [5.1.2-rc3] - 2026-12-07

Third candidate for 5.1.2: fixes from the rc2 night test.

### Fixed
- **Praise banner on an idle round** (#3747, #3751): the TV no longer praises a round nobody played.
- **Abandoned song start** (#3748, #3750): a timed-out start is cut as soon as it takes the speaker, so it cannot cut into the next round.
- **Share card of a mixed game** (#3749, #3752): every playlist is named, not only the first.
- **Broken song repaired** in Trance Classics (#3753, #3754).

## [5.1.2-rc2] - 2026-12-06

Second candidate for 5.1.2: TV badges, wizard summary and sample length.

### Changed
- **Sample length in the summary** (#3738, #3743): the wizard summary and the admin home line show "Song 10s" when the song play length is set.

### Fixed
- **Steal badges on the TV** (#3736, #3739): bigger text, and a higher-contrast victim badge.
- **Wizard summary** (#3737, #3740, #3742): Party lights only listed when a light is selected.
- **Broken songs repaired** in EDM Anthems (#3744, #3745).

## [5.1.2-rc1] - 2026-12-05

First candidate for 5.1.2: fixes from the December review sweep.

### Changed
- **Hosting is for Home Assistant admins by default** (#3723): only admin users can start and run a game; a switch in the integration options opens hosting to all users again.
- **Steals on the TV** (#3722): steals show as badges in the standings row.

### Fixed
- **Reveal stays up after a sample stop** (#3709) while the resume is unconfirmed.
- **Crate Digger rematch** (#3710, #3711, #3712): fresh songs, round cap kept, live Title & Artist flag used.
- **Sabotage in Title & Artist** (#3713): freeze and timer cut apply to every guess type.
- **End screen** (#3714, #3715, #3724): rescan hint after New game, WINNER only on the winner's share card, remaining English strings localized.
- **Admin** (#3716, #3717, #3721): 10+ streak badge in analytics, spectator challenge view, World Cup suggestion needs a year.
- **Setup wizard** (#3718): the Classic play-style line follows the core mode.
- **Hardened public game state** (#3729).
- **Broken songs repaired** in Finnish Iskelmä Classics (#3733).

## [5.1.1] - 2026-12-04

Steadier music and clearer words before the holidays.

### 🔓 Public means public

Requesting a playlist and flagging a wrong year both create a public GitHub issue. The request dialog now says so, its button reads "Submit publicly", and "Wrong year?" asks first and shows that your player name goes with it. The README lists every outbound call.

### 🎧 Calmer under throttling

When a music service rate-limits playback, the first song gets more time, a skipped song can no longer take over the speaker, and the warning says what is really happening. The music stays quiet after the podium. On phones the loading hint stays in view, and the "Wrong year?" buttons sit above the reaction bar. Broken songs in several playlists play again.

## [5.1.1-rc7] - 2026-12-03

Seventh candidate for 5.1.1: fixes from the rc6 live test.

### Fixed
- **"Wrong year?" confirm buttons reachable** (#3691): the reaction bar no longer covers them on the phone.
- **Throttling warning tells the truth** (#3693): a start timeout no longer claims "no sign of throttling" while Music Assistant reports rate limiting.
- **Reveal label spacing** (#3692): difficulty and accuracy are separated ("MEDIUM SONG · 50% accuracy").
- **Playlist request status** (#3694): requests whose GitHub issue is gone or keeps answering 403 are no longer polled every hour; rate limits wait for the reset.

## [5.1.1-rc6] - 2026-12-02

Sixth candidate for 5.1.1: privacy wording and repaired playlists.

### Changed
- **Public reports say so up front** (#3685): the playlist request dialog says the request becomes a public GitHub issue and its button reads "Submit publicly". "Wrong year?" on the phone now asks for confirmation first and shows that the player's name is included.

### Fixed
- **Broken songs repaired** in Anime Openings (#3682) and Ballermann Party Hits (#3686).

### Docs
- **README says what leaves your network** (#3685): the "no data leaves your network" claim is replaced by a list of every outbound call.

## [5.1.1-rc5] - 2026-12-01

Fifth candidate for 5.1.1: fix from the rc4 live test.

### Fixed
- **Late dropped song cut right away** (#3678): if a song Beatify gave up on still starts after the next song is playing, it is stopped at once and the round's song continues from its position instead of restarting.

## [5.1.1-rc4] - 2026-11-30

Fourth candidate for 5.1.1: fixes from the rc3 live test.

### Fixed
- **Dropped song no longer cuts in** (#3673): a song Beatify gave up on during provider throttling is stopped if it starts late while the next song is loading.
- **Throttling pause explained correctly** (#3674): when the music service rate-limits playback, the pause banner says so and the log no longer blames the speaker.

## [5.1.1-rc3] - 2026-11-30

Third candidate for 5.1.1: playlist fix.

### Fixed
- **Yacht Rock playlist on Tidal** (#3670): 94 of 100 Tidal links pointed to the wrong track or were dead; all are repaired.

## [5.1.1-rc2] - 2026-11-30

Second candidate for 5.1.1: fix from the rc1 nightly test.

### Fixed
- **"Next song is loading" hint on phones** (#3664): stays on one line and centered on narrow screens (360 px).

## [5.1.1-rc1] - 2026-11-30

First candidate for 5.1.1: fixes from the 5.1.0 live test.

### Fixed
- **"Next song is loading" hint on phones** (#3626): stays pinned in view on the reveal screen, including duel mode.
- **First song under rate limiting** (#3640, #3639): the first start of a game gets 45 seconds, and a timeout there is reported as rate limiting, not as a login problem.
- **Music after the game** (#3638, #3641): late-start silencing is armed when the game reaches the podium on its own, and the pre-game track no longer plays for two seconds while the queue is restored.
- **Playlist links**: broken links fixed in World Cup Anthems (#3644), Hitster 100 en Español (#3651) and Top 100 Allertijden Nederlandstalig (#3657); one Apple Music link added.

## [5.1.0] - 2026-11-27

Ready for New Year's Eve.

### 🏁 First one wins

Title & Artist gets a live race. Everyone guesses as often as they like, and whoever names the title or the artist first takes the points. After the reveal, the next round can start on its own after 10 or 15 seconds. Thanks to **@Muggedadscher**, whose fork started both ideas.

### 🎆 New Year's Eve, fewer hiccups

Three new playlists: New Year's Eve with 101 songs, Metal Festival Anthems and Swedish Top 100. Setup can hide speakers you never use. On a slow music service the game no longer gets stuck after a reveal, and a late song no longer starts after you end the game.

## [5.1.0-rc9] - 2026-11-26

Ninth candidate for 5.1.0: fixes from the rc8 nightly test.

### Added
- **Swedish Top 100** community playlist, now 144 tracks including 47 Swedish classics (#3616, #3617).

### Fixed
- **"Next song is loading" hint on phones** (#3626): pinned to the bottom of the screen so it is visible without scrolling.
- **Slow music service logging** (#3627): a timed-out start counts as rate limiting and is logged as a warning, without a misleading re-authentication hint.
- **Music after the game ends** (#3628): songs that start late after end-game are stopped, on grouped speakers too.
- **Top 100 Power Ballads**: 97 dead Tidal links removed, 4 Apple Music links fixed (#3632).
- **Swedish Top 100**: 2 YouTube Music links fixed (#3629); **Motörhead "Road Crew"**: Apple Music link fixed (#3624).

- Added Swedish Top 100 playlist, 97 tracks (#3616).

## [5.1.0-rc8] - 2026-11-25

Eighth candidate for 5.1.0: fixes from the rc7 nightly test.

### Added
- **"Next song is loading" hint** (#3604): when a song takes more than 3 seconds to start, the TV and phones say so; a song that fails to start shows a short "trying another one" note.
- **Metal Festival Anthems** community playlist, 100 tracks (#3598).

### Fixed
- **Slow music service** (#3604): a song that times out under rate limiting is skipped at once instead of trying every other link first.
- **Title & Artist in admin and on the TV** (#3605): the admin shows the submitted guess; empty top guesses are hidden on the TV.
- **Host joining as a player** (#3608): no "Welcome back" toast on the first arrival.
- **Rematch** (#3607): a duplicate start after a rematch is ignored instead of showing an error.
- **Setup wizard** (#3603): live race stays off when Title & Artist is off.
- **Polish Rock**: 8 Apple Music links and 1 YouTube Music link fixed (#3599).

## [5.1.0-rc7] - 2026-11-24

Seventh candidate for 5.1.0: admin fixes from the nightly test.

### Fixed
- **Admin "Alle Tipps" list** (#3589): a wrong Title & Artist guess no longer reads "Volltreffer!"; the list shows the same verdict as the phone.
- **Admin's own result line** (#3595): the same fix when the admin plays along.
- **Round-end dialog** (#3590): closing it returns keyboard focus to the WEITER button.
- **Saved setup** (#3591): race mode is switched off when Title & Artist is off, so the game matches the settings.

## [5.1.0-rc6] - 2026-11-23

Sixth candidate for 5.1.0: one speaker entry per TV and a tidier admin.

### Fixed
- **Speaker list in setup** (#3580): Music Assistant players that are the same device under slightly different names show up once.
- **Admin round-end dialog** (#3581): admin and player share one dialog; keyboard focus stays inside it on the admin page.
- **Schlager-Klassiker**: one stale US Apple Music link fixed (#3578).
- **Polish All-Time Hits**: 3 broken links fixed (#3586).

### Changed
- One shared translation helper in the frontend replaces twelve copies (#3582).

## [5.1.0-rc5] - 2026-11-23

Fifth candidate for 5.1.0: a cleaner TV during the race.

### Fixed
- **TV dashboard in race mode** (#3563): the "Submissions 0/N" chip is hidden while Title & Artist runs as a live race, where nobody submits; it comes back in normal rounds.

### Dependencies
- ESLint 10.15.0, Vitest group update and Ruff 0.17.6 (dev tooling only; #3573, #3574, #3575).

## [5.1.0-rc4] - 2026-11-23

Fourth candidate for 5.1.0: a shorter speaker list in setup and a fix for a round that never started.

### Added
- **Short speaker list in setup** (#3537): Step 1 shows one entry per speaker, Music Assistant first. Duplicates and hidden speakers sit behind "Show N more speakers", and "Choose which speakers show here" lets the host pick which ones appear.

### Fixed
- **Round start hanging in the reveal** (#3562): when a Music Assistant play call stalls, the game no longer stays in the reveal; the next round starts or the host gets an error.
- **Pure Pop Punk**: 52 broken or swapped Tidal links and one stale Apple Music link fixed (#3567).
- **Disney Classics**: 5 wrong Deezer links fixed (#3570).

## [5.1.0-rc3] - 2026-11-22

Third candidate for 5.1.0: a live race mode for Title & Artist and shorter auto-advance delays.

### Added
- **Race mode for Title & Artist** (#3557): players guess title and artist as often as they like, every guess shows up live on the phones and the TV, and the first correct guess wins each field (10 points each). Ported from the fork by @Muggedadscher.
- **Auto-advance after the reveal** (#3558): 10 s and 15 s join Off / 30 / 60 / 90 s.

### Fixed
- **Title & Artist verdict**: the reveal no longer says "Volltreffer!" on a 0-point round (#3557).
- **Leaderboard**: a player whose name was typed in a different Unicode form no longer appears twice (#3557).

## [5.1.0-rc2] - 2026-11-22

Second candidate for 5.1.0: quick guesses now pay off more.

### Changed
- **Speed bonus** (#3546): a fast answer counts up to 5x instead of 2x, and the full bonus holds for the first 60% of the round instead of the first third.
- **Streak bonuses** (#3546): milestone bonuses are smaller (3 in a row: 5 points instead of 20), so the podium stays closer.

### Fixed
- **80s Hits**: "Man in the Mirror" now has the album year 1987 (#3552).
- **New Year's Eve Party**: one broken YouTube Music link fixed (#3554).

## [5.1.0-rc1] - 2026-11-21

First candidate for 5.1.0: a New Year's Eve playlist and steadier sound on the TV or phone.

### Added
- **New Year's Eve Party playlist** (#3526): 101 songs for the countdown and the party after midnight.

### Fixed
- **Sound on mid-round** (#3527): on a TV or phone speaker, tapping "Sound on" after the round started now plays the running clip from where the round stands instead of staying silent.
- **Late reports from the previous clip** (#3525): a late "ended" from the previous browser clip no longer marks the new clip as finished.
- **Polish radio hits** (#3539): two broken links fixed.

## [5.0.1] - 2026-11-20

A small update after 5.0, built from what players asked for.

### 📖 Read the full fun fact

On a phone, the fun fact on the reveal used to stop after two lines. Now a "more" link opens the whole story. Thanks to **@tomeztom** for the idea.

### 🎬 More Bond, fewer snags

James Bond Theme Songs grows by eight songs up to No Time to Die, with a film quiz for every track, thanks to **@estarren**. When the TV or a phone plays the music, the answer now stays on screen instead of vanishing after two seconds. The admin page logs in again over Tailscale or IPv6, thanks to **@hardlock75**. Six playlists, from Greatest Metal Songs to Kölner Karneval, get their broken links fixed.

## [5.0.1-rc3] - 2026-11-16

Third candidate for 5.0.1: the reveal stays up when the TV or a phone plays the music.

### Fixed
- **Reveal on the TV or phone speaker** (#3520): when the TV screen or the host's phone played the 30-second preview, the clip ended with the round and the game moved on after about two seconds, before anyone could read the answer. The reveal now stays until the host taps Next or the reveal timer runs out.

## [5.0.1-rc2] - 2026-11-16

Second candidate for 5.0.1: the admin login works again over Tailscale and IPv6.

### Fixed
- **Admin login over Tailscale/IPv6** (#3512, @hardlock75): when Home Assistant was reached through a non-local address, the admin page could not log in. Beatify now sends the browser's host on its internal login call.

## [5.0.1-rc1] - 2026-11-15

First candidate for 5.0.1: read the whole fun fact on your phone, a bigger Bond list, and fixed links.

### Added
- **Expandable fun fact** (#3504): on the player reveal, a fun fact that does not fit in two lines gets a "more" link; tapping it or the text shows the full fact, "less" folds it again. Each round starts folded.

### Changed
- **James Bond Theme Songs** (Discussion #3449, @estarren): 8 more songs, up to No Time to Die, and a film quiz for every track.
- **Internal** (#3472, #3473, #3474): browser playback is type-checked, the browser client list has a single source, and the game start shares one speaker check. No change in play.

### Fixed
- **This Is DNB** (#3500): 3 broken links fixed.
- **Disney Latino** (#3509): 2 broken links fixed.

## [5.0.0] - 2026-11-13

Beatify no longer needs a speaker in Home Assistant, one person can play alone, and four new playlists arrive from the community.

### 📺 Play on the TV, a phone, or solo

The TV browser or the host's phone can now play a 30-second preview each round, so any living room with a screen can host a quiz. One player is enough to start a game, and the duel features step aside until friends join.

### 🎶 Four new playlists

This Is DNB, Best of Pinkpop – 50 Years and two Battle of the Generations lists join the collection, and Movie & TV Soundtracks grows by 300 songs, thanks to **@estarren**. Seven playlists get their broken links fixed.

## [5.0.0-rc3] - 2026-11-13

Third candidate for 5.0: a fix for solo games found in the rc2 live test.

### Fixed
- **Solo near-miss scoring** (#3494): in a solo game, an accepted Title & Artist near-miss now adds its points to the score, and the round shows up in the results.

## [5.0.0-rc2] - 2026-11-13

Second candidate for 5.0: one person can now play alone, and four community playlists join the collection.

### Added
- **Solo mode** (#3491): a single player can start a game. Steal and sabotage stay hidden when nobody else is playing, a Title & Artist near-miss counts as correct at once instead of waiting 30 seconds for votes, only connected players count toward the start, and solo games stay out of the party averages in the stats.
- **Community playlists from @estarren** (Discussion #3449): This is DNB, Best of Pinkpop 50 Years, and Battle of the Generations (1985-2004 and 2005-2025) are new. Movie & TV Soundtracks grows by 302 songs.

### Fixed
- **Broken links** (#3470, #3475, #3478, #3482, #3489): Fiesta Latina 90s, Salsa y Merengue, Clásicos Disney, Gen Z Anthems and Best of Pinkpop play again on every service. 64 more YouTube Music links added (#3480, #3486, #3487).

## [5.0.0-rc1] - 2026-11-09

First candidate for 5.0: play without a speaker. The TV screen or the host's phone plays each round's 30-second preview.

### Added
- **Play without a speaker** (#3444): a new group "Without a speaker · 30-s previews" in the setup wizard and the admin speaker list. The TV screen (dashboard/TV browser) or this phone (the host's admin page) plays each round's 30-second Deezer preview, with the Apple iTunes preview as fallback. The TV shows a one-time "Sound on" button, rounds are capped at 30 seconds while a browser target plays, and announcements play on the same page.

### Fixed
- **Wrong song for a whole round** (#3447): the stale-start guard now also recognises an abandoned start that Music Assistant relinks to another Spotify track id, by title and artist.
- **Christmas Hits** (#3451): one broken YouTube Music link fixed.
- **Spice Girls year** (#3453): "Who Do You Think You Are" is listed as 1997.
- **British Invasion & Britpop** (#3456): 15 dead links fixed.
- **Eurodance 90s** (#3458, #3461): 8 broken links fixed, and the official YouTube Music link for Paradisio - Bailando added.

## [4.8.9] — 2026-11-08

The host page speaks your language, the party can turn festive, and a game keeps its full length when a song will not play.

### 🌍 Every word at home

The "Create with AI" window for Crate Digger is in all six languages, down to the examples in its input fields. So are the speaker hints: which services need a Music Assistant speaker, named in your own language.

### 🎄 More songs, fewer gaps

Christmas Hits is new with 89 holiday songs, and Greatest Hits of All Time grows by 100 songs, thanks to **@Muggedadscher**. German Apple Music users get checked links in 43 playlists. A song Music Assistant cannot find is skipped at once, and a fresh one takes its place, so ten rounds stay ten rounds. After two stalled starts in a row the game pauses, and Resume tries again.

## [4.8.9-rc4] - 2026-11-08

Fourth candidate for 4.8.9: 100 more Greatest Hits, verified German Apple Music links, the last English placeholders in the AI window, and a game that keeps its length when a song is dropped.

### Added
- **Greatest Hits of All Time +100** (#3440): 236 → 336 songs, ported from @Muggedadscher's fork, with fun facts in all languages and provider URIs.
- **German Apple Music links** (#3440): verified de-storefront links in 43 playlists.

### Fixed
- **AI window placeholders** (#3434): the name and theme examples in the Crate Digger AI window are translated into all six languages.
- **Game ends early** (#3441): a dropped song in a game with a round cap is replaced from the remaining playlist songs instead of shortening the game.
- **Remix passed as original** (#3440): a take marker behind a `feat.` credit is no longer ignored by the URI gate.

## [4.8.9-rc3] - 2026-11-07

Third candidate for 4.8.9: the host page in your language, a Christmas playlist, and a game that no longer hangs on dead song links.

### Added
- **Christmas Hits** (#3427): a new community playlist with 89 Christmas songs, each with its original release year.

### Fixed
- **Game stuck between rounds** (#3429): a song link that Music Assistant cannot find is skipped at once instead of after a long wait, and two stalled starts in a row pause the game, where Resume retries.

## [4.8.9-rc2] - 2026-11-07

Second candidate for 4.8.9: a Christmas playlist and the AI window in your language.

### Added
- **Christmas Hits** (#3427): a new community playlist with 89 Christmas songs, each with its original release year.

### Fixed
- **Crate Digger AI window** (#3431): the "Create with AI" window and the library panel now actually apply their translations instead of staying English.

## [4.8.9-rc1] - 2026-11-06

First candidate for 4.8.9: the host page speaks every language.

### Fixed
- **Crate Digger AI modal and speaker hints** (#3422): the "Create with AI" window and the speaker provider hints on the host page are translated into all six languages.
- **Music Assistant speaker hint** (#3424): the note on which services need a Music Assistant speaker, and the Amazon Music line, are translated with singular and plural forms and a localized list of services.
- **Late song on Music Assistant** (#3418): a song that Music Assistant starts minutes after it was requested is skipped instead of playing as the wrong song.

## [4.8.8] — 2026-11-06

The year spins into place, guesses land on the TV one by one, and your own points count up on your phone. Your party game moves.

### 🎬 The whole game moves

The TV wipes between scenes and the standings travel while scores count up. Phone and TV reveal the year together, then your result and bonuses add up step by step. Your final rank counts down. Buttons give under your thumb, and phone, TV and admin now share one look.

### 🎛️ Easier to host, easier to play

The host can change timer and difficulty between rounds. Errors say what to do next, a failed room start can be retried, and the TV notices when it loses the game. Long names fit the lobby wall. Stealing is one tap with undo. Animés-Séries 80-90 is new, and 114 broken song links play again.

## [4.8.8-rc7] - 2026-11-05

Seventh candidate for 4.8.8: a quieter log.

### Fixed
- **Log noise** (#3412): the routine "metadata not updated" timeout is now logged at debug level instead of as a warning in nearly every round.

## [4.8.8-rc6] - 2026-11-05

Sixth candidate for 4.8.8: hardened song reports and two fixed song links.

### Fixed
- **Song reports** (#2688): a song can be reported as wrong once per game, however many names a guest joins with.
- **Song links** (#3404, #3407): a broken YouTube Music link in Deutschrock Best Of and a broken Tidal link in Québécois 1990-2020.

## [4.8.8-rc5] - 2026-11-03

Fifth candidate for 4.8.8: four fixes from the rc4 live test.

### Fixed
- **End screen and steal picker** (#3395): Start New Game and the steal target picker use the shared design tokens instead of neon green and a light card.
- **Room card after a failed create** (#3396): a network error shows a retry instead of hanging on "Creating room…", Start stays disabled until the room exists, and the speaker shows a readable name.
- **Round stats log** (#3397): the log line counts this round's guesses, not the song's lifetime totals.
- **Long names in the TV lobby** (#3398): the name wall uses fewer, wider columns so names are not cut off.

## [4.8.8-rc4] - 2026-11-03

Fourth candidate for 4.8.8: clearer, calmer screens on every device.

### Changed
- **One shared design system** (#3387): phone, admin and TV use the same tokens, and the main button fill now meets AA contrast.
- **Copy that tells you what to do next** (#3386): host errors name a next step, each thing has one name everywhere, and remaining hard-coded strings moved into all six languages.
- **Honest states** (#3390): join errors say what went wrong, the TV notices when it loses the game, and admin errors no longer look like an empty list.
- **Easier input** (#3391): the year slider spans the full width, the name field works with the keyboard, and steal is one tap with a 3-second undo.

### Fixed
- **Best Canadian Hits** (#3384): 5 broken Tidal links and 9 stale Apple Music entries repaired.

## [4.8.8-rc3] - 2026-11-02

Third candidate for 4.8.8: the round now moves for each player too.

### Added
- **Motion for your own result** (#3379): your verdict, distance and points land one after another, bonuses add up step by step, Title & Artist tallies grow with each vote, Finale ×2 and the tiebreaker are announced on the TV, your final rank counts down on the phone, and the TV pause gets an entrance. Reduced motion shows the final picture.
- **New community playlist: Animés-Séries 80-90** (#3361), 40 French cartoon and TV series themes with the year of their first broadcast.

## [4.8.8-rc2] - 2026-11-02

Second candidate for 4.8.8, with the two findings from the rc1 live test.

### Fixed
- **The phone and the TV reveal the year together** (#3370). Until the reel stops, nothing on the phone gives the year away.
- **A missing music service no longer blames the speaker** (#3371). Guests and the TV get a neutral message, and the TV waits for a language switch to finish before it draws.

## [4.8.8-rc1] - 2026-11-02

First candidate for 4.8.8, "Set in Motion": the game moves, and the host can change the pace between rounds.

### Added
- **Motion across the game** (#3365, #3367): year reel, guesses landing on the TV axis, TV scene wipes, travelling standings, a podium that builds up, button feedback, wizard transitions and a round start on the phone. Reduced motion shows the final picture.
- **The host can change round timer and difficulty between rounds** (#2586), and guests see what changed.
- **New community playlist: Best Songs Ever** (#3362), plus more tracks in Greatest Metal Songs (#3355).

### Fixed
- **A short network dropout no longer flashes the connection overlay** (#3367). The first reconnect retry now runs after 250 ms.
- **The lobby refuses an unavailable speaker** (#3343), as game start already did.
- **The pause headline names a missing music service** (#3339).
- **A late Next Round no longer ends a round that just began** (#3340).
- **67 broken song links repaired** in 80er Hits, 90er Hits and 100 Greatest Rock Songs (#3337, #3342, #3356), and two song years corrected (#3347, #3349).
- **Caller input is neutralised in auto-filed issues** (#3346).

## [4.8.7] — 2026-10-29

The doorbell rings, Home Assistant pauses the party, and nobody misses the next song while the pizza arrives. This release lets your smart home and the host's phone run the game.

### 🔔 Home Assistant joins the party

Automations can now pause, resume, skip or end a game, and Beatify sends events they can react to. A host playing on a phone gets everything the admin page has: five more rounds without losing the scores, sitting out a guest who left and bringing them back. "Play another song" swaps the track and keeps the round.

### ⭐ The small things

When a song gets skipped, the round counter shows the real length of the game, and a failed intro round moves on instead of playing silence. If your music service isn't available, the game pauses and says so. Easy-to-hard ordering works from the very first party. Schweizer Hits, Hitster 100 Français and Tomorrowland Top 1000 play cleanly again.

## [4.8.7-rc7] - 2026-10-29

Seventh candidate for 4.8.7, "Ding Dong": one playlist data fix since rc6.

### Fixed
- **17 broken track links in Tomorrowland Top 1000 are repaired** (#3331), so those songs play again.

## [4.8.7-rc6] - 2026-10-27

Sixth candidate for 4.8.7, "Ding Dong": one fix from the rc5 live test.

### Fixed
- **A game no longer hangs silently in the lobby when the music service is unavailable** (#3328). If Music Assistant refuses to play (for example Apple Music is signed out), the game pauses right away and the host sees which service is missing.

## [4.8.7-rc5] - 2026-10-27

Fifth candidate for 4.8.7, "Ding Dong": three fixes from the rc4 live test.

### Fixed
- **Swapping a song keeps the game length** (#3321). The replacement comes from the reserve, so a 10-round game still has 10 rounds.
- **The phone host's guest list shows a sit-out on the reveal screen right away** (#3322).
- **Encore adds five rounds to the live total and then closes** (#3323). After dropped songs the hint and the result now match.

## [4.8.7-rc4] - 2026-10-27

Fourth candidate for 4.8.7, "Ding Dong": the host's phone catches up with the admin page, and Home Assistant can pause the party when the doorbell rings.

### Added
- **Home Assistant actions and events** (#3306): `beatify.pause_game` (with a reason such as door), `resume_game`, `next_round` and `end_game`, plus `beatify_round_revealed` and `beatify_game_ended` events. Calls from a non-admin user are refused.
- **Encore on the phone** (#3303): a host playing on a phone can add five rounds and keep the scores.
- **Guest list on the phone** (#3304): the host can sit out a guest who left and bring back a sat-out one.
- **Swap the song** (#3261): "Play another song" in the end-round card replaces a wrong track without losing the round.
- **Easy-to-hard from the first party** (#3305): unplayed songs are rated from chart and certification data.

## [4.8.7-rc3] - 2026-10-27

Third candidate for 4.8.7, "Ding Dong": clearer logs when a song is skipped, plus playlist fixes.

### Fixed
- **The slow-start warning names the provider that actually played** (#3297), and a skipped song
  is logged at WARNING so it shows up in the default Home Assistant log.
- **Schweizer Hits: three songs that would not play now point to working links** (#3301).
- **Hitster 100 Français: corrected years** for "Tu t'en vas" (1975) and "Destinée" (1982)
  (#3308, #3309, #3310).

## [4.8.7-rc2] - 2026-10-26

Second candidate for 4.8.7, "Skip to the End": the intro-round fix from rc1 now finishes the job.

### Fixed
- **A failed intro start takes the same path as any other failed song** (#3293, follow-up to #3286).
  The round counter drops by one, the round number no longer jumps back, and the song that never
  played is not revealed. Found in the rc1 live test.

## [4.8.7-rc1] - 2026-10-25

First candidate for 4.8.7, "Skip to the End": two fixes for games where a song can't be played.

### Fixed
- **The round counter matches the real game length when songs are skipped** (#3279). If failed
  songs shorten the game, the last round no longer reads "Round 7 of 10".
- **An intro round whose song fails to start is skipped like any other round** (#3286), instead of
  running the whole round in silence.

## [4.8.6] - 2026-10-25

"Thanks for Playing": a quiet star hint for the host, Rematch that starts again without a reload,
skipped songs that can no longer take over the next round, hosting from the Android Companion app,
and a set of smaller fixes on top of 4.8.5. rc4 passed the live test on 2026-10-25 (Spotify, two
full games to the podium with a Rematch in between; the late-song guard fired once and corrected
the speaker within seconds). Shipped on Sunday instead of Friday, on Markus' decision.

### Added
- **A quiet GitHub star hint on the host end screen** (#3244).

### Fixed
- **Rematch starts the next game without reloading the admin page** (#3277).
- **A skipped song can no longer take over the next round** (#3278, #3283).
- **Host actions work in the Android Companion app** (#3275), thanks to @stefh1970 for the report.
- **The first round names the real reason when it can't start** (#3264).
- **No "So close!" on the admin reveal when nobody guessed** (#3266), **"Final Results" on the last
  round's button** (#3268), **the lobby shows the playlist's real name** (#3267), **the tour's year
  slider matches the game** (#3269).
- **Italian is selectable in the admin game-language picker** (#3262).
- **Five broken links in Summer Party Anthems repaired** (#3258).

### Changed
- **`docs/` is no longer tracked** (#3246).

## [4.8.6-rc4] - 2026-10-25

Fourth candidate for 4.8.6, "Thanks for Playing": the late-song guard from rc3 now actually runs.

### Fixed
- **The guard against late-landing skipped songs works on a real Home Assistant** (#3283, follow-up
  to #3278). Its state listeners ran in a worker thread and failed with "no current event loop", so
  an abandoned song that landed after the next round started was never corrected. The listeners now
  run in Home Assistant's event loop.

## [4.8.6-rc3] - 2026-10-25

Third candidate for 4.8.6, "Thanks for Playing": the two blockers from the rc2 live test (Spotify,
2026-10-25), plus a login fix for the Android Companion app.

### Fixed
- **Rematch starts again without reloading the admin page** (#3277). After "Rematch" the Start button
  stayed on "Starting..." and disabled.
- **A skipped song can no longer take over the next round** (#3278). When playback timed out (for
  example while Music Assistant waited on a provider rate limit), the abandoned request could land
  later and replace the current round's song, so the speaker played a different track than the one
  revealed. Late starts of abandoned songs are now ignored or corrected.
- **Host actions work in the Android Companion app** (#3275). The admin page now sends the token of
  the app's existing Home Assistant session instead of relying on the optional local-network bypass,
  which is off by default. The server-side bypass is unchanged.

## [4.8.6-rc2] - 2026-10-25

Second candidate for 4.8.6, "Thanks for Playing": seven fixes on top of rc1. main passed two full
games to the podium on 2026-10-25 (Spotify, backend and browser).

### Fixed
- **The first round names the real reason when it can't start** (#3264). A speaker that won't play
  now reports a media-player error and pauses the game, instead of claiming there are no songs.
- **No "So close!" on the admin reveal when nobody guessed** (#3266).
- **The admin lobby shows the playlist's real name** (#3267), not one derived from the file name
  ("80ER HITS" instead of "80s Hits").
- **The last round's admin button says "Final Results"** (#3268) instead of "Next Round".
- **The onboarding tour's year slider ends at the same year as the game** (#3269) instead of a fixed
  2025.
- **Italian is selectable in the admin game-language picker** (#3262).
- **Five broken links in Summer Party Anthems repaired** (#3258), playlist version 1.18.

## [4.8.6-rc1] - 2026-10-23

First candidate for 4.8.6, "Thanks for Playing": a quiet star hint on the host end screen, and
`docs/` is no longer tracked in the repository.

### Added
- **A quiet GitHub star hint on the host end screen** (#3244). One muted line under "Start New
  Game" ("Enjoying Beatify? A ⭐ on GitHub helps others find it.") from the third finished game on
  the device, with a ✕ that hides it for good. Host screen only; the TV and guest phones are
  unchanged. If browser storage is unavailable the hint stays hidden. The README footer links the
  repository first.

### Changed
- **`docs/` is no longer tracked** (#3246). The folder was already in `.gitignore`, but 75 files had
  been force-added over time. They stay in local clones; CHANGELOG links to release notes now point
  to the GitHub releases, and the README carries the playlist-generator batching tip inline.

## [4.8.5] - 2026-10-23

"Hold the Intro": a security fix for the Companion auth bypass, intro rounds that wait for the host,
clearer messages when a speaker can't play the music service, and playlist repairs on top of 4.8.4.
rc2 passed the live test on 2026-10-21 (a full game to the podium, no blocker). rc3 adds only the
playlist data fixes and goes out on that test, on Markus' decision; its own live test was blocked by
a signed-out Apple Music provider in Music Assistant.

### Security
- **The Companion auth bypass is refused behind a reverse proxy** (#3202, #3203, reported by email).
  The opt-in bypass (`enable_companion_auth_bypass`, default off) trusted a private client address
  plus a Companion User-Agent. Behind a proxy on a private address (nginx add-on, Traefik, Caddy),
  every forwarded internet request looked local, and the WebSocket path also skipped the Nabu Casa
  check. Requests carrying forwarding headers or arriving via Home Assistant Cloud no longer get the
  bypass, on HTTP and WebSocket. The option text in all six languages now says so.

### Fixed
- **Intro rounds** (#3199, #3200, reported by @aenkieh in #3095): the previous round's song stops
  while the intro round waits for the host, the admin countdown holds during the splash like the TV,
  and the intro song is cut after 15 s instead of playing through the whole round. The reveal plays
  it again as before.
- **Bet line in the points breakdown** (#3221, #3230): a won bet reads "All-in bonus" at every
  multiplier. It used to say "Triple or Nothing" in every language, also at ×2 and ×5.
- **Lobby sentence** (#3222, #3232): with a song length set, the lobby names both numbers ("you hear
  15 seconds of each song and get 30 to answer"). It used to give the round time as the song length,
  and said nothing about time at the 45 s default. A song length at least as long as the round
  counts as no limit, as on the server.
- **Refused speaker change in the lobby** (#3223, #3233): when the server refuses a new speaker, the
  admin goes back to the previous one and shows a banner above "Start game" that stays until it is
  closed. The other settings sent in the same request (TTS, party lights, game options, language)
  are now applied instead of being dropped with the speaker.
- **Amazon Music refusals point to an Amazon Echo** (#3235, #3237). A speaker that can't play
  Amazon Music used to suggest a Music Assistant speaker, which can't play it either. The start error
  and the lobby banner now say to choose an Amazon Echo, in all six languages. Other providers keep
  the Music Assistant advice.
- **A refused speaker switch during a game shows a banner above the control bar** (#3236, #3238).
  It used to be a toast that vanished after a few seconds. The banner names the reason, says the game
  stays on the current speaker, and stays until it is closed, a switch succeeds or the game ends.
  The automatic re-send of the stored speaker no longer raises it.

### Changed
- **Dead admin actions removed** (#3204, #3205): `seek_forward`, `set_language`,
  `toggle_party_lights` and `stop_lights` had no sender in the frontend. A contract test now requires
  a sender for every admin WebSocket action.
- **Playlist repairs**: wrong or broken links replaced in `american-classics-country-heartland`
  (#3189, #3190), `sommerklassiker` (#3191, #3192), `eurovision-winners` (#3193, #3194) and
  `funk-carioca` (#3197, #3198), plus 45 dead links in `greatest-hits-of-all-time` (#3207, #3212).
  `greatest-hits-of-all-time` also gets 16 of 17 missing Tidal links back, each checked by ISRC or
  MusicBrainz recording, and "YMCA (Original Version 1978)" now plays the 1978 recording
  (#3209, #3211, #3220, #3231). Dead links fixed in `movies-100-greatest-themes` (#3226, #3227) and
  `one-hit-wonders` (#3228, #3229), in `deutschpop-klassiker` (4, #3241), `2000s-pop-anthems` (11, #3248)
  and `musica-italiana` (3, #3250); `tomorrowland-top-1000` gains one Deezer link (#3245).
  `hitster-100-francais` and `hitster-brasil` no longer carry the
  Hitster name in tags, descriptions or fun facts; file names are unchanged so saved selections keep
  working (#3201). Each playlist's `version` went up with its change.
- README links the new Beatify website (#3196).
- Maintenance: the Deezer link backfill asks Deezer directly by ISRC instead of the retired Odesli
  API (#3234). Dependencies: ruff 0.17.1, mypy 2.x, aiohttp >= 3.14.5, vitest, brace-expansion
  (#3213–#3216, #3219). The health check script gets a socket timeout (#3241).

## [4.8.4] - 2026-10-15

Patch on top of 4.8.3, "One More Song": the final round is played again, the host can set how long
the song plays, eight fixes from the weekly code review, two new playlists and playlist repairs.
rc3 passed the live test on 2026-10-15 (four games to the podium, no blocker; the one finding,
#3185, is fixed below). #3186 was merged after rc3 and goes out without a live test of its own, on
Markus' decision.

### Added
- **The host can set how long the song plays, separately from the answer time** (#3152, #3179,
  raised by @nirvdrum in discussion #3130). New setting `sample_duration` (10, 15, 20 or 30 s;
  absent means the whole round), a second chip row in wizard step 4, and a grey "Song over · keep
  guessing" badge on the TV and the phones. The song plays again at the reveal. Intro rounds did
  not actually stop the speaker before; they now do.
- **Two playlists**: `james-bond-theme-songs` (24 songs, #3149, #3151, YouTube links in #3177) and
  `american-classics-country-heartland` (66 songs, #3164, YouTube links in #3181).

### Fixed
- **The final round is no longer skipped** (#3116, #3125, found by the weekly code review).
  `last_round` was set for the upcoming round before that round was committed. While Music
  Assistant was still starting the song (4-25 s), the previous round's REVEAL already read the flag
  and could end the game, with stats recording N-1 rounds. The flag is now set when the round is
  committed.
- **The end screen runs its one-time effects once per game** (#3117, #3124, found by the weekly
  code review). Every END frame scrolled the phones to the top, replayed the confetti, threw the
  host out of the next-playlist picker and re-enabled the rematch button while a request was in
  flight.
- **The intro-round "Start Round" button works on the admin page** (#3122, #3123, reported by
  @aenkieh in #3027). The box faded out after about two seconds and never accepted a click, so a
  host without a phone could not start an intro round.
- **End-screen awards name their unit, and "last one standing" has a title** (#3158, #3178). One
  helper builds the value text for all 14 awards on the TV and the phone, in six languages.
- **The phone's points breakdown follows the server** (#3157, #3172): the speed bonus per player
  and the bet multiplier now come from the reveal payload.
- **`flash()` no longer overwrites a WLED preset** (#3154, #3173).
- **"Select Speaker" in the start-failure banner opens the wizard, and the wizard can switch party
  lights off again** (#3160, #3159, #3174).
- **Saved library playlists load again**: `uri_ma_library` counts as a playable link (#3155, #3171).
- **Library pool writes are serialised** (#3156, #3175), so a correction saved during a scan is no
  longer overwritten by the scan's checkpoint.
- **Switching the speaker of an existing lobby runs the same checks as starting a game** (#3153,
  #3176).
- **Six country songs play outside the US** (#3185, #3186): `american-classics-country-heartland`
  had US-only Apple Music IDs for six songs, which Music Assistant skipped silently on a German
  account. They now carry IDs for de, gb, fr, es, nl, ca, au and (where available) it.

### Changed
- **Playlist repairs**: dead or wrong links replaced in `wiesn-party-hits` (#3121, #3120, #3126),
  `disney-hits-deutschland` (#3131, #3132), `iconic-movie-songs` (#3138, #3139),
  `ndw-neue-deutsche-welle` (#3140, #3141) and `disco-funk-classics` (three dead Tidal links
  removed, four Apple Music region entries corrected, #3166, #3167); "Long Cool Woman" by The
  Hollies corrected from 1972 to 1971 in `greatest-hits-of-all-time` (#3135, #3136); "Guten Tag
  (Neuaufnahme 2018)" by Böhse Onkelz corrected to 1988 in `deutschrock-best-of` (#3169, #3170);
  one Deezer and one Apple Music link added in `salsa-y-merengue` (#3137, #3182). Each playlist's
  `version` went up with its change.
- Tooling: aiohttp test requirement, eslint and acorn bumped by Dependabot (#3161, #3162, #3163).

## [4.8.3] - 2026-10-05

Patch on top of 4.8.2, "Wait for It": intro rounds explain themselves on the TV, games from your
own library start in Title & Artist mode, a song Beatify gave up on stays silent, and playlist
repairs. rc1 and rc2 went through the live test (rc1's found #3098, repaired in rc2); rc3, rc4 and
three Dependabot tool bumps (ruff, vitest, globals) were released without a live test of their own
on Markus' decision.

### Added
- **The TV shows an "Intro Round!" card while the round waits for the host** (#3095, #3096,
  follow-up to #3027 after a report by @aenkieh). Until now the TV kept the normal playing view
  with "Now Playing" over silence. The card reuses the three strings the phones already show; no
  new translations.

### Fixed
- **A skipped intro round no longer leaves its splash behind** (#3093, #3094). When the host
  advanced before starting the round, `intro_splash_pending` stayed set through REVEAL and the
  phones never closed the "Waiting for host…" dialog. The flag is cleared when the round ends, and
  the phones close the dialog whenever they leave PLAYING.
- **Title & Artist games on "My Music" start without verified release years** (#3103, #3105,
  reported by @nirvdrum). The year-accuracy gate ran for every game mode, so a library with no
  MusicBrainz-verified years was refused with `LIBRARY_POOL_EMPTY` even though the mode never asks
  for a year. In Title & Artist the gate now accepts any year the scan found. Year mode is
  unchanged. Songs with no year at all stay excluded.
- **The My Music song count follows Title & Artist mode** (#3106, #3110). The counter in the
  settings used the year-accuracy gate of a year game and could read 0 for a library that plays
  fine in Title & Artist. It now counts with the same gate the game uses.
- **The "no verified years" message no longer points at a MusicBrainz switch** (#3107, #3108,
  discussion #3104). There is no such option; the scan always uses MusicBrainz. The message now
  says to scan again or relax "Year accuracy", in all six languages.
- **A song Beatify gave up on no longer starts later** (#3101, #3111). When Apple Music throttles
  Music Assistant, its retry backoff can outlast Beatify's playback budget; the abandoned song then
  started into a later round or after the game. Beatify now stops the player and clears its queue
  when it gives up (3 s limit per call, failures never break the round). The error text no longer
  claims the failure "is not about rate limiting". Not yet confirmed live under throttling.

### Playlists
- movies-100-greatest-themes: "Gotcha (Theme from Starsky & Hutch)" moved from 1975 to 1976, the
  season the theme was first used, version 1.39 (#3091, #3092, reported in-game).
- 90er-hits: Apple Music links for "More Than Words" (was a compilation track, now the album
  track) and "Shine" (main link was missing from the German catalogue) replaced, version 1.35
  (#3098, #3099, found in the rc1 live test).
- top-100-power-ballads: the same "More Than Words" repair, version 1.16 (#3099).
- hitster-brasil: three broken URIs repaired, version 0.7 (#3088, #3089).
- hitster-100-francais: four broken URIs repaired, version 0.16 (#3086, #3087).

## [4.8.2] - 2026-09-29

Patch on top of 4.8.1: the week 2026-W40 "Hält, was er sagt" — twelve fixes for the host phone,
the guests and the TV, one new playlist and two playlist link repairs. No new features. rc2 passed
the live test on 29.09 (both runs, no findings); rc1's live test found #3081, fixed in rc2.

### Fixed
- **"Next Round" takes taps again with the host drawer** (#3063, #3065, reported by @nirvdrum).
  The drawer collapses so the big button on the host phone is reachable.
- **Title & Artist mode announces title and artist** (#3062, #3064, reported by @nirvdrum).
- **The host's Stop Song survives the next guest submission** (#3053, #3072).
- **The resume watchdog no longer restarts a song the host stopped during an announcement** (#3054, #3067).
- **A steal locks the player UI like a normal submit** (#3052, #3068).
- **Cancelling the admin join modal cancels the pending join** (#3059, #3069).
- **"Wrong year? Fix it" only shows for My Music songs** (#3058, #3071).
- **The language chip in an open lobby reaches the server**, so TV and TTS switch too (#3056, #3073).
- **The TV answer counter skips eliminated, spectator and sat-out players** (#3055, #3074).
- **Host-phone server errors and the offline page are localized**, with the specific server
  message kept as its own key (#3057, #3075, #3076, #3077).
- **A second admin page no longer evicts the first** (#3081, #3082, found in the rc1 live test).
  Admin sockets are tracked as a set, so a second admin client that connects and leaves no longer
  leaves the open admin page answering every action with NOT_ADMIN. Who counts as admin is unchanged.

### Playlists
- **New: Bollywood Party Hits** (79 songs, community, Diwali 2026) (#3050).
- hits-2010s-2020s: three broken URIs repaired, version 1.24 (#3060, #3061).
- top-songs-der-60er: four dead Tidal links replaced and "Think" moved back to Aretha Franklin's
  1968 original (ISRC, Deezer, Apple Music), version 1.22 (#3079, #3080).

## [4.8.1] - 2026-09-28

Patch on top of 4.8.0: game fixes for the TV and the host phone, two playlist link repairs and a
type-checking refactor. No new features. rc2 passed the live test on 27.09 (findings #3040 and
#3041, both fixed in rc3); rc3 and the Dependabot eslint bump were released without a live test
of their own on Markus' decision.

### Fixed
- **Singular on the host's "End round" card** (#3040, #3042). "1 players count as wrong" now reads
  "1 player counts as wrong", and the streak line gets its singular too, in all six languages.
- **Party-lights buttons in the phone host drawer work** (#3025, #3031). Off / Subtle / Party sent
  a message type the server does not know, so the lights never changed.
- **The TV leaves the podium when the game ends** (#3026, #3033, #3041, #3043, #3044). After
  "Start New Game", after Dismiss, and when the TV is opened with no game running, it shows the
  existing "No active game" screen instead of the old podium or a spinner. Ending a game no longer
  waits ~8 s for the speaker's volume and queue restore before `game_ended` goes out: the restore
  runs as a tracked background task, and a new game started meanwhile waits for it (max 30 s).
- **The TV holds its timer during the intro-round splash** (#3027, #3035). While phones wait for
  the host to confirm an intro round, the TV no longer counts a placeholder deadline down to zero.
- **Sudden Death ghosts stay out of the round analytics** (#3028, #3032). Eliminated players who
  keep guessing no longer show up as "Closest · Exact!", count toward accuracy and song difficulty,
  or collect streak and speed highlights.
- **Encore and finale playoff work in ramp-up games** (#3029, #3034). Songs released from the
  round-cap reserve are now served in easy-to-hard order instead of ending the game.
- **40s & 50s Classics** (#3023, #3024): nine Deezer links pointed to medleys or other artists and
  two Apple Music region maps held IDs that no storefront has; playlist v1.21.
- **70s Hits** (#3038, #3039): 17 dead or wrong provider links replaced; playlist v1.26.
- **A steal by the last player ends the round again** (#3016, #3017, reported by @triluch). When
  the player being stolen from had tapped a wrong artist or movie bonus tile, the early-reveal gate
  also waited for the stealer's bonus guess, and the round sat on PLAYING until the timer ran out.
  Players who stole this round are no longer waited on for the bonus; they can still tap a tile
  until the reveal.
- **My Music playlist mode plays every song the check counts as usable** (#3018, #3020). The
  generator filters by the playlist's URIs first and dedupes only the picked entries, so a song
  held twice in the pool no longer drops out and the game matches the "N of M usable" number.
- **TV reveal leaderboard keeps the sabotage and finalist badges** (#3019, #3021). Both TV
  leaderboards now build their rows with one shared `buildLeaderboardRowHtml`.

### Changed
- **GameState mixins have a type contract and are in the mypy gate** (#3030, #3036).
  Behaviour-neutral; an attribute rename in one mixin is now a type error instead of a runtime bug.

## [4.8.0] - 2026-09-26

The week 2026-W39b "4.5", four candidates in three days. My Music (formerly Crate Digger) can play
from a Music Assistant playlist, a phone that reloads on the podium makes it into the rematch, and
the TV gets a lobby name wall and a real podium. rc3 passed the live test; rc4 added the sit-out,
round-chip, admin-header and setup-summary fixes below and was released without a live test of its
own on Markus' decision.

### Added
- **A Music Assistant playlist as the My Music song source** (#2939, #2948). Setup step 3 and
  the admin My Music panel get a **Whole library | My playlist** switch. In playlist mode the
  panel lists the Music Assistant library playlists, hides popularity and genres, and says how many
  songs are usable ("37 of 45 songs usable"). The dropped songs expand grouped by reason, each with
  its way out: no reliable year (with "Relax year accuracy" when a looser gate adds songs), not
  scanned yet ("Scan library"), not in your library, duplicate. The wizard's Continue button carries
  the number and stays disabled until the playlist has a usable song. Tracks are matched on the
  library URI, directly or through the library twin of a provider track, then on normalized artist
  and title across every credited artist. The playlist is read again at every game start, so edits
  made in Music Assistant are picked up; recently played songs are not excluded in playlist mode,
  since on a hand-picked set that would quietly shrink it. New endpoints
  `GET /beatify/api/library-playlists/ma` and `GET /beatify/api/library-playlists/ma/check`, new
  error codes `LIBRARY_PLAYLIST_UNAVAILABLE` / `LIBRARY_PLAYLIST_EMPTY` in all six locales.

### Changed
- **"Crate Digger" is now "My Music"** (#2951). The old name did not say what the mode does; the
  new one reads naturally next to Spotify and Apple Music in the provider picker (de: Meine Musik,
  es: Mi música, fr: Ma musique, it: La mia musica, nl: Mijn muziek). User-visible strings only:
  i18n values, the admin fallback, the provider label, server messages, the default saved-selection
  name and the panel version line. The internal id stays `ma_library`, so saved settings carry over.
- **TV lobby name wall** (#2966, #2968). The player list is a grid of large name tiles with avatar
  initials (3 columns up to 6 players, 4 from 7, 5 from 13), the newest joiner glows, and the join
  URL keeps the game ID on one line. A joining player's tile is added in place instead of rebuilding
  the wall, so the lobby no longer flickers.
- **TV game-over podium is the main element** (#2967). Real steps with a crown, places 4+ as chips
  under the podium, the "Full Rankings" box is gone from the TV; short screens zoom in steps.
- **"Round 7" without a total when the game has no round cap** (#2963, #2984). TV, phone and admin
  drop the song-pool size from the round header, the lobby sentence and the settings chip; the spoken
  game-start announcement leaves the round count out too. Capped games are unchanged.
- **Setup wizard** shows the "Step 3 · Playlist" eyebrow (#2991) and the round count on the Ready
  summary's mode line, wrapping between segments (#2992, #2997).
- **Playlist hub search lists the best title match first** (#2990).

### Fixed
- **A guest whose page reloads on the podium gets the rematch** (#2947, #2949). `handle_reconnect`
  refused sessions in END with `GAME_ENDED`; it now reconnects as in any other phase, so the phone
  shows the final standings and follows the host into the rematch lobby. A guest who scans the QR
  during the podium sees "Game Has Ended", but the page checks the game status every 4 s and opens
  the join form once the rematch lobby accepts joins. `GameState.rematched_from_game_id` remembers
  the finished game's id for one generation, so an old QR link follows to the new game.
- **Hidden player-screen styles restored** (#2989). Two unclosed blocks in `styles.css` nested about
  70 rules inside reduced-motion; halftime and Sudden Death "OUT" overlays, the eliminated and sat-out
  views, the end-round picker, comeback/encore offers, ghost league, finale banners and Last One
  Standing are styled again. A brace-balance test guards the file.
- **Admin leaderboard shows sat-out guests in a live game** (#3000, #3005). `sat_out_by_host` is
  carried through `hydrateLeaderboard`, so the host sees the guest and can tap "Bring back".
- **A sat-out guest sees the no-guess verdict on the reveal** (#3001, #3006) instead of
  "Nailed it! · Exact!"; the guest is flagged as missed for that round.
- **TV reveal round chip** is filled from state on every reveal render, so a dashboard loaded
  mid-reveal no longer shows "Round 1 of 10" (#3002, #3007).
- **TV at 1280x720 and 1366x768**: the reveal year fits (#2962) and the join card stays off the
  leaderboard (#2969).
- **Admin header fits 360 and 390 px** without sideways scroll or a clipped reset button (#3003, #3009).
- **Setup wizard Ready summary fully translated** (#3004, #3012): the playlist line, atmosphere and
  difficulty come from the locale files and reuse the labels of steps 4 and 5.
- **Playlist hub**: rows keep their position after "+ Add" (#2975), the request button shows its
  envelope again (#2976), the card badge stacks under the "+ Add" pill (#2977).
- **Player reveal** stacks the collection card's year, title and artist again (#2979).
- **Wizard library step** falls back to the default popularity when settings are empty (#2978).
- **"(away)" marker translated** on the TV lobby (#2985) and the admin leaderboard (#2996); the
  sat-out row wraps so "Bring back" no longer clips the badge (#2998).
- **Playlist data**: two dead Tidal links in divorced-dad-rock (#2945, #2946, version 1.14), 8 wrong Apple
  Music URIs in finnish-iskelma-classics (#2954, version 1.45), 16 broken URIs in edm-anthems
  (#2957, version 1.45), and broken and nulled URIs in trance-classics (#3008; #3010 version 1.15,
  #3011 version 1.16).

## [4.7.4] - 2026-09-23

Two fixes where Beatify did the same thing twice and did it differently, plus the cleanup that
uncovered one of them. Released from main after the live test of v4.7.4-rc1 (backend and browser,
no findings); the only change on top of the tested rc is the Harder Styles data repair below.

### Fixed
- **Sudden Death applies whichever surface started the game** (#2929, #2934). The phase check, the
  minimum-player floor and the Sudden Death floor now live in `game/start_gameplay.py`, and both
  start paths go through it. Before, only the REST endpoint lowered Sudden Death below its
  minimum — and the admin page presses the websocket button, so the gap sat on the path hosts
  actually use. The same change closes the reverse gap: a REST start now announces `game_starting`,
  so the TV and the player phones leave the lobby view instead of waiting out the ten to fifteen
  seconds the speaker needs.
- **Saving a library mix as a playlist works again** (#2935, #2936). The generate endpoint unpacked
  three of the five values its parser returns and raised `ValueError` on every call, so the button
  in the Library panel was unusable. The two values it never bound were the popularity and genre
  filters; both now reach the generator.
- **Twelve broken links across eight Harder Styles tracks** (#2941, #2942).
  Three dead Tidal IDs, two Apple Music IDs on a remix or edit instead of the original, and two
  tracks whose ISRC and Deezer link belonged to a different song. Playlist version 1.26 -> 1.27.

### Changed
- **`game_views` and `library_views` no longer import each other** (#2930, #2937). The cycle was
  held open by imports placed inside functions, so lifting any of them to the top of its file broke
  integration startup — and it hid the crash above. The host's stored settings moved to
  `server/setup_state.py` and the config parser to `library/config.py`; the year gates, which
  existed once in each module, now exist once.
- **193 unreferenced translation keys removed** (#2907, #2931 and six earlier PRs). All six locales
  are down from 1502 to 1309 keys and the allowlist is empty.

## [4.7.3] - 2026-09-20

Three fixes for a host who steps away and comes back, a data audit of the anime playlist, a
repaired playlist checker and a much wider YouTube Music reach. Released from v4.7.3-rc2 after a
full live test against the real installation — backend and frontend, no findings.

### Fixed
- **A host who reloads the player view gets back in** (#2887, #2892). The page now reconnects
  with the session cookie, and without one the host rejoins with their Home Assistant login. It
  no longer falls back to a name-only join that the server refuses (#2501), which left the host on
  "Connecting…" with a dead Resume button.
- **A pause during the intro song start controls the music** (#2886, #2894). The pause no longer
  sends a stop into a start that Music Assistant has not confirmed yet. The song is stopped once
  it has started, and on resume the intro plays again from the top with the full round time. The
  25-second hang and the misleading provider errors are gone.
- **The lobby picks up a changed playlist selection** (#2888, #2895). Changing playlists in the
  setup wizard and going back to the lobby now changes the songs that play, and players who have
  already joined stay in. The next game in the same admin session uses the new selection too.
- **Seven anime openings pointed at the wrong recording** (#2901, #2903). Three were artist name
  collisions — SCANDAL against the song "Scandal", SID against Sido, and a generic "My Hero
  Academia" cue against a track from the 2025 *Vigilantes* spin-off. The others were an
  instrumental Season 3 version dated 2019 instead of 2013, and a main theme carrying the identity
  of its own piano version. The wrong ISRC was the root cause each time, which pulled Apple,
  Deezer and Tidal along with it, so four providers agreed and were wrong together.
- **A duplicate FLOW "Sign"** (#2905, #2906) and three dead Tidal links removed from the same
  playlist. The catalogue is 8,555 songs.
- **The playlist checker stopped passing broken entries** (#2902, #2904). Its Deezer check
  confirmed itself whenever the stored ISRC and URI came from the same bad backfill, and its Tidal
  check had been inspecting nothing at all since Tidal's oEmbed started answering HTTP 200 with an
  empty title. Both now compare the artist and read the browse page.

### Added
- **South Africa by Q** (#2890, #2893), a community playlist of 89 Amapiano, Afro House, Afrobeats
  and Highlife tracks.
- **243 more YouTube Music links** (#2859), across 17 playlists. YouTube coverage is 95.8 %, up
  from 93.0 %.
- **A CI gate for unused translation keys** (#2907, #2908, #2911). Six locale files carried 1,502
  keys each, 99 of them for screens that no longer exist; seven cleanup charges took the catalogue
  to 1,403. The gate also learned that several keys are assembled at runtime from a value the
  backend sends — 73 of the ones it first reported as dead were live error messages and award
  titles.

## [4.7.2] - 2026-09-18

Week 2026-W38c "Hold That Thought": three fixes from the code review (security and bugs
categories) and one finding from the rc1 live test, pulled into the week at Markus' request.
rc2 passed the live test (14 rounds to the podium, browser run green).

### Fixed
- **A pause freezes the round clock** (#2883, #2884). Pausing mid-round saves the time that is
  left, and resuming continues from there. A pause longer than the remaining time used to end the
  round on resume and score everyone as missed. Guesses made before the pause keep their speed
  bonus, and a pause while the intro song is starting now resumes with a full round.
- **A host pause stays paused when the admin phone reconnects** (#2876, #2880). Locking the phone
  or reloading the admin page no longer lifts a pause the host set on purpose. Only a pause caused
  by the admin dropping out resumes on its own.
- **Confirming the intro splash late no longer ends the round before the song plays** (#2875,
  #2881). A confirm after the round time had passed used to score everyone as missed, and a stale
  timer could end the following round.
- **The setup summary escapes speaker and playlist names** (#2874, #2879). Device names come from
  the network and are now shown as text, never as markup.
- **Dead links replaced** in `yacht-rock` (#2877, #2878) and `top100-allertijden-nederlandstalig`
  (#2872, #2873). Both playlist files moved their `version` field with the data.

## [4.7.1] - 2026-09-17

Die Woche 2026-W38b „Clean Endings", an einem Donnerstag auf Markus' Zuruf veroeffentlicht. Drei
Kandidaten: rc1 bestand den Live-Test (zwei ganze Spiele bis zum Podium, TV bei 1920×1080) und
brachte einen kosmetischen Befund (#2864); rc2 und rc3 zogen diesen Fix und eine Jahres-Korrektur
nach. **rc3 lief nicht durch einen eigenen Live-Test** — Markus hat ihn fuer die zwei Aenderungen
seit rc1 (Icon-Text, eine Jahreszahl) ausdruecklich ausgesetzt.

### Fixed
- **Die "End round N"-Karte verschwindet, sobald die Runde vorbei ist oder die naechste beginnt**
  (#2832, #2849 von **@Rayan-and-beyond**). Ein automatischer Reveal oder Game Over laesst damit
  keine eingefrorene Restzeit mehr ueber dem aktuellen Bildschirm stehen.
- **Der Siegername auf dem TV-Podest bricht nicht mehr mitten im Wort** (#2845, #2850).
- **„Highlights" zeigt das 🎬 nur noch einmal** (#2864, #2866), auf dem TV-Game-Over und am Handy.
- **Californication steht in `2000s-pop-anthems` auf 1999** (#2840, #2844).
- **„Better Off Alone" von Alice Deejay steht auf 1998** (#2862, #2868) in `90er-hits` und
  `eurodance-90s`.
- **Tote Apple-Music-Regionskarten** in `top-100-power-ballads` (#2856, #2857) und
  `hitster-100-en-espanol` (#2860, #2861).

### Changed
- **+306 YouTube-URIs** ueber neun Playlists (#2848, #2855, #2858), 7.649 -> 7.955, 90,3 % -> 93,9 %.
  `deutschrap-klassiker` und `clasicos-rock-en-espanol` sind jetzt vollstaendig.
- ruff 0.16.7 mit fester Regelauswahl (#2854), `jsonschema>=4.26.0` (#2851).

## [4.7.0] - 2026-09-13

Die Woche 2026-W38 „Wunschkonzert", an einem Sonntag gecuttet. Drei Kandidaten: rc1 war durch die
Merges ueberholt, rc2 bestand den Live-Test ueber API, Handys und Lautsprecher, aber der
nachgeholte TV-Check fand einen Blocker aus v4.6.0 (#2835). rc3 bestand den vollen Lauf inklusive
TV-Dashboard bei 1920×1080 mit elf Gaesten und Gleichstands-Regression.

### Added
- **Das Endbild zeigt die Runde, in der das Spiel entschieden wurde** (#2563, Variante C). Drei
  Sekunden vor dem Podest klettern zwei Linien, eine Marke sitzt auf der Runde, darunter steht
  „Dana overtakes Ben". Die Rundenwahl ist mechanisch: der letzte Fuehrungswechsel zum spaeteren
  Sieger. Wer ab der ersten Runde fuehrt, hat keinen — dann faellt der Vorspann aus.
  `round_scores` geht dafuer als Runden-Deltas mit auf die Schluss-Rangliste; das Konfetti wartet,
  und der Vorspann laeuft einmal je `game_id`.
- **Die Rate-Streuung des Raums als Jahresachse auf dem TV-Reveal** (#2502, Variante A). Initialen
  auf einer Jahreslinie, gleiche Jahre gestapelt bis fuenf Reihen, danach „+N", gestrichelte Strecke
  zum Weitesten. Der Top-3-Streifen entfaellt, der Fun Fact wandert unter den Titel.
- **Dieselbe Achse auf dem Handy** (#2823): gleiche Jahre uebereinander, zweistellige Initialen,
  der eigene Punkt wird nie weggefaltet.

### Changed
- **`deutschrap-klassiker` 26 → 62 Songs** (#2816).
- **+126 YouTube-URIs** ueber sechs Playlists (#2800), Abdeckung 89,2 % → 90,7 %.
- **Crate Digger**: die lesenden Pool-Views nutzen den gecachten Loader, statt bei jedem 2-s-Poll
  die ganze Bibliothek neu zu parsen (#2818).

### Fixed
- **Gleichstand auf dem Podest** (#2835). Die Endbildschirme auf TV, Host-Seite und Handy suchten den
  Podest-Spieler mit `find(rank === place)`, der Server vergibt aber Wettkampf-Raenge (1, 1, 3). Bei
  Gleichstand fehlte der Mitsieger. Jetzt werden die Podeste der Reihe nach aus der Rangliste
  besetzt, geteilte Plaetze tragen dieselbe Zahl und Medaille.
- **TV-Dashboard** (#2829, gemeldet von @slangreck): doppelte Zeilen in der Rangliste (#2820),
  lesbare Rangliste im Titel-&-Interpret-Reveal (#2821), Fun Fact laeuft nicht mehr in die
  Jahres-Box (#2822), Award-Karten auf Game Over in voller Groesse (#2824), Status-Punkt in eigener
  Spalte statt eigener Zeile (#2828).
- **Die Jahresachse passt auf einen 1080p-Fernseher** (#2833), und **die Beitritts-Ecke verdeckt
  nichts mehr** (#2834). Bei 1280×720 bleibt ein bekannter Rest.
- **Jahres-Regler auf dem Handy** (#2827): runde ±-Knoepfe, nur noch Min/Max-Jahr als Beschriftung.
- **Der Playlist-Pruefer sprach Deezer frei, statt zu verurteilen** (#2809). Ein Treffer ohne ISRC
  galt als Fehler; jetzt gilt er als ungeprueft.
- **„Zieh die Doku mit" ist eine Pruefung statt eines Satzes** (#2580-Nachzug):
  `check_docs_current.py` faellt auf, wenn Code und Dokumentation auseinanderlaufen.

## [4.6.0] - 2026-09-10

Die Woche 2026-W37b: sechs Eintraege aus der Redaktionskonferenz vom 08.09., drei davon durchs
Design-Gate mit je vier gezeichneten Varianten. Dazu drei Rueckstands-Eintraege, die Markus am
Donnerstagvormittag nachgezogen hat — jeder einzelne kostete einen neuen Release-Kandidaten, weil
`main` danach vor dem Tag lag. Vier Kandidaten in zwei Tagen, dieselbe Auslieferung.

### Added
- **Geister-Liga**: wer im Sudden Death ausscheidet, raet weiter — in einer eigenen Wertung, mit
  eigenem Block auf dem Fernseher und einem Best-Ghost-Award am Ende (#2559, Variante B). Die
  Wertung geht **pro gespielter Geisterrunde**, sonst gewaenne, wer am fruehesten rausfliegt.
- **Encore**: auf dem Reveal vor der letzten Runde bietet das Spiel fuenf weitere Runden an, ohne
  einen Punktestand zu ruehren. Nach dem Start der letzten Runde ist das Angebot weg, damit das
  Finale ein Finale bleibt (#2503, Variante D).
- **Einen Gast mitten im Spiel herausnehmen** — verbunden oder nicht. Die Runde wartet nicht mehr
  auf ihn, Punkte und Rang bleiben stehen, und er kommt ueber sein eigenes Handy zur naechsten
  Runde zurueck (#2746, Variante B).
- **Das Stechen sagt sich an** (#2734). „Kopf an Kopf! {names} — ein Song entscheidet.", in allen
  sechs Sprachen. Der Satz kommt erst, wenn die Stechrunde wirklich gestartet ist — eine Ansage
  fuer ein Stechen, das dann doch nicht stattfindet, waere schlimmer als das Schweigen, das sie
  ersetzt.

### Changed
- Das Endbild sagt jetzt, dass **Rematch jeden Punktestand auf 0 setzt**. Vorher stand das nirgends.
- **+97 YouTube-URIs** aus den Backfill-Laeufen (#2783, #2784).
- **Die Werkzeugkette ist reproduzierbar** (#2580): `package-lock.json` ist eingecheckt, CI
  installiert mit `npm ci`, `npm audit` steht auf null statt auf acht Meldungen, esbuild ist exakt
  gepinnt, und Dependabot beobachtet npm, GitHub Actions und pip. ruff steht jetzt auch in
  `requirements_test.txt`, mit einer Wache dagegen, dass die beiden Pins auseinanderlaufen.

### Fixed
- Der Einrichtungs-Assistent schreibt seine Aenderungen auf ein offenes Lobby-Spiel, statt es mit
  den ersetzten Einstellungen weiterlaufen zu lassen (#2769).
- Der YouTube-Backfill sucht wieder: sein Wiederaufnahme-Zeiger lief hinter das Ende der Playlist
  und kam nie zurueck — 18 von 35 Playlists standen auf genau diesem Stand (#2301).
- **Vier kaputte Provider-URIs** in `polish-all-time-hits` (#2785). Zwei davon wurden **entfernt
  statt ersetzt**: eine fehlende URI laesst Beatify den Anbieter ueberspringen, eine tote laesst
  die Wiedergabe vor Gaesten scheitern. Ein Link zeigte auf eine Live-Aufnahme von 2016, waehrend
  die richtige Antwort 1995 lautet.
- **Der Playlist-Pruefer stellte die falschen Fragen** (#2785). Fuenf von neun Befunden eines Laufs
  waren Fehlalarme: Deezer wurde am Anzeigenamen gemessen statt an der ISRC, Apple bei einer
  polnischen Playlist gegen US/DE/GB aufgeloest.
- **Der zeitempfindliche Queue-Restore-Test laeuft auf simulierter Zeit** (#2747). Er mass Sekunden
  gegen die Wanduhr, waehrend der Code darunter echt schlief, und fiel unter Last um — einmal in
  sechs Suite-Laeufen, immer im langsamsten. Kein Produktionscode angefasst.

## [4.5.0] - 2026-09-08

Die Woche 2026-W37: fuenfzig Eintraege aus der Redaktionskonferenz, alle gebaut und gemergt. Zwoelf
davon liefen durchs Design-Gate, jeder mit Entwurf und Markus' Auswahl. Der Kandidat traegt sie
vollstaendig.

### Added
- **Der Host bekommt echte Knoepfe aufs Handy**, gebuendelt in einer Schublade: Pause mit Grund fuer
  den Raum (#2645), Sudden Death scharfstellen (#2723), Partylicht zurueckholen (#2649),
  Spielstand-Ansicht fuer den Gast (#2718 Folgearbeit, #2757).
- **Eine Runde verwerfen, statt einen kaputten Song zu werten** — mit Folgenvorschau vor der
  Rueckfrage und optionalem Grund (#2646).
- **Rematch mit anderer Playlist, ohne dass zwanzig Leute neu scannen** — der Endbildschirm wird der
  Startbildschirm (#2648).
- **Reaktionen waehrend der Runde** fuer alle, die schon abgegeben haben (#2562).
- **Sechs fertige Spielmodi bekommen einen Weg hinein**, gefuehrt ueber eine Spielart (#2692).
- **Die Lobby sagt, welches Spiel gleich laeuft** — ein generierter Satz statt einer Liste (#2647).
- **Jedes Gast-Handy spricht die Sprache des Gasts** (#2585).

### Fixed
- **Abwesende Gaeste verlassen das Lobby-Raster** und stehen in einer Liste mit Abwesenheitsdauer
  (#2718). Offen geblieben und in den Montagstopf gelegt: Rauswerfen geht weiter nur in der Lobby
  und nur bei getrennter Verbindung (#2746).
- **Der Comeback-Token wird angekuendigt** statt still vergeben (#2721).
- **Der Fernseher sagt, warum sich eine Zahl geaendert hat** (#2703, #2719, #2720, #2722).
- **Die Luecke zwischen zwei Runden** traegt einen drehenden Ring und eine gestaffelte Aufloesung
  statt einer stehenden Null (#2702).
- **Die Aufloesung bleibt stehen**, wenn der Host einen Song stoppt (#2690).
- **Das Wiedergabe-Budget folgt der Retry-Kurve von Music Assistant**, ein gedrosselter Start steht
  im eigenen Log (#2682).
- **`End` beendet das Spiel**, ein Rematch vom Handy behaelt seinen eigenen Socket (#2726); das
  Podium ueberlebt den REST-Weg (#2724).
- **14 kaputte Apple-Music-Regions-URIs** in `pure-pop-punk` (#2766), tote YT-Music- und
  Tidal-URIs in `koelner-karneval` (#2686).

### Changed
- **Eine Provider-Registry statt fuenfzehn handgepflegter Kopien** — ein vergessener Ort scheiterte
  vorher lautlos (#2713).
- **Der TTS-Resume-Watchdog liegt hinter dem Media-Player-Port** statt in der Spiellogik (#2710).
- **Das Albumcover wird einmal geholt und geteilt** statt zweiundzwanzigmal pro Runde (#2709).
- **Die `window`-Globals um `admin.js` sind auf beiden Seiten festgenagelt** (#2712).
- **Konfetti und die Dashboard-Stylesheets kommen von dieser Box**, nicht aus dem Internet (#2742).
- **`MediaPlayerProtocol` deckt ab, was das Spiel wirklich aufruft** (#2711).

### Removed
- **Fuenf veraltete Sourcemaps und drei ungelesene `hass.data`-Schluessel** (#2715, #2716).
- **`GameState.start_game()`**, die dritte Kopie des Start-Gates (#2717).
- **Vier Player-Handler ohne Element und drei Elemente ohne Schreiber** (#2714).


## [4.4.3] - 2026-09-06

Die Woche 2026-W38: zweiunddreissig Eintraege aus der Redaktionskonferenz, alle gebaut und gemergt —
am Sonntag statt am Mittwoch. Der Live-Test gegen den Kandidaten war sauber; **`main` lag beim Cut
exakt auf dem getesteten Tag** (`ahead_by 0`), das Stable traegt also genau den geprueften Stand.
Ein Befund steht offen und haelt das Release nicht auf: bei einer von 23 Wiedergaben blieben unter
Apple-Music-Drosselung nur 0,4 s bis zum Timeout ([#2682](https://github.com/mholzi/beatify/issues/2682)).

### Fixed
- **Der Lautsprecher spielte nach dem Spielende weiter (#2605).** Zweiter Anlauf: der Fix aus rc3 der
  Vorwoche sah nach dem Pausieren zwei Sekunden lang nach und bekam die Bestaetigung beim ersten
  Blick. Die Pause wird jetzt gehalten und bei einem Rueckfall erneut geschickt, `buffering` zaehlt
  als spielend. Dabei kam ein **zweites Loch mit demselben Titel** heraus: endete die letzte Runde
  unbeaufsichtigt ueber den REVEAL-Timer statt per Knopf, hat niemand den Lautsprecher gestoppt.
- **Der Fernseher fror ein, statt den Pausen-Screen zu zeigen (#2617).**
- **Zuschauer im Finale wurden gewertet und durften raten (#2612).**
- **Auto-Advance beendete das Spiel ohne Broadcast (#2613).**
- **Die Jahres-Pruefung ignorierte den geweiteten Schieberegler (#2623).**
- **Zwei Songs mit gleichem Titel liefen hintereinander (#2616).**
- **Der Fehlerzaehler ueberlebte das Spielende (#2614)**, das Deferral-Flag den Reset (#2615).
- **Ein spaeter Gast liess sich nicht mehr einladen (#2621).**
- **Halb deutsche, halb englische Zeilen** auf Startkarte, Fernseher, Endbild und im Reveal
  (#2620, #2618, #2619, #2624).
- **Ein totes Rate-Limit-Attribut** liess zwei Library-Views auf dem 5/min-Default laufen (#2628).

### Changed
- **Geteilte Konstanten haben je eine Definition** statt drei bis acht Kopien — Punktetabelle,
  Auto-Advance-Werte, Namenslaenge, Spieloptionen (#2625, #2626, #2627, #2635).
- **`MediaPlayerService` 2526 -> 1196 Zeilen**, je ein Modul pro Plattform hinter einer
  Dispatch-Stelle (#2636).
- **`admin.js` und seine Sektionen haengen nicht mehr im Kreis** ueber 14 `window`-Globals; sechs
  davon waren tot (#2637).
- **`GameState` baut sich seine HA-Dienste nicht mehr selbst** und haelt keinen Server-Socket mehr
  (#2638).
- **Der Spieler-Zustand ist eine Allowlist** statt einer Denylist ueber ~59 Felder (#2634).
- **Statische Dateien werden vorkomprimiert ausgeliefert** (#2640); das Konfetti-Skript blockiert den
  Beitritt nicht mehr (#2641).
- **`main` hat Branch-Schutz** — 13 Pflicht-Checks (#2644).

### Removed
- Tote `GameService`-Fassade (#2629), `async_musicbrainz_year` (#2631), ein dokumentierter Fallback
  ohne Verdrahtung (#2632), `PartyLightsService.strobe` (#2633), drei Animationshelfer ohne Aufrufer
  (#2630).

## [4.4.2] - 2026-09-05

Die Woche 2026-W37: fuenfzehn Eintraege aus der Redaktionskonferenz, alle gebaut, getestet und
gemergt. Die Abschnitte der drei Kandidaten stehen unveraendert darunter — sie sind der Inhalt
dieses Stables.

**Ein Fix aus rc3 ist ausdruecklich NICHT wirksam**: der Lautsprecher spielt nach dem Spielende
weiter ([#2605](https://github.com/mholzi/beatify/issues/2605)). Der Versuch liegt im Code, der
Live-Test hat ihn widerlegt, das Issue ist wieder offen und steht auf der Liste fuer die naechste
Woche. Deshalb nennen die Release Notes ihn nicht.

## [4.4.2-rc3] - 2026-09-05

Der rc2 hat seinen eigenen Live-Test bestanden und dabei einen Fehler gefunden, der erst nach dem
Abpfiff beginnt. Dieser Kandidat ist rc2 plus dieser eine Fix.

### Fixed
- **Der Lautsprecher spielte nach dem Spielende weiter (#2605).** Nach `end-game` kam die alte
  Warteschlange zurueck — und lief. Das Log meldete trotzdem „Queue restored … (paused)", weil die
  Zeile die Absicht beschrieb und nicht das Ergebnis. Zwei Ursachen: die Pause wurde mit
  `blocking=False` abgeschickt und nie gegengelesen, und sie stand **vor** `shuffle_set`/`repeat_set`.
  Jetzt steht sie zuletzt, wird bestaetigt und bei Bedarf einmal wiederholt.

## [4.4.2-rc2] - 2026-09-05

The week's editorial plan, all fourteen entries. Most of them share a shape: the backend did the
right thing and told nobody.

### Fixed
- **The streak shield never reached a player (#2601).** `renderStreakShieldUsed` was only ever
  called from `renderPersonalResult`, which lost its last caller in the #1611 reveal rework. The
  shield fired, the streak survived, and the reveal said nothing — the exact state #1666 was written
  to prevent, where a wrong answer that leaves the streak standing reads as a scoring bug.
- **Sudden Death and the round count were dropped on save (#2573).** `saveGameSettings` rebuilds the
  settings blob from 17 `adminState` fields; `suddenDeathMode` and `maxRounds` had none. Choosing
  both in the wizard and then tapping any chip played the game without either.
- **The finale tiebreaker could not fire on auto-advance (#2574).** `_reveal_auto_advance` called
  `start_round()` unconditionally in the last round, and the playoff bails out when the phase is no
  longer REVEAL. Two players tied at the top, nobody touching Next, and the game ended shared.
- **A resumed game hung after an elapsed vote window (#2575).** The elapsed branch in
  `_rearm_reveal_after_resume` finalised the window without re-arming
  `_schedule_song_end_auto_advance()`.
- **The TTS watchdog restarted deliberately stopped songs (#2576).** It checked neither phase nor
  `song_stopped` and pressed `media_play` as soon as the player reported idle.
- **Leaving on purpose did not trigger the early reveal (#2577).** `handle_leave` removed the player
  before `_handle_disconnect` reached the check, so the others waited out the timer.
- **A finale playoff marked six players as eliminated (#2578).** `maybe_start_finale_playoff` set
  `eliminated=True` on every non-leader to reuse the scoring skip. `playoff_spectator` now carries
  that meaning and `out_of_play` is the union the scoring actually asks for.
- **Anyone at the party could open unlimited issues (#2579).** `handle_report_data` had no per-player
  guard; the rate limit caps connections, not messages. Players are deliberately unauthenticated —
  that is the point of a QR-code party game.
- **16 i18n keys existed in none of the six locales (#2582).** Amazon Music setup, the submit flow
  and the TV podium fell back to English silently.
- **The TV missed sabotage, steals and the movie bonus (#2584).** The fields were in the state
  broadcast; `dashboard.js` never rendered them.
- **The reveal contradicted itself on covers (#2588).** Where an entry carries a cover artist, the
  fun fact often names the original's year right next to the correct answer. 1110 entries can
  trigger it; the hint now appears only where the fun fact really disagrees.

### Changed
- **Startup parsed 13.7 MB to read a version field (#2572).** `_copy_bundled_playlists` took one
  executor hop per playlist and fully parsed each file for a five-character version. One hop for the
  whole run, with a stat signature that skips the parse.
- **The CI matrix now runs Python 3.14 (#2581).** Home Assistant has required 3.14.2 since 2026.3;
  the matrix tested 3.12 and 3.13, so every user on current HA ran untested code.
- **Removed 14 dead symbols from the code-review sweep (#2583).** The fifteenth was not dead and was
  split off as #2601.

## [4.4.2-rc1] - 2026-09-03

Fifteen defects from a multi-agent review of the running code, every one verified against `main`
before it was touched. Two of them could end a party mid-game; the rest are the kind you notice
once, shrug at, and never report.

### Fixed
- **Auto-advance could pause the game without telling anyone (#2544).** When `start_round()` fails
  after the song ends — three playback timeouts, a rate limit — it calls `pause_game()`, which only
  notifies the HA sensors. With no broadcast the backend sat in PAUSED while the admin UI, every
  phone and the TV still rendered REVEAL; the Next button answered `ERR_INVALID_ACTION` and the
  recovery banner never appeared, so only a reload got the host out. `admin_next_round` already
  handled this branch, and since #1012 the automatic path is how every round begins.
- **The round timer ran during an unconfirmed intro splash (#2543).** With intro mode and TTS both
  on, `start_timer_at_playback` re-stamped the deadline and armed a countdown even though playback
  was still held back for the splash. A host slower than `round_duration` saw the round end in
  silence with everyone scored as "missed". Confirming afterwards started the song inside REVEAL.
- **The #1211 timer delay had no effect where it was meant to (#2546).** The announce helpers queue
  their phrases rather than blocking, so the same re-stamp discarded both the measured announcement
  cost and the user's manual allowance.
- **Eliminated players held the early reveal open (#2545).** `all_submitted()` has excluded them
  since #827, but the three follow-up loops filtered on `is_active` alone — and the guess handlers
  refuse an eliminated player, so those flags could never arrive. From the first Sudden Death cut
  onward every round ran its full timer with the room already finished.
- **The finale tiebreaker could not fire in the last round (#2547).** With a round cap the pool is
  sampled down to exactly `max_rounds`, so a game played to the end has zero songs remaining by
  construction and the "unplayed songs remain" guard declined every tie — the one case #1725 exists
  for. The capped-out songs are kept in reserve and a playoff releases one.
- **The speaker crowned the wrong winner in Sudden Death (#2548).** `announce_winner` and
  `announce_podium` sorted by raw score while the end screen and leaderboard have ranked survivors
  first since #1749.
- **Guests were turned away from a paused game (#2549).** `add_player` only rejects END, but
  `can_join` omitted PAUSED — the window an admin phone opens every time its screen locks.
- **An active artist challenge shipped its own answer (#2550).** During PLAYING `song.artist` is
  the answer being guessed, but redaction only covered `title_artist_mode`.
- **A host on their phone could not leave a paused game (#2551).** The player screen hides the
  admin control bar in PAUSED, so there was no resume, no end and no link to the page that had
  both. The same issue covered a refused game start, whose error was written onto the hidden
  in-game submit button while the Start button sat on "Starting…".
- **A speaker failure was reported as a missing host (#2552).** `pause_reason` was in the state
  payload all along and the dashboard ignored it, so the TV told a room the host had disconnected
  while the host stood next to it, and the guests were told to check a media player that was not
  theirs.
- **In-round errors arrived as English server prose (#2553).** Same class as #2532, for everything
  after the join. Twelve codes gained translations in all six locales, the two hard-coded join-screen
  validation strings go through `utils.t`, and the restored button label follows the game mode.
- **Stopping the song was invisible to everyone but the host (#2554).** The broadcast reached every
  client and only the host's own button changed, so the room heard the music cut out with the timer
  still running.
- **Player names were double-escaped on the phone podium (#2555).** Fixed for the TV in #1402-B8;
  the phone kept the old line.
- **The TV lobby never told guests to scan (#2556).** The `lobby.scanToJoin` key existed and was
  used only in the phone modal.
- **The volume buttons assumed a level (#2557).** `volume_changed` only comes back in reply to the
  host's own tap and the state carried nothing, so the first press was blind and the at-the-limit
  guard checked an invented 0.5. The state now carries `volume_level`, read through to the media
  player so it follows changes made outside Beatify too.

### Changed
- The footer language count says six. `SUPPORTED_LANGUAGES` has carried `it` alongside `en`, `de`,
  `es`, `fr` and `nl` for some time; the notes still said five.

## [4.4.1] - 2026-09-03

Everything from the `v4.4.1-rc1` candidate, plus three defects found by testing the candidate
against a live install and one that an external report surfaced.

### Fixed
- **A playlist with nothing playable said "Server got itself in trouble" (#2530).**
  `StartGameView.post` called `create_game` without a `try`/`except`, so the #709 fail-fast
  `ValueError` escaped into aiohttp and became a bare 500 — a response with no `code` at all,
  which defeated #2294 for that path and left the `errors.<CODE>` lookup with nothing to resolve.
  The no-playable-songs case now raises `NoPlayableSongsError`, a `ValueError` subclass, so the
  view can map it to `NO_PLAYABLE_SONGS` without mislabelling the round-duration rejection.
- **The host's game-over podium showed stands nobody was on (#2534).** `player-end.js` and
  `dashboard.js` have hidden empty stands since #2130; `showAdminEndView` was the one view the fix
  never reached. It uses `hidden` rather than dashboard's `podium-place--empty`, whose only rule
  lives in `dashboard.css` — a sheet `admin.html` does not load. Ranks skip on a tie, so a full
  room with two players sharing first place showed two empty plinths.
- **A refused join answered in English on a translated screen (#2532).** #2511 passed the
  server's `message` straight through. All four codes in `JOIN_REJECTED_CODES` have an
  `errors.<CODE>` entry in every locale; the lookup simply never happened. It now uses `t`'s
  two-argument form — `t(key) || message` can never reach its right-hand side, because `t`
  returns the key on a miss.
- **Auto-generated issue titles arrived as Latin-1 mojibake (#2526).** The Cloudflare Worker is
  deployed by hand, and that copy once passed through a terminal buffer. The source is now pure
  ASCII with `\u` escapes, which survives the same route; a guard test fails on the next raw
  character.

### Changed
- **The five playlists new in 4.4.1-rc1 play on Apple Music (#2540).** They shipped with Spotify
  and Deezer URIs only, so `create_game` refused to start them on Apple. 138 of 159 gaps were
  filled through the iTunes search path — Odesli still answers 401. Tidal is untouched on purpose:
  it is in `_NAME_FALLBACK_PROVIDERS` and already plays these tracks by name search.
- **Thirty-four playlists carry a raised `version` again.** #2489 rewrote them without bumping,
  and `_copy_bundled_playlists` only overwrites an installed playlist when the bundled version is
  strictly greater — the chart badges it added would never have reached an existing install.


## [4.4.1-rc1] - 2026-09-02

A patch number, and it holds: no new mechanic, no new provider. Six defects from a full review of
the running app, two locale repairs, and five new playlists.

### Fixed
- **Sabotage tokens were never handed out (#2497).** The grant lived in `GameState.start_game()`,
  which no production path calls — both the websocket admin handler and the REST start view go
  straight to `start_round()`. The power-up had been inert since it shipped. The grant moved to the
  LOBBY-to-first-round transition, the one point both paths pass through. The minimum-player floor
  travelled the same dead path and now sits in the two entry points, which are the only places that
  can report the refusal.
- **A disconnected host's session could be taken over by name (#2501).** The deprecated name-based
  reconnect fallback re-attached a socket to an existing player and kept its `is_admin` flag, so a
  join carrying the host's display name — which is on the TV — inherited the host role without ever
  meeting the token check, because nothing was declared. The fallback stays open for players and
  now requires a verified Home Assistant login for a host session.
- **A mid-game reload could reset a player's score (#2508).** Two connection paths start on page
  load and nothing coordinated them: while the session reconnect was open but unacknowledged,
  `state.playerName` was null, so the name path tore the socket down with a `leave` — which removes
  the player server-side — and rejoined from scratch on the room average. The connect decision now
  has one owner and stands down if the session path already holds a socket.
- **One Title & Artist attempt per player per round (#2498).** Second attempts were accepted.
- **The Join button stayed dead after leaving a game (#2506).** Only the join-timeout path ever
  restored it; leaving, a session takeover, a failed reconnect and an unknown session all returned
  to the join view and left a disabled button reading "Joining…". The reset now happens where the
  view is shown, and re-derives the disabled state from the name in the box rather than simply
  enabling it.
- **A refused join is shown on the join view (#2499).** `escapeHtml` also escapes quotes, so
  attribute context is safe (#2505).
- **The onboarding tour counted "Step 5 of 4" (#2500).** The fifth card arrived with Title & Artist
  mode; the six `stepOf` strings did not. The number now comes from the card count at render time
  and the strings carry only the connecting word.
- **Eight translation keys did not exist (#2507).** `t()` returns the key itself on a miss and never
  a falsy value, so `t(key) || 'fallback'` is dead code: the steal modal's aria-label ended in
  `leaderboard.leader` and the admin toast read `admin.alreadyJoined`. Four more left hard-coded
  English on a German TV. A check now cross-references every literal `data-i18n` and `t('…')`
  against `en.json`.
- **The Spanish locale said "ano" where it means "año" in 14 strings (#2519)**, including the
  reveal screen after every round, and had dropped accents in 118 more.

### Changed
- **The catalogue reached 66 playlists and 8,403 songs.** Deutschrap Klassiker, Clásicos del Rock
  en Español, Rock Rioplatense, Vallenato Clásico and Música Colombiana Alegre.
- **Latin repertoire needs three sources for a release year.** Streaming catalogues and MusicBrainz
  agreed on 17 of 47 vallenato candidates, and every error ran late, because compilations and
  reissues dominate. The ISRC registration year is now a third signal, the year at least two agree
  on wins, and the agreement of two catalogue copies of one reissue is not evidence — two sources
  dated a Diomedes Díaz and Juancho Rois recording to 2006, twelve years after Rois died.

## [4.4.0] - 2026-09-01

Released as **4.4.0** rather than 4.3.1: the work shipped as the `v4.3.1-rc1`, `v4.3.1-rc2` and
`v4.4.0-rc1`…`rc4` release candidates, but a patch number promises bug fixes and this carries a
new game mechanic, a provider that needs no paid subscription, three new playlists and 1,069
more songs. Everything in those candidates is included.

### Changed
- **The catalogue reached 61 playlists and 8,211 songs**, from 58 and 7,142 at 4.3.0. Around a
  thousand of those songs came from four requests filed through the in-app button — a Schlager
  party list (#2372), a radio station's playlist (#2374), a guilty-pleasures list (#2373) and a
  soundtracks list (#2377). None became a playlist of its own: each overlapped the catalogue by a
  fifth to two thirds, so the usable songs were sorted into the decade, Schlager, Deutschpop and
  film playlists instead.
- **A soundtrack is dated by its work, not by its pressing (#2450).** The three signals behind a
  song's year describe the same reissue when all three are read off the linked track, so they
  agreed on a year decades off the work — the Seinfeld theme dated 2021 against a 1989 work. The
  rule now takes the earliest recording credited to that artist, with the work's own year as a
  ceiling where the artist is the composer of the film or series named in the title. A cover by
  different performers keeps its own recording's year, unchanged from the rule of 2026-08-20.
- **The catalogue figure in the README** now says 61 playlists and 8,211 songs. The landing page
  is served from the `gh-pages` branch and still says 59 and 7,671.

### Fixed
- **The final standings reach the players when the host ends a game (#2442, #2443).**
  `EndGameView` tore the game down before finalizing, so the podium never went out.
- **The YouTube backfill budget counts on the Pacific day (#2452, #2453)** and the playlist
  version is raised once per run rather than once per track (#2447).

## [4.4.0-rc4] - 2026-08-31

### Added
- **Two Spanish Disney playlists (#2385, #2386, #2433).** `clasicos-disney-castellano` (64 songs, Castilian) and `disney-latino` (54 songs, Latin American Spanish) ship as separate lists rather than one merged one: the same film is frequently a different recording, singer and lyric in the two regions, so merging them would have made half the entries wrong for half the players. Both arrived through the in-app request funnel.
- **Italian song trivia across the catalogue (#2434, #2436).** 1,289 songs now carry a `fun_fact_it`, up from 182, and eight playlists are complete in Italian. The 850 template-shaped texts were translated from their structure rather than their wording so no claim could drift; `eurovision-winners` and `world-cup-anthems` were translated in full. All 14 touched playlist files carry a raised `version`, without which `_copy_bundled_playlists` would only reach fresh installations.

### Fixed
- **Three duplicate songs removed from `salsa-y-merengue` (#2435).** 534 → 531. Two were the same recording under two Spotify ids, one was a live take of a track already present in its studio version. Thirteen further title pairs stay: different artist, therefore two legitimate questions.
- **Sixteen wrong or missing provider links repaired (#2430, #2431, #2432, #2437).** Nine wrong links and four lost artists in `salsa-y-merengue`, three more Apple links the artist fix exposed, and four wrong Apple Music URIs in `clasicos-disney-castellano`.

## [4.4.0-rc3] - 2026-08-31

### Added
- **Play through the free YouTube Music provider (#2426, #2428).** Beatify now supports `ytmusic_free`, the third-party Music Assistant provider by sproft, which streams YouTube Music without a Premium account. Every provider before this needed a paid plan. No catalogue change was required: the provider keys tracks by the YouTube video id, which already sits in the `uri_youtube_music` field, so the URI is derived rather than stored a second time. **6,935 of 7,671 songs are playable on it.** The provider has to be installed in Music Assistant separately; the wizard's subtitle says so in all six languages.

## [4.4.0-rc2] - 2026-08-31

Re-cut of `4.4.0-rc1` with no code change. `main` carries the same commit; only the version string differs.

## [4.4.0-rc1] - 2026-08-31

### Added
- **Collected row (#2324, #2368).** A year guess that lands inside the difficulty's close range pins the song to a row the player keeps for the rest of the game. The row ships in the reveal payload and in the final leaderboard, and the share card gains a line with the count and the year span it covers. Shape E of the five discussed on the issue: it touches no scoring path, because swapping the question is cheap and swapping the currency is not.

### Fixed
- **The game-over screen keeps its contents inside its boxes (#2130, #2417).** The winner's name broke mid-word and left the podium card, the award row wrote its values outside the card border, and a two-player game rendered a third, empty stand. Three causes, all horizontal: `.podium-place` could shrink under its stand's fixed width, the award cards had no `min-width: 0` against their `1fr` track, and `renderEndView()` filled all three podium slots unconditionally. The reveal standings from #2133 and #2157 are untouched. Reported by @boardnick0815 on v4.3.0 with a screencast and screenshots.
- **The round cap holds across playlists (#2418, #2419).** Selecting a round count did nothing once more than one playlist was picked: `PlaylistManager` capped `self._songs` but assigned `self._buckets` before the sample and never regrouped them, and the balanced path that serves a multi-playlist game reads the buckets. Measured before the fix, two playlists of 150 songs with a cap of 10 served all 300.
- **One rule decides whether a round is the last (#2421, #2424).** The flag counted what was left in the pool while the TTS announcement re-derived the question from `round >= total_rounds`. A song dropped on the playback-failure path is marked played without a round being committed, so the two disagreed and the spoken cue never came. The announcement now reads the flag, and the `total_rounds > 1` guard moved onto it.

### Changed
- **Salsa y Merengue, 534 songs (#2392, #2410).** The second-largest playlist in the catalogue. Latin America was previously covered by `fiesta-latina-90s` and fifty songs.
- **The decade playlists contain only their decade (#2403, #2411, #2413).** Nineteen songs sat outside their playlist's range. Eleven moved to the playlist of their own decade; the other eight already existed there and were removed rather than duplicated.
- **Seventy-seven fun facts stopped contradicting the answer (#2415).** They followed the template `A chart hit by ARTIST (YEAR)`, where the bracketed year was not a release date: a 1988 Eddy Grant song carried 2026. Corrected in all five languages.
- **Eighteen more provider links (#2409, #2412, #2416)** across Apple Music, YouTube Music and Deezer.
- **The catalogue figures in the README and on the landing page (#2422, #2423)** now say 59 playlists and 7,671 songs.

## [4.3.1-rc2] - 2026-08-23

### Added
- **Music Assistant resolves a Tidal track by name when no URI works (#2364).** Odesli's public API was retired on 2026-07-31 and was the only source Beatify had for Tidal ids, so a missing `uri_tidal` can no longer be filled. The name lookup runs strictly *behind* the stored URIs, with an edition check that rejects a remix, live take or karaoke version standing in for the recording asked for.

### Fixed
- **The start-failure banner docks above the footer instead of inside it (#2365).** Anchoring on the Start button put the banner into `.home-cta-bar`, a flex row, where it was squeezed to its min-content width and wrapped one character per line on a phone.

## [4.3.1-rc1] - 2026-08-23

### Added
- **Decade marks under the year slider (#2358).** Seventy-odd years of blank rail now carry labelled ticks, so the first drag lands near the target instead of somewhere to correct.
- **The slider ends where the playlist ends (#2347).** Bounds follow the songs actually shipped in the selected playlist rather than a fixed range.
- **The reason a game refuses to start reaches the host (#2295, #2309, #2302).** Twelve rejections collapsed into one generic message; each actionable failure now carries its own code, the admin screen shows which one fired, and the Mix tab keeps the server's reason instead of failing silently.

### Fixed
- **Only a genuinely lost session sends a player back to the join screen (#2353).** A brief network wobble used to force a mid-round rejoin.
- **The submit button no longer stays greyed out when an answer does not get through (#2354).** It re-enables and says so, with time still on the clock.
- **After a page reload the client believes the server about its own submission (#2355).**
- **The round deadline applies to steal and sabotage (#2352).** Power-ups were slipping through after the clock ran out.
- **The current answer is no longer readable from the status endpoint before the reveal (#2348).**
- **Playback confirmation waits for the speaker to actually change tracks (#2349).** A round could otherwise run against a song nobody heard.

## [4.3.0] - 2026-08-21

Released as **4.3.0** rather than 4.2.1: the work shipped as the `v4.2.1-rc1`…`rc3` release
candidates, but a patch number promises bug fixes and this carries three new features, four
new playlists and 1,162 more songs. Everything in 4.2.1-rc1 through rc3 is included.

### Added
- **Play from your own Music Assistant library (#45, #2082).** Contributed by **@DrMagicWolf**. Games can be sampled from the host's own library (Plex, Jellyfin, local files) instead of a streaming provider, with an enriched cached pool verified against MusicBrainz rather than raw local tags.
- **The host picks how many rounds a game runs (#1475).** Requested by **@Vanman777**. 10 / 20 / 30 / all / a typed number, with a live duration estimate; a rematch replays at the chosen length.
- **Italian, end to end (#2234).** Interface, config flow, spoken announcements, fun facts and award names, plus the locale parity guards extended to cover it.
- **Four new playlists.** `tomorrowland-top-1000` (825), `musica-italiana` (114), `sanremo-vincitori` (68) and `wiesn-party-hits` (100); `edm-anthems` grew 190 → 246. The catalogue is now 58 playlists and 7,142 songs.
- **Sudden Death names the ending it actually had (#2105).** "Best of the Survivors" when the rounds run out with several players alive.

### Fixed
- **The host gets their own music back after a game (#2143).** Track, position, shuffle and repeat are captured once per game and restored at the end.
- **A mid-game speaker switch no longer discards the outgoing speaker's volume (#1516 follow-up).**
- **The speaker start failure has a way out (#2269).** Persistent banner above the start button with a jump to the speaker list, instead of a toast that fades.
- **Removing the integration now really removes it (#2263).** Reported by **@proffalken**. `async_remove_entry` clears the saved setup and two storage keys.
- **The reveal standings no longer cut names off (#2130, #2134).** Reported by **@FurtiveD**. The card scrolls, the band is capped, and rows share the card's height so the text fits without a scrollbar.
- **"Last One Standing" was announced while others were still standing (#2103).**
- **Minified CSS was outside the drift guard (#2098).** 31 class rules never reached the stylesheet the browser loads.
- **291 malformed provider URIs across five playlists (#2247)**, plus a CI schema gate so the next one fails the pull request.
- **Seven stale Apple Music region ids in `schweizer-hits` (#2274)** and **a dead Apple id for *Surfin' U.S.A.* in `summer-party-anthems` (#2267)**.
- **Five wrong years (#2272, #2277).** Two Patent Ochsner songs, one by Varius Manx and one that was simply five years early; the fifth established the rule that a cover credited to a different artist carries the year of the linked recording.

### Changed
- **Music Assistant is set up before Beatify (#2144).**
- **The backfill agents stop re-asking for answers they already have (#2150)**, and pick their target playlist by fillable gaps rather than raw ones.
- **The Apple backfill hears a second opinion before rejecting on year (#2116).** Track duration within two seconds overrules the year gate.
- **Dead reveal CSS removed (#2132).**

## [4.2.1-rc3] - 2026-08-20

### Added
- **Italian, end to end (#2234).** The interface speaks Italian (1306 strings, at full key parity with English), Home Assistant's own config-flow dialog is translated, and the spoken announcements have their own Italian phrase pack rather than falling back to English. Song fun facts and award names appear in Italian too. The gap this closes was visible from outside the project: the catalogue had carried Italian music for weeks while the language picker offered five languages, none of them Italian.
- **Two Italian playlists.** `musica-italiana` (114 songs, 1960s to 2000s) and `sanremo-vincitori` (68 songs, every festival winner from 1951 to 2026). The Sanremo years come from the official Albo d'oro rather than from streaming metadata, which dates reissues instead of songs — *Grazie dei fiori* (1951) comes back from Deezer as 2021.

### Fixed
- **Removing the integration now really removes it (#2263).** Reported by **@proffalken**. Beatify had no `async_remove_entry` at all: `config/beatify/setup.json`, `data_quality_reports.json` and two HA `Store` keys survived a delete, so a fresh install was handed the speaker entity ids of the old one. When those speakers no longer existed, the game refused to start, and the in-app reset that would have cleared the blob is unreachable when no game can start. All four are cleared now, best-effort so a failure cannot leave Home Assistant with a half-removed entry.
- **291 malformed provider URIs across five playlists (#2247).** Bare numeric ids and Apple Music web URLs where the runtime expects `applemusic://track/<id>` and `deezer://track/<id>`. The resolver passes the stored value to Music Assistant unchanged, and per the #1379 guard a track with a region map drops its legacy field entirely, so 19 songs had a broken URI with no fallback behind it in seven storefronts. The CI schema gate now carries a `pattern` for Apple, Deezer, Tidal and every region-map value, so the next one fails the pull request instead of reaching a player.

### Changed
- **The locale parity guards cover Italian (#2234).** `test_i18n_locale_parity.py` and four vitest suites listed only de/es/fr/nl. That is the gap #1730 was filed for — es/fr/nl had silently fallen 133 keys behind `en.json` — and the newest locale was the only one shipping outside it.
- **The playlist generator asks contributors for Italian fun facts.** The client-side validator treats `fun_fact_it` as optional, matching the schema, so it never rejects a submission the CI gate would accept.

## [4.2.1-rc2] - 2026-08-13

### Added
- **Crate Digger: play from your own music library (#45, #2082).** Contributed by **@DrMagicWolf** — the largest external contribution the project has had, and the answer to a request that had been open since before the tracker was tidied. Games can now be sampled from the host's own Music Assistant library (Plex, Jellyfin, local files) instead of a streaming provider. Playback was never the hard part; MA already plays a library track. The hard part was **metadata good enough to guess against**: local tags carry the *pressing* year, so compilation and greatest-hits rips make whole eras look like the nineties; a difficulty slider is meaningless if "famous" means famous inside one collection rather than in the world; and MA's list models return no genres at all (measured at 20,000 list fetches → zero). The mode therefore builds an enriched, cached pool of the library, verified against MusicBrainz, rather than reading the tags and hoping. Six provider-neutral fixes travelled with it and benefit every user, whether or not they ever switch the mode on.

### Fixed
- **The reveal standings no longer cut names off silently (#2130).** Reported by **@FurtiveD**. Two causes, one symptom: the standings card sat at `overflow: hidden`, so anything past the bottom edge was simply gone — no scrollbar, no hint that there was more — and the lower-third band had no height cap, growing with close-call cards and verdict chips in exactly the rounds where the standings matter most. The card scrolls now, and the band is capped.
- **The reveal standings share their height instead of relying on a scrollbar (#2134).** A scrollbar is not operable on a television with no pointing device, so "scrollable, but nobody can scroll" was the honest version of the same problem rather than its fix. The #963 treatment from the Playing view now applies here too: rows share the card's height, each row is a size container, and the fonts scale as a fraction of the row's own height, so the text fits at any player count and any viewport height. The reason this never arrived with #963 is worth recording — the reveal row had no sizes of its own at all, it inherited everything from the generic leaderboard block. Nothing was forgotten; nothing was ever added.
- **The host gets their own music back after a game (#2143).** Every round is played with `enqueue: "replace"`, which wipes whatever Music Assistant had queued — for every MA user, in every round, whether or not they use Crate Digger. Nothing was ever remembered, so a game ended with the speaker parked on Beatify's last track and the host's own listening gone. The speaker's current track, playback position, shuffle flag and repeat mode are now captured once per game, immediately before the first replace, and handed back at game end: the track returns **paused, at the position it was at**. What sat *behind* the current track cannot come back — MA's `get_queue` reports `items` as a count and exposes only `current_item`/`next_item`, measured against a live queue, so the "first entry with replace, the rest with add" plan in the issue is not implementable against that interface. Music Assistant only; other platforms are never probed, and a failed snapshot is swallowed rather than allowed to fail the round.
- **A mid-game speaker switch no longer breaks its promises (#1516 follow-up, found via #2143).** `UpdateLobbyView` explicitly permits switching the speaker during PLAYING and REVEAL, and that path nulled the cached `MediaPlayerService` outright. The service is also where the outgoing speaker's pre-game volume lived, so the switch silently discarded it and left that speaker at party volume forever — a bug that predates #2143 by weeks and had gone unnoticed because nothing ever pointed at it. The snapshots now survive the switch on the game state and are handed to the replacement service, which restores **each speaker at its own captured level**, never the new speaker's. Switching back to an earlier speaker adopts its snapshot instead of re-capturing a level Beatify itself had set.

### Changed
- **Music Assistant is set up before Beatify (#2144).** `music_assistant` joins `after_dependencies` in the manifest. On its own this changes almost nothing — Beatify talks to MA through `hass.services.async_call` and `hass.config_entries`, never through an import, so hassfest had nothing to complain about. It is the correct order for an integration that calls another one's services, and it is what the Crate Digger library client needs, because that one *does* import from `homeassistant.components.music_assistant`.
- **The backfill agents stop re-asking for answers they already have (#2150).** The Tidal backfill has always remembered which tracks a provider demonstrably does not carry; Apple, Deezer and YouTube had no such memory and re-queried every open song on every run. Measured on 13 August: of Tidal's 143 remaining gaps, 126 were confirmed misses — exactly the kind of "no" that does not need fetching again. All four agents share one Odesli quota, and that quota returned `429` repeatedly that morning, so the waste was not free.
- **The Apple backfill hears a second opinion before rejecting on year (#2116).** When the year gate discards a candidate, track duration is now consulted: a match within two seconds is accepted after all. The duration only ever overrules in one direction — what the year accepts is never retroactively thrown out, and a test pins that. The two-second line comes from measurement, not taste: of twenty analysable rejections, fourteen sat within two seconds (eight of them at exactly zero), and the hit group ends at 920 ms.
- **Dead reveal CSS removed (#2132).** Every rule mentioning `.reveal-right-section` or `.reveal-left-section` is gone; the classes are left over from the old two-column reveal and no HTML, JS or Python file has assigned them since the switch to `.reveal-broadcast`. One of them reads as though it hides the rank-change arrow in the standings — it does not, the arrow is visible, and it was one of the things that made the name column look guilty during the #2130 analysis.

## [4.2.1-rc1] - 2026-08-11

### Added
- **The host picks how many rounds a game runs (#1475).** Requested by **@Vanman777** on 15 June — the only external feature request in the tracker, and open for 57 days. A game played every song of every selected playlist, so a 100-song playlist meant a two-hour evening nobody asked for; the round count was derived from the playable pool, never set. Step 4 of the setup wizard now offers 10 / 20 / 30 / all / a typed number, with a live duration estimate, and a rematch replays at the chosen length. `max_rounds=0` means "play everything" and is the default, so a client that never sends the field behaves exactly as before. Two placement decisions are pinned by tests: the cap runs *before* the difficulty ramp-up is built (truncating afterwards would serve only the easiest songs), and it samples rather than slices (the pool is grouped by playlist, so `[:n]` would serve only the first of a multi-playlist selection).
- **Sudden Death names the ending it actually had (#2105).** When the rounds run out with two or more players still alive, nobody is the last one standing — `compute_winners` has crowned the top-scoring survivor since #1749, but the END screen had no words for it and fell back to the ordinary podium. It now shows "Best of the Survivors" with the count that explains it, while a genuine 1v1 finish keeps the trophy and "Last One Standing".

### Fixed
- **Minified CSS was outside the drift guard (#2098).** `admin.html` and `player.html` load `styles.min.css`, but the build only ever generated and verified the `.min.js` bundles — the CSS was hand-maintained and drifted silently. **31 class rules and one `@keyframes` never reached the file the browser loads**, spanning three shipped features: the Sudden Death elimination view (merged 5 July), the Streak-Shield badge (22 July) and the Mix-tab continue button (28 June). `.eliminated-view` carries the flex centring and `min-height: 60vh` of the "you're out" screen, so it rendered as unstyled top-aligned text. This is the same failure #1263 had on the JS side, which is why the guard exists; it just never covered CSS. `build:check` now fails on CSS drift too.
- **"Last One Standing" was announced while others were still standing (#2103).** The END screen took the first surviving player whenever Sudden Death was on, without checking how many were still alive — contradicting both the withheld backend award and the leaderboard directly below it. Reachable in practice since the selectable round count: elimination starts in round 2 and removes one player per round, so N players need N rounds, and a cap of 10 leaves 11 players with two survivors.

## [4.2.0] - 2026-08-09

Stable cut of the 4.2.0 line ("Mix & Match") — see [release notes v4.2.0](https://github.com/mholzi/beatify/releases/tag/v4.2.0) for the user-facing notes covering the Smart Playlist Mixer and seasonal suggestions, Sudden Death, the six opt-in gameplay switches (Finale ×2, comeback token, ramp-up ordering, difficulty-scaled betting, Sabotage, Streak-Shield), the fairer speed bonus and unified side-challenge scoring, the speaker-twin and playback-recovery pass, cross-device setup reconciliation, the two-part Reset fix, and the catalogue growth from 46 playlists / 5,161 songs to 54 / 5,980 with Tidal coverage from 47.7 % to 86.5 % (detailed per rc below).

## [4.2.0-rc23] - 2026-08-09

### Fixed
- **Reset reloads the page again (#2041).** Reported by **@mholzi** on iOS Safari minutes after rc22 shipped: pressing Reset left the host screen exactly as it was, and only a manual browser reload landed on the wizard. The Home Assistant log showed the server half had run and the wizard appearing after the manual reload showed the localStorage clear had run, which left exactly one suspect between them — `navigator.serviceWorker.getRegistrations()`, awaited without a deadline. A rejected promise was always handled; one that never settles was not, and `await` on it skips every line below, including the reload. Every cleanup step now has a four-second deadline and the navigation moved into a `finally`, so no stall above it can strand the host on the screen they asked to leave. Thirteen new tests, each of the three steps pinned in its never-settles form.

### Changed
- **Five broken URIs repaired in `hitster-100-francais` (#2040).** Found by the rotating playlist health check. Tidal coverage moves 5,152 → 5,171 URIs (86.5 %) over one backfill wave.

## [4.2.0-rc22] - 2026-08-09

### Fixed
- **Reset on the host screen now really lands on step 1 of the wizard (#2036).** Reported by **@mholzi** from the ready-to-host screen. Both halves of the reset did what their code said: the browser dropped its seven `beatify_*` keys and reloaded, the server ended the running game. Nobody dropped the persisted setup blob, so the reload asked `/beatify/api/status`, got `setup_complete: true` back, and `reconcileSavedSetup()` wrote the saved speaker into the storage that had just been emptied — the "server wins" rule from #1927, applied to a client that had cleared itself on purpose. `shouldTrigger()` saw a configured host, kept the wizard shut, and `BeatifyHome` opened a fresh lobby: the exact screen the host had pressed Reset to leave. `ForceResetView` now deletes the blob as well, so there is nothing left to re-seed from. The reset therefore spans the whole installation rather than one device, which follows from it already ending the game for everyone. Twelve new tests, including that a failed delete still returns a usable response and that a rate-limited or unauthorized call leaves the blob untouched.

### Changed
- **Tidal coverage 4,378 → 5,152 URIs (+774).** Thirty-nine backfill waves since rc21 — the waves run hourly since 2026-08-08 instead of four times a day, which is where the step change comes from. Catalogue-wide Tidal coverage moves from 73.2 % to 86.2 %. Apple Music holds at 5,119 URIs (85.6 %); the two dead Apple links found in `hits-2010s-2020s` and the two wrong region-map URIs in `40s-50s-classics` were repaired in place, so the count is unchanged rather than stagnant.
- **The Apple backfill searches in two stages (#2007).** The bracketed suffix of a title (`(Radio Edit)`, `[Extended Mix]`) was part of the search term the script sent to Apple, so the plain title was never queried and tracks that are in Apple's catalogue came back as misses. The suffix is now dropped for the query and only re-applied at the matching gate. `hardstyle-hardcore-anthems` ends up at 181 of 190 Apple URIs; the nine remaining gaps were each traced by hand in #1977 (three alternate mixes, two artist mismatches, one title mismatch, three genuinely absent from every storefront) and are not a search problem.

## [4.2.0-rc21] - 2026-08-07

Pre-release — cut from current `main`. One integration fix and a large Tidal data pass; no gameplay changes.

### Fixed
- **Home Assistant no longer logs a blocking call on every served page (#1945).** `Detected blocking call to scandir … inside the event loop by custom integration 'beatify' at base.py line 99`, reported by **@pwhh20** alongside #1931. `async_apply_cache_tokens()` warmed the asset fingerprint in an executor and then called the sync substitution, which read the cache a second time. The TTL is five seconds; on a loaded instance more than five seconds pass between those two lines, so the entry was stale again and the rglob/stat sweep over `www/{css,js,i18n}` ran on the event loop. The wrapper's guarantee held only while the machine was fast enough, and the cost landed precisely when it was not. The prime step now returns the fingerprint it warmed and hands that value straight to the substitution, so the serve path never consults the cache twice; `_get_asset_version()` serves a stale entry rather than recomputing on the caller's thread, and only a completely cold cache still computes inline. Three new tests, each verified to fail without the fix.

### Changed
- **Tidal coverage 3,867 → 4,378 URIs (+511).** Twenty-six backfill waves since rc20, most of them against `finnish-iskelma-classics` (0 → 131 of 293) and a first pass over `trance-classics`. Catalogue-wide Tidal coverage moves from 64.7 % to 73.2 %. Apple Music gains 6 URIs over the same window; the other providers are unchanged.
- **The Apple backfill matcher compares bracketed suffixes instead of stripping them (#1980).** Both sides used to have `(Extended Mix)`, `[Pro Mix]` and the like removed before comparison, so an alternate mix reached a title similarity of 1.00 and passed the gate. A one-sided suffix is now checked against a small allowlist of recording-neutral suffixes and otherwise rejected. In the same change the artist rule was loosened from "first artist equal" to "catalogue artist present in the Apple credit", which fixes differently ordered multi-artist credits. Measured against twenty tracks of `divorced-dad-rock`, the new gate rejected three matches the old one had accepted: two live recordings and one censored edit.
- **The playlist health check matches titles across scripts (#1957).** Cyrillic and Latin spellings of the same title no longer count as a mismatch.

## [4.2.0-rc20] - 2026-07-31

Pre-release — cut from current `main`. Playback survives a throttling music provider, and the admin finally shows which speaker a round will play on.

### Fixed
- **A playback timeout no longer ends the game (#1936).** Music Assistant's Apple Music provider rate-limits and then retries after its own backoff — measured at 15.7s, longer than the deadline Beatify gives it. Every such track timed out with the speaker legitimately idle, was classified as systemic, and paused the game on the first occurrence with a re-authenticate banner for a provider that was working. A timeout now skips the song like a storefront gap; only three in a row still pause. The skip stops the speaker first, so a late retry cannot start the abandoned track under the next round. The first play of a game gets a third more time (15s → 20s) — a cold speaker was measured at 10.1s to first audio.
- **The home screen names the speaker (#1940).** The meta line built by #1927 was never rendered on the paths that actually land on the home view — it stayed on its placeholder, so the affordance meant to make a wrong-speaker game visible was invisible. It now refreshes when the wizard hides and again once the status fetch that carries its data resolves.
- **The setup wizard no longer opens on a configured device (#1941).** Its trigger ran before the server-side setup was seeded, so a fresh browser got the wizard on a fully configured instance — and once open it persisted state that brought it back on every later load. The seed now runs first.

## [4.2.0-rc19] - 2026-07-31

Pre-release — cut from current `main`. Three integration fixes, all in the speaker-selection and sign-in paths.

### Fixed
- **Speaker selection is reconciled across devices (#1927).** The server-side setup blob was only ever used to seed a *pristine* browser, so a device holding any Beatify localStorage kept its own speaker forever and a newer pick made elsewhere stayed invisible to it — a game configured on a phone could start on a laptop and play in a different room. The speaker now has one source of truth (the server), a pick made in the admin is written through to it immediately, and the home screen names the resolved speaker before the first round. The pause banner names it too, and a playback failure now logs the URI that was actually attempted instead of the song's Spotify base field.
- **The session no longer expires 30 days after first login (#1932).** The `beatify_refresh` cookie was set only by the OAuth callback and never re-issued, so its 30 days ran from the first login however active the user was. A successful refresh now rolls the cookie, making the window measure inactivity rather than existence.
- **The terminal sign-in error screen is translated (#1933).** Its heading, body and button were hardcoded German on a full-screen overlay. All five locales now carry the strings, with English as the fallback when translations have not loaded or an entry is missing.

## [4.2.0-rc18] - 2026-07-29

### Added
- **Polskie hity radiowe 🇵🇱 — 92 tracks (#1891).** Polish pop and rock radio hits spanning 1972-2016, with the heart of the collection in the 1990s and 2000s (75 of 92 tracks). The third Polish playlist alongside Polskie przeboje wszech czasów and Polski Rock; seven tracks already curated in those two were dropped as duplicates, so the catalogue gains 92 genuinely new songs rather than 100 with overlap. Added in `polish-hits-90s-00s.json` (commit `274463f4`); rc18 is the first release that carried it.

## [4.2.0-rc17] - 2026-07-22

Pre-release — cut from current `main`, supersedes rc16. Two gameplay changes from the Fable-review backlog, plus documentation for the AI playlist workflow.

### Added
- **Streak-Shield (#1666).** Reaching a streak milestone (3, 5, 10, 15, 20, 25 — the same table the streak bonus reads) hands the player a shield. The next wrong answer spends it instead of resetting the streak, so a single slip no longer undoes a long run. At most one shield is held at a time, it survives between rounds but not between games, and it absorbs **every** wrong answer including ones caused by a Sabotage timer-cut or freeze — a shield that failed against the one mechanic built to cause misses would be worse than no shield. The shield protects the run, not the points: no streak bonus is paid for the absorbed round, because the answer was still wrong. The reveal shows a 🛡️ line naming the streak it saved — on the wrong-answer path and the missed-round path alike, localized in all five languages. On a missed round it replaces the "lost your X-streak" notice, which would otherwise mourn a streak the player still has.

### Added
- **FAQ for the LLM Playlist Generator (`docs/llm-playlist-generator.md`, since folded into the README).** The in-app guide already warns that assistants truncate large playlists, but only inside the generator modal — a user who hits the wall and searches the web, or asks in the forum, finds nothing. This page answers the same questions where they can be found and linked. It also gives the number the in-app hint does not: one finished song is ~920 characters (~260 tokens), so 32 songs land near 8 400 tokens — which is why the ceiling sits at ~30 songs and not somewhere arbitrary. Reported on the HA forum (thread 998895) before the in-app guide existed.

### Changed
- **Crowd-Court resolves as soon as everyone has voted (#1667).** The near-miss vote window in Title & Artist mode held REVEAL for a fixed 30 seconds even when every eligible player had already tapped 👍/👎 — dead air with nothing left to decide. The window now closes as soon as all votes are in. Eligibility follows the rules the vote handler already enforces: active players only (a stale ghost socket cannot hold the room, #928), eliminated players excluded (#827), and nobody counts as a voter on their own near-miss. When nobody *can* vote — a solo game, or a near-miss whose only other players are gone — the timer runs as before rather than resolving instantly. The 30-second window itself is unchanged and stays fixed.

## [4.2.0-rc16] - 2026-07-22

Pre-release — cut from current `main`, supersedes rc15. One admin fix found by the live-test screenshot stage (the API reported the state as healthy), plus a Tidal backfill wave.

### Fixed
- **The admin no longer renders an empty page while a game sits in the lobby (#1868 follow-up).** Loading `/beatify/admin` with a LOBBY game showed the logo, three header buttons and the version line — nothing else. `showLobbyView()` renders into `#home-view`, which ships `hidden` and is un-hidden only by `BeatifyHome.enter()`; on the boot path that finds an existing lobby, `enter()` is deliberately skipped because it would create a second game (#1365), so nothing ever revealed the container. The lobby path now reveals it itself. The guard added for #1868 could not catch this: `adminHasVisibleView` accepted `body.home-mode` as proof a view was up, and `admin.html` ships that class statically — so the predicate returned true on every page load and the recovery never fired. It now requires the mode **and** its container to be visible.

### Changed
- **Tidal coverage** — one backfill wave added 19 `uri_tidal` entries; `ballermann-party-hits` is now complete at 189/189 (#1879).

## [4.2.0-rc15] - 2026-07-22

Pre-release — cut from current `main`, supersedes rc14. A reliability pass on the three bugs found in the rc14 play session (no playback dispatched, the round timer that never fired, the round duration nobody chose), plus the admin boot guard, the stale-playlist cleanup, a debug-logging fix, and a Tidal backfill.

### Fixed
- **Debug logging no longer cripples the integration (#1866).** Turning on `custom_components.beatify: debug` — the level we ask users for when we need diagnostics — slowed Beatify's own HTTP path by 50–500× (a `/beatify/api/status` call went from 0.03s to 2–15s) and starved the event loop badly enough that the server-side round timer missed its deadline (#1865). The media-player compatibility scan re-emitted its per-entity skip reasons on every status call, and the admin polls that endpoint every ~3s; those reasons are static per entity and are now logged only when they change. Per-request `[Companion-Debug]` and per-frame `[WS-Debug]` records moved to a separate opt-in logger, `custom_components.beatify.debug.wire`, so they are no longer switched on by the documented diagnostics level.
- **Stale playlist copies left behind at a former path are now removed (#1864).** Copying bundled playlists into the runtime directory only ever created or version-bumped files, never removed them. When a shipped playlist moved inside the bundle, the copy at the old path stayed on disk — still discovered, still listed in the picker under the same name, and still playable — so a host could pick a playlist and silently get an outdated copy. On the reporting instance this left 28 files at the legacy flat path, 13 of them duplicates of a current playlist and 8 at an older version; `schlager-klassiker` served 60 songs instead of 96. Startup now deletes runtime copies of shipped playlists that sit anywhere other than where they ship today, provided the current copy is present. User-created playlists, anything under `user/`, and playlists we no longer ship are never touched.
- **The lobby now shows the round duration the game will actually use (#1867).** The chip rendered the duration straight from stored settings while start-game sent `adminState.selectedDuration` — two separate reads, so the lobby could advertise 45s while the server ran a different timer with nothing to see. Both now read the same value. Stored durations are coerced and range-checked on the way in, and an unusable one leaves the current value alone instead of being silently replaced.
- **The lobby shows the round duration the server is really counting (#1867).** `round_duration` was the one create-game setting the server never echoed back: the client posted it once and could not read it again, so every duration on screen was the browser's own intent and a mismatch was invisible by construction — the reported case (lobby "45S", server 30.0s) could only be found in the log. The value is now part of the game state the server broadcasts, and once a game exists the lobby renders that number; if a pending setting differs, both are shown. This matters because the duration is fixed when the game is created and no endpoint changes it afterwards, so a setting edited after the lobby was opened does not apply to the running game — previously it was displayed as though it did. Creating a game also logs the duration it starts with and what the client asked for, so the next report of a wrong timer does not need log archaeology.
- **The admin can no longer boot into an empty page (#1868).** Reloading `/beatify/admin` after completing the wizard could leave both the wizard container and the home view hidden — logo, two header buttons and the version footer, and no way back except clearing `localStorage`. Neither root is visible by default (`#home-view` needs `body.home-mode`, `#wizard-root` needs `body.wizard-active`), so any boot path that ended in neither branch rendered nothing. The boot sequence now ends in a guard that always leaves a usable view up, preferring the home view and falling back to the wizard. A failing `/beatify/api/status` call also routes into the home view instead of writing an error into a container the stylesheet keeps hidden.
- **A round no longer starts when Music Assistant never took the speaker (#1863).** After the playback wait timed out, Beatify accepted the attempt as "MA is probably still buffering" whenever the speaker's `media_title` had changed at all — including when the player reported no active Music Assistant queue, meaning MA had not accepted the request for that speaker in the first place. The round then started with a live timer, no music, and nothing in the log above WARNING. A player that reports an empty `active_queue` is now treated as a failure, so the game pauses and shows the recovery banner instead. Players whose Music Assistant version does not report `active_queue` at all keep the previous buffering tolerance unchanged.
- **The client's round-duration floor matches the server's again (#1867).** `admin/util.js` documented its bounds as a mirror of `const.py` but shipped a minimum of 10 against Python's 15, so a stored duration of 10–14 passed client-side normalisation and was then rejected by the server with a 400. The floor is now 15, and a test parses `const.py` so the two cannot drift apart unnoticed. No duration the wizard offers (30 / 45 / 60) is affected.
- **A round no longer depends on its own timer task, or on an open browser, to end (#1865).** The round timer is a single `asyncio` task that sleeps to the deadline and then ends the round; if it is cancelled, raises, or blocks in the time-up announcement, nothing on the server noticed. The only rescue was the countdown running in a player's browser, so a TV-only setup or a host with a locked phone sat on `PLAYING` indefinitely. A periodic check owned by the config entry now ends any round whose deadline has passed by more than a short grace period, independent of the round's own task and of any connected client. It stays a backstop: a timer running slightly late still ends its own round, and `end_round` is idempotent so the two cannot double-fire.

### Changed
- **Tidal coverage** — two backfill waves added 38 `uri_tidal` entries across two playlists (`ballermann-party-hits`, `100-greatest-rock-songs`) (#1873, #1876).

### Removed
- **Dead flat-admin timer selector.** `setupTimerSelector` / `updateTimerButtons` / `setTimerDuration` bound to `.timer-btn`, which no longer exists in any template — the wizard uses `.chip[data-duration]`. `setupTimerSelector` had no caller, so none of it could run (#1867).

## [4.2.0-rc14] - 2026-07-21

Pre-release — cut from current `main`, supersedes rc13. Adds the Sabotage power-up plus a week of new playlists, catalogue repairs and a large Tidal backfill.

### Added
- **Sabotage power-up (#1665).** An opt-in mode giving every player one Sabotage token per game, spent on an opponent who is still guessing. The saboteur picks only the target; the effect is rolled server-side (Timer-Cut −5s on the target's personal deadline, Forced-Bet double-or-nothing, or a 3s Freeze) and enforced authoritatively on the submit path. Self-, submitted-, eliminated- and double-sabotage are rejected. Host toggle in the setup wizard, localized in all five languages.
- **New community playlist: Best Canadian Hits** — top 100 Canadian tracks (#1848).
- **New community playlist: 100 Greatest Rock Songs** — 122 unique tracks spanning seven decades, acquired from all 123 source entries with one later duplicate recording removed. A metadata follow-up corrected two original-release years, source artist credits, provider-version matches, and localized fact parity (#1828, #1850).
- **New community playlist: Québécois 1990–2020** — 126 unique recordings from all 128 positions in the live source, with two later duplicate encodings removed. Includes complete ISRCs, five-language facts, alternate-artist decoys, and only edition-verified provider mappings (#1827).
- **New community playlist: Deutschrock Best-Of** — 100 tracks (#1832).
- **Docs site** — an animated gameplay hero (#1856) and a first-game quickstart (#1859).

### Changed
- **Schlager-Klassiker** grown by 36 old German Schlager classics (#1833).
- **EDM Anthems metadata completion (#1830)** — reconciled the live source against the catalogue, added newly unrepresented recordings, removed a duplicate-ISRC encoding, restored exact credits and ISRCs, and retained only edition- and duration-verified provider mappings.
- **More Tidal coverage** — +283 URIs backfilled across the catalogue over 13 waves; Tidal now covers 3,411 of 5,929 songs (57%).

### Fixed
- **Repaired broken or wrong track URIs** found by the daily playlist health check — 90er-hits (#1846), best-canadian-hits (#1857), movies-100-greatest-themes, and the YouTube Music URI for Summer Nights in summer-party-anthems (#1841).

## [4.2.0-rc13] - 2026-07-14

Pre-release — a UX fix plus a week of catalogue repairs on top of the Gameplay Tension cycle. This is the release-candidate for v4.2.0 "Mix & Match".

### Fixed
- **The Sudden Death toggle now explains why it is disabled on touch devices (#1799).** The reason (fewer than 3 players) was only shown in a hover tooltip, so on a phone or tablet the toggle just looked broken. It is now stated inline under the toggle.
- **Repaired broken track URIs** across the catalogue, found by the daily playlist health check — dead Apple Music URIs in hitster-100-en-espanol (#1798), ballermann-party-hits (#1804), trance-classics (#1809) and disco-funk-classics (#1814), a dead YouTube Music URI in anime-openings (#1802), and a broken URI in finnish-iskelma-classics (#1807).
- **Corrected the release year** for Norman Greenbaum – Spirit In The Sky, 1970 → 1969 (#1812).

### Changed
- **EDM Anthems metadata completion (#1830)** — reconciled the live 105-position source against the catalogue, added three newly unrepresented recordings, removed one duplicate-ISRC encoding, restored exact Spotify credits and ISRCs, replaced generic facts, added alternate-artist decoys, and retained only edition- and duration-verified provider mappings.
- **More Tidal coverage** backfilled across the catalogue (+22 URIs in ballermann-party-hits).

## [4.2.0-rc12] - 2026-07-07

Pre-release — a small reliability pass that quiets two warnings seen in a live game, on top of the Gameplay Tension cycle.

### Fixed
- **No blocking I/O on the HTML serve path.** The asset cache-buster fingerprint is now primed in an executor instead of being recomputed inline on the event loop, so serving the admin/player/dashboard/analytics pages (or `sw.js`) no longer trips Home Assistant's blocking-call detector (`scandir` inside the event loop) when the fingerprint cache's TTL expires.
- **Sudden Death no longer logs a spurious phase-transition warning.** When the first round's playback fails (e.g. an unreachable speaker), the game pauses straight from `LOBBY`; that `LOBBY -> PAUSED` edge is now a recognised transition instead of an "Unexpected phase transition" warning (#768/#1627, #1273).

### Changed
- **More Tidal coverage** backfilled across the catalogue (#1796, #1797).

## [4.2.0-rc11] - 2026-07-06

Pre-release — a gameplay-tension pass on top of the Mix & Match / Sudden Death cycle: four opt-in modes that keep trailing players in the game and reward taking a risk, plus a fairness fix to the side challenges. See the GitHub release for the user-facing notes.

### Added
- **Ramp-up ordering (#1726, opt-in).** A new setup-wizard toggle orders songs into a difficulty arc — easier early rounds building to harder ones, with the hardest known song saved for the finale — using the per-song difficulty stats the integration already tracks. Off by default (uniform random unchanged); falls back to random until songs have enough play history.
- **Finale mechanic (#1725, opt-in).** Two independent toggles: **Finale ×2** doubles the accuracy score in the last round (with a "Finale ×2" banner) so a late gap is still winnable, and a **sudden-death tiebreaker** runs a one-round playoff among players tied for first (when songs remain) instead of declaring a shared winner. Default off; normal end-game unchanged.
- **Comeback token (#1724, opt-in).** After the halfway round, the bottom third of still-active players who don't already have a Steal each receive one (max one per player per game) — rubber-banding the power-up toward the players its effect actually helps. Off by default.
- **Difficulty-scaled betting (#1727, opt-in).** The bet payout now scales with song difficulty (easy ×2 / normal ×3 / hard ×5) instead of a flat ×3, so betting on a Hard track is no longer strictly bad play; the current payout is shown on the bet toggle. Off by default (flat ×3 unchanged).

### Changed
- **Unified side-challenge scoring (#1723).** The movie quiz is now winner-takes-all like the artist challenge: only the single fastest correct guesser earns +5, everyone else earns 0. This **removes the movie quiz's 2nd/3rd-place bonus tiers** ([5, 3, 1]), which let one fast phone sweep every round in larger groups. Both side challenges now behave identically.
- **More Tidal coverage** backfilled across the catalogue.

## [4.2.0-rc10] - 2026-07-05

Pre-release — adds the Sudden Death game mode and a broad reliability / performance / accessibility pass on top of the Mix & Match cycle. See the GitHub release for the user-facing notes.

### Added
- **Sudden Death mode (#827, #1472).** An opt-in elimination format: after each round (from round 2 on), the surviving player with the lowest round score is knocked out for the rest of the game — last one standing wins. Ties for last go to the slowest submitter. Requires at least 3 players, and can be armed in the setup wizard or toggled live from the reveal screen. The TV shows an "OUT" takeover for players eliminated that round.
- **Three new community playlists** — "🌪️ Funk Carioca" (20 Brazilian baile funk hits), "🇵🇱 Polish All-Time Hits" and "🇵🇱 Polish Rock", all year-mode ready with multi-provider URIs.

### Changed
- **Fairer speed bonus (#1722).** The speed multiplier now holds its full value through an opening grace window (the first third of the round) before decaying to the deadline, so taking a moment to actually recognise the song no longer costs the bonus; scores round rather than truncate, so the 1-point tier keeps its bonus too.
- **Faster, lighter gameplay.** Game start no longer re-parses the playlist on the event loop (#1766), in-round broadcasts are debounced (#1763), and the per-frame leaderboard payload was slimmed and re-hydrated client-side (#1765) — smoother in busy, many-player rooms.
- **More Tidal coverage** backfilled across the catalogue over the cycle.

### Fixed
- **Reaction feedback (#1757).** A reaction attempted while the socket is reconnecting no longer silently burns the one-per-round budget, and the chosen emoji now lights up as used.
- **Styled "Start anyway?" gate (#1758)** replaces the native confirm dialog, which was silently suppressed in some Android WebView / PWA contexts.
- **Bigger tap targets (#1759)** on the kick, seasonal-dismiss and coarse year-step buttons (44px), and **keyboard focus is now trapped and restored** across every player dialog (#1760).
- **Offline fallback (#1761).** A dropped network now shows a friendly offline page instead of the browser's raw error screen; the service-worker cache prune no longer evicts the app shell.
- **~40 additional review findings** across scoring, round-end handling and Sudden Death interactions were fixed in the same pass.

## [4.2.0-rc9] - 2026-06-28

Pre-release — completes the speaker-twin fix so a previously-saved selection can't strand you on a non-streaming speaker. See [release notes v4.2.0-rc9](https://github.com/mholzi/beatify/releases/tag/v4.2.0-rc9) for the user-facing notes.

### Fixed
- **A saved speaker that points at the native duplicate of a Music Assistant speaker is now healed automatically (#1627 follow-up).** rc8 hid the native twin from the picker, but a selection saved earlier (e.g. from a prior session) still pointed at it, so the game could fail to start ("Media player not responding"). Beatify now remaps a saved native-twin selection to its Music Assistant twin (same `unique_id`) — both in the setup/Mix flow and as a safety net at game-start, so every path heals — and clears a saved selection that no longer exists.

## [4.2.0-rc8] - 2026-06-28

Pre-release — fixes a speaker-picker footgun that could send playback to the wrong (non-streaming) entity. See [release notes v4.2.0-rc8](https://github.com/mholzi/beatify/releases/tag/v4.2.0-rc8) for the user-facing notes.

### Fixed
- **Speaker picker no longer lists the native duplicate of a Music Assistant speaker (#1627).** When a Sonos (or similar) speaker is exposed both natively and through Music Assistant, Home Assistant shows two entities for the same physical speaker. Picking the native one broke playback (`UPnP Error 800` — it can't resolve provider URIs) and paused the game. Beatify now hides the native twin when a Music Assistant entity with the same `unique_id` exists, so only the streamable speaker is offered.

## [4.2.0-rc7] - 2026-06-28

Pre-release — the Smart Playlist Mixer now flows through the full setup wizard, plus more Tidal coverage and a data fix. See [release notes v4.2.0-rc7](https://github.com/mholzi/beatify/releases/tag/v4.2.0-rc7) for the user-facing notes.

### Added
- **New community playlist "🌪️ Funk Carioca" (#1554).** 20 Brazilian baile funk hits spanning 2000–2018.

### Fixed
- **The Mix tab can now continue into the setup wizard (#1625).** Building a mix in the wizard's Mix tab left you stuck — the only action was "Mix starten", which started the game immediately and skipped the rest of setup. The Mix tab now shows a "Weiter →" button that carries your built mix into the next setup step, exactly like picking a playlist.
- **schweizer-hits: repaired 3 broken track URIs.**

### Changed
- **+36 Tidal URIs** backfilled across the catalogue (two waves, #1623 / #1624).

## [4.2.0-rc6] - 2026-06-27

Pre-release — fixes a Smart Playlist Mixer blocker reported from the field, plus a Tidal catalogue top-up. See [release notes v4.2.0-rc6](https://github.com/mholzi/beatify/releases/tag/v4.2.0-rc6) for the user-facing notes.

### Fixed
- **Mix tab no longer blocks with "Select a media player first" inside the setup wizard (#1619).** The wizard saves the chosen speaker to local storage, but the Mix tab wasn't reading it there, so "Mix starten" wrongly demanded a media player even after one was picked in step 1. It now resolves the speaker from the same source as the rest of the app.

### Changed
- **A re-render no longer drops a still-valid speaker selection (#1619 follow-up).** A routine status refresh (e.g. a speaker briefly going unavailable) used to silently clear the selection; it is now kept as long as the player is still present.
- **+55 Tidal URIs** backfilled across the catalogue (three backfill waves, #1616 / #1617 / #1622).

## [4.2.0-rc1] - 2026-06-24

Pre-release — Smart Playlist Mixer, in-product seasonal suggestions, and a faster first round. See [release notes v4.2.0-rc1](https://github.com/mholzi/beatify/releases/tag/v4.2.0-rc1) for the user-facing notes.

### Added
- **Smart Playlist Mixer (#1538).** A new "Mix" tab in the playlist picker assembles a de-duplicated set on the fly from any combination of decade / style / region / special tags and a target size (30 / 50 / 100 songs). Optionally save the result as a community playlist.
- **Seasonal playlist suggestions in the setup UI (#1539).** The setup screen surfaces a dismissible "suggestion of the season" chip (Carnival, Eurovision, World Cup, Summer) that adds the matching playlist in one tap; dismissed per season.

### Changed
- **Faster first round (#1540).** The media player service is now pre-warmed during the lobby, removing the cold-start lag at the start of Round 1 (follow-up to #803).

## [4.1.3] - 2026-06-24

Content + reliability release — two new German community playlists plus speaker and Android-translate fixes. See [release notes v4.1.3](https://github.com/mholzi/beatify/releases/tag/v4.1.3) for the user-facing notes.

### Added
- **Speaker volume is restored when the game ends (#1516).** If the host adjusts the speaker volume during a game, Beatify now hands the speaker back at its original pre-game level when the game ends — no more manually resetting the volume after every round. Complements the existing party-lights state restore (#331/#1402).
- Added 60 tracks to new community playlist "Sommerklassiker ☀️" — international summer hits spanning 1978–2023 (#1519).
- Added 50 tracks to new community playlist "NDW – Neue Deutsche Welle" — German New Wave hits spanning 1976–1986 (#1517).

### Fixed
- **Speaker selection now applies immediately (#1526).** Choosing a different speaker in the wizard takes effect right away instead of routing playback through the previous selection until Home Assistant restarts.
- **Android Chrome no longer auto-translates the UI (#1527).** The page language is rendered server-side so the initial HTML already matches the locale, stopping the browser from re-translating the already-correct German strings.

## [4.1.2] - 2026-06-22

Content release — new German Disney playlist with the guess-the-film bonus. See [release notes v4.1.2](https://github.com/mholzi/beatify/releases/tag/v4.1.2) for the user-facing notes.

### Added
- **New community playlist "Disney Hits Deutschland 🇩🇪" (97 songs).** German-language Disney songs across the decades (Das Dschungelbuch 1967 → Mufasa 2024), year-mode ready with a verified film year per track and multi-provider URIs (Apple Music, Deezer, YouTube Music, Spotify). The guess-the-film bonus is enabled — each track carries its Disney/Pixar film plus two decoy choices, across 40 distinct films. Movie assignments, years and fun-facts were cross-checked by a multi-agent verification pass (#1505).

## [4.1.1] - 2026-06-20

Content release — two new community playlists. See [release notes v4.1.1](https://github.com/mholzi/beatify/releases/tag/v4.1.1) for the user-facing notes.

### Added
- **New community playlist "100% Brasil 🇧🇷" (66 songs).** Brazilian hits across the decades, year-mode ready (verified original release year + ISRC per track) with multi-provider URIs — Apple Music, Deezer, YouTube Music and Tidal alongside Spotify (#1495).
- **New community playlist "100% Français 🇫🇷" (100 songs).** French hits across the eras (chanson, pop, rap, variété), same enrichment: verified release year + ISRC per track, multi-provider URIs, and fun facts in five languages (#1496).

### Changed
- Renamed the country playlist packs to the "100% &lt;Country&gt;" scheme — "100% Brasil" and "100% Français" — dropping the previous third-party game name, matching the existing "100% en Español".

### Fixed
- Corrected the Lady Gaga – "RUNWAY" release year (2021 → 2026) in EDM Anthems (#1499, #1501).
- Fixed an invalid empty `certifications` value (`{}` → `[]`) in Finnish Schlager Classics that broke the playlist JSON schema gate (#1504).
- Cleaned up stale/incorrect track URIs in Trance Classics (#1503), Harder Styles (#1494) and Finnish Iskelmä Classics (#1492).

## [4.1.0] - 2026-06-18

Stable cut of the 4.1.0 line ("Rock Solid, New Look (Now on Amazon Music)") — see [release notes v4.1.0](https://github.com/mholzi/beatify/releases/tag/v4.1.0) for the user-facing notes covering the Spotlight Stage / Podium Stage reveal redesign, the Amazon Music provider, the screen-wake / TV-reconnect / login-loop reliability pass, the storefront-aware Apple Music fix, the Title & Artist polish, party-light fixes, and the security pass (detailed per rc below).

### Added
- **New community playlist "Finnish Schlager Classics 🇫🇮" (293 songs).** Consolidates several overlapping Finnish iskelmä submissions (#1476/#1477/#1478/#1480/#1481/#1482) into one canonical playlist, deduplicated by ISRC then by Spotify URI (325 → 293 unique). Covers iskelmä/schlager from Olavi Virta to today (1949–2026). All 293 songs carry a verified original release year (the final 15 missing years were backfilled from Wikipedia/Discogs/Pomus sources rather than the unreliable ISRC year code) and a verified ISRC, so the playlist is year-mode ready. Songs are sorted ascending by year.

## [4.1.0-rc9] - 2026-06-13

### Changed
- **Consolidated the user-facing v4.1.0 release notes.** The release notes now cover the whole 4.1.0 line in one place — the Spotlight Stage / Round-Delta / Podium Stage / Broadcast Lower-Third reveal-and-dashboard redesign (rc1–rc8) alongside the Amazon Music provider, the screen-wake / TV-reconnect / login-loop reliability pass, the storefront-aware Apple Music fix, the Title & Artist polish (including the "Name the Song" start fix), and the security pass. This is the release candidate for stable 4.1.0; no functional code change since rc8.

## [4.1.0-rc8] - 2026-06-13

### Changed
- **TV dashboard reveal redesigned as "Broadcast Lower-Third" (design-shotgun).** The spectator reveal screen is rebuilt to match the shipped Spotlight/Podium language: a now-revealing card (cinematic cover + title/artist), this-round results, a standings card, and a full-width lower-third band that announces the answer. In year mode the band is the big pink→cyan year hero AND a "🎤 the artist — <winner> +5" chip now surfaces the guess-the-artist mini-game result (it was never shown on the TV before). In "Name the Tune" mode the year hides and the band announces the title + artist with the Crowd Court "close calls decided" verdicts. Element ids are preserved so the existing renderers (leaderboard, top guesses, TA voting, fun fact, difficulty, countdown) keep working; a new `renderDashboardArtistChallenge` adds the year-mode artist result. Scoped under `#dashboard-reveal .reveal-broadcast`.

## [4.1.0-rc7] - 2026-06-13

### Fixed
- **"Name the Song" (Title & Artist) mode no longer starts as a year-guess game.** The wizard saved the chosen mode, but the admin home→start hydration path (`admin.js` `hydrateFromStorage`) copied every game-mode flag from saved settings into `adminState` *except* `titleArtistMode`, so the start payload sent `title_artist_mode: false` and players got the year input instead of the title/artist text fields. The settings→`adminState` mapping is now a single shared helper (`applyStoredGameSettings` in `admin/util.js`) covering all five mode flags, with unit tests — so a new mode flag can't be dropped on this path again.

### Changed
- **Reveal host buttons are now equal-sized.** "Invite Players" and "Next Round" share the same box metrics (width + height); only their colour differs (pink primary vs ghost).

## [4.1.0-rc6] - 2026-06-13

### Changed
- **Reveal artist-result + fun-fact tightened (design-shotgun).** Two tall stacked cards on the year-mode reveal collapse into less scroll. The artist-challenge result no longer gets its own card — it folds into the song-strip card as a slim inline row (🎤 artist + a green "got it" / muted "nobody guessed" chip). The Fun Fact card now leads with the chart/cert/award badges as prominent tiles (📊 / 💿 / 🏆) and demotes the prose to a trimmed two-line hook, so it reads at a glance before auto-advance instead of as a wall of text. HTML + `#reveal-view`-scoped CSS only; `renderArtistReveal` is unchanged (same element ids, relocated).

## [4.1.0-rc5] - 2026-06-13

### Changed
- **TV dashboard game-over screen redesigned as "Podium Stage" (design-shotgun).** Removed the "Share Results" emoji-grid card (sharing is a player-phone action, not a shared-TV one) and rebuilt the end screen as a one-glance broadcast finale: a gradient "GAME OVER" header with a rounds/players meta line, a three-column stage — full standings (places 4+, with the in-game leaderboard scroll-box override so everyone shows) · a crowned gold winner podium with player-coloured avatars · a **Game Highlights reel** — and a superlatives award row across the bottom. The highlights data (Issue #75: exact-year calls, streaks, photo-finishes, heartbreakers) was always sent by the server but never rendered on the TV; it now drives the reel, localised. The stats-comparison ("vs all-time average") survives as a slim header pill. All scoped under `.end-stage-layout` so the in-game leaderboard and reveal are untouched.

## [4.1.0-rc4] - 2026-06-13

### Changed
- **Reveal standings redesigned as a "Round-Delta Ledger" (design-shotgun).** The reveal's Standings card no longer shows a plain rank · name · total list. Each row now fuses the overall standing with the round outcome: rank + movement arrow (▲/▼/–), a player-coloured avatar, the player's name with a "YOU" tag, their guessed year and accuracy ("1985 · 3 off", or "Exact!" in green), event chips (🔥 streak, 🥷/🎯 steal, 🎲 bet), and a big cumulative total with this round's +delta beneath it in neon green. Standing-first emphasis; lower ranks taper-dim; the current player's row is pink-rimmed; everyone is shown (no scroll box). A reveal-scoped `renderRevealStandings()` + `.rstand-*` styles replace the shared leaderboard renderer for the reveal surface only — the in-game leaderboard and TV dashboard are untouched.

## [4.1.0-rc3] - 2026-06-13

### Fixed
- **Spotlight Stage reveal: removed the large empty gap below the year cards.** The rc1 skin's "lift content above the backdrop" rule (`#reveal-view .reveal-container--duel > *`) also matched the full-screen confetti `<canvas>`, overriding its `position: fixed` to `relative` — so the canvas dropped into normal flow and added ~180px of empty space between the duel and the score card. The rule now excludes `.confetti-canvas`, so the score card sits directly below the year cards again.

## [4.1.0-rc2] - 2026-06-13

### Fixed
- **Spotlight Stage reveal: no more bright album-art band below the year cards.** The album-art backdrop was capped in height but scaled and blurred, so its tail poked out below the scrim as a hard, brightly-coloured band under the duel cards (yellow for a yellow cover, etc.). The backdrop now fades to transparent via a mask before its box ends and is toned down (lower opacity), so the glow dissolves cleanly into the dark stage as intended.
- **Hide the big Beatify wordmark during active play.** The 72px header wordmark is redundant chrome on the guessing round and the reveal — it just ate vertical space above the game cards. It's now hidden on `game-view` and `reveal-view` (via a `body.is-ingame` toggle in `showView`, mirroring the existing `is-learning-screen` pattern); branding stays on the join / lobby / end screens.

## [4.1.0-rc1] - 2026-06-13

### Headline
- **"Spotlight Stage" player reveal redesign.** The every-round reveal screen on the player's phone is reskinned end to end: the song's album art, blurred, sits behind the top of the screen as a stage (with a synthetic-gradient fallback when the art URL is missing or expired), content floats on frosted-glass panels, and the year duel is now two facing tickets — your guess in pink, the truth in glowing cyan — bridged by a colour-coded delta pill. Points read in neon green per the design system, and the Title & Artist voting state inherits the same glass treatment. Built in `player.html` + a `#reveal-view`-scoped skin in `styles.css` so the shared `.card-section`/`.chip`/`.leaderboard-list` classes on other surfaces stay untouched; `player-reveal.js` feeds the real album art into the backdrop. Direction approved via `/design-shotgun`.

### Fixed
- **Asset cache-buster no longer depends on a hand-edited version (#1266).** Static assets were busted by a version string hardcoded in `admin/analytics/dashboard/player` HTML and `sw.js`, so a reused or forgotten bump left the marker identical and browsers / the service worker kept serving stale CSS/JS/i18n (the #824 class). The `?v=` params, the SW `CACHE_VERSION`, and the i18n-JSON fetch now derive from a fingerprint of the `www/css|js|i18n` files, so any asset change invalidates caches automatically. The displayed version stays the clean semantic version; the manifest remains the single source of truth.
- Regenerated a stale `admin.min.js` left by #1263 — the Amazon Music admin UI changes were in `admin.js` but missing from the served minified bundle.

## [4.0.0] - 2026-06-08

Stable promotion of the v4.0.0-rc1–rc3 line. See [release-notes-v4.0.0.md](release-notes-v4.0.0.md) for the user-facing summary.

### Headline
- **"Title & Artist" guessing mode (#1180, #1229, @jgossen01).** A whole new, standalone way to play: type the song title (+10) and artist (+5) as free text instead of guessing the year, with per-field fuzzy/near-miss scoring and length-scaled typo tolerance. Idea originally raised by @Hendrik0123.
- **Crowd Court reveal (#1180, #1243).** Close calls become a live 30-second community vote — glowing countdown ring, 👍/👎 tally, persistent voted state, host Accept/Reject override, and full TV standings with verdict chips.
- **Mode-specific end-of-game awards (#1180).** Title & Artist games hand out 💯 Perfect Pair, 🧠 Name Dropper, 🎤 Artist Whisperer, and 🤏 So Close — across all 5 locales.

### Added
- Wizard Step 4 redesign — pick the game mode up front with two mode cards; dependent options react live (#1180).
- Title & Artist runs alongside Movie Quiz and Intro Mode; their points stack (#1180).
- Player onboarding tour gains a "Name that tune" card; tour card count derived from the DOM (#1180).

### Fixed
- **Stale album art on the dashboard and in-game view (#1260, @Dtrieb).** `entity_picture` lags `media_content_id`/`media_title` on Spotify and Music Assistant; `wait_for_metadata_update` now uses a two-phase wait with a transient-flicker guard, with full unit coverage.
- Title & Artist vote countdown is now server-authoritative; flat-wrong guesses no longer trigger a vote; mode/difficulty/bonus preferences are preserved through the wizard (#1180).
- Admin button styles aligned to design-system tokens (#1254).
- CI pins ruff to a fixed version so a formatter update can't turn `main` red on its own.

### Data
- Release-year corrections for EMF, Jürgen Drews, Modern Talking, two *Anastasia* songs, and Höhner (#1237–#1241, #1255).
- Wrong YouTube Music URI repaired in motown-soul-classics (#1264).

## [4.0.0-rc3] - 2026-06-08

### Fixed
- **Dashboard and in-game view showed the previous song's album art.** `entity_picture` lags `media_content_id`/`media_title` on Spotify and Music Assistant, so the cover was read at the moment the track matched and the prior song's art was broadcast. `wait_for_metadata_update` now uses a two-phase wait — confirm the song started, then wait briefly for `entity_picture` to also change — with a guard that ignores a transient `None`/placeholder flicker during the transition. Added full unit coverage for the method (#1260).

## [4.0.0-rc2] - 2026-06-07

### Added
- **Title & Artist mode gets its own end-of-game awards.** Four superlatives that only the song-naming mode can earn: **💯 Perfect Pair** (most rounds with both title *and* artist right), **🧠 Name Dropper** (most exact title hits), **🎤 Artist Whisperer** (most artists named — finally rewards the player who's great at artists, since artist correctness doesn't drive the streak), and **🤏 So Close** (most debated near-misses). They take the slots the year-mode awards (Speed Demon, Risk Taker, Close Calls) structurally can't earn in this mode, so the awards screen finally fits the game being played. Across all 5 locales (#1180).

### Fixed
- **CI now pins ruff to a fixed version.** The lint workflow installed ruff unpinned, so a newer release reformatted previously-clean files and left `main` red on `ruff format --check`. Pinned `ruff==0.15.7` so local and CI agree (#1257).

## [4.0.0-rc1] - 2026-06-07

### Added
- **"Title & Artist" guessing mode — a whole new way to play.** A new game mode where players type the song title and artist as free text instead of guessing the year. Per-field exact / fuzzy / near-miss scoring with Levenshtein matching, 👍/👎 peer voting on near-misses, a host Accept/Reject override, a 30s reveal countdown, and full TV standings — across all 5 locales (#1180, #1229).
- **Wizard Step 4 redesign — pick the game mode up front.** The host wizard's "How do you want to play?" step now leads with two **mode cards** (📅 Year mode · ✍️ Title & Artist) instead of burying Title & Artist at the bottom of the bonus toggles. Dependent options react live: the year-distance **difficulty** picker shows only in Year mode and is replaced by a fixed "Title 10 · Artist 5 · Partial 5/3" scoring summary in Title & Artist mode, and the incompatible bonuses (Artist Challenge, Closest Wins) are hidden. The standalone admin settings panel gets the same behaviour, and the wizard's "Ready to play" summary now names the chosen mode (#1180).
- **Title & Artist now runs alongside Movie Quiz and Intro Mode.** These two bonuses are compatible with the mode — a soundtrack round can still ask for the movie, an intro round can still play a shortened clip — and their points stack with the title/artist score. Only the year-distance modes (Artist Challenge, Closest Wins) remain mutually exclusive with it (supersedes the earlier "all year-round bonuses hide" behaviour) (#1180).
- **Title & Artist: your reveal now has a verdict moment.** The player reveal leads with how you did — **"Nailed it!"** (both right, green glow), **"Got one!"** (half), or **"Not this time"** — instead of just two status pills. While the room is still voting on your close call it reads **"Awaiting the room's verdict…"** rather than prematurely calling it a miss (#1180).
- **Title & Artist: the whole room can watch the vote on the TV.** While a close call is being decided, the spectator screen now shows the live community vote — each near-miss guess with its running 👍/👎 tally and a countdown — instead of a static "Voting…" line. The TV is read-only (everyone votes on their phones); when the window closes it shows the verdict chips (#1180).
- **Title & Artist close calls now show their verdict.** When the near-miss vote closes, the reveal shows each close call as **accepted ✓ +points** or **rejected ✗** with its final 👍/👎 tally — on the player screen as outcome cards and on the TV as verdict chips the whole room can read. Previously accepted near-misses just vanished and the score ticked up silently (#1180).
- **Player onboarding tour: "Name that tune" card.** A fifth card in the first-join tour introduces Title & Artist mode — shows a mock title/artist input with "Bohemian Rhapsody / Queen" as the example and explains the community vote mechanic. The tour's card count is now derived from the DOM so future cards need no JS constant change (#1180).

### Fixed
- **Title & Artist mode chosen in the wizard wasn't applied at game start.** The wizard saved the mode to local storage, but the admin read its game settings only once at page load and refreshed game *status* (not *settings*) when the wizard closed — so start-game sent `title_artist_mode: false` and the round ran in normal (year) mode. The admin now re-reads its settings on wizard completion, so every wizard choice (mode, difficulty, bonuses, language, playlists) takes effect (#1180).
- **Enabling Title & Artist no longer wipes saved Artist-Challenge / Closest-Wins preferences.** The wizard's mode toggle was zeroing those flags in storage, so a host who had them on lost them after a Title & Artist round. The flags now stay the host's source of truth and are suppressed only when building the start-game payload, matching the admin-panel contract (#1180).
- **Title & Artist rounds no longer show year-only chrome.** The player view dropped the leftover "Normal" difficulty badge and the "No bonus this round — nail the year" filler, neither of which makes sense when there's no year to guess (#1180).
- **Title & Artist input boxes are properly styled.** The two free-text fields shipped with no CSS and rendered as ragged browser-default inputs; they now sit in a themed card (label above a full-width input, points pill, focus glow) consistent with the movie/artist bonus cards (#1180).
- **Title & Artist: the vote countdown is now server-authoritative.** The reveal ring counted down by comparing the player's device clock to the server's start time, so a skewed phone clock or a late join could show the wrong number. The server now publishes the exact seconds remaining and the client ticks from that, re-syncing on every update (#1180).
- **Title & Artist: a flat-wrong guess no longer triggers a community vote.** Only genuinely-close guesses (sharing a real word, or within half the truth's length in edits) are near-misses; everything else is marked **Wrong** (red), scores 0, and never reaches the vote (#1180).

### Changed
- **Title & Artist: typo tolerance scales with title length.** The fuzzy auto-accept budget grows with the title but stays proportional (never more than ~1 edit per 3 characters): a 5-char title forgives 1 typo, 6-8 chars 2, 9-11 chars 3, 12-19 chars 4, 20+ chars 5. So "Smels Like Ten Sprit" auto-counts for "Smells Like Teen Spirit", while a short title like "Queen" still needs near-exact spelling. Titles under 5 chars require an exact match (#1180).
- **Title & Artist reveal redesigned — "Crowd Court".** On the player screen the near-miss community vote is now the hero of the reveal: the correct answer and your own result collapse into a compact header, and the vote gets large cards with a glowing countdown ring, live 👍/👎 tally bars, and full-width vote buttons. The voting cards previously shipped with no styling at all (#1180).
- **Your near-miss vote now sticks.** After you vote, your choice stays lit with a ✓ and the other option dims, with a "tap to change" hint. The choice now survives the live state re-renders that previously wiped it. Re-voting is still allowed — last vote wins (#1180).
- **Near-miss vote window extended from 15s to 30s.** More time for the room to weigh in on close calls before the round scores (#1180).

## [3.5.0] - 2026-06-06

### Added
- **Reveal: per-player dot-axis.** After each round, the round-stats (ⓘ) sheet shows every player as a dot on a year timeline — who guessed what and the points they earned, with your own dot ringed and the top three medalled (#1178, PR #1184 / #1230).
- **Auto-advance countdown on every screen.** The seconds to the next round now show on the host's Next button, the TV/dashboard view, and the player's phone (#1048, #1185, PR #1231). TV countdown requested by @Dtrieb.
- **Localized TTS voice announcements.** Announcements follow the selected game language (German, Spanish, French, Dutch), forwarded to the engine only when it advertises support, with years/scores spoken as words via `num2words`. English output unchanged (#1225).
- **iconic-movie-songs — new playlist (72 tracks)** with a dedicated movie-quiz mode (#1215, PR #1217).
- **world-cup-anthems — new playlist (26 tracks).** Official FIFA World Cup songs 1962–2026 (#1190, PR #1191).
- **disney-classics grown +69 tracks** (requested by @maxlin1) and **disco-funk-classics +22** (#1165, #1171).
- **README "Play On A TV" section** documenting the dashboard TV display + Lovelace iframe card (#1181, PR #1182).

### Fixed
- **Party lights now fire on game start** for non-Hue / wizard-configured setups (e.g. Govee) — the config is read fresh and sent on start. Light Mode chips (Static / Dynamic / WLED) are selectable again, unreachable lights are hidden from the picker, and the setup copy no longer implies Philips Hue only (reworded in all 5 languages) (#1228).
- **#1122 — screen sleep disconnected players and the admin.** The wake lock is acquired inside the start-game gesture. Reported by @maxlin1 (PR #1207).
- **#1208 — passive iOS dashboard / TV displays fell asleep.** A muted, inline autoplay keep-awake video satisfies iOS's gesture requirement (PR #1216).
- **#1211 — timer and TTS announcements were out of sync.** `tts_pre_round_delay` offsets the round timer so the countdown starts when the music does. Reported by @nixbuongiorno (PR #1212).
- **`<html lang>` now syncs with the active locale**, so Android Chrome stops auto-translating the UI (#1177, PR #1179).
- **No stray next-song after force-ending a game.** `end_game()` cancels the REVEAL auto-advance task synchronously, closing a race on the API / force-reset path (#1012, PR #1233).
- **Catalog data:** broken or wrong provider URIs repaired and release years corrected across world-cup-anthems, disney-classics, anime-openings, 80er-hits, 90er-hits, pure-pop-punk, 2000s-pop-anthems, one-hit-wonders, hitster-100-en-espanol, ballermann-party-hits, harder-styles, trance-classics and edm-anthems.

### Chore
- **Removed dead round-analytics code** (retired renderers + hidden placeholder DOM) after the per-player dot-axis moved to the round-stats sheet (PR #1232).

## [3.4.4] - 2026-05-28

### Added
- **essential-alternative — new community playlist (100 tracks).** 90s/2000s alternative rock (1991–2011), plays on all five providers. Built via the in-app "request a playlist" funnel. Closes #1134 (PR #1145).
- **anime-openings grown 101 → 140 tracks.** 39 new opening/ending themes spanning two decades. Closes #1149 (PR #1156).

### Fixed
- **#1153 — Android Companion still showing "unauthorized" after v3.4.3.** One last login path missed in the v3.4.3 bypass rewrite; v3.4.4 routes it through the same path. Thanks to **@nelbs** for the screenshot the same day v3.4.3 landed (PR #1154).
- **#1159 — Y.M.C.A. by Village People in `greatest-hits-of-all-time`.** Apple Music ID pointed at a "YMCA (Live)" recording that has since 404'd; replaced with the 1978 studio original (`1872720856`), verified in 6 storefront regions (PR #1161).
- **#1162 — "Prelude and Rooftop" by Bernard Herrmann in `movies-100-greatest-themes`.** Apple Music IDs `600474544` + `599988249` returned 404 across all 7 regions; replaced with `1444008064` from the official *Vertigo (Original Motion Picture Soundtrack)* album (PR #1163). Caught by the weekly automated playlist-health-check.
- **#1135 — Axwell /\\ Ingrosso "Sun Is Shining" tagged 2017, should be 2015.** Reported in-game by Simon Herzog (PR #1146).
- **Jennifer Rush "The Power of Love" tagged 1985, should be 1984.** Single came out in West Germany December 1984; the UK 1985 release was the source of the old tag. Reported in-game by Ingo.

### Changed
- **Admin lobby: "N playlists ready · Tap to install" pill removed.** Useful info in the wrong place — playlist requests live in the setup view, not the lobby (PR #1158).

### Chore
- `ruff format` cleanup on `ws_handlers.py` to clear pre-existing main-Lint-Drift (PR #1164).

## [3.4.3-rc15] - 2026-05-25

### Fixed
- **#1131 — "Network error. Please try again." alert on admin → Start game.** `EndGameView` and `StartGameplayView` extended `BeatifyAdminView` and inherited `requires_auth = True`. HA's middleware blocked Companion-bypass requests with a 401 HTML page *before* `is_authorized_http()` could consult the UA+RFC1918 trust signature. `admin.js`'s `response.json()` parsed the HTML, threw, and the catch surfaced `alert('Network error. Please try again.')`. Confirmed by mholzi's rc14 screenshot: home-view with QR (LOBBY created) + the native alert overlay. rc15 sets `requires_auth = False` on both views and calls `is_authorized_http()` at the top of each handler — same pattern `StartGameView` / `ForceResetView` / `RematchView` already use.

### Patch test totals
- 53 / 53 Python `companion_auth` + `game_views` pass.
- No `.min.js` regeneration (Python-only change).

## [3.4.3-rc14] - 2026-05-25

### Fixed
- **Stale rc8 cache-busters caused legacy admin flash on rc11–rc13.** `admin.html`, `player.html`, `dashboard.html`, `analytics.html` all referenced minified JS / CSS with `?v=3.4.3-rc8` — never bumped alongside the manifest / sw cache version since rc8. mholzi's rc13 symptom ("tap join as host → briefly shows legacy flat admin → updates to home-view") was caused by HA Companion's WebView caching `admin.min.js?v=rc8` and serving the pre-#1138 build while the SW eventually activated rc13's cache and triggered a refresh. rc14 bumps all asset references to `?v=3.4.3-rc14` plus the `<meta name="beatify-version">` tags, invalidating every cache layer simultaneously.
- **Default `home-mode` class on `<body>` in admin.html.** Even with fresh JS the legacy `#media-players` / `#playlists` / `#game-settings` sections briefly flashed visible between page render and `BeatifyHome.enter()`. rc14 adds `home-mode` by default so CSS hides them from first paint; `BeatifyHome.enter().add('home-mode')` stays idempotent.

### Patch test totals
- 107 / 107 JS pass
- 40 / 40 Python `companion_auth` pass
- No `.min.js` regeneration (HTML / CSS only).

## [3.4.3-rc13] - 2026-05-25

### Fixed
- **#1131 — `connectAdminWebSocket()` never opened the admin WS on Android Companion.** rc12 fixed `ensureAuthenticated()` but `connectAdminWebSocket()` uses `getAccessToken()` directly with an early `return` on null. In Companion bypass mode no OAuth token exists, so the function `return`ed before `new WebSocket()` ever fired — no WS upgrade hit beatify, no `[WS-Debug] upgrade` log. Confirmed by mholzi's rc12 HA log download: 4× HTTP-bypass `[Companion-Debug] HTTP ... trusted=True` lines, zero `[WS-Debug]` lines. rc13 widens the early-return: only bail when there's no token AND `isCompanionBypassMode()` is false. In bypass mode the admin_connect message ships `ha_token: null`; server-side `_is_ha_authenticated` already treats falsy tokens as the trigger to consult `is_companion_trusted_meta(ws.beatify_request_meta)` for the UA+RFC1918 accept.

### Patch test totals
- 107 / 107 JS pass.
- `admin.min.js` regenerated via `make build` (81.4kb).

## [3.4.3-rc12] - 2026-05-25

### Fixed
- **#1131 — Android Companion "join as host" hung forever after rc10/rc11.** `ensureAuthenticated()` ran OAuth even in Companion bypass mode: `getAccessToken() → null → login() → window.location = /auth/authorize`, which Companion's WebView blocks ("Invalid redirect URI"). The returned promise never resolved and `admin.js:2562` hung before sending the WS join message. `[WS-Debug] join` never logged because the JS hung before the send — confirmed by mholzi's "no WS-Debug entries in the log" report on rc11. iPhone Companion path was unaffected because `isCompanionBypassMode()` returns false there. rc12 short-circuits `ensureAuthenticated()` to `Promise.resolve(null)` when bypass mode is active; callers send `ha_token: null` and server-side `_is_ha_authenticated` already treats falsy tokens as the trigger to consult `is_companion_trusted_meta(ws.beatify_request_meta)` for the UA+RFC1918 accept.

### Patch test totals
- 22 / 22 ha-auth tests pass — new test asserts both the null return AND that `window.location.replace` is NOT called (no OAuth navigation).
- No `.min.js` regeneration (ha-auth.js loaded directly).

## [3.4.3-rc11] - 2026-05-25

Two changes that ride together because they're both prerequisites for unblocking the Android Companion player-join flow on rc10.

### Fixed
- **#1138 — kill the legacy flat admin layout.** `showSetupView()` used to call `setupSections.forEach(removeClass('hidden'))`, leaving returning users (no `LS_WIZARD_STATE`, but `LS_SELECTED_PLAYER` set) staring at the pre-wizard flat layout — Media Players + Music Service chips + Playlists + Game Settings — instead of the polished home-view. `BeatifyWizard.shouldTrigger()` returns false for these users (wizard.js:65), and `BeatifyHome.enter()` only ran on init when there was no current game. Between those two it was very easy to land on the flat UI. rc11 strips the flat-section reveal from `showSetupView()` and routes all four call sites (loadStatus / end-game / unknown-phase / rematch-fallback) through `BeatifyHome.enter()` for the no-game UI. The flat sections stay in the DOM (referenced by event handlers in admin.js that have not been audited yet), but `body.home-mode` keeps them hidden via the existing CSS in `styles.css:9902-9911`.

### Diagnostics
- **`[WS-Debug]` logging across the WebSocket layer (#1131 follow-up).** rc10's HTTP-side OAuth-skip works (admin loads cleanly), but the player-join WebSocket on the same Companion App shows "Reconnecting to game server" forever. rc11 adds `[WS-Debug]` lines for the upgrade (`request.path`, `request.remote`, truncated UA, total connection count), every received message (`type` + `keys`), every disconnect (`ws.closed`, `ws.close_code`), and every `handle_join` (`name`, `is_admin`, `ha_token` presence, game phase, stashed meta, `add_player` result, and `_is_ha_authenticated` outcome on the is_admin path). No behaviour change — only log calls added.

### Patch test totals
- 111 / 111 Python pass (companion_auth + websocket — return values unchanged).
- 106 / 106 JS pass (the `setupSections.forEach` strip is a pure subtraction with no behaviour the existing tests exercised).
- `admin.min.js` regenerated via `make build` (81.4kb).

## [3.4.3-rc10] - 2026-05-25

Fixes the Android Companion bounce-to-launcher / "Invalid redirect URI" bug that rc8 and rc9 did not address (#1131, #1120).

### Fixed
- **Android Companion: 15s wait, then "Invalid redirect URI" (#1131, #1120).** rc8/rc9 only skipped OAuth when the externalApp/externalAppV2 bridge was *missing*. Field data on rc8/rc9 (Logan-80 on his own setup, reproduced locally on Redmi 25028RN03Y / Android 15 with Companion 2026.4.4-full / 21576) showed the bridge IS exposed on recent Companion builds — but its `postMessage` either never replies or replies with a token HA's `async_validate_access_token` rejects. ha-auth.js hit the 10-second bridge timeout, fell through to `login()` which redirected to `/auth/authorize`, and Companion's WebView blocked the redirect with "Invalid redirect URI". Symptom: admin renders for ~15s (bridge wait), then bounces to the IndieAuth error page. rc10: `isCompanionBypassMode()` now returns true unconditionally when the UA matches Android + HA Companion. The bridge is no longer probed for the auth-skip decision. Subsequent API calls reach beatify without a Bearer token; the server-side `companion_auth.py` UA+RFC1918 bypass introduced in rc8 (already merged, no server change needed for rc10) accepts them. Trade-off: Companion builds where the bridge *would* have worked no longer obtain a real Bearer token. Beatify's admin surface does not consume HA per-user identity, so dropping the per-user token has no functional consequence here.

### Patch test totals
- 106 / 106 JS pass (one `isCompanionBypassMode` test inverted to assert the new behaviour).
- 40 / 40 Python pass (server side untouched).
- No `.min.js` regeneration (ha-auth.js is loaded directly, no bundle).

## [3.4.3-rc9] - 2026-05-25

Diagnostic build, **not a fix**. Instruments `companion_auth.py` with INFO-level `[Companion-Debug]` logging at every HTTP and WebSocket trust check so #1131 / #1120 reports can be correlated with the actual User-Agent + remote-IP that reaches the server.

Triggered by Logan-80's 2026-05-25 report that rc8 still fails on his Android Companion. The server-side bypass *should* match Android-Companion UA + RFC1918 remote, but we have no data on what `request.headers["User-Agent"]` actually contains in his build, nor what `request.remote` resolves to — and HA Companion's Production WebView disables `chrome://inspect`, so client-side console logs cannot be retrieved. rc9 makes both visible from HA's standard log surface.

### Diagnostics
- **`is_companion_trusted_request` (HTTP path)** — logs `request.path`, truncated UA (200 chars), `request.remote`, `ua_match`, `ip_match`, `trusted` on every call.
- **`is_companion_trusted_meta` (WS path)** — same fields at WebSocket handshake time.
- **`is_authorized_http`** — logs Bearer-token presence + validity. Distinguishes "no token" / "bearer present but rejected" / "bearer valid" so we know whether requests hit the bypass because OAuth is dead (expected) or because token rotation broke mid-session.

### How to read the logs
Settings → System → Logs → search `[Companion-Debug]`:
- `ua_match=False` → Android Companion UA regex needs widening (see `_ANDROID_RE` / `_HA_APP_RE` in `companion_auth.py`).
- `ip_match=False` → request crosses a reverse proxy; `X-Forwarded-For` handling is missing.
- `trusted=True` but client still bounces → server bypass works, client-side `ha-auth.js` is failing OAuth before reaching the bypassed endpoints.

Each is fixable in rc10 with the data rc9 produces.

### Patch test totals
- 40 / 40 `tests/unit/test_companion_auth.py` pass (return values unchanged — only log calls added).
- No `.min.js` regeneration (Python-only change).

## [3.4.3-rc7] - 2026-05-24

Extends the rc4 iOS Wake-Lock fix (#1122) to the admin and dashboard surfaces. rc4 deliberately scoped the layered fallback to the player surface only (95% of the field-test coverage at the time) and noted "Dashboard and admin still rely on Layer 1; they get the same layered treatment in a follow-up." rc7 is that follow-up. Static code analysis (no iOS device required) confirmed the gap was real: both `admin.js` and `dashboard.js` short-circuit on `if (!('wakeLock' in navigator)) return;` — silent no-op on iOS Companion's WKWebView where `navigator.wakeLock` is undefined.

### Fixed
- **iOS HA Companion — admin and dashboard screens still sleep despite rc4 (#1122).** rc4 added the [NoSleep.js](https://github.com/richtr/NoSleep.js) Layer 2 fallback only to `player-utils.js` + `player.html`. Admin (tablet) and dashboard (always-on TV / monitor) kept the original Layer-1-only wake-lock implementation, which silently no-ops inside HA Companion's WKWebView. If @maxlin1's reported "screen still goes into sleep mode on iOS devices" was the admin or dashboard surface — statistically likely since the player surface was already fixed — rc4 didn't address it. rc7 mirrors the player surface's layered pattern: `navigator.wakeLock.request('screen')` first, NoSleep silent-video fallback when Layer 1 is missing or rejected. Both `admin.html` and `dashboard.html` now load `/beatify/static/js/vendor/no-sleep.min.js` before their main bundle so `window.NoSleep` is in scope.

### Patch test totals
- 101 JS pass (no test changes — wake-lock isn't exercised in unit tests; layered fallback parallels what player-utils.js already does).
- 540 Python pass (unchanged — server-side untouched).
- `admin.min.js` + `dashboard.min.js` regenerated; `grep -c "NoSleep"` confirms 8 / 5 occurrences in the bundles.

## [3.4.3-rc6] - 2026-05-24

Diagnostic + UX iteration after @nelbs reported on rc5 that the admin renders for ~20 s and then bounces (#1120). rc5's auth bridge demonstrably works — the admin rendered, which means the token was retrieved successfully — but the WebSocket `admin_connect` is rejected by HA's `async_validate_access_token`, the recovery cycle exhausts at `MAX_ADMIN_WS_AUTH_RECOVERIES = 2`, and `BeatifyAuth.login()` then navigates back to the launcher. rc6 doesn't blindly guess the root cause; it instruments every layer so rc7 has data.

### Diagnostics
- **Server (`ws_handlers.py:_is_ha_authenticated`)** — warning log on every rejected token with length, prefix (first 12 chars, deterministic JWT header — not secret), and exception class. Distinguishes "no token" / "token decode failed" / "no matching refresh_token" (the suspected case — token is well-formed but HA's auth manager doesn't recognise it).
- **Client (`admin.js:connectAdminWebSocket`)** — log on every `admin_connect` send with token length + prefix + current recovery attempt counter. If `force: true` is honoured by Companion, the prefix should change between successive recovery cycles; if it doesn't, the Companion is silently ignoring the force flag (the H1 hypothesis from the rc5 post-mortem).
- **Client (`ha-auth.js:_setSessionCookieFromCompanion`)** — log on every fresh bridge response with length, prefix, and `expires_in`. Cross-referenced with the WS log shows whether the bridge actually rotates the token.

### UX
- **Visible toast on `MAX_ADMIN_WS_AUTH_RECOVERIES` exhaustion**, before the silent `logout()` + `login()` navigation. Users see "Home Assistant rejected the access token. Re-authenticating…" instead of staring at a frozen admin page that suddenly reloads. Translations follow in rc7 once the underlying token-rejection bug is fixed.

### Patch test totals
- 101 JS pass (no test changes — the new console.log lines flow through existing fixtures).
- 71 Python WS-handler tests pass (added log statements don't alter return values).

## [3.4.3-rc5] - 2026-05-24

Fifth iteration of the v3.4.3 Android Companion fix series (rc1–rc4 all called the wrong native surface and were silently rejected by Companion 2026.4.4 on @Dtrieb's Pixel 7 Pro). rc5 calls the bridges the HA docs actually specify.

### Fixed
- **HA Companion App on Android — admin bounces back to launcher after rc3 (#1114, #1120, @Dtrieb @nelbs).** Three things were wrong at once: (a) rc3 routed auth through `window.externalApp.externalBus({command:"get_external_auth"})`, but `externalBus` is for HA-frontend ↔ native commands like NFC/Matter/navigation — it has no `get_external_auth` command, so native silently dropped the message and JS timed out after 10 s; (b) the legacy fallback used a randomised callback name (`__beatifyAuthCb_<rand>`), but the security fix [GHSA-7jp2-p2fw-mgvf](https://github.com/home-assistant/core/security/advisories/GHSA-7jp2-p2fw-mgvf) (shipped in Companion 2026.4.4) whitelisted the callback to the fixed string `"externalAuthSetToken"` and silently rejects all others; (c) the modern `externalAppV2` bridge (introduced 2026.4.2 alongside the security fix, the recommended path) wasn't checked at all.
- **Fix: ha-auth.js now calls the documented surfaces.** Primary path is `window.externalAppV2.postMessage({type:"getExternalAuth", payload:{callback:"externalAuthSetToken", force:true}})`; fallback for older Companion is `window.externalApp.getExternalAuth(...)` with the same fixed callback name. Both bridges respond by invoking the fixed global `window.externalAuthSetToken(success, payload)`, which rc5 installs as a multiplexed FIFO receiver. The misnamed `externalBus` path is removed entirely. Logs which bridge fired once per session at `[BeatifyAuth] Companion bridge: …` so future Companion-version regressions are diagnosable without DevTools round-trips.

### Patch test totals
- 101 JS pass (96 + 5 new Companion-bridge tests: V2 happy path, V1 happy path, V2→V1 fallback, UA-miss-but-bridge-present detection, no-bridge regression guard)
- 0 Python touched

## [3.4.2] - 2026-05-22

Hot-fix for an Android Companion App regression introduced by the v3.4.0-rc17 launcher rework. iOS Companion was unblocked at the cost of breaking Android Companion. Three reporters in two days confirmed it; v3.4.2 unblocks Android without touching the rest of v3.4.

### Fixed
- **HA Companion App on Android — launcher tap did nothing (#1114).** v3.4.0-rc17 replaced the script-driven `window.open()` with an `<a target="_blank" rel="noopener">` link so iOS WKWebView users could escape the Companion's OAuth interception. On iOS that routes the URL out to Safari and works cleanly; on Android the Companion WebView silently swallowed `target="_blank"` — the click handler fired (toast "Beatify in neuem Tab geöffnet!" appeared), but no tab was ever spawned. Fix: the launcher now detects the Companion Android UA on click and navigates the top frame directly (`window.top.location.href`) instead of relying on the new-tab route. Beatify loads inline in the same Companion view — trade-off: no separate tab, but it actually opens. iOS Companion, desktop iframe, and standalone-browser paths are unchanged.

### Patch test totals
- 538 Python pass (no Python changes since v3.4.1)
- 96 JS pass (no test changes; launcher fix exercised manually across iOS Companion, Android Companion, Brave, Chrome desktop)

## [3.4.1] - 2026-05-22

Re-cut of the v3.4.0 line after the original stable was pulled to fix two regressions found within hours of release. Contains everything in v3.4.0 plus the rc16–rc18 fix series.

### Fixed (since v3.4.0)
- **HA Companion App on iOS — "Invalid redirect URI" on Beatify open (#1096).** Companion App intercepts `/auth/authorize` navigations inside its WKWebView and runs its native auto-login flow with hardcoded values that don't match Beatify's client_id. Fix: launcher now opens Beatify via `<a target="_blank" rel="noopener">` so the URL opens outside the Companion webview (external Safari, Safari View Controller, or Custom Tabs depending on platform). OAuth flow then runs in a clean browser context with no Companion-side interception.
- **REST error responses now expose `data.code` (#1097).** `_json_error` was writing `{error: <code>, message: <text>}` but the frontend reads `data.code` (matching the WebSocket error shape). Mismatch silently killed both the `GAME_IN_LOBBY` seamless-start auto-recovery and the `errors.<CODE>` i18n lookup — non-English locales got the raw English `message` for every REST-side error. Fix emits both `code` and `error` (backwards-compat); added `errors.GAME_IN_LOBBY` translation to en/de/es/fr/nl.

### Patch test totals
- 538 Python pass (+5 for `_json_error` body shape, callback view tests adjusted for the rc18 architecture restore)
- 96 JS pass (+1 net after the rc16-bounce tests retired)

## [3.4.0-rc18] - 2026-05-22

### Fixed
- **Safari auth loop on rc17 — restored the rc15 OAuth architecture (#1096 follow-up).** rc17's `target="_blank"` launcher correctly opens Beatify outside the HA Companion App webview, but rc16's leftover JS-bounce hop (`/beatify/admin?code=...` → ha-auth.js navigates to `/beatify/auth/callback`) tripped Safari 18 in a different way and brought back the pre-rc15 auth loop in external Safari. The bounce was a workaround for HA Companion's interception of `/auth/authorize`; the rc17 launcher already eliminates that by opening externally, so the bounce was both unnecessary and disruptive.
- **Fix: ha-auth.js back to rc15's clean OAuth flow.** `redirect_uri` points directly at `/beatify/auth/callback`, the server-side callback runs the exchange, sets cookies, and 302s to `/beatify/admin?auth_state=…`. No JS-driven mid-flow navigation. The rc16/17 callback-view `redirect_uri` query-param handling reverted along with it. The rc17 launcher (`<a target="_blank">`) is preserved — that's the actual fix for HA Companion App, and it works without any OAuth-side adjustment.

### Net architecture (rc18)
- Launcher: `<a target="_blank">` opens Beatify in external Safari / Safari View Controller / Custom Tabs, outside any HA Companion webview.
- OAuth: `redirect_uri = /beatify/auth/callback` (server-side endpoint); HA login → callback view exchanges over loopback → sets cookies → 302 to admin. No frontend POSTs to auth endpoints (Safari 18 fix preserved). No extra JS bounce (Safari 18 second-order fix preserved).

## [3.4.0-rc17] - 2026-05-22

### Fixed
- **HA Companion App on iOS — "Invalid redirect URI" still appears on rc16 (#1096 follow-up).** rc16's fix (revert `redirect_uri` to the page URL) wasn't enough — the Companion App on iOS intercepts `/auth/authorize` navigations inside its own WKWebView and runs its native auto-login flow with hardcoded values that don't match Beatify's client_id. The fix has to happen one layer earlier: don't let the OAuth flow run inside the Companion App's webview at all.
- **Fix: launcher now uses `<a target="_blank" rel="noopener">` instead of a script-driven `window.open`.** From any webview (HA Companion on iOS / Android), `target="_blank"` opens the URL outside the webview — external Safari, Safari View Controller, or in-app Custom Tabs depending on platform and user settings. Each has its own cookie jar and runs the OAuth flow cleanly with no Companion-side interception. On desktop browsers iframed in the HA panel, the same `target="_blank"` opens a new top-level tab outside the iframe — same effect as the old `window.open` path. Trade-off: we lose the "click again to focus the existing tab" affordance the old launcher had, but the auth fix is the priority.

## [3.4.0-rc16] - 2026-05-22

Walks back v3.4.0 stable to fix two regressions reported within hours of the v3.4.0 release. The v3.4.0 GitHub release has been removed; rc16 ships as the new pre-release while these fixes bake before re-cutting stable.

### Fixed
- **HA Companion App on iOS — "Invalid redirect URI" on Beatify open (#1096, @ludgerbeckmann).** Since v3.4.0, opening Beatify via the HA Companion App on iOS surfaced HA's IndieAuth error page immediately, on both LAN and Nabu Casa. rc15 had changed the OAuth `redirect_uri` from the page URL to the new server-side callback path (`/beatify/auth/callback`), and the Companion App rejects redirect_uris pointing at paths it doesn't recognize as registered panel URLs. rc16 reverts the `redirect_uri` to the page URL (the value the Companion App accepted from rc1 through rc14) and threads the actual server-side exchange via a JS-level top-level navigation step: the page receives `?code=&state=`, ha-auth.js immediately navigates to `/beatify/auth/callback?code=…&state=…&redirect_uri=<page>`, and the callback view uses the threaded `redirect_uri` for the loopback `/auth/token` exchange (RFC 6749 §4.1.3 requires byte-identical redirect_uri values across `/auth/authorize` and `/auth/token`). The Safari 18 fix is preserved end-to-end — the browser still never POSTs to an auth endpoint.
- **REST error responses now expose `data.code` instead of just `data.error` (#1097, @ludgerbeckmann).** Two regressions collapsed into one root cause: `_json_error` in `server/base.py` wrote `{error: <code>, message: <text>}`, but the frontend admin.js reads `data.code` (matching the WebSocket error shape). The mismatch made (a) the `GAME_IN_LOBBY` auto-recovery silently dead — users saw a modal with the raw English message instead of seamless gameplay start — and (b) the `errors.<CODE>` i18n lookup never fire, so German, Spanish, French, and Dutch users got the raw English `message` for every REST-side error. rc16 emits both `code` and `error` (full backwards-compat) so existing code paths light up. New `errors.GAME_IN_LOBBY` translations added to all five locales.

### Tests
- 539 Python pass (+5 new for `_json_error` body shape, +2 for the `redirect_uri` query-param forwarding in `BeatifyAuthCallbackView`).
- 98 JS pass (+2 for the new `?code=` → callback-view bounce path and the rc16 `redirect_uri` shape).

## [3.4.0] - 2026-05-21

Stable promotion of the v3.4.0-rc15 line with one additional fix (#1080 reset-state-persistence, PR #1089). See [release-notes-v3.4.0.md](release-notes-v3.4.0.md) for the user-facing summary.

### Headline
- **Security Gate (#998, PR #1007).** `/beatify/admin` and every WebSocket command behind it now require an authenticated Home Assistant session. Anonymous external access is no longer possible.
- **LLM-Assisted Playlist Generator (#1052, #1057, #1060).** Describe a vibe, get a 40-track candidate list with provider URIs + release years, validated and sanitized. Save locally or submit upstream.
- **REVEAL Auto-Advance countdown (#1048).** v3.3.7's Auto-Advance now shows the countdown on the sticky "Next round" button.

### Added
- TTS-Entity-Dropdown im Setup-Wizard (#1073, PR #1079, @ludgerbeckmann)
- "Ausgewählte Playlists"-Sheet mit Bulk-Remove (#1074, PR #1083, @ludgerbeckmann)

### Fixed
- Reset-State-Persistence — wizard state now clears on Start New Game (#1080, PR #1089, @BK0101xx)
- Year-truncation on narrow phones (#1072, PR #1077, @laberning)
- Tighter game-view so artist tiles land above the fold on mobile (#1076, PR #1084, @laberning)
- Self-healing service worker — upgrades no longer require manual cache clearing (PR #1086)
- Safari 18 OAuth flow — entire token exchange now server-side, cookies for transport (rc12–rc15, PRs #1091–#1094)
- Nabu Casa SniTun token relay — FormData transport (rc8, PR #1078)
- Zombie token detection (rc8/rc9, commit 36f84e93)
- Merge-conflict-markers in admin assets (rc7, PR #1071)
- Playlist Generator modal copy tightened (PR #1065)
- Playlist Hub FAB icon visibility (#1054, PR #1058)

### Data
- Danube Incident release year 1968 → 1969 (PR #1063)
- Alcazar "Crying At the Discoteque" year 2012 → 2000 (PR #1070)

## [3.4.0-rc15] - 2026-05-21

### Fixed
- **Safari 18 login loop — OAuth flow rewritten server-side (#998 follow-up to rc11–rc14).** Four RCs of frontend transport workarounds (rc11 self-heal, rc12 urlencoded fetch, rc13 XHR, rc14 server-side proxy still POSTed from the browser) all failed because Safari 18 silently refuses certain same-origin POSTs from the OAuth-callback page state — fetch (FormData and urlencoded), XHR, /auth/token and /beatify/auth/exchange were all rejected with `TypeError: Load failed` or `access control checks` errors. Confirmed even in a fresh Safari window outside the HA panel iframe. Chrome and other engines unaffected.
- **Fix: the frontend no longer POSTs to any auth endpoint.** Two new server-side views handle the entire OAuth lifecycle:
  - `BeatifyAuthCallbackView` at `/beatify/auth/callback` is the new `redirect_uri`. The browser arrives here via `/auth/authorize`'s 302; the view exchanges the code with HA's `/auth/token` over loopback HTTP, sets two cookies (`beatify_access` JS-readable JSON with `{access_token, expires_at}`; `beatify_refresh` HttpOnly with the refresh_token, scoped Path=/beatify, SameSite=Lax, Secure when the page was loaded over HTTPS — Nabu Casa included), and 302s back to `/beatify/admin?auth_state=…` for the frontend to CSRF-validate.
  - `BeatifyAuthRefreshView` at `/beatify/auth/refresh` is a GET endpoint that reads the HttpOnly refresh cookie, performs the refresh-token grant over loopback, reissues the access cookie, and returns JSON for ha-auth.js to use immediately. The HttpOnly refresh cookie is never exposed to JS, even on the refresh path.
- **`ha-auth.js` rewritten for cookies.** All transport-fallback code from rc12/rc13 (FormData → urlencoded → XHR) is gone. One transport: read the access cookie at init; on miss, fetch GET the refresh endpoint. `login()` redirect_uri now points at the callback view. Legacy localStorage keys from rc11–rc14 are wiped on init for users upgrading mid-stream.
- **Tests: 532 Python + 96 JS pass.** 7 new tests for `BeatifyAuthCallbackView` (HTTP/HTTPS loopback URL, success path with cookie shape assertions including HttpOnly + Path=/beatify + Secure derived from `X-Forwarded-Proto`, missing-code redirect, HA-rejection redirect, loopback connection-failure redirect). 5 new tests for `BeatifyAuthRefreshView` (success returns JSON + reissues access cookie without touching the long-lived refresh cookie, HA-rejection wipes both cookies, missing-cookie 401, body shape). 11 JS tests covering the cookie reader, state-mismatch CSRF wipe, legacy-localStorage migration, refresh coalescing, and the rc15 `redirect_uri` shape.

After rc15, Safari 18 admin loads with one HTTP redirect (HA login → callback view → admin). No frontend POSTs to auth endpoints at any point; the entire transport class Safari was rejecting is no longer used.

## [3.4.0-rc14] - 2026-05-21

### Fixed
- **Safari 18 login loop — server-side OAuth exchange proxy (#998 follow-up to rc11–rc13).** Three previous attempts (rc11 self-healing SW, rc12 urlencoded fetch fallback, rc13 XHR fallback) all failed because the issue wasn't the browser transport — it was the response from HA's `/auth/token` as relayed through Nabu Casa SniTun. Safari 18 rejected the response itself with `XMLHttpRequest cannot load … due to access control checks`, even though the request is same-origin and HA's TokenView declares `cors_allowed = True`. Both fetch (FormData and urlencoded) and XHR were dead on Safari 18 + Nabu Casa.
- **Fix: route the OAuth code/refresh exchange through a Beatify-owned path.** New `BeatifyAuthExchangeView` at `/beatify/auth/exchange` forwards the body to HA's local `/auth/token` over loopback HTTP (or HTTPS if HA is configured with a cert). The exchange never crosses SniTun, so the response Safari sees comes from a path it has no reason to special-case — same-origin, plain JSON, explicit `Cache-Control: no-store`. `ha-auth.js` now uses a single transport (URLSearchParams body via fetch); the FormData/XHR fallback chain is gone.
- **Tests: 88 JS + 5 new Python tests cover the proxy view (loopback URL selection HTTP vs HTTPS, body forwarding, HA-rejection passthrough, connection-failure 502).** 88/88 JS + 525/525 Python pass.

After rc14, the Safari 18 console is silent on auth — no more `FormData /auth/token failed` warning, no CORS error, no loop. The proxy is on for all browsers; behavior change for non-Safari users is one extra hop server-side (~5ms over loopback).

## [3.4.0-rc13] - 2026-05-21

### Fixed
- **Safari 18 login loop — `/auth/token` fallback now uses XHR (#998 follow-up to rc12).** rc12's urlencoded-via-`fetch` fallback hit a different Safari 18 failure mode on both LAN and Nabu Casa: `Fetch API cannot load … due to access control checks` — Safari incorrectly applies a CORS check to the same-origin POST, rejecting the request before it leaves the browser. Same end symptom as rc11/rc12 (HA-login → flash of Beatify → bounce), one transport layer deeper. The full failure shape on Safari 18 is: FormData via `fetch` throws `TypeError: Load failed` (Safari rejects multipart synchronously); urlencoded via `fetch` is rejected for "access control checks" (same-origin POST treated as cross-origin); both transports through `fetch` are dead.
- **Fix:** the fallback now uses `XMLHttpRequest` with an urlencoded body. XHR predates the `fetch` spec quirks Safari 18 is hitting and uses a different network path internally — same-origin POST through XHR isn't subject to the buggy CORS check. `postToken` still tries FormData via `fetch` first (preserves rc8 Nabu Casa SniTun support for Chrome and pre-Safari-18) and falls back to XHR only on `TypeError`. HTTP rejections still propagate without retry. New test case in `ha-auth.test.js` covers the XHR HTTP-error path; 89/89 JS tests pass.

After rc13, Safari 18 users will see a one-time console warning when the fallback fires:
```
[BeatifyAuth] FormData /auth/token failed (Load failed); retrying via XHR
```
That's the fix doing its job — the XHR request then succeeds and admin loads normally.

## [3.4.0-rc12] - 2026-05-21

### Fixed
- **Safari 18 login loop on macOS Sequoia / iOS 18 (#998 follow-up).** Markus reported the rc11 admin still flickered to HA-login on Safari 18 — both on LAN and via Nabu Casa, in private windows, with the SW unregistered. Chrome worked fine. Console showed `TypeError: Load failed` at `ha-auth.js:228` (the `exchangeCode` catch); the Network tab had no `/auth/token` entry — Safari rejected the FormData fetch before the request left the browser. `exchangeCode` resolved false silently, `init()` saw `!isAuthenticated`, called `login()` and bounced the user back to the HA approve screen. Same loop shape as the original `c03b4ae5` redirect_uri bug, different transport-layer failure. The rc8 FormData fix is still needed (it survives the Nabu Casa SniTun relay that drops urlencoded POSTs); Safari 18 broke the other side of that trade.
- **Fix: `postToken` now tries FormData first (keeps Nabu Casa working) and falls back to urlencoded on `TypeError` only — fetch-level failures where the request never reached HA. HTTP rejections (4xx/5xx) propagate without retry, since retrying a server-side `invalid_grant` would just produce the same response. Both transports are needed now: FormData survives SniTun, urlencoded survives Safari 18.** New `__tests__/ha-auth.test.js` covers all three paths (TypeError → retry, HTTP 4xx → no retry, happy path → no retry). 88/88 JS tests pass.

## [3.4.0-rc11] - 2026-05-21

### Fixed
- **Login loop after HACS update — users no longer need to clear browser cache (#998 follow-up).** The service worker from a previous Beatify version was sticky: it precached `/beatify/static/js/ha-auth.js` (no query string) and Safari/WebKit would serve the stale entry for the cache-busted `?v=...` URL too, leaving users in an unrecoverable login loop on any auth-code change. Two structural fixes ensure no future upgrade requires a manual "Quit Safari + Clear Storage" dance:
  1. `sw.js` — `ha-auth.js` is now in a `NEVER_CACHE` list and the fetch handler bypasses the cache for it. The browser fetches it directly from HA on every load, where `_NO_CACHE_HEADERS` keeps ETag revalidation cheap (~30 bytes of overhead). Stale `ha-auth.js` is no longer reachable from the SW path.
  2. `admin.html` and `player.html` — inline bootstrap script at the very top of `<head>` compares the page's `beatify-version` meta tag against `localStorage.beatify_sw_version`. On mismatch with an active SW, it unregisters all SWs and reloads before any other script runs. First load after upgrade self-heals; steady-state cost is one localStorage read. Users stuck on rc10 with a stale SW auto-recover on their next admin/player page load.

The rc8/rc9 auth fixes (FormData transport, zombie-token probe, ha_token in admin join) are unchanged — those addressed the symptoms; rc11 closes the upgrade-pathology that masked them.

## [3.4.0-rc10] - 2026-05-21

### Added
- **TTS-Entity-Dropdown im Setup-Wizard (#1073, ludgerbeckmann).** Statt freier Texteingabe listet die TTS-Konfiguration jetzt alle in HA registrierten `tts.*`-Entities zur Auswahl. Reduziert Tippfehler und macht die TTS-Konfiguration einsehbar (bisheriges Behavior: User musste die Entity-ID exakt eintippen, mit hoher Fehlerrate). Locales: en/de/es/fr/nl. PR #1079.
- **"Ausgewählte Playlists"-Sheet mit Bulk-Remove (#1074, ludgerbeckmann).** Die Bottom-Nav-Counter-Pill ("N Playlists gewählt") öffnet jetzt ein Sheet mit allen aktuell gewählten Playlists, jede mit Remove-Button — Markus-Schmerzpunkt: bisher musste man jede Playlist im Hub einzeln finden um sie zu entfernen. Locales en+de. PR #1083.

### Fixed
- **Year truncation auf Reveal-Screen schmaler Telefone (#1072, laberning).** Auf Android Chrome mit Default-Zoom waren bei manchen Bildschirmgrößen nur 2-3 Stellen der Jahreszahl sichtbar. CSS-Fix zwingt die Year-Anzeige auf overflow-visible mit responsivem `min-width`. PR #1077.
- **Tighter Game-View-Layout — Artist-Tiles über dem Fold (#1076, laberning).** Beim Player-Screen lagen die Artist-Selection-Buttons im unteren Bildschirmdrittel — alle Spieler mussten jede Runde scrollen um zu voten. Padding/Margin der oberen Sektionen reduziert + Artist-Grid kompakter; die Vote-Buttons sind jetzt direkt unter dem Song-Indicator sichtbar. CSS-Only. PR #1084.

## [3.4.0-rc9] - 2026-05-21

### Fixed
- **Admin "join as player" rejected with "Home Assistant login required to host" even after a fresh OAuth login (#998 follow-up).** rc8 chased the wrong cause (zombie tokens) — that's a real bug but not what users were hitting. Actual root cause: the home-mode join flow in `admin.js` sends `{type:'join', name, is_admin:true}` to the WebSocket but never includes `ha_token`. Server's `handle_join` calls `_is_ha_authenticated(data)` which checks `data.get("ha_token")`, finds nothing, returns `ERR_UNAUTHORIZED`. The host's name never appears in the player list, even with a fully valid OAuth session (verified by browser test: fresh incognito + completed login still triggered the loop). `admin_connect` was sending `ha_token` correctly all along, but its auth doesn't carry over to subsequent messages on the same socket — every authed message needs its own token. Fix mirrors the working pattern at `player-core.js:459`: `await BeatifyAuth.ensureAuthenticated()` before sending, and include the token in the join payload. The rc8 zombie-token probe stays — it's still a valid defense against server-revoked refresh tokens.

## [3.4.0-rc8] - 2026-05-21

### Fixed
- **Home Assistant login over Nabu Casa cloud failed with "TypeError: Load failed" (#998 follow-up).** When the admin or player page completed the HA OAuth redirect on a `*.ui.nabu.casa` URL, the `POST /auth/token` exchange rejected with Safari's generic transport error and bounced the user back to HA login in a loop. Root cause: the SniTun relay drops `application/x-www-form-urlencoded` POSTs to `/auth/token` on this path; the bytes never reach HA. `ha-auth.js` `postToken` now uses `FormData` (multipart) with explicit `credentials: 'same-origin'` and no manual `Content-Type` — matching the transport Home Assistant's own frontend (`home-assistant-js-websocket`) uses on the same cloud URLs. Same wire intent; HA's `/auth/token` accepts both content types. LAN/direct-HA users were never affected.
- **Admin "join as player" silently failed when HA tokens were server-revoked.** After an HA restart (or manual refresh-token revoke), the locally-stored access token still passed Beatify's `accessFresh()` check because that only inspects the local expiry timestamp. Admin would load, but every authed action — adding yourself as a player, hosting a game — silently 401'd, leaving the host's name absent from the player list while regular players (no HA auth required) joined fine. `BeatifyAuth.init({ requireAuth: true })` now probes `GET /api/` once to confirm the token is valid server-side; the existing `authedFetch` 401-refresh-login chain handles recovery automatically. Player path (`requireAuth: false`) skips the probe so it defers HA calls until the user actually claims the host role.

## [3.4.0-rc7] - 2026-05-21

### Fixed
- **Unresolved Git merge conflict markers in admin assets (#1071).** The PR #1007 (security gate #998) merge accidentally committed unresolved `<<<<<<< HEAD … >>>>>>> 984697bd` markers in `admin.html`, `admin.min.js` (3 places), and `party-lights.min.js`. Symptom on rc6: the literal marker block leaked into the admin page footer, and because `admin.min.js` started with `<<<<<<<` on line 1, the whole admin UI failed with a JS SyntaxError and only skeleton loaders rendered. The sources (`admin.js`, `party-lights.js`) were already correctly merged — only the minified outputs were broken; this release regenerates them via `make build`. Also re-includes `playlist-generator.min.js` (deleted by `make clean` because it was missing from Makefile `JS_FILES`).
- **Stale unit test for `admin_connect` (post-#998).** `test_admin_command_from_admin_ws` still sent the retired `admin_token` field; the handler now expects `ha_token`. The test is updated to mirror the pattern of the passing tests; full `test_websocket.py` suite (71 tests) green.

## [3.4.0-rc6] - 2026-05-20

### Security
- **Admin console gated behind Home Assistant login (#998).** `/beatify/admin` and every host-control endpoint (`start-game`, `start-gameplay`, `end-game`, `rematch-game`, `force-reset`, `preview-lights`, `tts-test`, `lights`, `capabilities`) used to be reachable by anyone who could reach Home Assistant; the admin page even embedded the active admin token into the HTML. Hosting now requires a logged-in HA user — the admin page is served as a static, secret-free shell that runs an OAuth flow against HA's own auth (`ha-auth.js`), every authed REST call carries the resulting bearer token, and the admin WebSocket validates an HA access token on `admin_connect`. Players joining `/beatify/play` remain unauthenticated.
- **OAuth flicker-and-bounce loop fixed.** Initial testing showed a redirect loop: after HA login the admin briefly rendered, then bounced back to the login screen. Root cause: the token-exchange POST omitted `redirect_uri`, which RFC 6749 §4.1.3 (and HA's IndieAuth impl) requires when it was sent on `/auth/authorize`. The exchange now sends the same `redirect_uri` as `login()`, the code grant succeeds, and the admin sticks.

## [3.4.0-rc5] - 2026-05-20

### Changed
- **Playlist generator validation result is now a flat error list, not a per-row ✓/✗ table (#1052).** The 16-column checkmark grid was ambitious-looking but information-poor: on a clean validation it added a wall of green ticks the user already inferred from the verdict line, and on narrow mobile viewports the cells stacked vertically because the table was wider than the viewport. The new render shows only songs that have actual issues, grouped under a `Songs with issues (N)` heading, with `field: message` lines per problem. On a clean validation, the user sees the green verdict + the "Copy result for LLM" button and nothing else.

## [3.4.0-rc4] - 2026-05-20

### Added
- **Sanitizer now also strips Markdown wrappers around the JSON (#1052).** Two more paste-corruption patterns surfaced during testing: (a) LLMs ignoring "no markdown fences" and returning their output inside ` ```json … ``` `, and (b) users accidentally pasting the "Copy result for LLM" brief — which starts with `# Beatify playlist JSON — validation feedback` — back into the textarea. Both made the JSON parser bail with "Unrecognized token '#'" or similar. The Validate button now runs a pre-parse cleanup that (1) extracts content between the first/last triple-backtick fences and (2) trims anything before the first `{` and after the last `}`. The cleaned text is written back to the textarea, and a localised hint tells the user what was stripped. Combined with rc3's per-URI angle-bracket sanitizer, a single Validate click now handles both layers in one pass. 5 new vitest cases (80 passing total).

### Added
- **Paste-corruption auto-cleaner in the playlist generator (#1052).** Some chat renderers (Telegram and friends) wrap bare URLs inside code blocks with Markdown autolink syntax `<URL>`. When users copy-pasted JSON from chat into Beatify's textarea, every URI field arrived corrupted and validation rejected the playlist with no clear way to recover. The Validate button now strips those wrappers from all five URI fields (Spotify / Apple Music / per-region Apple Music / YouTube Music / Tidal / Deezer) before running shape checks, rewrites the textarea so the user sees exactly what changed, and shows a localised "Auto-cleaned N URL wrapper(s)" hint. Non-URI fields (e.g. a `fun_fact` that mentions "<Sandstorm>") are left untouched. 6 new vitest cases cover the sanitizer (75 passing total).

## [3.4.0-rc2] - 2026-05-20

### Added
- **"Copy result for LLM" button in the playlist generator (#1052).** Once you Validate, a button next to the verdict copies a structured Markdown brief — error and warning lists with `songs[N].field` paths, each song's artist/title for human reference, the actual value that was returned, and the full original JSON embedded as a fenced block — so you can paste it straight back into the same LLM session and ask for a corrected JSON. The brief explicitly lists which entries validated cleanly and must not be touched.
- **i18n for the entire generator UI.** All user-visible strings in the generator modal and the new Mine-tab tiles now route through `window.BeatifyI18n`. Added a top-level `playlistGenerator` block + `playlistHub.mine.generator` entries to all five locales (en/de/es/fr/nl). The LLM-bound payloads — the prompt itself and the validation refinement brief — stay English by design, since both are prompt-engineering payloads where English yields the strongest instruction-following.
- **Per-row error messages now echo the bad value.** When a URI fails shape validation, the error message includes `Got: "<actual value>"` so paste-corruption (smart quotes, non-breaking spaces in URLs, etc.) is one glance to diagnose instead of looking like a regex mystery. Validator helper count is now 34 vitest cases (69 passing total).

## [3.4.0-rc1] - 2026-05-20

### Added
- **LLM-assisted playlist generator (#1052).** A new "Generate via LLM" tile in the Playlist Hub's Mine tab opens a modal that bridges a Spotify playlist URL → templated prompt → user pastes JSON from their own LLM (ChatGPT, Claude.ai, local model — no API calls leave Beatify) → client-side validator with per-row ✓/✗ table → submit as GitHub issue. The validator checks JSON shape, every required top-level field + type, all 15 per-song fields, and URI shape per provider; it also warns on the two common LLM hallucination tells — identical Apple Music IDs across all 7 regions, and duplicate ISRCs across songs. **Pre-release scope:** the "Save locally" and "Submit as PR" buttons are deferred to a v3.4.0 follow-up (need a new backend write endpoint and a real fork/commit flow respectively); the modal surfaces both omissions inline.

## [3.3.7] - 2026-05-20

### Added
- **Movie Quiz Bonus toggle in game setup (#1009).** The engine supported `movie_quiz_enabled` but no UI ever exposed it, so the bonus was effectively always on. A toggle now sits next to Artist Challenge in the game-settings panel and the first-run wizard.
- **Searchable light-entity list in the wizard (#1039).** When configuring Party Lights in the setup wizard, the entity list could be long on real HA installs. A search field above the list filters by friendly name as you type, preserving checkbox state. Translated across all five locales.
- **Playlist acceptance criteria in the request modal (#986).** The request form carried only a one-line note; it now lists the six concrete criteria a playlist must meet — themed, not a duplicate, a fixed selection, curated in size, recognisable to a party crowd, no explicit content — so users can self-filter before submitting. Translated across all five locales.

### Changed
- **Auto-advance is now visible on the home screen (#1028).** The Auto-Advance chips existed in admin.html but were hidden twice — Game Settings collapsed by default, and the Home meta line ignored Auto-Advance entirely. Game Settings now opens expanded, and the Home meta row shows `⏭️ 30s` (or `Off`) next to difficulty/duration/language so the current setting is always one glance away.
- **Auto-Advance chips also in the setup wizard (#1028 follow-up).** Step 4 of the wizard now exposes the same Off / 30s / 60s / 90s chips, hydrated from and persisted to the same `beatify_game_settings.revealAutoAdvance` key — so the admin panel and the wizard are two views on one state. Translated across all five locales.
- **Artist Challenge cards always equal height.** When one artist name wrapped to two lines (e.g. "Sonic Dream Collective"), its row grew taller than the other, making the 2×2 grid look uneven. `grid-auto-rows: 1fr` and a larger min-height ensure all four cards now share the same size regardless of name length.
- **REVEAL auto-advance — the game runs unattended (#1012).** The game no longer stalls in REVEAL waiting for the host to click "Next round". A new **Auto-advance** setting (Off / 30 / 60 / 90s, default **Off**) starts the next round on its own when set to a duration; **Off** advances when the round's song finishes playing. The manual "Next round" button stays as an early-skip override.
- **Auto-advance halts on an idle round (#1012 follow-up).** If a whole round passes with zero guesses, the party is idle — rather than burning through the playlist unattended, the game lets the round's song play out, stops the speaker, and holds on REVEAL without starting a new round. The host's manual "Next round" still resumes. Always on, independent of the Auto-advance timer setting.
- **Betting is now Triple or Nothing (#1004).** The double-or-nothing bet had no real downside — a lost bet scored 0, which is what a missed round scores anyway. A bet now wins only on the **exact** year (×3 points); any non-exact guess forfeits the round score. Renamed and re-copied across all five locales.

### Fixed
- **Playlist-request status never updated (#970).** A delivered playlist request stayed stuck on "submitted" in the Playlist Hub's "Meine" tab forever. The request `status` field was write-once and nothing reconciled it afterward — the old browser poller (removed in #939) had only ever advanced a request carrying both a `playlist-ready` label and a `vX.Y.Z` version label, so requests the maintainer closed with `approved` never matched. `PlaylistRequestsView.get()` now reconciles pending requests against GitHub issue **state** (a closed issue means delivered, independent of label), server-side and throttled to once an hour.
- **Declined playlist requests showed as "ready" (#970 follow-up).** A request the maintainer closed as "not planned" without a decline label was still synced to "✅ Ready", telling the user their playlist had shipped when it had been turned down. The status sync now also honours GitHub's `not_planned` close reason, and existing mis-marked requests were corrected.
- **Playlist detail sheet's CTA button clipped (#1013).** On a short viewport the "Add to round" button was cut off by the sheet's `overflow:hidden`; the fixed header/stats/footer sections no longer compress, so the button always renders fully.
- **In-game "Invite players" button did nothing (#1009).** The reveal-screen "Invite players" button no-opped for a client that never saw the lobby — an admin who joined as a player mid-game — because the join URL was only captured in the LOBBY-phase handler. It is now captured from every state update, so the QR invite popup always opens. The original #1009 commit also never bumped the player-bundle `?v=` cache-buster or the service-worker cache version, so the fix would not have reached browsers; both are now bumped.
- **`{years}` placeholder leaked onto the admin reveal.** The average-accuracy line rendered a literal `Ø 20 {years} years off` — the `reveal.yearsOff` i18n string was fetched without its interpolation argument. It now interpolates the count correctly.
- **Round froze on the PLAYING screen when nobody guessed.** The server's round timer is a single asyncio task; if it is cancelled on a pause and never restarted, or lost to a resume/desync edge, the round never advanced to REVEAL. The client watchdog meant to catch this fired only once, so a single nudge that raced the server clock or dropped on a reconnecting socket was never retried. The watchdog now keeps nudging the server every few seconds past the deadline until the round actually ends.
- **"Open TV Dashboard" link never appeared on the host screen.** The link existed in the home-screen markup but only un-hid when the server sent a `dashboard_url` field — which it never does. The host screen now derives the dashboard URL from the join URL, so the link shows whenever a game exists.
- **Idle-halted REVEAL looked generically stuck (#1012 follow-up).** When the rc6 idle-halt holds the game on REVEAL after a zero-guess round, the screen gave no signal that this was intentional — reloading landed users on REVEAL with no banner, no next-step. The REVEAL screen (admin + player) now shows a clear "Game idle — no one played this round. Tap Next round to keep going." banner whenever the idle-halt is active. Translated across all five locales.
- **Round froze on PLAYING — root cause fix (#1029).** Complementing the rc7 client watchdog, the real upstream defect: when the round timer expired, the timer task awaited `end_round`, which called `cancel_timer()` — cancelling the task it was running inside. The resulting `CancelledError` interrupted the REVEAL broadcast (and historically the phase transition itself), with no log because the done-callback treated cancellations as expected. `end_round` now releases the `_timer_task` handle before cancelling, so the running task no longer cancels itself. Regression test added.
- **Game ran silent — TTS settings not picked up at game start (#1010).** The wizard wrote `beatify_tts` to localStorage *after* `tts-settings.js` had initialised, so `_ttsConfig()` returned the page-load defaults (`enabled: false`). The backend skipped `configure_tts` and the game played no announcements. `_ttsConfig()` now re-reads localStorage at game start so wizard-written values take effect.
- **Party Lights never reacted in-game when set up via the wizard (#1011).** When the user toggled Party Lights on in the wizard, only `lights/intensity/light_mode` were persisted — no `enabled` key. `party-lights.js` loaded `enabled = saved.enabled || false`, so the start-game request carried `party_lights.enabled = false` and the backend skipped `configure_party_lights`. The wizard now persists `enabled` alongside the rest, mirroring the TTS branch.
- **Party Lights legacy-payload recovery (#1011 follow-up).** Two further gaps left existing users stuck off: the wizard's hydrate didn't set `chosenLevelUps.lights = true` for already-configured lights, so re-running the wizard skipped the persist branch; and `party-lights.js` treated a payload with `lights:[…]` but no `enabled` key as off. Both are now fixed — re-entering the wizard repairs the payload, and existing legacy state recovers automatically (no manual re-toggle needed). Symmetric recovery added for TTS.
- **Auto-Advance broadcast missing the new PLAYING state (#1012 follow-up).** When auto-advance fired, the server moved to PLAYING and started the next song, but only sync state-callbacks ran — the async WebSocket broadcast (`_on_round_end` = `ws_handler.broadcast_state`) was never awaited. Music started, admin + player screens stayed on REVEAL. `_reveal_auto_advance` now awaits the broadcast after `start_round`, mirroring the manual `admin_next_round` path. Default also changed from 30s to Off so the feature is opt-in.

### Data
- **New playlist: 40s & 50s Classics (#922).** 152 rock'n'roll, doo-wop and early-pop classics spanning 1939–1962.
- **New playlist: Trance Classics (#988).** 120 trance, hands-up and Loveparade-era dance classics spanning 1991–2009.
- **Greatest Metal Songs enriched (#981).** Nine canonical anthems added — Painkiller, Breaking the Law, Angel of Death, Cemetery Gates, Hangar 18, Stargazer, Nothing Else Matters, I Want Out, B.Y.O.B. — taking the playlist from 52 to 61 songs.
- **Deutschpop Klassiker — Die Orsons "Schwung in die Kiste" added (#1022).** Diff against Spotify Editorial 37i9dQZF1DX2cNqJ4LgCMf shows 99/100 tracks already covered; the missing one is now in, enriched with ISRC, Apple Music per-region track IDs, Deezer, YouTube Music, alt_artists, and fun facts across all five locales.

### Docs
- TV Dashboard link renamed **Open TV Dashboard** so the feature is findable (#1009). README corrected: YouTube Music works on a free account (#912), Artist Challenge is first-correct-wins (#947); the version badge is now dynamic.

## [3.3.6] - 2026-05-18

See [release notes](https://github.com/mholzi/beatify/releases/tag/v3.3.6) for the user-facing summary.

### Added
- **TTS announcements — Betting & Game State (Phase 3 of 4, #841).** Seven new voice announcements: bet won, bet lost, player join, player reconnect, last round, podium, and rematch. Player-reconnect defaults off (phones re-establish the WebSocket constantly).
- **TTS announcements — Special Modes (Phase 4 of 4, #842).** Three new announcements: intro round, steal unlocked, steal used. Completes the #471 TTS roadmap.
- **Admin TTS toggle UI for all three phases.** Phase 1/2 shipped toggle plumbing but no checkboxes; all 23 event toggles are now rendered in the TTS Announcements section, grouped into Game Flow / Player Achievements / Betting & Game State / Special Modes. 39 i18n keys across all 5 locales.
- **TTS verbosity presets.** A Minimal / Standard / Full selector bulk-sets the 23 toggles; editing one by hand flips it to Custom.

### Changed
- **Combined REVEAL announcement.** The per-round REVEAL events (correct answer, accuracy, streaks, bet outcomes, steal unlocks, standings) are collected into one narrated utterance instead of up to ~7 separate TTS clips. Each fragment is still gated by its own toggle.
- **Setup wizard TTS step uses verbosity presets.** Step 5 previously exposed only two announce checkboxes (game start, round winner) and silently dropped the other 21 toggles on save. It now offers the same Minimal / Standard / Full presets as the admin panel; a hand-tuned (Custom) config is preserved, not clobbered.

### Fixed
- **40 broken URIs in `harder-styles` (#916).** An automated health-check found 40 URIs (32 YouTube Music, 5 Apple Music, 3 Deezer) pointing to the wrong track. 32 re-resolved automatically; 5 obscure festival anthems pointed at the official label/organiser channel uploads; 3 left as best-available.
- **Round stuck on "Waiting for others" (#928).** Early reveal counted every `connected` player, including a stale ghost whose WebSocket had already dropped — that ghost never submits, so the round never advanced and a restart hit the same wall. All-submitted detection now ignores players with a closed WebSocket, and a mid-round disconnect re-checks for early reveal.
- **Album art broken for remote players (#933).** With a Music Assistant speaker, album art was served straight from the MA server's LAN address — so any guest who joined via the QR code / remote URL had it blocked by the browser. Art is now proxied through Beatify, same-origin, so remote players see it.
- **Player kicked back to the join screen mid-round (#934).** A year/artist guess submitted in the instant a round flipped to reveal was rejected, and the player UI fell all the way back to the name-entry screen — wiping their session. Late guesses are now handled gracefully; the player simply lands on the reveal.
- **"Start game" did nothing in the lobby (#935).** After a page reload the admin's Start button could call the create-game endpoint instead of begin-rounds and dead-end on a "409 — end current game first", for a game already sitting in the lobby. It now reconciles with the server before acting, and recovers automatically if it raced.
- **Playlist requests never saved (#937).** Every save to the playlist-request store failed with a 400 — the handler passed an aiohttp parameter that newer versions removed, so the call crashed before reading the body. Saves work again.
- **Host couldn't start the game after a reload (#951).** The admin token that authorises Start, End and the game controls was only stored when *this browser* created the game. Reload the admin page — or open it fresh on another device — and the token was gone, so "Start game" failed with a 403 and there was no way to recover. The token is now embedded in the admin page itself, so the host can always control the game.
- **Service worker no longer logs a failed-cache error (#948).** The offline precache list still pointed at the old single-file player script after it became a bundle; corrected to the real filename.
- **No feedback when Music Assistant can't play (#949).** When the speaker stayed silent (idle, or the streaming provider unauthenticated), the game retried for ~2 minutes behind a frozen "Starting…" button before saying anything. It now pauses within seconds and shows the recovery banner — which names the provider to re-authenticate and offers Resume — straight away.
- **"Join as player" button vanished after the first game (#956).** Once the host had joined any game as a player, a stale browser-session marker hid the button for every later game in that tab — even a brand-new lobby. The button now reflects only the current game's state.
- **Admin "Start game" button could freeze on "Starting…" (#949).** When playback couldn't begin, the server reported the failure but the admin page didn't act on it — the button stayed frozen with no message. It now resets, surfaces the reason, and drops the host straight onto the recovery banner.
- **Missing Intro Mode translations (#938).** The intro-round splash referenced four translation keys that didn't exist, logging console warnings on load; added across all five languages.
- **Admin page no longer calls the GitHub API from the browser (#939).** The playlist-request list polled GitHub directly from the browser — unauthenticated, rate-limited, and spamming the console with 403s. The browser-side poll was removed; the list still loads from Beatify's own backend.
- **"1 players in lobby" pluralization (#940).** A one-player lobby now reads "1 player".
- **Round froze on the playing screen when a player didn't submit (#964).** The server's round timer is a single async task — if it died, the round stayed on PLAYING forever with no way out. Each player's browser now nudges the server when its own countdown hits zero; the server force-ends the round only if it really is past its deadline. A self-healing watchdog independent of the trigger.
- **Dashboard overflowed or cropped on shorter TVs (#963).** As more players joined, the playing screen's leaderboard and album/timer hero could run off-screen. Rows now flex to share the section height and scale by player count, and the hero column scales with viewport height — 1080p output is unchanged.
- **Player frozen on the playing screen while the game advanced (#967).** A half-open WebSocket — dead after a network blip, unnoticed by either side — meant the server broadcast REVEAL into a void and the player's screen never moved on. A client-side heartbeat now pings every 15s; if no message arrives back for 40s the socket is treated as dead and force-closed, triggering a reconnect that pulls fresh state.

### Data
- **3 wrong URIs fixed in 2010s & 2020s Hits (#954).** Three tracks in the community playlist pointed at the wrong song; re-resolved.
- **New community playlist — EDM Anthems (#955).** 126 mainstream / festival EDM tracks (Avicii, Calvin Harris, David Guetta, Martin Garrix, The Chainsmokers, Swedish House Mafia, Marshmello, Alan Walker, Zedd, Kygo, Tiësto), year range 2009–2024, curated from a 140-track request. Fills the mainstream-EDM gap between eurodance-90s and harder-styles.
- **Harder Styles — 150 → 190 songs (#899).** 40 modern hardstyle tracks (festival anthems + hardstyle remixes of chart hits) folded in from playlist request #899, with per-region Apple Music URIs.
- **90er Ohrwürmer request routed (#906).** 90s Hits 58 → 94 songs (international, no German-language tracks — EAV removed); Deutschpop Klassiker 100 → 106 songs (scope widened to the 90s/NDW canon). Years resolved via MusicBrainz first-release dates.
- **New community playlist — Divorced Dad Rock (#910).** 107 post-grunge / nu-metal / 2000s radio-rock tracks (Nickelback, Creed, 3 Doors Down, Linkin Park, Audioslave, …), curated from a 130-track request — cover-band re-recordings and obscure filler dropped.
- **Playlist-wide year audit — 274 release years corrected (#911).** All 3,400+ songs were checked against MusicBrainz first-release dates; 274 stored years that were re-release / compilation / cover dates were corrected and independently verified. 78 songs revealed to be in the wrong decade playlist were re-bucketed; 22 with no decade playlist were tracked as new playlist ideas (#921 70s, #922 50s, #923 Christmas).
- **TTS announcement test coverage.** 14 unit tests for the combined REVEAL announcement.

### Docs
- README now states that Beatify needs a premium streaming subscription — free/ad-supported tiers (e.g. Spotify Free) can't do on-demand single-track playback.

## [3.3.5] - 2026-05-15

Stable promotion of the 3.3.5-rc1 line. See [release notes](https://github.com/mholzi/beatify/releases/tag/v3.3.5) for the user-facing summary.

### Added
- **TTS Player Achievements — Phase 2 of 4 (#840).** Six new voice announcements driven from player results rather than round lifecycle: exact-year guess, Closest-Wins winner, streak milestone, streak broken, new leader, and a tie at the top. Each is an independent toggle in `configure_tts`. Orchestrated by a new `_announce_player_achievements()` in `game/state.py` with six `_tts_announce_*` flags plus `_tts_previous_leader` for leader-change detection. Phase 1 (round lifecycle) shipped in 3.3.4; phases 3-4 (betting/state, special modes) remain in #841 / #842.
- **Five new community playlists.** Anime Openings (101 songs), Ballermann Party Hits (189), Harder Styles (150), Best of Giraffenaffen (26), and 2010s & 2020s Hits (128) — the last closing the decade gap between the 2000s playlist and today. Four came from in-app playlist requests (#878, #887, #889, #883).

### Fixed
- **Admin Stop button no longer silently dead (#880).** On a WebSocket reconnect race the player-view Stop button could no-op without feedback. `handleStopSong()` now surfaces a connection-lost label when the socket is down, and `debounceAdminAction()` was rewritten to a timestamp-based guard (`lastAdminActionAt`) so it can no longer wedge every admin button after a missed action.
- **Fun-fact spoiler leak on participant admin dashboard closed (#882).** A reconnect race could briefly render the song's fun fact on a playing admin's dashboard before REVEAL. The fair-play guard now uses a durable `sessionStorage['beatify_admin_name']` signal that survives reconnects.
- **Repo landing-page link works again (#881).** The GitHub project link redirected to a parked blank page — the `beatify.life` custom domain on the `gh-pages` branch pointed at a Strato parking page. The dead `CNAME` was removed and SEO URLs updated so the link serves directly.

### Data
- 98 songs backfilled into the existing decade and greatest-hits playlists (`top-songs-der-60er`, `greatest-hits-of-all-time`, `80er-hits`, `90er-hits`, `2000s-pop-anthems`) from the Hitster Deutschland request (#892) — only 29% overlap with existing coverage, the rest bucketed by decade. Beatify now ships 30 playlists / 3,273 songs. All new and backfilled songs carry full Spotify / Apple Music (incl. per-region) / YouTube Music / Deezer URIs, years and fun facts in 5 languages.

## [3.3.4] - 2026-05-14

Stable promotion of the 3.3.4-rc line (rc1 → rc5). See [release notes](https://github.com/mholzi/beatify/releases/tag/v3.3.4) for the user-facing summary.

### Added
- **Round-show audio — TTS Phase 1 (#471).** Five new round-lifecycle voice announcements wired into the game flow: round start, optional 3-2-1 countdown (off by default — intrusive every round), time's up (fires only when the timer runs to zero, not on early-reveal), correct-answer reveal, and "nobody got it this round" (fires alongside correct-answer when no player landed years_off=0). Each is an independent toggle in `configure_tts`. Works with any HA TTS engine. Phases 2-4 (player achievements, betting/state, special modes) remain tracked in #840 / #841 / #842.
- **Year ±5 buttons flanking the existing ±1 buttons.** Quick decade-jumps without holding for long-press repeat. ±1 and ±5 share the same single-pointerdown contract from #851.
- **Album cover blur during PLAYING, crisp at REVEAL (#850).** A permanent 12px CSS blur (+15% scale to keep the orb fully filled) on `.arc-pulse-orb-img` during the round, preserving colour/vibe but hiding readable text (titles, years, artist names) that could leak the year answer. The larger `#reveal-album-cover` is a separate element and remains crisp at REVEAL. Closes discussion #847.

### Fixed
- **Year ±1/±5 buttons step exactly 1 per tap on iOS (#866).** `.slider-btn-year` was missing `touch-action: manipulation`, so iOS Safari emitted a synthesized mouse `pointerdown` after the touch one — each tap fired the handler twice (±1 stepped 2, ±5 stepped 10). Other interactive surfaces in the codebase already declared the property; this was the missed selector.
- **Year ±N step grew with the round number on touch devices (#854, rc2).** `initYearSelector()` was being called from `player-core.js:570` on every PLAYING-phase state update. Without a guard, every round stacked another `pointerdown` listener on each ±1/±5 button — round 2 → +2 per tap, round 3 → +3, etc. Module-level `yearSelectorInitialized` flag now ensures listener setup runs at most once per page load.
- **Points breakdown rows reconcile to total (#867).** The Speed bonus row was computed as `round_score - base_score`, which silently absorbed the ×2 Double-or-Nothing multiplier into the +addon. A bet-won round showed `Base 5 / Speed +9 / ×2 / Total +14` — math nonsense (5+9=14 already). Now derives the speed addon from `Math.floor(base × speed_multiplier) - base`, matching the Python `int()` truncation on the backend. Same round now reads `Base 5 / Speed +2 / ×2 / Total +14` and reconciles.
- **Reveal cover falls back to no-artwork.svg on HTTP failure (#869).** The reveal song-strip cover's JS `||` coalesce only catches falsy `song.album_art`, not a populated-but-404'ing URL (e.g. an expired media-player-proxy token). Without an HTTP-error handler the broken img let the `.song-strip-cover` gradient background bleed through, looking like the cover was intentionally a pink/purple block. Added an `onerror` handler that swaps to the precached `/beatify/static/img/no-artwork.svg`, mirroring the pattern at `player-game.js:241` for the in-round `#album-cover`.
- **Playlist detail-sheet button no longer clipped on iOS (#855).** `.plh-sheet-foot` had no `env(safe-area-inset-bottom)` padding, so the Add/Remove button at the bottom of the playlist detail sheet was clipped underneath the iPhone home-indicator gesture area. Now respects safe-area. First report by @ludgerbeckmann.
- **Admin lobby no longer drags freely on iOS (#865).** Body had no `overscroll-behavior` — iOS Safari's default bounce/overscroll let the user pan the page freely when no inner element claimed the touch. The home-view's `min-height: calc(100vh - 120px)` is shorter than the viewport, so the touch fell through to body. `overscroll-behavior: none` on body fixes it everywhere without disabling legitimate inner scrolling.
- **German launcher, lobby and error toasts fully translated (#864).** Three root causes plugged: `launcher.html`'s `data-i18n="launcher.clickToLaunch"` referenced a key that was never added to any locale file; `wizard.js`'s `_renderDoneSummary` hard-coded label names in the template (`<span>Speaker</span>` etc.) without going through `_t()`; and `admin.js`'s `startGame` error handler displayed the backend's English message verbatim instead of mapping `data.code` → `errors.<CODE>` via `BeatifyI18n.t()`. 7 new keys × 5 locales (en/de/es/fr/nl); ES/FR/NL received identical treatment.

### Data
- **73 broken YouTube Music URIs in `community/yacht-rock` (#852, PR #860).** 16 dead videos + 57 cyclically scrambled. All 73 resolved via `ytmusicapi` search with artist+title scoring; 2 low-confidence batch hits manually overridden after re-search (REO Speedwagon "Live Every Moment", Ray Parker Jr. "You Can't Change That"). All HTTP-200 verified before commit. Apple Music (96) + Spotify (21) for the same playlist already shipped via #853 in rc2.
- **52 broken/scrambled URIs in `pure-pop-punk` (#848, PR #849, rc2).** YouTube + Apple columns cyclically scrambled across the second half of the playlist. 4 dead Apple IDs replaced + 3 wrong Spotify URIs corrected.
- **2 broken URIs in `one-hit-wonders` (#843, PR #844, rc2).** Modern English "I Melt With You" (2012-Re-Record → 1982-Original) + Peter Schilling "Major Tom (Coming Home)" (deutsche Version → englische "Coming Home").
- **2 broken YouTube Music URIs in `greatest-metal-songs` (#845, PR #846, rc2).**
- **1 dead YouTube Music URI in `top-songs-der-60er` (#862, PR #863).**

### Documentation
- **`docs/release-notes-v3.3.4.md`** — User-facing marketing-style release notes in the v3.3.3 voice.

### For contributors
- Bumped `manifest.json` + `sw.js CACHE_VERSION` → `3.3.4`. Bumped `?v=` cache-busters on `admin.html` + `player.html` (3.3.3 → 3.3.4) and `<meta name="beatify-version">` on admin/player/dashboard.html.
- pytest 443 / vitest 35 — green.
- 5 release candidates (rc1 → rc5) condensed into this stable promotion — most of the rc3/rc4/rc5 cycle was driven by @ludgerbeckmann's live screenshot testing on the rc-line.

## [3.3.3] - 2026-05-04

Stable promotion of the 3.3.3-rc line. See [release notes](https://github.com/mholzi/beatify/releases/tag/v3.3.3) for the user-facing summary.

### Added
- **New community playlist: Deutschpop Klassiker (#839).** 100 tracks of modern German pop (2002–2019) joining the Community library — sourced from the Spotify Editorial of the same name (475k saves) via Beatify's playlist-request flow. Coverage: Spotify / YouTube Music / Deezer 100/100; Apple Music + 7 regional URIs (US/DE/GB/FR/ES/NL/IT) 99/100; alt_artists 100/100; fun_facts in en/de/es/fr/nl 100/100; chart_info 69/100; certifications 47/100. Tidal 1/100 (search-by-ISRC requires OAuth — pending follow-up).

### Fixed
- **Helpful error hints when a playlist request fails (#835 follow-up).** The Cloudflare worker behind the playlist-request flow had always returned a structured `error.code` field, but `playlist-requests.js` silently dropped it and forwarded only the raw message. Now the code rides through to `admin.js`, which maps `errors.<UPPER_CODE>` via `BeatifyI18n.t()` and falls back to the original message when no key matches. Four new keys — `INVALID_FORMAT`, `PLAYLIST_NOT_FOUND`, `GITHUB_ERROR`, `RATE_LIMITED` — localized in en/de/es/fr/nl.
- **Worker `GITHUB_TOKEN` rotated (#835 root cause, infra).** Closes the symptom @Helloitsme reported in discussion #834 — playlist submissions had been failing with `error: github_error` until the Fine-grained PAT was refreshed.
- **State-read resilience during MA playback confirmation.** A transient `RuntimeError` from `hass.states.get()` mid-playback used to abort the whole song play. New `_safe_state()` + `_safe_state_with_retry()` helpers in `MediaPlayerService` downgrade transient exceptions to "speaker state unknown", letting the title-advance check still succeed. Closes the lone xfailed test from v3.3.2.
- **Playlist Hub "Request a playlist" FAB icon now reliably visible.** The cyan envelope FAB had an invisible icon for some users — Webkit doesn't always propagate CSS-variable `currentColor` into SVG strokes. Pinned the dark stroke directly via `.plh-cta-fab svg { stroke: var(--color-bg-primary); fill: none; }`.

### Data
- **1 dead YouTube Music URI in `greatest-hits-of-all-time` (PR #833).**
- **1 dead Apple Music URI in `eurovision-winners` (#830, PR #831).**
- **10 broken URIs in `top100-allertijden-nederlandstalig` (#828, PR #829).**

### Documentation
- **README "Built With AI Assistance" section.** Frames AI-assisted development as a strength: cites test coverage (19 Python test files + 35 Vitest tests + WS integration), in-code architecture comments, 800+ closed issues with traceable root causes, and real-user metrics.
- **Repo cleanup: untrack internal-only docs.** `CLAUDE.md`, `DESIGN.md`, `docs/ARCHITECTURE.md`, `docs/release-3.3.0.md` removed from the public repo (gitignored — files remain on disk locally for the maintainer). Public surface trimmed to the strict HACS-essential set.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.3`. Bumped `admin.html` + `player.html` cache-busters and `<meta name="beatify-version">` on admin/player/dashboard.html → `3.3.3`.
- pytest 443 passed (was 442 + 1 xfailed in v3.3.2). 35 vitest tests pass.
- 3 release candidates (rc1 → rc2 → rc3) condensed into this stable promotion.

## [3.3.3-rc3] - 2026-05-04

### Fixed
- **Playlist Hub "Request a playlist" FAB icon now reliably visible.** The cyan envelope FAB at the bottom of the Playlist Hub had an invisible icon for some users (reported by @mholzi). The SVG used `stroke="currentColor"` and inherited the icon color via a CSS variable on the button — but some Safari/Webkit versions don't reliably propagate that inheritance to the SVG stroke. Added a defensive `.plh-cta-fab svg { stroke: var(--color-bg-primary); fill: none; }` rule to pin the dark stroke against the cyan FAB regardless of inheritance behaviour.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.3-rc3`. Bumped HTML cache-busters + `<meta name="beatify-version">` to `3.3.3-rc3`.
- CSS-only fix; `make build` regenerates `styles.min.css`.

## [3.3.3-rc2] - 2026-05-04

Adds the new "Deutschpop Klassiker" community playlist (100 tracks of modern German pop, 2002–2019), plus a small playback-resilience hardening.

### Added
- **New community playlist: Deutschpop Klassiker (#839).** 100 tracks of modern German pop sourced from the Spotify Editorial playlist of the same name (475k saves). Bridges Beatify's German content gap between traditional Schlager and contemporary mainstream — Wir sind Helden, Peter Fox, AnnenMayKantereit, Helene Fischer, Andreas Bourani, Mark Forster, Tim Bendzko, Juli, Sarah Connor, Silbermond, Wincent Weiss, Clueso, Herbert Grönemeyer et al. Year range 2002–2019. Coverage: Spotify / YouTube Music / Deezer 100/100; Apple Music + 7 regional URIs (US/DE/GB/FR/ES/NL/IT) 99/100; alt_artists 100/100; fun_facts in en/de/es/fr/nl 100/100; chart_info 69/100; certifications 47/100; Tidal 1/100 (search via OAuth not available in maintainer's free APIs — leftover slots will fill in a follow-up).

### Fixed
- **State-read resilience during MA playback confirmation (formerly xfailed test).** A transient `RuntimeError` from `hass.states.get()` mid-playback (rare, but possible during HA restarts / state-machine reloads) used to abort the whole song play. Now wrapped via two new helpers in `MediaPlayerService` — `_safe_state()` for the pre/in-wait read sites and `_safe_state_with_retry()` for the post-timeout assessment. Closes the lone xfailed test from v3.3.2 (`TestMAPollingResilience::test_state_read_exception_does_not_skip_song`); pytest goes from 442 passed / 1 xfailed → 443 passed / 0 xfailed.

### Documentation
- **README "Built With AI Assistance" section.** Frames AI-assisted development as a strength: cites the test coverage (19 Python test files + 35 Vitest tests + WS integration), in-code architecture comments, 800+ closed issues with traceable root causes, and real-user metrics. Closes the loop on the same talking points the public outreach pitches use.
- **Repo cleanup: untrack internal-only docs.** `CLAUDE.md`, `DESIGN.md`, `docs/ARCHITECTURE.md`, `docs/release-3.3.0.md` removed from the public repo (gitignored — files remain on disk locally for the maintainer). Public surface trimmed to the strict HACS-essential set (README, CHANGELOG, LICENSE, hacs.json, custom_components/beatify/, plus test infra for CI). Three corresponding README links cleaned up.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.3-rc2`. Bumped `admin.html` + `player.html` cache-busters and `<meta name="beatify-version">` on admin/player/dashboard.html → `3.3.3-rc2`.
- 35 vitest tests pass. pytest: 443 passed (was 442 in rc1), 0 xfailed (was 1).
- No JS source changes since rc1, but `make build` regenerates `admin.min.js` + `playlist-requests.min.js` against the bumped headers.

## [3.3.3-rc1] - 2026-05-04

First rc of the 3.3.3 patch line. Surfaces structured worker error codes in the playlist-request UI and rolls in three small URI-maintenance commits that landed since v3.3.2.

### Fixed
- **Helpful error hints when a playlist request fails (#835 follow-up).** `playlist-requests.js:submitRequest` now attaches the worker's `data.error` code as `err.code` on the thrown Error; `admin.js` looks up `errors.<UPPER_CODE>` via `BeatifyI18n.t()` and prefers that hint over the raw `error.message` when a translation exists. Falls back to the original message if no key matches. Worker error-code shape verified by curl probe against the live worker.
- **Playlist requests reaching the backend again (#835 root cause, infra).** Cloudflare worker `beatify-api.mholzi.workers.dev` had its `GITHUB_TOKEN` rotated after the previous Fine-grained PAT expired and started returning HTTP 500 / `error: github_error` for every submission (editorial and user-owned alike). Resolves the symptom @Helloitsme reported in discussion #834.

### Data
- **1 dead YouTube Music URI in `greatest-hits-of-all-time` (PR #833).**
- **1 dead Apple Music URI in `eurovision-winners` (#830, PR #831).**
- **10 broken URIs in `top100-allertijden-nederlandstalig` (#828, PR #829).**

### Added (i18n keys)

Per locale (en/de/es/fr/nl) under `errors.*`:
- `INVALID_FORMAT`, `PLAYLIST_NOT_FOUND`, `GITHUB_ERROR`, `RATE_LIMITED`

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.3-rc1`. Bumped `admin.html` + `player.html` cache-busters (`styles.min.css`, `wizard.js`, `admin.min.js`, `playlist-requests.min.js`, `player.bundle.min.js`) → `3.3.3-rc1`. Bumped `<meta name="beatify-version">` on admin.html / player.html / dashboard.html → `3.3.3-rc1` so the rc19 (#824) i18n cache-bust pattern carries the new error keys.
- `make build` regenerated `admin.min.js` + `playlist-requests.min.js`.
- 35 vitest tests pass (no new tests; #835 follow-up is a JS-only fix outside the existing playlist-requests test surface).

## [3.3.2] - 2026-04-28

Stable promotion of the 3.3.2-rc line. See [release notes](https://github.com/mholzi/beatify/releases/tag/v3.3.2) for the user-facing summary.

### Fixed
- **Storefront-aware Apple Music URIs (#808 + family).** Per-region `uri_apple_music_by_region` map for 2,204 ISRC-resolved songs across all 22 playlists; runtime resolver picks the right track ID based on `hass.config.country`; songs explicitly unavailable in the user's region get filtered at playlist load. DE coverage 97.5%.
- **Apple Music wizard selection honored end-to-end (#808 root cause).** `PROVIDER_APPLE_MUSIC` was missing from `valid_providers` in `StartGameView`; selections were silently coerced to Spotify before reaching `create_game()`.
- **Playback recovery banner with Resume button (#805 + #801 + #795).** Speaker no longer keeps playing prior track while UI advances rounds; speaker `media_stop`'d on stale-title detect; PAUSED phase is recoverable instead of force-ending; recovery banner names the provider and points at the re-auth flow.
- **Round always ends cleanly (#816, #813, #803).** Per-player try/except around scoring isolates failures; title-match fast-path returns within ~1s instead of 15s timeout; cold-MA-start `media_position=0` no longer prevents Round 1 confirmation. Worst-case round-advance lag dropped from ~20s to ~3s.
- **TTS announcements actually play (#793).** `tts.speak` now receives both `entity_id` and `media_player_entity_id`. Affected every modern TTS entity (Gemini, Cloud, etc.).
- **Deezer via Music Assistant (#797).** Pass through native `deezer://track/<id>` URI instead of routing through MA's generic builtin branch.
- **Admin role survives WS reconnect from any phase (#790).** Same-name reclaim during PLAYING/REVEAL/PAUSED is recognized as the existing admin returning.
- **End game works from PAUSED phase.** `admin_end_game` was rejecting it; the End button in the control bar silently failed during recovery.
- **WS reconnect tolerance after server restart (#814).** Bumped 5s → 20s, replaced jarring `alert()` with inline modal error, added "Connecting…" button state.
- **MA URI cascade respects user's provider choice (#805).** `_PROVIDER_URI_FIELDS` keys the cascade by selected provider; no more 4×15s timeouts on Spotify/YT/Tidal URIs that an Apple-Music-only setup couldn't resolve.
- **Region-locked songs skip silently (rc11 + #816 follow-up).** Strict-detect failures classified as `last_failure_reason="unavailable"`, don't count toward `MAX_SONG_RETRIES`.
- **i18n keys cache-busted on upgrade (#824).** New `<meta name="beatify-version">` on every HTML page; `i18n.js` reads it to append `?v=` to JSON fetch URLs. Self-correcting going forward.

### Added
- **Floating mini-timer (#817).** Pinned top-right of the player view, shown via IntersectionObserver only when the main neon timer scrolls offscreen.
- **Resume-from-paused recovery UI (#805 follow-up).** Banner with Resume + End game buttons when `pause_reason` is `media_player_error` or `no_songs_available`.
- **Per-region Apple Music URI map** on every playlist song.
- **Tooling: `playlist-health-check` skill enriched with a Mode 2** to refresh per-region Apple Music URIs on demand using the Apple Music API + ISRC.
- **`pauseRecovery` i18n keys** in en/de/es/fr/nl.

### Changed
- **Wizard "Game language" defaults to browser language (#815, #822).** Uses `BeatifyI18n.detectBrowserLanguage()` directly — no session-state race with `loadSavedSettings()`.
- **Playlist Hub layout (#821).** Cards 17% larger (`136px → 160px`); header chrome compressed.
- **3 untranslated home-view strings** ("Waiting for guests…", playlist-requests pill text) now in en/de/es/fr/nl.
- **Round-flow defensive coding.** Every timer-task now has an `add_done_callback` so silent crashes leave a stack trace.

### For contributors
- 442 unit tests pass.
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2`. Bumped all HTML cache-busters to `3.3.2`. New `<meta name="beatify-version">` on admin.html, player.html, dashboard.html.
- Final test count: 442 passed, 1 xfailed.
- 19 release candidates over 4 days condensed into this stable promotion.

## [3.3.2-rc19] - 2026-04-28

### Fixed
- **i18n keys no longer render as raw strings after upgrade (#824).** @mholzi reported the admin home view showing literal strings like `admin.home.waitingForGuests` and `admin.home.playlistRequestsTitle` instead of their translations. Root cause: the service worker's cache-first strategy was serving a stale `en.json` cached from a prior rc, but the new `admin.min.js` was referencing keys (`waitingForGuests`, `playlistRequestsTitle`, etc.) that didn't exist in that stale JSON. The i18n fetch URL had no cache-buster — every release ships a new admin.min.js that may reference new i18n keys, but the JSON URL stayed identical (`/beatify/static/i18n/en.json`), so the SW kept serving the old cached version. Now: HTML pages declare a `<meta name="beatify-version" content="3.3.2-rc19">` tag, and `i18n.js` reads it to append `?v=3.3.2-rc19` to the JSON fetch URL. Each rc bump invalidates the cache for i18n files just like other static assets.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc19`. Bumped `admin.html` + `player.html` cache-busters (`styles.min.css`, `admin.min.js`, `wizard.js`, `player.bundle.min.js`) → rc19.
- Added `<meta name="beatify-version">` to admin.html, player.html, dashboard.html. The version content gets bumped each rc alongside manifest/sw versions. New helper `getVersionForCacheBust()` in `i18n.js` reads it.
- 442 tests pass.

## [3.3.2-rc18] - 2026-04-28

### Fixed
- **Wizard "Game language" default actually works now (#822 part 2).** The rc17 fix used `BeatifyI18n.getLanguage()` to read the current UI language, but `admin.js:loadSavedSettings()` runs on every page load and calls `BeatifyI18n.setLanguage(settings.language)` to apply the saved language preference. For a user with `navigator.language='de-DE'` and a stale `settings.language='en'` (from any pre-rc15 wizard run), the auto-detection's `'de'` got silently overridden to `'en'` BEFORE the wizard opened — so `getLanguage()` returned `'en'` and the rc17 fix selected the English chip. Now using `BeatifyI18n.detectBrowserLanguage()` instead — a pure read of `navigator.language`, no session state, no race. The user's browser language wins as the wizard default; explicit chip-tap during the wizard still overrides and persists.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc18`. Bumped `wizard.js` cache-buster in `admin.html` to `3.3.2-rc18`. No CSS or other JS changes.
- 442 tests pass, 1 xfailed.

## [3.3.2-rc17] - 2026-04-28

### Fixed
- **Wizard's "Game language" pill now defaults to current UI language even with stale saved value (#822).** @mholzi reported that on a German UI install, the wizard preselected English in the *Ansagesprache* pill group. The rc15 #815 fix only kicked in when no saved language existed; users who'd been through the wizard before still saw the stale 'en' from a prior session. Now the wizard always prefers the current `BeatifyI18n.getLanguage()` value as the game-language default. Saved value only takes effect when the UI language can't be determined. Power users who want game-language ≠ UI-language can tap the chip during the wizard; that explicit tap resaves and the next entry will see UI=game both times.

### Changed
- **Playlist Hub layout tighter — cards are the visual centerpiece (#821).** @mholzi reported the playlist cards felt small relative to all the chrome above them (header, search, stats tabs, genre chips, action bar). Three small CSS adjustments shift focus to the cards:
  - `.plh-card` width: **136px → 160px** (~17% larger area; still under 50% viewport on the smallest phones so two cards fit side-by-side)
  - `.plh-header` vertical padding: **12px/10px → 8px/6px** (saves ~8px above the fold)
  - `.plh-wordmark` font-size: **24px → 20px**, and titlebar bottom margin **10px → 6px**

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc17`. Bumped `admin.html` + `player.html` cache-busters (`styles.min.css`, `wizard.js`) to `3.3.2-rc17`. Minified rebuilt.
- 442 tests pass, 1 xfailed (no new tests; both fixes are JS/CSS-only outside the unit-test surface).

## [3.3.2-rc16] - 2026-04-28

### Fixed
- **Timer is now always visible during a round (#817).** @mholzi reported that scrolling down to reach the Submit Guess button on the player view caused the countdown timer to scroll off the top of the screen — leaving no idea how many seconds were left. The existing `.arc-header` was `position: sticky` already, but iOS Safari has known sticky-positioning quirks in flex/grid containers and it wasn't reliably pinning. Added a small floating mini-timer (`#timer-float`) that's `position: fixed` in the top-right corner, syncs its number from the main countdown, and is shown via IntersectionObserver only when the main neon timer is offscreen. Same warn-state pulse animation at ≤10 seconds. Hidden between rounds.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc16`. Bumped `admin.html` + `player.html` cache-busters (`styles.min.css`, `player.bundle.min.js`) to `3.3.2-rc16`. Minified rebuilt.
- 442 tests pass, 1 xfailed (unchanged from rc15 — #817 is a JS-only fix outside the unit-test surface).

## [3.3.2-rc15] - 2026-04-28

Combines the rc14 round-end resilience fix (#816) with two new bug fixes for #814 and #815. The rc14 GitHub release was held back to bundle these together so HACS only sees one new pre-release.

### Fixed
- **Admin "Join as player" no longer trips a false "Reconnecting…" alert after server restart (#814).** When the admin clicked *Als Spieler beitreten* shortly after a fresh HA start, the WS poll gave up after 5s and showed a blocking native-`alert()` modal saying *"Verbindung zum Spielserver wird wiederhergestellt – bitte erneut versuchen."* The 5s budget wasn't enough — fresh HA restarts can take ~10s to expose the WS endpoint. Bumped to 20s and replaced the jarring alert with an inline error message inside the join modal so the user keeps their typed name and just clicks Join again. Also added a *"Connecting…"* button state during the wait so it's visible the system is working.
- **Untranslated strings on the admin home view (#815):**
  - *"Waiting for guests…"* — was hard-coded English in `BeatifyHome.renderPlayers`. Now reads `admin.home.waitingForGuests` from i18n.
  - *"X playlist requests"* / *"N pending · tap to review"* / *"Tap to install"* / *"Tap to review"* — same hard-coded English. Now reads from i18n keys (`admin.home.playlistRequests*`, `admin.home.tapToReview`, `admin.home.tapToInstall`).
  - **Game language badge (the "EN" at the end of the meta line)** — wizard defaulted `chosenLanguage = 'en'` regardless of the UI language. A user viewing the wizard in German but never tapping the language chip ended up with `language: 'en'` in their saved game settings and saw "EN" on the home badge. Now: if no saved language exists and `BeatifyI18n.getLanguage()` is available, default to the current UI language.
- **(Already on main, was tagged as rc14)** Round no longer freezes on PLAYING when scoring throws (#816). See the rc14 entry below.

### Added (i18n keys)

Per locale (en/de/es/fr/nl):
- `admin.connecting` — button label while WS poll is in flight ("Connecting…" / "Verbinde…" / "Conectando…" / "Connexion…" / "Verbinden…")
- `admin.home.waitingForGuests` ("Waiting for guests…" / "Warte auf Gäste…" / etc.)
- `admin.home.playlistRequestsTitle` ("{count} playlist requests")
- `admin.home.playlistRequestsReady` ("{count} playlists ready")
- `admin.home.playlistRequestsPending` ("{count} pending • tap to review")
- `admin.home.tapToReview`, `admin.home.tapToInstall`

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc15`. Bumped `admin.min.js` + `wizard.js` + `styles.min.css` cache-busters in `admin.html` to `3.3.2-rc15`. `admin.min.js` regenerated via `make build`.
- 442 unit tests pass, 1 xfailed (carries forward from rc14 — no new tests for #814/#815, both are JS-only fixes outside the unit-test surface).

## [3.3.2-rc14] - 2026-04-28

### Fixed
- **Round no longer freezes on PLAYING when scoring throws (#816).** @mholzi reported the timer hitting 0 but the UI staying frozen on the playing screen — no transition to REVEAL, no broadcast. Root cause: the scoring loop in `_end_round_unlocked` (`ScoringService.score_player_round` × every player, plus `apply_closest_wins`, plus the `round_results` append loop) was NOT wrapped in try/except. By round 9 of a long playlist, accumulated state edge cases (a player with an unusual challenge field, a corrupted timer, etc.) could throw mid-loop, propagating up and aborting `_end_round_unlocked` BEFORE the phase-transition line. Phase stayed `PLAYING`, no broadcast fired, the UI was stuck. Now: each scoring step is per-player isolated and wrapped — one failed player loses their score for the round (logged loudly) but the round still ends and the broadcast fires.
- **Silent timer-task crashes are now logged.** Companion fix to #816: every timer task created in `RoundManager.initialize_round`, `confirm_intro_splash`, and `GameState.resume_game` now has an `add_done_callback` that surfaces any unretrieved exception with a stack trace. Previously, an unhandled exception in the timer coroutine would leave the asyncio Task in `done with exception` state but nobody called `task.result()`, so the round stayed frozen with no diagnostic in the logs. Future occurrences of this class of bug will leave a clear trail.

### For contributors
- 2 new tests in `TestEndRoundResilience` (`test_state.py`) covering the scoring-throws path and the closest-wins-throws path. 442 passed, 1 xfailed.
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc14`. No frontend asset changes.

## [3.3.2-rc13] - 2026-04-28

### Fixed
- **UI no longer lags ~15s after pressing "Next song" when MA reports a title that doesn't substring-match the playlist (#808 follow-up).** @Levtos's playthrough on rc12 had the music start immediately on round-advance, but the game screen took several seconds to appear. The cause: `_check_state` fast-path required `expected_title.lower()` to be a substring of the speaker's reported `media_title`. When the playlist had "Das Modell" but Apple Music returned "The Model", or "Hallelujah" became "Hallelujah - Live", the substring check failed and the wait timed out via the 15s slow-buffer tolerance fallback. Relaxed the fast-path to also accept *"title moved to anything different from before the call"* — the same signal the slow-buffer fallback was using, just promoted into the fast-path. UI now returns within ~1s of MA actually starting playback. The #795 stale-title invariant is preserved: if the title hasn't changed from before the call, the fast-path still rejects (covered by the existing test).
- **Reduced metadata-fetch timeout 5s → 2s.** When the playback fast-path fired (which it now does in ~1s), the game's pre-round metadata refresh would still wait up to 5 more seconds for fresh artwork from MA. That was the secondary contributor to the post-fix UI lag. New 2s budget; on timeout we fall back to the playlist's existing `album_art` field. Briefly stale art at the top of a round in worst case, but the speaker corrects on its own state callback.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc13`. No frontend asset changes.
- 1 new test in `test_media_player.py` covering the German/English title-mismatch fast-path. 440 passed, 1 xfailed.

## [3.3.2-rc12] - 2026-04-28

### Added
- **Storefront-aware Apple Music URIs (#808 follow-up — the real fix).** Beatify's playlists now carry per-region Apple Music track IDs, resolved at game start based on HA's configured country. Track IDs that are confirmed unavailable in the user's storefront get filtered out of the playable pool *before* any MA call is made — no 15s timeout, no strict-detect fallback, no recovery banner. The `rc11` skip-on-unavailable behavior is preserved as a safety net for region-locks we haven't measured yet, but the common case (US-only IDs on a DE storefront) now never reaches MA.

  Concrete numbers across all 22 playlists (main + community) / 2204 ISRC-resolved songs:

  | Region | Available | Region-locked | % Coverage |
  |---|---|---|---|
  | US | 2194 | 10 | 99.5% |
  | DE | 2149 | 55 | 97.5% ← @Levtos |
  | GB | 2138 | 66 | 97.0% |
  | FR | 2147 | 57 | 97.4% |
  | ES | 2150 | 54 | 97.6% |
  | NL | 2151 | 53 | 97.6% |
  | IT | 2148 | 56 | 97.5% |

  For DE users: 55 region-locked tracks are now silently *skipped* before any MA call, instead of silently *failing* through 15s timeouts and possibly tripping the 3-failure pause limit. Same pattern across all non-US regions.

### For contributors
- New `scripts/fetch_apple_music_regions.py` — uses Apple Music API + ISRC to resolve per-region track IDs across configurable storefronts. Idempotent, batched (25 ISRCs per call), runs in ~3 minutes for the full 2481-song catalog (22 playlists: 11 main + 11 community). Credentials read from `.env` (`APPLE_MUSIC_KEY_ID`, `APPLE_MUSIC_TEAM_ID`, `APPLE_MUSIC_PRIVATE_KEY_PATH`). Re-run when adding new playlists or new storefronts.
- New song fields: `isrc` (universal recording identifier, populated for 2204/2481 songs) and `uri_apple_music_by_region` (per-region track ID, `null` for confirmed-unavailable). 277 songs without `uri_apple_music` still need ISRC backfill via Spotify API — filed as a future enhancement.
- `get_song_uri(song, provider, storefront=None)` — backwards-compatible signature; storefront only affects Apple Music. `PlaylistManager(songs, provider, storefront=None)` filters out region-locked songs at construction time.
- `GameState._detect_storefront()` reads `hass.config.country` (lower-cased). Future enhancement: query Music Assistant's WebSocket API for the actual Apple Music provider's storefront, which may differ from HA's country.
- 10 new tests in `tests/unit/test_playlist.py` covering storefront resolution + filtering. 439 passed, 1 xfailed.
- All 22 playlist files (11 main + 11 community) regenerated with the new fields (commit includes the data updates).

### Out of scope (filed for later)
- Spotify-API ISRC backfill for the 92 songs that have only `uri_spotify` (no `uri_apple_music` to look up against). Adds Spotify auth flow but unblocks per-region resolution for those songs.
- Music Assistant WebSocket API for storefront detection — would catch cases where the user's Apple Music account is on a different storefront from HA's configured country. Requires MA WS auth handling.

## [3.3.2-rc11] - 2026-04-28

### Fixed
- **Region/storefront-locked songs no longer count toward the pause-the-game retry limit (#808 follow-up).** @Levtos's playthrough on rc10 had `apple_music://track/302229811` ("All Together Now") fail with the strict-detect signature ("speaker still on prior track") — and iTunes Lookup confirmed the track is in the **US** Apple Music catalog but **NOT in DE**. Beatify's playlists store predominantly US-storefront Apple Music IDs; for users on other regional storefronts, some subset of songs will be unresolvable through their MA Apple Music provider. These individual track failures shouldn't pause the game — the user can't fix per-track availability. Now: when `_try_ma_play` detects the strict-detect failure mode, the song is classified as `last_failure_reason = "unavailable"` and `start_round` skips it silently without incrementing `_retry_count`. The game keeps playing whatever subset IS in the user's catalog. Systemic failures (offline speaker, broken provider auth) still classify as `"error"`, count toward `MAX_SONG_RETRIES`, and trigger the recovery banner.

### Changed
- **Clearer log messages on playback failure modes.** The strict-detect path now explicitly explains *"Track is likely not available in your provider's catalog/storefront, OR your provider needs re-authentication in MA. Skipping this song silently — game will try the next one."* The speaker-idle path mentions both possibilities ("speaker offline / MA unauthenticated / track unavailable") so users know which to check. This is the same diagnostic chain @mholzi walked through to find the rc8/rc9 root cause; surfacing it in the logs short-circuits the GitHub-issue-and-back-and-forth cycle.

### For contributors
- New `MediaPlayerService.last_failure_reason` field (None / "unavailable" / "error"). Cleared at the start of each `_play_via_music_assistant` call; set in the failure paths of `_try_ma_play`. Read by `start_round` in `game/state.py` to decide retry-counter behavior.
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc11`. No frontend asset changes — HTML cache-busters unchanged.
- 2 new tests in `TestStartRoundFailureClassification`: one verifies "unavailable" doesn't pause across many failures, one verifies "error" still pauses at MAX_SONG_RETRIES. Existing `test_ma_returns_false_when_title_unchanged_but_position_advances` extended to assert classification. 429 passed, 1 xfailed.

### Out of scope (filed as future enhancement)
- Storefront-aware playlist generation: re-fetch all Apple Music URIs against US/DE/GB/FR/ES storefronts during playlist build; pick the right URI based on the user's MA provider config. Would eliminate the "skip this track" frequency entirely, but requires a meaningful playlist-pipeline change and per-storefront URI storage. Filing separately.

## [3.3.2-rc10] - 2026-04-28

### Changed
- **Pause-recovery banner now teaches the actual fix (#808 follow-up).** When `pause_reason` is `media_player_error`, the banner used to say "Playback failed for the last 3 songs. Resume or end the game" — generic and unactionable. After @mholzi diagnosed his own #808 instance as "Apple Music provider needed re-authentication in MA settings", the banner now explicitly names the user's selected provider and points them at the exact recovery step: *"Playback failed for the last 3 songs. This often means [Apple Music] in Music Assistant needs re-authentication — Settings → Music Assistant → [Apple Music] → Reconnect, then click Resume."* Backend serializer surfaces `provider` in PAUSED state payloads; frontend renderer interpolates `{provider}` placeholder against locale-specific names.

### For contributors
- Added `provider` to PAUSED-phase state payload in `serializers.py`. Frontend reads `data.provider` for the banner template.
- New i18n keys per locale (en/de/es/fr/nl): `admin.pauseRecovery.mediaPlayerError` (with `{provider}` placeholder), `admin.pauseRecovery.mediaPlayerErrorGeneric` (provider-less fallback), `admin.pauseRecovery.providerSpotify`/`AppleMusic`/`YouTubeMusic`/`Tidal`/`Deezer` for display-name interpolation.
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc10`. `admin.min.js` + `styles.min.css` cache-busters bumped; minified rebuilt.
- 1 new serializer test covering `provider` in PAUSED payload. 427 passed, 1 xfailed.

### Out of scope (filed for later)
- Real preflight check via MA's WebSocket API (`config/providers/get_all`) so we can detect unauthenticated providers *before* the game starts and skip the 3×15s pause cycle. Filing as a separate enhancement issue — needs MA WS auth handling, schema versioning, and fallback paths.

## [3.3.2-rc9] - 2026-04-28

### Fixed
- **Apple Music wizard selection no longer silently coerced to Spotify (#808).** @Levtos's report against (the now-deleted) v3.3.2 tag exposed the originating bug behind the rc6+rc8 cascade work: `PROVIDER_APPLE_MUSIC` was missing from the `valid_providers` tuple in `StartGameView`, so any wizard selection of "apple_music" silently became "spotify" before reaching `game_state.create_game`. Pre-rc7 this was near-invisible because the cascade walked all six URI fields anyway; after rc7's provider-narrowed cascade (#805), Apple-Music users got Spotify-only candidates and every round failed before MA's resolver. Round 1 couldn't start, the game paused, and the integration was unusable on Apple-Music-only Music Assistant setups.

### For contributors
- Refactored the inline `valid_providers` tuple into module-level `_validate_provider()` so the rule is unit-testable.
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc9`. No frontend asset changes — HTML cache-busters unchanged.
- 13 new tests in `tests/unit/test_game_views.py` (round-trip for all 5 providers, explicit Apple-Music regression guard, invalid-input fallback). 426 passed, 1 xfailed.

## [3.3.2-rc8] - 2026-04-27

### Added
- **Resume-from-paused recovery UI (#805 follow-up).** When the game pauses due to a playback error, the admin now sees a warning banner at the top of the playing section: title, explanatory message keyed to `pause_reason`, optional `last_error_detail` line, and two buttons — Resume (calls new `resume_game` admin action) and End game. Previously the only PAUSED indicator was the timer label saying `⏸ Paused`, with no way to recover other than reconnecting.
- **`resume_game` admin WS action.** Calls `game_state.resume_game()` and broadcasts. Validates the phase is PAUSED before acting; surfaces ERR_INVALID_ACTION if the resume itself fails (e.g. no `_previous_phase` stored).
- **`pauseRecovery` i18n keys** in en/de/es/fr/nl: `title`, `mediaPlayerError`, `noSongsAvailable`, `resume`, `endGame`.

### Fixed
- **End game from PAUSED no longer rejected (#805 follow-up).** `admin_end_game` was only allowing PLAYING and REVEAL — clicking End on the (already-visible) PAUSED control bar silently failed with ERR_INVALID_ACTION. Added PAUSED to the allowed phases.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc8`. Bumped `admin.min.js` + `styles.min.css` cache-busters in `admin.html`. CSS + admin.js minified rebuild.
- 7 new tests across `test_websocket.py` (3 for `admin_resume_game`, 2 for `admin_end_game` from PAUSED) and `test_state.py` (2 for serializer surfacing `pause_reason` + `last_error_detail`). 413 passed, 1 xfailed.
- Serializer now includes `last_error_detail` in PAUSED-phase state payloads (frontend reads it for the recovery-banner detail line).

## [3.3.2-rc7] - 2026-04-27

### Fixed
- **MA URI cascade now respects the user's provider choice (#805).** @Levtos's Apple-Music-only setup paid 4×15s of timeouts every failed round because the cascade walked Spotify → legacy `uri` → Apple Music → YouTube Music → Tidal → Deezer regardless of the wizard provider. Three failed rounds in a row hit `MAX_SONG_RETRIES`, the game force-paused, and the WS handler then promoted PAUSED → END so admin couldn't recover. New `_PROVIDER_URI_FIELDS` map keys URI fields by provider; `_get_ma_uri_candidates()` only walks the user-selected provider's fields. `_resolved_uri` is still tried first; the same-provider fallback (e.g. legacy `uri` for Spotify) is preserved.
- **Game no longer ends silently after MA-error pause (#805 part 2).** When `start_round()` paused the game (media-player error / `MAX_SONG_RETRIES` exhausted), `admin_next_round` was unconditionally calling `advance_to_end()` and dropping the user onto the podium screen. Now: if `start_round()` returns False AND phase has transitioned to PAUSED, we leave it paused and broadcast that state so the UI shows the paused indicator instead. (A resume-from-paused admin button is filed as a follow-up.)

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc7`. No frontend asset changes — HTML cache-busters unchanged.
- Rewrote 5 cross-provider tests in `TestMAProviderFallback` to assert the new same-provider invariant. Added 2 new `TestAdminNextRoundPausedRecovery` tests in `test_websocket.py` covering the PAUSED-stays-paused path and a regression guard for natural end. 406 passed, 1 xfailed.

## [3.3.2-rc6] - 2026-04-26

### Fixed
- **Speaker is now actively stopped when stale-title is detected (#801).** @Levtos's playthrough showed `'Kill Bill'` continuing through multiple rounds while strict-detection (#795) correctly rejected URI candidates — the rejection logic worked, but nothing was telling the speaker to stop the prior track. Added a `media_stop` call in the stale-title branch of `_try_ma_play` (best-effort, failure swallowed since we're already returning False). The hard-stop only triggers on the explicit failure path; normal playback continues uninterrupted until the admin advances the round.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc6`. No frontend asset changes — HTML cache-busters unchanged.
- 1 new unit test in `test_media_player.py` covering `media_stop` called exactly once on stale-title detect. 402 passed, 1 xfailed.

## [3.3.2-rc5] - 2026-04-26

### Fixed
- **Round 1 no longer freezes for 10–15s on cold MA start (#803).** @Ziigmund84 reported the wizard kicking off the first round and sitting frozen on REVEAL while audio was already playing through the speaker. Root cause: the strict-detect fast-path in `_try_ma_play` required `media_position >= 1`. On a cold MA boot, the speaker reports `state=playing` and the correct `media_title` within a few seconds, but `media_position` lags at `0` for 10–15s while MA finishes warming up. The old fast-path didn't fire, so `_try_ma_play` waited the full `MA_PLAYBACK_TIMEOUT` before letting the round advance — even though playback was already healthy. Dropped the `position >= 1` requirement: `position_updated_at` advancing already filters out the queued-but-not-playing case (a queued track's timestamp doesn't move). Title-match + fresh `position_updated_at` is enough.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc5` (skipped `rc4` — that number is reserved for unmerged PR #802 on a separate branch). No frontend asset changes — HTML cache-busters unchanged.
- Renamed `test_ma_waits_for_position_ge_1` → `test_ma_fast_path_succeeds_when_title_matches_even_if_position_zero` and removed the now-redundant `test_ma_does_not_trigger_on_title_change_alone`. 401 passed, 1 xfailed.

## [3.3.2-rc3] - 2026-04-26

### Fixed
- **Game no longer advances while speaker is stuck on a prior track (#795).** Levtos's playthrough on AirPlay + Apple Music + MA had the speaker stuck on `'Sugar, Sugar'` then `'Lazy Sunday (Mono)'` for multiple rounds while position kept advancing — the rc5 #345 tolerance was treating "title unchanged + position changed" as success because position alone was advancing. But position-only-changing means the *prior* track is still playing in real time, not that a new track started. Tightened invariant: `media_title` MUST advance to something different from before the call. Position alone is no longer enough. The #345 slow-buffer tolerance is preserved when title genuinely changed (handles the "speaker reports new title late" case for legitimate slow buffers).

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc3`. No frontend asset changes — HTML cache-busters unchanged.
- Updated 1 existing test (renamed `test_ma_tolerates_slow_buffer_when_position_timestamp_advanced` → `test_ma_returns_false_when_title_unchanged_but_position_advances`, flipped expectation to `False`). 402 passed, 1 xfailed.

## [3.3.2-rc2] - 2026-04-26

### Fixed
- **Deezer via Music Assistant (#797)** — same shape of bug as #772 (Apple Music) but for Deezer. Beatify was converting `deezer://track/<id>` → `https://www.deezer.com/track/<id>`, which routed through MA's generic `http(s)://` branch to the **builtin** provider — and builtin doesn't know how to play Deezer. Result: `HomeAssistantError: No playable items found`. Pass through the native `deezer://track/<id>` form so MA routes directly to the Deezer provider domain. Reported by @Ziigmund84.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.2-rc2`. No frontend asset changes — HTML cache-busters unchanged.
- 1 new test in `test_media_player.py` covering the native Deezer URI passthrough. 402 passed, 1 xfailed.

## [3.3.2-rc1] - 2026-04-25

### Fixed
- **TTS announcements actually play now (#793)** — Beatify was calling HA's modern `tts.speak` service with only `entity_id` (the TTS provider). The service requires *both* `entity_id` AND `media_player_entity_id` — without the speaker target, audio generated but had nowhere to play, so announcements went silent on every modern TTS entity (Gemini, Cloud, etc.). Reported by @szszl0 on Gemini TTS.
  - `TTSService` constructor now takes both identifiers. The runtime path reuses the game's existing speaker (announcements come out of the same speaker as the music — natural).
  - `POST /beatify/api/tts-test` now requires `media_player_entity_id` in the request body and validates entity domains strictly (TTS entity must be `tts.*`, target must be `media_player.*`).
  - Admin "Test TTS" button + wizard "Test" button both pull the chosen speaker from the existing game settings and forward it. If no speaker has been picked yet, both surface a *"Pick a speaker first"* hint instead of silently failing.

### Added
- 6 new unit tests in `tests/unit/test_tts.py` covering the dual-entity wiring, missing-id defensive paths, unavailable-entity skips, and exception swallowing.
- 1 new i18n key per locale (en/de/es/fr/nl): `admin.ttsTestNoSpeaker`.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` + `wizard.js?v=` + `admin.min.js?v=` + `tts-settings.js?v=` cache-busters → `3.3.2-rc1`. CSS unchanged.
- 401 passed, 1 xfailed.

## [3.3.1] - 2026-04-25

Stable promotion of the 3.3.1-rc line. See [release notes](https://github.com/mholzi/beatify/releases/tag/v3.3.1) for the user-facing summary.

### Fixed
- **Apple Music via Music Assistant (#772)** — emit MA's native `apple_music://track/<id>` URI; the short `music.apple.com/song/<id>` URL was rejected by MA's parser. Closes the remaining failure from @Levtos's #768 follow-up.
- **Silent rounds when MA can't start a track (#777)** — strict-detection compares speaker `media_title` and `media_position_updated_at` before/after the wait; "neither moved" is now a hard failure that falls through to the next URI candidate. MA timeout extended 8s → 15s for AirPlay.
- **Admin can reclaim their own role during any phase (#790)** — same-name + `is_admin=true` reconnect during REVEAL/PLAYING is recognised as the existing admin returning. Bonus: `pause_game` now captures admin name on every reason, not just `admin_disconnected`.
- **Service worker scope mismatch (#780)** — moved `sw.js` to `/beatify/sw.js` so its `/beatify/` scope claim is allowed. The SW finally activates; all `CACHE_VERSION` bumps now do what they say.
- **Admin footer version label (#784)** — read from `manifest.json` at setup instead of a hardcoded constant that drifted to `v3.2.0-rc29` since April. Single source of truth, no GitHub Action dependency.
- **Wizard provider chips re-render on speaker change** — switching speakers in Step 1 no longer leaves stale chip-dimming in Step 2.
- **Admin i18n keys** (`admin.filterAll`, `admin.skipRound`) added across all 5 locales (#779).
- **6 stale unit tests** un-xfailed by fixing the actual test bugs (closes #788).

### Added
- **Wizard service-compatibility UX (#772)** — capability badges per speaker in Step 1 (*"All services"* / *"Spotify only"* / *"Spotify, Apple Music"*) and dimmed-with-lock provider chips in Step 2 with an explainer card pointing to Music Assistant. Continue is blocked until a supported provider is picked. Locale word order respected across en/de/es/fr/nl.
- **Emergency reset button** — small ⟲ icon in the admin header. One click ends any active game on the server, clears Beatify's localStorage, unregisters the service worker, and reloads. Backed by a new rate-limited `POST /beatify/api/force-reset` endpoint that doesn't require an admin token. Born from @Levtos's "großen roten Button" request.
- **Backend force-reset endpoint** — `POST /beatify/api/force-reset` (3/hour per IP, no auth — by design, since the situation that needs it is one where the admin token may be unreachable).

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` + all HTML `?v=` cache-busters → `3.3.1`.
- CI restored after two months untracked: `test.yml`, `validate.yml`, `conftest.py`, `pytest.ini` re-tracked. 53 files re-formatted to ruff baseline. `_VERSION` constant deleted; obsolete `version-bump.yml` workflow removed.
- 17 new tests across MA stale-state detection, provider-capability gating, admin reclaim during REVEAL, pause-game admin-name capture. Total: 395 passed, 1 xfailed.
- 12 new i18n keys across en/de/es/fr/nl: capability badges (`admin.step1.cap*`), MA explainer (`admin.step2.explainer.*`), reset modal (`admin.reset.*`).

## [3.3.1-rc8] - 2026-04-25

### Fixed
- **Admin can reclaim their own role during any game phase (#790).** When the admin's WebSocket dropped silently during REVEAL or PLAYING (network blip, AirPlay-induced HA hiccup) and the browser tried to reconnect with the same name + `is_admin=true`, the join handler hit the *"Only allow new admin claim during LOBBY"* rejection at [`ws_handlers.py:113`](custom_components/beatify/server/ws_handlers.py#L113), removed the player from the game, and sent them to the name-entry screen — locking them out of their own game. Now the handler recognises a same-name admin reclaim by checking the existing player record's `is_admin=True` flag and allows the reconnect regardless of phase. New admins claiming during non-LOBBY phases are still rejected. Reported by @Levtos in #790.
- **`pause_game` always captures the admin name (#790).** Previously only `pause_game("admin_disconnected")` set `disconnected_admin_name`. Server-triggered pauses (`media_player_error`, `no_songs_available`) left the field empty, so even via the existing reconnect path the admin couldn't recover from those pauses. Now any pause stores the current admin's name, giving them a guaranteed recovery route.

### Tests
- 3 new tests covering: same-name admin reclaim during REVEAL, intruder claim during REVEAL still rejected, `pause_game` capturing admin name on `media_player_error` and `no_songs_available`.
- Total: 395 passed, 1 xfailed (the pre-existing #777 resilience test).

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.1-rc8`. No frontend asset changes — HTML cache-busters unchanged.

## [3.3.1-rc7] - 2026-04-25

### Fixed
- **Admin footer version label is correct again (#784).** The footer had been showing *"Beatify v3.2.0-rc29"* since mid-April regardless of which version was installed. Root cause: a `_VERSION = "3.2.0-rc29"` constant in [`server/base.py`](custom_components/beatify/server/base.py) was supposed to be auto-bumped by a GitHub workflow that hadn't run since April 15 (the `.github/workflows/` directory got untracked in [`6d056b35`](https://github.com/mholzi/beatify/commit/6d056b35) and GitHub Actions has no copy to execute). Replaced the constant with a read of `manifest.json` at integration setup time — single source of truth, no workflow dependency, can never drift again. Reported by @mholzi in #784.

### For contributors
- New helper `_read_manifest_version()` in `__init__.py`, called via `async_add_executor_job` to stay off the event loop.
- Version is cached in `hass.data[DOMAIN]['version']` and read by `_get_version(hass)` in `server/base.py` (signature changed from `_get_version()` — only one caller).
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.1-rc7`. No frontend asset changes — HTML cache-busters unchanged.
- The auto-bump workflow `.github/workflows/version-bump.yml` is now obsolete and can be deleted from the local-only copy. The other untracked workflows (`test.yml`, `validate.yml`, `pages.yml`) are a separate question — re-track them or accept local-only checks as the contract.

## [3.3.1-rc6] - 2026-04-25

### Added
- **Reset button — emergency escape hatch (#777 follow-up).** A small ⟲ button now sits in the admin header next to the analytics icon. Tapping it opens a confirmation modal (*"Reset Beatify? Ends any active game and forgets your last setup."*). On confirm, Beatify ends any active game on the server (no admin token required — by definition the user might not have one if state is stuck), clears the integration's localStorage keys, unregisters the service worker, and reloads onto the admin entry point. Reported by @Levtos: stuck on a stale lobby after an HA restart with no in-product way out.

### For contributors
- New backend endpoint: `POST /beatify/api/force-reset` (no auth, rate-limited to 3 per hour per IP — same blast radius as `/end-game` but the lower friction is intentional).
- Bumped manifest + `sw.js CACHE_VERSION` + `admin.min.js?v=` + `styles.min.css?v=` cache-busters → `3.3.1-rc6`.
- 4 new i18n keys per locale: `admin.reset.{tooltip,title,message,confirm}` (en/de/es/fr/nl).

## [3.3.1-rc5] - 2026-04-24

### Fixed
- **Silent playback failures no longer advance the round (#777)** — when MA couldn't actually start the new track (AirPlay silently skipping, Apple Music lookup returning "No playable items found", etc.) the speaker would keep playing the previous song while reporting `state: playing`. Beatify's wait-for-playback loop timed out and then returned success anyway ("Continuing anyway — MA may still be buffering"), advancing the question + countdown into a silent round. Now, if neither `media_title` nor `media_position_updated_at` changed during the wait window, it's treated as a hard failure — the fallback cascade tries the next URI candidate instead of pretending playback started.
- **MA playback timeout extended from 8s to 15s** (new `MA_PLAYBACK_TIMEOUT` constant). 8s was too aggressive for AirPlay setups (HomePod groups, Denon AirPlay) which legitimately take 10-12s to acknowledge a new track. Non-MA platforms (Sonos-direct, Alexa text-search) still use the original 8s.

### Tests
- 3 new tests covering the new stale-detection path and both #345 tolerance branches.
- 4 stale pre-existing test assertions cleaned up (they checked polling implementation details that haven't matched the event-based code in some time).
- 1 pre-existing resilience test xfail'd pending a separate fix for transient `states.get` exceptions.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.1-rc5`. No frontend asset changes, so no HTML cache-buster bumps.

## [3.3.1-rc4] - 2026-04-24

### Fixed
- **Service worker now actually activates (#780)** — `sw.js` was registered from `/beatify/static/sw.js` with scope `/beatify/`, which browsers block (a SW can only claim its own path or deeper). The SW has been silently failing to register since Story 18.5 shipped, meaning offline/cache-first asset serving was dead and every `CACHE_VERSION` bump since was a no-op. Added a dedicated `SwJsView` that serves the script from `/beatify/sw.js` so the wider scope registers cleanly. All three registration call sites (`admin.js`, `dashboard.js`, `player-core.js`) updated.
- **Missing i18n keys: `admin.filterAll` and `admin.skipRound` (#779)** — two keys were referenced in `admin.html` but absent from every locale JSON, logging `[i18n] Missing translation key:` warnings on every admin load. Non-English users silently got the HTML fallback ("All" / "Skip"). Added to all 5 locales.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` → `3.3.1-rc4`. Cache-busters bumped on `admin.min.js`, `dashboard.min.js`, `player.bundle.min.js` (all three regenerated because `serviceWorker.register` URL changed inside them). `wizard.js?v=` and `styles.min.css?v=` unchanged from rc3.

## [3.3.1-rc3] - 2026-04-24

### Fixed
- **Wizard provider chips now re-render when speaker changes (#772)** — going Back from Step 2, picking a different speaker, and returning to Step 2 used to show the *previous* speaker's chip dim-state. Caught via live test: after switching from a Sonos speaker to a Music Assistant speaker, Apple Music / YouTube Music / Tidal / Deezer all stayed locked even though MA supports them. Speaker-click handler now re-renders providers and clears `chosenProvider` if it became unsupported on the new speaker.
- **Explainer footer now uses `{platform}` placeholder** — the footer had hardcoded "Sonos" in every translation, so an Alexa user saw *"Prefer Spotify? It works on Sonos directly"* which is confusing/wrong. Reads correctly in each locale now (en/de/es/fr/nl updated).
- **Capability badge word order for non-English locales** — the *"Spotify only"* badge rendered as *"Spotify nur"* in German instead of *"nur Spotify"* (modifier goes first in German, Spanish, Dutch). The old `capOnly` key was a suffix word; replaced with `capOnlyTemplate` containing a `{provider}` placeholder so each locale controls its own word order.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` + `wizard.js?v=` → `3.3.1-rc3`. CSS unchanged.
- i18n key rename: `wizard.step1.capOnly` → `wizard.step1.capOnlyTemplate` (a format string with `{provider}` instead of a standalone suffix word).

## [3.3.1-rc2] - 2026-04-24

### Fixed
- **Wizard translations for rc1 UX (#772)** — the capability badges ("All services", "only") and the Music Assistant explainer card in Step 2 were using hardcoded English fallbacks because the new keys weren't added to the i18n JSON files. Non-English locales (de/es/fr/nl) now get real translations instead of the English source string. The `_t()` helper also now forwards `{placeholder}` params through to `BeatifyI18n.t`, so the explainer interpolates the speaker's platform and the picked provider correctly in every language.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` + `wizard.js?v=` → `3.3.1-rc2`. CSS unchanged.

## [3.3.1-rc1] - 2026-04-24

### Fixed
- **Apple Music via Music Assistant (#772)** — Beatify now emits Music Assistant's native `apple_music://track/<id>` URI instead of the short `https://music.apple.com/song/<id>` URL. The short URL fails MA's URI parser (needs `/{storefront}/{type}/{slug}/{id}`, 6+ path parts), so Apple-Music-only setups saw `No playable items found` on fallback. Also resolves the remaining Apple Music playback failure reported by @Levtos in the #768 follow-up.

### Added
- **Wizard service-compatibility UX (#772)** — picking a speaker that doesn't support every streaming service (e.g. Sonos) now surfaces that clearly in Step 1 with a capability badge (*"Spotify only"*, *"All services"*, *"Spotify, Apple Music"*). In Step 2, unsupported providers render dimmed with a lock icon; clicking one opens an explainer card with a one-click link to the Music Assistant integration docs. Continue is blocked until a supported provider is picked.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` + `styles.min.css?v=` + `wizard.js?v=` cache-busters → `3.3.1-rc1`.

## [3.3.0] - 2026-04-23

Stable promotion of the 3.3.0-rc line. See [release notes](https://github.com/mholzi/beatify/releases/tag/v3.3.0) for the user-facing summary.

### Added
- **Playlist Hub** (rc1–rc4) — new mobile-first playlist picker replaces wizard step 3. Browse bundled defaults, community playlists organized by country, and pass-through Music Assistant playlists in one place. Source tagging, local usage endpoints, labeled select pill, back button, select-and-start FAB, i18n across en/de/es/fr/nl.
- **Admin Dashboard Arcade refresh** (rc6) — chip strip (intro/closest-wins · round · submissions meter), animated cyan album-art timer ring, restructured reveal with motivator in the chip strip.

### Fixed
- **Music Assistant provider fallback (#768)** (rc5) — MA playback now falls through every alternate `uri_*` on a track when the primary doesn't resolve. Learned-preference cache so subsequent rounds start instantly on the working provider. Reported and verified by @Levtos.
- Share card footer domain corrected (beatify.fun → beatify.life).
- 5 broken streaming URIs across eurodance-90s and koelner-karneval.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` + all HTML `?v=` cache-busters → `3.3.0`.

## [3.3.0-rc6] - 2026-04-21

### Added
- **Dashboard v3.2.1 Arcade.** Playing view replaces the top-right round indicator with a single chip strip (intro/closest-wins badge · round · submissions meter) and rings the album art with an animated cyan timer. Reveal view adopts the same chip-strip pattern and moves the motivational message into it.

### For contributors
- Bumped manifest + `sw.js CACHE_VERSION` + `dashboard.min.css?v=` cache-buster → `3.3.0-rc6`. Other HTML cache-busters left untouched (those assets didn't change in this rc).

## [3.3.0-rc5] - 2026-04-21

### Fixed
- **Apple Music (and any non-Spotify) playback in Music Assistant (#768).** Users whose MA had only Apple Music configured saw every song fail with `Could not resolve spotify:track:... to playable media item` because Beatify always dispatched the URI matching the Start-UI provider pick, even when MA had no such provider. MA playback now falls back through every alternate `uri_*` field on a track when the primary URI doesn't resolve. The first field that succeeds is cached on the service instance, so subsequent songs skip the dead primary and play on first attempt. Sonos and Alexa paths are unchanged.

### For contributors
- 2 new methods on `MediaPlayerService`: `_get_ma_uri_candidates()` (ordered candidate builder, dedupes by converted URI, promotes learned field) and `_try_ma_play()` (extracted single-URI body). Orchestration lives in `_play_via_music_assistant()`.
- 10 new tests in `TestMAProviderFallback` cover candidate ordering, learned-preference caching, and the all-fail path.
- Bumped manifest + `sw.js CACHE_VERSION` + `?v=` cache-busters in admin.html and player.html → `3.3.0-rc5`.

## [3.3.0-rc4] - 2026-04-19

### Added
- **Curated bundled + By-Country community.** Bundled trimmed from 20 to 11 broad-appeal staples (dropped the 9 specialty playlists — Cologne Carnival, Schlager, Fiesta Latina, British Invasion, Yacht Rock, Pop Punk, Eurodance, 90s/00s Hip Hop, Gen Z). Those 9 moved to `community/` with full metadata (language, author, description, added_date, version). The 4 existing community playlists got language backfilled. Total: 24 playlists stays the same, but the split is now 11 bundled + 13 community.
- **🌍 By Country section in the Community tab.** New section-head divider groups per-language shelves under one umbrella. Deterministic ordering (DE > EN > ES > FR > NL > IT > PT > JA > KO > other). Meta line reads "N countries · M playlists". Renders only when at least one language has 2+ playlists. New i18n keys: `playlistHub.sections.{byCountry, countries}`.

### Changed
- Release notes at `docs/release-3.3.0.md` — final-release draft in the exact v3.2.0 GitHub-release format. This rc carries it as the body.

### For contributors
- 9 files moved via `git mv` so blame stays intact. 13 playlist JSONs now have complete metadata.
- New CSS rule `.plh-section-head` (~30 lines).
- Bumped manifest + `sw.js CACHE_VERSION` + every `?v=` cache-buster → `3.3.0-rc4`.

## [3.3.0-rc3] - 2026-04-19

### Added
- **Back button inside the Playlist Hub CTA bar.** Wizard step 3 now shows a single nav row at the bottom: `[+ request FAB] [Back] [count ✓] [Continue →]`. rc2 put the wizard's own `Zurück` / `Weiter` underneath the hub's CTA, so users saw two Backs / two Forwards stacked. rc3 hands both gestures to the hub — the wizard's `#wiz-next` and `#wiz-back` hide on step 3 and reappear on every other step.

### Fixed
- **Request-a-playlist FAB was invisible against the dark CTA bar.** rc2 used a near-transparent `rgba(255,255,255,0.05)` fill with a 1px cyan border, so the envelope glyph was essentially unreadable. rc3 gives it a solid cyan gradient with a dark envelope icon — a proper secondary CTA affordance instead of a decorative square.
- **Card-select affordance was unclear.** The faint empty circle in the top-right corner didn't read as "add to round" — users didn't know what tapping it did, and it collided visually with the card-tap-for-detail gesture. rc3 replaces it with a labeled pill: **`+ Add`** (pink) when unselected, **`✓ Added`** (neon green) when selected, pinned to the top-LEFT so the top-right cover-badge (COMMUNITY / decade / date-added) stays intact. Picked from four design variants, full board at `~/.gstack/projects/mholzi-beatify/designs/card-select-20260419/variants.html`.

### For contributors
- `PlaylistHub.mount()` gains two new options: `showBack: true` + `onBack()`. Standalone mounts can leave `showBack: false` to hide the button.
- New i18n keys: `playlistHub.pill.{add, added, ariaAdd, ariaRemove}` and `playlistHub.cta.back` in `en.json` + `de.json`. German pill uses `Hinzu` / `Drin` to fit the 10px caps type without awkward truncation; longer `Zur Runde hinzufügen` / `Aus Runde entfernen` go on the aria-label for screen readers.
- `.plh-check` CSS kept as a `{ display: none }` guard so stale rc1/rc2 cached markup doesn't re-surface if the `CACHE_VERSION` bump misses anyone.
- Bumped manifest + `sw.js` `CACHE_VERSION` + every `?v=` cache-buster → `3.3.0-rc3`. Headless-Chrome smoke test re-verified: pill toggles, Back callback fires, FAB contrast reads, no console errors. 17 `wizard.test.js` tests pass.

## [3.3.0-rc2] - 2026-04-19

### Fixed
- **Duplicate "Weiter" button on wizard step 3.** The Playlist Hub renders its own Continue CTA in its bottom bar, but the wizard's legacy `#wiz-next` button was still showing below it — two Continue buttons stacked. rc2 hides `#wiz-next` on step 3 and wires the hub's Continue directly into the wizard's `_advance()` path so state persistence stays in one place.
- **Cover-art titles were truncated on long playlist names.** The v3.3.0-rc1 picker just took the first 3 characters of the first word — "Greatest Metal Songs" read "Gre…", "Top 100 Dutch Classics" read "Top". rc2 rewrites the glyph picker: decade tag wins first (`80s`, `10s`), then emoji/flag in the name (🤘, 🇳🇱), then short first word, then word-initials (`GMS`), then a 2-char fallback. Sub-title now clamps to 2 lines instead of ellipsing at the first word, so "NASHVILLE COUNTRY GOLD" reads fully beneath a `10s` glyph.
- **Duplicate count badge inside the Continue button.** The pink "Weiter 1 →" button showed the selection count a second time next to the green "1 ✓" pill on its left. Count now lives only in the pill; the button itself reads "Continue →" with a proper SVG arrow icon.
- **Orphan "+ Neue Playlist anfragen" button bleeding through.** The legacy `#wiz-request-playlist` element had the HTML `hidden` attribute but the `.btn` class was overriding it with `display: flex`. Locked it with an inline `display: none !important`. The Hub still triggers the same underlying request modal via `click()`.
- **Detail-sheet Add/Remove CTA.** Now renders with a plus or minus SVG icon next to the label so the action is scannable, not just a word.

### For contributors
- `_coverGlyph()` in `playlist-hub.js` rewritten. New `_extractEmoji()` helper uses `\p{Regional_Indicator}` + `\p{Extended_Pictographic}` with a try/catch for engines without Unicode property escapes.
- `.plh-cover-glyph-long` class applied when the glyph exceeds 3 chars, scales the type 42px → 26px.
- `.plh-cover-sub` now uses `-webkit-line-clamp: 2` + `word-break: break-word` instead of single-line-nowrap.
- New hub option `onContinue(paths)` fires from the Continue CTA. Wizard passes a handler that syncs `chosenPlaylists` and calls `_advance()`.
- Bumped manifest + `sw.js` `CACHE_VERSION` + every `?v=` cache-buster → `3.3.0-rc2`.
- All 17 `wizard.test.js` tests still pass. Headless-Chrome smoke test re-run against the fixture data — 21 cards, all glyphs now anchor cleanly, no sub-title ellipsis on the 22-char test name.

## [3.3.0-rc1] - 2026-04-19

### Added
- **Playlist Hub replaces the flat wizard-step-3 picker.** Three-way segmented control surfaces **Bundled (22)**, **Community (47)**, and **Mine** — the community subfolder is now a first-class browse surface instead of being hidden inside the flat list. Horizontal-scroll shelves inside each tab: *Your most-played* and *Recently played* ride the top of Bundled (neon-green **LOCAL** pill signals the data is yours, never sent anywhere), then *Editor's Picks*, genre shelves (Heavy Metal, 80s Pop, Jazz…), and a *From the Community* peek. Community tab adds a request banner, curated *Editor's Picks*, *Popular in <language>* rows, *Recently added* (manifest-date derived), and a *Regional & Specialty* shelf. Mine tab wraps the existing request flow with colored status badges (Pending → Reviewed → Building → In Bundled) and a 4-step progress strip per request. Tapping a card opens a bottom-sheet with song count, language, added date, tags, streaming-provider coverage, and a single "Add to round" CTA that syncs with the wizard's `chosenPlaylists` Set.
- `/beatify/api/usage?kind=top|recent` — new HTTP endpoint powering the local-stats shelves. Aggregates the existing `GameRecord.playlist_names` history, 30s cache, no new schema.
- Playlist JSON records gain a `source` field (`bundled` | `community`) on `async_discover_playlists` based on whether the file sits inside the community subfolder. Also surfaces `author`, `description`, `language`, `added_date`, and `version` so the UI can render detail sheets and freshness badges without a second round-trip.

### Changed
- Wizard step 3 DOM shrinks to a single `<div id="playlist-hub-root">`; the legacy `#wiz-request-playlist` button is retained hidden so the Hub can trigger the existing Spotify-URL request modal via `click()`. No changes to the request API or persistence path.
- i18n: adds the full `playlistHub.*` key tree to `en.json` + `de.json` (135 new lines each). Remaining locales (es, fr, nl) fall back to English defaults until translated.

### For contributors
- New ES module: `custom_components/beatify/www/js/playlist-hub.js` (~1000 lines). Owns all state, event delegation, data fetching, and rendering for the 6 hub views. Exports `mount()`, `unmount()`, `getSelection()`, `setSelection()`, `refresh()`, `getPlaylistByPath()`. Wizard passes `initialPlaylists` so the hub reuses the already-fetched `/api/status` payload instead of hitting it twice.
- ~1300 lines of CSS appended to `styles.css` under the `.plh-*` namespace. Every value reads from the existing DESIGN.md custom properties — no new tokens.
- New `UsageView` at `server/stats_views.py:231`, registered in `__init__.py`. `AnalyticsManager` gains `get_top_playlists(limit)` and `get_recent_playlists(limit)`.
- Bumped manifest, `sw.js` `CACHE_VERSION`, and every `?v=` cache-buster → `3.3.0-rc1`. `make build` regenerated `styles.min.css` (+40 KB from the hub styles).
- All 17 existing `wizard.test.js` tests pass. Runtime-smoke-tested via a standalone headless-Chrome harness with fixture data: 5 shelves + 21 cards on Bundled, 3 request cards on Mine, zero console errors across tab switches.
- **Known gap:** not yet exercised against a live HA install. The feature is shipping as a pre-release specifically so opt-in testers can poke at it. Report issues on the release page.

## [3.2.0-rc40] - 2026-04-19

### Changed
- **Share card redesigned as a vinyl record** (DESIGN.md share-card Variant D). The old PNG used an off-brand purple gradient (`#0f0c29` → `#302b63`) that violated the DESIGN.md palette — purple is reserved for analytics + the steal power-up. Replaced with a navy base + pink/cyan radial glows, the Beatify wordmark in the top-left (`Beat` white, `ify` pink-to-cyan gradient), an optional gradient `🏆 WINNER` badge in the top-right for the rank-1 player, a **180px black vinyl disc** with concentric groove rings as the centerpiece, a pink→cyan gradient label at the center with the player's score in big 48px Outfit 900 + "PTS" below, the player's name + rounds-correct count on one line beneath the vinyl ("jkjk · 10/10"), the playlist in italic quotes ("Top 100 Power Ballads"), and a stats footer with cyan-highlighted numbers ("1 exact · 🔥1 streak · beatify.fun"). The whole render waits for `document.fonts.ready` before drawing so Outfit + Inter are used instead of falling back to system-ui.

### For contributors
- `generateVisualCard()` in `player-end.js` rewritten end-to-end — same 800×800 target, same emoji-grid parsing (stats extracted from "N/N correct · Streak: N" and "N Exact · N/N Bets" lines), same native share → download fallback. `emoji_grids` text output is unchanged; the Copy Text button still copies the old multiline format so text-only sharing keeps working.
- New Canvas techniques: `createRadialGradient` for the vinyl glow + grooves, concentric `ctx.arc + ctx.stroke` for the groove rings, specular highlight via a top-left-weighted radial gradient, per-span color + font mixing for the stats footer ("1" in cyan Outfit, "exact" in muted Inter).
- Winner badge is conditional on `playerLine.indexOf('👑') !== -1` — the server already marks the winner's grid with a crown emoji, so no new shareData fields needed.
- Regenerated `player.bundle.min.js` (89.0 KB, up from 87.4 KB — ~1.6 KB net increase for the vinyl rendering logic). Bumped manifest, sw.js `CACHE_VERSION`, and `?v=` cache-busters → `beatify-v3.2.0-rc40`. All 24 Vitest tests pass.
- Design artifacts: `~/.gstack/projects/mholzi-beatify/designs/share-card-20260419/preview.html` (4-variant mockup with annotations on the tradeoffs).

## [3.2.0-rc39] - 2026-04-19

### Fixed
- **Reveal cards were rendering at different widths.** The `.reveal-container--duel` class I added in rc36 inherited `align-items: center` from the base `.reveal-container`, which in a column flex lets each card size to its content. So the artist-reveal card read narrower than the fun-fact card, and the standings card shorter than both. Added a `--duel` rule mirroring the `--compact` variant (`align-items: stretch`, matching padding/gap), so every card-section on the reveal screen now has the same width.
- **Gameplay submission tracker was rendering 40px avatar circles instead of tiny dots.** `renderSubmissionTracker` emits a nested `.player-avatar` inside each `.player-indicator`, and my earlier arcade CSS hid `.player-name` + `.player-badge` but not `.player-avatar`. The legacy avatar sizing leaked through. Now `.arc-submission-dots .player-indicator > *` collapses every child so the parent is the sole 12px dot.
- **Submission strip no longer crowds the in-game leaderboard.** Removed `margin-top: auto` that was trying to push the strip to the bottom — with the leaderboard + admin control bar sitting below, it was forcing a weird gap. Strip now flows naturally below the bet/submit actions.

### Changed
- **Artist / movie challenge now reads as a "quiz card".** The `.arc-tiles` section gained a subtle cyan-tinted gradient background + thin cyan border + inner glow, so the challenge feels like a distinct element rather than tiles floating on the page background. The 3D tile buttons still pop because they have their own drop-shadow on top.

### For contributors
- 4 CSS rule additions/edits in `styles.css`; no JS, no HTML, no i18n changes. Regenerated `styles.min.css`. Bumped manifest + sw.js CACHE_VERSION + `?v=` cache-busters to rc39.

## [3.2.0-rc38] - 2026-04-19

### Changed
- **Hide the outer Beatify header on the learning-mode screens.** The post-QR onboarding tour and the transitional Ready screen have their own branding inside each view (step-progress header on the tour cards, massive wordmark hero on the Ready screen). The outer \`.player-header\` with its small wordmark was double-stacking on top, making the tour feel cramped and the Ready screen's hero wordmark fight the tiny one above it. `showView()` now toggles `body.is-learning-screen` when either `#tour-view` or `#ready-view` is active; a single CSS rule hides `.player-header` while that class is set. Lobby, game, reveal, and end screens are unaffected.

### For contributors
- 1-line behavior change in `player-utils.js`'s `showView()` plus a 1-rule CSS addition. No JS API changes.
- Connection indicator (inside `.player-header`) is also hidden on the tour/ready screens — acceptable because the tour is client-side-only until the final `player_onboarded` WebSocket message, and if that fails the existing reconnect flow lifts `showConnectionLostView` regardless of the indicator.
- Regenerated `player.bundle.min.js` (87.4 KB). Bumped manifest, sw.js `CACHE_VERSION`, and `?v=` cache-busters → `beatify-v3.2.0-rc38`.

## [3.2.0-rc37] - 2026-04-19

### Changed
- **Gameplay screen redesigned arcade-style (Variant D).** The active-round view swaps from a vertical stack of card-sections (sticky header · album · submission tracker · artist challenge · movie challenge · year selector · leaderboard) to a Kahoot/Jackbox-style layout with the year-guess as the hero. New top-to-bottom order: a three-up arcade header (pulse-orb album · Round N of M · neon timer circle) · optional chip row (steal unlocked · closest-wins · intro · final) · massive 128px year number (clamps down on narrow phones) · compact slider row with round − / + buttons · artist/movie challenges as 2×2 tappable tiles with drop-shadow 3D feel · optional "No bonus this round — nail the year" dashed filler · bet (compact) + submit (gradient pink 3D button) in a bottom row · full-width steal button when unlocked · submission dots at the very bottom.
- **Submit flow now transforms the screen instead of hiding buttons.** After a player submits, the year turns green (`year-xxl--locked`), the slider locks (55% opacity + green thumb), a green "✓ Locked in · waiting for N more" banner appears above the duel, the bet button freezes on its current state, and the submit button morphs into a ghost "Waiting for others" with a cyan pulse dot. Everything stays visible — no layout reflow, no mystery disappearances.
- **Timer turns red + pulses at ≤ 10 seconds.** The neon circle flips from pink to red with an 0.8s scale pulse (honors `prefers-reduced-motion`). Old digit-level timer-critical classes retained for compatibility.
- **All chip-row badges collapse to a single row** above the year. Wrapper auto-hides when every chip is hidden — no empty margin band on default rounds.
- **No-bonus rounds get a copy nudge** — dashed "🎵 No bonus this round — nail the year" filler preserves layout height and gives the empty space a purpose.

### For contributors
- `player.html` reveal section rewritten in place. Preserved IDs so existing JS paths continue to work: `album-cover`, `current-round`, `total-rounds`, `timer`, `year-slider`, `year-decrement`, `year-increment`, `selected-year`, `bet-toggle` (with `bet-icon` + `bet-label` children), `submit-btn`, `steal-btn`, `submitted-confirmation` (kept as a hidden residual node), `artist-options`, `artist-challenge-container`, `movie-options`, `movie-challenge-container`, `submission-tracker`, `submitted-players`, `intro-badge`, `closest-wins-badge`, `last-round-banner`, `steal-indicator`, `game-difficulty-badge`, `game-leaderboard`, `intro-splash`. New IDs: `arc-pulse-orb`, `timer-neon`, `arc-chip-row`, `year-display-arc`, `submitted-banner`, `submitted-banner-text`, `no-bonus-filler`, `arc-submission-count`.
- `player-game.js`: `updateGameView` now calls two new helpers — `syncArcChipRow()` (hides the chip-row wrapper when every child chip is hidden) and `syncNoBonusFiller(data)` (shows the filler when neither challenge is active). `renderSubmissionTracker` now populates `#arc-submission-count` with "N of M submitted" / "All in" and updates the submitted-banner text with the remaining count. `handleSubmitAck` + `resetSubmissionState` extended to toggle `.year-xxl--locked`, `.slider-arcade--locked`, `.submit-arc--waiting`, the submitted banner, and the bet button's disabled state. `startCountdown` toggles `.timer-neon--warn` at ≤ 10s. `showStealUI` / `hideStealUI` both call `syncArcChipRow` so the wrapper tracks steal state live.
- `styles.css` (+~460 lines) — namespaced `.arc-header`, `.arc-pulse-orb`, `.arc-round-center`, `.timer-neon`, `.arc-chip-row`, `.arc-chip--*`, `.year-xxl`, `.submitted-banner`, `.slider-arcade*`, `.slider-btn-year`, `.year-slider-arcade` (with `::-webkit-slider-thumb` + `::-moz-range-thumb`), `.arc-tiles`, `.arc-tiles-grid`, `.bonus-filler`, `.arc-actions`, `.bet-arc`, `.submit-arc`, `.steal-btn-full`, `.arc-submission-strip`. All motion gated by `prefers-reduced-motion: reduce`. Existing `.artist-option-btn` / `.movie-option-btn` classes are restyled inside `.arc-tiles-grid` so the JS that emits those elements keeps working unchanged.
- i18n: new keys `game.betShort`, `game.noBonusThisRound`, `game.lockedIn`, `game.lockedInWaitingCount`, `game.lockedInAllSubmitted`, `game.waitingForOthers`, `game.allSubmitted` across all 5 locales.
- Regenerated `player.bundle.min.js` (87.3 KB). Bumped manifest, sw.js `CACHE_VERSION`, and `?v=` cache-busters → `beatify-v3.2.0-rc37`. All 24 Vitest tests pass · all 5 locale JSONs valid · build clean.
- Design spec: `~/.gstack/projects/mholzi-beatify/designs/gameplay-20260419/preview-d-full.html` — 4 states covered (active · submitted-waiting · steal modal · no-bonus+urgency). Open questions from the spec left open: full-width vs. compact steal button (chose full-width as spec recommends); movie+artist-both-active — stacked as two separate tile grids (arc-tiles sections are independent); intro round splash unchanged.

## [3.2.0-rc36] - 2026-04-19

### Changed
- **Round-reveal screen redesigned around the Guess Duel.** The old stack of card-sections (song hero, year-was, personal result, all guesses, leaderboard, round analytics) is replaced by a cleaner hierarchy: compact song strip at top, optional chip row (bet / streak / other mode indicators), the duel itself (your guess × gap-count × correct year, with the emotion label above), a single "You earned · +N pts" score row, then the conditional cards (artist challenge · movie challenge · fun fact) and a compact standings list. The emotional peak is the duel — your number next to the correct number, separated by the "× N years" delta. Same data as before, but told as a comparison instead of a report.
- **Full points breakdown moved into a bottom-sheet popup.** The main screen shows only the final number (e.g. `+120`). Tap the ⓘ beside it and a sheet slides up with base score, speed bonus, streak bonus, artist/movie/intro bonuses, the bet multiplier, and the total. Keeps the main screen clean; preserves every data point for players who want the math.
- **Round analytics moved into a second bottom-sheet popup.** Song difficulty (stars + "only N% guess it right"), avg guess, closest player, fastest submit time, play-count across all Beatify games, and furthest-off list. Opened by the ⓘ in the header next to the difficulty badge. The section no longer occupies vertical space on the main screen unless the player asks for it.
- **Bottom sheets use a reusable component** — slide-up animation, swipe-handle, ✕ close button, tap-outside-to-dismiss, Escape-to-close. Animation honors `prefers-reduced-motion: reduce`. Standards-compliant `role="dialog" aria-modal="true"` + focus moves to the close button on open.

### For contributors
- `player-reveal.js`: added `renderDuel`, `renderChipRow`, `renderScoreRow`, `renderPointsBreakdown`, `renderRoundStatsSheet`, `computeTotalPoints`, plus `setupRevealSheets` (exported, wired once from `initAll` in `player-core.js`). `updateRevealView` now stashes context on `state.lastRevealContext` so the sheets can lazily render when opened. The old `renderPersonalResult` and `renderPlayerResultCards` are no longer called for the reveal view (left in the file for potential reuse; can be removed once confirmed no other code path hits them).
- `showRevealEmotion` now detects the new `.duel-emotion` element and writes just the main phrase (no subtitle) — the duel's gap number already communicates "N years off" so the subtitle is redundant. Falls back to the legacy two-line rendering if the element keeps the old class.
- `player.html`: reveal-view rewritten. New elements: `#duel-your-year`, `#duel-gap-count`, `#duel-gap-unit`, `#reveal-chip-row`, `#reveal-total-pts`, `#score-row-subtitle`, `#points-breakdown-btn`, `#round-stats-btn`. Two new bottom-sheet modals at the body tail: `#points-breakdown-sheet` and `#round-stats-sheet`. Legacy `#song-difficulty`, `#round-analytics`, `#round-analytics-content`, `#reveal-leaderboard-summary` kept as hidden placeholders so any residual DOM-query in `player-reveal.js` doesn't null-dereference.
- `styles.css`: ~400 lines added under a clear "Round-reveal v2" section. All class names namespaced — `.reveal-header-v2`, `.song-strip*`, `.chip-row`, `.duel*`, `.score-row*`, `.sheet*`, `.breakdown*`, `.stats-grid`, `.stats-card`, `.difficulty-visual`, `.furthest-list`. The legacy `.result-card`, `.personal-result-section`, `.reveal-results-grid`, `.reveal-year-section` styles are still shipped because some are shared with end-view and dashboard views (kept for safety until future grep-and-clean pass).
- i18n: new `reveal.duel.*`, `reveal.chip.*`, `reveal.breakdown.*`, `reveal.stats.*`, plus `reveal.unknownSong` / `reveal.unknownArtist`. 26 new keys × 5 locales. Existing `reveal.emotions.*`, `reveal.exact`, `reveal.yearOff`, `reveal.yearsOff`, `reveal.noSubmission` all reused.
- Regenerated `player.bundle.min.js` (85.7 KB). Bumped manifest, sw.js `CACHE_VERSION`, and `?v=` cache-busters → `beatify-v3.2.0-rc36`.
- Design mockups (4-variant exploration + final Variant B full spec with popups) at `~/.gstack/projects/mholzi-beatify/designs/round-reveal-20260419/`.

## [3.2.0-rc35] - 2026-04-19

### Changed
- **Player lobby now uses the Jackbox-style tile grid.** The "Players in Lobby" section switches from flat chip-style cards to the same tile grid admin's home-view uses (rc27). Each player renders as a square tile with a big initial letter in Outfit 900, name below, colored gradient + neon glow, and a corner marker identifying their role. Host wears the pink "leader" variant with a 👑 crown at top-right; guests cycle cyan → green → orange → dim-cyan in join order so a mixed lobby reads as individual players at a glance; the current player gets a cyan "YOU" chip in the same top-right slot as the crown (they never collide — `is_admin` resolves to crown first, non-host-me resolves to chip, admin-viewing-themselves shows crown only). The 🎮 icon next to "Game Lobby" is gone for a cleaner header. Disconnected players dim to 50% with a small "away" badge pinned at the bottom of the tile. New-join animation survives the pattern change.
- CSS additions are namespaced under `.player-tile`, `.player-tile--c2/c3/c4/host`, `.player-tile-initial`, `.player-tile-name`, `.player-tile-crown`, `.player-tile-you-chip`, `.player-tile-away` — parallel to admin's `.home-player-tile*` so the two grids stay easy to diff.

### For contributors
- `renderPlayerList()` in `player-lobby.js` now pre-computes a `variantMap` (name → `host`/`c1`/`c2`/`c3`/`c4`) from the sorted player list in a single pass, then the per-tile renderer looks up the variant. This keeps the virtual-scrolling API unchanged (single-arg renderer) while preserving join-order color stability.
- The legacy `.player-card` / `.player-cards-grid` / `.you-badge` / `.away-badge` CSS is still shipped because it's used by `#reveal-results-cards` (All Guesses reveal panel) and the `#reveal-leaderboard-list`. Only the lobby's container class changed (`player-cards-grid` → `player-tiles-grid`).
- Regenerated `player.bundle.min.js` (86.5 KB) and `styles.min.css`. Bumped manifest, sw.js `CACHE_VERSION`, and `?v=` cache-busters → `beatify-v3.2.0-rc35`.
- Mockup + 3-variant iteration preserved at `~/.gstack/projects/mholzi-beatify/designs/player-lobby-tiles-20260419/preview.html`.

## [3.2.0-rc34] - 2026-04-19

### Fixed
- **"End" button stuck showing "ENDING…" after a rematch.** The initial game ended fine, but after clicking Rematch and playing a second round, tapping End changed the label to "ENDING…" and froze — the button was actually disabled from the previous game's end action. Root cause: `handleEndGame()` disables the button and swaps its label on click, but `updateControlBarState()` (which runs on every phase transition) only reset the Stop and Next buttons, never the End button. So the stale `disabled=true` + "ENDING…" label persisted across `hideAdminControlBar()` → rematch → `showAdminControlBar()`, and the next click bounced off a dead button. Now `updateControlBarState` also resets `end-game-btn` on any PLAYING or REVEAL transition — every new round's admin bar starts with a clickable End button under its proper `admin.end` label.

## [3.2.0-rc33] - 2026-04-19

### Fixed
- **`connectWebSocket(newName)` silently no-ops when a WS is already open under a different name.** The guard in `player-core.js` was blanket — any call with a live WS returned early. That meant if a user's session was restored via cookie and they later tried to rejoin under a new name (happens in admin-handoff and leave-then-rejoin flows), the client flipped `state.playerName` locally but never sent a `join` to the server. The server kept the old identity forever, and the player was invisible to themselves in the lobby. Now the guard is smarter: same-name call still no-ops (correct), but a different-name call sends `leave` (for non-admin), closes the old WS, clears the session cookie, and opens a fresh connection with the new name. Admin identity is preserved on close (admin can't `leave`, so we skip that step). Caught during live browser simulation of rc32 onboarding.

## [3.2.0-rc32] - 2026-04-19

### Fixed
- **Player onboarding tour, ready screen, and lobby were rendering on top of each other.** Caught during live browser simulation: after a new player completed the 4-card tour, all three views stacked simultaneously instead of transitioning. Root cause: `tour-view` and `ready-view` weren't in `player-utils.js`'s `allViews` array, so `showView()` didn't add `hidden` to them when switching to another view. They stayed `display: flex` while the lobby also showed. Added both to the array. `showView('lobby-view')` now correctly hides the tour and ready overlays.
- **Tour "Next" button lost its `data-i18n` binding after the first render.** `renderCard()` overwrote the button's `innerHTML` with a plain span. If the admin switched game language mid-tour, the button's label stayed stale because `BeatifyI18n.initPageTranslations()` had nothing to retranslate. The replacement span now carries `data-i18n="onboarding.nextBtn"` (or `onboarding.letsPlay` on the final card) so language changes propagate.
- **`aria-valuenow` on the tour progress bar was static at `1` for the whole tour.** Screen readers announced "Step 1 of 4" through every card. Now updates in `renderProgress()` alongside the step-count text.

### For contributors
- Live browser simulation found one unrelated pre-existing bug worth flagging for a future fix: when a returning player tries to join under a new name after `connectWithSession` already restored their session, `connectWebSocket(newName)` silently returns early (WS guard) so the name change never reaches the server. Out of scope for this fix but tracked.
- Regenerated `player.bundle.min.js` (85.8 KB). Bumped `?v=` cache-busters in `player.html` (JS) and `admin.html`, and SW `CACHE_VERSION` → `beatify-v3.2.0-rc32`. Manifest bumped to rc32 (rc31 shipped with manifest still on rc30 — corrected here).

## [3.2.0-rc31] - 2026-04-19

### Changed
- **Player end-of-game podium redesigned as a hero-winner poster.** The player-screen end view (`player.html` → end-view) no longer uses the generic gold/silver/bronze three-column stands. The #1 player is now the layout: their name rendered at 40–64px (clamped for long names) in Outfit 900 with the pink→cyan wordmark gradient from DESIGN.md, their score in cyan with the brand glow treatment, framed by a pink-bordered hero card with a soft pink-cyan background wash and `0 0 40px rgba(255,45,106,0.18)` glow. #2 and #3 demote to compact chips in a two-column grid below (medal + name + score), so the winner moment actually feels like a moment instead of fighting the rest of the page for attention.
- **"Your Result" card gets a matching pink-leaning gradient treatment** with a 28px pink glow, and the rank number bumps up to `--font-size-4xl` in Outfit 900 for a stronger personal-result read. Stat values (best streak, rounds, bets) switch to Outfit 800 to match the hero type system.
- **DOM is unchanged.** Same `.podium` markup in `player.html:503-522`; the restyle is purely CSS under `body.theme-dark`, so existing JS bindings in `player-end.js` (`#podium-{N}-name`, `#podium-{N}-score`, `.hidden` slot toggling for 1/2-player games) keep working without touching `updateEndView()`. Dashboard.html uses a separate `.dashboard-podium` class and is unaffected.
- **Graceful collapse for short games.** If a 1- or 2-player game hides `.podium-2`, `.podium-3` promotes to the `second` grid area so it doesn't look orphaned on the right.
- Regenerated `styles.min.css` (180.4 KB). Bumped `?v=` cache-buster in `player.html` (1.8.0 → 1.9.0) and SW `CACHE_VERSION` → `beatify-v3.2.0-rc31`.
- Design artifacts (as-is snapshot, 3 explored variants, comparison board, rendered QA) live at `~/.gstack/projects/mholzi-beatify/designs/end-game-podium-20260419/`.

## [3.2.0-rc30] - 2026-04-19

### Added
- **Player onboarding v2 — four-card tour teaches the game before the host starts.** New players who scan the QR code no longer land on a bare lobby with a collapsed "How to Play" accordion most of them ignore. Instead they drop into a swipeable 4-card tour that teaches the core mechanics in the order they'll encounter them: guess the year (slider preview with animated cyan year glow), double-or-nothing bet (shows `12 × 2 = 24` neon-green reward), steal an answer (cyan target picker), guess the artist (2×2 bonus grid matching the in-game component). Each card has explicit Skip + Next buttons, a 4-segment gradient progress header that reuses the admin first-run wizard pattern (`.wiz-progress`), and auto-advances after 4 seconds unless tapped. Final card reads "Let's play →" to mark the transition. See DESIGN.md § "Player onboarding — post-QR education" for the full spec.
- **Ready screen with waiting pulse.** After the tour (or a skip), players see a branded Beatify wordmark + "You're in, {name}!" + animated cyan waiting pulse + live player count meta line ("4 players in lobby · Normal difficulty") for ~1.4s before the lobby takes over. This is the Showtime moment between tour and lobby.
- **"Replay the tour" link in the lobby.** Pink dashed-border button replaces the old collapsed "How to Play" accordion. Re-enters the 4 cards as a no-pressure refresher — no server ping, no re-flag write.
- **Host visibility gate — admins see players still on tour as dashed tiles with a cyan TOUR badge.** Host-side player grid (home-view) renders LEARNING players with a dashed outline, 72% opacity, and a cyan "TOUR" badge in the top-right corner. An amber warning banner above the Start button reads "⚠️ N player(s) still learning the rules". The Start button stays clickable (no hard-disable, per DESIGN.md) but fires a confirm modal — "N player is still learning the rules. Start anyway?" — to prevent accidental starts. Other players never see the TOUR badge on peers; peer pressure lives on the host alone.
- **Server-side `onboarded` flag on `PlayerSession`.** New bool field (defaults to False) that flips True when the client sends `player_onboarded`. Included in the broadcast `players` payload so the host can render LEARNING state in real time. Persists across reconnects and rematches — if you already did the tour, you won't redo it. Client-side localStorage (`beatify_onboarded_v2`) is the authoritative "don't show again" flag for returning players; server is the authoritative host-view signal.
- **New WebSocket message `player_onboarded`.** Idempotent: re-sending for an already-onboarded player is a no-op. Dispatched via the existing `_message_handlers` registry in `websocket.py`; handler in `ws_handlers.py` broadcasts state on flip.
- **i18n keys across all 5 locales.** New `onboarding.*` namespace (26 keys) covers the full tour, ready screen, replay link, warning banner, and confirm modal. Translations hand-written for en / de / es / fr / nl; each caption is ≤8 words to match the DESIGN.md spec.

### Changed
- **The old collapsed "How to Play" accordion in the player lobby is gone.** Replaced by the new tour + "Replay the tour" link. The 4 i18n keys `lobby.howToPlayStep1-4` are kept in place (still shipped in each locale) in case anything else references them, but no UI surface reads them anymore.

### For contributors
- New module: `custom_components/beatify/www/js/player-tour.js` (ES module, imported by `player-core.js`). Exports `shouldShowTour`, `startTour`, `replayTour`, `forceExit`, `setupTour`, `updateReadyCount`, `isActive`. Tour state is module-local; `setupTour()` is wired once from `initAll()`. Returning-player short-circuit: if `localStorage.beatify_onboarded_v2 === '1'` but the server hasn't heard yet, the check function sends `player_onboarded` inline and skips the tour — keeps the two sides in sync.
- Routing change in `player-core.js`: LOBBY phase handler now consults `shouldShowTour(currentPlayer)` before deciding between `tour-view` and `lobby-view`. PLAYING phase handler calls `forceExit()` if the tour was still active when the game started — avoids a dead tour screen when the host starts early.
- `PlayerRegistry.get_players_state()` now includes `onboarded` in the per-player dict. Admin and player clients receive the same list; filtering (admin sees TOUR badges, players don't) is done client-side.
- Styles added at the tail of `styles.css` (~400 lines) — all namespaced under `.tour-*`, `.ready-*`, `.replay-tour-link`, `.home-player-tile--learning`, `.home-player-tile-tour`, `.home-learning-warning`. All animations gated behind `prefers-reduced-motion: reduce`.
- Regenerated `admin.min.js` (71.5 KB), `player.bundle.min.js` (85.6 KB, up from ~83 KB before the tour module), `styles.min.css` (177.1 KB). Bumped `?v=` cache-busters in `player.html` (1.7.0 → 1.8.0 CSS, rc29 → rc30 JS) and `admin.html`, and SW `CACHE_VERSION` → `beatify-v3.2.0-rc30`.
- Design artifacts for the mockup + spec review round live at `~/.gstack/projects/mholzi-beatify/designs/player-onboarding-20260418/preview.html`.

## [3.2.0-rc29] - 2026-04-18

### Fixed
- **Admin redirect to `/play` after Start game asked for the name again.** The identity wasn't handed over — three compounding issues:
  1. **Admin-side cookie couldn't survive HTTPS.** `admin.js` set `beatify_session` with `path=/` and **no `Secure` flag**. Over Nabu Casa's HTTPS tunnel the cookie was silently rejected, and the path differed from `player-core.js`'s `path=/beatify`. Now matches player-core exactly — `path=/beatify; SameSite=Strict; Secure` on HTTPS.
  2. **Fresh name-based join raced with the server's disconnect event.** When `/play` loaded it called `connectWebSocket(name)` which sent a **new** `{type:'join', name, is_admin:true}`. If admin.js's WS disconnect event hadn't been processed server-side yet, [player_registry.add_player:101](custom_components/beatify/game/player_registry.py:101) returned `ERR_NAME_TAKEN` (the existing player was still flagged `connected=True`). Fixed by preferring `connectWithSession()` — which sends `{type:'reconnect', session_id}` and matches the player by session regardless of disconnect timing.
  3. **Session wasn't reliably available on `/play`.** Even with the cookie, timing edges still bit us. `handleSwitchToPlayerView` now also stores the session in `sessionStorage` AND appends it as a `?session=<id>` URL param; `player-core.js initAll` restores the cookie from either source before deciding how to connect.
  Also: gated the auto-redirect at LOBBY → PLAYING on `adminSessionId` being set (not just `adminPlayerName`) so we never redirect before `join_ack` has arrived with the session.

Regenerated `admin.min.js` + `player.bundle.min.js` (was last bundled Apr 18 12:56 — 3 rc's behind). Bumped `?v=` in `admin.html` and `player.html` + SW `CACHE_VERSION` to `beatify-v3.2.0-rc29`.

## [3.2.0-rc28] - 2026-04-18

### Fixed
- **Spiel starten / Start game button did nothing on click.** `startGameplay()` looked up `#start-gameplay-btn` — a legacy lobby button deleted in rc25. The null-check on line 1863 instantly returned, so no WS `start_game` or REST fallback ever fired. Rewired the function to target `#home-start-game` (the actual home-view button) and made the button-state handling tolerant of the button not being present.

### Changed
- **More breathing room above the player tiles.** Added `margin-top: var(--space-lg)` to `.home-players` so the tile grid sits away from the "N playlist requests" pill / meta line above it.

## [3.2.0-rc27] - 2026-04-18

### Changed
- **Home-view player chips → Jackbox-style tile grid.** Chose Option B from the design mockup: each joined player renders as a square color-block tile (initial + name), 84 px min-width in a `repeat(auto-fill, minmax(84px, 1fr))` grid. The host always wears the pink-primary variant with a 👑 crown badge (DESIGN.md "leader highlights"); guests cycle through the brand neon palette in join order — cyan → green (`--color-success-neon`) → orange (`--color-warning-alt`) → dim cyan, then wrap. Each tile gets a gradient background + colored border + matching glow so a mixed lobby reads as individual players at a glance, not an anonymous chip row. Empty state stays as a single dashed full-width pill. Ships with regenerated `admin.min.js` + `styles.min.css`, bumped `?v=` cache-busters in `admin.html`, and SW `CACHE_VERSION` → `beatify-v3.2.0-rc27`.

## [3.2.0-rc26] - 2026-04-18

### Fixed
- **CRITICAL: browsers were still running rc21 JavaScript.** Every release since rc22 (the "Join as player → No active game found" fix, auto-switch to player view, admin chip, Revanche returning to home-view, legacy lobby removal) shipped source-only changes — but three layers conspired to freeze the browser on rc21:
  1. `admin.min.js` hadn't been regenerated since Apr 18 12:56, so the bundle the browser actually loads was pre-rc22. Source-to-minified gap was 4 rc's wide.
  2. `<script src="…admin.min.js?v=3.2.0-rc21">` — the cache-buster query string in `admin.html` hadn't been bumped either, so even after the file changed, browsers kept the cached version.
  3. `sw.js` `CACHE_VERSION = 'beatify-v3.2.0-rc21'` — the service worker was also frozen, serving old assets from its own cache and never invalidating.
  Regenerated `admin.min.js` and `styles.min.css` from current sources, bumped every `?v=` query in `admin.html` to rc26, and bumped `CACHE_VERSION` to `beatify-v3.2.0-rc26`. Users will now actually pick up the rc22-rc25 fixes on their next load.
- **`<strong>` tag rendered literally in the "Request new playlist" note.** `admin.playlistCriteria` embedded raw HTML, but `initPageTranslations()` uses `textContent` so the markup showed as plain text ("&lt;strong&gt;Hinweis:&lt;/strong&gt; …"). Split into `playlistCriteriaLabel` + `playlistCriteriaBody` across de/en/es/fr/nl and wrapped in real `<strong>` + `<span>` elements in `admin.html`.

## [3.2.0-rc25] - 2026-04-18

### Removed
- **Legacy admin lobby dropped.** The pre-rc12 `#lobby-section` + `#existing-game-section` markup and all associated rendering logic have been deleted. After rc24 made the home-view the canonical LOBBY landing for every admin flow (initial creation + Revanche + reload), the legacy section had no reachable call path. Total: ~376 lines removed across `admin.html`, `admin.js`, `styles.css`.
  - `showLobbyView` is now a thin delegate to `BeatifyHome.renderSession` (keeps the WS-disconnect REST-polling fallback so home-view chips stay fresh).
  - Dead functions deleted: `showExistingGameView`, `rejoinGame`.
  - Dead event wiring removed: `#rejoin-game`, `#end-game-existing`, `#start-gameplay-btn`, `#participate-btn`.
  - `setupQRModal()` stopped binding `#admin-qr-container` (gone) and is now called once at init instead of on every LOBBY state push — fixes an incidental leak that attached a new document-level escape listener per WS update.

### Kept
- **Shared with `player.html`:** `.lobby-container`, `.lobby-container--compact`, `.lobby-header-compact`, `.lobby-actions`, `.lobby-actions--sticky`, `.stat-badge-bar`, `.qr-section`, `.qr-section--compact`. These CSS rules stay — they dress the player-page lobby.

## [3.2.0-rc24] - 2026-04-18

### Fixed
- **Revanche landed on the legacy admin lobby instead of the home-view.** The LOBBY → PLAYING transition calls `BeatifyHome.exit()` to drop `home-mode`, but there was no symmetric re-entry when a rematch created a new LOBBY. `showLobbyView`'s home-mode gate therefore failed and rendered `#lobby-section` (the pre-rc12 inline form) instead of the home-view. `handleAdminStateUpdate` now calls `BeatifyHome.enter()` whenever state comes back as LOBBY and `home-mode` isn't set — so Revanche drops the admin back on the QR + player chips, matching the original post-wizard landing. Restart still reopens the wizard (intentional: Restart = fresh incl. new playlist selection).
- **Wizard Step 4 difficulty chips didn't translate.** `DIFFICULTIES` in `wizard.js` pointed its labels at `wizard.step3.easy/normal/hard` — but difficulty is a Step 4 feature and those keys only exist under `wizard.step4` in all 5 locales. Non-English users always saw the English fallbacks ("Easy / Normal / Hard"). One-line fix: `step3` → `step4`.

### Changed
- **"Join as player" CTA oversized.** Vertical padding `md` → `lg`, font-size `base` → `xl` + weight 700, radius `xl`, glow pushed 40 → 48 px at 30% alpha, icon 18 → 26 px with thicker stroke. The single most important action on the home-view now reads as such.

## [3.2.0-rc23] - 2026-04-18

### Changed
- **Admin who joined as player auto-flips to the player UI on PLAYING.** Previously, after "Join as player" → Start game, the admin still saw the admin-playing view (blurred art, countdown, control bar) and had to click "Player View →" to actually play. Now `handleAdminStateUpdate` detects `adminPlayerName` at the LOBBY → PLAYING transition and calls `handleSwitchToPlayerView()` automatically. The admin still retains control via the slim admin-control-bar baked into `player.html`.
- **Home-view player chips made prominent; admin gets pink "leader" treatment.** Chip padding bumped 4/10 → 8/14, font-size `xs` → `base`, border `1px/40%` → `1.5px/55%`, added soft cyan box-shadow. New `.home-player-chip--admin` modifier renders the host with pink primary accent + `--glow-primary` + 👑 (reuses the existing `.admin-badge` pattern). Row gap and max-width bumped to accommodate the bigger chips. Follows DESIGN.md: pink reserved for "leader highlights, primary CTAs".
- **Removed `+10s` and `Lights` buttons from the admin control bar.** The bar now matches `player.html`'s slim variant (Stop / Down / Up / Skip / End). Orphan `adminSeekForward()` handler deleted along with the event wiring.

## [3.2.0-rc22] - 2026-04-18

### Fixed
- **Wizard descriptions didn't translate on language change.** The `_t()` helper in `wizard.js` called `window.BeatifyI18n.translate()` — a method that doesn't exist on the i18n module (it only exports `t()`). So every dynamically-rendered description (game-mode hints on Step 4, difficulty hint, Party Lights desc, TTS announcement desc on Step 5) silently fell through to the English fallback regardless of the selected language. The language-switch handler was already re-rendering; it just couldn't reach the new strings. One-character fix: `translate` → `t`.
- **"Join as player" on home-view could error with "No active game found".** `handleAdminJoin`'s home-mode fast-path required `adminWs.readyState === OPEN`. When the socket was mid-reconnect (fresh load race, transient disconnect), the flow fell through to the legacy `/beatify/play` redirect branch — which errored with `alert("No active game found")` when `currentGame.game_id` was stale, and in the good case navigated away from the home-view (violating the rc18 promise). Now in home-mode we never fall through: if the WS isn't open, we kick `connectAdminWebSocket()`, poll for OPEN (≤5 s), then send the join. On timeout, a clearer `admin.home.wsReconnecting` message replaces the misleading "No active game found" alert. Added the new i18n key across de/en/es/fr/nl.

## [3.2.0-rc21] - 2026-04-18

### Fixed
- **Playing-phase year + fun-fact spoiler for admin-players.** The guard in `showAdminPlayingView` only checked the cached `isPlaying` flag, which is briefly `false` on WS reconnect or before `join_ack` races a `state` broadcast. During that window the admin-only year (`📅 1984`) and fun fact rendered for the current round while the countdown was still ticking. Now the guard also inspects the incoming player list — if anyone is flagged `is_admin`, the spoiler is hidden regardless of the cached flag.
- **Missing `reveal.soClose` i18n key.** The reveal emotion summary ("avg guess within 3 years") rendered the literal key `reveal.soClose` instead of the localized string. Added to all 5 locales: So close! / So knapp! / ¡Muy cerca! / Si près ! / Heel dichtbij!.
- **Version drift in admin footer.** `server/base.py` `_VERSION` was pinned at `3.2.0-rc8` while `manifest.json` advanced to rc20, so the admin footer and HA integration status showed the wrong version. Bumped `_VERSION` alongside the manifest. The `version-bump.yml` workflow still pointed at the old `views.py` path (from before `_VERSION` moved to `base.py`), so future releases drifted silently — workflow updated to target `base.py`.
- **Game-Over podium rendered empty 2nd and 3rd slots** for single-player / two-player games, showing "---" placeholders with medals. Now `player-end.js` toggles `.hidden` on `.podium-place.podium-N` when no player occupies rank `N`.

## [3.2.0-rc20] - 2026-04-18

### Fixed
- **Home-view overlapped the admin-playing UI** after LOBBY → PLAYING transition. `body.home-mode` stayed on and `#home-view` never hid, so the QR + "Waiting for guests…" stacked on top of `#admin-playing-section` + `#admin-control-bar`. Now `handleAdminStateUpdate` calls `BeatifyHome.exit()` for any phase that isn't LOBBY.
- **Start game with zero players was allowed.** Clicking Start game on home-view with an empty player list cheerfully transitioned the server to PLAYING with nobody to answer. Now the click is blocked with a clear prompt (all 5 locales) telling the admin to join or have a guest scan the QR first.

## [3.2.0-rc19] - 2026-04-18

### Changed
- **Join as player button moved above the Back / Start game row.** Now a full-width prominent CTA inside the home-stage column, sitting right above the lower CTA bar. Previously it was wedged into the CTA bar itself; the new placement makes the "join before starting" step unmissable without crowding the back/start chrome.

## [3.2.0-rc18] - 2026-04-18

### Changed
- **Admin stays on home-view after "Join as player"** instead of redirecting to the legacy player lobby. The existing admin WebSocket (already authenticated via `admin_connect`) now sends `{type:'join', name, is_admin:true}` when the admin enters their name in home-mode. The server adds the same socket to `game_state.players`, the state broadcast loops back through `handleAdminStateUpdate` → `showLobbyView` → `BeatifyHome.renderSession`, and the admin's name appears in the home-view player chips without leaving the new UI. Legacy redirect path (#653) is preserved for non-home-view contexts (e.g. rematch).

## [3.2.0-rc17] - 2026-04-18

### Changed
- **Home-view CTA bar reshuffled** around the actual admin flow:
  - **End game is hidden while the LOBBY is live.** Ending a session nobody joined isn't a meaningful admin action; it now only surfaces for PLAYING (and other mid-game phases).
  - **Print QR button removed.** The QR is already tap-to-enlarge; dedicated print felt like noise.
  - **Join as player promoted to the CTA bar** as a primary-style button, shown until the admin has registered. While visible, Start game demotes to a ghost button so the eye lands on Join first. This enforces the correct flow: admins must join before starting.

## [3.2.0-rc16] - 2026-04-18

### Fixed
- **Wizard Step 4 "Ansagesprache" didn't switch the UI language.** Picking Deutsch / Español / Français / Nederlands only updated `chosenLanguage` in wizard state — no call to `BeatifyI18n.setLanguage()`. The UI stayed in English for the rest of the wizard and only actually switched on the next page load. Now the chip click fetches the locale file and re-renders translations immediately.

## [3.2.0-rc15] - 2026-04-18

### Fixed
- **Home-view auto-start was STILL broken after rc13** — verified live against the deployed instance. Three root causes:
  - `startGame()` bailed in home-mode because the legacy `#start-game` button stays `disabled` (nothing in home-mode clicks it to enable). Added a `body.home-mode` bypass so programmatic calls from the home-view don't trip the legacy in-flight guard.
  - `renderPlaylists()` reset `selectedPlaylists = []` on every `loadStatus()` without restoring from `localStorage`. Added a localStorage-restore pass mirroring the existing `STORAGE_LAST_PLAYER` flow in `renderMediaPlayers()`.
  - Wizard Done summary showed "unnamed room" for Sonos speakers whose `entity_id` is `media_player.unnamed_room` but whose `friendly_name` is the real room ("Esszimmer"). Now prefers `friendly_name` from `/api/status` and falls back to the entity-id strip.

## [3.2.0-rc14] - 2026-04-18

### Fixed
- **Static files served with 31-day `Cache-Control: max-age=2678400`** — combined with HACS updates that don't always touch every file, users ended up with `admin.html` pointing at `?v=3.2.0-rcN` while the browser held onto a month-old `admin.min.js` under that same URL. Flipped `cache_headers=False` on the `/beatify/static/` route so the browser revalidates via ETag / Last-Modified on every load and picks up fresh bytes the moment the file on disk changes.

## [3.2.0-rc13] - 2026-04-18

### Added
- **Dynamic difficulty hint on wizard Step 4** — picking Easy / Normal / Hard now shows the exact point distribution under the pills (mirrors `DIFFICULTY_SCORING` in `const.py`). All 5 locales updated.
- **Back button on wizard Done step** — was hidden on Step 6 only; now visible on all steps after Step 1.
- **+ Request new playlist** CTA on wizard Step 3, opens the existing `#request-modal` form (lifted above the wizard overlay via z-index).

### Changed
- **Service line on Done summary** now reads "Apple Music" instead of `apple_music` (looked up from the PROVIDERS array, not a generic underscore-strip).
- **Home-view "Edit setup" relabelled to "Back"** for consistency with the wizard's Back button (Zurück / Atrás / Retour / Terug).
- Removed the duplicate "+ Request new playlist" button from the home-view requests modal footer (single entry-point now lives on wizard Step 3).

### Fixed
- **Home-view auto-start was broken** — `startGame()` bailed out because the legacy `#start-game` button was missing/disabled, and `selectedPlaylists` was never hydrated from the wizard's localStorage. Result: no QR, no join URL, no Cast-to-TV link, no Join-as-player button, and "Spiel starten" was a no-op. New `BeatifyHome.hydrateFromStorage()` bridges `beatify_last_player` + `beatify_game_settings` into the admin globals before auto-creating the LOBBY session.

## [3.2.0-rc12] - 2026-04-18

### Added
- **Home-view is now universal** — every admin load drops you on the Ready-to-host screen. Unconfigured users see a "You haven't set up yet" empty-state with a single full-width **Start setup** CTA that opens the wizard. Configured users see the QR + players as before.
- **End game, Print QR, Join as player** utility buttons on the home-view — all conditional on an active LOBBY session, all delegating to the existing flows.
- **Live QR tap-to-enlarge** on the home-view — reuses the existing `#qr-modal`.
- **My Requests pill + inline modal** on the home-view — visible only when pending requests exist. Tap opens a modal inside home-mode (no navigation away) showing full request info (thumbnail / name / status / relative time / Update button) with a "Request new playlist" CTA that opens the submit form directly.
- **Game modes on wizard Step 4** — Artist Challenge, Intro Mode, Closest Wins toggles with the full explanation from admin. Persists into `beatify_game_settings` the same way admin.js reads it.
- **Party lights mode + WLED presets** on wizard Step 5 — Static / Dynamic / WLED chips, and when WLED is selected, 6 phase-preset inputs (LOBBY / PLAYING / REVEAL / STREAK / COUNTDOWN / END).
- **TTS test announcement** button on wizard Step 5 — sends a sample announcement via the existing `/beatify/api/tts-test` endpoint.
- **Deezer provider** chip on wizard Step 2.

### Changed
- **Edit setup** on home-view now reopens the wizard at Step 1 (not the legacy admin sections). Wizard hydrates from localStorage so previous picks stay preselected.
- **End-of-game "Start New Game"** now routes through the wizard at Step 1.
- Step 3 copy updated to reflect multi-pick: "Pick one or more..."
- `renderRequestsList()` refactored to share a row builder with the home-view modal. Both views render identical info. The legacy section is now null-safe — its eventual deletion is a no-op for the rendering code.

### Fixed
- Removed redundant "Step X of Y" label next to the wizard wordmark (the segmented progress bar already shows position).
- Fixed double Beatify logo on the wizard Done step — big hero wordmark was colliding with the top-bar wordmark.
- Done-screen summary card now renders with proper flex layout, uppercase labels, and correct spacing between label and value (was invalid `<div>` inside `<p>` with no styles).
- Step 1 speaker + Step 3 playlist avatar blocks now contain proper SVG glyphs (were empty gradient squares).

## [3.2.0-rc11] - 2026-04-17

### Added
- **Admin home view** — after finishing the wizard (or returning configured), the admin lands on a branded "Ready to host" screen instead of the raw setup page: cyan eyebrow, big **Beatify party** wordmark, glowing hero card with a QR glyph, meta line confirming playlist + game mode, and an "Edit setup / Start game" CTA bar. The real QR + player list appear after Start game creates the session. Design is Variant A "QR Hero" from the lobby mockup storyboard.
- **Multi-select playlists** on wizard Step 3. Tap to toggle, count badge on Continue, checkmark on selected rows. Persists to `beatify_game_settings.selectedPlaylists` so admin's Playlists section shows all picks.
- **Expandable Lights & Voice detail panels** on wizard Step 5. Toggle on to reveal:
  - **Lights:** checkbox list of your HA lights + intensity chips (Subtle/Medium/Party) — persists to `beatify_party_lights`
  - **Voice:** TTS entity-id input + announcement checkboxes (Game start / Round winner) — persists to `beatify_tts`
- **Speaker + playlist row icons** on wizard Steps 1 and 3 — SVG glyphs render inside the avatar block.

### Fixed
- Double **Beatify** logo on the Done screen — the small top-bar wordmark now hides when the big hero wordmark is visible.

## [3.2.0-rc10] - 2026-04-17

### Changed
- **First-run wizard is now a 5-step flow** (was 3 required + 1 optional). Playlist and game mode are separate steps so each gets proper attention:
  1. Speakers
  2. Music service
  3. Playlist (pick a curated pack)
  4. Game mode (difficulty / time per round / announcement language)
  5. Lights + Voice (optional, capability-gated — 2 cards instead of 4)
- Final screen CTA is now **"Go to lobby"** — lands you on the admin's Start Game button with every choice already populated (no re-selecting).
- Step 1 now shows proper brand casing: **Sonos**, **Music Assistant**, **Alexa** (was the raw lowercase HA platform slug).

### Removed
- OAuth prompt on Step 2 (music service). Beatify never ran its own OAuth flow — authorization happens at the Home Assistant level via Music Assistant or HA's own integrations, so the prompt was misleading. Step 2 is now just a provider pick.
- Dead `.wiz-oauth-status` CSS.

### Fixed
- Wizard choices now persist into `beatify_game_settings` using the exact keys `admin.js` already reads at load time. After finishing the wizard, the admin's speaker / provider / playlist / difficulty / timer / language chips are all pre-selected. The first thing you see is the Start Game button.

## [3.2.0-rc9] - 2026-04-17

### Added
- **First-run wizard** for the admin screen. New users land on a full-screen 3-step onboarding (Speakers → Music service → Playlist) with an optional 4th "level up" step (Party Lights, Voice/TTS, Game tuning) that gates toggles on the HA capabilities that are actually available. Completion shows a live demo preview and a "Start first game" CTA. Documented in `DESIGN.md` under `## Patterns`.
- **`/beatify/api/capabilities`** endpoint — reports whether HA has `light.*` entities and a `tts.*` service registered. Powers the wizard's Step 4 gating.
- **Vitest** for JS unit tests. 17 tests cover the wizard's state machine (resume-at-step, trigger, pill visibility) including private-mode and malformed-JSON edge cases.
- **DESIGN.md** — authoritative design system reference (neon party-show aesthetic, typography, color, spacing, motion, patterns, anti-patterns) with a risk log for deliberate category departures.
- **Wizard localization** — EN + DE + ES + FR + NL.

### Fixed
- `.gitignore` no longer shadows files in `custom_components/beatify/` — the `beatify/` ignore rule was anchored to `/beatify/` at the repo root.

## [3.2.0-rc8] - 2026-04-16

### Fixed
- Launcher now re-opens admin in a popup from desktop browsers. PR #664 over-reached: its iframe detection treated the HA sidebar (which is always iframed on desktop) as a WebView and forced same-tab navigation. Popup-blocked fallback still covers genuinely blocked popups.

## [3.2.0-rc7] - 2026-04-16

### Removed
- **Spotify playlist import feature** removed entirely. Spotify's November 2024 Web API deprecation + 2026 account-level restrictions make the Client-Credentials flow unable to read playlists for new apps — even public user-created ones. Rather than ship a broken feature, the import UI, credentials storage, server endpoints (`/beatify/api/spotify-credentials`, `/import-playlist`, `/edit-playlist`, `/spotify-search`), Python service (`services/spotify_import.py`), and inline playlist editor are all removed. Playlists can still be added manually via JSON in `config/beatify/playlists/`.

## [3.2.0-rc6] - 2026-04-16

### Fixed
- Import now shows a clear error for inaccessible Spotify playlists (private, algorithmic, region-locked) instead of a raw aiohttp 403 stacktrace (#729)
- `_sanitize_error` no longer redacts URL paths — the base64 pattern matched `/v1/playlists/...` because `/` was in the character class (#729)

## [3.2.0-rc5] - 2026-04-16

### Fixed
- Collapsible section headers now use event delegation on `document.body` — robust against duplicate listener attachment and late DOM insertion (#727)

## [3.2.0-rc4] - 2026-04-16

### Fixed
- Spotify Import section header now has toggle aligned right (added `section-summary` placeholder for layout parity)
- Regenerated stale `admin.min.js` — production was missing PR #718 features (progress polling, duplicate handling)
- Bumped cache-busters in `admin.html` from `v=3.0.4` to current version so browsers pull fresh assets (#725)

## [3.2.0-rc3] - 2026-04-16

### Fixed
- Re-enabled Spotify Playlist Import UI in the admin dashboard — the section was hidden by an unterminated HTML comment in `admin.html` (#723)

## [3.2.0-rc2] - 2026-04-16

### Security / hardening
- Rate limiting on Spotify credential, import, and search endpoints (#712)
- Input length limits on credential, import, search, and edit endpoints (#703)
- Credential-scrubbed error responses — no base64 `Authorization` echoes (#690)
- Removed server-side filesystem path from import response (#704)

### Fixed
- **Critical**: Restored `URI_PATTERN_*` constants in `const.py` — removed by mistake in #687, breaking integration load (#688, #719)
- Tightened Spotify URL parsing — hostname validation + exact 22-char ID match (#699, #711)
- Tolerant year parsing — malformed `release_date` no longer crashes imports (#700)
- `MAX_YEAR` is now dynamic (current year + 1); was hardcoded to 2030 (#706)
- `validate_playlist()` now checks for missing title / artist fields (#697)
- Playlist file writes are atomic (tempfile + rename) (#696, applies to import and editor)
- Duplicate-name detection on import; admin is prompted to overwrite (#695)
- Disk-full / permission errors return friendly messages instead of opaque 500 (#710)
- `async_ensure_playlist_directory` no longer runs blocking I/O on the event loop (#717)
- Discovery counts validate URI pattern — no more inflated provider counts (#708)
- Empty playlists excluded from discovery (#716)
- `get_remaining_count()` clamped at 0 (was returning negative values) (#707)
- Zero-playable-song combinations now fail fast with a clear error (#709)
- Odesli 429 rate-limits logged at WARNING instead of silently swallowed (#694)
- Imported tracks now carry both `uri` (legacy) and `uri_spotify` (canonical) (#705)
- `_VERSION` in `server/base.py` now tracks manifest (was stuck at `3.0.4`)

### Performance
- Spotify client-credentials tokens are cached for their lifetime (#691)

### UX
- Playlist import now shows in-flight progress updates (#714)

### Notes
- #689 (`requires_auth = True` on admin endpoints) intentionally not applied — the "Frictionless access per PRD" policy stands. Rate limiting, input length limits, and credential scrubbing reduce the remaining attack surface.

## [2.7.0] - 2026-03-01

### Added
- **PWA support** — Add to Homescreen install prompt on admin screen + explicit install button in header
- **Shareable result cards** — Wordle-style emoji grid on end screen; native share sheet on mobile, card download on desktop
- **Revanche (Rematch)** — Players rematch directly from the end screen without re-scanning QR codes
- **Greatest Metal Songs playlist** — 52 tracks across all major metal subgenres (1970–2020), fully enriched (certifications, awards, streaming URIs)
- **Dutch Top 100 enriched** — fun_facts in 4 languages + alt_artists for *Top 100 Allertijden Nederlandstalig*
- Community playlist subdirectory now scanned and copied to HA playlist dir on startup

### Fixed
- Session cookie preserved on game end (was cleared, breaking Revanche reconnect)
- Admin redirect to /beatify/admin removed from game-end handler (was navigating away before Revanche)
- Start button reset from "Starting..." state when returning to lobby after rematch
- End screen scrolls to top automatically when shown
- Game content hidden behind emoji reaction bar + admin bar on mobile (padding-bottom 80px → 140px)
- Share component hidden when playerName lookup failed in single-player games
- All minified assets regenerated (fixes were invisible in earlier builds due to stale .min files)

### Changed
- 22 playlists · 2,415 songs · 4 music platforms · 4 languages

## [2.4.0] - Unreleased

### Added
- **Tidal streaming support** — Fourth music provider alongside Spotify, Apple Music, and YouTube Music
- **Movie Quiz Bonus** — Guess the movie a song is from for tiered bonus points (5/3/1 by speed)
- **French language** — Fourth UI language (EN, DE, ES, FR)
- **British Invasion & Britpop playlist** — 100 tracks from The Beatles to Blur
- **Summer Party Anthems playlist** — 112 feel-good tracks from 1957-2020
- **Film Buff superlative** — Award for most movie bonus points

### Changed
- All 18 playlists enriched with Tidal URIs (90%+ coverage)
- Total catalog: 18 playlists, 2,008 songs, 4 languages, 4 music platforms

## [2.3.2] - January 2026

### Added
- **Motown & Soul Classics playlist** — 100 tracks
- **Disco & Funk Classics playlist** — 76 tracks with 100% chart data coverage
- **Fiesta Latina 90s playlist** — 50 Latin party anthems

### Changed
- Added artist/title metadata to Movies & Schlager playlists (222 tracks)
- 82 new Apple Music and YouTube Music URIs across Movies and Power Ballads
- New `enrich_playlists.py` script for automated cross-platform URI lookup

## [2.3.0] - January 2026

### Added
- **Tag-based playlist filtering** — Filter by decade, genre, region, mood in Admin UI
- **Pure Pop Punk playlist** — 100 tracks
- **Yacht Rock playlist** — 100 tracks
- **90er Hits playlist** — 32 tracks

### Changed
- 80er Hits expanded from 100 to 125 tracks

## [2.2.0] - January 2026

### Added
- **YouTube Music support** — Third music provider
- **Playlist requests** — Users can request Spotify playlists from the Admin UI
- **80er Hits playlist** — 100 tracks

## [2.1.0] - January 2026

### Added
- **Multi-platform speaker support** — Auto-detection for Music Assistant, Sonos, and Alexa
- **Dynamic music service selector** — Shows only compatible services per speaker
- **Cast device guidance** — Helpful hints for Chromecast/Nest users

### Fixed
- Language selector chips not updating translations
- Music service section visible during gameplay

## [2.0.2] - January 2026

### Fixed
- Artist bonus showing `{points}` placeholder instead of actual value
- Gold badge text unreadable in dark mode
- HA Mobile App popup blocked issue
- README broken anchor link

### Changed
- Async metadata fetch reduces round transition wait from ~2-3s to ~500ms
- Parallel WebSocket broadcasts with debouncing for faster lobby updates
- Reveal screen section reorder: Fun Facts, Artist, Your Result, All Guesses

## [2.0.1] - January 2026

### Fixed
- Early reveal phase transition when playing solo
- `ReferenceError: i18n` in early reveal toast

## [2.0.0] - January 2026

### Added
- **Live emoji reactions** — 5 emojis during REVEAL phase, visible to all players
- **Artist Challenge mode** — +5 points for guessing the artist, alt names supported
- **Early reveal** — Round ends instantly when all players submit
- **One-Hit Wonders playlist** — 98 tracks
- **Kölner Karneval playlist** — 291 tracks

### Changed
- Complete UI redesign: collapsible admin sections, unified lobbies, compact reveal view

## [1.6.0] - January 2026

### Added
- **Live emoji reactions** — React during reveals with floating emojis
- **Collapsible lobby sections** — How to Play and QR code collapse for returning players
- **Sticky Leave Game footer** — Always visible exit button
- **One-Hit Wonders playlist** — 98 tracks
- **Kölner Karneval playlist** — 291 tracks
- Analytics icon in admin header

## [1.5.0] - January 2026

### Added
- **Admin analytics dashboard** — Game stats, trends, playlist rankings, error monitoring
- **Per-song statistics** — Guess rates and difficulty scores
- **Service worker** — Caching for instant repeat visits
- **Music Assistant native playback** — Uses `music_assistant.play_media` service
- **Styled confirmation dialogs** — Replaces browser `confirm()` popups
- **Game settings display** — Rounds and difficulty visible in player lobby

### Changed
- 53% smaller JavaScript bundles
- Lazy loading for leaderboard, virtual scrolling for 15+ players
- Adaptive animation quality based on device capabilities

## [1.4.0] - January 2026

### Added
- **Spanish language support** — Full UI and playlist content
- **German playlist content** — Fun facts and awards for all 370 songs
- **TV Dashboard improvements** — Round stats, fun facts, easier discovery
- **Invite late joiners** — QR popup during gameplay
- **Admin lobby makeover** — Dark theme, real-time player list
- **Late join during REVEAL phase**

### Fixed
- Alexa Spotify playback
- Race condition with translations loading before UI render
- Player count not translating properly

## [1.3.0] - January 2026

### Added
- **Steal power-up** — Build a 3-streak, copy another player's answer (max 1 per game)
- **End-game superlatives** — Speed Demon, Hot Streak, Risk Taker, Clutch Player, Close Calls
- **Song difficulty rating** — 1-4 star ratings based on player accuracy history
- Pre-flight speaker checks and smart retry logic

## [1.2.0] - January 2026

### Added
- **Rich song information** — Chart history, certifications, awards, fun facts on reveals
- **Game statistics** — Performance tracking with all-time averages
- **Confetti celebrations** — Gold bursts for exact guesses, fireworks for winners
- **Mystery mode** — Blurred album covers during guessing
- **Eurovision Winners playlist** — 72 tracks (1956-2025)

## [1.1.0]

### Added
- **Difficulty presets** — Easy, Normal, Hard scoring modes
- **Customizable round timer** — 15s, 30s, or 45s
- **Round analytics** — Guess distribution, accuracy stats, speed champions
