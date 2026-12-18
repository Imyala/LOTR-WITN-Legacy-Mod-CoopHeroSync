/* ============================================================
 *  War in the North - Bring Your Own Hero (BYOH)
 *  Author:  Imyala
 *  Version: 1.12.3
 *  Licensed under MIT. Copyright (c) 2026 Imyala.
 *  Keep this header intact in forks and redistributions.
 * ============================================================
 *
 * byoh-apply.exe - the installer for machines that cannot run Python: an
 * Android handheld playing the game through Winlator or GameHub, or any
 * Windows box without Python.  Drop it in the game folder and run it.
 *
 * It carries, for every game build the Python installer knows, a DELTA
 * from the stock witn.exe to the patched one (made by make_delta.py): a
 * list of "copy N bytes from offset X of the file you have" and "insert
 * these bytes" steps.  So it contains only the mod's own bytes - the game's
 * code is copied from the player's own witn.exe - and the result is
 * byte-for-byte what witn_byoh.py writes, checked by CRC before it is
 * written.  A witn.exe it does not recognise (another build, another mod
 * already in it, a GOG copy) is left alone.
 *
 *     byoh-apply.exe            install (keeps witn.exe.byohbak)
 *     byoh-apply.exe revert     put witn.exe.byohbak back
 *
 * Freestanding C: no C runtime, kernel32 only, so it runs under the thinnest
 * Wine.  Built by build-apply.py (clang + lld-link).
 */
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long long u64;

extern const unsigned char byoh_delta[];
extern const unsigned int byoh_delta_len;
static const char credit[] = "Bring Your Own Hero 1.12.3 - installer by Imyala (MIT)";

/* ------------------------------------------------------------ OS layer */
/* APPLY_POSIX: the same program as a native Linux binary (byoh-apply-deck
 * for the Steam Deck) and the harness the logic is tested with on Linux.
 * On a desktop it reports through kdialog or zenity when one is there (a
 * binary double-clicked in Dolphin has no terminal), else on the console. */
#if defined(APPLY_TEST) || defined(APPLY_POSIX)
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static char box[4096]; static u32 boxn;
static int os_read_all(const char *name, u8 **buf, u32 *len)
{
    FILE *f = fopen(name, "rb"); if (!f) return 0;
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    *buf = malloc(n ? n : 1); *len = (u32)n;
    int ok = fread(*buf, 1, n, f) == (size_t)n; fclose(f); return ok;
}
static int os_write(const char *name, const u8 *buf, u32 len, int only_if_new)
{
    if (only_if_new) { FILE *t = fopen(name, "rb"); if (t) { fclose(t); return 2; } }
    FILE *f = fopen(name, "wb"); if (!f) return 0;
    int ok = fwrite(buf, 1, len, f) == len; fclose(f); return ok;
}
static void *os_alloc(u32 n) { return malloc(n ? n : 1); }
static void os_print(const char *s)
{
    fputs(s, stdout); fflush(stdout);
    for (u32 i = 0; s[i] && boxn + 1 < sizeof box; i++) box[boxn++] = s[i];
    box[boxn] = 0;
}
static int test_mode_revert;
static int os_cmd_has(const char *w) { (void)w; return test_mode_revert; }
static void os_wait(int rc)
{
#ifdef APPLY_POSIX
    if (isatty(0)) return;                       /* run from a terminal: the text is already on screen */
    static char cmd[4096 + 256]; char *p = cmd;
    const char *tool = access("/usr/bin/kdialog", 1) == 0 ? "kdialog --title 'Bring Your Own Hero' --msgbox"
                     : access("/usr/bin/zenity", 1) == 0 ? "zenity --title='Bring Your Own Hero' --info --no-wrap --text" : 0;
    if (!tool) return;
    for (const char *q = tool; *q; q++) *p++ = *q;
    *p++ = ' '; *p++ = '\'';
    for (u32 i = 0; i < boxn && p < cmd + sizeof cmd - 8; i++) {
        if (box[i] == '\r') continue;
        if (box[i] == '\'') { *p++ = '\''; *p++ = '\\'; *p++ = '\''; }
        *p++ = box[i];
    }
    *p++ = '\''; *p = 0;
    if (system(cmd) == -1) (void)rc;
#else
    (void)rc;
#endif
}
static void os_exit(int c) { exit(c); }
#else
typedef void *HANDLE;
typedef struct { u32 lo; int hi; } LARGE_INTEGER;
__declspec(dllimport) HANDLE __stdcall CreateFileA(const char*, u32, u32, void*, u32, u32, HANDLE);
__declspec(dllimport) int    __stdcall ReadFile(HANDLE, void*, u32, u32*, void*);
__declspec(dllimport) int    __stdcall WriteFile(HANDLE, const void*, u32, u32*, void*);
__declspec(dllimport) int    __stdcall CloseHandle(HANDLE);
__declspec(dllimport) int    __stdcall GetFileSizeEx(HANDLE, LARGE_INTEGER*);
__declspec(dllimport) HANDLE __stdcall GetStdHandle(u32);
__declspec(dllimport) void   __stdcall ExitProcess(u32);
__declspec(dllimport) void  *__stdcall VirtualAlloc(void*, u64, u32, u32);
__declspec(dllimport) char  *__stdcall GetCommandLineA(void);
__declspec(dllimport) int    __stdcall MessageBoxA(void*, const char*, const char*, u32);
#define INVALID ((HANDLE)(long long)-1)
static u32 slen_(const char *s) { u32 n = 0; while (s[n]) n++; return n; }
/* everything printed is also collected for a message box at the end - a
 * console program run from Winlator's or Explorer's file browser has no
 * console window, so the box is what the player actually sees */
