#!/usr/bin/env python3
"""Black Label -> "BL 1.51" patcher.

Reads roms/dfkbl.zip and writes work/dfkbl151.zip (only u4 changes).

The game program sits compressed in flash, so the changes are applied to RAM:
the boot code's final jump to the game goes through a small routine in unused
flash, which writes the changed instructions and then starts the game.
"""
import argparse
import hashlib
import json
import struct
import sys
import zipfile
import zlib
from pathlib import Path

BUILD = 42
BUILD_DATE = (2026, 12, 24)    # shown on the boot and warning screens
ROOT = Path(__file__).resolve().parent

FILES = {  # name: (size, crc32) of the original set
    "u2": (138412032, 0x29F9D73A),
    "u23": (4194304, 0x36D4093B),
    "u24": (4194304, 0x31F9EB0A),
    "u4": (4194304, 0x8092CA9D),
}

ENTRY_PTR = 0x1D8          # u4 offset of the boot code's "game entry" literal
GAME_ENTRY = 0x0C1E3C70
STUB = 0x300000            # u4 offset of the loader (erased flash)
FLASH_BASE = 0xA0000000
CAVE = 0x301000            # u4 offset of added code (erased flash)
CAVE_RUN = 0x80000000 + CAVE   # cached address it runs from
DRAW_SPRITE = 0x0C1E4350     # draw sprite(number, x, y, z)
GP_MAX = 99999999
CAVE3 = 0x301080           # third piece of added code (shot hits)
CAVE3_RUN = 0x80000000 + CAVE3
HIT_HANDLER = 0x0C1F35D0   # handler(player, points, event or 0)
ADD_HITS = 0x0C1F34E0      # add_hits(player, hits, give_gauge)
P1_HYPER_LEVEL = 0x0C7174AC  # player 1 structure +0x84: non-zero in hyper
CAVE5 = 0x301300           # fifth piece of added code (hyper button)
CAVE5_RUN = 0x80000000 + CAVE5
CAVE6 = 0x301200           # sixth piece of added code (cancelled bullets)
CAVE6_RUN = 0x80000000 + CAVE6
BUTTON_TEST = 0x0C20FF18   # "was the hyper button just pressed" in the game
BUTTON_YES = 0x0C2105C0    # where it goes if so
BUTTON_NO = 0x0C20FF28     # and if not
HYPER_MASK = 0x0C48478C    # which button bit starts a hyper
# One state byte per player for the hyper button, in the unused byte after the
# terminator of warning screen lines 1 and 2 (RAM, written at run time).
BUTTON_STATE = 0x0C3CFBF0 + 31
TAP_FRAMES = 15            # a press shorter than this is a tap
CAVE7 = 0x301400            # seventh piece of added code (Strong flag)
CAVE7_RUN = 0x80000000 + CAVE7
STYLE_GROUP = 0x0CA057BC    # our copy: 1 in a Power style game, 2 in Bomb and Strong
CANCEL_CALL = 0x0C1E5E20   # routine called once for each bullet shot down
CAVE20 = 0x301D00           # fire-back setting: always on
CAVE20_RUN = 0x80000000 + CAVE20
CAVE21 = 0x301E00           # hyper start digits for levels 6 to 9
CAVE21_RUN = 0x80000000 + CAVE21
CAVE22 = 0x301E40           # hyper meter drain speed for levels 1 to 9
CAVE22_RUN = 0x80000000 + CAVE22
CAVE23 = 0x301F00           # letters for the score's leading digits
CAVE23_RUN = 0x80000000 + CAVE23
CAVE24 = 0x302100           # counts the hypers used (1.51's hidden rank)
CAVE24_RUN = 0x80000000 + CAVE24
CAVE25 = 0x302180           # danger laser build-up, 1.51's rule
CAVE25_RUN = 0x80000000 + CAVE25
CAVE26 = 0x302280           # weapon contact in hyper: twice the hits
CAVE26_RUN = 0x80000000 + CAVE26
CAVE27 = 0x3022C0           # shot hit in hyper: two hits
CAVE27_RUN = 0x80000000 + CAVE27
# Spare bytes: the last byte of warning screen lines 3 to 6. Count of hypers
# used, and the level last seen 32 bytes on; player 2 is 64 bytes on.
RANK_STATE = 0x0C3CFC30 + 31
SPAWN_BULLET = 0x0C1F9940   # (shape, x, y, speed; angle, move data, 0, 1, 1, 0)

# (RAM address, original opcode, new opcode, what it does)
PATCHES = [
    # Hit counter, 1.51 timing (shots and lasers)
    # First extra hit while the combo runs: was 61 frames (41 in hyper), now
    # immediate. The timer starts at (1 - event type): 0 for weapon contact,
    # 1 for kills, which also use this timer in Black Label.
    (0x0C1F37A4, 0x2AA8, 0x61C2, "r1 = event type"),
    (0x0C1F37A6, 0x8F01, 0x0009, "nop"),
    (0x0C1F37A8, 0xE128, 0x611B, "r1 = -r1"),
    (0x0C1F37AA, 0xE13C, 0x7101, "r1 += 1"),
    # Repeat rate outside hyper: every 5th contact
    (0x0C1F3948, 0x8D01, 0x0009, "always store the reload"),
    (0x0C1F394A, 0xE503, 0xE504, "reload 4"),
    # Repeat rate in hyper: every contact (was every 7th)
    (0x0C1F3906, 0xE406, 0xE400, "hyper reload 0"),
    # Maximum bonus: the xN counter stops at 9 (two places add to it)
    (0x0C1F40B4, 0x0009, 0xE109, "Maximum counter capped at x9"),
    (0x0C1F40B6, 0x0009, 0x3217, "Maximum counter capped at x9"),
    (0x0C1F40B8, 0x0009, 0x8B00, "Maximum counter capped at x9"),
    (0x0C1F40BA, 0x0009, 0x6213, "Maximum counter capped at x9"),
    (0x0C1F40BC, 0x0009, 0x000B, "Maximum counter capped at x9"),
    (0x0C1F40BE, 0x0009, 0x0326, "Maximum counter capped at x9"),
    (0x0C1F4122, 0x7201, 0xB00F, "Maximum counter capped at x9"),
    (0x0C1F4124, 0x0426, 0x7201, "Maximum counter capped at x9"),
    (0x0C1F4144, 0x0009, 0xE109, "Maximum counter capped at x9"),
    (0x0C1F4146, 0x0009, 0x3217, "Maximum counter capped at x9"),
    (0x0C1F4148, 0x0009, 0x8B00, "Maximum counter capped at x9"),
    (0x0C1F414A, 0x0009, 0x6213, "Maximum counter capped at x9"),
    (0x0C1F414C, 0x0009, 0x000B, "Maximum counter capped at x9"),
    (0x0C1F414E, 0x0009, 0x0426, "Maximum counter capped at x9"),
    (0x0C1F41C0, 0x7201, 0xBF78, "Maximum counter capped at x9"),
    (0x0C1F41C2, 0x0326, 0x7201, "Maximum counter capped at x9"),
    # Always the Ura route, as in 1.51: the game's "on Ura?" getter answers yes
    # (Black Label otherwise decides it at the stage 1 silos)
    (0x0C1EFF58, 0x002E, 0xE001, "Ura: always"),
    # Bomb hits count like any other hit, so GP keeps climbing and the chain is
    # not lost (Black Label only scored them; 1.51 bombs keep the chain)
    # Destroyed danger lasers burst into small blue bullets (shape 14), not fat pink (32)
    (0x0C20BC00, 0xE520, 0xE50E, "small blue laser burst"),
    (0x0C20BC26, 0xE520, 0xE50E, "small blue laser burst 2"),
    (0x0C1F3680, 0x8906, 0xA006, "bomb hits count"),
    (0x0C1F2C38, 0x8B02, 0x0009, "no chain reset after a bomb"),
    # GP limit of 99,999,999: the hit routine returns through added code
    (0x0C1F35FE, 0x7E0C, 0xD101, "r1 = added code"),
    (0x0C1F3600, 0x6FE3, 0x412B, "jmp @r1"),
    (0x0C1F3602, 0x4F26, 0x0009, "nop"),
    (0x0C1F3604, 0x6EF6, CAVE_RUN >> 16, "address, high"),
    (0x0C1F3606, 0x6DF6, CAVE_RUN & 0xFFFF, "address, low"),
]

