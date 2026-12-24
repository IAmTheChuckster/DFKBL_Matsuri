# 1.51 gameplay changes to add to Black Label

Plain-language list of what is being ported. The raw program diff is in `1.51.md`.
None of these is patched yet. Black Label work is parked until the 1.51 changes are confirmed.

| # | Change in 1.51 | Source |
|---|----------------|--------|
| 1 | Strong Style auto-bomb costs 2 bombs | Shmups Wiki |
| 2 | Hit counter rises much faster: every 5 frames while lasering, every 2 in hyper (1.5: 37 and 7) | Project owner; figures from Shmups Wiki |
| 3 | GP scoring: GP rises every frame while lasering; bombs score the current GP per enemy damaged; full-hyper-gauge multiplier removed; Max Bonus cap possibly x50 | Project owner asked for it; details from Shmups Wiki (cap unconfirmed) |
| 4 | Holding the hyper button just before a hyper ends continues it. Needs enough gauge for another hyper, and hyper rank goes up each time | Project owner |
| 5 | Many more danger lasers during hyper | Project owner; Shmups Wiki agrees |

## Checked against the Steam code (dat111.bin)

| Item | Status |
|------|--------|
| Two hyper rank counters (`10ACAB20`, `10ACAB24`) raised together at `10047E50` | Seen in code |
| Rank shown capped at 9 (`10025930`) | Seen in code |
| `10005DF0` behaves differently at rank 7 and 9 (getter `10047E40`) | Seen in code; what the routine controls is not identified |
| #1 auto-bomb cost | Not found yet |
| #2 hit counter timing (shots and lasers) | Found; see [hit counter and GP.md](<hit counter and GP.md>). Hyper is every 3 frames, or 2 in one mode |
| #3 GP scoring | Laser GP and the removed full-gauge bonus found; bomb scoring and Max Bonus cap not yet |
| #4 hold to continue hyper | Not found yet |
| #5 danger lasers | Traced in `10005DF0`; see [danger lasers.md](<danger lasers.md>). Not yet seen in play |

## Black Label notes (for later)

- Bomb stock: byte at `0x0C71742E`, maximum at `0x0C71742F`; bomb routine at `0x0C1F4270` (subtracts 1 at `0x0C1F42DC`)
- The program is not stored as-is in `u4` or `u2`; during boot it is written to RAM by code at `0x0C002B46`
- `u4` is blank from `0x280000`, room for a hook that patches RAM after loading

## Other 1.51 changes on the wiki, not yet requested

- Hyper rank goes to 9 (1.5: 5); rank 7 switches enemy behaviour during hyper
- Empty combo gauge does not break the chain while the hyper gauge is full
- Bombs no longer break chains; bomb items refill the whole stock
- Pentagon medals give hyper charge; green bees give bombs, gold bees hyper charge
- Single loop, Ura route, Golden Disaster after stage 5, Hibachi at hyper rank 6 or higher

Wiki: https://shmups.wiki/library/DoDonPachi_DaiFukkatsu_Ver1.51

## Black Label: hit counter ported (2026-12-22)

Applied by `patch.py` (build 1). The routine is at RAM `0x0C1F3600`; player struct at `0x0C717428`.

