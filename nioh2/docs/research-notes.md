# Research notes (Nioh 2, Steam v1.28.8.0)

RVAs are relative to the image base. Ghidra project: `D:\ClaudeAiResources\GhidraProjects\Nioh2`
(project `Nioh2_1.28.8.0`, program `nioh2_1.28.8.0_decrypted.exe`, dumped at base `0x7ff66b210000`, so Ghidra
names like `FUN_7ff66bbd42f0` = RVA 9C42F0).

Run Ghidra scripts headless:

```
D:\ClaudeAiResources\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat D:\ClaudeAiResources\GhidraProjects\Nioh2 Nioh2_1.28.8.0 -process nioh2_1.28.8.0_decrypted.exe -noanalysis -readOnly -scriptPath tools/ghidra -postScript <Script>.java <args>
```

- `DecompileAt.java <RVA...>` / `callers:<RVA>`: decompile, or list references to an address.
- `FindScriptBinding.java "<Ns::Name>"`: where a script API name is registered.
- `FindOffsetUses.java <hex disp...> [decompile]`: every instruction using a struct offset.

## Archives

- `K300` container, 32-byte entries (offset, size, stored size, compressed flag). Compressed = chunks of ≤16 KB
  output: u32 header (bits 0-14 stored length, bit 15 zlib), data, zero padding to 16 bytes. Nothing encrypted.
- File names in `lfm_order_NN.bin` are mostly SHA-256 hashes; a few archives keep real paths.

## String tables (archive_19)

`u32 nsec, u32 sec_off[nsec]`; each section `u32 n, u32 str_off[n]` (relative to section), UTF-16LE strings.
Section index = language: 2 English, 3 French, 4 German, 5 Italian, 6 Spanish, 7 Portuguese, 8 Russian, ...
The item table (`00023`) has 4287 strings: `[0]` "Unnamed Item", then name/description pairs.

## Script API

Scripts call C++ functions by name. Registration table: pairs of (name pointer, function pointer).
Item-related names include `Character::AddDropTable`, `Character::AddDropTableShigurui(Percent)`,
`Character::AddDropTableAllMujina`, `Character::ClearDropTable`, `Mujina::DropItemTable`,
`Mujina::DropItemItemBox`, `Mugen::LastBossDropItem`, `Shot::GetItemID`, `Refer::GetMissionItemLevel`,
`UI::OpenWindowIngameMsgChoice*ItemID`. So mission scripts can attach drop tables to specific characters
(the likely mechanism for dev-revenant and boss-specific drops).

- `Character::AddDropTable` = RVA 9C42F0: args (character, dropTableId); pushes the int ID onto a vector at
  character+0x1698 (max 0x11 entries). A second list at +0x16B0 is resolved the same way against table slot 15.

## Data tables in memory

- Table manager: global at RVA **1E19C68**, created at start-up (RVA 8CE660 = constructor, 81 slots zeroed;
  filled later by loaders not yet traced). Each slot → table object; object+0x428 → blob `u32 ?, u32 count,
  records`.
- Drop handler RVA C45980 resolves each drop-table ID through a hash map (global at RVA 1E96A98; key hash
  `((k>>16) + (((k*9 & 0x7fffffff) >> 11 ^ k*9) * 0x8001)) & 0x7fffffff`, entries (id, row)) into
  **slot 10, 0x68-byte records**. The +0x16B0 list uses map RVA 1E96AF8 and **slot 15, 0x5C-byte records**.
  Slot 0x1D is also read there.
- `tools/dump_tables.py` reads these blobs from the running game (read-only). The blobs are **not** byte copies
  of any archive file (no match in extracted or skipped archives), so they are built at load time. Source file
  still unknown; for now the runtime dumps are the data source.
- Record sizes: `tools/table_layout.py` (stride whose byte columns line up best; confirmed 0x68 / 0x5C for
  slots 10 / 15 independently of the code).
- **Id maps**: one per table, globals at RVA 1E969C8…1E96F68 (16 bytes apart, not in slot order); map object
  `+4 empty key, +8 begin, +0x10 end`, entries `(u32 id, u32 row)`. `tools/dump_idmaps.py` dumps them; pair
  with tables by row count.

### Item table = slot 4 (2493 rows × 0x1A0), id map RVA 1E96B98

Confirmed by code: `UI::SystemMessageItemName` (RVA A99010) reads manager+0x20 (= slot 4), looks the item up,
gets its text id with RVA 8D5720 and the string with RVA 1152330. Also, 1127 of the 1128 item ids used by drop
tables are keys of this map.