# Danger lasers: countdown of bullets to count before one spawns. The refill
# is 1.51's. The first value is this mod's own (1.51: 160 and up), lowered so
# that lasers show up in an early hyper.
# Table rows are four 32-bit values: first, refill, and two left unchanged.
LASER_TABLE = 0x0C482228
for row, (old, new) in enumerate(zip(
        [(400, 390), (440, 430), (480, 470), (520, 510), (520, 510), (520, 510)],
        [(160, 60), (176, 66), (192, 72), (208, 78), (208, 78), (208, 78)])):
    for col, name in enumerate(("first", "refill")):
        PATCHES.append((LASER_TABLE + row * 16 + col * 4 + 2, old[col], new[col],
                        "danger laser %s countdown, row %d" % (name, row + 1)))

# In hyper the hit counter's adds count twice. Both hyper paths (weapon contact and kill events) meet at
# 0x0C1F3916, which loads the add-hits routine; there it loads the doubling code instead (address in the
# unused space at 0x0C1F393C).
PATCHES.extend([
    (0x0C1F3916, 0xD942, 0xD909, "double hyper hits: call the added code"),
    (0x0C1F393C, 0x0009, CAVE26_RUN >> 16, "double hyper hits: address, high"),
    (0x0C1F393E, 0x0009, CAVE26_RUN & 0xFFFF, "double hyper hits: address, low"),
])

# Last stage (kind 5, the extra bosses): the game gives hyper shots a tiny damage table there, about 3 of a
# bullet's 500 health per hit. The "is this stage 5" tests never match, so the normal table is used.
PATCHES.extend([
    (0x0C1F9CB8, 0x8805, 0x887F, "normal hyper shot damage on the last stage: shift"),
    (0x0C1FA118, 0x8805, 0x887F, "normal hyper shot damage on the last stage: table"),
])

# 1.51's build-up: a bullet shot down takes off the hyper level (at most 5)
# less 1 (level 1 stays 1), less 2 more from the 7th hyper used; no new laser
# while 14 or more danger lasers are alive. Black Label's extra 4 off is dropped.
PATCHES.extend([
    (0x0C1F9E54, 0x77FC, 0x7700, "no extra 4 off the laser countdown"),
    (0x0C1F9E74, 0xD23C, 0xD101, "laser rule: r1 = added code"),
    (0x0C1F9E76, 0x6822, 0x412B, "laser rule: jmp @r1"),
    (0x0C1F9E78, 0x38D8, 0x0009, "laser rule: nop"),
    (0x0C1F9E7A, 0x4815, 0x0009, "laser rule: nop"),
    (0x0C1F9E7C, 0x8D2F, CAVE25_RUN >> 16, "laser rule: address high"),
    (0x0C1F9E7E, 0x2282, CAVE25_RUN & 0xFFFF, "laser rule: address low"),
])

# The game marks bullets shot down in Bomb and Power styles as "no danger
# laser"; drop that test so all three styles get them.
PATCHES.append((0x0C1F9E6A, 0x8B38, 0x0009, "danger lasers in every style"))

# DEBUG ONLY: set to True so the ship cannot be hit. Set it back to False (then update the
# MRA's u4 crc and run --write-web) before sharing the patch.
INVINCIBLE = False
if INVINCIBLE:
    # The hit check already skips a temporarily invulnerable ship (bf.s);
    # always take that branch (bra).
    PATCHES.append((0x0C20FC68, 0x8FE7, 0xAFE7, "DEBUG: ship cannot be hit"))

# Screen text: fixed-width, NUL-padded lines in the game's RAM.
def text_patch(addr, size, old, new, desc):
    assert len(old) < size and len(new) < size, desc
    a, b = (t.encode("ascii").ljust(size, b"\0") for t in (old, new))
    for i in range(0, size, 2):
        if a[i:i + 2] != b[i:i + 2]:
            PATCHES.append((addr + i, int.from_bytes(a[i:i + 2], "big"),
                            int.from_bytes(b[i:i + 2], "big"), desc))


year, month, day = BUILD_DATE
text_patch(0x0C3CFBC0, 24, "          BLACK LABEL", "         BLACK MATSURI", "boot header")
text_patch(0x0C3CFBD8, 24, "          2010. 1.18",
           "         %d.%d.%02d B%d" % (year, month, day, BUILD), "boot header date")
for row, (old, new) in enumerate(zip([
        "THIS GAME IS FOR USE IN", "         JAPAN", "ONLY. SALES, EXPORT, OR",
        "OPERATION OUTSIDE THIS", "COUNTRY MAY BE CONSTRUED", "AS COPYRIGHT AND",
        "TRADEMARK INFRINGEMENT.", "VIOLATORS ARE SUBJECT TO", "SEVERE PENALTIES AND",
        "WILL BE PROSECUTED TO", "THE FULL EXTENT OF THE", "LAW."], [
        "THIS PROJECT IS", "UNOFFICIAL AND IS NOT", "AFFILIATED WITH,",
        "ENDORSED BY, OR", "AUTHORIZED BY CAVE. ALL", "RIGHTS TO THE ORIGINAL",
        "GAME AND ITS ASSOCIATED", "INTELLECTUAL PROPERTY", "REMAIN WITH THEIR",
        "RESPECTIVE RIGHTS", "HOLDERS.", ""])):
    text_patch(0x0C3CFBF0 + 32 * row, 32, ("   " + old).ljust(30),
               ("   " + new).ljust(30), "warning screen line %d" % (row + 1))

# After stage 5 the game picks: no extra boss, Taisabachi, or Taisabachi then
# Hibachi, from deaths, bombs used and bosses finished with a full red gauge.
# Always pick the last (store 2 for the player).
PATCHES += [
    (0x0C2B9270, 0xD813, 0x9020, "both extra bosses"),
    (0x0C2B9272, 0x480B, 0xE202, "both extra bosses"),
    (0x0C2B9274, 0x6493, 0xAFF3, "both extra bosses"),
    (0x0C2B9276, 0x6493, 0x0A26, "both extra bosses"),
]

# Shots: every bullet that damages an enemy adds a hit. The shot damage code
# calls the hit handler with no event (points only); send it to added code.
PATCHES += [
    (0x0C213024, HIT_HANDLER >> 16, CAVE3_RUN >> 16, "shot hit handler, high"),
    (0x0C213026, HIT_HANDLER & 0xFFFF, CAVE3_RUN & 0xFFFF, "shot hit handler, low"),
]


def build_cave3():
    """Shot hit: give the points as before, then register a weapon contact worth
    no hits (keeps the chain alive, as the laser does) and add one hit."""
    code = [
        0x2F86,  # mov.l r8,@-r15
        0x4F22,  # sts.l pr,@-r15
        0x6843,  # mov r4,r8
        0xD009,  # mov.l =HIT_HANDLER,r0
        0x400B,  # jsr @r0               ; the original call
        0x0009,  #  nop
        0x6483,  # mov r8,r4
        0xD608,  # mov.l =event,r6
        0xD006,  # mov.l =HIT_HANDLER,r0
        0x400B,  # jsr @r0               ; contact event
        0xE500,  #  mov #0,r5            ; no extra points
        0x2008,  # tst r0,r0
        0x8904,  # bt done               ; handler refused (no active player)
        0x6483,  # mov r8,r4
        0xE501,  # mov #1,r5
        0xD005,  # mov.l =ADD_HITS,r0
        0x400B,  # jsr @r0
        0xE600,  #  mov #0,r6
        0x4F26,  # done: lds.l @r15+,pr
        0x000B,  # rts
        0x68F6,  #  mov.l @r15+,r8
        0x0009,  # padding
    ]
    event = CAVE3_RUN + len(code) * 2 + 12
    # event: type 1 (weapon contact), 0 hits, hit value 11 (as the laser), 0, 0
    return (struct.pack(">%dH" % len(code), *code)
            + struct.pack(">III", HIT_HANDLER, event, CAVE27_RUN)
            + struct.pack(">5I", 1, 0, 11, 0, 0))

