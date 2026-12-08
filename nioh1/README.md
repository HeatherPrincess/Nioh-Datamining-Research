# Nioh 1 Secret / Hidden Items

Finding Nioh 1 items that come from only one place (a dev-placed revenant such as Mori Ranmaru in Falling Snow, a
single mission spot, a scripted condition) or from nowhere at all, by reading the game's own data files rather than
relying on wiki coverage.

The Nioh 2 counterpart is `../nioh2/`. Both games share the same archive format,
so findings there about file layouts usually apply here too.

## Plan

1. Extract the game's data files (done: `tools/lnk_extract.py`).
2. Decode the text tables into item ID → name/description.
3. Decode the parameter tables: items, fixed effects, drop and reward tables.
4. Decode mission layouts: dev revenant placements and their gear, chests, corpses.
5. Cross-reference: items with one source, or none, are the candidates.
6. Check against known wiki examples (Rokuji-myogo, Tokan, Khakkara Ushirodate, Wakan kabuto), then build the spreadsheet.

## Usage

```
python tools/lnk_extract.py --game "C:\Program Files (x86)\Steam\steamapps\common\Nioh" --out extracted
```

Writes data, text and script files to `extracted/archive_NN/` (graphics, models and audio are skipped; `--all` keeps
them). `extracted/` is not tracked by git.

## What's where

Same archive numbering as Nioh 2: 00 parameter tables (~240), 07 skill data, 13 `TLSK`/`LCSK` layouts (~3,000),
19 string tables (~270). No game data is encrypted. The exe is SteamStub-wrapped like Nioh 2's, so Ghidra work will
need an in-memory dump; none exists yet.