static char box[2048]; static u32 boxn;
static int os_read_all(const char *name, u8 **buf, u32 *len)
{
    HANDLE h = CreateFileA(name, 0x80000000u, 1, 0, 3, 0x80, 0);
    if (h == INVALID) return 0;
    LARGE_INTEGER sz; if (!GetFileSizeEx(h, &sz) || sz.hi) { CloseHandle(h); return 0; }
    *len = sz.lo; *buf = VirtualAlloc(0, sz.lo ? sz.lo : 1, 0x3000, 4);
    if (!*buf) { CloseHandle(h); return 0; }
    u32 done = 0;
    while (done < sz.lo) { u32 got = 0; if (!ReadFile(h, *buf + done, sz.lo - done, &got, 0) || !got) break; done += got; }
    CloseHandle(h); return done == sz.lo;
}
static int os_write(const char *name, const u8 *buf, u32 len, int only_if_new)
{
    HANDLE h = CreateFileA(name, 0x40000000u, 0, 0, only_if_new ? 1 : 2, 0x80, 0);   /* CREATE_NEW : CREATE_ALWAYS */
    if (h == INVALID) return only_if_new ? 2 : 0;
    u32 done = 0;
    while (done < len) { u32 w = 0; if (!WriteFile(h, buf + done, len - done, &w, 0) || !w) break; done += w; }
    CloseHandle(h); return done == len;
}
static void *os_alloc(u32 n) { return VirtualAlloc(0, n ? n : 1, 0x3000, 4); }
static void os_print(const char *s)
{
    u32 w; WriteFile(GetStdHandle((u32)-11), s, slen_(s), &w, 0);
    for (u32 i = 0; s[i] && boxn + 1 < sizeof box; i++) box[boxn++] = s[i];
    box[boxn] = 0;
}
static int os_cmd_has(const char *w)
{
    const char *c = GetCommandLineA();
    for (; *c; c++) { u32 k = 0; while (w[k] && (c[k] | 0x20) == (w[k] | 0x20)) k++; if (!w[k]) return 1; }
    return 0;
}
static void os_wait(int rc)
{
    MessageBoxA(0, box, "Bring Your Own Hero", rc ? 0x10 : 0x40);   /* MB_ICONERROR : MB_ICONINFORMATION */
}
static void os_exit(int c) { ExitProcess((u32)c); }
/* clang may emit these for struct copies / zero fills */
void *memcpy(void *d, const void *s, u64 n) { u8 *a = d; const u8 *b = s; while (n--) *a++ = *b++; return d; }
void *memset(void *d, int c, u64 n) { u8 *a = d; while (n--) *a++ = (u8)c; return d; }
#endif