# The hyper button: the game's "just pressed" test is replaced by a jump to
# added code. It starts one instruction in: the game also jumps straight to
# BUTTON_TEST + 2 (from 0x0C21060A and 0x0C210652), so both ways in must reach
# the jump.
for _i, (_old, _new) in enumerate(zip(
        (0xD43D, 0x6042, 0x2608, 0x8D02, 0xE040),
        (0xD001, 0x402B, 0x0009, CAVE24_RUN >> 16, CAVE24_RUN & 0xFFFF))):
    PATCHES.append((BUTTON_TEST + 2 + 2 * _i, _old, _new,
                    "hold hyper button: jump to added code"))
# Bullets shot down in hyper fill the hyper bar and add a hit.
PATCHES.append((0x0C1F9F64, CANCEL_CALL >> 16, CAVE6_RUN >> 16, "bullet cancel, high"))
PATCHES.append((0x0C1F9F66, CANCEL_CALL & 0xFFFF, CAVE6_RUN & 0xFFFF, "bullet cancel, low"))

# Shot-down bullets fire back in every style, as they do in Strong. The game
# reads the setting from the player (0x0C1EFDC0); point that read at ours.
PATCHES.append((0x0C1F9D58, 0x0C1E, CAVE20_RUN >> 16, "revenge bullets in every style, high"))
PATCHES.append((0x0C1F9D5A, 0xFDC0, CAVE20_RUN & 0xFFFF, "revenge bullets in every style, low"))

# The digit that spins round the ship as hyper starts. The game lists one set of
# 16 flip frames per level and only lists levels 1 to 5, though the images for
# 6 to 9 are there too. Give that one routine the real level and a longer list.
PATCHES.extend([
    (0x0C2123F0, 0x0C1F, CAVE21_RUN >> 16, "hyper digit 6-9: real level, high"),
    (0x0C2123F2, 0x5200, CAVE21_RUN & 0xFFFF, "hyper digit 6-9: real level, low"),
    (0x0C212400, 0x0C48, CAVE21_RUN >> 16, "hyper digit 6-9: digit list, high"),
    (0x0C212402, 0x4D64, (CAVE21_RUN + 8) & 0xFFFF, "hyper digit 6-9: digit list, low"),
])

# The hyper meter's drain speed is listed for levels 0 to 5 only, and the code
# that drains it reads the real level: 6 to 9 read past the end and drained
# twice as fast. Give it both lists carried on to 9, matching level 5.
for _literal, _old, _new, _what in [(0x0C1F3090, 0xD5F0, CAVE22_RUN, "normal"),
                                    (0x0C1F3094, 0xD608, CAVE22_RUN + 40, "other")]:
    PATCHES.extend([
        (_literal, 0x0C40, _new >> 16, "hyper length 6-9, %s list, high" % _what),
        (_literal + 2, _old, _new & 0xFFFF, "hyper length 6-9, %s list, low" % _what),
    ])

# Score past 13 digits. The score is 32 single digits, capped at 13 nines. Raise
# the cap to 35,999,999,999,999 and, where the 13th place is 10 to 35, draw it
# as a letter (10 = A ... 35 = Z). Three routines draw the score.
PATCHES.append((0x0C40D6B4, 0x0900, 0x0503, "score cap: Z999999999999"))
for _literal, _offset, _what in [(0x0C1E5588, 0x00, "in-game score"),
                                 (0x0C1E54E8, 0x80, "outlined score"),
                                 (0x0C2BFF98, 0x100, "ranking score")]:
    PATCHES.extend([
        (_literal, 0x0C1E, (CAVE23_RUN + _offset) >> 16, "letters, %s, high" % _what),
        (_literal + 2, 0x4350, (CAVE23_RUN + _offset) & 0xFFFF, "letters, %s, low" % _what),
    ])

# Hyper levels go to 9 (was 5). Weapons, lasers and the screen ask for the
# level through one getter, which keeps answering 5 at most.
PATCHES.extend([
    (0x0C1F52E4, 0xEC04, 0xEC08, "hyper level up to 9: test"),
    (0x0C1F52F0, 0xE605, 0xE609, "hyper level up to 9: cap"),
    (0x0C1F5308, 0x32C7, 0x4215, "hyper level up to 9: keep the table in range"),
])
for _i, (_old, _new) in enumerate(zip(
        (0x2FE6, 0x747C, 0x5042, 0x6EF3, 0x6FE3, 0x000B, 0x6EF6),
        (0x747C, 0x5042, 0xE105, 0x3017, 0x8B00, 0x6013, 0x000B))):
    PATCHES.append((0x0C1F5200 + 2 * _i, _old, _new, "hyper level read back as 5 at most"))


def assemble(items):
    """SH-3 words with labels and literals. Items: a word; ("label", name);
    ("lit", register, value); ("bt", "bf" or "bra", label)."""
    labels, at = {}, 0
    for item in items:
        if isinstance(item, tuple) and item[0] == "label":
            labels[item[1]] = at
        else:
            at += 1
    size = at + at % 2
    code, literals = [], []
    for item in items:
        if not isinstance(item, tuple):
            code.append(item)
        elif item[0] == "lit":
            if item[2] not in literals:
                literals.append(item[2])
            address = size * 2 + 4 * literals.index(item[2])
            disp = (address - ((len(code) * 2 + 4) & ~3)) // 4
            code.append(0xD000 | item[1] << 8 | disp)
        elif item[0] == "bra":
            code.append(0xA000 | (labels[item[1]] - (len(code) + 2)) & 0xFFF)
        elif item[0] in ("bt", "bf"):
            disp = labels[item[1]] - (len(code) + 2)
            code.append((0x8900 if item[0] == "bt" else 0x8B00) | disp & 0xFF)
    code += [0x0009] * (size - len(code))
    return (struct.pack(">%dH" % len(code), *code)
            + struct.pack(">%dI" % len(literals), *literals))


# Power style gets Strong style's enemy fire: the game then picks table
# variant 2 (word at 0x0C2AAB22: mov #0,r4 -> mov #2,r4). That also turns on a
# "Strong" flag which the player code reads, so the player code is pointed at
# our own getters, which still answer 0 in Power.
PATCHES.append((0x0C2AAB22, 0xE400, 0xE402, "Power: Strong's enemy fire"))
# A second setting, 1 in Power and 2 in Strong, decides things such as whether
# enemies fire spreads. Its first copy becomes 2 in Power; the second copy,
# which the game does not read, keeps the old value for the player code.
PATCHES.append((0x0C2AAB1C, 0x2782, 0x2742, "Power: Strong's enemy setting"))
for _a in (0x0C1EFF48, 0x0C1EFFB8, 0x0C1F1168, 0x0C1F1DA4):
    PATCHES.append((_a + 2, 0x57B8, 0x57BC, "player code keeps the old setting"))