| Offset | Field |
|---|---|
| +0x00 | u32 item id (used by drop tables / scripts) |
| +0x04 | u32 type bits; low byte = category, e.g. 0x09 sword… 0x1B–0x1F = the five armor slots |
| +0x08 | u32 name text id |
| +0x0C | u32 description text id |
| +0x14 | u32 icon name: offset from the **record start** into a string pool after the records |
| +0x18 | u32 alternate name text id (RVA 8D5720 uses it in one game mode) |
| +0x24 | 0x20 on the 377 "Unnamed Item" armor/weapon rows that have no icon (enemy-only gear?) |

`tools/build_items.py` → `data/items.csv`: 2001 named, 377 "Unnamed Item", 115 no name.

### Text ids

RVA 1152340: `group = id >> 22` (< 31); map for the group at RVA **228A510 + 16·group** (`id → string index`,
low 16 bits); string = that index in the group's string file, section = language. Groups map to archive_19
files by string count, not file order (group 2 = items `00023`, 4287 strings; group with 2269 = effects).

### Drop chain (enemies): character → drop lists → drop tables → items

`tools/build_drops.py` → `data/drop_sources.csv`, `data/unreferenced_drop_tables.csv`.

- **Characters = slot 2** (1332 × 0x32C, map 1E96A68): `+0x40` name text id (group 1);
  `+0x240..+0x254` up to 6 drop-list ids. Validated: Magara Takamoto → Jiro Tachi 28%.
- **Drop lists = slot 29** (582 × 0x13C, map 1E96AC8): 12-byte entries from +0x24:
  `(u32 id, u32 chance /10000, u32 extra)`. Ids < 0x5E are built-in generators (random gear etc., see the
  switch at the top of RVA C45170), the rest are drop tables. Forge manuals appear with chance 0: they are
  granted by another rule, not this roll.
- **Drop tables = slot 10** (1330 × 0x68, map 1E96A98): 5 entries of 16 bytes from +0x18:
  `(u32 weight /10000, u32 qty?, u32 qty?, u32 item id)`.
- **Roll (RVA C45170)**: `r = C3F070(0)` = uniform 0..10000 (argument raises the floor; drops pass 0). Walk the
  entries subtracting weights until `r < weight`; if none hits, the first non-empty entry is used, so a rolled
  table always gives an item. Then with r < 3000 (30%) RVA C43440 swaps the item by difficulty tier (tiers 2–5;
  Spirit Stones → Lumicite/Embercite/Mysticite/Cruxidian/Deityte, lists at RVA 1CDE730/760/790/7C0).
  Fixed swaps: Spirit Iron Fragment 0x758D → Small Spirit Stone, Spirit Iron Chunk 0xB28C → Spirit Stone
  (so those two never drop), Elixir 0x5E7 → Spectral Salve under a condition.
- 783 drop tables are used by characters; 547 are not (scripts via `Character::AddDropTable`, chests,
  rewards…). Devotional Helmet is only in an unreferenced table (script-given, as expected).
- 25 characters are just named "Revenant"; their drop lists are tiny. Dev revenants' unique gear is expected
  in **equipment loadouts**: slot 0 (1156 × 0x294, 8 item ids from +0xDC, 0x18 apart) and/or slot 9
  (627 × 0x1A4, item ids at +0x68, +0xA4…+0xF4). Not decoded yet.

### Other tables holding item ids (not decoded yet)

slot 15 (316, id at +0) · slot 26 (1039, +0x48 one per item) · slot 28 (111 × 7 items: armor sets?) ·
slot 39 (802, id at +0) · slot 41 (52 × 5 items) · slots 42 / 48 / 55 / 72 (small lists: shops, rewards?).

## Ruled out

- No archive file has the item count (~2143) in its header or an array of string indices 1,3,5,…;
  neither does the exe. Tables are not plain copies of the skill table dumped by Nioh2CustomSkills either.
- `KTBT`, `CPSM`, `TMG_PACK` files in archive_01 are animation/physics, correctly skipped.

## UI textures / icons (archive_13 `TLSK3100` packs)

`tools/tlsk_extract.py` → `icons/` (item icons, names = `icon` column of items.csv), `ui_textures/<pack>/`,
`icons/index.csv`, `data/items_missing_icon.csv`. 935 packs, 13215 textures (10893 unique).

- Header: `+8 u32 count`, `+0xC u32 size`, `+0x10 u32 base`; table at `base + 0x40`, `count` × 0x14-byte entries
  (first u32 = texture header offset; **not sorted by offset**); then `count` NUL-terminated names in table order.
- Texture: 0x48-byte header (`u32 format, u16 w, u16 h, 5 × u32 1, u32 data size, u32 pitch, …`) + pixels.
  Format 3 = BC3/DXT5 (12967), 0 = RGBA8 (248).