/* ------------------------------------------------------------- helpers */
static u32 rd32(const u8 *p) { return p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24); }
static u32 crc_table[256];
static void crc_init(void)
{
    for (u32 i = 0; i < 256; i++) { u32 c = i; for (int k = 0; k < 8; k++) c = (c & 1) ? 0xEDB88320u ^ (c >> 1) : c >> 1; crc_table[i] = c; }
}
static u32 crc32(const u8 *p, u32 n)
{
    u32 c = 0xFFFFFFFFu;
    for (u32 i = 0; i < n; i++) c = crc_table[(c ^ p[i]) & 0xFF] ^ (c >> 8);
    return c ^ 0xFFFFFFFFu;
}
static void print_u(u32 v) { char t[12]; int i = 11; t[i] = 0; if (!v) t[--i] = '0'; while (v) { t[--i] = (char)('0' + v % 10); v /= 10; } os_print(t + i); }
static void print_hex(u32 v) { char t[9]; for (int i = 7; i >= 0; i--) { t[i] = "0123456789abcdef"[v & 15]; v >>= 4; } t[8] = 0; os_print(t); }

/* ------------------------------------------------------------- the delta */
typedef struct { u32 ss, sc, ps, pc, dlen; const char *name; const u8 *ops; } Build;
#define MAXB 8
static Build builds[MAXB]; static u32 nbuilds;

static int load_delta(void)
{
    const u8 *d = byoh_delta;
    if (byoh_delta_len < 8 || d[0] != 'B' || d[1] != 'Y' || d[2] != 'D' || d[3] != 'L') return 0;
    nbuilds = rd32(d + 4); if (nbuilds > MAXB) return 0;
    const u8 *h = d + 8; const u8 *body = h + nbuilds * 68;
    for (u32 i = 0; i < nbuilds; i++) {
        Build *b = &builds[i];
        b->ss = rd32(h); b->sc = rd32(h + 4); b->ps = rd32(h + 8); b->pc = rd32(h + 12); b->dlen = rd32(h + 16);
        b->name = (const char*)(h + 20); b->ops = body; body += b->dlen; h += 68;
    }
    return (u32)(body - d) == byoh_delta_len;
}

/* run the steps: 1 = copy (len, src), 2 = insert (len, bytes) */
static int apply(const Build *b, const u8 *stock, u8 *out)
{
    const u8 *p = b->ops, *end = b->ops + b->dlen; u32 pos = 0;
    while (p < end) {
        u8 kind = *p++; u32 len = rd32(p); p += 4;
        if (kind == 1) { u32 src = rd32(p); p += 4; if (src + len > b->ss || pos + len > b->ps) return 0; memcpy(out + pos, stock + src, len); }
        else if (kind == 2) { if (p + len > end || pos + len > b->ps) return 0; memcpy(out + pos, p, len); p += len; }
        else return 0;
        pos += len;
    }
    return pos == b->ps;
}