FLAG_GETTERS = [  # (game getter, offset in CAVE7, literals that call it)
    (0x0C1EFDC0, 0, (0x0C1F24C4, 0x0C1F2B50, 0x0C1F36C8, 0x0C1F4000, 0x0C1F4044,
                     0x0C1F53D4, 0x0C1F5764, 0x0C1F5808, 
                     0x0C1F88FC, 0x0C1F8A70, 0x0C20819C,  # not 0x0C1F9D58: see below
                     0x0C20C540, 0x0C20E4DC, 0x0C20FDEC)),
    (0x0C1EFDF0, 1, (0x0C1F4AD0,)),
]
for _getter, _n, _literals in FLAG_GETTERS:
    _new = CAVE7_RUN + 32 * _n
    for _a in _literals:
        PATCHES.append((_a, _getter >> 16, _new >> 16, "Strong flag getter, high"))
        PATCHES.append((_a + 2, _getter & 0xFFFF, _new & 0xFFFF, "Strong flag getter, low"))


def build_cave7():
    """Two copies of the game's flag getters that return 0 in Power style."""
    def getter(field):
        return assemble([
            ("lit", 1, STYLE_GROUP), 0x6012, 0x8801, ("bt", "zero"),
            0x7440, 0x000B, field,           # as the original getter
            ("label", "zero"), 0x000B, 0xE000,
        ])
    a, b = getter(0x504A), getter(0x504B)    # mov.l @(40 / 44,r4),r0
    a += bytes(-len(a) % 32)
    return a + b


# Hidden bees are always gold, and picking one up also gives a hyper charge (the
# amount a green bee gave) and a bomb. A bomb item fills the whole bomb stock.
# The game's pointers to its routines are aimed at added code.
CAVE8 = 0x301500
CAVE8_RUN = 0x80000000 + CAVE8
BEE_STATE = 0xBC           # in a bee object: (2, 1) is gold, (0, 0) is green
BEE_PICKUP = 0x0C237C10
GAIN_HYPER = 0x0C1F5530    # gain_hyper(player, amount, kind)
ADD_BOMB = 0x0C1F4220      # the game's "bomb stock + 1"
MAX_BONUS = 0x0C1F4100     # max_bonus(player, 1): switch it on, or one step up
BEE_HOOKS = [  # (literal, game routine it holds, slot in CAVE8)
    (0x0C236DCC, 0x0C237780, 0), (0x0C236EB8, 0x0C237DF0, 1),
    (0x0C236DBC, BEE_PICKUP, 2), (0x0C236EA8, BEE_PICKUP, 2),
    (0x0C23757C, ADD_BOMB, 3),
]
for _literal, _game, _slot in BEE_HOOKS:
    _new = CAVE8_RUN + 128 * _slot
    PATCHES.append((_literal, _game >> 16, _new >> 16, "bee and bomb item, high"))
    PATCHES.append((_literal + 2, _game & 0xFFFF, _new & 0xFFFF, "bee and bomb item, low"))


def build_cave8():
    def gold(obj):  # obj register: write the gold state
        return [("lit", 1, BEE_STATE), 0x6203 | obj << 4, 0x321C,
                0xE002, 0x2202, 0xE001, 0x1201,
                0x72FC, 0xE05A, 0x2202]  # keep the colour timer (obj+0xB8) full

    def update(routine):  # every frame: make it gold, then the game's routine
        return assemble(gold(4) + [("lit", 0, routine), 0x402B, 0x0009])

    pickup = assemble(
        [0x2F86, 0x4F22, 0x5842]                       # r8 = the player
        + gold(6)
        + [("lit", 0, BEE_PICKUP), 0x400B, 0x0009,     # the game's pickup
           0x2F06,
           0x6483, 0xE566, 0xE602, ("lit", 0, GAIN_HYPER), 0x400B, 0x0009,
           0x848A, 0x8801, ("bt", "bonus"),            # Power has no bombs
           0x8487, 0x6103, 0x8486, 0x3013, ("bt", "bonus"), # stock full
           0x7001, 0x8086,
           ("bra", "done"), 0x0009,
           ("label", "bonus"),            # Maximum bonus: x2, then one more each
           0x6483, 0xE501, ("lit", 0, MAX_BONUS), 0x400B, 0x0009,
           ("label", "done"), 0x60F6, 0x4F26, 0x000B, 0x68F6])
    bomb_item = assemble([                             # r4 = the player
        0x844A, 0x8801, ("bt", "game"),
        0x8447, 0x8046, 0x000B, 0xE001,                # stock = maximum
        ("label", "game"), ("lit", 0, ADD_BOMB), 0x402B, 0x0009,
    ])
    parts = [update(0x0C237780), update(0x0C237DF0), pickup, bomb_item]
    assert all(len(p) <= 128 for p in parts)
    return b"".join(p + b"\xff" * (128 - len(p)) for p in parts)


# 1.51's GP gain: every weapon contact (event type 0 or 1) adds the max hit count
# to GP, or half of it outside hyper. The hit handler's event dispatch jumps to
# added code, which does this and then carries on as before.
CAVE9 = 0x301700
CAVE9_RUN = 0x80000000 + CAVE9
for _i, (_old, _new) in enumerate(zip(
        (0x62C2, 0xE404, 0x3246, 0x8B02, 0x528E, 0xA0B2),
        (0xD101, 0x412B, 0x0009, 0x0009, CAVE9_RUN >> 16, CAVE9_RUN & 0xFFFF))):
    PATCHES.append((0x0C1F36A4 + 2 * _i, _old, _new, "max hit GP: jump to added code"))


def build_cave9():
    """In: r8 = player, r12 = event, r10 = in hyper."""
    return assemble([
        0x62C2,                          # r2 = event type
        0xE001, 0x3206, ("bt", "skip"),  # only types 0 and 1
        ("lit", 0, 0x21C), 0x048E,       # r4 = max hit
        0x2AA8, ("bf", "add"), 0x4421,   # half outside hyper
        ("label", "add"),
        ("lit", 0, 0x1D8), 0x018E, 0x314C, 0x0816,   # GP += r4
        ("label", "skip"),
        0xE404, 0x3246, ("bf", "table"),  # the replaced instructions
        0x528E, ("lit", 0, 0x0C1F3816), 0x402B, 0x0009,
        ("label", "table"), ("lit", 0, 0x0C1F36B2), 0x402B, 0x0009,
    ])


# Max hit carries into the next stage, as in 1.51. The stage-start caller of the
# player setup is sent through added code that saves and restores it. The other
# callers (new game) still clear it.
CAVE10 = 0x301780
CAVE10_RUN = 0x80000000 + CAVE10
PLAYER_SETUP = 0x0C1F2090
PATCHES.append((0x0C1F24C0, PLAYER_SETUP >> 16, CAVE10_RUN >> 16, "keep max hit, high"))
PATCHES.append((0x0C1F24C2, PLAYER_SETUP & 0xFFFF, CAVE10_RUN & 0xFFFF, "keep max hit, low"))

def build_cave10():
    """r4 = player."""
    return assemble([
        0x4F22, ("lit", 0, 0x21C), 0x014E, 0x2F16, 0x2F46,
        ("lit", 1, PLAYER_SETUP), 0x410B, 0x0009,
        0x64F6, 0x61F6, ("lit", 0, 0x21C), 0x0416,
        0x4F26, 0x000B, 0x0009,
    ])


CAVE11 = 0x301800           # Power bomb item: one Maximum step
CAVE11_RUN = 0x80000000 + CAVE11
CAVE12 = 0x301880           # Bomb/Strong: one more bomb slot per death
CAVE12_RUN = 0x80000000 + CAVE12
CAVE13 = 0x301900           # warning footer text (too long for its old space)
CAVE13_RUN = 0x80000000 + CAVE13
CAVE14 = 0x301940           # Power: let the MAXIMUM banner show through
CAVE14_RUN = 0x80000000 + CAVE14
DRAW_SPRITE = 0x0C1E4350    # draw_sprite(id, x, y, layer)
BOMB_ITEM = 0x0C237400      # bomb item pickup(item); the player is at item+8
PLAYER_DEATH = 0x0C1F43A0   # what a death does to the player's bombs and bonus
FOOTER = "    %d/%d/%02d BLACK MATSURI" % BUILD_DATE

