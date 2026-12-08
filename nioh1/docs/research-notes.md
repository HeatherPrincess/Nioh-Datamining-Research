# Nioh 1 research notes

Runtime-dump approach, same as Nioh 2 (`../../nioh2/docs/research-notes.md`).
All RVAs are for the Steam nioh.exe dumped on 2026-12-05 (`tools/dump_exe.py`, image base = live base). The file on
disk is SteamStub-wrapped; the dump is decrypted. archive_03 and archive_01 are scrambled (see below).

## Pipeline (game running, read-only)

```
python tools/dump_exe.py        # exe image for Ghidra (D:\ClaudeAiResources\GhidraProjects\Nioh1)
python tools/dump_tables.py     # dumps/table_NN.bin + summary.txt
python tools/dump_textmaps.py   # dumps/text/group_GG.bin, dumps/idmap_slotNN.bin
python tools/build_data.py      # data/*.csv
python tools/build_placements.py  # mapfiles/ (decoded archive_03), placements, enemy spawns, unused drop tables
python tools/tlsk_extract.py --icons-only  # icons/ (archive_13 TLSK3100 packs, same format as Nioh 2)
python tools/build_extras.py    # passives, sets, forge manuals
python tools/build_scripts.py   # script sources (disassembles every script, tools/mudscript.py)
python tools/build_abyss_floors.py  # The Abyss floor-clear rewards (exe table)
python tools/build_viewer.py    # viewer/data.js  (open viewer/index.html through a local http server)
```

Ghidra headless needs `GHIDRA_HEADLESS_MAXMEM=12G`: the 2 GB default runs out of heap during analysis.

## Table manager

