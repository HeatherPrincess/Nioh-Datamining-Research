/* Nioh 1 (PC) - restore the three pre-order kabuto as their own items (v2: data and 3D models).
 *
 * On PC the Visitor's Dragon (0x3B14), The Good Fox (0x8B75) and Lucky Tanuki (0x4D4C) Kabuto exist as blanked
 * "Unnamed Item" records. This DLL writes their PS4 values back into the loaded item table (table manager at
 * nioh.exe+0x1871720, slot 4, records of 0x130 bytes): name, description, stats, effects, icon and model value.
 *
 * Models: item +0x98 -> resource 0xB24..0xB29 (two per kabuto, normal / _light texture). PC still has those six
 * resource factories but with their file keys blanked (0xFFFF), and the nine keys are missing from the key table.
 * The DLL (1) puts the PS4 keys back into the factories, (2) hooks the key lookup (RVA 0xFA3220) to answer for
 * those keys with file names under this DLL's folder (files\...), and (3) leaves the loading to the engine: names
 * that are not in any archive are loaded as loose files from the game folder (RVA 0xFAF190).
 * The files are the PS4 models / textures converted with tools/ps4_to_pc.py.
 * Nothing is written to the game files or the save.
 *
 * Load it with any DLL loader (e.g. the dinput8 "Nioh Native Mod Loader": put this DLL in <game>/mods/).
 * Writes a log next to the DLL: kabuto_restore.log
 */
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include "kabuto_data.h"

#define MANAGER_RVA 0x1871720
#define ITEM_SLOT 4
#define BLOB_OFF 0x428
#define REC 0x130
#define LOOKUP_RVA 0xFA3220

static char g_log[MAX_PATH];

/* the restored model values (item +0x98), in ITEMS order */
static const unsigned MODEL[3] = {0xCE13E, 0x833B2, 0xB4821};

/* factory call sites (call RVA 0xE84450) of resources 0xB24..0xB29 and the PS4 keys they get */
static const struct { unsigned call; unsigned key1, key2; } FACTORY[6] = {
    {0xF5FCCD, 0x5C807, 0x2CFF2}, {0xF607AD, 0x5C807, 0x95F22},   /* Visitor's Dragon: IE_X_5002_CAP */
    {0xF6128D, 0x369B7, 0x5E157}, {0xF61D6D, 0x369B7, 0xD3BB9},   /* The Good Fox:     IE_X_5003_CAP */
    {0xF6284D, 0x9DF85, 0x49E59}, {0xF6332D, 0x9DF85, 0x77C03},   /* Lucky Tanuki:     IE_X_5004_CAP */
};

/* the nine keys and their files (in files\ next to this DLL) */
static const struct { unsigned key; const char *file; } FILES[9] = {
    {0x5C807, "IE_X_5002_CAP.g1m"}, {0x2CFF2, "IE_X_5002_CAP.g1t"}, {0x95F22, "IE_X_5002_CAP_light.g1t"},
    {0x369B7, "IE_X_5003_CAP.g1m"}, {0x5E157, "IE_X_5003_CAP.g1t"}, {0xD3BB9, "IE_X_5003_CAP_light.g1t"},
    {0x9DF85, "IE_X_5004_CAP.g1m"}, {0x49E59, "IE_X_5004_CAP.g1t"}, {0x77C03, "IE_X_5004_CAP_light.g1t"},
};

/* stand-in key-table entries: (pointer to a 0x50-byte name slot, key), like the game's own (RVA 0x17BF3C0) */
static char g_names[10][0x50];
static struct { char *name; unsigned long long key; } g_entry[9];
typedef void *(*Lookup_t)(unsigned);
static Lookup_t g_lookup_orig;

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

/* read a pointer without crashing on a bad address */
static int safe_read(const void *p, void *out, size_t n)
{
    __try {
        memcpy(out, p, n);
        return 1;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return 0;
    }
}

static unsigned char *item_table(unsigned *count)
{
    unsigned char *base = (unsigned char *)GetModuleHandleW(NULL);
    unsigned char *mgr, *obj, *blob;
    if (!safe_read(base + MANAGER_RVA, &mgr, 8) || !mgr) return NULL;
    if (!safe_read(mgr + 8 * ITEM_SLOT, &obj, 8) || !obj) return NULL;
    if (!safe_read(obj + BLOB_OFF, &blob, 8) || !blob) return NULL;
    if (!safe_read(blob + 4, count, 4) || *count < 100 || *count > 100000) return NULL;
    return blob;
}