# (literal, game routine it holds, new code, description)
for _literal, _game, _new, _desc in [
        (0x0C236BD0, BOMB_ITEM, CAVE11_RUN, "Power bomb item step"),
        (0x0C20DFF0, PLAYER_DEATH, CAVE12_RUN, "bomb slot per death"),
        (0x0C489FD4, 0x0C3CFD90, CAVE13_RUN, "warning screen footer"),
        (0x0C48A00C, 0x0C3CFD90, CAVE13_RUN, "warning screen footer"),
        (0x0C2B3C0C, DRAW_SPRITE, CAVE14_RUN, "MAXIMUM banner behind the boxes")]:
    PATCHES.append((_literal, _game >> 16, _new >> 16, _desc + ", high"))
    PATCHES.append((_literal + 2, _game & 0xFFFF, _new & 0xFFFF, _desc + ", low"))


# Title screen after a coin: BLACK LABEL / BLACK MATSURI in place of the ranking
# lines. Black Label puts every original word back in RAM; Matsuri writes the
# changes again.
CAVE15 = 0x301A00           # menu: read up/down, switch, draw
CAVE16 = 0x301B00           # outlined text
CAVE17 = 0x301C00           # menu strings
CAVE15_RUN, CAVE16_RUN, CAVE17_RUN = (0x80000000 + c for c in (CAVE15, CAVE16, CAVE17))
CAVE18 = 0x301C80           # after-coin title screen, then the menu
CAVE19 = 0x301CC0           # skip the ranking lines on that screen only
CAVE18_RUN, CAVE19_RUN = 0x80000000 + CAVE18, 0x80000000 + CAVE19
TITLE_DRAW = 0x0C2337C0     # draws the title screen, demo and after a coin
TITLE_RANKING = 0x0C233440  # draws the ranking lines, called by TITLE_DRAW
PAD_PRESSED = (0x0C1DC9CC, 0x0C1DCA10)    # new presses, 1P and 2P: 1 up, 2 down
GET_COLOUR, SET_COLOUR, DRAW_TEXT = 0x0C1DD118, 0x0C1DD104, 0x0C1DD12C
MENU_ITEMS = ("  BLACK LABEL", "> BLACK LABEL", "  BLACK MATSURI", "> BLACK MATSURI")
GREY, YELLOW, OUTLINE = 0x808080, 0x806020, 0x101010
for _literal, _game, _new in [(0x0C233D80, TITLE_DRAW, CAVE18_RUN),     # after a coin
                             (0x0C2338C8, TITLE_RANKING, CAVE19_RUN)]:
    PATCHES.append((_literal, _game >> 16, _new >> 16, "title menu, high"))
    PATCHES.append((_literal + 2, _game & 0xFFFF, _new & 0xFFFF, "title menu, low"))


def fixed(patch):
    """Changes that stay in both modes: the menu itself and the screen text."""
    return patch[3].startswith(("title menu", "boot header", "warning screen"))


def switchable():
    return [p for p in PATCHES if not fixed(p)]


def build_cave17():
    out, at = b"", []
    for text in MENU_ITEMS:
        at.append(CAVE17_RUN + len(out))
        out += text.encode("ascii") + b"\0" * (4 - len(text) % 4)
    return out, at


def build_cave15():
    label, label_on, matsuri, matsuri_on = build_cave17()[1]
    table = FLASH_BASE + STUB + 28      # first entry, after the loader's code
    mark, _old, mark_new, _desc = switchable()[0]   # tells which mode RAM is in

    def call(address):
        return [("lit", 0, address), 0x400B, 0x0009]

    return assemble([
        0x2F86, 0x2F96, 0x2FA6, 0x2FB6, 0x2FC6, 0x2FD6, 0x2FE6, 0x4F22,
        ("lit", 1, PAD_PRESSED[0]), 0x6012,
        ("lit", 1, PAD_PRESSED[1]), 0x6212, 0x202B,     # r0 = either pad
        0xC803, ("bt", "draw"),                         # no up or down
        0xE504,                                         # down: the new words
        0xC801, ("bt", "apply"),
        0xE506,                                         # up: the original words
        ("label", "apply"),
        ("lit", 1, table), ("lit", 6, len(switchable())),
        ("label", "next"),
        0x6212, 0x6313, 0x335C, 0x6431, 0x2241, 0x7108, 0x4610, ("bf", "next"),
        ("label", "draw"),
        ("lit", 1, mark), 0x6211, 0x622D, ("lit", 3, mark_new),
        ("lit", 8, label), ("lit", 9, GREY), ("lit", 10, matsuri_on), ("lit", 11, YELLOW),
        0x3230, ("bt", "chosen"),                       # Matsuri
        ("lit", 8, label_on), ("lit", 9, YELLOW), ("lit", 10, matsuri), ("lit", 11, GREY),
        ("label", "chosen"),
    ] + call(GET_COLOUR) + [0x6E03,
        0xE434, ("lit", 5, 188), 0x6683, 0x6793] + call(CAVE16_RUN) + [
        0xE434, ("lit", 5, 204), 0x66A3, 0x67B3] + call(CAVE16_RUN) + [
        0x64E3] + call(SET_COLOUR) + [
        0x4F26, 0x6EF6, 0x6DF6, 0x6CF6, 0x6BF6, 0x6AF6, 0x69F6, 0x68F6,
        0x000B, 0x0009,
    ])


def build_cave16():
    """r4, r5 = position, r6 = string, r7 = colour."""
    def call(address):
        return [("lit", 0, address), 0x400B, 0x0009]

    def draw(dx, dy):
        return ([0x6483, 0x7400 | dx & 0xFF, 0x6593, 0x7500 | dy & 0xFF,
                 ("lit", 6, 0xF0), 0x67A3] + call(DRAW_TEXT))

    body = [0x2F86, 0x2F96, 0x2FA6, 0x2FB6, 0x4F22,
            0x6843, 0x6953, 0x6A63, 0x6B73,
            ("lit", 4, OUTLINE)] + call(SET_COLOUR)
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        body += draw(dx, dy)
    body += [0x64B3] + call(SET_COLOUR) + draw(0, 0)
    return assemble(body + [0x4F26, 0x6BF6, 0x6AF6, 0x69F6, 0x68F6, 0x000B, 0x0009])


def build_cave18():
    """Draw the title screen as usual, then the menu."""
    return assemble([0x4F22, ("lit", 0, TITLE_DRAW), 0x400B, 0x0009,
                     ("lit", 0, CAVE15_RUN), 0x400B, 0x0009,
                     0x4F26, 0x000B, 0x0009])


def build_cave19():
    """No ranking lines when the title screen was drawn by build_cave18, whose
    return address is then still in pr."""
    return assemble([0x002A, ("lit", 1, CAVE18_RUN + 8), 0x3010, ("bt", "skip"),
                     ("lit", 2, TITLE_RANKING), 0x422B, 0x0009,
                     ("label", "skip"), 0x000B, 0x0009])


def build_cave11():
    """r4 = the bomb item. In Power style each one is a Maximum step:
    x2 first, then one more, up to x9."""
    return assemble([
        0x2F86, 0x2F96, 0x4F22, 0x5842,                # r8 = the player
        ("lit", 0, 0x2B4), 0x098E, 0x2998, ("bt", "call"),
        ("lit", 0, 0x2C4), 0x098E,                     # r9 = xN before, or 0
        ("label", "call"), ("lit", 0, BOMB_ITEM), 0x400B, 0x0009, 0x2F06,
        0x848A, 0x8801, ("bf", "done"),
        0x6483, 0xE500, ("lit", 0, MAX_BONUS), 0x400B, 0x0009,  # switch it on
        0x2998, ("bf", "add"),
        0xE902, ("bra", "store"), 0x0009,
        ("label", "add"), 0x7901, 0xE109, 0x3917, ("bf", "store"), 0xE909,
        ("label", "store"), ("lit", 0, 0x2C4), 0x0896,
        ("label", "done"), 0x60F6, 0x4F26, 0x69F6, 0x000B, 0x68F6,
    ])