static int run(void)
{
    crc_init();
    os_print(credit); os_print("\r\n\r\n");
    if (!load_delta()) { os_print("the installer's own data is damaged - download it again.\r\n"); return 1; }
    u8 *cur; u32 n;
    if (os_cmd_has("revert")) {
        if (!os_read_all("witn.exe.byohbak", &cur, &n)) { os_print("no witn.exe.byohbak here - nothing to put back.\r\n"); return 1; }
        u32 c = crc32(cur, n);
        for (u32 i = 0; i < nbuilds; i++) if (n == builds[i].ss && c == builds[i].sc) {
            if (!os_write("witn.exe", cur, n, 0)) { os_print("could not write witn.exe (is the game running?)\r\n"); return 1; }
            os_print("witn.exe put back from witn.exe.byohbak ("); os_print(builds[i].name); os_print(").\r\n"); return 0;
        }
        os_print("witn.exe.byohbak is not a stock game file this installer knows - left alone.\r\n"); return 1;
    }
    if (!os_read_all("witn.exe", &cur, &n)) { os_print("witn.exe not found - put this installer in the game folder (the one with witn.exe) and run it there.\r\n"); return 1; }
    os_print("witn.exe: "); print_u(n); os_print(" bytes, crc "); u32 c = crc32(cur, n); print_hex(c); os_print("\r\n");
    for (u32 i = 0; i < nbuilds; i++) {
        const Build *b = &builds[i];
        if (n == b->ps && c == b->pc) { os_print("Bring Your Own Hero is already installed in this witn.exe ("); os_print(b->name); os_print(").\r\n"); return 0; }
    }
    for (u32 i = 0; i < nbuilds; i++) {
        const Build *b = &builds[i];
        if (n != b->ss || c != b->sc) continue;
        os_print("game build: "); os_print(b->name); os_print("\r\n");
        u8 *out = os_alloc(b->ps);
        if (!out || !apply(b, cur, out)) { os_print("the delta did not apply - the installer's data is damaged.\r\n"); return 1; }
        if (crc32(out, b->ps) != b->pc) { os_print("the result does not check out - nothing written.\r\n"); return 1; }
        int bk = os_write("witn.exe.byohbak", cur, n, 1);
        if (!bk) { os_print("could not write witn.exe.byohbak - nothing changed.\r\n"); return 1; }
        os_print(bk == 2 ? "witn.exe.byohbak already there, kept.\r\n" : "backup written: witn.exe.byohbak\r\n");
        if (!os_write("witn.exe", out, b->ps, 0)) { os_print("could not write witn.exe (is the game running?)\r\n"); return 1; }
        os_print("installed Bring Your Own Hero: witn.exe is now "); print_u(b->ps); os_print(" bytes.\r\n");
#ifdef APPLY_POSIX
        os_print("Both players need the mod.  The log is byoh.log in the game's save folder:\r\n<steam library>/steamapps/compatdata/2523770/pfx/drive_c/users/steamuser/AppData/Local/Aspyr/War in the North/\r\n");
#else
        os_print("Both players need the mod.  The log is byoh.log in the game's save folder\r\n(drive_c\\users\\<you>\\AppData\\Local\\Aspyr\\War in the North inside the container).\r\n");
#endif
        return 0;
    }
    os_print("this witn.exe is not a stock game file this installer knows - a game update newer\r\n"
             "than this installer, another mod already in it (the widescreen mod, for one: use\r\n"
             "install-byoh with Python for that), or not the Steam version.  Nothing changed.\r\n"
             "Steam: Verify integrity of game files gives you a stock witn.exe to run this on.\r\n");
    return 1;
}

#if defined(APPLY_TEST) || defined(APPLY_POSIX)
int main(int argc, char **argv)
{
    /* run where the binary is, so a double-click in Dolphin finds witn.exe */
    char *slash = strrchr(argv[0], '/');
    if (slash && slash != argv[0]) { *slash = 0; if (chdir(argv[0]) != 0) { } }
    test_mode_revert = argc > 1 && strcmp(argv[1], "revert") == 0;
    int rc = run(); os_wait(rc); return rc;
}
#else
void start(void) { int rc = run(); os_wait(rc); os_exit(rc); }
#endif