- Name prefixes: `IT_` items, `IW_<type>_NNNN` weapons, `IE_` armor/accessories, `IC_` cosmetics, `tama_NN_A/B/C`
  Soul Core art (items reference `tama_NN`), `icon_` status/buff icons, `kamon_` crests, `chara_` portraits.
- 28 weapon/armor items reference icons that exist in no pack (`IW_*_9000/9001`, `IW_*_60xx`, `IE_M_0018_A_icon`
  "M 0018 CAP"): likely enemy-only or cut items.

## Revenants (slot 9)

`tools/build_revenants.py`: 623 rows, 535 with a grave name (240 distinct; the same "character" is reused across
missions with different gear), 453 with a mission. Killer / cause of death strings use `%ls` for the killer.

## Item sources (`tools/build_sources.py`)

Field layouts are in the script's docstring. Summary:

- slot 0 missions: 8 rewards from +0xD4, stride 0x18: `(u32 reward type, u32 kind, u32 id, u32 qty)`; kind 0 = item,
  kind 2 = random generator id (< 0x5E). Reward type (1–20) not decoded (first clear / rank / difficulty?).
- slot 26 forge recipes (0x54): +0x04 prerequisite recipe, +0x28 4 × (material, qty), +0x48 item, +0x50 unlock mission.
- slot 39 (0x2C): forge list + 9 shop consumables, mission ids at +0x20/+0x24.
- slot 15 fixed effects (0x5C): item at +0, 5 × (effect variant, value) from +0x24. Variant = slot 13 key
  (map 1E96ED8); slot 13 record +0 high 16 bits = slot 12 effect id; slot 12 (0x44) +0x24 effect name text.
- slot 41 clans (tea utensils), 48 bosses → Soul Cores, 55 yokai → materials, 42 unknown item list.
- Not covered yet: chests / corpses / pickups in map layouts, Kodama / Sudama / Hidden Teahouse shops, skill-made
  ninjutsu / onmyo items, starter gear. So key items, talismans, materials show up as "no known source" — expected.

Result: no named weapon or armor is revenant-only (all are also forgeable or rewards). Gear with no source under any id:
17 accessories (Earth / Wind / Lightning / Paralysis Omamori, Kodama / Sudama Netsuke, Pipe, Wise General's Pill Box,
Yata Mirror, Water Dragon, Katei, Magatama ×3, Medicine Case ×3), `L 0021 ARM` (hands) and `M 0018 CAP` (head).

## Corrections and additions (checked against in-game forge screenshots)

- **Fixed effects** are in the item record, not slot 15: `+0x6C`, `+0x70` = slot 13 keys; slot 13 record
  `+0` high 16 bits = slot 12 effect id (name `+0x24`, format `+0x2C`), value = slot 13 record `+8`
  (tenths when the format is `%d.%d`). Wooden Sword Proficiency Bonus, Mino Uchigatana Low Attack Ki
  Consumption -7.0%, Bizen Tachi High Attack Damage +5.0%, Kiku Ichimonji Thrust Damage +6.0% all match.
  Slot 15's lists are something else (meaning unknown) → `data/slot15_effects.csv`.
- Item record weapon stats: Break `+0xF0`, Block `+0xF4`, scaling `+0xC0..+0xDC` (Stamina?, Heart, Constitution?,
  Strength, Skill, Dexterity?, Magic?, Courage?; values 40 D+, 45 C, 50 C+, 60 B+), `+0xE8` attack: forge attack at
  level 190 = 661 + value for four swords. Level curve not found yet.
- Forge recipe `+0x08`: 4 × (base material type, qty); 1 Tamahagane, 2 Wood, 3 Ingot, 4 Lacquer (checked),
  5 Iron Platelet?, 6 Leather Platelet?, 7 Leather Cord?.
- Drop-list chance is `u16 chance /10000` + `u16 flag` (0/1/2, meaning unknown), not a u32.
- Revenants: `+0x30` bit 0 = benevolent grave, `+0x100` Guardian Spirit (slot 14, 0x130-byte records, name `+4`),
  Soul Cores `+0x104/+0x10C/+0x114`, consumables `+0x11C..+0x134`. The per-difficulty upgrade of their gear is not
  in this table (computed at run time).