static int g_models;   /* 1 once the factories and the key lookup are patched */

static void *alloc_near(ULONG_PTR addr, size_t size)
{
    ULONG_PTR p = (addr - 0x10000) & ~(ULONG_PTR)0xFFFF;
    for (int i = 0; i < 0x7000; i++, p -= 0x10000) {   /* up to ~1.75 GB below */
        void *m = VirtualAlloc((void *)p, size, MEM_RESERVE | MEM_COMMIT, PAGE_EXECUTE_READWRITE);
        if (m)
            return m;
    }
    return NULL;
}

static void *lookup_hook(unsigned key)
{
    for (int i = 0; i < 9; i++)
        if (g_entry[i].key == key)
            return &g_entry[i];
    return g_lookup_orig(key);
}

static int write_code(void *at, const void *src, size_t n)
{
    DWORD old;
    if (!VirtualProtect(at, n, PAGE_EXECUTE_READWRITE, &old))
        return 0;
    memcpy(at, src, n);
    VirtualProtect(at, n, old, &old);
    FlushInstructionCache(GetCurrentProcess(), at, n);
    return 1;
}

/* names relative to the game folder, e.g. mods\KabutoRestore\files\IE_X_5004_CAP.g1m */
static void make_names(HINSTANCE dll)
{
    char dllp[MAX_PATH], exep[MAX_PATH], rel[MAX_PATH] = "mods\\KabutoRestore\\";
    GetModuleFileNameA(dll, dllp, MAX_PATH);
    GetModuleFileNameA(NULL, exep, MAX_PATH);
    char *ds = strrchr(dllp, '\\'), *es = strrchr(exep, '\\');
    if (ds && es) {
        ds[1] = 0;
        es[1] = 0;
        if (!_strnicmp(dllp, exep, strlen(exep)))
            strcpy_s(rel, MAX_PATH, dllp + strlen(exep));
    }
    for (int i = 0; i < 9; i++) {
        sprintf_s(g_names[i], 0x50, "%sfiles\\%s", rel, FILES[i].file);
        g_entry[i].name = g_names[i];
        g_entry[i].key = FILES[i].key;
    }
}

/* factories: the key immediates are 'mov dword ptr [rsp+20h], imm' at call-8 and '[rsp+28h]' at call-13h */
static int patch_factories(void)
{
    unsigned char *base = (unsigned char *)GetModuleHandleW(NULL);
    static const unsigned char K1[8] = {0xC7, 0x44, 0x24, 0x20, 0xFF, 0xFF, 0x00, 0x00};
    static const unsigned char K2[8] = {0xC7, 0x44, 0x24, 0x28, 0xFF, 0xFF, 0x00, 0x00};
    int ok = 0;
    for (int i = 0; i < 6; i++) {
        unsigned char *c = base + FACTORY[i].call;
        if (c[0] != 0xE8 || memcmp(c - 8, K1, 8) || memcmp(c - 0x13, K2, 8)) {
            log_line("factory %d at %p: unexpected bytes, not patched", i, c);
            continue;
        }
        ok += write_code(c - 4, &FACTORY[i].key1, 4) && write_code(c - 0x0F, &FACTORY[i].key2, 4);
    }
    return ok;
}

