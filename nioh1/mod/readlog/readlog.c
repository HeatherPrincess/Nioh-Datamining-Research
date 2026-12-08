/* Nioh 1 (PC) research tool: log every read from the archive_NN.lnk files, with the call stack.
 *
 * Hooks ReadFile through nioh.exe's import table (no game code is changed). For reads on an archive handle it
 * records the archive number, file offset, byte count and up to 12 return addresses (as nioh.exe RVAs, 0 when
 * outside the exe). A worker thread writes them to readlog.log next to the DLL once a second:
 *   <ms since start> a<archive> off=<hex> n=<hex> | <rva> <rva> ...
 * Load it with the dinput8 loader: <game>/mods/ReadLog/readlog.dll
 */
#include <windows.h>
#include <stdio.h>
#include <string.h>

#define CAP (1 << 18)
#define FRAMES 12

typedef BOOL(WINAPI *ReadFile_t)(HANDLE, LPVOID, DWORD, LPDWORD, LPOVERLAPPED);
typedef struct { volatile LONG ready; DWORD ms; int arc; ULONGLONG off; DWORD n; DWORD stack[FRAMES]; } Entry;

static ReadFile_t g_real;
static Entry *g_buf;
static volatile LONG g_n;
static ULONG_PTR g_base, g_end;
static DWORD g_t0;
static char g_log[MAX_PATH];

/* handle -> archive number (-1 = not an archive), small open-addressed cache */
#define HCACHE 256
static struct { volatile HANDLE h; volatile LONG arc; } g_hc[HCACHE];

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

static int archive_of(HANDLE h)
{
    unsigned slot = (unsigned)(((ULONG_PTR)h >> 2) % HCACHE);
    for (unsigned i = 0; i < HCACHE; i++, slot = (slot + 1) % HCACHE) {
        if (g_hc[slot].h == h)
            return g_hc[slot].arc;
        if (g_hc[slot].h == NULL)
            break;
    }
    wchar_t path[MAX_PATH];
    int arc = -1;
    DWORD len = GetFinalPathNameByHandleW(h, path, MAX_PATH, 0);
    if (len && len < MAX_PATH) {
        wchar_t *p = wcsstr(path, L"archive_");
        if (p && wcsstr(p, L".lnk") && p[8] >= L'0' && p[8] <= L'9' && p[9] >= L'0' && p[9] <= L'9')
            arc = (p[8] - L'0') * 10 + (p[9] - L'0');
    }
    slot = (unsigned)(((ULONG_PTR)h >> 2) % HCACHE);
    for (unsigned i = 0; i < HCACHE; i++, slot = (slot + 1) % HCACHE) {
        if (InterlockedCompareExchangePointer((PVOID volatile *)&g_hc[slot].h, h, NULL) == NULL ||
            g_hc[slot].h == h) {
            g_hc[slot].arc = arc;
            break;
        }
    }
    return arc;
}

static BOOL WINAPI hook_ReadFile(HANDLE h, LPVOID buf, DWORD n, LPDWORD got, LPOVERLAPPED ov)
{
    int arc = archive_of(h);
    if (arc >= 0) {
        ULONGLONG off = (ULONGLONG)-1;
        if (ov) {
            off = ov->Offset | ((ULONGLONG)ov->OffsetHigh << 32);
        } else {
            LARGE_INTEGER z, p;
            z.QuadPart = 0;
            if (SetFilePointerEx(h, z, &p, FILE_CURRENT))
                off = (ULONGLONG)p.QuadPart;
        }
        LONG i = InterlockedIncrement(&g_n) - 1;
        if (i < CAP) {
            void *fr[FRAMES] = {0};
            USHORT c = RtlCaptureStackBackTrace(1, FRAMES, fr, NULL);
            Entry *e = &g_buf[i];
            e->ms = GetTickCount() - g_t0;
            e->arc = arc;
            e->off = off;
            e->n = n;
            for (int k = 0; k < FRAMES; k++) {
                ULONG_PTR a = k < c ? (ULONG_PTR)fr[k] : 0;
                e->stack[k] = (a >= g_base && a < g_end) ? (DWORD)(a - g_base) : 0;
            }
            InterlockedExchange(&e->ready, 1);
        }
    }
    return g_real(h, buf, n, got, ov);
}

