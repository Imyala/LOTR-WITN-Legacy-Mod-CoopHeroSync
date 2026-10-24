/* 1.13: one campaign at a time.  Which .sav the game loaded (campaign_scan
 * and byoh_campaign.txt), which save a joining client sends, and the rule
 * that a bank comes back only into the save it left from or a later
 * checkpoint of it - never into another campaign or a new game.
 * Runs on Linux against a temp folder: the Win32 file calls are faked over
 * stdio/dirent, file times are set by hand.  MIT (c) 2026 Imyala. */
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <dirent.h>
#include <sys/stat.h>
#include <utime.h>
#define BYOH_TEST 1
#define BYOH_HOST_LIBC 1
#define memcpy byoh_memcpy
#define memset byoh_memset
#include "byoh.c"
#undef memcpy
#undef memset

static int fails = 0;
#define CHECK(c, msg) do { if (!(c)) { printf("FAIL: %s\n", msg); fails++; } else printf("ok:   %s\n", msg); } while (0)

/* ------------------------------------------------------------- fakes */
static void ods(const char *s) { (void)s; }
static void *p_ods = (void*)ods;
static uptr rva(const void *p) { return (uptr)p - BASE(); }
static HANDLE f_CreateFileA(const char *path, u32 access, u32 share, void *sa, u32 disp, u32 attrs, HANDLE t)
{
    (void)share; (void)sa; (void)attrs; (void)t;
    const char *mode = (access & GENERIC_WRITE) ? (disp == CREATE_ALWAYS ? "wb" : "ab") : "rb";
    FILE *f = fopen(path, mode);
    return f ? (HANDLE)f : INVALID_HANDLE;
}
static i32 f_ReadFile(HANDLE h, void *b, u32 n, u32 *got, void *ov) { (void)ov; *got = (u32)fread(b, 1, n, (FILE*)h); return 1; }
static i32 f_WriteFile(HANDLE h, const void *b, u32 n, u32 *w, void *ov) { (void)ov; *w = (u32)fwrite(b, 1, n, (FILE*)h); return 1; }
static i32 f_CloseHandle(HANDLE h) { return fclose((FILE*)h) == 0; }
static u32 f_GetFileSize(HANDLE h, u32 *hi) { long c = ftell((FILE*)h); fseek((FILE*)h, 0, SEEK_END); long n = ftell((FILE*)h); fseek((FILE*)h, c, SEEK_SET); *hi = 0; return (u32)n; }
/* FindFirstFile over dirent: "<dir>*.sav" enumerates, anything else is one exact path */
typedef struct { DIR *d; char dir[400]; int glob; char one[400]; int done; } Find;
static void ft_of(const char *path, FILETIME *ft)
{
    struct stat st; if (stat(path, &st)) { ft->dwLowDateTime = ft->dwHighDateTime = 0; return; }
    u64 v = ((u64)st.st_mtime + 11644473600ull) * 10000000ull;
    ft->dwLowDateTime = (u32)v; ft->dwHighDateTime = (u32)(v >> 32);
}
static int f_next(Find *f, WIN32_FIND_DATAA *fd)
{
    if (!f->glob) { if (f->done) return 0; f->done = 1; const char *nm = strrchr(f->one, '/'); nm = nm ? nm + 1 : f->one; strcpy(fd->cFileName, nm); fd->dwFileAttributes = 0; ft_of(f->one, &fd->ftLastWriteTime); return 1; }
    struct dirent *e;
    while ((e = readdir(f->d))) {
        size_t n = strlen(e->d_name);
        if (n < 4 || strcmp(e->d_name + n - 4, ".sav")) continue;
        char p[800]; snprintf(p, sizeof p, "%s%s", f->dir, e->d_name);
        strcpy(fd->cFileName, e->d_name); fd->dwFileAttributes = 0; ft_of(p, &fd->ftLastWriteTime);
        return 1;
    }
    return 0;
}
static HANDLE f_FindFirstFileA(const char *pat, WIN32_FIND_DATAA *fd)
{
    Find *f = calloc(1, sizeof *f);
    size_t n = strlen(pat);
    if (n > 5 && !strcmp(pat + n - 5, "*.sav")) { f->glob = 1; memcpy(f->dir, pat, n - 5); f->d = opendir(f->dir); if (!f->d) { free(f); return INVALID_HANDLE; } }
    else { struct stat st; if (stat(pat, &st)) { free(f); return INVALID_HANDLE; } strcpy(f->one, pat); }
    if (!f_next(f, fd)) { if (f->d) closedir(f->d); free(f); return INVALID_HANDLE; }
    return f;
}
static i32 f_FindNextFileA(HANDLE h, WIN32_FIND_DATAA *fd) { return f_next(h, fd); }
static i32 f_FindClose(HANDLE h) { Find *f = h; if (f->d) closedir(f->d); free(f); return 1; }
static i32 f_CompareFileTime(const FILETIME *a, const FILETIME *b)
{
    u64 x = ((u64)a->dwHighDateTime << 32) | a->dwLowDateTime, y = ((u64)b->dwHighDateTime << 32) | b->dwLowDateTime;
    return x < y ? -1 : x > y ? 1 : 0;
}
static void *p_CreateFileA = (void*)f_CreateFileA, *p_ReadFile = (void*)f_ReadFile, *p_WriteFile = (void*)f_WriteFile,
            *p_CloseHandle = (void*)f_CloseHandle, *p_GetFileSize = (void*)f_GetFileSize, *p_FindFirstFileA = (void*)f_FindFirstFileA,
            *p_FindNextFileA = (void*)f_FindNextFileA, *p_FindClose = (void*)f_FindClose, *p_CompareFileTime = (void*)f_CompareFileTime;