Global at RVA **0x1871720** → 57 slot objects; object +0x428 = blob: `u32 ?, u32 count, records…` (records at +8;
some tables have a string pool after the records). Slots 5–8 are empty outside a mission (in Nioh 2 slot 5 is the
loaded map's item placements).

## Hash maps (text and ids)

Map object: `+0 u32 count, +4 u32 empty key (0 or -1), +8 entries begin, +0x10 entries end, +0x18 = nioh.exe+0x2C5A340`.
Entries `(u32 key, u32 value)`. Lookup (RVA 87B420): `h = k*9 & 0x7FFFFFFF; h ^= h >> 11; h = h*0x8001 + (k >> 16)`
(each step masked to 31 bits), linear probe from `h % slots`.

- **Text:** globals at RVA **0x1B77190 + 16·group**; text id >> 22 = group; value = string index in the English
  section (2) of the group's archive_19 file. Groups 0–17 = files 00001, 00011 (characters), 00023 (items),
  00034, 00045, 00056 (skills), 00067, 00078, 00089 (missions), 00100, 00111, 00122, 00133, 00144, 00155, 00166,
  00241, 00256.
- **Id → row:** one global per slot, listed in `tools/dump_textmaps.py` (e.g. items 0x18BACE0, characters 0x18BAC60,
  drop tables 0x18BAC80, drop lists 0x18A1990, revenants 0x18BAD48, missions 0x18BACF0).

## Tables decoded

| Slot | What | Count × size | Fields |
|---|---|---|---|
| 4 | items | 1369 × 0x130 | +0 id, +4 type (low byte = category), +8 name, +0xC description, +0x10 icon name (offset from record into pool) |
| 2 | characters | 802 × 0x1F4 | +0 id, +0x20 name (group 1), +0x14C..+0x160 up to 6 drop-list ids |
| 30 | drop lists | 331 × 0x13C | 24 × (u32 chance /10000, u32 flags, u32 drop-table id) from +0x1C |
| 10 | drop tables | 831 × 0x78 | 5 × (u32 weight /10000, u32 qty min, u32 qty max, u32 item) from +0x28; ids < 0x100 = generators (random gear), +0x24 = sample item |
| 0 | missions | 848 × 0x23C | +0 id, +0x1BC name, +0x1C0 objective, +0x1C8 request text, +0x1CC client, +0x1E8 completion text, +0x22C location text; 8 rewards × 24 bytes from +0xAC: (a, b, rarity, kind, id, qty), kind 0 item, 2 gear item / generator, 1 other id |
| 9 | revenants | 376 × 0x134 | +0 id, +4 name (group 1; `^01~RED~` prefix = red NPC name), 8 gear slots × 20 bytes from +0x58: (item, a, b, c, d); slots Melee 1, Melee 2, Ranged, Head, Chest, Hands, Legs, Feet |
| 40 | blacksmith shop | 121 × 0x2C | +0 item |
| 27 | forge recipes | 604 × 0x54 | +0 id, +0x48 item |
| 44 | Hidden Teahouse | 118 × 0x3C | +0 kind (0 item, 5 gesture, …), +4 item |
| 43 | ? | 156 × 0x24 | +0x10 item, +0x14 qty (purpose unknown: Kodama-related items, cups, amulets) |
| 12 | special effects / set bonuses | 1177 × 0x3C | +0x2C name, +0x30 description (group 2) |
| 28 | material upgrade chains | 7 | Ingot → Quality → High-Quality → Highest Quality, etc. |

Code: drop-list lookup at RVA 87FE08 uses fixed list ids 0x3E65D / 0x32A0F / 0x5825 (a special-case drop path).

## Findings so far

- Validated: **Rokuji-myogo Kabuto** is worn only by Mori Ranmaru's revenant (row 122), the known wiki example.
- Dev revenants in slot 9: `ZIPANGU`, `Genshin07`, `OpoonaSaikou` and others.
- 221 strings in the item text file have no item record (`data/orphan_item_names.csv`): a full **Nioh Armor** set,
  **Nioh's Axe / Kusarigama / Tachi / Spear / Dual Katana**, Visitor's Dragon Kabuto, The Good Fox Kabuto,
  Lucky Tanuki Kabuto, Heshikiri Hasebe, Furiwakegami Hiromitsu, Rippled Greatspear, Butterfly Fan, Dancer's Fan,
  Garnet Prayer Beads, Togakushi Shinobi Apparel, Jewel of Resuscitation, Spider Silk Ball, Zori Sandals,
  Artisan / Ninja / Swordsman's / Brute's / Slayer armor sets, test gear (Main/Test Helmet …), katana length tests.
- Items with records but no known source include placeholder-named armor (`L 0008 CAP`, `X 0100 CAP`,
  `IE_L_6000_CAP`), Dogi Upper/Lower and unnamed swords: likely dev / unused.

## archive_03 = all tables, scrambled

Every archive_03 file is scrambled like Nioh 2's map files: a zeroed 32-byte prefix, then every byte that is not 0 and
not the key byte is XORed with `KEY[pos % 16]`, **KEY = `u2ms9b6c954lz0hy`** (found by testing 16-char exe strings
against per-column byte statistics). Decoded files are table blobs (`u32 ?, u32 count, records`); entry 0 = missions.
`tools/build_placements.py` writes them to `mapfiles/`. 223 item-placement files (0x144 records), 224 enemy files (0x8C).

## Map placements

- Script `Gadget::GetPlacementItemPosition` (RVA 896C50) → lookup RVA 8AEC50: table slot 5 is an array of
  per-file objects (count at RVA 0x18BAD30), id map at RVA 0x18BAD38, records of **0x144**.
- The loaded object holds its file's SHA-256 name. Exe table at **RVA 0x17BF3C0**: (u64 pointer, u64 map key); the
  record has three 0x50-byte strings, the third = archive file name. **Mission +0x1B4 = item-placement map key,
  +0x1AC = enemy-placement map key** (738 of 848 missions have both).
- Item placement record: +0 xyz, +0xC rotation, +0x18 gadget model (100/101/200 chests?, 3xx corpses/spots?, 20
  scripted?), +0x1C placement id, +0x20 state, list A 8 × (id, a, b, chance %) from +0x58 (entry 0 is always
  generator 0x28), list B 8 × (weight /10000, ?, id) from +0xDC. Ids: item, drop table, generator (< 0x100) or
  **preset gear** (slot 15: 172 × 0x54, +0 item, fixed rarity and effects; also mission reward kind 1).
- Enemy placement record (0x8C): +0 character id, +4 xyz.
- Checked live: Isle of Demons = archive_03 entry 00016, identical to the loaded slot 5 table.

## Results with placements

- All 9 Locks are found: in mission rewards and 5–14 map spots each.
- 24 items appear only in drop tables nothing references (`data/unreferenced_drop_tables.csv`, 875 rows):
  **Wakan, Tokan and Khakkara Ushirodate Kabuto** (tables 0x495AE, 0x4441A, 0xA3B7B), Bear's Head Kabuto,
  Wooden Hammer, Obliterating Tonfa, Tortoiseshell Hairpin, placeholder armor. Scripts probably hand these out;
  no data file or script file contains those table ids as plain u32.
- Counts: 843 items with several sources, 211 with one, 70 only on revenants, 39 only placed in maps, 290 none
  (113 Ninjutsu and 51 Onmyo items are crafted, not tracked).

## Not done

- Confirm placement kinds (chest vs corpse) and list A's a/b fields in game.
- How scripts give the unreferenced drop tables (Nioh 2: `Character::AddDropTable`); mission scripts are in archive_17.
- Revenant gear fields a / b (probably rarity and level tier), grave positions and mission links.

## Icons

archive_13 TLSK3100 packs use the Nioh 2 format unchanged (`tools/tlsk_extract.py`, copied). 1,015 icons; item
record +0x10 icon names match them. Missing only for 10 dev items (`IE_X_0100_icon`..`IE_X_0116_icon`,
`IE_M_0018_A_icon`, `IT__NIN_RINKA_icon`). Pack 00000 does not parse (not an icon pack). build_viewer.py copies
the 988 icons in use to viewer/icons/.

## UI textures and other images

`python tools/tlsk_extract.py` (all archive_13 packs) writes 6,091 textures to `ui_textures/`. archive_01's big
entries are scrambled the same way as archive_03 and hold G1T 0600 packs; `tools/g1t_extract.py` decodes BC1/BC3
previews (pure Python). Dev screenshots, temp and dummy art: `docs/leftover-images.md`.

## Passives, sets, manuals, scripts (tools/build_extras.py)

- **Fixed passives**: item +0x54/+0x58/+0x5C = slot 13 keys (id map 13). Slot 13 record (0xB8): +0 u16 key, +2 u16
  effect id (slot 12), +4/+6/+8/+0xA u16 values; shown value = +0xA or +6 (e.g. Kame-wari: Damage Reduction 3.8%,
  Strong Attack Damage +2.0%). Slot 12: +0x2C name, +0x30 description, +0x34 value format. Values not yet
  checked in game.
- **Set bonuses**: slot 29 (0x9C): +0 set id, +4 count, +8 up to 7 items, from +0x24 entries of 0x14
  (pieces, effect id, ?, value, ?).
- **Drop-level window** item +0x7C..+0x84: 0 for unique/dev items, set for random-pool gear (inferred).
- **Forge manuals**: +0x128 = recipe id (slot 27 +0), recipe +0x48 = item. 78 manuals have no decoded source,
  including some that are obtainable in game, so manuals have at least one source type not decoded yet.
  Kame-wari Shibata's Kabuto's manual (0xFE20) appears only in its own item record.
- **Scripts**: compiled format `\x18` + date "2011-04-29T14:26:48+0900", u16 import count, imports
  (u16 len, u32 hash, name\0), then u16 code; opcode 0x0029 = push int32. archive_08 = mission scripts
  (mission +0x1A8 = map key of the script). archives 17/18 (same files) = gadget scripts such as Sudama trades
  (`mujina_*`, uses `Mujina::DropItemTable`); not linked to missions yet. Bear's Head Kabuto = Sudama trade
  (`mujina_ranjatai`). Wakan / Tokan / Khakkara tables are in no script: those tables are part of a block of
  12 single-item kabuto tables nothing uses (the items come from revenants / forge / random pools).
- The 832-entry u32 array at exe 0x11D0990 is just the drop-table row -> id list.
- `python tools/build_extras.py` → passives, sets, forge manuals (run before build_viewer.py)
- `python tools/build_scripts.py` → script sources (disassembled; see "Script bytecode format")
- `python tools/build_abyss_floors.py` → The Abyss floor-clear rewards

## Revenant graves (tools/build_graves.py)

- slot 9 records (0x134) have no mission field. Mission scripts (archive_08) push each grave's id as a constant
  (opcode 0x0029); ids found in at most 6 scripts give the grave's missions (282 of 375 graves). Example:
  Momochi Tanba 0x2944 -> Crimson Will / A Defiled Holy Mountain / Evil in the Ether; 0x5456 -> The Endless Tower.
- +0x24 / +0x28 small signed numbers, shown as level / gear offsets (assumed from Nioh 2, not checked in game).
- Gear quality pair (a, b) per slot is not decoded; b is probably a rarity-table id. Shown raw as "q a/b".
- +0xF0.. item ids = what the grave carries (Elixir, Power Pill, Dung Ball, Sticky Pot, ...).
- Text carries colour codes (^01~RED~, ^01~YELLOW~), stripped for display.

## Random gear pool

655 of 765 named gear items have a drop-level window (item +0x7C). They count as obtainable random drops in the
viewer ("random drop"), even when no named table lists them: Obliterating Tonfa (window 106-107) was wrongly marked
"only in unused drop table" before, and a player has one in game. A window of 1-1 is a placeholder (Kame-wari,
charms) and does not count.

### In-game check (player screenshot, Way of the Nioh)

- Isuke the Brick (row 39, 0x6283, offsets -2 / -3): Bloody Grave in Isle of Demons, grave level 672, mission
  level 970, cause "Drowned". Gear rarity seen: head and melee Divine (green), hands Rare (blue), legs and feet
  Exotic (purple), while every slot has q 3/18, so q is a rarity table and rarity is rolled per piece.
- The script our data ties to mission row 29 ('The Man with the Guardian Spirit' = Tower of London prologue) is the
  one that places the Isle of Demons graves (rows 39-63); build_graves relabels it to Isle of Demons.
- Isle of Demons, Way of the Nioh row: +0x1C 750, +0x20 320, +0x24 50, +0x28 750, +0x2C 268, +0x30 320,
  +0x3C 170. None of them is 970, so the shown mission level includes something else (player progress?).
  Grave level formula: not found from this one point.
- Item +0x7C: compared with mission +0x20 / +0x30 on Way of the Samurai (Isle of Demons 15-20, Sekigahara 123,
  DLC 160), it reads as the lowest drop level at which the item joins random drops.
- Second check, same grave on Way of the Samurai: Isuke the Brick shows LEVEL 3. Isle of Demons Samurai row has
  +0x24 = 5, and Isuke's first offset is -2: 5 - 2 = 3, an exact match. So on Samurai the grave level is mission
  +0x24 + revenant +0x24. On Way of the Nioh the same rule gives 50 - 2 = 48, but the game shows 672 (mission level
  970), so a different rule applies there (the shown mission level 970 is not in the table either).
  Gear rarity on Samurai differs again from Nioh (Uncommon / Rare mix), so it is rolled.
- Third check, Way of the Strong: Isuke shows LEVEL 178. Mission +0x24 = 10, so "mission +0x24 + offset" (8) is
  wrong and the Samurai match (3) may be a coincidence. Isle of Demons level-like fields per difficulty
  (Samurai / Strong / Demon / Wise / Nioh): +0x1C 38/230/400/550/750, +0x20 15/160/210/260/320,
  +0x24 5/10/20/30/50, +0x2C 9/150/168/218/268, +0x30 20/160/210/260/320, +0x34 0/10/20/30/50,
  +0x3C 2/35/90/130/170, +0x50 0/40/90/140/190. Seen grave levels: 3 / 178 / ? / ? / 672 (WotN mission level 970).
  No single field formula fits all three; the mission level shown on the title card is probably the input
  (970 is not in the table, so it is worked out at run time). Need: the shown mission level on Samurai and Strong.
- Mission levels shown for Isle of Demons (player screenshots): Samurai 5, Strong 180, Demon 470, Wise 720,
  Nioh 970. None of these is stored in the mission row (only 5 = +0x24 on Samurai, and +0x24 is 5 for every
  Samurai mission), so the shown level is computed. Grave level = shown mission level + revenant +0x24 fits
  Samurai (5 - 2 = 3) and Strong (180 - 2 = 178), but not Nioh (970 - 2 = 968, seen 672): a cap or another rule
  applies there (player level? to check).
- Fourth check, Way of the Demon (mission level 470, player level 477): Isuke shows 372, so it is not a player
  level cap. All four points fit one rule:
    base = mission level, if mission level <= 230; else 230 + 0.6 * (mission level - 230)
    grave level = base + revenant +0x24
  5 -> 3, 180 -> 178, 470 -> 372, 970 -> 672 (all exact). Prediction for Way of the Wise (720): 522.
  230 is also the Strong row's +0x1C; whether the knee is that field or a constant is not known.
- Fifth check, Way of the Wise (mission level 720): Isuke shows 522, as predicted. The rule holds on all five
  difficulties. Player level (477 in every check) plays no part: the same character saw 3 .. 672, above and
  below its own level.
- SOLVED from code. RVA 8AFC90 builds the grave fighter: L = game state +0x118 (state pointer at RVA 18715E0);
  grave level = min(750, B + record +0x24), B = L if L <= 230 else int((L - 230) * 0.6 + 230) (constants 0.6 and
  230.0 in .rdata, cap 750); gear / stat level = L + record +0x28 (stats capped at 750).
  L is set at RVA 879A14 from the current mission record u16 +0x0A = the mission card level (Isle of Demons
  5 / 180 / 470 / 720 / 970). A special mode (flag check RVA 8D4C10, index at +0x730) uses RVA 8B6350 instead:
  table RVA 11FA610 [i] for i < 109 (1, 150, 180, 210 .. 1410), then 15 * ((i - 109) / 10 + 94) + 2 * (i - 109),
  probably the Abyss. tools/build_graves.py writes data/mission_levels.csv; the viewer shows each grave's level
  and gear level on all five difficulties.

## Grave gear rarity (solved from code, 2026-12-06)

- Gear slots of a revenant record are really (u32 kind, u32 preset key, u32 item, u32 a, u32 b) from +0x50;
  kind 1 = preset gear (slot 15 key), else item. b = rarity table index, a goes to the item level / stat code.
- RVA A92FC0 rolls each piece (details in tools/build_graves.py): Divine chance = mission +0x54 / 10001 (Isle of
  Demons: 0 / 50 / 300 / 1800 / 4800), else floor = curve(mission +0x50) (0 / 1550 / 2700 / 3300 / 3800) and
  r in [floor, 10000] walks table[b] (RVA 1235010 for Samurai/Strong, RVA 12351E0 for Demon+); Ethereal = 800 /
  900 per 10001 of Divine pieces on Wise / Nioh. data/rarity_tables.csv, data/mission_rarity.csv.
- Isuke (table 18) predicted: Samurai Unc 60 / Rare 35 / Exo 5; Strong Unc 52 / Rare 41 / Exo 4 / Div 2;
  Demon Rare 44 / Exo 47 / Div 10; Wise Rare 33 / Exo 43 / Div 22 / Eth 2; Nioh Rare 18 / Exo 29 / Div 47 / Eth 5.
  The user's five screenshots fit (Samurai/Strong yellow and blue, Wise/Nioh purple and green).
- Assumed: the Divine flag (game +0x16921D) is off on Samurai; the player bonus (RVA 8EE400) is 0.

## Collectibles (Locks)

- 9 Locks (Young / Master / Famed × Samurai / Ninja / Onmyo): mission rewards (per difficulty, from
  mission_rewards.csv + data/mission_ids.csv) and 88 map spots (placements.csv). 176 rows in the viewer's
  Collectibles tab. The Weight of the World (placeholder, Samurai level 1) is hidden from shared-map lists.

## Grave gear level and the 750 cap (2026-12-06)

- Gear item level (RVA A92FC0): clamp(mission level + record +0x28 +/-3, 1, 150) + min(mission u16 +0x0C +/-3,
  cap), cap = 0 / 0 / 50 / 100 / 150 (RVA 814440, by difficulty). Max 300, which fits the user's "gear caps at 300,
  plus about +120" (Isle of Demons Nioh: 150 +118). Roll table RVA 12353B0 indexed by the slot's "a" value.
- Grave level cap 750 is an .rdata constant (RVA 11FCF2C) used in RVA 8AFC90. The user thinks NPC graves exceed 750
  on Way of the Nioh: 29 missions would exceed it before the cap (top: Everlasting Duty 1220 -> 824). Unverified in
  game; a screenshot of a grave in such a mission (or a live breakpoint at RVA 8AFD6E) would settle it.
- Update: the user corrected themselves (they meant mission level 970 vs grave 672); no sign of graves above 750,
  so the 750 cap stands. Same Isuke grave on Nioh, another visit: Divine axe, Exotic head / hands / feet, Rare
  legs: fits the predicted Nioh chances (Divine 47 / Exotic 29 / Rare 18 / Ethereal 5).

## Live check of a built grave (2026-12-06, read-only memory scan, no breakpoints)

- Software breakpoints crash Nioh 1 (STATUS_BREAKPOINT) even when log-only; a ReadProcessMemory scan works
  (scratch script scan_grave.py: u32 revenant id at +0, gear level +0xFC, grave level +0x100, gear objects from
  +0x110 stride 0xC8 = (u32 item, u32 item, u32 (level << 16 | 1), u32 level (low 16 bits), u32 rarity 0-4 ...)).
- Isuke the Brick, Isle of Demons, Way of the Nioh (mission level 970): grave level 672, raw gear level 967
  (970 - 3). Gear: axe 0x32A lv 267 Exotic, head 0x1866 lv 268 Rare, hands 0x775C lv 269 Divine, legs 0xF758
  lv 267 Divine, feet 0x718B lv 268 Rare. Item level = min(967, 150) + 118 +/- roll: confirms the formula; the
  item level is one number (about 268), not "150 +118".
- Confirmed on screen by the user: the same grave showed purple axe, blue head, green hands and legs, blue feet,
  exactly the rarity codes read from memory (2 = Rare blue, 3 = Exotic purple, 4 = Divine green).

## Viewer TODO
- Category dropdown: sort in a set order instead of alphabetically (user request 2026-12-06).

## Locks vs. a community sheet (2026-12-06)
- Community sheet: 230 Locks (YS 47, YN 35, YM 36, MS 23, MN 19, MM 16, FS 17, FN 14, FM 23). Ours: 238 after
  dropping map 00148 (only used by unnamed mission 0x163, a test copy: 5 Locks, one at the same spot as a real one).
  8 extra rows remain (YS +1, YN +1, MS +1, FS +1, FN +2, FM +2); a diff needs the sheet's rows.
- "Only one of the two" (sheet): The One-Eyed Dragon's Castle Famed Samurai's Locks (chest 0xBFE7D, map 00035) vs
  Become Thy Enemy Famed Ninja's Locks (chest 0xC96AF, map 00199). Separate records, ids and spots; nothing in the
  data ties them. Become Thy Enemy's chest stands 1.7 m from an arrows chest (0xBFE5B) of One-Eyed Dragon's Castle:
  if the game keeps opened chests per spot across missions on that map, opening that chest first would block it.
  Unverified.
- Diff against the sheet's rows (2026-12-06; CSV export, script scratchpad lock_diff.py): reward rows all match
  (the sheet spells "Memories of Death-Lillies" and "The Ogresss"). The sheet has one checkbox per Lock type per
  mission, so a mission with two map Locks of one type shows once. 13 rows now sit in the viewer's "Unknown" group
  (data/lock_overrides.csv): 6 second copies (Sanada's Resolve MS, Dance of the Yokai FM, Scion of Virtue YM,
  Defiled Castle YS, Ocean Roars Again YN, Siege of Osaka Winter YM), 1 more Defiled Castle YM spot, the Falling Snow
  chest 0x255D9 listing both FM and FN, 3 Dojo novice-map scripted pickups (Famed Locks), and the sheet's The
  Silent Crow FN that the map data does not show. Without Unknown: 226 rows = the sheet's 227 minus Silent Crow.
- Open question: list A's 4th field is 100 for most items but 19-22 for some (incl. some second Locks); it may be a
  spawn condition rather than a percentage.
- Map Locks and difficulty: every mission row (one per difficulty) points at the same item-placement file
  (mission +0x1B4), so every map with Locks is loaded on all five difficulties. Only the 3 Dojo novice maps
  (Samurai only) and the test map 00148 (unnamed mission) differ. Whether a Lock taken once stays gone on the
  other difficulties is a save-flag question, not in the tables (the community sheet lists map Locks once).

## Smithing texts and the Abyss (2026-12-06)

- 218 smithing texts; 157 have a decoded source (boss drops 92, mission rewards 48, scripts 39, map spot 1).
  61 still have none. Smithing texts have no drop-level window, so they are never random drops, and no random
  generator (drop table id < 0x100) uses a smithing text as its kind.
- Abyss reward pools (tools/build_abyss.py -> data/abyss_reward_pools.csv): RVA 8D0550, via RVA 8D2EF0 only when
  the manager at RVA 191DA60 has +0x30 == 2 (floor counter 1..9999 nearby, so taken to be the Abyss), picks a drop
  list from .rdata RVA 11FBEA0 (set 1) / 11FBEE0 (set 2), 15 equipment types each; the caller (RVA B99377) uses
  set = reward kind - 2 and type = reward record +0x1C. 30 drop lists, unused by any character / map / mission.
  They hold WEAPONS AND ARMOR (617 items with a real chance), not smithing texts. L 0021 ARM, L 0023 ARM and
  L 0023 CAP are in them with weight 0 (never picked).
  Caution: drop-table item names equal smithing-text names; match by id, not name (an early name-based check
  wrongly suggested these were smithing-text pools).
- 45 bosses / enemies are placed in The Abyss, Hattori Hanzo included; there they drop their normal lists
  (Hanzo's includes the Iga Jonin Apparel smithing text). No "all smithing texts" pool found in the tables.
- Still open: the 61 (Frolicking Cats Kabuto, Kame-wari, wooden weapons, ...). Candidates not in the game files:
  online clan rewards / DLC or event deliveries. Other code-only drop lists not yet traced: 0x32A0F, 0x3E65D
  (Ochoko Cups, RVA 87FDEE) and 0x3EE69, 0x64B29 (Cracked Ochoko Cup, Anima Stone; RVA 8685A4).
- Bug noticed: some boss drop chances show over 100% (e.g. 657.76%): duplicate list entries summed; to fix.

## Drop chances, passives, more smithing-text sources (2026-12-06, after the user's Steam guide)

- Drop list entry (slot 30, 24 x 12 bytes from +0x1C) is u16 base chance /10000, u16 chance type, u16 max chance
  /10000, u16 condition, u32 table. Reading the first u32 whole gave 657.76% / 1310.72%. Types 1 / 2 rise from base
  to max (boss gear 2.4% -> 4%, random gear 0% -> 30%); the driver and the condition field are not traced.
  drop_sources.csv now has max_chance_pct.
- Fixed effects: shown as level-1 roll + growth (a+c .. b+d); the Fextralife wiki's Wooden Sword +60-80%
  Proficiency Bonus matches. The per-effect "x1.22 with full familiarity" was dropped (one Divine Kame-wari only;
  it inflated big effects).
- Revenant smithing texts given by mission scripts (now tools/build_scripts.py -> revenant_script_drops.csv;
  the native is Character::AddDropTableShiguruiPercent((revenant, table, chance /10000))):
  sequence u16 3, u32 revenant id, u32 drop table, u32 value (400 = 4%?); event names like
  sub_event_add_kansuke_seihousyo (seihousyo = smithing text). Found 3: Crack Shot Kagesumi (Tatsuke-style
  Matchlock + Cannon), Yamamoto Kansuke (Dokisai's Kabuto). The script -> mission link is off for these (Ganryu /
  Spirit Stone Huntress); the viewer uses the grave's own mission.
- The exe has a master list of all 218 smithing texts at RVA 11DE6xx..11DEA10 (likely unlock-flag order); the
  Abyss floor-reward texts (floor 5..45) sit next to each other in it. The floor -> text table itself not found.
- Community sources (data/smithing_sources_community.csv, from the Steam guide "Smithing Texts - and where to
  find them"): Abyss floor rewards 5..50 + 108 (Frolicking Cats Kabuto), "all base-game missions on Way of X"
  rewards (Tower of London Guard, Mariner's, Kodama Bowl, Red Kappa, Inhabited Kodama Bowl), Abyss enemy drops.
  Shown as "Community guide" in the viewer; not yet found in the files.
- 43 smithing texts still have no source (8 unnamed). Only Hero's Armor and Platemail Armor are in any drop table
  (each alone in an unused table); the other 41 are in none, so if they drop at all it is from code: the guide's
  "Abyss Hattori Hanzo drops an extremely wide variety of smithing texts" fits. Next: find the code that rolls a
  smithing text from the master list (search refs to RVA 11DE6xx) or check live in the Abyss.

## Correction: the "Abyss reward pools" are the Hidden Teahouse (2026-12-06, later)

- RVA B99377 looks its offer record up through table manager +0x160 = slot 44 (Hidden Teahouse). Slot 44 kinds:
  0 item (+4), 1 smithing text (+8 = index into the exe's master list of 218 smithing texts, RVA 11DE6AC),
  2 / 3 random gear of one equipment type (+0x1C = type; drop lists at RVA 11FBEA0 / 11FBEE0), 4 / 5 not decoded
  (kind 5 +0xC ids are not items). +0x24 = Glory price. tools/build_abyss.py renamed tools/build_teahouse.py ->
  data/teahouse_smithing_texts.csv (31) and data/teahouse_random_gear.csv. The 1-9999 counter seen near RVA 8D12C8
  is something else; nothing here is Abyss-specific.
- Teahouse smithing texts newly sourced: Usurper's Kabuto, Battle Axe, Hotarumaru, Rokuji-myogo Kabuto,
  Dual Wooden Swords (plus 26 that had other sources).
- Mission rewards of kind 2 can be a drop table (not only a generator): The Man with the Guardian Spirit
  (Tower of London) on Way of the Wise / Nioh gives Mariner's Shirt, Pants and Boots. build_data now expands them;
  build_placements no longer calls those tables unused.
- The exe's item list at RVA 11DD4A8 (all 1369 items, smithing texts at the end from RVA 11DE6AC) is built into an
  id -> index map at start-up (RVA 813E50); the Teahouse uses the smithing-text index.
- Slot 43 (156 x 0x24): small rewards (consumables, Spirit Stones, money); purpose still unknown, no smithing texts.
- 38 smithing texts still without a source (8 unnamed). Abyss floor rewards (guide: floors 5..50, 108) not found in
  any dumped table or as constants in the exe or scripts. Likely the Abyss loads its own tables only while you are
  in it (all dumps were taken outside the Abyss): next step = dump tables live inside the Abyss
  (tools/dump_tables.py --out dumps_abyss) and diff; also look at Hanzo's drop there.
- Note: n1lib.table() blobs are fixed 4 MB reads, so scanning a whole blob also scans unrelated memory after the
  table; use record_count * record_size when scanning.

## The Abyss (live session 2026-12-06) and the community smithing-text doc

- A table dump taken inside the Abyss (dumps_abyss/) has the same 57 tables and record counts as the normal dump:
  the Abyss has no table of its own. A full read-only memory scan found the floor-reward smithing texts only in
  the exe's master list.
- The Abyss script is mission script archive_08/00118 ("mugen" = infinite): it imports native Mugen::* functions
  (ChangeFloor, GetFloorNum, LastBossDropItem, CreateMugenBosses, ...), Character::SetMugenRareDropTarget and the
  script-library function Function::AddDropTableMugenNPC (compiled into every mission script; its only constant
  table is 0x85B7F White Ochoko Cup). The special-NPC smithing-text pick is computed in script bytecode, which is
  not decoded yet.
- Community doc "Nioh 1 & 2: All Smithing Texts" (docs.google.com/document/d/1dCPVlyB7avz7yJPzST4_JBSsCTLPaZFm97QwDzTiiu8):
  47 smithing texts are "The Abyss (Hanzo Torpor Floor 4)": the Abyss special NPCs can drop them (and, per the
  Discord, any smithing text); Hanzo is the one who respawns. Gold Nioh Armor: promotional update. Added to
  data/smithing_sources_community.csv. Left without any source: Breastplate, Fujin Helmet, 8 unnamed.
- Discord claims (unverified): Kame-wari Shibata's Kabuto is worn by the developer revenant by the lift before
  Nobunaga; once you have it, it can also drop at random from enemies (and in the Abyss); one player says it is a
  guaranteed reward around Abyss floor 125. Japan-only collaboration helmets (Tanuki, Dragon, Fox) can come from
  Japanese players' revenants.
- User additions: Fujin Helmet = Epic Games Store bonus (also in the Steam version via cross-platform); Breastplate
  text = complete every base-game mission on Way of the Wise (Tower of London armor). Frolicking Cats Kabuto:
  floor 108 in both the Steam guide and the community doc (the "floor 125" was a Discord guess). All named smithing
  texts now have a source; 8 unnamed placeholder texts remain.
- Removed console / Japan-only content (for a future restore mod): the item records are gone from the PC build, but
  the text file still holds names and descriptions (orphan_item_names.csv): Nioh Armor (Kabuto, Do, Kote,
  Hizayoroi, Suneate; #2228-2237), Visitor's Dragon Kabuto (#2252), The Good Fox Kabuto (#2254), Lucky Tanuki
  Kabuto (#3171), Nioh's Axe / Kusarigama / Tachi / Spear / Dual Katana (#2256-2265). Still to check: models,
  icons and textures for them in the archives.
- Placeholder gear (viewer, 2026-12-06): 133 items with unnamed / dev-coded names (incl. IE_ outfits of the Sanada
  Ten Braves and similar NPCs, which the game builds from grave records) moved out of the Items tab into the
  Unused tab's "Placeholder and enemy-only gear" group. Unnamed copies with a forge entry duplicate named gear
  (e.g. an unnamed chest beside Unusual Armor).

## Script bytecode format (decoded 2026-12-07, tools/mudscript.py)

All 1,037 compiled scripts (archives 01, 06, 08, 15, 17, 18) parse and disassemble with no unknown opcode.
Loader RVA 463820 (version check RVA 493C20, symbols RVA 465A60, function table RVA 465CE0); interpreter
RVA 476DC0, a u16 switch over opcodes 1..0x52 with its jump table at RVA 478984 (case = opcode - 1).

File:
1. `` + "2011-04-29T14:26:48+0900".
2. u16 N, N x (u16 len, u32 hash, name, 0): the natives the script uses, then the "Function::*" library
   (compiled into every mission script), then the script's own functions.
3. u16 F, F x (u16 a, u16 symbol 1-based, u16 1); stored sorted by a. Not the call slot.
4. Five counted lists in this order: (u16,u16) pairs, u16s, u16s (= the function slots), u16s (= the native
   slots), (u16,u16) pairs.
5. u16 count, strings (u16 len, text, 0); opcode 0x2F pushes string i.
6. u32 code length, padded to an even file offset, then the code. It starts with op 0x35 = the global slot
   table: u16 count (= symbols + 1), count x (u32 value, u16 type, u16 line). type 5 = script function, value =
   file offset of its body (preceded by `3b 00 <slot>`); type 6 = native; type 2 = top level; slot 0 unused.
   **Slot -> name: sort slots 1.. by their line field; rank r is symbol r+1.** Checked with Script::Create
   (gets "sub_event_*" names), Debug::PrintString (gets debug strings), Stage::SetModelDispFlag / Enable /
   DisableCollision (get model names + true/false), Mugen::IsFloorMoreEqual (gets 5, 10, 20, 30),
   Mugen::IsExistMugenBossCharacterType (gets character ids such as 0xAB18 Okatsu).
Opcodes (operand bytes): 01 u16, 03 = start of a call's arguments, 05 u32, 0A..0F compare, 11 u32 (or-jump),
15/16 true/false, 1B u16 = call slot, 1C u32, 1D u16, 1F u16 = call script function, 22 jump u32, 23 jump-if-true
u32, 24 jump-if-false u32, 27 return, 29 int32, 2C u16 n + n int32 (array), 2D float, 2E u16 n + n floats,
2F u16 string, 30/31 u32, 35 u16 n + n x 8 (frame / globals), 3A u16, 3B u16 = function header, 3C u32,
3D u16 u16 = store variable, 3E u16 u16 = load variable, 3F/40/41/43/44/49/4D u16 u16, 50/51 u16; others none.

Findings with it:
- The earlier guess "AddDropTableMugenNPC gets (hash, 0, 0)" was wrong: `1b 00 05 00` calls slot 5 =
  Sound::PlayBGMAndState; those hashes are boss music picked by floor / boss.
- Function::AddDropTableMugenNPC(npc) = SetMugenRareDropTarget(npc, false); AddDropTable(npc, 0x85B7F = White
  Ochoko Cup, the key item); if GetRand(100) <= 5: AddDropTable(npc, generator 0x2B). Called only by the Abyss
  scripts 08/00127..00138 (Visitors / special NPCs).
- The old raw scan (any pushed int that matched a table or manual id) was mostly false positives: voice ids
  (Hikoemon Ichimonji x186), effect ids (Genno's Hammer), gadget and character ids, and the unused library copy of
  AddDropTableMugenNPC (White Ochoko Cup in every mission). tools/build_scripts.py replaced it and
  tools/build_revenant_texts.py: only calls from code that can run (own functions, functions named in strings,
  and what they call), with the call's meaning (enemy / revenant / Sudama / object drop, NPC gift, Abyss NPC).
- Item::Placement / Function::ItemPlacementWithChimi(placement id) switch map item placements on from the script.
  Not used yet: a placement that no script switches on may never appear (follow-up for "placed but unobtainable").
- Script placement ids (e.g. 19918 in Character::AddDropTable) are not in the decoded map files; the viewer names
  the mission and the function instead (setup_event_key_drop, largespider_nest_yarare, ...).
- (Corrected below: with the fixed mission -> script link 00011 is Spider Nest Castle, not cut content.)

## The Abyss floor-clear rewards (2026-12-07, tools/build_abyss_floors.py)

Mugen::LastBossDropItem (native RVA 8A0C40, called in sub_event_check_boss_dead of 08/00118) -> RVA 8B3FD0:
4 drops (RVA 8B6170 returns 4) next to the last boss, each from RVA 8B6000(floor, slot, rare roll):
table at .rdata RVA **11F9100**, 121 floors x 4 x (u16 item, s16 qty); floors above 120 use 111 + (f-121) % 10.
Without the rare roll an item already in the save's 3000-entry registry is skipped, so smithing texts are
first-clear rewards. Contents: Droplet of Decay every floor; Umbracite (1-10), Quality (11-20), Fabled (21-30),
Divine (31+); White Ochoko Cup x2 on floors 1, 6, 11, 21, 31; smithing texts White Ochoko Cup 5, Amulet of
Camaraderie 10, Mud Jar 15, Burning Oil Jar 20, Arrowproof Amulet 25, Tengu's Fan 30, Anima Stone 35, Soul Stone 40,
Jewel of Life 45, Swordsmith's Hammer 50, Frolicking Cats Kabuto **108** (the community's 108 is right).
The community "Complete floor N" rows are now hidden in the viewer for these. Still from code only: the special-NPC
smithing texts the community lists (Hanzo etc.); the NPC drop is their own drop list plus the cup.

## Map placements need a script to appear; runtime placement ids (2026-12-07, tools/placement_ids.py)

- Item::Placement(id) (native RVA 89AD10) and Function::ItemPlacementWithChimi(id) put a map item placement into
  the world. The id goes through a hash map (global RVA 18BAD38, lookup RVA 8AEC50) to a row of table slot 5
  (the loaded 0x144-byte placement file). Record +0x1C is only a row number; the real ids are not in the map
  files. RVA 824C20, a generated function, builds one u32 array per placement file from immediates (id of row r =
  array[r]) and a (pointer, count) table indexed by file. tools/placement_ids.py runs its mov/lea code
  symbolically: 223 arrays, 2683 ids, exactly the item-placement records.
- Array order = placement files in the exe map-key table order (RVA 17BF3C0), with files 00034..00042 after array
  191; paired by record count. 81 of 93 scripts with placement ids belong to a mission that uses the paired file.
- 2397 placements are switched on by script code that can run, 286 by none. No record field marks the 286 as
  self-spawning. Check against the community Locks sheet: 5 of the 6 never-switched Locks spots are exactly the
  extra spots already flagged as not on the sheet, and the sixth showed that the Defiled Castle override pointed
  at the wrong chest (0x2d6a3 is switched on; its twin 0x2d697 is not); override moved. So "never switched on" =
  most likely never appears (still not checked in game). Most of the 286 are one-record template files (an
  Elixir chest) of sub-missions and Dojo maps. No item loses its last source; 44 items have such spots.
- placements.csv has runtime_id and switched_on_by; the viewer lists those spots apart ("Map spot no script
  switches on", filter "Only in map spots no script switches on") and puts such Locks under Unknown.

## The mission -> script link was off by one file (found and fixed 2026-12-07)

Mission +0x1A8 (script map key -> key table name -> extracted archive_08 file) points one script too far for most
missions; the placement link +0x1B4 is right (Tower of London chest contents, the community Locks sheet).
lfm_order_08.bin is a regular LFMO table (entries 0..285 in order), so the slip is in how the game maps names to
entries, not in the extraction. Fix: tools/placement_ids.mission_scripts() takes, among the linked file and its
neighbours (-2..+2), the script whose switched-on placement ids lie in the mission's own placement file (421
mission rows); rows whose candidates place nothing take the offset of the nearest confirmed mission (236), rows
with no placement file to check use the same rule (108). Used by build_graves.py and build_scripts.py.
Checks that came out right: Isuke the Brick (row 39) -> Isle of Demons without the old manual relabel (removed);
Yamamoto Kansuke's Dokisai's Kabuto -> Crimson Will (as the Steam guide says); Sanada Ten Braves graves (Unno
Rokuro, Miyoshi Seikainyudo) -> The Sanada's Resolve; Takigawa Kazumasu -> The Demon King Revealed; Dragon Insignia
Key -> The One-Eyed Dragon's Castle; Mountain Fort Key -> The Sanada's Resolve; Hiragumo Fragments I-VI ->
Spider Nest Castle (script 00011 is not cut content); the Silent Crow's Famed Ninja's Locks (on the community
sheet, not in the map data) is handed over by the mission script (Item::AddItem in standup_voice), so the
collectibles now list it from the files. 284 of 375 graves changed mission label; graves with a mission 282 -> 302.
The Abyss floor scripts (00119..00139) belong to missions named "The Endless Tower"; script 00118 to "The Abyss".

## Drop chances corrected; forge recipes and weapon scaling (2026-12-07)

- Normal drops (RVA D89360): the character's list = character +0x14C[slot] with slot = enemy placement +0x88
  (0..5; 7159 of 8167 placed enemies use slot 0; an empty slot falls back to slot 0; +0xED0 overrides). So one
  character type drops differently per placement: the 100% Bastard Sword "Guard" list (0x9E641) is used by the
  first Guard of map 00246 only. enemy_placements.csv now has list_slot and drop_list; the viewer lists each enemy
  with the missions whose placed enemies use that list.
- Drop list entries are rolled one by one per kill (rand(10000) < chance; RVA 87FD10 shows it). The entry "type"
  is a difficulty rule, not a rising chance: types 1-4 switch to the second chance from Way of the Strong /
  Demon / Wise / Nioh on, types 5-8 on that difficulty only (drop_sources.csv chance_rule). The list header's
  5 values at +8..+0x18 (sum 10000) are the rarity weights of dropped gear (Common..Divine).
- Forge recipes (slot 27, same 0x54 layout as Nioh 2): data/forge_recipes.csv (materials, unlocking mission
  +0x50; 480 of 604 from the start). Base materials 1 Tamahagane, 2 Wood, 3 Ingot, 4 Lacquer, 5 Iron Kozane,
  6 Leather Kozane, 7 Leather Cord.
- Weapon scaling: item +0xA8..+0xBC = Body, Heart, Stamina, Strength, Skill, Dexterity (values 40/45/50/60,
  shown with Nioh 2's letters D+/C/C+/B+; not checked in Nioh 1). +0xD0/+0xD8/+0xDC look like attack-type numbers
  (Wooden Sword 20/50/30, Bastard Sword 43/53/31) but are not labelled yet.

## Maps tab (2026-12-07, tools/build_maps.py -> data/maps.csv)

- A "map" = an item-placement layout in archive_03 (223 files, the set the exe's placement-id arrays cover).
  Missions point at one with +0x1B4 (items; enemies +0x1AC); 146 are used by named missions, 34 only by unnamed
  mission rows, 43 by none (most of those are one-record templates: the placeholder Elixir chest at 5018 / 5501).
  The terrain is not decoded; the placement x / z range helps tell layouts apart. No stage table found: mission
  +0x04 indexes slot 18 (827 x 8-byte records, mission progress flags), not stages.
- Viewer Maps tab (after Collectibles): square cards in map file order, filters (used / unnamed only / no
  mission, hide templates, only without screenshot). Screenshots: viewer/screenshots/map-<file>.jpg, then
  map-<file>-2.jpg ... (tools/compress_screenshots.ps1 shrinks them); build_viewer.py picks them up by name.
- Key table records (RVA 17BF3C0) hold three file names; key_files() takes the third. For script keys the middle
  one is the linked script's file, which is the root of the old off-by-one (now fixed by content anyway).
- archive_03 entries 00000..00014 are game tables (missions 848, characters 802, ...), not maps: map layouts start
  at 00015 because of archive order, not because early maps were removed.
- Revenant drops: no grave field names its character; the 27 "Revenant" characters have lists like random weapon
  50%, random armor 50% / 36% / 25%, random weapon-or-armor 36%, accessory 5%, Elixir 52% (a stronger set
  80/80/45/45/35%). Generators 0x0A / 0x14 / 0x1E / 0x28 are slot-10 rows with category weights (weapon / armor /
  half-half / accessory); the list entry's +0x22 picks a rarity table (RVA A97830 / A976D0 roll rarity only).
  Whether these rolls take the revenant's own pieces is not shown in the files. Shown as a note in the viewer.
- PS4 PKG (CUSA07123): real paths such as mission/CH02_MAIN01_TEST/CH02_MAIN01_TEST.bmud (= our compiled scripts).

## PS4 package: real names, test missions, the pre-order kabuto (2026-12-07)

Extracted by the user: PS4 Complete Edition 1.00 (D:\ClaudeAiResources\Nioh1_PS4_1.00_Game, 10,452 files, 60 GB) and the
1.23 update (D:\ClaudeAiResources\Nioh1_PS4_1.23_Update, 5,051 files); PC in full at D:\ClaudeAiResources\Nioh1_PC_full
(tools/lnk_extract.py --all, 13,382 files, 67 GB).
- tools/match_ps4.py: PS4 1.00 vs PC by size + SHA-1 -> data/ps4_match_ps4_1.00.csv (2,957 identical files: UI
  layouts, cutscenes, stage pieces, 96 mission scripts). PS4 database/*.bin are the plain tables (= our descrambled
  archive_03 files: 156 identical). Models / textures are platform formats (.pg1m / .g1t on PS4) and never match.
- tools/name_from_ps4.py (base + update) -> data/ps4_names.csv: 201 of 223 map layouts named
  (placement_item_database_<name>: ch01_1 = 00015, ch02_1 = 00016, kiktest = 00043, DLC ch09_1..ch11_3 = 00034..,
  sub001..sub172), the last 22 (the Abyss) guessed as mugen000..020 + houmotsuden00 by order; 277 of 286 scripts
  (274 byte-identical to 1.23: PC = 1.23 content). 00264..00272 are in neither PS4 version.
- Test content: stage/PRGTEST1-3, CHRPUT are empty folders; KIKTEST1, COLLISION_TEST, STGTEST1, PRGTEST_ONLINE keep
  one small file each. mission/CH02_MAIN01_TEST.bmud is a full script and is PC script 00002 (unnamed missions
  0x78 / 0x113 / 0x17E on the Isle of Demons map). placement_item_database_kiktest = PC 00043 (unnamed missions).
- Items: PS4 1.00 has 937 item records (0x138 bytes, a subset of PC's 1,369), 1.23 has 1,366 (0x130, all on PC; PC
  adds 2 Fujin Helmet records + Dharmachakra Kabuto). The pre-order kabuto are REAL records on PS4 (1.00 and 1.23):
  Visitor's Dragon Kabuto 0x3B14, The Good Fox Kabuto 0x8B75, Lucky Tanuki Kabuto 0x4D4C, icons IE_X_5002/5003/5004
  (still on PC), models character/IE_X_500{2,3,4}_CAP. On PC the same ids are blanked "Unnamed Item" records
  (placeholder icon IE_L_0000_A, forge entry); 19 fields differ (name/description +8/+0xC, icon +0x10, +0x04
  type 0xA0C17 vs 0xA0B17, +0x24, +0x30..+0x5C, +0x98, +0xE0..+0xF0, +0x12C). Restore mod: copy the PS4 values back;
  whether PC still has the models is open (model files carry no names; the item -> model link is not decoded).
- Kabuto models on PC (checked 2026-12-07, not settled): PS4 .pg1m and PC model files share the container format
  (MDLRESPK -> G1M_PACK -> HEAD + two _M1G models; PC packs up to 37 entries per container), but no model chunk
  is byte-identical across platforms, not even for ordinary kabuto PC surely has (IE_X_0021 / 0016 / 0001: only
  generic shared chunks match), so presence cannot be shown by bytes. The item record names only its icon
  (+0x10 IE_X_5004_icon); no field points at a model, and no model path string exists in the exe: the engine builds
  the path and resolves it through the key table (RVA 17BF3C0, keys -> one entry of a 0x50-byte list of 64-hex
  names). Those names are not SHA-1/256/MD5 of the file contents, of the stored archive bytes, or of the PS4 path in
  common spellings (likely salted at build time). Item +0x98 -> slot 3 (head-gear display settings: hair hiding
  etc.); slot-3 records for the three kabuto (0xB4821 Tanuki, 0xCE13E Dragon, 0x833B2 Fox) still exist on PC,
  unused. Practical test left: give the PC record the PS4 values (in memory) and equip it.
- LIVE TEST (2026-12-08, tools/live_patch_item.py, memory only, Red Demon Armor (L): Kabuto 0x68C4 as the test item):
  +0x08/+0x0C = name/description text (Tanuki texts showed), +0x10 icon string (renamed to IE_X_5004_icon: the
  tanuki icon showed in menus), +0x30/+0x34/+0x38 and +0x04 change no visuals. **+0x98 selects the helmet model**
  (via a slot-3 head-gear entry): the Female Demon Visor's value 0x6B1A4 put that visor on the character; the
  Lucky Tanuki's 0xB4821 showed EQUIPPED with a bare head and crashed the game on equip. So PC no longer has the
  Lucky Tanuki model (the slot-3 entry survives, the model behind it does not); the Visitor's Dragon / Good Fox are
  very likely the same. Restore mod = item record data from PS4 + icon (on PC) + the models ported from PS4
  (character/IE_X_500{2,3,4}_CAP, PS4 formats) and registered in the PC archives. Slot-3 ids are not themselves
  key-table keys; the slot-3 -> model file step is not decoded.
- Idea from the user: a Cheat Engine table that shows the hovered item's record and our known offsets.
- Confirmed in game (2026-12-08): the user's three level-1 "Unnamed Item" helmets are 0x3B14 / 0x8B75 / 0x4D4C
  (writing only the PS4 name/description into the records renamed them to Visitor's Dragon / The Good Fox /
  Lucky Tanuki Kabuto). Mod loader for a restore DLL: "Nioh Native Mod Loader" (Nexus Nioh 2 #671) is a generic
  dinput8.dll proxy that LoadLibrary's every .dll under mods/ after a delay; Nioh 1 imports DINPUT8.dll, so it
  should work unchanged. Plan: DLL v1 writes the PS4 item data at startup; v2 supplies the missing model files.
- Restore mod v1 built (`mod/kabuto_restore/`, 2026-12-07): `kabuto_restore.dll`, loaded by the dinput8 loader
  from `<game>/mods/`. A worker thread finds the three records in the live item table and writes 17 PS4 fields
  (name, description, stats, effects; table from `tools/gen_kabuto_restore.py` -> `kabuto_data.h`) plus the icon
  string, rechecking every few seconds in case the table is reloaded. +0x98 (model) stays on the PC placeholder,
  so equipping still shows the wrong model (or worse) until v2. First run: the loader works in Nioh 1 but only
  loads DLLs in a subfolder of mods/; allocating icon strings near the table failed (no free space within reach), so
  the DLL now overwrites each record's own placeholder icon string (IE_L_0000_A_icon, one copy per record, used by
  no other item) in place. Confirmed in game 2026-12-07: all three show their PS4 names, icons and level-1 entries
  in the inventory (log: 3 of 3 restored).
- The nameless helmet in the user's inventory (seen 2026-12-07 next to the restored kabuto) is item 0x3D98: no name or
  description on PC *or* PS4 (its text keys 0x8A6159 / 0xA316A6 resolve to nothing, the records are the same), icon
  IE_X_0040_icon (a blue ninja hood with a gold headband), row 749 right after Takezo's Headband. Model value
  +0x98 = 0x1B104, not the player Hayabusa Shinobi Apparel: Hachigane (0x445F, model 0xA3BE7). Only source: the
  unused drop table 0xB6374 (100%). Equipped in game 2026-12-07: works, no crash; a slightly different blue hood
  from the player hachigane (darker, different headband trim), stats 11 defense / 1.6 weight / Body 7 Skill 8.
  Read as Jin Hayabusa's NPC/boss clothing, not a cut item; no further work planned. (The user's copies of these
  items, and of the pre-order kabuto, came from a give-all-items trainer.)

## Tracing model loads (v2 groundwork, 2026-12-07)

- File keys resolve through RVA **0xFA3220** (ecx = key -> pointer to the key-table entry at RVA 17BF3C0, found by a
  hash index built at RVA 0xFA3400). Two cross-references only.
- **Debugger breakpoints there kill the game** (software: exit 0x80000003, hardware: 0x80000004, both on the first
  hit, nothing logged): the loading thread is apparently hidden from debuggers, so the exception never reaches
  x64dbg. Reading memory with x64dbg is still fine. x64dbg also restores old breakpoints from its database on attach
  (db/nioh.exe.dd64, set aside as .bak-20261207): clear them before the game does anything.
- `mod/keylog/keylog.dll` (dinput8 loader, mods/KeyLog/) hooks 0xFA3220 instead (5-byte jmp; first instruction
  `mov [rsp+8],rbx`) and logs time, key and caller RVA. Works: no crash, ~2,500 lookups in a load. The key table
  names (13,446 entries) are 64-hex names except a few with paths (movie/EV0001.wmv, shader/Layout.spkg).
- Callers RVA 0xE846BE / 0xE8482E = function 0xE84670, which loads the keys at object +0x1A8..+0x1B8 (five u32,
  0xFFFF = none). Those objects come from **2,004 factory functions** that call 0xE84450 with a resource number
  (0x376..0xB49) and hard-coded keys: `tools/list_factories.py` -> `data/resource_factories.csv`. What the numbers
  stand for is open (pairs like 0x8B4/0x8B5 share a first key).
- Equip test (2026-12-07, two helmets in a row, William): Warrior of the West: Kabuto loaded keys 0x3FE44 + 0x567EE
  (resource 0x8B4), Armor of the Rising Sun: Kabuto 0xBC461 + 0xD16C6 (resource 0xA96). Nothing else loads.
- **The full model chain:** item +0x98 model value -> a table filled at startup (code around RVA 0xED7C0 and
  0xF2AB0; live at RVA ~0x1BDABA0, 12-byte entries (resource, model value, flag), flag 0/1 = two variants, likely
  texture variant: flag 1 = the _light.g1t) -> resource number -> factory (hard-coded keys) -> key lookup -> files. E.g. 0xD6CE4 -> 0x8B4 / 0x8B5;
  the PC placeholder 0xDC2F6 -> 0x706 / 0x707.
- **Why the pre-order kabuto crash:** their model values are still in the table (Visitor's Dragon 0xCE13E ->
  resources 0xB24/0xB25, The Good Fox 0x833B2 -> 0xB26/0xB27, Lucky Tanuki 0xB4821 -> 0xB28/0xB29), and the six
  factories still exist (RVA 0xF5FCCD..0xF6332D), but **all their key slots are 0xFFFF**: the PC build removed the
  file keys only. v2 plan: give those factories keys (patch the immediates or hook 0xE84450) for files the DLL
  serves itself, and find how a key-table entry becomes archive bytes. The PS4 exe should hold the real keys for
  0xB24..0xB29 and so name the PS4 files to port.
- keylog: the clock-time edit to keylog.c did not reach the fprintf line (log still in ms since start); harmless.
- **PS4 1.23 eboot** (a fake-signed SELF: plain x86-64, `tools/ps4_self.py` maps addresses to file offsets) has the
  same factories (resource in esi, keys in r8d/r9d) with the **real keys** for the pre-order kabuto, and its key
  table holds real paths (`tools/ps4_resource_files.py`). Keys are the same numbers on PS4 and PC.
  | resource | kabuto | keys -> PS4 file |
  | 0xB24 / 0xB25 | Visitor's Dragon | 0x5C807 IE_X_5002_CAP.pg1m; 0x2CFF2 .g1t / 0x95F22 _light.g1t |
  | 0xB26 / 0xB27 | The Good Fox | 0x369B7 IE_X_5003_CAP.pg1m; 0x5E157 .g1t / 0xD3BB9 _light.g1t |
  | 0xB28 / 0xB29 | Lucky Tanuki | 0x9DF85 IE_X_5004_CAP.pg1m; 0x49E59 .g1t / 0x77C03 _light.g1t |
  Also confirmed: Warrior of the West: Kabuto = IE_M_0006_CAP (0x8B4), Armor of the Rising Sun: Kabuto =
  IE_H_5006_CAP (0xA96). PS4 1.00 had these factory keys blank too (added in a patch); the files themselves are in
  the 1.00 base package (character/IE_X_500{2,3,4}_CAP/, 1.1-5.4 MB each).
- **None of the nine kabuto keys is in the PC key table**, so PC dropped the files completely. v2 needs: (1) the
  factory keys for 0xB24..0xB29, (2) key-table entries for the nine keys (or a hooked lookup that answers for them),
  (3) a hook where a key-table entry becomes file bytes, serving converted PC-format files (.g1m / PC .g1t from
  the PS4 .pg1m / .g1t), and (4) the format conversion itself.
- **PS4 -> PC conversion solved (2026-12-07), `tools/ps4_to_pc.py`.** Test: Warrior of the West: Kabuto = PC
  archive_01 entries 2378 (model, scrambled) / 2379 (.g1t) / 2380 (_light.g1t), found by size and texture layout.
  The converted PS4 files are **byte-identical** to those three PC files:
  - model (.pg1m, MDLRESPK with G1M_ inside): same size, only the platform tag differs ('PS4\0' -> 'DX11', 2 places);
  - textures (G1T 0600): platform byte 0x0B -> 0x0A, format 0x62 -> 0x5B (BC3), 0x60 -> 0x59 (BC1); each mip
    PS4-tiled (8x8-block tiles, Morton order inside, tiles row by row, padded to whole tiles).
  The three pre-order kabuto converted cleanly (9 files, D:\ClaudeAiResources\Nioh1_kabuto_pc\IE_X_500{2,3,4}_CAP;
  the Lucky Tanuki diffuse texture previews correctly). Left for v2: the DLL side (factory keys, key lookup,
  serving these files where a key becomes bytes).
- **Key -> bytes, decoded (2026-12-07):** the key-table entry points at a 0x50-byte name slot whose first string is
  the file's 64-hex name (e.g. 0x3FE44 -> 33800289... ; the two following slots are just neighbours). Each archive's
  `lfm_order_NN.bin` ('LFMO', u32 count = the archive's entry count, then (u32 0, u32 entry, u32 string offset)
  records) gives every entry's name as '/<64 hex>': 0x3FE44 -> archive_01 entry 2378 (the model), 0x567EE -> 2379.
  13,438 of the 13,446 key names exist; ~230 archive entries (archives 02/04/09/14) have no key.
- The game reads archives with plain ReadFile + SetFilePointerEx (no async API imported). The .lnk entry table
  (32-byte records: offset, size, stored size, flags; scrambled entries count the 32-byte zero prefix) is kept in
  memory verbatim (live: one copy per archive). The model resource objects are built by RVA 0xFB6060 (model, 0x4B0
  bytes) and 0xFC1030 (texture, 0x478 bytes) from the name slot.
- Donor idea rejected: every archive_01 entry is referenced by a key, and the developer test helmets
  (X 0100..0116 CAP, resources 0xB10..0xB1F) lost their file keys on PC too. Next: find the name -> (archive, entry)
  resolver and the read call, so the DLL can add virtual entries for the nine kabuto files.
- **Loose files (2026-12-07):** every resource load stats `<game folder>\<name>` (FindFirstFileW via RVA 0x399DC0),
  but RVA 0xFAF190 first asks the archive resolver RVA **0xFA2B50** (name -> archive entry); only names found in
  no archive are loaded loose. So an archived file cannot be replaced by a loose one (tested: ignored), but new
  names load fine. Names may contain folders (`sound\bgm\*.ktsl2asbin` are real loose files). RVA 0xFA3540 flags
  dev-style names (character+.pg1m/.g1t, shader+.spkg, database+.bin); avoid those words in new names.
- **Kabuto restore v2 WORKS (confirmed in game 2026-12-07):** all three pre-order kabuto show their real models.
  The DLL hooks the key lookup 0xFA3220 (9 stand-in entries whose names are `mods\KabutoRestore\files\IE_X_500N_
  CAP{.g1m,.g1t,_light.g1t}`), patches the key immediates of the six factories (call RVAs 0xF5FCCD..0xF6332D,
  key1 at call-4, key2 at call-0xF) and sets item +0x98 to the real model values; the engine does the rest.
  The same route can add any new file: a new key -> a new loose name.
- Research DLLs used on the way: mod/keylog (key lookups), mod/readlog (archive reads with stacks; file-call
  logging). A shutdown crash (0xC0000409 at RVA 0x112A5F5) was seen once with keylog+readlog installed.
- Kabuto fixed effects (item +0x54/+0x58/+0x5C = slot-13 variant keys): PC blanked them to the generic 0x7CCD
  (Damage Reduction 1.2%). PS4: Visitor's Dragon 0xD91B (Damage Reduction 2.3%) + 0x7E40 (Amrita Earned +7.0%),
  Good Fox 0xD91B + 0xEF07 (Luck +8), Lucky Tanuki 0xD91B + 0xBD5F (Gold Earned +20%); all keys exist on PC and the
  DLL already writes them. Gear copies store their effects in the save when created, so copies made while the data
  was blank keep no effects; only new copies (made with the mod running) get them. To confirm in game.

## Content Restoration: everything PC blanked (2026-12-08)

- Full PS4 vs PC item diff (item_database.bin vs table_04): 24 records restored by `mod/content_restoration`
  (generated by `tools/gen_content_restoration.py` -> restore_data.h / restore_files.txt): Nioh's Tachi / Dual
  Katana / Spear / Axe / Kusarigama, Nioh Armor (5), the 3 pre-order kabuto, 9 smithing texts, and two charms PC
  turned into unused "Omamori Charm" records: 0x239F = Garnet Prayer Beads, 0x8F6C = Dancer's Fan. 34 model
  resources (blank factories), 51 converted files (17 PS4 folders: IW_*_5000[_SAYA/_R/_L], IE_H_5000_*,
  IE_X_500{2,3,4}_CAP); the Dual Katana uses +0x98..+0xA4 (right/left blade + sheaths, resources 0x5C4..0x5CB).
  Confirmed in game: all five Nioh weapons and the full Nioh Armor set show and equip correctly.
- Forge recipes for all of them were never removed and are identical to PS4 (slot 27); the smithing texts still
  point at them. Confirmed in game: forging gives real copies with their fixed effects (forged Visitor's Dragon
  Kabuto lv 288: Damage Reduction 2.3% + Amrita Earned +7.0% as diamond effects) and the Nioh Incarnate set bonus.
- **Boons:** the preset gear (slot 15 = PS4 fix_item_database.bin, 172 x 0x54) is identical on PC, including the
  Nioh / pre-order rows. The bundles are a list in .rdata at RVA ~0x1234CF8 (same bytes in the PS4 eboot):
  `<item to give> 1 <preset key> -1 [1 <preset key> -1 ...] 0 ... -1`, e.g. Onryoki Kabuto (0x2A3C) + Garnet Prayer
  Beads, Hino-enma Kabuto (0x7396) + Dancer's Fan, Nioh Armor smithing text (0x5890) + 5 pieces, Japan's Greatest
  Soldier's Armor (0x28BC) + Sanada Crimson set, and each Nioh weapon / pre-order kabuto: smithing text + preset.
  No direct code or pointer reference to that list was found; PC shows "no available items", so the menu is
  probably gated by a store entitlement check (Steam DLC). Not decoded yet.
- Fujin Helmet (Epic Games Store bonus): item 0xD321, smithing text 0x111F, recipe 0xC2BF, preset row 171 (key
  0xBDBC5) and model files (resource 0xB48/0xB49) are all intact on PC; it forges like any item. The Epic check:
  RVA 0xE783D0 calls EOS_Ecom_QueryOwnership for catalog item 3d61e00e299c4c0d914c7e63d81e7f70; the callbacks
  (RVA 0xE77BD0 / 0xE77C10) set an owner byte (global RVA 0x17A5DE0 / platform object +0x680). Decision
  (2026-12-08): the mod does NOT fake store ownership (Epic / Steam DLC checks); items behind store checks are
  reached through forging instead. Garnet Prayer Beads / Dancer's Fan (boon-only, not forgeable) still need a
  non-store source (e.g. a shop or drop-table entry, or the user's own spawn tool).
- Special Finds (Blacksmith > Buy, 4th tab) has no table of its own: shop_buy_database (slot 40) is the normal Buy
  list, organization_reward (slot 43) the clan rewards, special_bonus(_lot_table) the effect tables (slots 12/13).
  Its stock is rolled gear plus materials. Item +0x6C..+0x88 = four (u16 lo-hi level window, weight) pairs: Dancer's
  Fan on PS4 = 1-11/21, 1-11/21, 6-11/21, 6-11/21 (blanked on PC); Omamori Charms = 1-1/1. Content Restoration
  restores the Fan's entry and gives Garnet Prayer Beads the same one. Whether Special Finds uses this pool is
  to be confirmed in game.
- Online (tested 2026-12-08 with an unmodded co-op partner): restored gear does not crash other players. Only item
  ids are sent; the other client uses its own (blank) PC records, whose model values point at existing stand-ins:
  Nioh Armor -> Unusual Armor (H) models (0x9A6..), Nioh's Tachi -> Bizen-den Uchigatana (0x3D2), pre-order kabuto
  -> Scout Armor (L) Mengu (0x706). So unmodded players see stand-ins. Dev items such as "L 0008 CHEST" point at
  models missing on every PC and crash both players when equipped.
- Graves: a grave uploaded while wearing restored gear showed the character naked: the server strips items it
  does not consider valid, so restored gear does not reach other players through graves. Note: before any mod the
  blank kabuto never crashed (their PC model value is the stand-in); the early crash came from writing the real
  model value while its files were missing.
- Special Finds test (2026-12-08): with the Dancer's Fan entry (weight 21) neither charm showed after several boss
  kills; only the consumable slots changed (gear slots may roll per mission). The plain Omamori Charm (entry
  1-1 / 1) does appear there, so Special Finds may not use the +0x6C pool. Test build: gen_content_restoration.py
  --test-pool (levels 1-999, weight 10000) to see whether the pool reaches the charms at all.
- Test 1 (--test-pool weights only): no charm in Special Finds or drops. Item +0x90 is a flag set: bit 0 = usable
  by the random pools (485 of 490 items with pool weights have it; shop gear 3, DLC gear 0x21 / 0x41 / 0x81, wooden
  weapons 4, Breastplate/Cuisses 8). The Dancer's Fan has 0 on PS4 too, so on console both charms were boon-only.
  Test 2: same weights + +0x90 = 1.
- Random-pool code (decoded 2026-12-08): rolls walk the live item table (callers RVA 0x8D0B66 / 0xA823D9) and call
  the per-item check RVA 0xA95EE0: +0x90 bit 0 set, +0x14 bit 7 clear, +0x90 bit 7 -> DLC ownership check, then
  +0x20..+0x23 flags (each tied to a check at RVA 0xE55FF0); RVA 0xA960D0 adds rules for categories 0x0E / 0x0F /
  smithing texts; +0x8C must be 0. Tier index 0 -> entry at +0x64, 1 -> +0x6C, 2 -> +0x74, 3 -> +0x7C, 4/5 -> +0x84.
  Every regular accessory uses 1-1 / 1 in all tiers (Yasakani Magatama 6-11/21 and Yata Mirror 625-630/640 use
  another scheme). Test 2 (flag + 1-999 / 10000) was live in memory but neither charm rolled; final build gives
  both charms the regular accessory entry 1-1 / 1 + the flag.
- CONFIRMED 2026-12-08 (charms-only test build, other accessories out of the pool): both charms appear in Special
  Finds (level 276, rarity and rolled effects, plus each charm's fixed effect). Special Finds uses the same random
  pool. Final build: other accessories back, charms at weight 2 (regular accessories 1). Wiki stats describe the
  fixed boon presets (rows 78/79); pool copies roll their own effects.
- Shop (slot 40) cannot be extended: the Buy-list builder (RVA 0x8CCFE0) loops over a hard-coded 121 rows
  (RVA 0x7EDF50 = `mov eax, 0x79; ret`) and reads a per-row save-data array (player +0x162C04, 4 bytes x 121);
  extra rows are ignored, and raising the count would read/write unrelated save data. Rows: +0x28 = progress gate
  (-1 = always), item check RVA 0xA96320 (-> 0xA960D0). No dead rows apart from row 0 (item 0); the Hidden Teahouse
  (slot 44, 118 rows) has none either. Smithing-text source options left: the random pool (Special Finds; the
  pool check has a branch for smithing texts, category 0x20, reading item +0x128) or a one-time gift.
- Item natives (script binding tables at RVA 0x11F1A90.. and 0x120EDA0..: name pointer + function pointer):
  Item::AddItem 0x89A030 (args item, count, flag), Item::GetItemNum 0x89AB00, Item::HasItem 0x89AB90,
  Item::DecItem 0x89A260, Item::AddEquipment 0x899D90. AddItem = MakeItem RVA 0xA8DE20(buf, id, count), flag ->
  item +0x18 bit 3, then RVA 0x8E17F0(inventory, result, item, 0, 1, 0); GetItemNum = RVA 0x8EC5A0(inventory, id);
  inventory manager pointer at RVA 0x189F408. Content Restoration uses these to give the 9 smithing texts once
  (each one the player does not own); called from the DLL's worker thread (not the game thread): to be tested.
- Gift test 1 (new character): the gift ran at the title screen (the inventory at RVA 0x189F408 is a static
  object in the exe, valid before a save loads) and the first call faulted; it had no retry. Inventory layout: 700
  slots x 0xD0 at +0x210 (+0 item id, 0xFFFFFFFF = empty, +8 u16 count) and 400 x 0xC8 at +0x23AD0. Now the gift
  waits for a non-empty inventory, logs the failing step and exception, and retries (off after 5 failures).
- Gift CONFIRMED 2026-12-08 on a new character: all 9 smithing texts arrived in Key Items, no failures. Fujin
  Helmet's smithing text (0x111F) added to the gift on the user's call: every player owns the same Complete
  Edition and the helmet is a platform bonus already in the Steam files. Store-ownership checks stay unfaked.
  Confirmed in game: the Fujin Helmet smithing text arrived on the new character (the other 9 were not given again).

## Known forge recipes; gift fix (2026-12-08)

- Handing a smithing text to the blacksmith takes the text away. The Content Restoration gift only checked
  GetItemNum, so the texts came back after every hand-over (seen in game; stopped by suspending the mod's thread).
- The blacksmith's known recipes are saved with the character: 400 slots of 12 bytes at inventory+0x16304C
  (inventory = the object at RVA 0x189F408): u32 flag (0/1), u32 recipe id (slot 27 +0), u32 tag (0xFF); empty
  slots have recipe 0. Found by searching memory for the 10 gifted texts' recipes right after a hand-over: they were
  the last 10 of 341 known recipes, in hand-over order (Nioh Armor's text added its 5 pieces). Same idea as Nioh 2's
  list at player+0x1E078C (4-byte entries there).
- The gift now skips a text whose recipe is known: confirmed in game (hand-over after a restart, nothing came back).
  Smithing texts cannot be put in the Item Box, and the tutorial hands them over normally, so the item count is enough.