/* path-taking file calls: logged directly (they are rare), skipping the archive and movie files */
static CRITICAL_SECTION g_cs;
typedef HANDLE(WINAPI *CreateFileW_t)(LPCWSTR, DWORD, DWORD, LPSECURITY_ATTRIBUTES, DWORD, DWORD, HANDLE);
typedef DWORD(WINAPI *GetFileAttributesW_t)(LPCWSTR);
typedef HANDLE(WINAPI *FindFirstFileW_t)(LPCWSTR, LPWIN32_FIND_DATAW);
typedef HANDLE(WINAPI *FindFirstFileExW_t)(LPCWSTR, FINDEX_INFO_LEVELS, LPVOID, FINDEX_SEARCH_OPS, LPVOID, DWORD);
static CreateFileW_t g_CreateFileW;
static GetFileAttributesW_t g_GetFileAttributesW;
static FindFirstFileW_t g_FindFirstFileW;
static FindFirstFileExW_t g_FindFirstFileExW;

static void log_path(const char *what, LPCWSTR path, ULONG_PTR result)
{
    void *fr[FRAMES] = {0};
    USHORT c = RtlCaptureStackBackTrace(2, FRAMES, fr, NULL);
    FILE *f = NULL;
    if (path && wcsstr(path, L".lnk"))
        return;
    EnterCriticalSection(&g_cs);
    if (!fopen_s(&f, g_log, "a") && f) {
        fprintf(f, "%u %s \"%ls\" -> %llX |", GetTickCount() - g_t0, what, path ? path : L"(null)",
                (unsigned long long)result);
        for (int k = 0; k < c; k++) {
            ULONG_PTR a = (ULONG_PTR)fr[k];
            if (a >= g_base && a < g_end)
                fprintf(f, " %X", (DWORD)(a - g_base));
        }
        fputc('\n', f);
        fclose(f);
    }
    LeaveCriticalSection(&g_cs);
}

static HANDLE WINAPI hook_CreateFileW(LPCWSTR p, DWORD a, DWORD s, LPSECURITY_ATTRIBUTES sa, DWORD c, DWORD fl, HANDLE t)
{
    HANDLE h = g_CreateFileW(p, a, s, sa, c, fl, t);
    log_path("CreateFileW", p, (ULONG_PTR)h);
    return h;
}

static DWORD WINAPI hook_GetFileAttributesW(LPCWSTR p)
{
    DWORD r = g_GetFileAttributesW(p);
    log_path("GetFileAttributesW", p, r);
    return r;
}

static HANDLE WINAPI hook_FindFirstFileW(LPCWSTR p, LPWIN32_FIND_DATAW d)
{
    HANDLE h = g_FindFirstFileW(p, d);
    log_path("FindFirstFileW", p, (ULONG_PTR)h);
    return h;
}

static HANDLE WINAPI hook_FindFirstFileExW(LPCWSTR p, FINDEX_INFO_LEVELS l, LPVOID d, FINDEX_SEARCH_OPS o, LPVOID f, DWORD fl)
{
    HANDLE h = g_FindFirstFileExW(p, l, d, o, f, fl);
    log_path("FindFirstFileExW", p, (ULONG_PTR)h);
    return h;
}