/* SaveData: 29 streams */
static u8 sd[0x10 + 29 * 0x28]; static u8 sd_buf[29][256]; static u32 sd_bits[29];
static u32 f_bitcount(Stream *s) { return sd_bits[((u8*)s - (sd + 0x10)) / 0x28]; }
static u8 *f_buffer(Stream *s) { return sd_buf[((u8*)s - (sd + 0x10)) / 0x28]; }
static void *st_vt[8];
static int applied[29]; static u32 applied_level[29];
static i32 f_set_chunk(void *sdp, u32 idx, const void *d, u32 n)
{
    (void)sdp; applied[idx]++;
    if (idx >= 12 && idx <= 14 && n >= 0x18) applied_level[idx] = be32((const u8*)d + 0x10);
    return 1;
}
static void *p_set_chunk = (void*)f_set_chunk;
/* NetMgr: not in a session */
static i32 f_zero(void *n) { (void)n; return 0; }
static void *nm_vt[0x40]; static void *nm_obj[1] = { nm_vt }; static void *nm_ptr = nm_obj;

/* ----------------------------------------------------------- saves */
#define DIR "/tmp/byoh_campaign_test/"
static u8 *mk_record(u32 level, float xp, u32 *len)
{
    u32 n = 0x18; u8 *d = calloc(1, n);
    d[0x0e] = 0x01; d[0x0f] = 0x40;
    d[0x10] = (u8)(level >> 24); d[0x11] = (u8)(level >> 16); d[0x12] = (u8)(level >> 8); d[0x13] = (u8)level;
    u32 xb; memcpy(&xb, &xp, 4);
    d[0x14] = (u8)(xb >> 24); d[0x15] = (u8)(xb >> 16); d[0x16] = (u8)(xb >> 8); d[0x17] = (u8)xb;
    *len = n; return d;
}
/* a version-99 save whose heroes are all `level`, with `salt` in the inventory chunks */
static u8 *mk_save(u32 level, u8 salt, u32 *outlen)
{
    u32 clen[SAVE_NCHUNK]; u8 *cdata[SAVE_NCHUNK];
    for (int i = 0; i < SAVE_NCHUNK; i++) { clen[i] = 8; cdata[i] = calloc(1, 8); cdata[i][3] = (u8)i; }
    for (int s = 0; s < NSLOT; s++) {
        u32 n; u8 *r = mk_record(level, (float)(level * 1000 + s), &n);
        free(cdata[12 + s]); cdata[12 + s] = r; clen[12 + s] = n;
        for (int g = 0; g < NGROUP; g++) if (g != GROUP_RECORD) {
            u32 gi = GROUP_BASE[g] + s; free(cdata[gi]); u32 m = 16 + s * 8 + g; cdata[gi] = calloc(1, m);
            for (u32 k = 0; k < m; k++) cdata[gi][k] = (u8)(gi * 7 + k + salt); clen[gi] = m;
        }
    }
    u32 total = SAVE_HDR; for (int i = 0; i < SAVE_NCHUNK; i++) total += clen[i];
    u8 *d = calloc(1, total); d[0] = 99;
    u32 off = SAVE_HDR;
    for (int i = 0; i < SAVE_NCHUNK; i++) { d[4 + 4 * i] = (u8)clen[i]; d[5 + 4 * i] = (u8)(clen[i] >> 8); memcpy(d + off, cdata[i], clen[i]); off += clen[i]; free(cdata[i]); }
    *outlen = total; return d;
}
static void write_file(const char *name, const u8 *d, u32 n, long mtime)
{
    char p[500]; snprintf(p, sizeof p, DIR "%s", name);
    FILE *f = fopen(p, "wb"); fwrite(d, 1, n, f); fclose(f);
    struct utimbuf t = { mtime, mtime }; utime(p, &t);
}
static void write_save(const char *name, u32 level, u8 salt, long mtime)
{
    u32 n; u8 *d = mk_save(level, salt, &n); write_file(name, d, n, mtime); free(d);
}
/* load a save image into the fake SaveData exactly as the engine would */
static void load_into_sd(const char *name)
{
    char p[500]; snprintf(p, sizeof p, DIR "%s", name);
    u32 n = 0; u8 *d = read_whole(p, &n); assert(d);
    u32 off = SAVE_HDR;
    for (int i = 0; i < SAVE_NCHUNK; i++) { u32 len = rd32(d + 4 + 4 * i); assert(len <= 256); memcpy(sd_buf[i], d + off, len); sd_bits[i] = len * 8; off += len; }
    free(d);
}
static void fresh_sd(u32 level)   /* a NEW GAME: heroes in SaveData that match no file */
{
    u32 n; u8 *d = mk_save(level, 0x77, &n);
    u32 off = SAVE_HDR;
    for (int i = 0; i < SAVE_NCHUNK; i++) { u32 len = rd32(d + 4 + 4 * i); memcpy(sd_buf[i], d + off, len); sd_bits[i] = len * 8; off += len; }
    free(d);
}
static char *read_text(const char *name)
{
    static char buf[300]; char p[500]; snprintf(p, sizeof p, DIR "%s", name);
    FILE *f = fopen(p, "rb"); if (!f) return 0; size_t n = fread(buf, 1, sizeof buf - 1, f); buf[n] = 0; fclose(f); return buf;
}
static void set_marker(const char *name, long mtime) { write_file("byoh_campaign.txt", (const u8*)name, (u32)strlen(name), mtime); }
static FILETIME ft_at(long secs) { FILETIME t; u64 v = ((u64)secs + 11644473600ull) * 10000000ull; t.dwLowDateTime = (u32)v; t.dwHighDateTime = (u32)(v >> 32); return t; }
static void reset_bank_state(void)
{
    for (int s = 0; s < NSLOT; s++) { hs_free(&G.bank[s]); G.bank_ok[s] = 0; G.bank_legacy[s] = 0; G.fold_said[s] = 0; }
    G.bank_loaded = 0; G.camp_scanned = 0; G.camp_ok = 0;
    for (int i = 0; i < 29; i++) applied[i] = 0;
}
/* write a bank for slot 2 taken from `name` (the hero the host sent back), with the given source time */
static void write_bank(u32 level, long src_secs, long mtime, u32 ver)
{
    HeroSet h; memset(&h, 0, sizeof h);
    u32 n; u8 *d = mk_save(level, 0x55, &n);
    HeroSet sets[NSLOT]; memset(sets, 0, sizeof sets); assert(save_to_sets(d, n, sets)); free(d);
    FILETIME src = ft_at(src_secs);
    G.c_src_ok = src_secs != 0; G.c_src_time = src;
    u32 bn = 0; u8 *bd = bank_serialize(2, &sets[2], &bn);
    if (ver != BANK_VER) { wr32(bd + 4, ver); memmove(bd + 12, bd + 20, bn - 20); bn -= 8; }   /* an old-format bank */
    write_file("byoh_andriel.bin", bd, bn, mtime);
    xfree(bd); for (int s = 0; s < NSLOT; s++) hs_free(&sets[s]);
    (void)h;
}