def build_cave12():
    """r4 = the player. Bomb and Strong gain a bomb slot, up to 6."""
    return assemble([
        0x844A, 0x8801, ("bt", "game"),
        0x8447, 0xE106, 0x3013, ("bt", "game"),
        0x7001, 0x8047,
        ("label", "game"), ("lit", 1, PLAYER_DEATH), 0x412B, 0x0009,
    ])


def build_cave13():
    text = FOOTER.encode("ascii") + b"\0"
    return text + b"\0" * (-len(text) % 4)


def build_cave14():
    """Draws a bottom display sprite, except the solid backing of the NORMAL
    and BOOST boxes (2ac9, 2aca) while the Maximum banner is behind them."""
    return assemble([
        ("lit", 1, 0x2AC9), 0x6043, 0x3018, 0xE101, 0x3016, ("bt", "draw"),
        0xE044, 0x01EE, ("lit", 0, 0x2B4), 0x011E,     # the player's Maximum
        0x2118, ("bt", "draw"),
        ("lit", 5, 0x07000000),                        # off the screen
        ("label", "draw"), ("lit", 1, DRAW_SPRITE), 0x412B, 0x0009,
    ])


def build_cave5():
    """The hyper button, replacing the game's "just pressed" test.
    Outside hyper: a press or a held button starts one (the game checks the
    gauge). In hyper only a press made during that hyper counts: the hyper
    ends when it is let go, if it was a tap, or a longer hold with the hyper
    bar not yet full. So a button held from one hyper into the next can be let
    go freely. State byte: 0 nothing, 0x80 + frames held, 0xFF end as soon as
    possible."""
    return assemble([
        # GP back to the cap as soon as a bomb is over (this runs every frame)
        ("lit", 1, 0x0C717428 + 0x1D8), 0x6212, ("lit", 3, GP_MAX),
        0x3236, ("bf", "gpok"),
        ("lit", 0, 0x0C717428 + 0x1C), 0x6002, 0x2008, ("bf", "gpok"), 0x2132,
        ("label", "gpok"),
        0x56EC, ("lit", 0, HYPER_MASK), 0x6302,  # r6 = pressed, r3 = mask
        0xE040, 0x02EE, 0x522C,                  # r2 = player
        # Maximum: its xN is never below x2 while on, and is forgotten
        # (back to 1) once it is gone (autobomb, miss)
                ("lit", 0, 0x2B4), 0x012E, ("lit", 0, 0x2C4), 0x2118, ("bt", "maxoff"),
        0x012E, 0xE402, 0x3143, ("bt", "maxok"), ("bra", "store"), 0x6143,
        # 1, never 0: switching it on takes one away, and 0 would wrap into a
        # huge score bonus
        ("label", "maxoff"), 0xE101,
        ("label", "store"), 0x0216,
        ("label", "maxok"),
        ("lit", 1, BUTTON_STATE), ("lit", 0, P1_HYPER_LEVEL - 0x84),
        0x3200, ("bt", "p1"), 0x7120,            # player 2: next byte
        ("label", "p1"), 0x6010, 0x640C,         # r4 = state
        ("lit", 0, 0x25C), 0x052E, 0x2558, ("bf", "hyper"),
        0xE000, 0x2100,                          # outside hyper: forget
        0x55EE, 0x2538, ("bf", "yes"),           # held, or
        0x2638, ("bf", "yes"),                   # pressed: start one
        ("bra", "no"), 0x0009,
        ("label", "hyper"), 0x2638, ("bt", "nopress"),
        0xE081, 0x2100, ("bra", "no"), 0x0009,   # pressed in hyper
        ("label", "nopress"), 0x2448, ("bt", "no"),       # no press to follow
        0x604E, 0x88FF, ("bt", "yes"),           # already ending
        0x55EE, 0x2538, ("bt", "released"),
        0x6043, 0xC97F, 0x8864, ("bt", "kept"), 0x7401,  # count up to 100
        ("label", "kept"), 0x2140, ("bra", "no"), 0x0009,
        ("label", "released"), 0xE000, 0x2100,   # forget it
        0x6043, 0xC97F, 0xE700 | TAP_FRAMES, 0x3072, ("bf", "end"),  # tap
        ("lit", 0, 0x250), 0x052E, ("lit", 0, 512),
        0x3502, ("bt", "no"),                    # long, bar full: carry on
        # The game refuses to end a hyper in its first second or so: 0xFF
        # keeps asking until it does.
        ("label", "end"), 0xE0FF, 0x2100,
        ("label", "yes"), 0xE040, 0x06EE,        # the game starts or ends it
        ("lit", 0, BUTTON_YES), 0x402B, 0x0009,
        ("label", "no"), 0x56EC, ("lit", 0, BUTTON_NO), 0x402B, 0x0009,
    ])


def build_cave6():
    """Make the usual call, then, if player 1 is in hyper, add 2 to the hyper
    bar (0x250, 512 is full) and one hit."""
    player = P1_HYPER_LEVEL - 0x84
    return assemble([
        0x2F86, 0x2F96, 0x4F22,
        ("lit", 0, CANCEL_CALL), 0x400B, 0x0009, 0x6903,
        ("lit", 8, player),
        ("lit", 0, 0x25C), 0x018E, 0x2118, ("bt", "done"),
        ("lit", 0, 0x250), 0x018E, 0x7102, ("lit", 2, 512),
        0x3127, ("bf", "store"), 0x6123,
        ("label", "store"), 0x0816,
        0x6483, 0xE501, 0xE600, ("lit", 0, CAVE27_RUN), 0x400B, 0x0009,
        ("label", "done"), 0x6093, 0x4F26, 0x69F6, 0x000B, 0x68F6,
    ])


def build_cave20():
    """What each bullet reads as it is cancelled in hyper: the "fire back"
    setting. Strong style has it on, so answer on for every style."""
    return assemble([0x000B, 0xE001])                 # rts ; mov #1,r0


def build_cave21():
    """At +0, the hyper level as stored, 1 to 9. At +8, the first flip frame
    of each level's digit (index 0 unused), 16 frames apart."""
    getter = assemble([0x747C, 0x000B, 0x5042, 0x0009])
    frames = [0] + [0x2AEC + 16 * n for n in range(9)]
    return getter + struct.pack(">10I", *frames)


def build_cave22():
    """Frames the meter waits between drain steps, per level 0 to 9: the normal
    list at +0, the other game mode's at +40."""
    return struct.pack(">20I", 0, *[1] * 9, *[0] * 10)


def build_cave23():
    """Stand in for the sprite call of three score drawers. When the call is for
    the 13th digit and the 13th and 14th together are 10 or more, ask for a
    letter instead."""
    draw = [("label", "go"), ("lit", 1, DRAW_SPRITE), 0x412B, 0x0009]
    # r2 = the 13th digit. r0 = it plus 10 times the 14th; leave if under 10.
    value = [0x8421, 0x6103, 0x4008, 0x301C, 0x4000, 0x6120, 0x301C,
             0xE10A, 0x3013, ("bf", "go")]
    # In-game score: r11 = place + 1, r8 = just past the digit. Font is ASCII.
    hud = [0x60B3, 0x880D, ("bf", "go"), 0x6283, 0x72FF, *value,
           0xE437, 0x340C, *draw]
    # Outlined drawer: only its digit call, r10 = place, r12 = the digit, and
    # only when it is using the ASCII font.
    outlined = [0x002A, ("lit", 1, 0x0C1E539C), 0x3010, ("bf", "go"),
                0x60A3, 0x880C, ("bf", "go"), 0x62C3,
                0x6120, 0x6343, 0x3318, 0xE130, 0x3310, ("bf", "go"), *value,
                0xE437, 0x340C, *draw]
    # Ranking and name entry: two calls per digit (outline, then fill), r12 =
    # place + 1, r11 = the digit (just past it on the second). The letters are
    # the name entry's, 8 dots wider than the digits, so move them left by 4.
    ranking = [0x60C3, 0x880D, ("bf", "go"), 0x002A, 0x62B3,
               ("lit", 1, 0x0C2BFE62), 0x3010, ("lit", 3, 0x27E0 - 10), ("bt", "found"),
               ("lit", 1, 0x0C2BFE82), 0x3010, ("bf", "go"), 0x72FF,
               ("lit", 3, 0x27C6 - 10),
               ("label", "found"), *value, 0x6433, 0x340C,
               ("lit", 1, 0x40000), 0x3518, *draw]
    code = b""
    for part in (hud, outlined, ranking):
        piece = assemble(part)
        assert len(piece) <= 0x80
        code += piece if part is ranking else piece + bytes(0x80 - len(piece))
    return code


