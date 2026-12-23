# DoDonPachi Dai-Fukkatsu Black Matsuri

A gameplay patch that brings Ver 1.51 changes to Black Label (MAME `dfkbl`).<br>
This repository holds only source, tools and notes. **No ROM data is included**; you patch your own legally owned dump.

## About

Why did I make this? Because it's fun and for my own personal research to see the capabilities of Claude.<br>
While Claude was used I put effort in making sure there are balanced gameplay.<br>
I did all the testing and planning.

## Change Notes

- Power style enemies now fire the same bullet patterns as in Strong style.
- A hyper button held from one hyper into the next can be let go without ending the new hyper.
- Danger lasers now appear in all three styles (before, only Strong).
- Hyper button: tap to end a hyper; holding and releasing before the hyper bar is full also ends it; keep holding through the end to go up a level.
- Bullets shot down in hyper fill the hyper bar and add a hit.
- Hold the hyper button and the next hyper starts as soon as the bar allows.
- Danger lasers now show up: the first one needs far fewer cancelled bullets.
- Every shot bullet that damages an enemy adds a hit, and shots keep the chain alive.
- Shots now feed the hidden hyper meter during hyper.
- Updated Boot and warning screens.
- Ver 1.51 hit counter: shots and lasers build hits much faster.
- GP stops at 99,999,999.
- Danger lasers: 1.51 countdown values.

## Patching the game

### Web Patcher

Open the **[Web Patcher](https://iamthechuckster.github.io/DFKBL_Matsuri/)**, drop in your `dfkbl.zip`, and download the MiSTer romset and MRA, or the MAME romset. Everything runs in your browser; nothing is uploaded.

### With Python

Put `dfkbl.zip` in `roms/` and run `python patch.py`. It writes `work/dfkbl151.zip`, with the same files as the web patcher.

## Testing

Tested with MAME 0.289 and on the MiSTer FPGA.<br>
It may work on the PCB, try on your own risk.

## Credits

- [IAmTheChuckster](https://github.com/IAmTheChuckster) — project, testing
- [Claude](https://claude.ai) (Anthropic) — reverse engineering and web patcher code
- [ika-musume](https://github.com/ika-musume/ikacore_CV1k) — MiSTer CV1000 core

## AI Usage
Get a tissue

## Disclaimer

This repository contains a fan-made patch for research and technical analysis. The repository does not intentionally distribute the original game ROM, executable, or game assets. Users must obtain their own copy of the original game. This project is unofficial and is not affiliated with, endorsed by, or authorized by **CAVE**. All rights to the original game and its associated intellectual property remain with their respective rights holders. No license to third-party copyrighted material is granted by this repository.
