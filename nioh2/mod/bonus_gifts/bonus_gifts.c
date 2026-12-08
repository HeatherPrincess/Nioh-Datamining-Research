/* Nioh 2 (Steam 1.28.8.0) - Bonus Gifts: gives the console/store bonus smithing texts and gear that no PC player
 * can get, the way the game itself gives its bonus bundles.
 *
 * The game's gift code (RVA FEEAC0, state 8) gives bundle n from the table at RVA 163C4B0 only when bit n of a store
 * entitlement mask is set, which never happens on PC for these. That check is not faked: the mod gives the same
 * items itself, through the same game functions:
 *   text:  MakeItem(buf, id, 1)                       RVA C2A780,  then buf+0x10 |= 0x40
 *   gear:  preset = Lookup(slot 15 table, key)         RVA 8D2670,  MakeFromPreset(preset, buf) RVA 8D4CA0,
 *          then buf+0x10 |= 0x44
 *   add:   AddToInventory(player, out, buf, 0, 0, 0, 0) RVA A059F0
 *
 * Owned store bundles are skipped: the game gives those itself (bit n of the entitlement mask, global RVA 1F22228
 * +8; the test PC owns bundles 1 and 2, Demon Horde Armor and Weapons, and the empty 5-7: mask 0xE6).
 * Once per save: a text (with its gear) is given only if the player holds none of it anywhere (inventory or Item
 * Box) and the blacksmith does not know its recipe yet (handed-over texts are gone from every item list). A gift counts once it has stayed KEEP_ROUNDS checks (5 s apart):
 * while a save is still loading its data can be replaced, and a gift that vanishes that way is given again, at most
 * MAX_GIVES times per text and session.
 * Not usable instead (tried): Item::GetItemNum covers the inventory only; the "obtained" record at
 * player+0x1B5D10 (Item::IsAlreadyGetItem) is not kept across loads; the bundle "claimed" bits at player+0x7BB88
 * trigger the game's lost-DLC cleanup (RVA A166D0: removes items tagged +0x1A = bundle, then clears the bit).
 * Nothing is written to the game files. Log: bonus_gifts.log next to the DLL.
 */
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include "gift_data.h"

#define N_GIFTS ((int)(sizeof GIFTS / sizeof GIFTS[0]))
#define PLAYER_RVA 0x1E66418    /* global pointer to the player / save object */
#define MANAGER_RVA 0x1E19C68   /* table manager; +0x78 = slot 15 object, +0x428 = its blob */
#define RVA_MAKE_ITEM 0xC2A780
#define RVA_PRESET 0x8D2670
#define RVA_FROM_PRESET 0x8D4CA0
#define RVA_ADD 0xA059F0

typedef void *(__fastcall *MakeItem_t)(void *buf, unsigned id, unsigned count);
typedef void *(__fastcall *Preset_t)(void *blob, unsigned key);
typedef void *(__fastcall *FromPreset_t)(void *preset, void *buf);
typedef void(__fastcall *Add_t)(void *player, void *out, void *item, void *slot_out, unsigned char a,
                                unsigned char b, unsigned char c);

static char g_log[MAX_PATH];
static unsigned char *g_base;
/* per text this session: rounds it has stayed since given (KEEP_ROUNDS = done), and how often it was given */
#define KEEP_ROUNDS 3
#define MAX_GIVES 3
static int g_fails, g_kept[N_GIFTS], g_gives[N_GIFTS], g_skip_logged[N_GIFTS];
static const char *g_step;
static DWORD g_code;
static void *g_addr;

static void log_line(const char *fmt, ...)
{
    FILE *f = NULL;
    va_list ap;
    if (fopen_s(&f, g_log, "a") || !f)
        return;
    va_start(ap, fmt);
    vfprintf(f, fmt, ap);
    va_end(ap);
    fputc('\n', f);
    fclose(f);
}

static int safe_read(const void *p, void *out, size_t n)
{
    __try {
        memcpy(out, p, n);
        return 1;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return 0;
    }
}

static int filter(EXCEPTION_POINTERS *e)
{
    g_code = e->ExceptionRecord->ExceptionCode;
    g_addr = e->ExceptionRecord->ExceptionAddress;
    return EXCEPTION_EXECUTE_HANDLER;
}

static int right_version(void)
{
    IMAGE_DOS_HEADER *dos = (IMAGE_DOS_HEADER *)g_base;
    IMAGE_NT_HEADERS64 *nt = (IMAGE_NT_HEADERS64 *)(g_base + dos->e_lfanew);
    return nt->FileHeader.TimeDateStamp == GAME_STAMP;
}