def build_cave24():
    """Every frame, per player: count a hyper each time the level changes to a
    new one (up to 9), forget the count while the score is still zero, then go
    on to the hyper button code."""
    return assemble([
        0xE040, 0x02EE, 0x522C,                  # r2 = player
        ("lit", 1, 0x0C717428), 0x3210, ("lit", 3, RANK_STATE), ("bt", "p1"),
        0x7340,                                  # player 2
        ("label", "p1"),
        0xE040, 0x012E, 0xE044, 0x072E, 0x217B, 0xE048, 0x072E, 0x217B,
        0x2118, ("bf", "keep"), 0x2310,          # no score yet: count 0
        ("label", "keep"),
        ("lit", 0, 0x84), 0x012E,                # r1 = level
        0x6733, 0x7720, 0x6070, 0x3010, ("bt", "done"),
        0x2710, 0x2118, ("bt", "done"),          # remember it; 0 = not in hyper
        0x6030, 0x8809, ("bt", "done"), 0x7001, 0x2300,
        ("label", "done"), ("lit", 0, CAVE5_RUN), 0x402B, 0x0009,
    ])


def build_cave26():
    """Hyper hit add: twice the hits, then the game's own add-hits routine."""
    return assemble([
        0x355C,                                  # add r5,r5
        ("lit", 1, ADD_HITS),
        0x412B,                                  # jmp @r1
        0x0009,                                  #  nop
    ])


def build_cave27():
    """A shot bullet's own hit, or a shot-down bullet's: 2 instead of 1 while the player is in hyper."""
    return assemble([
        ("lit", 0, 0x25C),
        0x004E,                                  # mov.l @(r0,r4),r0   ; in hyper
        0x2008,                                  # tst r0,r0
        ("bt", "add"),
        0x7501,                                  # add #1,r5
        ("label", "add"),
        ("lit", 1, ADD_HITS),
        0x412B,                                  # jmp @r1
        0x0009,                                  #  nop
    ])


def build_cave25():
    """One shot-down bullet's share of the danger laser countdown, in place of
    the game's "countdown -= level". Goes back to the spawn code when the
    countdown runs out and fewer than 14 danger lasers are alive (1.51 counts
    its enemy beams; Black Label's list of those was not found)."""
    return assemble([
        ("lit", 0, 0xC4), 0x04AE,                # player number
        ("lit", 1, 0x320), 0x0417, 0x041A,       # r4 = player record
        ("lit", 1, 0x0C717428), 0x341C,
        ("lit", 0, 0x84), 0x034E,                # r3 = hyper level
        0xE105, 0x3317, ("bf", "low"), 0xE305,   # at most 5
        ("label", "low"),
        0xE101, 0x3317, ("bf", "one"), 0x73FF,   # less 1, level 1 stays 1
        ("label", "one"),
        ("lit", 1, 0x0C717428), 0x3410, ("lit", 2, RANK_STATE), ("bt", "p1"),
        0x7240,
        ("label", "p1"),
        0x6020, 0xE107, 0x3013, ("bf", "rank"), 0x73FE,   # 7th hyper on
        ("label", "rank"), 0x4315, ("bf", "out"),
        ("lit", 2, 0x0C746980), 0x6022, 0x3038, 0x2202, 0x4015, ("bt", "out"),
        0xE500,                                  # count the live lasers
        ("lit", 6, 0x0C7EC2C4), ("lit", 7, 128), ("lit", 1, 0x20BC),
        ("label", "loop"), 0x6062, 0x2008, ("bt", "other"),
        0x5061, 0x884E, ("bf", "other"), 0x7501,     # type 0x4E
        ("label", "other"), 0x361C, 0x77FF, 0x2778, ("bf", "loop"),
        0xE10E, 0x3513, ("bf", "spawn"),
        ("lit", 1, 0x0C746988), 0x6012, 0x2202,  # full: reload, no laser
        ("label", "out"), ("lit", 0, 0x0C1F9EDE), 0x402B, 0x0009,
        ("label", "spawn"), ("lit", 0, 0x0C1F9E80), 0x402B, 0x0009,
    ])


def build_stub():
    """SH-3 big-endian: write each table entry to RAM, then enter the game."""
    code = [
        0xC706,  # mova table,r0
        0x6103,  # mov r0,r1
        0x6216,  # loop: mov.l @r1+,r2      ; address, 0 ends the table
        0x2228,  # tst r2,r2
        0x8903,  # bt done
        0x6315,  # mov.w @r1+,r3           ; value
        0x7102,  # add #2,r1
        0xAFF9,  # bra loop
        0x2231,  #  mov.w r3,@r2           ; (delay slot)
        0xD001,  # done: mov.l entry,r0
        0x402B,  # jmp @r0
        0x0009,  #  nop
    ]
    out = struct.pack(">%dH" % len(code), *code)
    out += struct.pack(">I", GAME_ENTRY)
    # the title menu reads this table too, to switch the changes off and on
    for addr, old, new, _desc in switchable() + [p for p in PATCHES if fixed(p)]:
        out += struct.pack(">IHH", addr, new, old)
    return out + struct.pack(">I", 0)


def build_cave():
    """Cap the player's GP (r8 + 0x1D8) unless a bomb is running (r8 + 0x1C),
    then do the routine's own return."""
    return assemble([
        0x2888, ("bt", "done"),             # no player
        0x5287, 0x2228, ("bf", "done"),     # bomb running: no cap
        ("lit", 1, 0x1D8), 0x318C, 0x6212, ("lit", 3, GP_MAX),
        0x3236, ("bf", "done"), 0x2132,
        ("label", "done"),                  # the original epilogue
        0x7E0C, 0x6FE3, 0x4F26, 0x6EF6, 0x6DF6, 0x6CF6, 0x6BF6, 0x6AF6,
        0x69F6, 0x000B, 0x68F6,
    ])


def swap16(data):
    b = bytearray(data)
    b[0::2], b[1::2] = b[1::2], b[0::2]
    return b