- The Mujina script (archive_17 `02045`) holds 15 drop tables (Black Steel Axe, Mantra Sword, Slayer's Axe, ...):
  scripts are a source of their own, not decoded yet.
- Map pickups: `Item::AllItemPlacement` (RVA 9E0BB0) walks a list at global RVA 1E96DD8 that was empty in the dumps
  (filled while inside a mission?). Next: dump it with a mission loaded.

## Missions checked for hidden Locks (in-game placement dumps)
`tools/dump_placements.py --out dumps/<mission>` then `tools/list_placements.py dumps/<mission>`.
- The Village of Cursed Blossoms: 97 placements, no Locks (dumps/village_of_cursed_blossoms)
- The Forest Veiled in Darkness: 30 placements, no Locks (dumps/the_forest_veiled_in_darkness). Side missions
  reuse a main map, so "revenant graves nearby" only names the map; the user's screen names the mission.
- The Beast Born of Smoke and Flames: 213 placements (dumps/the_beast_born_of_smoke_and_flames):
  row 43 Ninja's Locks (corpse with Bizen Uchigatana, Shinobi Robes, Shinobi Hakama) at xyz 37084 1638 17225;
  row 76 Onmyo Mage's Locks (with Sacred Ash) at xyz 28841 3929 15031.

Placement content fields (confirmed on the Locks): list A = fixed item/table ids at +0x80 every 0x10 bytes;
list B = (u32 weight /10000, u32 ?, u32 id) from +0xF4 every 12 bytes. Drop tables with no item entries
(small ids like 0x15, 0x47) are random generators. Other fields (+0x28 unique id, +0x58 ...) can collide with
item ids: do not scan whole records.

Mission +0x20 is not the in-game recommended level (Forest Veiled in Darkness: +0x20 = 23, game says 9), but it
rises with the story, so it still sorts missions. Candidates: +0x24 (9/14/16 for Village/Forest/Beast), +0x30 (7/12/14).

## Map loader (traced 2026-12-05)

- RVA 93DD50: per-map load step. `manager+0x200` -> array of 2 file objects; file object `+0x428` -> loaded
  file data. The second file has a section table: u32 section offsets at +0x4, +0xC, +0x14, +0x1C, +0x24 (relative
  to the file start). Each section is used in place: +0x4 -> manager+0x38[1], **+0xC -> manager+0x28 = slot 5 =
  item placements**, +0x14 -> +0x1D0, +0x1C -> +0x1E0, +0x24 -> +0x1F0. Then calls the per-section builders
  (RVA 8E4A50, **923120** placements, 930B60, 8DC570, 91E300).
- RVA 923120 (placement builder): a hard-coded list of 344 entries {map key (0xEC3B..0x137C9), u32 count,
  pointer to a list of placement ids}; picks the entry whose key = the map being loaded and inserts those ids
  into the id map RVA 1E96DD8. So the records are raw file data (not in the exe: searched), and the id lists
  per map are in the exe.
- RVA 8D3B20 (placement active?): record +0 bit 0 enabled; +4 flag bits checked against game state
  (co-op / mode); +8 bitmask indexed by FUN RVA 974820 (maybe difficulty / NG cycle). Game state global RVA
  1E19C90: +0x1CE8 current mission id (read 0 outside a mission; unverified), +0x21B8 mode.
- Next: in a mission, read the file header at [[manager+0x200]+8]+0x428, get its size, and match the archive
  entry by size from the index (the old full scan skipped entries that failed to decompress).
- x64dbg: attaching works, but resuming with pass_exceptions=true after clearing a hardware breakpoint crashed
  the game (STATUS_SINGLE_STEP passed to it). Don't pass exceptions while hardware breakpoints are in play.

## Map files: all item placements offline (solved 2026-12-05)

- The loaded map file object (`[[manager+0x200]+8]`) holds the file's name at +0x20: a SHA-256 hash listed in
  `archive/lfm_order_03.bin` (one hash per entry of archive_03.lnk, in entry order). Example: The Viper's
  Sanctum -> `0B5FE31B…` -> archive_03 entry 84.
- Scrambled storage: entry = 32-byte prefix `M$w$U4mbUZVm$x6&Nk%6.zpS6(kCJYpn` + file; every byte that is not 0
  and not the key byte is XORed with `dqPXh2L2J5shiDV9`[pos % 16]. Both strings are constants in the exe.
  3171 entries in archives 01/03/10/11/14/17/18 use it (the 344 map files are all in archive_03).
  `tools/extract_mapfiles.py` decodes them all into mapfiles/.
- Map file: 5 x (u32 record size, u32 section offset); sections 0xC4 (?), **0x18C placements**, 0xA4, 0x48, 0x44.
- Map key -> file: exe table RVA 1D7DD40, 3856 x (u64 ptr to a 0xC0 record, u64 key); a map key's record starts
  with its file's hash. Mission -> map key: slot 0 record **+0x1E0**. `tools/map_keys.py` -> data/map_files.csv.
- Verified: the decoded placement sections of Village of Cursed Blossoms, Forest Veiled in Darkness and Beast
  Born of Smoke and Flames are byte-identical to the live dumps.
- One map file serves the main mission, its side missions and all 5 difficulties. Record +8 is 0x1F on 4831 of
  4978 placements: likely one bit per difficulty (unverified). The Third Word's map has flags0 = 0 and mask 0 on
  all 81 placements (unclear what that means).
- `tools/build_placements.py` -> data/placements.csv (4978 placements, 141 maps) and data/placement_locks.csv
  (55 collectible spots). Current mission id: game state global RVA 1E19C90 +0x1CE8 (verified: 0xF54 in
  The Viper's Sanctum).

## Revenant level and gear per difficulty (solved)

- RVA 96D360 builds a revenant fighter from its slot 9 record (called from RVA 9B7470 when a grave spawns):
  - shown level = B + record **+0x34**, capped at 750 (RVA 16000FC), where B = game state +0x11C if it is
    230 or less, else int((+0x11C - 230) * 0.6 + 230) (RVA 1B3B7E0, 15FD174). Verified: Viper's Sanctum Demon
    base 434 -> 352, Nagai Nagahiro +6 = 358 (user's screenshot). Stats = level * record +0x40..+0x5C / 100 + 5
  - gear level = game state **+0x120** + record **+0x38**; each of the 8 gear slots (record +0x60 + 0x14*k)
    goes through RVA 8D43E0 with that level and the quality bonus game state +0x124 (float).
  - game state = static object at RVA 2244D40 (pointer at RVA 1E19C90).
- Where the base comes from (RVA 965C40, found by scanning the exe for code writing +0x11C, +0x120 and +0x124
  close together; game state +0x1CF0 = current mission record):
  - normal missions: +0x11C = mission record u16 **+0x0C**, +0x120 = u16 **+0x0E**, +0x124 = f32 **+0x60**.
    Every difficulty has its own mission record; +0x14 points to the Dream of the Samurai copy.
  - Underworld (+0x21B4 = floor): +0x11C = u32 table at RVA 15F2470 [floor] (1300 at floor 0 .. 3600 at 0x8A);
    +0x120 = u16 table at RVA 156A2C0 [level] (levels above 1300 -> 200); +0x124 = 37 + 0.0741 * floor + a
    value picked by RVA A1FCE0 (progress, run time).
  - a co-op/expedition branch (+0x1E40 set) uses +0x1E2C instead; the Training Ground uses a progress table.
- Verified live: Viper's Sanctum Samurai 19/19/-0.29, Strong (mission 0x418) 170/162/0.64; Nagai Nagahiro
  (+0x34 = 6) shows level 176 on Strong and 358 on Demon (base 434, compressed to 352). Beast Born graves on Samurai: 12 + 0/1/2/3/3.
- Mission card recommended level looks like +0x0C - 1 (Forest Veiled in Darkness: 10, card says 9).
- data/missions.csv has enemy_level, gear_level, quality, samurai_id; data/revenant_list.csv has level_offset
  and gear_level_offset; the viewer shows each grave's level, gear level and quality on all 5 difficulties.
- Gear rarity is rolled when the grave spawns (RVA 8D43E0 -> C3DFB0). Gear slot = (kind, generator, item, param,
  rarity table); rarity table = slot 57 row (id map RVA 1E96E28), u32 weights Common..Divine summing to 10000.
  - Divine first, with chance game state +0x12C / 10001 (mission +0x5C: Strong 50, Demon 1500, Wise 2500,
    Nioh 4000; plus player bonuses from RVA A22F10).
  - else roll r uniform in [floor, 10000] (RVA C3F070); floor = piecewise curve of game state +0x128 (mission
    +0x58: 0 on Samurai, 40 after = floor 1550; curve at RVA 163B330). r walks the weights (RVA C4AF20); Divine
    needs a progress flag (+0x7B7B8 of the player object, assumed set from Strong on), else Exotic.
  - then +1 tier per difficulty above Strong (Demon +1, Wise +2, Nioh +3), up to Divine; a Divine roll on
    Wise/Nioh can become Ethereal with the player's Ethereal chance (RVA C3F190).
  - Matches the user's Nagai Nagahiro screenshots on Strong, Demon, Wise and Nioh. The slot's "param" (e.g. 3)
    is not rarity. data/revenants.csv now has param and rarity_table; the viewer has a difficulty picker.
- The gear roll's random generator is seeded in RVA 96D360 with revenant id * 0x10000 + two bytes of the save
  slot (player object +0x560DC / +0x560E8, per slot 0x21330), so a grave shows the same rarities until those
  bytes change. The user reports graves never give Ethereal.
- Graves with no named mission: 149 have mission 0 (copies of named graves, some at identical spots; probably
  unused); 0x1A72 (14) and 0x33 (3) are unnamed difficulty-0 missions on tiny maps (03_0072, 03_0070) with 1-2
  item placements (test maps); 0x1C2 (4) is an unnamed mission with round levels 10/200/400/600/800 (test).
- Revenant drops: 25 "Revenant" characters (slot 2) with drop lists such as 0x4A4FB: generator 0xA 32%,
  0x14 11.2% and 8%, 0x1E 60%, Elixir 8%; 0x467B5: Ochoko Cup 40%. Generators (RVA C45170 switch): 0xA,
  0x14-0x1A, 0x1E, 0x3C+ = random gear (RVA C43FC0, weighted toward the player's weapon types; 0x1E = 2% weapon
  else armor); 0x28/0x29 = random item of kind '$' at a given rarity (C44D10); 0x2C = C44F60. The drop of the
  revenant's own gear is not in these lists: not found yet (good x64dbg target: break on reads of the fighter
  object's gear, +0x128 + 0x88*k, when a revenant dies).
- Revenant gear drop (found statically in RVA C45980, the main drop function, called on death; C46F10 is its
  special-enemy part): if character +0x548 is set, take the equipment holder (+0x270), revenant level L (holder
  +0x218) and player level P (+0x1C47AC of the player object).
  - pieces = min(4, int(1.0 + rand01 * 1.2 + max(0, L - P) * 0.2 * f)), f = 1, or clamp((200 - L) / 50, 0, 1)
    when L > 149 (constants at RVA 1B3B884, 1B3B8BC, 1B3B748, 1B3BA58; rand01 = RVA 1428230, 0..1). If
    character +0x54E is set, 6 pieces instead.
  - slots: a shuffled list of 7 slot indices (0, 9, 2, 3, 4, 5, 6 at RVA 163C9C0) into holder +0x3C8 + 0x88*i;
    the first `pieces` are tried, an empty slot gives nothing.
  - a piece with rarity > 4 (Ethereal) becomes Divine Fragment 0xE6CF x3 unless the Ethereal flag is set, the
    difficulty is 4+ (Wise/Nioh) and rand(0..10000) < player Ethereal multiplier (base 1.0, RVA C3F190) *
    table RVA 1CDE6E8 [difficulty] (Wise 800, Nioh 900). Explains the user's Divine Fragment x3.
  - dropped gear level is capped by RVA BC2CBF0 (the player's current max, <= 200).
- Grave gear can be Ethereal: in RVA C3DFB0 a Divine result before the difficulty bump becomes Ethereal with the
  same 8% / 9% (times the player's multiplier) on Wise / Nioh. The viewer now counts it.
- x64dbg crash 3 (2026-12-05): fresh attach, no saved breakpoints, hardware execute breakpoints on RVA C46F10
  and C45980 (disabled with bphd while travelling, re-enabled with bphe). The game exited with 0x80000004
  STATUS_SINGLE_STEP and no breakpoint event when the user broke an object that dropped an item: the breakpoint
  fired but x64dbg never saw it. Likely the game hides its worker threads from the debugger
  (ThreadHideFromDebugger) or bphd/bphe left stale debug registers. Rule: no breakpoints in game logic
  (reading memory is fine) unless ScyllaHide is installed and a test breakpoint is shown to work first.
  x64dbg also re-saves C:\x64dbg\release\x64\db\nioh2.exe.dd64 on exit: delete or move it after every session.
- x64dbg crash cause: on attach it restores hardware breakpoints saved in C:\x64dbg\release\x64\db\nioh2.exe.dd64;
  deleting them in x64dbg left them in some threads' debug registers -> unhandled STATUS_SINGLE_STEP. Move that
  file away before attaching.
- Locks and difficulty (checked 2026-12-06 for the user): 52 of the 55 in-mission Lock spots are on maps loaded
  by all five difficulties and carry mask 0x1F (all five bits), so they are the same pickups on every difficulty,
  as in Nioh 1. Exceptions: the 3 Dojo novice maps (only the Samurai missions load them) and The Third Word's
  map (3 Swordsman's Locks, mask 0 like every placement on that map; meaning unknown).
- Collectibles tab rebuilt like Nioh 1 (2026-12-06): mission rewards per difficulty (mission +0x10, rewards
  +0xD4), in-mission spots (placement_locks.csv) as "any difficulty", Dojo novice maps under Samurai, The Third
  Word (mask 0) under Unknown; grouped by mission-select region from data/mission_regions_source.csv (Fextralife
  mission list) plus shared maps for Twilight / online missions. 257 rows.

## Link check after the Nioh 1 script-link slip (2026-12-07)

Nioh 1's mission -> script link (+0x1A8 key -> file name -> archive_08 entry) pointed one file too far for most
missions (see the Nioh 1 notes). Checked here:
- Nioh 2 data does not use any script link: revenant graves carry their mission id in the record (+0x10), and
  item placements go mission +0x1E0 -> map key -> archive_03 file (tools/map_keys.py).
- That placement link is right: the three live placement dumps (dumps/village_of_cursed_blossoms,
  the_forest_veiled_in_darkness, the_beast_born_of_smoke_and_flames) are byte-identical, record for record
  (97/97, 30/30, 213/213), to the map files they link to (03_0082 at +0x970C, 03_0109 at +0x1BC8, 03_0083 at
  +0xE150).
- Scripts are linked now (below); the slip IS there, in the other direction.

## Scripts decoded; script sources, map placements and table rewards as sources (2026-12-07)

- Reader shared with Nioh 1 (nioh1/tools/mudscript.py, imported by path): same format and VM;
  all 1,339 Nioh 2 scripts disassemble. The one fix: opcode 0x49 takes ONE u16 (Nioh 1 never uses it). The
  slot -> name rule holds (Script::Create gets sub_event names, Debug::PrintString debug text).
- Placement ids: as in Nioh 1, not in the map files; RVA 923120 builds 24-byte entries (u32 map key, u64 pointer
  to a u32 id array, u32 count) plus the arrays, mostly as immediates, four arrays copied from .rdata (RVA 15DDF70,
  15DEDB0, 15DC160, 15DE2D0). tools/placement_ids.py: 141 maps with placements, all matching map_files.csv in
  key and count (200 more keys have no placements).
- Mission script key = mission +0x1DC (item placements +0x1E0). Checked with the placement ids scripts use
  (Item::Placement, Gadget::GetPlacementItemPosition / ResetPlacementItemGetFlag, Item::IsAlreadyGetItem): where
  checkable (8 scripts, files 42..139) the script a mission runs is the file AFTER the one the key names (Nioh 1:
  the one before). placement_ids.mission_scripts() applies it (20 rows confirmed, the rest take the nearest
  confirmed offset). Results read right: Village Cemetery Key -> The Village of Cursed Blossoms, Kitanosho Keep
  Key -> Ruin Draws Near, Devotional Helmet text -> Mori Ranmaru's grave in The Warrior.
- tools/build_scripts.py -> data/script_sources.csv (291 rows, 107 items): Character::AddDropTable (keys, event
  drops; Function::AddDropForYokaiBoss / AddDropForHumanBoss = mission boss random gear),
  AddDropTableShiguruiPercent (revenant smithing texts), AddDropFixItem and Item::AddEquipment (slot 15 preset
  gear, id map RVA 1E96AF8, +0 item), SetFallKillGetItem, Item::AddItem (NPC gifts: Toukichiro, Hanbei, Mumyo,
  the dung-ball trader...), Item::RandomDrop (objects), Mujina::DropItemTable. Loadouts (setup_mission,
  ElixerReset, Setup_Equipment_Slot2) and debug functions skipped.
- build_sources.py now also counts map placements ("Placed in maps", from placements.csv item_ids/table_ids)
  and kind-2 mission rewards (a drop table rolled as the reward; most kind-2 rewards are random-gear generators).
  "Script-only drop table" is gone: a table counts as "Unused drop table" only if no character, map, reward or
  script uses it, and it no longer counts as a source (verdict "only in unused drop table", 62 named items,
  e.g. Tortoiseshell Hairpin, Twin Fox Orb, Lone Sword & Catfish Tail: their source is still unknown).

## Maps tab (2026-12-07)

Every map key with an item-placement file (data/map_files.csv, 344: 141 with item placements), in file order, as
square cards with screenshots viewer/screenshots/map-<file>.jpg (+ -2, -3 ...). Status from the missions that
point at the key (+0x1E0): named, unnamed rows only, or none.

## PS4 vs PC (2026-12-08)

- Item table (slot 4, 0x1A0 records) vs PS4 1.27 `database/item_database.bin`: identical for all 2,491 shared items
  once the two string-offset fields (+0x14 icon, +0x20) are ignored. PC adds two records PS4 lacks: Raijin Helmet
  (0x463C, head, IE_X_7001) and its smithing text (0x91B4); Raijin Feathers (0xCD59, talisman) also has no source.
  So Nioh 2 PC did not blank items like Nioh 1 did.
- PS4 bonus content (DLC entitlement packages: Demon Horde Armor/Weapons, First Samurai Armor, Kamaitachi Helmet,
  Tanuki Helmet, The First Samurai, Darkness in the Capital, The Tengu Disciple): on PC the gear forges "from the
  start" but the smithing texts have no source: Demon Horde (armor + 9 weapons) and Tanuki Helmet only in unused
  drop tables (probably the boon bundles), First Samurai Armor none. Kamaitachi Helmet and its smithing text drop
  from Kamaitachi. Equip test in game (2026-12-08): Demon Horde, Raijin, Tanuki and First Samurai models and icons are all
  present and correct on PC, so only a smithing-text gift is needed (no model restore).

## Bonus gift bundles (2026-12-08)

- RVA C3EB70 builds bundle `n` (0-9) from a table at RVA 163C4B0 (10 × {u64 ptr, u32 count}). Entries are 12 bytes
  `(kind, key, item)`: kind 0 = item id from the item table (a smithing text), kind 1 = slot 15 key (a made piece of
  gear, resolved through id map RVA 1E96AF8). Given items get +0x10 |= 0x40 (0x44 for gear) and +0x1A = bundle index.
- RVA FEEAC0 (case 8 of its state machine) gives the gifts and sets their flags; RVA F66950 counts what is waiting.
  - Bundles 0-9: given when bit n of the entitlement mask (global RVA 1F22228, +8) is set and bit n of save +0x7BB88
    is clear (then sets it). 0 Kamaitachi Helmet; 1 Demon Horde Armor + Sudama Netsuke; 2 Demon Horde weapons
    (9 texts + 9 weapons) + Kodama Netsuke; 3 First Samurai Armor; 4 and 8 Tanuki Helmet; 5-7 empty;
    9 Ornate Gold Armor + Sohaya Deserter Garb (texts + all 10 pieces).
  - Save +0x7B870 clear → Million Demon Armor text 0x2BD0 + 5 pieces (list RVA 16E0950); sets save flag 0xE8.
    No other condition: every PC character gets it.
  - Save +0x7B8BF clear and RVA F95900 true → Ornate Gold + Sohaya Deserter (texts list RVA 16E0990, pieces list
    RVA 16E0968); sets save flag 0x137 and system flag (global RVA 1E66408)+0xC9A9. F95900 = system flag set OR
    clock (RVA A20090, microseconds since 1970) < 0x5BC501FC59000 = **2021-02-27 12:00** (PC launch bonus). So the
    PC-clock trick works, and once one character has claimed it every later character on the save gets it too.
  - Save +0x7B7FC clear → Valve Helmet text 0x1F08 + Valve Helmet (slot 15 key 0x96D42); sets save flag 0x74.
- Not in any gift: Raijin Helmet text 0x91B4 and Raijin Feathers 0xCD59 (source still unknown).
- Store ownership: the entitlement mask (global RVA 1F22228 → +8, bit n = bundle n) read 0xE6 on the test PC: the
  Demon Horde Armor and Weapons bundles (1, 2) are sold on PC and the game gives them to owners itself; 5-7 are
  owned but empty. First Samurai (3) and Tanuki (4) are not sold on PC.
- Lost-DLC cleanup (load state machine RVA A5E190, states 0x29/0x2A): RVA A0F590 asks whether any bundle is claimed
  (player+0x7BB88) but not owned; if so a dialog is shown and RVA A166D0 removes items whose tag (item+0x1A unless
  +0x10 bit 18; RVA C3EB50) is that bundle, from every item list and the known-recipe list, then clears the bit.
- Item lists in the player object (u16 id at +0): 700 × 0x90 at +0xED3B0, 400 × 0x88 at +0x105D70, 300 × 0x88 at
  +0x119C30, Item Box 4000 × 0x88 at +0x123B90 and 400 × 0x88 at +0x1A8890. Item::GetItemNum (RVA A1E070) covers
  only the first three. The "obtained" hash set at +0x1B5D10 (Item::IsAlreadyGetItem) is not kept across loads.
- **Known forge recipes** (found by comparing the save before and after handing smithing texts to the blacksmith):
  count at player+0x1E078C, 4-byte entries from +0x1E0790 (u16 slot 26 recipe key, u8 bundle tag, u8). Handed-over
  texts add their recipes first; the first visit also adds every recipe unlocked so far. Bonus gear recipes have
  unlock mission 0 ("available from the start") and only enter the list through their text.
- While a save loads, the player object can be filled and then overwritten: items added at that moment are lost.

Bonus Gifts mod (`mod/bonus_gifts`, list generated by `tools/gen_bonus_gifts.py`): gives each bonus text and its
gear unless the bundle is owned, the text is held in any list, or its recipe is known; a gift counts once it stays
for 3 checks 5 s apart (retried up to 3 times per session). Confirmed in game 2026-12-08: gifts arrive and stay,
owned Demon Horde bundles are skipped.