/* key lookup: 5-byte jmp to a stub that jumps to lookup_hook; the original runs through a trampoline */
static int hook_lookup(void)
{
    static const unsigned char EXPECT[5] = {0x48, 0x89, 0x5C, 0x24, 0x08};   /* mov [rsp+8],rbx */
    unsigned char *fn = (unsigned char *)GetModuleHandleW(NULL) + LOOKUP_RVA;
    unsigned char *s;
    ULONG_PTR hook = (ULONG_PTR)lookup_hook, back = (ULONG_PTR)fn + 5;
    if (memcmp(fn, EXPECT, 5)) {
        log_line("key lookup bytes differ (another hook, or another game version), models not restored");
        return 0;
    }
    s = (unsigned char *)alloc_near((ULONG_PTR)fn, 0x1000);
    if (!s)
        return 0;
    /* s+0: jmp [rip+0] -> lookup_hook ; s+0x20: trampoline = original first instruction, jmp back */
    s[0] = 0xFF; s[1] = 0x25; memset(s + 2, 0, 4); memcpy(s + 6, &hook, 8);
    memcpy(s + 0x20, EXPECT, 5);
    s[0x25] = 0xFF; s[0x26] = 0x25; memset(s + 0x27, 0, 4); memcpy(s + 0x2B, &back, 8);
    FlushInstructionCache(GetCurrentProcess(), s, 0x40);
    g_lookup_orig = (Lookup_t)(s + 0x20);
    unsigned char j[5];
    LONG rel = (LONG)((LONG_PTR)s - ((LONG_PTR)fn + 5));
    j[0] = 0xE9;
    memcpy(j + 1, &rel, 4);
    return write_code(fn, j, 5);
}

/* +0x10 is a u32 offset from the record to its icon name in the table's string pool. Each of the three records
 * has its own copy of the placeholder name (IE_L_0000_A_icon, 16 chars, used by no other item), so the PS4 name
 * (IE_X_500x_icon, 14 chars) is written over it in place. */
static int apply(void)
{
    unsigned count = 0, done = 0;
    unsigned char *blob = item_table(&count);
    if (!blob)
        return -1;
    for (unsigned r = 0; r < count; r++) {
        unsigned char *rec = blob + 8 + (size_t)REC * r;
        unsigned id, name, icon_off;
        char *icon;
        size_t old_len, new_len;
        if (!safe_read(rec, &id, 4))
            return -1;
        for (int k = 0; k < (int)(sizeof ITEMS / sizeof ITEMS[0]); k++) {
            const Restore *it = &ITEMS[k];
            if (id != it->id)
                continue;
            memcpy(&name, rec + 0x8, 4);
            memcpy(&icon_off, rec + 0x10, 4);
            icon = (char *)rec + icon_off;
            old_len = strnlen(icon, 64);
            new_len = strlen(it->icon);
            unsigned model;
            memcpy(&model, rec + 0x98, 4);
            if (name == it->val[1] && strcmp(icon, it->icon) == 0 && model == MODEL[k]) {
                done++;   /* already restored */
                continue;
            }
            DWORD old, old2;
            VirtualProtect(rec, REC, PAGE_READWRITE, &old);
            for (int f = 0; f < N_FIELDS; f++)
                memcpy(rec + FIELD_OFF[f], &it->val[f], 4);
            if (g_models)
                memcpy(rec + 0x98, &MODEL[k], 4);
            VirtualProtect(rec, REC, old, &old);
            if (new_len <= old_len) {
                VirtualProtect(icon, 64, PAGE_READWRITE, &old2);
                memcpy(icon, it->icon, new_len);
                memset(icon + new_len, 0, old_len - new_len);
                VirtualProtect(icon, 64, old2, &old2);
            } else {
                log_line("%s: icon name slot too short (%u chars), icon left as is", it->name, (unsigned)old_len);
            }
            log_line("restored %s (item %#x, record %p)", it->name, it->id, rec);
            done++;
        }
    }
    return (int)done;
}

static DWORD WINAPI worker(LPVOID unused)
{
    int last = -2;
    (void)unused;
    for (;;) {   /* the table can be reloaded; check every few seconds and re-apply when needed */
        int n = apply();
        if (n != last) {
            log_line(n < 0 ? "item table not loaded yet" : "%d of 3 kabuto restored", n);
            last = n;
        }
        Sleep(n == 3 ? 5000 : 1000);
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
        strcpy_s(slash ? slash + 1 : g_log, MAX_PATH - (slash ? (slash + 1 - g_log) : 0), "kabuto_restore.log");
        log_line("Nioh 1 kabuto restore v2 loaded");
        make_names(dll);
        {
            int h = hook_lookup(), f = h ? patch_factories() : 0;   /* never give out keys nobody answers for */
            g_models = f == 6 && h;
            log_line("factories patched: %d of 6, key lookup hooked: %s, models %s (files: %s)", f, h ? "yes" : "no",
                     g_models ? "on" : "OFF", g_names[0]);
        }
        CreateThread(NULL, 0, worker, NULL, 0, NULL);
    }
    return TRUE;
}