def rom_patches():
    """[offset, old hex, new hex, description] on the unswapped u4.

    index.html applies this same table (see --write-web)."""
    stub = build_stub()
    cave = build_cave()
    cave3 = build_cave3()
    cave5, cave6 = build_cave5(), build_cave6()
    cave7 = build_cave7()
    cave8 = build_cave8()
    cave9 = build_cave9()
    cave10 = build_cave10()
    cave11, cave12, cave13 = build_cave11(), build_cave12(), build_cave13()
    cave14 = build_cave14()
    cave15, cave16, cave17 = build_cave15(), build_cave16(), build_cave17()[0]
    assert CAVE14 + len(cave14) <= CAVE15 and CAVE15 + len(cave15) <= CAVE16
    cave18, cave19 = build_cave18(), build_cave19()
    cave20 = build_cave20()
    cave21 = build_cave21()
    cave22 = build_cave22()
    cave23 = build_cave23()
    cave24 = build_cave24()
    cave25 = build_cave25()
    cave26 = build_cave26()
    cave27 = build_cave27()
    assert CAVE25 + len(cave25) <= CAVE26 and CAVE26 + len(cave26) <= CAVE27
    assert CAVE23 + len(cave23) <= CAVE24 and CAVE24 + len(cave24) <= CAVE25
    assert CAVE22 + len(cave22) <= CAVE23
    assert CAVE21 + len(cave21) <= CAVE22
    assert CAVE20 + len(cave20) <= CAVE21
    assert CAVE19 + len(cave19) <= CAVE20
    assert CAVE16 + len(cave16) <= CAVE17 and CAVE17 + len(cave17) <= CAVE18
    assert CAVE18 + len(cave18) <= CAVE19
    assert struct.unpack_from(">I", stub, 28)[0] == switchable()[0][0]
    assert CAVE13 + len(cave13) <= CAVE14
    assert CAVE11 + len(cave11) <= CAVE12 and CAVE12 + len(cave12) <= CAVE13
    assert CAVE10 + len(cave10) <= CAVE11
    assert CAVE9 + len(cave9) <= CAVE10
    assert CAVE8 + len(cave8) <= CAVE9
    assert CAVE7 + len(cave7) <= CAVE8
    assert CAVE5 + len(cave5) <= CAVE7
    assert CAVE6 + len(cave6) <= CAVE5
    assert CAVE3 + len(cave3) <= CAVE6
    assert STUB + len(stub) <= CAVE and CAVE + len(cave) <= CAVE3
    return [
        [ENTRY_PTR, struct.pack(">I", GAME_ENTRY).hex(),
         struct.pack(">I", FLASH_BASE + STUB).hex(), "boot: enter the game through the loader"],
        [STUB, "ff" * len(stub), stub.hex(), "loader in erased flash, with the RAM changes"],
        [CAVE, "ff" * len(cave), cave.hex(), "GP limit code in erased flash"],
        [CAVE3, "ff" * len(cave3), cave3.hex(), "shot hit code in erased flash"],
        [CAVE5, "ff" * len(cave5), cave5.hex(), "held button code in erased flash"],
        [CAVE6, "ff" * len(cave6), cave6.hex(), "bullet cancel code in erased flash"],
        [CAVE7, "ff" * len(cave7), cave7.hex(), "Strong flag code in erased flash"],
        [CAVE8, "ff" * len(cave8), cave8.hex(), "bee and bomb item code in erased flash"],
        [CAVE9, "ff" * len(cave9), cave9.hex(), "max hit GP code in erased flash"],
        [CAVE10, "ff" * len(cave10), cave10.hex(), "keep max hit code in erased flash"],
        [CAVE11, "ff" * len(cave11), cave11.hex(), "Power bomb item code in erased flash"],
        [CAVE12, "ff" * len(cave12), cave12.hex(), "bomb slot code in erased flash"],
        [CAVE13, "ff" * len(cave13), cave13.hex(), "warning footer text in erased flash"],
        [CAVE14, "ff" * len(cave14), cave14.hex(), "banner code in erased flash"],
        [CAVE15, "ff" * len(cave15), cave15.hex(), "title menu code in erased flash"],
        [CAVE16, "ff" * len(cave16), cave16.hex(), "title menu text code in erased flash"],
        [CAVE17, "ff" * len(cave17), cave17.hex(), "title menu strings in erased flash"],
        [CAVE18, "ff" * len(cave18), cave18.hex(), "title menu screen code in erased flash"],
        [CAVE19, "ff" * len(cave19), cave19.hex(), "title ranking skip code in erased flash"],
        [CAVE20, "ff" * len(cave20), cave20.hex(), "fire-back setting code in erased flash"],
        [CAVE21, "ff" * len(cave21), cave21.hex(), "hyper digit list in erased flash"],
        [CAVE22, "ff" * len(cave22), cave22.hex(), "hyper length lists in erased flash"],
        [CAVE23, "ff" * len(cave23), cave23.hex(), "score letter code in erased flash"],
        [CAVE24, "ff" * len(cave24), cave24.hex(), "hyper count code in erased flash"],
        [CAVE25, "ff" * len(cave25), cave25.hex(), "laser rule code in erased flash"],
        [CAVE26, "ff" * len(cave26), cave26.hex(), "double hyper contact code in erased flash"],
        [CAVE27, "ff" * len(cave27), cave27.hex(), "double hyper shot code in erased flash"],
    ]


def patch_u4(u4):
    for run in (CAVE_RUN, CAVE3_RUN, CAVE5_RUN, CAVE6_RUN, CAVE7_RUN, CAVE8_RUN, CAVE9_RUN,
                CAVE10_RUN, CAVE11_RUN, CAVE12_RUN, CAVE13_RUN, CAVE14_RUN,
                CAVE18_RUN, CAVE19_RUN):
        hooked = any(n == run >> 16 for _, _, n, _ in PATCHES)
        low = any(n == run & 0xFFFF for _, _, n, _ in PATCHES)
        literal = any(run.to_bytes(4, "big").hex() in p[2] for p in rom_patches())
        if not (hooked and low or literal):
            raise SystemExit("added code at %08x is never called" % run)
    rom = swap16(u4)  # the dump is byte-swapped
    for addr, old, new, desc in rom_patches():
        old, new = bytes.fromhex(old), bytes.fromhex(new)
        if rom[addr:addr + len(old)] != old:
            raise SystemExit("u4 %06x (%s): original bytes not found" % (addr, desc))
        rom[addr:addr + len(new)] = new
    return bytes(swap16(rom))


def write_web(parts):
    """Regenerate the generated block of index.html."""
    mra = next((ROOT / "mister").glob("*Matsuri.mra"))
    text = mra.read_text(encoding="utf-8")
    crc = "%08x" % zlib.crc32(patch_u4(parts["u4"]))
    if 'crc="%s"' % crc not in text:
        raise SystemExit("%s: u4 crc is not %s; update it first" % (mra.name, crc))
    files = {n: [size, "%08x" % c, hashlib.sha1(parts[n]).hexdigest()]
             for n, (size, c) in FILES.items()}
    if "Build %d)</name>" % BUILD not in text:
        raise SystemExit("%s: <name> does not say Build %d; update it first" % (mra.name, BUILD))
    values = {"BUILD": BUILD, "PATCHED_ZIP_NAME": "dfkbl151.zip", "MRA_NAME": mra.name,
              "FILES": files, "PATCHES": rom_patches(), "MRA_TEMPLATE": text}
    block = "".join("const %s = %s;\n" % (k, json.dumps(v)) for k, v in values.items())
    page = ROOT / "index.html"
    html = page.read_text(encoding="utf-8")
    head, rest = html.split("// BEGIN GENERATED\n", 1)
    tail = rest.split("// END GENERATED", 1)[1]
    page.write_text(head + "// BEGIN GENERATED\n" + block + "// END GENERATED" + tail,
                    encoding="utf-8", newline="\n")
    print("index.html updated")


def read_set(path):
    """Match parts by size and CRC32, not by name."""
    found = {}
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            for name, (size, crc) in FILES.items():
                if (info.file_size, info.CRC) == (size, crc):
                    found[name] = z.read(info)
    missing = sorted(set(FILES) - set(found))
    if missing:
        raise SystemExit("%s: missing or wrong: %s" % (path, ", ".join(missing)))
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", nargs="?", default=ROOT / "roms" / "dfkbl.zip")
    ap.add_argument("-o", "--output", default=ROOT / "work" / "dfkbl151.zip")
    ap.add_argument("--write-web", action="store_true", help="regenerate index.html")
    args = ap.parse_args()
    parts = read_set(args.source)
    if args.write_web:
        write_web(parts)
    parts["u4"] = patch_u4(parts["u4"])
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "w", zipfile.ZIP_DEFLATED) as z:
        for name in FILES:
            z.writestr(name, parts[name])
    print("build %d: %s  u4 crc32 %08x" % (BUILD, args.output, zlib.crc32(parts["u4"])))


if __name__ == "__main__":
    sys.exit(main())