/* point every import slot of nioh.exe that holds `name` at `hook`; returns the count, keeps the original */
static int patch_one(const char *name, void *hook, void **orig)
{
    unsigned char *base = (unsigned char *)g_base;
    IMAGE_NT_HEADERS64 *nt = (IMAGE_NT_HEADERS64 *)(base + ((IMAGE_DOS_HEADER *)base)->e_lfanew);
    IMAGE_DATA_DIRECTORY dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    void *targets[2] = {
        (void *)GetProcAddress(GetModuleHandleW(L"kernel32.dll"), name),
        (void *)GetProcAddress(GetModuleHandleW(L"KernelBase.dll"), name),
    };
    int patched = 0;
    for (IMAGE_IMPORT_DESCRIPTOR *d = (IMAGE_IMPORT_DESCRIPTOR *)(base + dir.VirtualAddress); d->Name; d++) {
        for (ULONG_PTR *slot = (ULONG_PTR *)(base + d->FirstThunk); *slot; slot++) {
            if (!*slot || ((void *)*slot != targets[0] && (void *)*slot != targets[1]))
                continue;
            DWORD old;
            if (!*orig)
                *orig = (void *)*slot;
            VirtualProtect(slot, 8, PAGE_READWRITE, &old);
            InterlockedExchangePointer((PVOID volatile *)slot, hook);
            VirtualProtect(slot, 8, old, &old);
            patched++;
        }
    }
    return patched;
}

/* point every import slot of nioh.exe that holds ReadFile at the hook */
static int patch_iat(void)
{
    unsigned char *base = (unsigned char *)g_base;
    IMAGE_NT_HEADERS64 *nt = (IMAGE_NT_HEADERS64 *)(base + ((IMAGE_DOS_HEADER *)base)->e_lfanew);
    IMAGE_DATA_DIRECTORY dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    void *targets[2] = {
        (void *)GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "ReadFile"),
        (void *)GetProcAddress(GetModuleHandleW(L"KernelBase.dll"), "ReadFile"),
    };
    int patched = 0;
    g_end = g_base + nt->OptionalHeader.SizeOfImage;
    for (IMAGE_IMPORT_DESCRIPTOR *d = (IMAGE_IMPORT_DESCRIPTOR *)(base + dir.VirtualAddress); d->Name; d++) {
        for (ULONG_PTR *slot = (ULONG_PTR *)(base + d->FirstThunk); *slot; slot++) {
            if ((void *)*slot != targets[0] && (void *)*slot != targets[1])
                continue;
            DWORD old;
            if (!g_real)
                g_real = (ReadFile_t)*slot;
            VirtualProtect(slot, 8, PAGE_READWRITE, &old);
            InterlockedExchangePointer((PVOID volatile *)slot, (PVOID)hook_ReadFile);
            VirtualProtect(slot, 8, old, &old);
            patched++;
        }
    }
    return patched;
}

static DWORD WINAPI worker(LPVOID unused)
{
    LONG done = 0;
    (void)unused;
    int p = patch_iat();
    log_line("ReadFile import slots patched: %d", p);
    log_line("CreateFileW %d, GetFileAttributesW %d, FindFirstFileW %d, FindFirstFileExW %d",
             patch_one("CreateFileW", (void *)hook_CreateFileW, (void **)&g_CreateFileW),
             patch_one("GetFileAttributesW", (void *)hook_GetFileAttributesW, (void **)&g_GetFileAttributesW),
             patch_one("FindFirstFileW", (void *)hook_FindFirstFileW, (void **)&g_FindFirstFileW),
             patch_one("FindFirstFileExW", (void *)hook_FindFirstFileExW, (void **)&g_FindFirstFileExW));
    if (!p)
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
            Entry *e = &g_buf[done];
            fprintf(f, "%u a%02d off=%llX n=%X |", e->ms, e->arc, e->off, e->n);
            for (int k = 0; k < FRAMES && e->stack[k]; k++)
                fprintf(f, " %X", e->stack[k]);
            fputc('\n', f);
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
        strcpy_s(slash ? slash + 1 : g_log, MAX_PATH - (slash ? (slash + 1 - g_log) : 0), "readlog.log");
        g_base = (ULONG_PTR)GetModuleHandleW(NULL);
        g_t0 = GetTickCount();
        InitializeCriticalSection(&g_cs);
        g_buf = (Entry *)VirtualAlloc(NULL, sizeof(Entry) * CAP, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
        log_line("readlog loaded, exe base %p", (void *)g_base);
        if (g_buf)
            CreateThread(NULL, 0, worker, NULL, 0, NULL);
    }
    return TRUE;
}
