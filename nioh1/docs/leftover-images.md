# Nioh 1 leftover / dev images

From `python tools/tlsk_extract.py`: 6,091 UI textures in 695 packs, written to `ui_textures/<pack>/`.
The names are the texture names stored in the packs. Search with:
`find ui_textures -iname '*temp*' -o -iname '*dummy*' -o -iname '*test*' -o -iname '*sample*'`.

## Dev-build screenshots used as placeholder backgrounds (the best finds)

Most of these are 1920×1080 captures from development builds. Several still show the engine's performance overlay
(`CPU UPDATE / CPU RENDER / GPU / GMEM`, `[GAME_MODE_TYPE_ACTION]` / `[GAME_MODE_TYPE_CINEMATIC]`).

| File | What it shows |
|---|---|
| `00230/temp_00.png` | A map of all of Japan labelled **"2016.4.1. test"**, with PS4 button prompts: an early world-map / region-select mock-up. |
| `01597/temp_yashiro_BG.png` | An early in-game shot at a shrine. The player model is a pale, untextured placeholder in shorts. A debug text menu ("Level up / Swap guardian spirit") and an early HUD are visible. |
| `02364/temp_BG_kajiya.png` | The blacksmith's "Sell" screen from a dev build, with the perf overlay. The character on the right does not match the final blacksmith. |
| `02062/temp_bg_04.png` | The shrine "Offering" screen with 9,999,074,749 Amrita, a placeholder weapon named **"斧08" (Axe 08)**, and the perf overlay. |
| `01229/temp_BG_waza_custom2.png` | Skill-customisation screen for Dual Swords, with a **組み討ち "Kumiuchi" (grapple)** option and a video preview; perf overlay. |
| `00709/temp_BG_tea_result.png` | A **"勢力戦" (faction war)** reward screen dated **2016-11-08**: team **紅 Red 50 vs 白 White 0**, affiliation Oda. The final game's clan battles do not have this Red/White form. |
| `01699/temp_BG.png`, `temp_BG2.png` | An early Kyushu region menu ("Shrine / Blacksmith / Dojo / Torii / Hidden Teahouse"), an inset map of Japan, and a list of the same mission ("Dazaifu no Kai") repeated. |
| `01927/temp_BG__01927.png` | An early Kyushu map: Isle of Demons with rewards Tanegashima Rifle, bullets, Ochoko ×3 and Himorogi ×1, 3,000,000 Amrita, and a Kodama counter of 0/9. |
| `01651/temp_BG3.png` | An English mission-select mock-up (Isle of Demons, level 5). |
| `01288/sample_2.png` | A placeholder English **"COOP SUCCESS"** results screen (green/blue placeholder bars, 9999999 values). |
| `00230/sample.png` | A mock-up of the staff credits. |
| `00852/mission_image_dummy.png` | A dummy mission picture (William on a bridge in front of a giant yokai). |
| `00852/narrator_dummy.png` | William art used as a dummy "narrator" portrait. |
| `02364/temp_BG_tearoom.png` | Placeholder tearoom background. |

## Placeholder UI pieces

- `00039/test_500.png`: a colour-square test pattern.
- `00917/temp_tex_A/B/C.png`: labelled "temp_tex_A / 加算texture" (additive texture).
- `02787/test_player_gauge.png`: a "Host Player" gauge test.
- `02834/temp_coop_gauge.png`.
- `00060`, `00102`: `interact_temp_icon_01..15, 99`.
- `temp_btn_*`, `temp_brn_01_GD` (a typo for btn), in many packs.
- `00080`, `01836`, `00528`: `dummy_icon_*`.
- `00130`: `list_icon_dummy_A..D`.
- `02686/dummy_kamon.png`: a box with "dummy" on it.
- `00002/test_eff_UV_*`.
- `00230/dis_test.png`: a radial distortion test.
- `area_map_dummy`, `area_name_dummy`, `record_category_icon_dummy`, `list_plate_torii_dummy`, `dummy_item_rarity`.
- `icon_*shugo_00_dummy`: guardian spirit icons.
- `00153/no_image.png`.
- `00110/temp_info_weapon_window.png`.
- `02246/black_frame_test.png`.
- `01887/status_BG_temp.png`.

## Other archives

- **archive_01**: scrambled like archive_03 (key `u2ms9b6c954lz0hy`). It holds G1T texture packs, mostly sets of 5 / 10 / 15 model material textures.
  - `python tools/g1t_extract.py --archives 1,2` writes 512-px previews to `textures/archive_NN/<entry>/`.
- **archive_02**: weather / water textures (plain G1T).
- **archives 10, 11, 17, 18**: plain G1T and MDLR files, about 21 GB of model and map textures. Not extracted.
- **archive_05**: `_N1G` files (fonts). **archive_14**: shaders. **archive_16**: audio.
- **archive_13**: the UI packs above. LCSK8300 files are layouts (no images); they reference names such as
  `black_frame_test`, `dummy_icon_L` and `chara_HANZO`.