int main(void)
{
    E.self_rva = 0x80000000u; E.iat_OutputDebugStringA = (u32)rva(&p_ods); E.netmgr_ptr = (u32)rva(&nm_ptr);
    E.iat_CreateFileA = (u32)rva(&p_CreateFileA); E.iat_ReadFile = (u32)rva(&p_ReadFile); E.iat_WriteFile = (u32)rva(&p_WriteFile);
    E.iat_CloseHandle = (u32)rva(&p_CloseHandle); E.iat_GetFileSize = (u32)rva(&p_GetFileSize);
    E.iat_FindFirstFileA = (u32)rva(&p_FindFirstFileA); E.iat_FindNextFileA = (u32)rva(&p_FindNextFileA); E.iat_FindClose = (u32)rva(&p_FindClose);
    E.iat_CompareFileTime = (u32)rva(&p_CompareFileTime);
    E.savedata = (u32)rva(sd); E.set_chunk = (u32)rva(p_set_chunk);
    for (int i = 0; i < 0x40; i++) nm_vt[i] = (void*)f_zero;
    st_vt[ST_BITCOUNT / 8] = (void*)f_bitcount; st_vt[ST_BUFFER / 8] = (void*)f_buffer;
    for (int i = 0; i < 29; i++) *(void**)(sd + 0x10 + i * 0x28) = st_vt;
    G.inited = 1; strcpy(G.dir, DIR);
    system("rm -rf " DIR); mkdir(DIR, 0777);

    /* two campaigns on disk: A (level 5 at t=1000, level 6 at t=2000) and a new game B (level 1 at t=3000) */
    write_save("lotr_A1.sav", 5, 1, 1000);
    write_save("lotr_A2.sav", 6, 1, 2000);
    write_save("lotr_B1.sav", 1, 2, 3000);

    /* --- 1. which save did the game load? --- */
    load_into_sd("lotr_A2.sav"); reset_bank_state();
    campaign_scan();
    CHECK(G.camp_ok && !strcmp(G.camp_name, "lotr_A2.sav"), "campaign_scan names the file whose hero chunks are in SaveData");
    CHECK(read_text("byoh_campaign.txt") && !strcmp(read_text("byoh_campaign.txt"), "lotr_A2.sav"), "byoh_campaign.txt written with that name");
    u32 k = G.camp_key; campaign_scan();
    CHECK(G.camp_key == k && G.camp_ok, "a second call with SaveData unchanged is a no-op");
    load_into_sd("lotr_A1.sav"); campaign_scan();
    CHECK(!strcmp(G.camp_name, "lotr_A1.sav") && !strcmp(read_text("byoh_campaign.txt"), "lotr_A1.sav"), "loading an older save of the campaign moves the marker to it");
    fresh_sd(2); campaign_scan();
    CHECK(!G.camp_ok && !strcmp(read_text("byoh_campaign.txt"), "lotr_A1.sav"), "a brand-new game matches no file; the marker is left alone");
    fresh_sd(1); campaign_scan();
    CHECK(G.camp_ok && !strcmp(G.camp_name, "lotr_B1.sav"), "a new game whose records equal another level-1 save matches it on the records pass (harmless: same hero)");
    /* an inventory chunk re-padded on load: the record-only pass still finds it */
    load_into_sd("lotr_B1.sav"); sd_bits[7] += 8; sd_buf[7][sd_bits[7] / 8 - 1] = 0; campaign_scan();
    CHECK(G.camp_ok && !strcmp(G.camp_name, "lotr_B1.sav"), "records-only pass matches when an inventory chunk differs");

    /* --- 2. which save does a joining client send? --- */
    FILETIME named, written; char mn[260];
    CHECK(campaign_marker(&named, &written, mn, sizeof mn) && !strcmp(mn, "lotr_B1.sav"), "campaign_marker reads the marker back");
    set_marker("lotr_A1.sav\r\n", 3500);   /* A1 was loaded at t=3500, after B1 existed */
    HeroSet sets[NSLOT]; u32 l, x;
    G.bank_loaded = 1;   /* no bank on disk yet */
    CHECK(client_collect(sets) && G.c_src_ok && rec_level(&sets[2].g[GROUP_RECORD], &l, &x) && l == 5,
          "marker A1 loaded at t=3500 with no checkpoint since: the client sends A1 itself (level 5), not the newer B1");
    CHECK(f_CompareFileTime(&G.c_src_time, &(FILETIME){0}) > 0, "and remembers the source save's time");
    for (int s = 0; s < NSLOT; s++) hs_free(&sets[s]);
    write_save("lotr_A3.sav", 7, 1, 4000);   /* a checkpoint written after the load */
    CHECK(client_collect(sets) && rec_level(&sets[2].g[GROUP_RECORD], &l, &x) && l == 7, "a checkpoint written since the load (A3, t=4000): the client sends that - the campaign's latest");
    for (int s = 0; s < NSLOT; s++) hs_free(&sets[s]);
    set_marker("lotr_A2.sav", 2100);
    remove(DIR "byoh_campaign.txt");
    CHECK(client_collect(sets) && rec_level(&sets[2].g[GROUP_RECORD], &l, &x) && l == 7, "no marker at all: the newest save");
    for (int s = 0; s < NSLOT; s++) hs_free(&sets[s]);

    /* --- 3. the bank comes back only into the save it left from --- */
    /* hero sent from A2 (t=2000); host sent level 9 back; bank written at t=2500 */
    write_bank(9, 2000, 2500, BANK_VER);
    reset_bank_state(); load_into_sd("lotr_A2.sav");
    fold_bank(2, "test");
    CHECK(G.bank_ok[2] && !G.bank_legacy[2], "v3 bank loads with its window");
    CHECK(applied[14] == 1 && applied_level[14] == 9, "loading A2 itself: folded (level 9 replaces 6)");
    reset_bank_state(); load_into_sd("lotr_B1.sav"); fold_bank(2, "test");
    CHECK(applied[14] == 0, "loading the new game B1 (t=3000, after the bank): NOT folded");
    reset_bank_state(); load_into_sd("lotr_A1.sav"); fold_bank(2, "test");
    CHECK(applied[14] == 0, "loading A1 (t=1000, before the hero left): NOT folded");
    write_save("lotr_A2b.sav", 6, 1, 2200);   /* a checkpoint of A written during the session, before the bank */
    reset_bank_state(); load_into_sd("lotr_A2b.sav"); fold_bank(2, "test");
    CHECK(applied[14] == 1 && applied_level[14] == 9, "a later checkpoint of the same campaign (t=2200 < bank 2500): folded");
    reset_bank_state(); load_into_sd("lotr_A3.sav"); fold_bank(2, "test");
    CHECK(applied[14] == 0, "A3 (t=4000, written after the bank): NOT folded - it is whatever was played since");
    reset_bank_state(); fresh_sd(2); fold_bank(2, "test");
    CHECK(applied[14] == 0 && !G.camp_ok, "a brand-new game (no file): NOT folded");
    reset_bank_state(); fresh_sd(1); fold_bank(2, "test");
    CHECK(applied[14] == 0, "a brand-new level-1 game that records-matches B1: NOT folded either");
    /* the bank is not further along than the save: no fold even inside the window */
    write_bank(5, 2000, 2500, BANK_VER);
    reset_bank_state(); load_into_sd("lotr_A2.sav"); fold_bank(2, "test");
    CHECK(applied[14] == 0, "inside the window but behind the save: NOT folded");
    /* and the client merge obeys the same window */
    write_bank(9, 2000, 2500, BANK_VER);
    set_marker("lotr_A2.sav", 3100);   /* A2 loaded again after B1 existed; no checkpoint since */
    remove(DIR "lotr_A3.sav"); remove(DIR "lotr_A2b.sav");
    reset_bank_state();
    CHECK(client_collect(sets) && rec_level(&sets[2].g[GROUP_RECORD], &l, &x) && l == 9, "joining from A2 with its own bank ahead: the bank's level 9 goes");
    for (int s = 0; s < NSLOT; s++) hs_free(&sets[s]);
    set_marker("lotr_B1.sav", 3100);
    reset_bank_state();
    CHECK(client_collect(sets) && rec_level(&sets[2].g[GROUP_RECORD], &l, &x) && l == 1, "joining from the new game B1: A's bank is NOT merged, level 1 goes");
    for (int s = 0; s < NSLOT; s++) hs_free(&sets[s]);

    /* --- 4. old banks --- */
    write_bank(9, 2000, 2500, 2);
    reset_bank_state(); load_into_sd("lotr_A2.sav"); fold_bank(2, "test");
    CHECK(G.bank_ok[2] && G.bank_legacy[2], "a v2 bank still loads, flagged legacy");
    CHECK(applied[14] == 0, "legacy bank: NOT folded, even into the save it would have matched");
    write_bank(9, 0, 2500, BANK_VER);
    reset_bank_state(); load_into_sd("lotr_A2.sav"); fold_bank(2, "test");
    CHECK(G.bank_legacy[2] && applied[14] == 0, "a v3 bank with no source time has no window: NOT folded");
    /* an old imyala_*.bin beside no byoh_*.bin is ignored altogether */
    remove(DIR "byoh_andriel.bin");
    { u32 n; u8 *d = mk_save(13, 9, &n); HeroSet ss[NSLOT]; memset(ss, 0, sizeof ss); save_to_sets(d, n, ss); free(d);
      G.c_src_ok = 0; u32 bn; u8 *bd = bank_serialize(2, &ss[2], &bn); write_file("imyala_andriel.bin", bd, bn, 2500); xfree(bd); for (int s = 0; s < NSLOT; s++) hs_free(&ss[s]); }
    reset_bank_state(); load_into_sd("lotr_B1.sav"); fold_bank(2, "test");
    CHECK(!G.bank_ok[2] && applied[14] == 0, "imyala_andriel.bin (1.10 name) is no longer read");

    /* --- 5. bank round trip --- */
    { u32 n; u8 *d = mk_save(8, 3, &n); HeroSet ss[NSLOT]; memset(ss, 0, sizeof ss); save_to_sets(d, n, ss); free(d);
      G.c_src_ok = 1; G.c_src_time = ft_at(4242);
      u32 bn; u8 *bd = bank_serialize(1, &ss[1], &bn);
      HeroSet out; memset(&out, 0, sizeof out);
      int ok = bank_deserialize(1, bd, bn, &out);
      CHECK(ok && rd32(bd + 4) == 3 && !G.bank_legacy[1] && f_CompareFileTime(&G.bank_src[1], &G.c_src_time) == 0, "v3 bank round-trips with its source time");
      u32 ol, ox; CHECK(rec_level(&out.g[GROUP_RECORD], &ol, &ox) && ol == 8, "and the hero inside is intact");
      CHECK(!bank_deserialize(2, bd, bn, &out), "a bank for another slot is refused");
      xfree(bd); hs_free(&out); for (int s = 0; s < NSLOT; s++) hs_free(&ss[s]); }

    printf("%s (%d failures)\n", fails ? "FAILED" : "ALL OK", fails);
    return fails ? 1 : 0;
}
