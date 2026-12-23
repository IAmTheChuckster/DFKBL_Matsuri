# Hit counter and GP: 1.5 vs 1.51

Read from the Steam code (not yet measured in play).
Combo handler: 1.5 `1004C250` in `dat00.bin`, 1.51 `1004C210` in `dat111.bin`.
Player fields are the same in both: `+0x1D4` hit count, `+0x1D8` GP, `+0x28` score, `+0x1DC` combo gauge, `+0x21C` max hit, `+0x1F0` laser hit timer.

A timer set to N adds hits on every (N+1)th contact event. With one weapon touching, that is taken to be every (N+1) frames; several weapons hitting at once may advance it faster (not checked).

## Shot and laser hit timing (event type 1)

The project owner reports that both shots and lasers count faster in 1.51. The code agrees: nine weapon routines (1.51 `10029E80` to `10033020`) all send event type 1, worth 1 or 2 hits, so they share one timer and the change below applies to all of them. Which routine is which weapon is not identified.

| | 1.5 | 1.51 |
|---|---|---|
| Normal | every 37 frames (`(6 - n) * 6`, shown for n = 0) | **every 5 frames** (fixed) |
| In hyper | every 7 frames | **every 3 frames**; every 2 when the mode value `104B394C` is 2 |
| First hit when the combo gauge is already running | after 61 frames (41 in hyper) | on the first frame |

`n` is a byte on the player (`+8`); its name is not identified. In 1.5, higher `n` shortens the normal interval (n = 1: 31 frames, n = 2: 25).

The wiki says "every 2 frames in hyper". In the code that is true only when the mode value is 2.

## GP

- **New in 1.51:** every weapon-contact event (and every event of type 0) adds the **max hit count** to GP, or half of it outside hyper. This is why GP climbs every frame while lasering.
- On each hit tick both versions add 10 to GP, or 111 in hyper.
- On a hyper hit tick, 1.51 also adds GP to the score. 1.5 does not.
- **Removed in 1.51:** with a full hyper gauge (512), 1.5 gives one extra hit and adds GP again for each of these hit counts passed: 500, 1000, 3000, 5000, 7000, 10000.
- GP is capped at 99,999,999 and score at 999,999,999.

## Max hit carries over (checked 2026-12-23)

The player setup routine (1.5 `100492E0`, 1.51 `10049300`) wipes the block at `+0x1D4`, which holds hits, GP and max hit. 1.51 saves max hit (`+0x21C`) first and writes it back; 1.5 does not. So in 1.51 the GP gain in a new stage is still based on the earlier max hit. That this routine runs at each stage start is inferred, not traced.

Both are in Black Matsuri from build 17. Black Label itself wipes max hit at a stage change, as 1.5 does.

## Also changed in the same routine

- Item-type events of one kind add 7 to the combo gauge (1.5: 4) and another 5 (1.5: 2).

## Not the cause

A second timer (event type 2, base 28, with per-hyper-level values) is the same in both versions.

## Still to check

- Bomb scoring (the wiki says each enemy a bomb damages scores the current GP).
- The Max Bonus cap.
