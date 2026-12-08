# Nioh 2 Secret / Hidden Items

Finding Nioh 2 items that come from only one place (a dev-placed revenant, a single mission spot, a scripted
condition) or from nowhere at all, by reading the game's own data files rather than relying on wiki coverage.

The Nioh 1 counterpart is `../nioh1/`. Both games share the same archive format.

## Plan

1. Extract the game's data files (done: `tools/lnk_extract.py`).
2. Master item list (done: `data/items.csv`). The tables are read from the running game: with Nioh 2 loaded,
   run `tools/dump_tables.py --bytes 0x200000 > dumps/summary.txt`,
   `tools/dump_idmaps.py`, `tools/dump_idmaps.py --lo 0x228A510 --hi 0x228A700 --out dumps/text`, then
   `tools/build_items.py`.
   `data/unnamed_items.csv` lists the 492 "Unnamed Item" / blank rows with their ids.
3. Enemy drops (done: `tools/build_drops.py` → `data/drop_sources.csv`; drop tables no enemy uses →
   `data/unreferenced_drop_tables.csv`). Still to do: shops, rewards, forging, fixed effects.
4. Revenants (done: `tools/build_revenants.py` → `data/revenant_list.csv` grave name / killer / mission /
   position, `data/revenants.csv` one line per gear piece). Still to do: chests, corpses.
   Icons: `python tools/tlsk_extract.py` → `icons/` + `ui_textures/` as PNG (~10 min; `--icons-only` ~1 min).
5. Cross-reference (first pass done: `tools/build_sources.py` → `data/item_sources.csv`,
   `data/item_source_summary.csv` with a verdict per item, `data/fixed_effects.csv`). Missing: map pickups / chests,
   special shops, starter gear.
6. Check against known wiki examples, then build the spreadsheet.

## Usage

```
python tools/lnk_extract.py --game "C:\Program Files (x86)\Steam\steamapps\common\Nioh2" --out extracted
```

Writes data, text and script files to `extracted/archive_NN/` (graphics, models and audio are skipped; `--all` keeps
them). `extracted/` is not tracked by git.

## What's where (Nioh 2, v1.28)

| Archive | Contents |
|---|---|
| 00 | 518 files with the same 7-section layout and similar proportions (per mission/area?), plus 2 odd ones |
| 06, 08, 15, 17, 18 | compiled scripts (bytecode; each starts with a date and the full table of API names it imports) |
| 07 | skill tables, some plain text (`skill_cat_id:5`) |
| 10 | multi-table containers with 45 / 47 sections, probably one per character or enemy |
| 12 | `SCEN` scene files (possibly object placement) |
| 13 | `TLSK` UI texture packs incl. all item icons (`tools/tlsk_extract.py`), `LCSK` layouts |
| 19 | UTF-16 string tables (`tools/strtab.py`): section number = language (2 = English) |

Key English string tables (archive_19): `00023` items (name/description pairs), `00256` special effects,
`00089` missions, `00011` characters. Research findings are in [docs/research-notes.md](docs/research-notes.md).

No game data is encrypted. Only the exe is (SteamStub DRM); a decrypted dump and the Ghidra project are at
`D:\ClaudeAiResources\GhidraProjects\Nioh2`.