| | Black Label | Patched |
|---|---|---|
| First extra hit while the combo runs | after 61 frames of contact (41 in hyper) | immediate |
| Repeat, outside hyper | every 4th contact | every 5th (1.51's value) |
| Repeat, in hyper | every 7th contact | every 3rd |

- Black Label's own repeat outside hyper (every 4th) is slightly faster than 1.51's.
- In Black Label, kills also run this timer; the patch keeps them from adding an extra hit.
- 1.51's "every 2nd in hyper" when the mode value (`0x0C7D7B48`) is 2 is ported too; tested by forcing the value. What sets that value in play is not identified.
- GP is capped at 99,999,999 (arcade Black Label had no cap).
- Tested in MAME 0.289: patched ROM boots, 149 ticks in a scripted stage 1 run (none unpatched). Hyper was forced with the debugger (every 3rd). Not tested on MiSTer.

## Black Label: danger lasers (countdown patched, spawns not seen)

- `patch.py` now writes 1.51's first and refill values into the table; MAME confirms the game loads them.
- Correction: Black Label counts bullets only while you have not missed (player `+0x68` is the miss flag, set on the first death). 1.51 counts them from hidden hyper rank 7 instead. That gate is not ported.
- Not ported: 1.51's smaller amount per counted bullet and its limit on active objects.

- Countdown table at RAM `0x0C482228`, same values as 1.5: rows of (first, refill, c, d). 1.51's are (160,60), (176,66), (192,72), (208,78), (208,78), (208,78).
- Countdown value `0x0C746980`, refill `0x0C746988`; spawn of object type 78 at `0x0C1F9ED8`.
- Bullets count only when a player value (PC: player `+0x68`) is non-zero. What that value is has not been identified.

## Open after build 7

- **Danger lasers:** none appear in Black Label. In a MAME hyper, the bullet routine (`0x0C1F9BA0`) only ever got contact flag 1; the countdown needs flag 2. The routine that sets flag 2 (`0x0C1E8AB0`) ran but marked nothing. Next: find how a bullet becomes laser-collidable, and compare with 1.5 / 1.51.
- **Hyper gauge during hyper (all styles, as 1.51):** gauge is player `+0x244`. Gain routine `0x0C1F5530` takes a separate path in hyper. Forcing the normal path (`0x0C1F555C` to nop) ends the hyper as soon as the gauge is full, so it was not used. 1.51's rule not yet read from the Steam code.

## Build 8

- **Shot hit count (user request, beyond 1.51):** the shot damage callback's handler literal (`0x0C213024`) goes through added code at `u4` `0x301080`.
- **Hyper meter:** during hyper, gains go to a second meter (player `+0x250`), which the screen draws and which becomes the gauge when hyper ends. The Steam 1.5 and 1.51 gain and drawing code is identical in this respect. Strong style with laser fills it in about 100 frames; Power style much more slowly. Amounts not compared.
- **Danger lasers:** Power style tested too: no laser-contact bullet events either.

## Do enemies fire more in hyper in 1.51? (checked for build 9)

- Bullet spawn and emitter routines: identical in Steam 1.5 (`10006350`, `10006630`) and 1.51 (`10006390`, `10006670`).
- "Is the player in hyper" checks: 69 in 1.5, 75 in 1.51. The six new ones are in a pickup (`10003450`), player weapon (`100272C0`), scoring (`1004B940`) and hit counter (`1004C080`) code, not enemy code.
- Hyper rank 7 and 9 checks in `10005DF0` are in the bullet wear-down routine.
- Not traced: individual enemy firing scripts.

## Build 9

- Original to this mod: in hyper each enemy bullet becomes three (added code at `u4` `0x301100`). MAME: about 2.4x as many spawns in the first 400 frames of a hyper.

## Build 10

- **Cancelled bullets (user request):** the call at the end of the shot-down path (literal `0x0C1F9F64`) goes through added code at `u4` `0x301200`: +2 on the hyper bar, +1 hit, player 1 only.
- **Hold for next hyper:** the button test at `0x0C20FF18` jumps to added code at `0x3011A0`: a held button counts as a press while not in hyper.
- **Danger lasers:** first countdown 20 on every stage (this mod's value), refill 1.51's. Seen firing in MAME without forced values.

## Build 11

- Build 10 crashed at stage start: its jump replaced code from `0x0C20FF18`, but `0x0C21060A` and `0x0C210652` branch to `0x0C20FF1A`. The jump now starts at `0x0C20FF1A`, so both entries reach it.
- Before overwriting instructions, search the disassembly for branches into every replaced address.

## Build 12

- **Danger lasers, all styles:** shot-down bullets in Bomb and Power carry a "no danger laser" flag; the test at `0x0C1F9E6A` is removed. MAME: 17 (Bomb), 18 (Power), 42 (Strong) spawns over the same schedule.
- **Hyper button** (added code at `u4` `0x301300`, state byte after warning lines 1 and 2): tap under 15 frames ends a hyper; a longer hold ends it on release unless the bar (`+0x250`) is full. The game refuses to end a hyper for about a second after it starts, so the end is retried until accepted.
- Text: boot line `BLACK MATSURI`, footer `B MATSURI`.

## Build 13

- **Enemy fire in Power = Strong:** the game picks table variant 2 for Strong (word `0x0C2AAB22` now picks it for Power too). The variant turns on a flag read by about 200 places; the ones in player code (`0x0C1F....`, `0x0C20....`) call our getters at `u4` `0x301400`, which answer 0 in Power (`0x0CA057B8` == 1). MAME, no shooting: Power 3542 bullets, Strong 3600, Bomb 898.
- **Hyper button:** only a press made during a hyper can end it, so a button held through a rollover can be let go.

## Build 14

- The 3x bullet code (build 9) is removed.
- **Power = Strong, corrected.** Build 13 also kept Power's flag value in the rank calculation (`0x0C1F6214`, `0x0C1F62DE`, `0x0C1F63E2`), and missed a second setting: `0x0CA057B8` (1 Power, 2 Strong). Power now stores 2 there; `0x0CA057BC` keeps 1 and marks a Power game. Player code reads the marker, except `0x0C1F05DA`, which decides enemy fire.
- MAME, same inputs: Power 3569 bullets, Strong 3634 without hyper; 5878 and 5610 with one hyper; about 94% the same type and speed.

## Build 15

- **Fix:** build 14's edit that removed the 3x bullets also removed the hyper button hook and the shot-down bullet reward. Both are back, and `patch.py` now stops if any added code has nothing calling it.

## Build 16

- **Hidden bees:** always gold (the game's 90-frame colour timer is held full). Picking one up also gives a hyper charge (what a green bee gave) and one bomb.
- **Bomb item:** fills the whole stock in Bomb and Strong style. Steam 1.51 does the same: its item code at `100AA6F0` adds bombs in a loop until the stock is full, where 1.5 adds one.

## Build 17

- **GP from max hit (1.51's rule):** every weapon contact adds the max hit count to GP in hyper, half of it outside.
- **Max hit carries into the next stage,** as in 1.51. A new game still starts at 0.
- **Danger lasers one at a time:** at least 3 seconds apart (this mod's choice).
- **Bee in Power style:** Maximum bonus x2 instead of a bomb. An autobomb removes it, as usual.

## Build 18

- **Hyper hit counter:** every weapon contact now counts (1.51 counts every 3rd, or 2nd in one mode; this mod goes further, at the owner's request). About 25 to 48 hits a second with the hyper laser in MAME.
- **Danger lasers:** the 3 second minimum gap from build 17 is removed.

## Build 19

- **Maximum bonus counter:** stops at x9 (this mod's choice).

## Build 20

- **Always the Ura route**, in every style, as in 1.51. Black Label gave it to Power automatically and asked Bomb and Strong to destroy three silos. Build 13 had taken it away from Power by mistake.

## Build 21

- **Bombs let GP pass +99,999,999** while they are active; it drops back when the bomb ends. Bomb hits now count toward the hit counter, and a bomb no longer wipes the combo and GP.
- **Destroyed danger lasers burst into small blue bullets** instead of fat pink ones (bullet shape 14 instead of 32). The burst routine is shared, so any other object using it fires blue too.

## Build 22

- **Invulnerability is off**: the ship can be hit again.

## Build 23

- **Power style Maximum:** the first bee gives x2, and after an autobomb or a miss the next bee gives x2 again (the game kept the old number). The multiplier pays a score bonus of 2,222 x N every 3 frames.

## Build 24

- **Fixed (build 23 only):** switching the Maximum on in Power style could add about 4.3 billion to the score.

## Build 25

- Warning screen footer reads BLK MATSURI.

## Build 26

- **Power style bees:** the first gives x2 and each one after adds one step (x3, x4 ... x9), instead of two.

## Build 27

- **Power style:** each bomb item adds one step to the multiplier (up to x9).
- **Bomb and Strong style:** bees fill the bomb stock first; once it is full they start the multiplier (x2, x3 ... x9).
- **Bomb and Strong style:** each death adds one bomb slot, up to 6.
- **MAXIMUM banner:** now shows behind the NORMAL and BOOST boxes in Power style. It still stops during boss fights, as the original does.
- **Warning screen:** the footer is the date and BLACK MATSURI, centred.

## Build 28

- **Boss fights:** the MAX HIT and GP rows of the top panel stay on screen instead of sliding off. The game still dims the panel during bosses.

## Build 29

- **Boss fights:** build 28's change was undone. The MAX HIT and GP rows slide away during bosses again, as in the original.

## Build 30

- **Title screen after a coin:** the ranking lines are replaced by a BLACK LABEL / BLACK MATSURI choice (up/down; an arrow and yellow mark the choice). Black Label puts every original value back in memory; Matsuri applies the changes again. The boot and warning screen text stay. Power-on default is Black Matsuri, and the choice lasts until it is changed. Both modes share the high score table. The demo's title screen is unchanged.

## Build 31

- **Both extra bosses after stage 5:** Taisabachi then Hibachi every time, with no deaths, bomb or red gauge conditions (the callback at `0x0C2B9270` always stores 2). MAME: a Bomb style invincible autoplay beat both and reached the ending. Power and Strong not run to the end.

## Build 32

- **Hyper level up to 9** (was 5). Weapons, danger lasers and the on-screen number treat 6 to 9 as 5 (the getter at `0x0C1F5200` answers 5 at most).
- **Revenge bullets:** in Bomb and Power style from level 6, bullets shot down fire Strong's pink bullet (shape 0x27) back from the same spot: 1 in 16 at level 6, then 2, 3 and 4 in 16 at levels 7 to 9. Not for the laser, and Strong keeps its own.
- MAME: measured 1/16 at level 6 and 1/4 at level 9, none in Strong or with the laser held; hypers climbed from 5 to 9 by themselves.

## Build 33

- **Strong style gets more revenge bullets from level 6:** the same extra as Bomb and Power (1 in 16 at level 6, then 2, 3 and 4 in 16), on top of the ones the game already fires.
- MAME, levels 6 to 9: the game's own about 15 per 100 bullets shot down, plus 6, 13, 19 and 25 extra. Level 5 is unchanged.

## Build 34

- **Bomb and Power revenge bullets start at hyper level 1** (was 6): 1 in 16 bullets shot down up to level 6, then 2, 3 and 4 in 16 at levels 7 to 9.
- Strong is unchanged.

## Build 35

- **Revenge bullets in Bomb and Power now come from the game's own Strong behaviour:** a shot-down bullet fires back the way it does in Strong.
- The bullets added in builds 32 to 34 are removed: they were created on the spot where the shots were landing and were destroyed within a frame or two, so they were never visible. This includes the extra ones for Strong at levels 6 to 9.
- The cause: a change in build 13 answered this setting as off in Power; that redirect no longer covers the bullet code.
- MAME, per 100 bullets shot down: Power 2 at level 2 and 16 at level 5, Strong 19 and Bomb 4 at level 5, none at level 1.

## Build 36

- **Revenge bullets from hyper level 1:** shot-down bullets treat level 1 as level 2. MAME, Power: 4 per 100 bullets shot down at level 1.

## Build 37

- **Hyper start digits for levels 6 to 9:** the digit that spins round the ship now goes up to 9. The images were already in Black Label; only the game's list stopped at level 5. MAME screenshots, Power, level forced: 1, 5, 6, 7, 8 and 9 show correctly.

## Build 38

- **Hyper length at levels 6 to 9:** now the same as level 5. The meter's drain list stopped at level 5, so 6 to 9 drained twice as fast. MAME, Power, nothing shot: level 1 575 frames, level 5 to 9 551 frames (about 9 seconds); it was 263 at levels 6 to 9.

## Build 39

- **Scores past 13 digits:** the game stopped at 9,999,999,999,999. The leading place now counts on as a letter: A is 10, B is 11, up to Z (35), so the top score is Z999999999999. Shown in game, on the continue screen and on name entry.
- MAME, score set by the test: A and Z shown in game and on name entry. Ranking list rows with a letter were not seen, and a big score did not come back after a restart (neither did a 13 digit one in the same test).

## Build 40

- **Danger laser build-up as 1.51:** a shot-down bullet takes off the hyper level (at most 5) less 1, level 1 stays 1, and less 2 more from the 7th hyper used. First countdown per stage 160, 176, 192, 208 (was 20). Black Label's extra 4 off per bullet is dropped.
- **Limit of 14:** no new danger laser while 14 danger lasers are alive. 1.51 counts its enemy beams; Black Label's list of those was not found, so this counts the lasers themselves.
- **Revenge bullets:** the level 1 change from build 36 is removed; hyper level 1 fires nothing back, as in the original.
- MAME, stage 1, shot held for about 28 seconds: 27 lasers at level 1, 24 at level 3, 31 at level 5, 23 at level 5 after 7 hypers; 14 alive at most. Hypers used were counted 1 to 6 in normal play.

## Build 41

- **Hyper shots break bullets on the last stage:** the game uses a separate damage table there (stage kind 5, both extra bosses): 3 of a bullet's 500 health per hit at hyper level 1, against 62 on other stages. The two "is it kind 5" tests (`0x0C1F9CB8`, `0x0C1FA118`) now never match.
- MAME, Hibachi, same 900 frames and inputs: 0 bullets broken before (57441 hits), 973 broken after. Lasers are unchanged.

## Build 42

- **Hit count in hyper doubled** (shot and laser): the two hyper add paths meet at `0x0C1F3916`, which now calls code that adds twice the hits. Shot hits and shot-down bullets add 2 instead of 1. Outside hyper nothing changes.
- MAME, stage 1, hyper frames 4010-4200 with the same inputs: shot about 303 hits before and 605 after, laser about 101 before and 184 after.
