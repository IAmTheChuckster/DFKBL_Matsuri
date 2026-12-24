# How danger lasers form during hyper: 1.5 vs 1.51

Read from the Steam code (not yet tested in play).
Routine: 1.5 `10005DB0` in `dat00.bin`, 1.51 `10005DF0` in `dat111.bin`.

**Inference:** the object this spawns (type `0x4E`) is taken to be the danger laser. The countdown and spawn logic are read from code; that `0x4E` is the danger laser has not been seen on screen.

## The sequence

It only runs while the player has a hyper level above 0.

1. Your hyper laser catches an enemy bullet. The bullet has 500 health and loses some on each hit.
2. When its health and hit count run out, the bullet is cancelled.
3. Only some cancelled bullets count: every Nth one, where N = 8 minus the adjusted hyper level (in one laser state, 4 minus half that level). Same in both versions.
4. A counted bullet lowers a countdown by the adjusted hyper level.
5. When the countdown reaches 0, one object of type `0x4E` spawns near the top of the screen and the countdown reloads.

## What 1.51 changes

| | 1.5 | 1.51 |
|---|---|---|
| Which bullets can feed it | Only when a flag is set that looks like the second loop | Only when hidden hyper rank is 7 or higher |
| First countdown, stage 1 | 400 | 160 |
| Reload after each spawn, stage 1 | 390 | **60** |
| Hyper level used | The real level | Level minus 1 (level 1 stays 1), minus 2 more at hidden rank 7+ |
| Spawn position | Randomised around the bullet | Bullet's horizontal position, fixed height |
| Limit | None in this routine | No spawn while a counter of active objects is 14 or more |

So in 1.51 the reload is about 6.5 times shorter. Because each bullet also counts for less, the real rate is **not** 6.5 times higher: at hyper level 5, a counted bullet is worth 2 in 1.51 (at rank 7+) against 5 in 1.5.

## Countdown values by stage

Table at 1.5 `101E2740`, 1.51 `1026EE10`. Each row is: first countdown, reload, and two further values.

| Stage row | 1.5 | 1.51 |
|---|---|---|
| 1 | 400, 390, 200, 200 | 160, 60, 200, 200 |
| 2 | 440, 430, 220, 220 | 176, 66, 220, 220 |
| 3 | 480, 470, 240, 240 | 192, 72, 240, 240 |
| 4 | 520, 510, 260, 260 | 208, 78, 260, 260 |
| 5 | 520, 510, 280, 280 | 208, 78, 280, 280 |
| 6 | 520, 510, 300, 300 | 208, 78, 300, 300 |

- When a particular game-mode value is 2, the first countdown uses the second column and the reload uses the fourth.
- The setup routine doubles all four values at first initialisation; a later routine loads them undoubled. The 1.5 to 1.51 ratios are the same either way.

## Still unknown

- What the "second loop" flag and the laser state values are called in the game.
- Whether enemies killed by other means also spawn danger lasers; only the bullet-cancel path was read.

## Correction (2026-12-23): it is the hyper SHOT

The sections above say the hyper laser wears bullets down. That was wrong: it is the hyper shot.

- Shmups Wiki (Ver 1.5 page): danger lasers come from the hyper shot erasing bullets, as small floating orbs with a warning sign that fire lasers. More with higher hyper rank.
- Black Label in MAME, shot-only hyper: the wear-down contact (flag 2) happens constantly and the countdown (`0x0C746980`) drops. With the laser it never does.
- With the countdown forced to 5 in MAME, the spawn call (`0x0C1F9ED8`, object type 78) ran. The orb was not identified in screenshots.
- `0x0C1F9F10` is a second branch taken when a 4-point subtraction empties the countdown: it reloads it and raises `0x0C746994`, without spawning.

## Correction (2026-12-23): no hidden rank 7 wait

The table above says 1.51 bullets only count at hidden rank 7 or higher, and that 1.5 needs a second-loop flag. Both are wrong. In both versions ordinary bullets count whenever the hyper level used is above 0 (Power style also depends on the ship's `+8` byte). In 1.51 that is from hyper level 1. Hidden rank 7+ only lowers the level used (by 2 more), so lasers come more slowly. The project owner confirms they appear at hyper level 1, one by one, slowly.

## Correction (2026-12-24): which bullets count

In 1.51 every ordinary shot-down bullet takes the adjusted level off the countdown. The "every Nth" rule and the wait for hidden rank 7 apply only to the extra 4 off, and to bullets that have a health value. The hidden rank is the number of hypers used, counted up to 9.