/* A save is loaded once the player object holds items: 700 slots of 0x90 bytes at +0xED3B0 and 400 of 0x88 at
 * +0x105D70, u16 item id at +0. At the title screen they are empty. */
static int player_ready(unsigned char *p)
{
    unsigned short id;
    for (int i = 0; i < 700; i++)
        if (safe_read(p + 0xED3B0 + (size_t)0x90 * i, &id, 2) && id && id != 0xFFFF)
            return 1;
    for (int i = 0; i < 400; i++)
        if (safe_read(p + 0x105D70 + (size_t)0x88 * i, &id, 2) && id && id != 0xFFFF)
            return 1;
    return 0;
}

/* Every item list in the player object (u16 item id at +0): inventory (equipment 700 x 0x90, items 400 x 0x88,
 * 300 x 0x88) and the Item Box (4000 x 0x88, 400 x 0x88), as scanned by the game's own DLC check (RVA A0F590). */
static const struct { unsigned off, n, size; } LISTS[] = {
    {0xED3B0, 700, 0x90}, {0x105D70, 400, 0x88}, {0x119C30, 300, 0x88}, {0x123B90, 4000, 0x88}, {0x1A8890, 400, 0x88},
};

/* 1 the player holds the item somewhere, 0 not, -1 unreadable */
static int holds(unsigned char *player, unsigned id)
{
    for (int l = 0; l < (int)(sizeof LISTS / sizeof LISTS[0]); l++)
        for (unsigned i = 0; i < LISTS[l].n; i++) {
            unsigned short v;
            if (!safe_read(player + LISTS[l].off + (size_t)LISTS[l].size * i, &v, 2))
                return -1;
            if (v == id)
                return 1;
        }
    return 0;
}

/* The blacksmith's known recipes, saved with the character: count at player+0x1E078C, entries of 4 bytes from
 * +0x1E0790 (u16 recipe key = slot 26 record +0x00, u8 bundle tag, u8). A handed-over smithing text adds its
 * recipes here (found by comparing the save before and after a hand-over). The game's DLC check (RVA A0F590)
 * reads the same list. 1 known, 0 not, -1 unreadable. */
static int learned(unsigned char *player, unsigned recipe)
{
    int n;
    if (!safe_read(player + 0x1E078C, &n, 4) || n < 0 || n > 2000)
        return -1;
    for (int i = 0; i < n; i++) {
        unsigned short k;
        if (!safe_read(player + 0x1E0790 + (size_t)4 * i, &k, 2))
            return -1;
        if (k == recipe)
            return 1;
    }
    return 0;
}

/* Repair for saves touched by an earlier build, which used the bundle "claimed" bits (player+0x7BB88) of bundles 1-5
 * as its own markers. A claimed bit without store ownership (entitlement mask: global RVA 1F22228, +8) makes the
 * game's lost-DLC cleanup (RVA A166D0) remove that bundle's items, including these gifts. The cleanup clears such
 * bits itself; this does the same, before it can run again. Bits of owned bundles are left alone. */
/* store bundles the player owns (bit n = bundle n), or 0 if unreadable */
static int owned_mask(unsigned long long *owned)
{
    unsigned char *ent;
    return safe_read(g_base + 0x1F22228, &ent, 8) && ent && safe_read(ent + 8, owned, 8);
}

static void repair_claimed_bits(unsigned char *player)
{
    unsigned long long owned, claimed, stray;
    if (!owned_mask(&owned) || !safe_read(player + 0x7BB88, &claimed, 8))
        return;
    stray = claimed & ~owned & 0x3Eull;
    if (!stray)
        return;
    __try {
        *(unsigned long long *)(player + 0x7BB88) &= ~stray;
        log_line("cleared stray bundle claimed bits %#llx (set by an earlier build)", stray);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
    }
}

