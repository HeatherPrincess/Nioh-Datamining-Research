/* Nioh 1 (PC) research tool: log every file key the game looks up.
 *
 * The game resolves files by a u32 key through the function at RVA 0xFA3220 (ecx = key, returns the key-table
 * entry at RVA 0x17BF3C0). Debugger breakpoints there kill the game (the loading thread is hidden from debuggers),
 * so this DLL hooks the function instead: a 5-byte jump to a stub that records (key, caller) in a buffer and then
 * runs the original code. A worker thread writes the buffer to keylog.log next to the DLL once a second.
 * Log line: <local time HH:MM:SS.mmm> <key> <caller RVA>
 *
 * Load it with the dinput8 loader: <game>/mods/KeyLog/keylog.dll
 */
#include <windows.h>
#include <stdio.h>
#include <string.h>

#define LOOKUP_RVA 0xFA3220
#define CAP (1 << 20)

static const unsigned char EXPECT[8] = {0x48, 0x89, 0x5C, 0x24, 0x08, 0x48, 0x89, 0x7C};   /* mov [rsp+8],rbx; mov [rsp+10],rdi */

typedef struct { volatile LONG ready; DWORD key; DWORD caller; DWORD ms; } Entry;
static Entry *g_buf;
static volatile LONG g_n;
static ULONG_PTR g_base;
static DWORD g_t0;
static DWORD g_wall0;   /* local time of day in ms when g_t0 was taken */
static char g_log[MAX_PATH];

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

/* called from the stub: must stay small and never block */
static void record(DWORD key, ULONG_PTR ret)
{
    LONG i = InterlockedIncrement(&g_n) - 1;
    if (i >= CAP)
        return;
    g_buf[i].key = key;
    g_buf[i].caller = (DWORD)(ret - g_base);
    g_buf[i].ms = GetTickCount() - g_t0;
    InterlockedExchange(&g_buf[i].ready, 1);
}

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

static int install(void)
{
    unsigned char *fn = (unsigned char *)(g_base + LOOKUP_RVA);
    unsigned char *s;
    int n = 0;
    ULONG_PTR rec = (ULONG_PTR)record, back = (ULONG_PTR)fn + 5;
    DWORD old;
    LONG64 patch;
    if (memcmp(fn, EXPECT, sizeof EXPECT)) {
        log_line("lookup function bytes differ (other game version?), not hooking");
        return 0;
    }
    s = (unsigned char *)alloc_near((ULONG_PTR)fn, 0x1000);
    if (!s) {
        log_line("no memory for the stub near the exe");
        return 0;
    }
    static const unsigned char push[] = {0x50, 0x51, 0x52, 0x41, 0x50, 0x41, 0x51, 0x41, 0x52, 0x41, 0x53};
    static const unsigned char pop[] = {0x41, 0x5B, 0x41, 0x5A, 0x41, 0x59, 0x41, 0x58, 0x5A, 0x59, 0x58};
    memcpy(s + n, push, sizeof push); n += sizeof push;                 /* save rax rcx rdx r8-r11 */
    s[n++] = 0x48; s[n++] = 0x83; s[n++] = 0xEC; s[n++] = 0x20;         /* sub rsp,20h (rsp now 16-aligned) */
    s[n++] = 0x48; s[n++] = 0x8B; s[n++] = 0x54; s[n++] = 0x24; s[n++] = 0x58;   /* mov rdx,[rsp+58h] = return addr */
    s[n++] = 0x48; s[n++] = 0xB8; memcpy(s + n, &rec, 8); n += 8;       /* mov rax, record */
    s[n++] = 0xFF; s[n++] = 0xD0;                                       /* call rax (ecx = key) */
    s[n++] = 0x48; s[n++] = 0x83; s[n++] = 0xC4; s[n++] = 0x20;         /* add rsp,20h */
    memcpy(s + n, pop, sizeof pop); n += sizeof pop;
    memcpy(s + n, EXPECT, 5); n += 5;                                   /* the replaced instruction */
    s[n++] = 0xFF; s[n++] = 0x25; s[n++] = 0; s[n++] = 0; s[n++] = 0; s[n++] = 0;   /* jmp [rip+0] */
    memcpy(s + n, &back, 8); n += 8;
    FlushInstructionCache(GetCurrentProcess(), s, n);

    /* one atomic 8-byte write: jmp rel32 + the 3 original bytes after it */
    unsigned char b[8];
    LONG rel = (LONG)((LONG_PTR)s - ((LONG_PTR)fn + 5));
    b[0] = 0xE9; memcpy(b + 1, &rel, 4); memcpy(b + 5, EXPECT + 5, 3);
    memcpy(&patch, b, 8);
    VirtualProtect(fn, 8, PAGE_EXECUTE_READWRITE, &old);
    InterlockedExchange64((volatile LONG64 *)fn, patch);
    VirtualProtect(fn, 8, old, &old);
    FlushInstructionCache(GetCurrentProcess(), fn, 8);
    log_line("hooked lookup at %p, stub %p", fn, s);
    return 1;
}

static DWORD WINAPI worker(LPVOID unused)
{
    LONG done = 0;
    (void)unused;
    if (!install())
        return 0;
    for (;;) {
        Sleep(1000);
        LONG n = g_n < CAP ? g_n : CAP;
        if (done >= n)
            continue;
        FILE *f = NULL;
        if (fopen_s(&f, g_log, "a") || !f)
            continue;
        while (done < n && g_buf[done].ready) {
            fprintf(f, "%u %08X %X\n", g_buf[done].ms, g_buf[done].key, g_buf[done].caller);
            done++;
        }
        fclose(f);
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
        strcpy_s(slash ? slash + 1 : g_log, MAX_PATH - (slash ? (slash + 1 - g_log) : 0), "keylog.log");
        g_base = (ULONG_PTR)GetModuleHandleW(NULL);
        SYSTEMTIME st;
        GetLocalTime(&st);
        g_t0 = GetTickCount();
        g_wall0 = ((st.wHour * 60u + st.wMinute) * 60u + st.wSecond) * 1000u + st.wMilliseconds;
        g_buf = (Entry *)VirtualAlloc(NULL, sizeof(Entry) * CAP, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
        log_line("keylog loaded, exe base %p", (void *)g_base);
        if (g_buf)
            CreateThread(NULL, 0, worker, NULL, 0, NULL);
    }
    return TRUE;
}
