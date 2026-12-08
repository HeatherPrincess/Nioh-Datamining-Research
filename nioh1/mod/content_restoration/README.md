# Content Restoration (Nioh 1, PC)

Puts back the content the PC version of Nioh blanked, using the PS4 1.23 data:

| Restored | Details |
|---|---|
| Nioh's Tachi, Dual Katana, Spear, Axe, Kusarigama | names, stats, effects, icons, 3D models (blades, sheaths, both Dual Katana blades) |
| Nioh Armor: Kabuto, Do, Kote, Hizayoroi, Suneate | with the Nioh Incarnate set bonus and 3D models |
| Visitor's Dragon, The Good Fox, Lucky Tanuki Kabuto | the pre-order kabuto, with their fixed effects (Amrita +7%, Luck +8, Gold +20%) and models |
| 9 smithing texts | for all of the above: forging gives full copies with their fixed effects. Given once to every save that lacks them (see below) |
| Fujin Helmet smithing text | the Epic Games Store bonus helmet (already in the PC files): its smithing text is given like the others |
| Garnet Prayer Beads, Dancer's Fan | two console pre-order charms PC turned into unused "Omamori Charm" records |

Confirmed in game: all weapons and armor show and equip with their models; forging from the smithing texts gives
items with the right fixed effects. Not restored yet: the Boons menu (on console it hands these out to pre-order /
DLC owners; on PC it is gated by store-ownership checks, which this mod does not fake).

How players get them: on console these came from the Boons menu, which on PC is gated by store-ownership checks
(not faked by this mod). Instead, when a save is loaded the mod gives each of the 9 smithing texts (and the Fujin Helmet's, an
Epic Games Store bonus that is in the Steam files too) the save does not have yet, through the game's own add-item code (the one the mission scripts use); saves that already have them
get nothing. Forging then works as normal. Fail-safes: the gift waits until a save's inventory is loaded, checks
the game functions it calls match the tested game version, catches errors, and turns itself off after 5 failures.

Source for the two charms instead: both join the random accessory pool (item +0x90 bit 0 and the regular
accessory pool entry, weight 2 instead of the usual 1), so they turn up in the blacksmith's Special Finds and as
random accessory drops, with rolled effects plus their fixed effect. This is our choice, not console data: on
console both were boon-only. Confirmed in game: both appeared in Special Finds.

Online: safe with unmodded players. They see stand-in models (e.g. the Nioh Armor as Unusual Armor, the kabuto
as a Scout Armor mengu), because their game uses its own PC item records; nobody crashes.

Everything happens in memory: game files and saves are not changed. Removing the folder undoes it (restored
items in your save then go back to "Unnamed Item" with the placeholder look).

## How it works

- Item data: every field the PC build blanked is written back into the loaded item table; icons are renamed in
  place (PC still has every icon).
- Models: item model value -> model table -> resource -> a "factory" whose file keys PC replaced with 0xFFFF.
  The DLL puts the PS4 keys back and answers the game's key lookup with the files in `files\`. The engine loads
  file names that are in no archive as loose files from the game folder, so no archive is touched.
- The files are the PS4 models and textures converted with `tools/ps4_to_pc.py` (byte-identical to PC's own
  files when tested on a helmet that exists on both).

## Install

1. Copy `dinput8.dll` from the Nioh Native Mod Loader (Nexus, Nioh 2 mod 671) next to `nioh.exe`; it works for
   Nioh 1 unchanged.
2. Put the mod in `mods\ContentRestoration\` (the loader only loads DLLs inside a subfolder of `mods`):
   `content_restoration.dll` and `files\` with the 51 files listed in `restore_files.txt`. The folder may have
   another name: the file names follow the DLL's location.
3. Start the game. `content_restoration.log` should say "key lookup hooked: yes, factories patched: 34 of 34,
   models on" and, once a save is loaded, "24 of 24 items restored".

## Build

- `python tools/gen_content_restoration.py` regenerates `restore_data.h` / `restore_files.txt` from the PS4 and PC
  data and checks every patch site, icon and file.
- Convert the PS4 folders listed in `restore_files.txt` with `python tools/ps4_to_pc.py <PS4>/character/<folder>
  <out>/<folder>` (PS4 1.00 base package).
- `build.bat` (Visual Studio Build Tools, x64). Tested on the Steam exe (dumped 2026-12-05); the DLL checks the
  bytes it patches and turns the model part off if they differ.