/* 1 given, -1 exception (g_step says where) */
static int give(unsigned char *player, const Gift *g, int *pieces)
{
    static __declspec(align(16)) unsigned char item[0x400], out[0x400];
    unsigned char *mgr, *obj, *blob;
    *pieces = 0;
    __try {
        g_step = "slot 15 table";
        mgr = *(unsigned char **)(g_base + MANAGER_RVA);
        obj = *(unsigned char **)(mgr + 0x78);
        blob = *(unsigned char **)(obj + 0x428);
        for (int k = 0; k < g->n; k++) {
            g_step = "gear";
            void *preset = ((Preset_t)(g_base + RVA_PRESET))(blob, g->key[k]);
            if (!preset) {
                log_line("gear key %#x not found, skipped", g->key[k]);
                continue;
            }
            memset(item, 0, sizeof item);
            memset(out, 0, sizeof out);
            ((FromPreset_t)(g_base + RVA_FROM_PRESET))(preset, item);
            *(unsigned *)(item + 0x10) |= 0x44;
            g_step = "add gear";
            ((Add_t)(g_base + RVA_ADD))(player, out, item, NULL, 0, 0, 0);
            ++*pieces;
        }
        g_step = "text";
        memset(item, 0, sizeof item);
        memset(out, 0, sizeof out);
        ((MakeItem_t)(g_base + RVA_MAKE_ITEM))(item, g->text, 1);
        *(unsigned *)(item + 0x10) |= 0x40;
        g_step = "add text";
        ((Add_t)(g_base + RVA_ADD))(player, out, item, NULL, 0, 0, 0);
        return 1;
    } __except (filter(GetExceptionInformation())) {
        return -1;
    }
}

static DWORD WINAPI worker(LPVOID unused)
{
    int waiting = -1;
    (void)unused;
    for (;;) {
        unsigned char *player = NULL;
        int ready = safe_read(g_base + PLAYER_RVA, &player, 8) && player && player_ready(player);
        if (ready != waiting) {
            log_line(ready ? "save loaded, checking gifts" : "waiting for a save to be loaded");
            waiting = ready;
        }
        if (ready) {
            unsigned long long owned;
            repair_claimed_bits(player);
            if (!owned_mask(&owned))
                owned = ~0ull;   /* unreadable: give nothing from store bundles */
            for (int i = 0; i < N_GIFTS; i++) {
                const Gift *g = &GIFTS[i];
                if (g_kept[i] >= KEEP_ROUNDS)
                    continue;
                if (g->bundle < 64 && (owned >> g->bundle & 1)) {
                    if (!g_skip_logged[i]++)
                        log_line("text %#x: bundle %u is owned, the game gives it", g->text, g->bundle);
                    continue;
                }
                int l = learned(player, g->recipe);
                if (l != 0) {
                    if (l > 0 && g_kept[i] == 0)
                        g_kept[i] = KEEP_ROUNDS;   /* the blacksmith already knows it */
                    continue;   /* known (or unreadable: leave it alone) */
                }
                int h = holds(player, g->text), pieces;
                if (h < 0)
                    continue;   /* unreadable: leave it alone */
                if (h > 0) {
                    if (g_kept[i] > 0 && ++g_kept[i] == KEEP_ROUNDS)
                        log_line("text %#x kept", g->text);
                    else if (g_kept[i] == 0)
                        g_kept[i] = KEEP_ROUNDS;   /* held before the mod gave anything */
                    continue;
                }
                if (g_gives[i] >= MAX_GIVES) {
                    if (g_gives[i]++ == MAX_GIVES)
                        log_line("text %#x vanished %d times, not given again this session", g->text, MAX_GIVES);
                    continue;
                }
                if (give(player, g, &pieces) < 0) {
                    log_line("text %#x failed at step '%s' after %d pieces (exception %08lX at nioh2.exe+%llX)",
                             g->text, g_step, pieces, g_code,
                             (unsigned long long)((unsigned char *)g_addr - g_base));
                    if (++g_fails >= 5) {
                        log_line("turned off after 5 failures");
                        return 0;
                    }
                    break;   /* try again on the next round */
                }
                g_gives[i]++;
                g_kept[i] = 1;
                log_line("gave smithing text %#x and %d of %d pieces of gear (try %d)", g->text, pieces, g->n,
                         g_gives[i]);
            }
        }
        Sleep(5000);
    }
}

BOOL WINAPI DllMain(HINSTANCE dll, DWORD reason, LPVOID unused)
{
    (void)unused;
    if (reason == DLL_PROCESS_ATTACH) {
        char *slash;
        DisableThreadLibraryCalls(dll);
        GetModuleFileNameA(dll, g_log, MAX_PATH);
        slash = strrchr(g_log, '\\');
        strcpy_s(slash ? slash + 1 : g_log, MAX_PATH - (slash ? (slash + 1 - g_log) : 0), "bonus_gifts.log");
        g_base = (unsigned char *)GetModuleHandleW(NULL);
        if (!right_version()) {
            log_line("Nioh 2 Bonus Gifts: this is not nioh2.exe 1.28.8.0, doing nothing");
            return TRUE;
        }
        log_line("Nioh 2 Bonus Gifts loaded: %d smithing texts", N_GIFTS);
        CreateThread(NULL, 0, worker, NULL, 0, NULL);
    }
    return TRUE;
}
