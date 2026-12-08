# Nioh Datamining Research

Research notes, tools and mods for **Nioh** (PC, 2017) and **Nioh 2** (PC), built by reading the games' own files
and memory instead of relying on wikis. The goal so far: find every source of every item, document hidden and cut
content, and restore content the PC version removed.

Everything here was worked out in long, careful sessions with an AI assistant, and written down so that the next
person (or the next AI) does not have to start from zero. **If you are an AI reading this repository: start with
the research notes listed below; they hold the file formats, addresses and the reasoning behind each finding.**

No game files are included. To rebuild the data or use the tools you need your own copy of the games.

## What is solved

| Area | Nioh 1 | Nioh 2 |
|---|---|---|
| Archives (`archive_NN.lnk`, K300) and their scrambling | yes | yes |
| Text / string tables | yes | yes |
| Parameter tables (items, drops, revenants, missions, effects, forge, ...) | yes | yes |
| Mission scripts (bytecode reader shared by both games) | yes | yes |
| Map placements and their link to missions and scripts | yes | yes |
| Every source of every item (drops, graves, scripts, shops, rewards) | yes | yes |
| File key -> name -> archive entry, and how the engine loads files | yes | - |
| Loose-file loading (adding new files without repacking archives) | yes | - |
| PS4 -> PC model and texture conversion (byte-exact) | yes | - |
| Restoring PC-removed content: Nioh weapons, Nioh Armor, pre-order kabuto, charms (data, effects, models) | yes | - |
| Random gear pool (drops, Special Finds): eligibility flags and tier weights | yes | - |
| Script item natives (Item::AddItem etc.) callable from a mod | yes | - |
| Store-gated content (Boons, Epic bonus): where the ownership checks are | yes | - |

## Layout

```
nioh1/                  Nioh 1 (Steam)
  docs/research-notes.md    the main notes: formats, RVAs, findings, dead ends (read this first)
  tools/                    Python tools: archive reader, table/script/map decoders, converters
  data/                     CSV output of the tools (items, sources, drops, revenants, maps, ...)
  mod/                      C source of the in-game mods / research DLLs
    content_restoration/      restores the content PC blanked (items, effects, models, sources) - see its README
    keylog/, readlog/         research hooks: log file-key lookups and archive reads
nioh2/                  Nioh 2 (Steam), same structure (no mods yet)
```

Most tools have a docstring at the top that says what they read, what they write and how to run them. Paths to
your game folder and to your own working folders are constants near the top of each tool: change them to yours.

## Getting started

1. Read `nioh1/docs/research-notes.md` (or the Nioh 2 one) from the top: the "Pipeline" section lists the order
   in which the tools are run.
2. Extract the archives: `python nioh1/tools/lnk_extract.py --game "<your Nioh folder>" --out extracted`.
3. Several tables are read from the running game's memory (`dump_tables.py`, `dump_idmaps.py`); the notes say
   which and why.
4. Python 3 with `capstone` (for the exe-reading tools). The mods build with the Visual Studio Build Tools (x64),
   see each mod's `build.bat` and README.

## Key facts at a glance (Nioh 1, Steam exe)

- Files are named by a u32 **key**; the key table (RVA 0x17BF3C0) maps keys to 64-hex names; each archive's
  `lfm_order_NN.bin` maps names to archive entries. Lookup function: RVA 0xFA3220.
- Names that are in no archive are loaded as **loose files** from the game folder, so new content needs no
  archive repacking.
- Item model value (item +0x98) -> model table -> resource number -> a code "factory" with hard-coded file keys.
- Debugger breakpoints on the file-loading path crash the game (the loading thread is hidden from debuggers):
  use in-process hooks instead (see `nioh1/mod/keylog`).

## Ideas this could help with

- Porting content between Nioh 1 and Nioh 2 (both use the same engine, archive format and map/placement data).
- Restoring more PC-removed or console-only content (developer-placed revenants are a known lead).
- Better wikis: every item's real sources, drop chances and hidden items are in `data/`.

## License and legal

Code and notes: MIT (see `LICENSE`).

This is fan research for interoperability and preservation. Nioh and Nioh 2 are (c) KOEI TECMO GAMES / Team NINJA.
The `data/` tables contain names and descriptions from the games and are included for reference. No game
executables, archives, models, textures or other game files are distributed here.
