/* ============================================================
 *  War in the North - Bring Your Own Hero (BYOH)
 *  Author:  Imyala
 *  Version: 1.13
 *  Licensed under MIT. Copyright (c) 2026 Imyala.
 *  Keep this header intact in forks and redistributions.
 * ============================================================
 *
 * Native code that is compiled (clang, x86_64-pc-windows-msvc, freestanding)
 * and linked by witn_byoh.py into a new section of witn.exe.  Everything the
 * code needs from the engine arrives through the RVA table `E` below, which
 * the patcher fills in; nothing here holds an absolute address, so the game's
 * ASLR is untouched.
 *
 * What it does, in one paragraph.  The engine keeps the loaded save as 29
 * bit-streams ("SaveData", one per save chunk).  A hero's record, skills,
 * inventory and the rest live in five fixed chunks per class (dwarf = chunks
 * 5/9/12/15/18/23, human = +1, elf = +2 - the class -> chunk mapping is the
 * engine's own, see ChunkIndexForPlayer).  A joining client reads its newest
 * solo save, and ships those chunks for all three heroes to the host in a new
 * network message.  When the host spawns that client's hero it asks SaveData
 * for the chunk index (ChunkIndexForPlayer) - that call is hooked, and the
 * client's chunks are dropped into the streams first, so the hero that spawns
 * is the client's own.  Every checkpoint the host stores the live party back
 * into the same streams; the hook after that store sends each client its
 * hero's chunks back, and the client banks them on disk.  When the client next
 * plays solo the same ChunkIndexForPlayer hook folds the bank into its own
 * save if the bank is further along.
 *
 * 1.13 - ONE CAMPAIGN AT A TIME.  Up to 1.12 the bank was global: whatever
 * hero came back from the last co-op game was folded into ANY save that was
 * behind it, including a brand-new game (the "I started over and loaded as
 * level 13" report).  Now the hero you bring is the one from the campaign you
 * last loaded (byoh_campaign.txt in the save folder names that save; the mod
 * writes it every time a save is played, and picks the newest save of that
 * campaign when you join), and the bank remembers which save the hero left
 * from: it is folded back only into that save or a later checkpoint of it,
 * never into a different campaign or a new game.  Old banks (pre-1.13) have
 * no such memory and are left alone - sync-lobby.bat folds them by hand.
 */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long long u64;
typedef int i32;
typedef long long i64;
typedef u64 uptr;

#define IMYALA_AUTHOR "Imyala"
#define INL static inline __attribute__((always_inline))
static const char g_credit[] = "War in the North - Bring Your Own Hero by Imyala (MIT)";

/* ------------------------------------------------------------------ table */
/* Filled by witn_byoh.py.  Every entry is an RVA (offset from the image
 * base) - functions, globals, or an import-address-table slot.           */
struct EngineTable {
    u32 self_rva;            /* RVA of this table, so base = &E - self_rva */
    u32 magic;               /* 'IMYH' when filled                        */
    /* -- singletons / globals -- */
    u32 netmgr_ptr;          /* QWORD: the NetMgr singleton, 0 until made  */
    u32 netmgr_get;          /* NetMgr* NetMgrGet()                        */
    u32 msg_registry;        /* {Msg** items; u32 cap; u32 count}          */
    u32 savedata;            /* SaveData: 29 streams at +0x10, 0x28 each    */
    /* -- engine functions -- */
    u32 msg_base_ctor;       /* Msg* (Msg*)                                */
    u32 msg_hash_slot4;      /* base vtable slot 4                          */
    u32 msg_nop;             /* 'ret 0' used for slots 1-3                  */
    u32 stream_ctor;         /* Stream* (Stream*)                          */
    u32 stream_dtor;         /* void (Stream*)                             */
    u32 write_bits;          /* void (Stream*, const void*, u32 nbits, u32 one, u32 zero) */
    u32 read_bits;           /* void (Stream*, void*, u32 nbits, u32 one, u32 zero) */
    u32 streamprop_vtable;   /* engine StreamProperty vtable                */
    u32 msg_vtable_base;     /* base Message vtable: 83 generic-default slots */
    u32 field_ctor;          /* FieldEntry* (entry, &bits, &arrays, size, off, stride, flags, count, min, max, range) */
    u32 vec_push;            /* void (Vec*, void** elem)                    */
    u32 mem_alloc;           /* void* (u64)                                 */
    u32 mem_free;            /* void (void*)                                */
    u32 mem_new;             /* void* (u64)   (object allocator)            */
    u32 set_chunk;           /* int (SaveData*, u32 idx, const void*, u32 bytes) */
    u32 checkpoint_mgr;      /* void* ()                                    */
    u32 request_save;        /* void (void* mgr)                            */
    /* -- imports (IAT slots) -- */
    u32 iat_SHGetSpecialFolderPathA, iat_CreateFileA, iat_ReadFile, iat_WriteFile,
        iat_CloseHandle, iat_FindFirstFileA, iat_FindNextFileA, iat_FindClose,
        iat_GetFileSize, iat_CompareFileTime, iat_GetLocalTime,
        iat_OutputDebugStringA, iat_GetKeyState, iat_GetModuleHandleA, iat_GetProcAddress;
    /* -- ranges of the SaveData *store* functions: calls to
     *    ChunkIndexForPlayer from these are writes, never substituted -- */
    u32 store_lo[10], store_hi[10];
    /* -- knobs -- */
    u32 sync_vk;             /* key that asks the host to save + sync (F7) */
    u32 piece_bytes;         /* payload bytes per network message           */
    u32 proto;               /* protocol version                            */
    /* -- 1.10: chat names -- */
    u32 name_table_ptr;      /* QWORD: the engine's player-handle table (16-byte entries: object, refcount) */
    u32 name_invalid;        /* DWORD: the handle id that means "none" (the handle system's INVALID, -1) */
    u32 steam_friends;       /* void (void **out): the game's own ISteamFriends* fetcher (SteamFriends017) */
};

/* The table lives in .data of this object; the patcher locates it by symbol. */
struct EngineTable E = { 0 };

#define BASE()      ((uptr)&E - (uptr)E.self_rva)
#define FN(T, rva)  ((T)(BASE() + (rva)))
#define PTR(rva)    ((void*)(BASE() + (rva)))
#define IMP(T, rva) (*(T*)(BASE() + (rva)))

/* ---------------------------------------------------------- engine types */
typedef struct Stream {
    void  *vt;          /* +0x00 */
    u8    *buf;         /* +0x08 */
    u32    cap;         /* +0x10 capacity (bytes)  */
    u32    pad14;
    u32    used;        /* +0x18 bytes in use      */
    u32    pad1c;
    u32    pos;         /* +0x20 bit position      */
    u32    bits;        /* +0x24 bit length        */
} Stream;                                /* 0x28 bytes */

typedef struct StreamProp {
    void  *vt;          /* +0x00  engine StreamProperty vtable */
    void  *owner;       /* +0x08 */
    u32    flags;       /* +0x10 */
    u32    pad;
    Stream s;           /* +0x18 */
} StreamProp;                            /* 0x40 bytes */

typedef struct HeroMsg {
    void      *vt;      /* +0x00 */
    void      *p8;      /* +0x08 */
    u32        f10;     /* +0x10 (u16 used by hash slot) */
    u32        pad;
    i32        to;      /* +0x18  receiver user id (filled by dispatcher) */
    i32        from;    /* +0x1c  sender user id   (filled by dispatcher) */
    StreamProp prop;    /* +0x20 .. +0x60 */
} HeroMsg;

typedef struct FieldEntry { u32 w[12]; } FieldEntry;      /* 48 bytes */
typedef struct ClassDesc {
    FieldEntry *fields; /* +0 */
    u32 bits;           /* +8 */
    u32 count;          /* +c */
    u32 arrays;         /* +10 */
    u32 pad;
} ClassDesc;

typedef struct Vec { void **items; u64 cap; u32 count; } Vec;   /* count at +0x10 */

/* NetMgr virtual slots (byte offsets into its vtable) */
#define NM_IN_SESSION   0x28   /* int ()             - a multiplayer session is live   */
#define NM_LOCAL_ID     0xd0   /* int ()             - local user id                   */
#define NM_IS_HOST      0xf8   /* int ()             - host id == local id             */
#define NM_HOST_ID      0x100  /* int ()             - host user id                    */
#define NM_SEND_TO      0x120  /* void (Msg*, int userId)                              */

typedef i32   (*NmInt)(void *nm);
typedef void  (*NmSend)(void *nm, void *msg, i32 user);

#define VCALL(obj, off) (*(void**)((u8*)(*(void**)(obj)) + (off)))
static inline i32 nm_int(void *nm, u32 off) { return ((NmInt)VCALL(nm, off))(nm); }

/* Stream virtual slots */
#define ST_RESET     0x08
#define ST_BITCOUNT  0x10
#define ST_SETPOS    0x18
#define ST_GETPOS    0x20
#define ST_BUFFER    0x28
typedef void  (*StVoid)(Stream*);
typedef u32   (*StU32)(Stream*);
typedef void  (*StSet)(Stream*, u32);
typedef u8*   (*StBuf)(Stream*);

typedef Stream* (*StreamCtor)(Stream*);
typedef void    (*StreamDtor)(Stream*);
typedef void    (*BitsFn)(Stream*, void*, u32, u32, u32);
typedef void*   (*MsgBaseCtor)(void*);
typedef void*   (*NetMgrGet)(void);
typedef FieldEntry* (*FieldCtor)(FieldEntry*, u32*, u32*, u32, u32, u32, u32, u32, u64, u64, u32);
typedef void    (*VecPush)(Vec*, void**);
typedef void*   (*AllocFn)(u64);
typedef void    (*FreeFn)(void*);
typedef i32     (*SetChunkFn)(void*, u32, const void*, u32);
typedef void*   (*CpMgrFn)(void);
typedef void    (*ReqSaveFn)(void*);

/* Win32 */
typedef void *HANDLE;
typedef struct { u32 dwLowDateTime, dwHighDateTime; } FILETIME;
typedef struct {
    u32 dwFileAttributes; FILETIME ftCreationTime, ftLastAccessTime, ftLastWriteTime;
    u32 nFileSizeHigh, nFileSizeLow, dwReserved0, dwReserved1;
    char cFileName[260]; char cAlternateFileName[14];
} WIN32_FIND_DATAA;
typedef struct { u16 wYear, wMonth, wDayOfWeek, wDay, wHour, wMinute, wSecond, wMilliseconds; } SYSTEMTIME;
typedef i32    (*SHGetSpecialFolderPathA_t)(void*, char*, i32, i32);
typedef HANDLE (*CreateFileA_t)(const char*, u32, u32, void*, u32, u32, HANDLE);
typedef i32    (*ReadFile_t)(HANDLE, void*, u32, u32*, void*);
typedef i32    (*WriteFile_t)(HANDLE, const void*, u32, u32*, void*);
typedef i32    (*CloseHandle_t)(HANDLE);
typedef HANDLE (*FindFirstFileA_t)(const char*, WIN32_FIND_DATAA*);
typedef i32    (*FindNextFileA_t)(HANDLE, WIN32_FIND_DATAA*);
typedef i32    (*FindClose_t)(HANDLE);
typedef u32    (*GetFileSize_t)(HANDLE, u32*);
typedef i32    (*CompareFileTime_t)(const FILETIME*, const FILETIME*);
typedef void   (*GetLocalTime_t)(SYSTEMTIME*);
typedef void   (*OutputDebugStringA_t)(const char*);
typedef short  (*GetKeyState_t)(i32);
typedef void  *(*GetModuleHandleA_t)(const char*);
typedef void  *(*GetProcAddress_t)(void*, const char*);

#define INVALID_HANDLE ((HANDLE)(iptr)-1)
typedef i64 iptr;
#define GENERIC_READ  0x80000000u
#define GENERIC_WRITE 0x40000000u
#define FILE_SHARE_READ 1u
#define OPEN_EXISTING 3u
#define CREATE_ALWAYS 2u
#define OPEN_ALWAYS   4u
#define FILE_ATTRIBUTE_NORMAL 0x80u
#define CSIDL_LOCAL_APPDATA 0x1c

/* --------------------------------------------------------------- helpers */
void *memcpy(void *d, const void *s, u64 n) { u8 *a = d; const u8 *b = s; while (n--) *a++ = *b++; return d; }
void *memset(void *d, int c, u64 n) { u8 *a = d; while (n--) *a++ = (u8)c; return d; }
INL u32 slen(const char *s) { u32 n = 0; while (s[n]) n++; return n; }
INL void scat(char *d, u32 cap, const char *s) { u32 n = slen(d); while (*s && n + 1 < cap) d[n++] = *s++; d[n] = 0; }
INL void scat_u(char *d, u32 cap, u32 v) { char t[12]; int i = 0; if (!v) t[i++] = '0'; while (v) { t[i++] = (char)('0' + v % 10); v /= 10; } char r[13]; int j = 0; while (i) r[j++] = t[--i]; r[j] = 0; scat(d, cap, r); }
/* the file NAME of a path - the log never carries a full path, which would
 * hold the Windows user name (logs get posted and passed around) */
INL const char *file_name(const char *p) { const char *nm = p; for (const char *q = p; *q; q++) if (*q == '\\' || *q == '/') nm = q + 1; return nm; }
INL void scat_i(char *d, u32 cap, i32 v) { if (v < 0) { scat(d, cap, "-"); v = -v; } scat_u(d, cap, (u32)v); }
INL u32 be32(const u8 *p) { return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3]; }
INL u32 rd32(const u8 *p) { return p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24); }
INL u16 rd16(const u8 *p) { return (u16)(p[0] | ((u16)p[1] << 8)); }
INL void wr32(u8 *p, u32 v) { p[0] = (u8)v; p[1] = (u8)(v >> 8); p[2] = (u8)(v >> 16); p[3] = (u8)(v >> 24); }
INL void wr16(u8 *p, u16 v) { p[0] = (u8)v; p[1] = (u8)(v >> 8); }

#ifdef BYOH_TEST
#ifndef BYOH_HOST_LIBC
extern void *malloc(u64);
extern void  free(void *);
#endif
INL void *xalloc(u64 n) { return malloc(n ? n : 1); }
INL void  xfree(void *p) { if (p) free(p); }
#else
INL void *xalloc(u64 n) { return FN(AllocFn, E.mem_alloc)(n ? n : 1); }
INL void  xfree(void *p) { if (p) FN(FreeFn, E.mem_free)(p); }
#endif

/* ------------------------------------------------------------- constants */
/* Chunk groups that make up one hero.  Index 0 is the "whole player" chunk
 * (1/2/3): the engine's StoreAll writes the live hero into it at every
 * checkpoint and the loader prefers it when present.  1.4 and earlier missed
 * it, which is how a host's save picked up a guest's level and skill points
 * (whole-player chunk = guest) with an empty inventory (sub-chunk restored). */
#define NGROUP 7
static const u8 GROUP_BASE[NGROUP] = { 1, 5, 9, 12, 15, 18, 23 };   /* chunk base per hero group */
#define GROUP_WHOLE  0          /* index of the whole-player chunk (1/2/3) - optional in old banks */
#define GROUP_RECORD 3          /* index into GROUP_BASE of the hero record (12/13/14) */
#define NSLOT 3                 /* dwarf, human, elf */
#define MAXUSER 8
#define MAX_CHUNK (256 * 1024)
#define SAVE_HDR 0x278
#define SAVE_NCHUNK 29
#define PROTO 2                 /* 2: hero sets carry the whole-player chunk (group 0) */
#define BANK_VER 3              /* 3 (1.13): the bank carries the last-write time of the save the hero left from; v1/v2 banks load but are never folded automatically */

/* protocol kinds */
enum { K_HELLO_C = 0, K_HELLO_H = 1, K_HERO = 2, K_BACK = 3, K_SYNC = 4, K_PRIMARY = 5,
       K_NAME = 6 };            /* 1.10: "this is my chat name" - payload UTF-8, `total` = the user id it names */
#define NAME_MAX 64             /* UTF-8 bytes; a Steam persona name is at most 32 characters */
#define NAME_KEY_NONE 0x7fffffff
#define PIECE_HDR 20

static const char SLOT_NAME[NSLOT][8] = { "farin", "eradan", "andriel" };
/* files in the save folder.  1.11: plain names - the mod is used by people
 * who are not me, and their files should not carry my handle. */
#define LOG_NAME    "byoh.log"
#define BANK_PREFIX "byoh_"      /* byoh_farin.bin, byoh_eradan.bin, byoh_andriel.bin */
#define CAMPAIGN_NAME "byoh_campaign.txt"   /* 1.13: the file name of the save being played */

/* The engine's base Message vtable has 83 slots (offset 0..0x290).  Real
 * network messages (ForceLeaveGameMsg=11, SaveStateMsg=17) override only the
 * first few and inherit the rest.  We copy all 83 so that any virtual the
 * network layer calls beyond the ones we implement lands on the engine's own
 * default, never on memory past our table. */
#define MSG_VTABLE_SLOTS 83

/* ---------------------------------------------------------------- state */
typedef struct ChunkBuf { u8 *data; u32 total; u32 got; u8 done; } ChunkBuf;
typedef struct HeroSet { ChunkBuf g[NGROUP]; } HeroSet;

typedef struct Pending {           /* host side, one per client user */
    i32 user;                      /* -1 = free */
    i32 primary;                   /* the ONE slot this client actually controls (-1 = not declared: fall back to substituting any class they sent) */
    HeroSet slot[NSLOT];
    u8 applied[NSLOT];             /* the client's hero is in SaveData right now (cleared after each checkpoint restore, re-set on reload) */
    u8 owns[NSLOT];                /* this client controls this slot for the whole session — the flag that drives send-back and host-restore every checkpoint */
} Pending;

static struct {
    u8   inited;
    i32  type_id;                  /* our registered message type id */
    void *proto_msg;               /* the registry prototype */
    void *vtable[MSG_VTABLE_SLOTS];/* our message vtable (copied from the engine base, our slots overridden) */
    ClassDesc desc;
    FieldEntry field;
    /* client */
    u8   c_state;                  /* 0 idle, 1 hello sent, 2 hero sent */
    u32  c_frames;                 /* frame counter for retries */
    u32  c_tries;
    i32  c_host;
    HeroSet back[NSLOT];           /* pieces coming back from the host */
    u8   bank_loaded;
    HeroSet bank[NSLOT];           /* what is on disk (byoh_<hero>.bin) */
    u8   bank_ok[NSLOT];
    /* 1.13: which campaign a bank belongs to.  A hero comes back into the save
     * it left from (bank_src = that save's last-write time) or a later
     * checkpoint of it (written before the bank itself), and nothing else. */
    FILETIME bank_src[NSLOT];      /* last-write time of the save the hero was sent from */
    FILETIME bank_time[NSLOT];     /* last-write time of the bank file itself */
    u8   bank_legacy[NSLOT];       /* v1/v2 bank: no window, never folded automatically */
    u8   fold_said[NSLOT];         /* "not folded because ..." said once per load */
    /* 1.13: the campaign being played - the .sav the game loaded, found by
     * matching its hero chunks against the files in the save folder */
    u8   camp_scanned;
    u8   camp_ok;
    u32  camp_key;                 /* hash of SaveData's hero chunks at the last scan */
    FILETIME camp_time;
    char camp_name[260];
    /* client: the save the heroes were sent from this session */
    u8   c_src_ok;
    FILETIME c_src_time;
    u8   key_was;
    u8   nosend;                   /* set if byoh_nosend.txt exists: register but never send */
    GetKeyState_t async_key;       /* user32!GetAsyncKeyState, resolved at start (GetKeyState never sees this engine's raw input) */
    i32  c_primary;                /* client: the slot THIS player controls in co-op, from byoh_hero.txt (-1 = not set) */
    u8   c_primary_read;           /* client: byoh_hero.txt has been checked */
    /* host */
    Pending pend[MAXUSER];
    HeroSet host_orig[NSLOT];      /* the host's OWN heroes for slots we lend to a client, snapshotted before the first substitution, restored into SaveData after every checkpoint so the host's .sav never keeps the client's hero */
    u8   host_saved[NSLOT];        /* 1 once host_orig[slot] holds this session's snapshot */
    u8   session_seen;
    u8   gate_logged[MAXUSER];     /* host: "ignored SaveStateMsg from user" said once per client */
    u8   catchup_logged;           /* host: "skipped XP catch-up for lent hero" said once per session */
    u32  trace_n;                  /* host: XP-award trace lines this session (rate limited) */
    u8   primary_auto;             /* client: byoh_hero.txt written from the hero we were seen controlling */
    /* the lobby's word on who plays what (1.11): user id -> hero slot */
    struct { i32 uid; i32 slot; } lobby[MAXUSER];
    /* chat names (1.10) */
    struct { i32 uid; u8 len; char utf8[NAME_MAX]; } names[MAXUSER];   /* the other players' names, by user id */
    char my_name[NAME_MAX];        /* ours: byoh_name.txt, else the Steam persona name */
    u8   my_len;                   /* 0 = none known, chat keeps the game's PlayerN */
    u8   my_read;                  /* my_name has been worked out this session */
    u8   name_logged;              /* "chat names in use" said once */
    char dir[300];
} G;

INL void lobby_clear(void);
INL i32 lobby_slot_of(i32 uid);
INL i32 effective_primary(const Pending *p);

/* ------------------------------------------------------------------ log */
static __attribute__((noinline)) void log_line(const char *s0)
{
    /* last line of defence for the "no personal details in the log" rule:
     * if a line still carries a drive path (X:\...), everything from the
     * drive letter to the last backslash goes, leaving the file name */
    char sb[400]; const char *s = s0;
    for (u32 i = 0; s0[i]; i++) {
        if (i + 2 < 400 && s0[i + 1] == ':' && s0[i + 2] == '\\' && ((s0[i] | 0x20) >= 'a' && (s0[i] | 0x20) <= 'z')) {
            u32 last = i; for (u32 j = i; s0[j]; j++) if (s0[j] == '\\') last = j;
            u32 o = 0; for (u32 j = 0; j < i && o + 1 < sizeof sb; j++) sb[o++] = s0[j];
            for (u32 j = last + 1; s0[j] && o + 1 < sizeof sb; j++) sb[o++] = s0[j];
            sb[o] = 0; s = sb; break;
        }
    }
    IMP(OutputDebugStringA_t, E.iat_OutputDebugStringA)(s);
    if (!G.dir[0]) return;
    char path[400]; path[0] = 0; scat(path, sizeof path, G.dir); scat(path, sizeof path, LOG_NAME);
    HANDLE h = IMP(CreateFileA_t, E.iat_CreateFileA)(path, GENERIC_WRITE, FILE_SHARE_READ, 0, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE) return;
    /* seek to end: SetFilePointer is not in the table; use FILE_APPEND via OPEN_ALWAYS + GetFileSize */
    u32 hi = 0; u32 sz = IMP(GetFileSize_t, E.iat_GetFileSize)(h, &hi);
    (void)sz;
    /* Simplest append: WriteFile with an overlapped offset of 0xFFFFFFFF/0xFFFFFFFF */
    struct { uptr Internal, InternalHigh; u32 OffsetLow, OffsetHigh; HANDLE hEvent; } ov = { 0, 0, 0xffffffffu, 0xffffffffu, 0 };
    u32 w = 0;
    IMP(WriteFile_t, E.iat_WriteFile)(h, s, slen(s), &w, &ov);
    IMP(WriteFile_t, E.iat_WriteFile)(h, "\r\n", 2, &w, &ov);
    IMP(CloseHandle_t, E.iat_CloseHandle)(h);
}

INL void logf2(const char *a, const char *b) { char t[300]; t[0] = 0; scat(t, sizeof t, "[byoh] "); scat(t, sizeof t, a); scat(t, sizeof t, b); log_line(t); }
INL void logf_i(const char *a, i32 v) { char t[300]; t[0] = 0; scat(t, sizeof t, "[byoh] "); scat(t, sizeof t, a); scat_i(t, sizeof t, v); log_line(t); }
INL void logf_ii(const char *a, i32 v, const char *b, i32 w) { char t[300]; t[0] = 0; scat(t, sizeof t, "[byoh] "); scat(t, sizeof t, a); scat_i(t, sizeof t, v); scat(t, sizeof t, b); scat_i(t, sizeof t, w); log_line(t); }

/* --------------------------------------------------------------- chunks */
INL void cb_free(ChunkBuf *c) { xfree(c->data); c->data = 0; c->total = c->got = 0; c->done = 0; }
INL void hs_free(HeroSet *h) { for (int g = 0; g < NGROUP; g++) cb_free(&h->g[g]); }
INL void pend_free(Pending *p) { for (int s = 0; s < NSLOT; s++) { hs_free(&p->slot[s]); p->applied[s] = 0; p->owns[s] = 0; } p->user = -1; p->primary = -1; }
/* complete = every sub-chunk present.  The whole-player chunk (group 0) is
 * optional so a v1 bank without it still counts; apply/restore simply skip a
 * group that is not 'done', leaving that chunk in SaveData untouched. */
INL int  hs_complete(const HeroSet *h) { for (int g = 0; g < NGROUP; g++) if (g != GROUP_WHOLE && !h->g[g].done) return 0; return 1; }
INL int  cb_set(ChunkBuf *c, const u8 *d, u32 n)
{
    cb_free(c);
    if (n > MAX_CHUNK) return 0;
    if (n) { c->data = xalloc(n); if (!c->data) return 0; memcpy(c->data, d, n); }
    c->total = c->got = n; c->done = 1; return 1;
}

/* hero record: 12-byte chunk header then u32be 0x140, u32be level, f32be xp */
INL int rec_level(const ChunkBuf *c, u32 *level, u32 *xpbits)
{
    if (!c->done || c->total < 0x18 || !c->data) return 0;
    if (be32(c->data + 0x0c) != 0x140) return 0;
    *level = be32(c->data + 0x10); *xpbits = be32(c->data + 0x14);
    if (*level == 0 || *level > 200) return 0;
    return 1;
}
INL int further(u32 l1, u32 x1, u32 l2, u32 x2)   /* is (l1,x1) further along than (l2,x2)? */
{
    if (l1 != l2) return l1 > l2;
    /* xp are positive floats: their bit patterns order the same way as the values */
    return x1 > x2;
}

/* ----------------------------------------------------------- SaveData */
INL Stream *sd_stream(u32 idx) { return (Stream*)((u8*)PTR(E.savedata) + 0x10 + idx * 0x28); }
INL u32 sd_bytes(u32 idx, const u8 **buf)
{
    Stream *s = sd_stream(idx);
    u32 bits = ((StU32)VCALL(s, ST_BITCOUNT))(s);
    *buf = ((StBuf)VCALL(s, ST_BUFFER))(s);
    return (bits + 7) >> 3;
}
INL int sd_rec_level(u32 slot, u32 *level, u32 *xp)
{
    const u8 *b; u32 n = sd_bytes(GROUP_BASE[GROUP_RECORD] + slot, &b);
    ChunkBuf t = { (u8*)b, n, n, 1 };
    return rec_level(&t, level, xp);
}
INL void sd_apply(u32 slot, const HeroSet *h, const char *why)
{
    SetChunkFn set = FN(SetChunkFn, E.set_chunk);
    for (int g = 0; g < NGROUP; g++) {
        const ChunkBuf *c = &h->g[g];
        if (!c->done) continue;
        set(PTR(E.savedata), GROUP_BASE[g] + slot, c->total ? c->data : 0, c->total);
    }
    char t[200]; t[0] = 0; scat(t, sizeof t, "[byoh] applied "); scat(t, sizeof t, SLOT_NAME[slot]);
    scat(t, sizeof t, " into SaveData ("); scat(t, sizeof t, why); scat(t, sizeof t, ")"); log_line(t);
}
/* Write a hero set into SaveData with no log line (used to restore the host's
 * own hero after a checkpoint, which happens on every save). */
INL void sd_write_quiet(u32 slot, const HeroSet *h)
{
    SetChunkFn set = FN(SetChunkFn, E.set_chunk);
    for (int g = 0; g < NGROUP; g++) {
        const ChunkBuf *c = &h->g[g];
        if (!c->done) continue;
        set(PTR(E.savedata), GROUP_BASE[g] + slot, c->total ? c->data : 0, c->total);
    }
}
/* Snapshot the host's current SaveData chunks for a slot, once per session,
 * BEFORE we overwrite that slot with a client's hero.  This is the host's own
 * hero, and it is what we put back into the host's save at each checkpoint. */
INL void host_snapshot(u32 slot)
{
    if (G.host_saved[slot]) return;
    for (int g = 0; g < NGROUP; g++) {
        const u8 *b; u32 n = sd_bytes(GROUP_BASE[g] + slot, &b);
        cb_set(&G.host_orig[slot].g[g], b, n);
    }
    G.host_saved[slot] = 1;
}

/* ------------------------------------------------------------ save files */
INL void ensure_dir(void)
{
    if (G.dir[0]) return;
    char buf[300]; buf[0] = 0;
    if (!IMP(SHGetSpecialFolderPathA_t, E.iat_SHGetSpecialFolderPathA)(0, buf, CSIDL_LOCAL_APPDATA, 0)) return;
    scat(buf, sizeof buf, "\\Aspyr\\War in the North\\");
    memcpy(G.dir, buf, sizeof G.dir);
}

INL u8 *read_whole(const char *path, u32 *len)
{
    HANDLE h = IMP(CreateFileA_t, E.iat_CreateFileA)(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE) return 0;
    u32 hi = 0; u32 n = IMP(GetFileSize_t, E.iat_GetFileSize)(h, &hi);
    u8 *d = 0;
    if (hi == 0 && n > 0 && n < 8 * 1024 * 1024) {
        d = xalloc(n);
        u32 got = 0;
        if (d && (!IMP(ReadFile_t, E.iat_ReadFile)(h, d, n, &got, 0) || got != n)) { xfree(d); d = 0; }
    }
    IMP(CloseHandle_t, E.iat_CloseHandle)(h);
    *len = n; return d;
}
INL int write_whole(const char *path, const u8 *d, u32 n)
{
    HANDLE h = IMP(CreateFileA_t, E.iat_CreateFileA)(path, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0);
    if (h == INVALID_HANDLE) return 0;
    u32 w = 0; int ok = IMP(WriteFile_t, E.iat_WriteFile)(h, d, n, &w, 0) && w == n;
    IMP(CloseHandle_t, E.iat_CloseHandle)(h);
    return ok;
}

INL i32 ft_cmp(const FILETIME *a, const FILETIME *b) { return IMP(CompareFileTime_t, E.iat_CompareFileTime)(a, b); }
/* last-write time of one file (FindFirstFile on the exact path) */
INL int file_time(const char *path, FILETIME *ft)
{
    WIN32_FIND_DATAA fd;
    HANDLE h = IMP(FindFirstFileA_t, E.iat_FindFirstFileA)(path, &fd);
    if (h == INVALID_HANDLE) return 0;
    IMP(FindClose_t, E.iat_FindClose)(h);
    *ft = fd.ftLastWriteTime; return 1;
}

/* newest *.sav in the save folder (by last-write time) -> path in out.
 * 1.13: `since` (may be null) drops every file written before it, so the
 * newest save OF THE CAMPAIGN LAST LOADED is found by passing that save's
 * own time - anything newer can only be a later checkpoint of it. */
INL int newest_save_since(char *out, u32 cap, const FILETIME *since, FILETIME *when)
{
    ensure_dir(); if (!G.dir[0]) return 0;
    char pat[400]; pat[0] = 0; scat(pat, sizeof pat, G.dir); scat(pat, sizeof pat, "*.sav");
    WIN32_FIND_DATAA fd; FILETIME best = { 0, 0 }; int found = 0;
    HANDLE h = IMP(FindFirstFileA_t, E.iat_FindFirstFileA)(pat, &fd);
    if (h == INVALID_HANDLE) return 0;
    do {
        if (fd.dwFileAttributes & 0x10) continue;
        if (since && ft_cmp(&fd.ftLastWriteTime, since) < 0) continue;
        if (!found || ft_cmp(&fd.ftLastWriteTime, &best) > 0) {
            best = fd.ftLastWriteTime; found = 1;
            out[0] = 0; scat(out, cap, G.dir); scat(out, cap, fd.cFileName);
        }
    } while (IMP(FindNextFileA_t, E.iat_FindNextFileA)(h, &fd));
    IMP(FindClose_t, E.iat_FindClose)(h);
    if (found && when) *when = best;
    return found;
}

/* ---------------------------------------------------- the campaign (1.13) */
/* FNV-1a over the bytes of the hero chunks: chunks 12/13/14 (records) and
 * 5/6/7 (inventories).  The same six bytes-for-bytes in a .sav and in
 * SaveData identify the file the game loaded. */
INL u32 fnv(u32 h, const u8 *d, u32 n) { for (u32 i = 0; i < n; i++) { h ^= d[i]; h *= 16777619u; } return h; }
static const u8 CAMP_CHUNKS[6] = { 12, 13, 14, 5, 6, 7 };
INL u32 sd_hero_hash(int records_only)
{
    u32 h = 2166136261u;
    for (int k = 0; k < (records_only ? 3 : 6); k++) {
        const u8 *b; u32 n = sd_bytes(CAMP_CHUNKS[k], &b);
        h = fnv(h, (const u8*)&n, 4); h = fnv(h, b, n);
    }
    return h;
}
INL int save_hero_hash(const u8 *d, u32 n, int records_only, u32 *out)
{
    if (n < SAVE_HDR || rd32(d) != 99) return 0;
    u32 off[SAVE_NCHUNK + 1]; off[0] = SAVE_HDR;
    for (int i = 0; i < SAVE_NCHUNK; i++) { off[i + 1] = off[i] + rd32(d + 4 + 4 * i); if (off[i + 1] > n) return 0; }
    u32 h = 2166136261u;
    for (int k = 0; k < (records_only ? 3 : 6); k++) {
        u32 idx = CAMP_CHUNKS[k], len = off[idx + 1] - off[idx];
        h = fnv(h, (const u8*)&len, 4); h = fnv(h, d + off[idx], len);
    }
    *out = h; return 1;
}
/* Which .sav did the game just load?  Scan the save folder for the file whose
 * hero chunks are the bytes now in SaveData (newest such file wins; a second
 * pass matches on the three records alone in case an inventory chunk is
 * re-padded on load).  Remembered in G.camp_* and written to
 * byoh_campaign.txt, which client_collect reads when joining a game.  Runs
 * once per load: the hash of SaveData's hero chunks changes with every load
 * and every checkpoint, and the scan is skipped while it is unchanged. */
INL void campaign_scan(void)
{
    u32 key = sd_hero_hash(0);
    if (G.camp_scanned && key == G.camp_key) return;
    G.camp_scanned = 1; G.camp_key = key; G.camp_ok = 0;
    for (int s = 0; s < NSLOT; s++) G.fold_said[s] = 0;
    ensure_dir(); if (!G.dir[0]) return;
    u32 key_rec = sd_hero_hash(1);
    for (int pass = 0; pass < 2 && !G.camp_ok; pass++) {
        char pat[400]; pat[0] = 0; scat(pat, sizeof pat, G.dir); scat(pat, sizeof pat, "*.sav");
        WIN32_FIND_DATAA fd; FILETIME best = { 0, 0 };
        HANDLE h = IMP(FindFirstFileA_t, E.iat_FindFirstFileA)(pat, &fd);
        if (h == INVALID_HANDLE) break;
        do {
            if (fd.dwFileAttributes & 0x10) continue;
            if (G.camp_ok && ft_cmp(&fd.ftLastWriteTime, &best) <= 0) continue;   /* older than the match we have */
            char p[400]; p[0] = 0; scat(p, sizeof p, G.dir); scat(p, sizeof p, fd.cFileName);
            u32 n = 0; u8 *d = read_whole(p, &n);
            if (!d) continue;
            u32 hh = 0; int ok = save_hero_hash(d, n, pass, &hh);
            xfree(d);
            if (!ok || hh != (pass ? key_rec : key)) continue;
            best = fd.ftLastWriteTime; G.camp_ok = 1; G.camp_time = best;
            u32 i = 0; while (fd.cFileName[i] && i + 1 < sizeof G.camp_name) { G.camp_name[i] = fd.cFileName[i]; i++; } G.camp_name[i] = 0;
        } while (IMP(FindNextFileA_t, E.iat_FindNextFileA)(h, &fd));
        IMP(FindClose_t, E.iat_FindClose)(h);
        if (G.camp_ok && pass) log_line("[byoh] campaign: matched on the hero records alone");
    }
    if (!G.camp_ok) { log_line("[byoh] campaign: the loaded save is not a file in the save folder - no bank will be folded into it"); return; }
    char mk[400]; mk[0] = 0; scat(mk, sizeof mk, G.dir); scat(mk, sizeof mk, CAMPAIGN_NAME);
    write_whole(mk, (const u8*)G.camp_name, slen(G.camp_name));
    logf2("campaign: playing ", G.camp_name);
}
/* The campaign the player last loaded, from byoh_campaign.txt: the named
 * save's file time in *named, the marker's own write time (= when that save
 * was loaded) in *written.  0 when there is no marker or its file is gone. */
INL int campaign_marker(FILETIME *named, FILETIME *written, char *name, u32 cap)
{
    ensure_dir(); if (!G.dir[0]) return 0;
    char mk[400]; mk[0] = 0; scat(mk, sizeof mk, G.dir); scat(mk, sizeof mk, CAMPAIGN_NAME);
    u32 n = 0; u8 *d = read_whole(mk, &n);
    if (!d) return 0;
    if (!file_time(mk, written)) { xfree(d); return 0; }
    u32 i = 0, o = 0;
    while (i < n && (d[i] == ' ' || d[i] == '\t' || d[i] == '\r' || d[i] == '\n')) i++;
    while (i < n && d[i] != '\r' && d[i] != '\n' && d[i] != '\\' && d[i] != '/' && o + 1 < cap) name[o++] = (char)d[i++];
    name[o] = 0; xfree(d);
    if (!o) return 0;
    char p[400]; p[0] = 0; scat(p, sizeof p, G.dir); scat(p, sizeof p, name);
    return file_time(p, named);
}
/* does bank `slot` belong to a save written at `t`?  (v3 banks only) */
INL int bank_applies(u32 slot, const FILETIME *t)
{
    if (!G.bank_ok[slot] || G.bank_legacy[slot]) return 0;
    return ft_cmp(&G.bank_src[slot], t) <= 0 && ft_cmp(t, &G.bank_time[slot]) <= 0;
}

/* pull the six chunks of every hero out of a version-99 save image */
INL int save_to_sets(const u8 *d, u32 n, HeroSet sets[NSLOT])
{
    if (n < SAVE_HDR || rd32(d) != 99) return 0;
    u32 off[SAVE_NCHUNK + 1]; off[0] = SAVE_HDR;
    for (int i = 0; i < SAVE_NCHUNK; i++) { off[i + 1] = off[i] + rd32(d + 4 + 4 * i); if (off[i + 1] > n) return 0; }
    for (int s = 0; s < NSLOT; s++)
        for (int g = 0; g < NGROUP; g++) {
            u32 idx = GROUP_BASE[g] + s;
            if (!cb_set(&sets[s].g[g], d + off[idx], off[idx + 1] - off[idx])) return 0;
        }
    return 1;
}

/* bank file: "IMYB" u32 ver u32 slot  then NGROUP x { u32 group u32 len bytes } */
INL int bank_deserialize(u32 slot, const u8 *d, u32 n, HeroSet *out);
INL void bank_path(char *p, u32 cap, u32 slot) { p[0] = 0; scat(p, cap, G.dir); scat(p, cap, BANK_PREFIX); scat(p, cap, SLOT_NAME[slot]); scat(p, cap, ".bin"); }
/* (1.13: the imyala_<hero>.bin name of 1.10 and earlier is no longer read -
 * those files predate the campaign window and would only ever hold a stale
 * hero.  sync-lobby.bat still folds one by hand if it is wanted.) */
INL void bank_load(void)
{
    if (G.bank_loaded) return;
    G.bank_loaded = 1; ensure_dir(); if (!G.dir[0]) return;
    for (u32 s = 0; s < NSLOT; s++) {
        char p[400]; bank_path(p, sizeof p, s);
        u32 n = 0; u8 *d = read_whole(p, &n);
        if (!d) continue;
        int ok = bank_deserialize(s, d, n, &G.bank[s]);
        xfree(d);
        if (!ok) hs_free(&G.bank[s]);
        G.bank_ok[s] = (u8)ok;
        if (!ok) continue;
        if (!file_time(p, &G.bank_time[s])) { G.bank_ok[s] = 0; hs_free(&G.bank[s]); continue; }
        u32 l = 0, x = 0; rec_level(&G.bank[s].g[GROUP_RECORD], &l, &x);
        char t[200]; t[0] = 0; scat(t, sizeof t, "[byoh] bank "); scat(t, sizeof t, SLOT_NAME[s]); scat(t, sizeof t, " loaded, level "); scat_u(t, sizeof t, l);
        scat(t, sizeof t, G.bank_legacy[s] ? " (pre-1.13, no campaign: kept but never folded by itself - sync-lobby.bat folds it, or delete it)" : " (1.13, tied to the save it left from)"); log_line(t);
    }
}
INL u8 *bank_serialize(u32 slot, const HeroSet *h, u32 *outlen)
{
    u32 n = 20; for (int g = 0; g < NGROUP; g++) n += 8 + h->g[g].total;
    u8 *d = xalloc(n); if (!d) { *outlen = 0; return 0; }
    wr32(d, 0x42594d49u); wr32(d + 4, BANK_VER); wr32(d + 8, slot);
    /* 1.13: the last-write time of the save this hero was sent from */
    wr32(d + 12, G.c_src_ok ? G.c_src_time.dwLowDateTime : 0); wr32(d + 16, G.c_src_ok ? G.c_src_time.dwHighDateTime : 0);
    u32 q = 20;
    for (int g = 0; g < NGROUP; g++) { wr32(d + q, GROUP_BASE[g]); wr32(d + q + 4, h->g[g].total); q += 8; if (h->g[g].total) memcpy(d + q, h->g[g].data, h->g[g].total); q += h->g[g].total; }
    *outlen = n; return d;
}
INL int bank_deserialize(u32 slot, const u8 *d, u32 n, HeroSet *out)
{
    int ok = n >= 12 && rd32(d) == 0x42594d49u && rd32(d + 8) == slot;
    u32 ver = ok ? rd32(d + 4) : 0;
    if (ver != 1 && ver != 2 && ver != BANK_VER) return 0;
    u32 q = 12;
    G.bank_legacy[slot] = 1; G.bank_src[slot].dwLowDateTime = G.bank_src[slot].dwHighDateTime = 0;
    if (ver == BANK_VER) {
        if (n < 20) return 0;
        G.bank_src[slot].dwLowDateTime = rd32(d + 12); G.bank_src[slot].dwHighDateTime = rd32(d + 16); q = 20;
        /* a bank written without a known source save (never in practice) has no window either */
        G.bank_legacy[slot] = (G.bank_src[slot].dwLowDateTime | G.bank_src[slot].dwHighDateTime) == 0;
    }
    /* groups are tagged by chunk base, so a v1 bank (written without the
     * whole-player group) is read by tag: whatever is absent stays !done */
    for (int g = 0; g < NGROUP; g++) cb_free(&out->g[g]);
    while (ok && q + 8 <= n) {
        u32 grp = rd32(d + q), len = rd32(d + q + 4); q += 8;
        if (q + len > n) { ok = 0; break; }
        int gi = -1;
        for (int g = 0; g < NGROUP; g++) if (GROUP_BASE[g] == grp) { gi = g; break; }
        if (gi < 0) { ok = 0; break; }
        ok = cb_set(&out->g[gi], d + q, len); q += len;
    }
    return ok && hs_complete(out);
}
INL void bank_store(u32 slot, const HeroSet *h)
{
    ensure_dir(); if (!G.dir[0]) return;
    u32 n = 0; u8 *d = bank_serialize(slot, h, &n); if (!d) return;
    char p[400]; bank_path(p, sizeof p, slot);
    int ok = write_whole(p, d, n);
    xfree(d);
    /* refresh the in-memory bank */
    hs_free(&G.bank[slot]);
    for (int g = 0; g < NGROUP; g++) { if (h->g[g].done) cb_set(&G.bank[slot].g[g], h->g[g].data, h->g[g].total); else cb_free(&G.bank[slot].g[g]); }
    G.bank_ok[slot] = 1; G.bank_loaded = 1;
    G.bank_src[slot] = G.c_src_time; G.bank_legacy[slot] = !G.c_src_ok;
    if (!file_time(p, &G.bank_time[slot])) G.bank_ok[slot] = 0;
    u32 l = 0, x = 0; rec_level(&G.bank[slot].g[GROUP_RECORD], &l, &x);
    char t[200]; t[0] = 0; scat(t, sizeof t, ok ? "[byoh] banked " : "[byoh] FAILED to bank "); scat(t, sizeof t, SLOT_NAME[slot]);
    scat(t, sizeof t, " level "); scat_u(t, sizeof t, l); scat(t, sizeof t, " -> "); scat(t, sizeof t, file_name(p));
    scat(t, sizeof t, G.c_src_ok ? " (for the campaign it came from)" : " (source save unknown: not folded by itself)"); log_line(t);
}

/* ------------------------------------------------------------- messages */
INL void *netmgr(void) { return *(void**)PTR(E.netmgr_ptr); }

/* Breadcrumb: one flushed line, so the LAST line in the log after a crash
 * names the exact sub-step that faulted.  Each open/write/close flushes. */
INL void crumb(const char *s) { char t[160]; t[0] = 0; scat(t, sizeof t, "[byoh] . "); scat(t, sizeof t, s); log_line(t); }
INL void crumb_p(const char *s, void *p)
{
    char t[160]; t[0] = 0; scat(t, sizeof t, "[byoh] . "); scat(t, sizeof t, s);
    scat(t, sizeof t, " 0x"); u64 v = (u64)p;
    for (int i = 60; i >= 0; i -= 4) { u8 nib = (v >> i) & 0xf; char c = (char)(nib < 10 ? '0' + nib : 'a' + nib - 10); char one[2] = { c, 0 }; scat(t, sizeof t, one); }
    log_line(t);
}

/* GetPlayerByUserId, the SAME accessor SendTo uses (vtable slot 0x1e0), and
 * the connection object it then dereferences at +0x20.  We resolve both
 * ourselves BEFORE calling SendTo, because SendTo does not null-check the
 * connection - if we send before the peer link is built it faults. */
typedef void *(*NmGetPlayer)(void *nm, i32 id);
INL void *nm_get_player(void *nm, i32 id) { return ((NmGetPlayer)VCALL(nm, 0x1e0))(nm, id); }
INL int peer_ready(void *nm, i32 id)
{
    void *pl = nm_get_player(nm, id);
    if (!pl) return 0;
    void *conn = *(void**)((u8*)pl + 0x20);
    return conn != 0;
}

/* Build a message on the stack, fill the stream with a piece, send it.
 * Heavily bread-crumbed for the first live diagnostic round. */
INL void send_piece(i32 to, u8 kind, u8 slot, u8 group, u32 total, u32 offset, const u8 *data, u16 len)
{
    void *nm = netmgr(); if (!nm || G.type_id <= 0) return;
    if (G.nosend) { crumb("send: suppressed (byoh_nosend.txt)"); return; }
    /* never hand SendTo a peer whose connection is not up yet */
    if (!peer_ready(nm, to)) { crumb("send: peer not ready, skipped"); return; }
    crumb("send: constructing message");
    HeroMsg m; memset(&m, 0, sizeof m);
    FN(MsgBaseCtor, E.msg_base_ctor)(&m);
    m.vt = G.vtable;
    m.to = -1; m.from = -1;
    m.prop.vt = PTR(E.streamprop_vtable); m.prop.owner = &m; m.prop.flags = 1;
    crumb("send: stream ctor");
    FN(StreamCtor, E.stream_ctor)(&m.prop.s);
    u8 hdr[PIECE_HDR];
    hdr[0] = 'I'; hdr[1] = 'M'; hdr[2] = 'Y'; hdr[3] = 'H';
    hdr[4] = kind; hdr[5] = slot; hdr[6] = group; hdr[7] = (u8)E.proto;
    wr32(hdr + 8, total); wr32(hdr + 12, offset); wr16(hdr + 16, len); wr16(hdr + 18, 0);
    BitsFn wb = FN(BitsFn, E.write_bits);
    crumb("send: writing header bits");
    for (int i = 0; i < PIECE_HDR; i++) wb(&m.prop.s, &hdr[i], 8, 1, 0);
    for (u32 i = 0; i < len; i++) { u8 b = data[i]; wb(&m.prop.s, &b, 8, 1, 0); }
    /* Log exactly what SendTo will reach: the connection object and the
     * function pointer at its vtable+0xb0 (SendTo tail-jumps there).  If the
     * game still faults, the last crumb tells us whether resolution or the
     * engine's own serialise is at fault. */
    {
        void *pl = nm_get_player(nm, to);
        void *conn = pl ? *(void**)((u8*)pl + 0x20) : 0;
        void *cvt = conn ? *(void**)conn : 0;
        void *target = cvt ? *(void**)((u8*)cvt + 0xb0) : 0;
        crumb_p("send: connection", conn);
        crumb_p("send: conn.vtable[0xb0] target", target);
    }
    crumb("send: calling SendTo (this is the serialise point)");
    ((NmSend)VCALL(nm, NM_SEND_TO))(nm, &m, to);
    crumb("send: SendTo returned");
    FN(StreamDtor, E.stream_dtor)(&m.prop.s);
    crumb("send: done");
}

INL void send_set(i32 to, u8 kind, u8 slot, const HeroSet *h)
{
    u32 piece = E.piece_bytes ? E.piece_bytes : 512;
    for (u8 g = 0; g < NGROUP; g++) {
        const ChunkBuf *c = &h->g[g];
        if (!c->done) continue;
        u8 base = GROUP_BASE[g];   /* the wire carries the chunk base, never the table index */
        if (c->total == 0) { send_piece(to, kind, slot, base, 0, 0, 0, 0); continue; }
        for (u32 off = 0; off < c->total; off += piece) {
            u32 n = c->total - off; if (n > piece) n = piece;
            send_piece(to, kind, slot, base, c->total, off, c->data + off, (u16)n);
        }
    }
}

INL Pending *pend_find(i32 user, int make)
{
    for (int i = 0; i < MAXUSER; i++) if (G.pend[i].user == user) return &G.pend[i];
    if (!make) return 0;
    for (int i = 0; i < MAXUSER; i++) if (G.pend[i].user == -1) { G.pend[i].user = user; return &G.pend[i]; }
    return 0;
}

INL int accept_piece(HeroSet *h, u8 group, u32 total, u32 offset, const u8 *data, u16 len)
{
    if (group >= NGROUP || total > MAX_CHUNK || offset + len > total) return 0;
    ChunkBuf *c = &h->g[group];
    if (c->done || c->total != total || !c->data) {       /* first piece (or a restart) */
        cb_free(c);
        c->total = total; c->got = 0;
        if (total) { c->data = xalloc(total); if (!c->data) return 0; }
    }
    if (len) memcpy(c->data + offset, data, len);
    c->got += len;
    if (c->got >= total) { c->done = 1; return 2; }
    return 1;
}

/* the client's own heroes (1.13): the newest save of the campaign the player
 * last loaded (byoh_campaign.txt), else simply the newest save; plus the
 * bank on top when it belongs to that very save and is further along. */
INL int client_collect(HeroSet sets[NSLOT])
{
    memset(sets, 0, sizeof(HeroSet) * NSLOT);
    bank_load();
    char path[400]; int have = 0, found;
    FILETIME named, written, when; char mname[260];
    G.c_src_ok = 0;
    if (campaign_marker(&named, &written, mname, sizeof mname)) {
        /* the marked save, or any checkpoint written since it was loaded
         * (only the campaign being played can have written one) */
        found = newest_save_since(path, sizeof path, &written, &when);
        if (!found) { path[0] = 0; scat(path, sizeof path, G.dir); scat(path, sizeof path, mname); when = named; found = 1; }
        logf2("client: campaign ", mname);
    } else {
        found = newest_save_since(path, sizeof path, 0, &when);
        if (found) log_line("[byoh] client: no byoh_campaign.txt yet (play any save once to set it) - using the newest save");
    }
    if (found) {
        u32 n = 0; u8 *d = read_whole(path, &n);
        if (d) { have = save_to_sets(d, n, sets); xfree(d); }
        logf2(have ? "client: read " : "client: could not parse ", file_name(path));
        if (have) { G.c_src_time = when; G.c_src_ok = 1; }
    } else log_line("[byoh] client: no .sav found");
    for (u32 s = 0; s < NSLOT; s++) {
        if (!G.bank_ok[s]) continue;
        u32 bl, bx, sl = 0, sx = 0;
        if (!rec_level(&G.bank[s].g[GROUP_RECORD], &bl, &bx)) continue;
        if (G.bank_legacy[s]) { logf2("client: ignoring the pre-1.13 bank for ", SLOT_NAME[s]); continue; }
        if (!have || !G.c_src_ok) { logf2("client: no save to tie the bank to, bank not used for ", SLOT_NAME[s]); continue; }
        if (!bank_applies(s, &G.c_src_time)) { logf2("client: bank belongs to another campaign, not used for ", SLOT_NAME[s]); continue; }
        int use_bank = !rec_level(&sets[s].g[GROUP_RECORD], &sl, &sx) || further(bl, bx, sl, sx);
        if (use_bank) {
            for (int g = 0; g < NGROUP; g++)
                if (G.bank[s].g[g].done) cb_set(&sets[s].g[g], G.bank[s].g[g].data, G.bank[s].g[g].total);
            logf2("client: bank is newer for ", SLOT_NAME[s]);
        }
    }
    for (int s = 0; s < NSLOT; s++) if (hs_complete(&sets[s])) return 1;
    return 0;
}

/* Read byoh_hero.txt (in the save folder): the hero this player controls in
 * co-op, so the host substitutes only that one and leaves the AI companion as
 * its own.  Accepts a name (farin/eradan/andriel) or a digit (0/1/2).  Absent
 * or unrecognised -> -1 (host falls back to the old substitute-any behaviour). */
INL void client_read_primary(void)
{
    if (G.c_primary_read) return;
    G.c_primary_read = 1;
    G.c_primary = -1;
    ensure_dir(); if (!G.dir[0]) return;
    char mk[400]; mk[0] = 0; scat(mk, sizeof mk, G.dir); scat(mk, sizeof mk, "byoh_hero.txt");
    u32 n = 0; u8 *d = read_whole(mk, &n);
    if (!d) return;
    /* first non-space token */
    u32 i = 0; while (i < n && (d[i] == ' ' || d[i] == '\t' || d[i] == '\r' || d[i] == '\n')) i++;
    if (i < n && d[i] >= '0' && d[i] <= '2') G.c_primary = d[i] - '0';
    else for (int s = 0; s < NSLOT; s++) {
        u32 k = 0; while (SLOT_NAME[s][k] && i + k < n) {
            u8 a = d[i + k], b = (u8)SLOT_NAME[s][k];
            if (a >= 'A' && a <= 'Z') a += 32;
            if (a != b) break; k++;
        }
        if (!SLOT_NAME[s][k]) { G.c_primary = s; break; }
    }
    xfree(d);
    if (G.c_primary >= 0) logf2("client: byoh_hero.txt -> you control ", SLOT_NAME[G.c_primary]);
    else log_line("[byoh] client: byoh_hero.txt unrecognised (want farin/eradan/andriel)");
}

INL void client_send_heroes(void)
{
    HeroSet sets[NSLOT];
    if (!client_collect(sets)) { log_line("[byoh] client: nothing to send (no save, no bank)"); return; }
    client_read_primary();
    if (G.c_primary >= 0) send_piece(G.c_host, K_PRIMARY, (u8)G.c_primary, 0, 0, 0, 0, 0);
    for (u8 s = 0; s < NSLOT; s++) {
        if (!hs_complete(&sets[s])) continue;
        u32 l = 0, x = 0;
        if (!rec_level(&sets[s].g[GROUP_RECORD], &l, &x)) { logf2("client: skipping malformed record for ", SLOT_NAME[s]); continue; }
        send_set(G.c_host, K_HERO, s, &sets[s]);
        char t[200]; t[0] = 0; scat(t, sizeof t, "[byoh] client: sent "); scat(t, sizeof t, SLOT_NAME[s]); scat(t, sizeof t, " level "); scat_u(t, sizeof t, l); scat(t, sizeof t, " to host "); scat_i(t, sizeof t, G.c_host); log_line(t);
    }
    for (int s = 0; s < NSLOT; s++) hs_free(&sets[s]);
}


/* ------------------------------------------------------ chat names (1.10) */
/* The chat line is "<name>: <text>", and the engine builds <name> itself in
 * GetPlayerDisplayName(out, handle): swprintf(L"Player%d", user id) - the
 * network user id the host handed out (or the local player index in solo).
 * It never asks Steam, EOS or anyone; that is why chat says Player1.
 *
 * 1.10 detours that function (stub_name): the player handle is read BEFORE
 * the engine runs it (the engine releases the handle on its way out), the
 * engine builds its string as ever, and if we know a name for that user the
 * string is swapped for it - same allocator, same {ptr, len+1} shape, so the
 * caller frees it exactly as before.  The names travel over BYOH's own
 * message (K_NAME): each player sends its own at the hello, the host keeps
 * them by user id and passes them on to every other guest.  Where a name
 * comes from, in order:  byoh_name.txt in the save folder (any text you
 * like - this is the Epic / GOG / offline route), else the Steam persona
 * name through the game's own ISteamFriends fetcher, else nothing and chat
 * keeps the game's PlayerN for that player.                                */
INL void names_clear(void) { for (int i = 0; i < MAXUSER; i++) { G.names[i].uid = -1; G.names[i].len = 0; } }

/* copy printable bytes only (UTF-8 continuation bytes are >= 0x80 and pass),
 * drop control characters, trim spaces at both ends, cap at NAME_MAX */
static __attribute__((noinline)) u32 name_clean(char *dst, const u8 *src, u32 n)
{
    u32 o = 0;
    for (u32 i = 0; i < n && o < NAME_MAX; i++) {
        u8 c = src[i];
        if (c < 0x20 || c == 0x7f) { if (c == '\r' || c == '\n') break; continue; }   /* first line only */
        dst[o++] = (char)c;
    }
    while (o && dst[o - 1] == ' ') o--;
    u32 lead = 0; while (lead < o && dst[lead] == ' ') lead++;
    if (lead) { for (u32 i = lead; i < o; i++) dst[i - lead] = dst[i]; o -= lead; }
    /* never end inside a multi-byte sequence (the cap may have cut one) */
    while (o && (u8)dst[o - 1] >= 0x80) {
        u32 k = o - 1; while (k && ((u8)dst[k] & 0xc0) == 0x80) k--;
        u8 lb = (u8)dst[k]; u32 need = (lb >= 0xf0) ? 4 : (lb >= 0xe0) ? 3 : (lb >= 0xc0) ? 2 : 1;
        if (o - k == need) break;
        o = k;
    }
    return o;
}
INL const char *name_find(i32 uid, u8 *len)
{
    for (int i = 0; i < MAXUSER; i++) if (G.names[i].uid == uid && G.names[i].len) { *len = G.names[i].len; return G.names[i].utf8; }
    *len = 0; return 0;
}
static __attribute__((noinline)) void name_set(i32 uid, const u8 *d, u32 n)
{
    if (uid < 0) return;
    int at = -1;
    for (int i = 0; i < MAXUSER; i++) if (G.names[i].uid == uid) { at = i; break; }
    if (at < 0) for (int i = 0; i < MAXUSER; i++) if (G.names[i].uid == -1) { at = i; break; }
    if (at < 0) return;
    G.names[at].uid = uid;
    G.names[at].len = (u8)name_clean(G.names[at].utf8, d, n);
}

typedef void (*SteamFriendsFn)(void **out);
typedef const char *(*PersonaNameFn)(void *self);
/* our own name: byoh_name.txt first, then the Steam persona name */
static __attribute__((noinline)) void local_name(void)
{
    if (G.my_read) return;
    G.my_read = 1; G.my_len = 0;
    const char *src = 0;
    ensure_dir();
    if (G.dir[0]) {
        char mk[400]; mk[0] = 0; scat(mk, sizeof mk, G.dir); scat(mk, sizeof mk, "byoh_name.txt");
        u32 n = 0; u8 *d = read_whole(mk, &n);
        if (d) {
            u32 i = 0; if (n >= 3 && d[0] == 0xef && d[1] == 0xbb && d[2] == 0xbf) i = 3;   /* UTF-8 BOM */
            G.my_len = (u8)name_clean(G.my_name, d + i, n - i);
            xfree(d);
            if (G.my_len) src = "byoh_name.txt";
        }
    }
    if (!G.my_len && E.steam_friends) {
        void *fr = 0;
        FN(SteamFriendsFn, E.steam_friends)(&fr);
        if (fr && *(void**)fr) {
            const char *p = ((PersonaNameFn)VCALL(fr, 0))(fr);   /* ISteamFriends::GetPersonaName, slot 0 */
            if (p) G.my_len = (u8)name_clean(G.my_name, (const u8*)p, slen(p));
            if (G.my_len) src = "Steam";
        }
    }
    if (G.my_len) logf_i(src[0] == 'S' ? "chat name: Steam persona name, bytes " : "chat name: byoh_name.txt, bytes ", G.my_len);
    else log_line("[byoh] chat name: none (no byoh_name.txt, Steam gave no name) - chat keeps the game's PlayerN for you");
}
/* send the name we hold for `uid` (our own, or a guest's) to `to` */
static __attribute__((noinline)) void send_name_of(i32 to, i32 uid)
{
    void *nm = netmgr(); if (!nm) return;
    const char *p; u8 len;
    if (uid == nm_int(nm, NM_LOCAL_ID)) { local_name(); p = G.my_name; len = G.my_len; }
    else p = name_find(uid, &len);
    if (!p || !len) return;
    send_piece(to, K_NAME, 0, 0, (u32)uid, 0, (const u8*)p, len);
}

/* UTF-8 -> UTF-16; returns code units written (cap), bad bytes are skipped */
static __attribute__((noinline)) u32 utf8_to_utf16(u16 *w, u32 cap, const char *s, u32 n)
{
    u32 i = 0, o = 0;
    while (i < n && o < cap) {
        u8 c = (u8)s[i];
        u32 cp, len;
        if (c < 0x80) { cp = c; len = 1; }
        else if ((c & 0xe0) == 0xc0) { cp = c & 0x1f; len = 2; }
        else if ((c & 0xf0) == 0xe0) { cp = c & 0x0f; len = 3; }
        else if ((c & 0xf8) == 0xf0) { cp = c & 0x07; len = 4; }
        else { i++; continue; }
        if (i + len > n) break;
        int ok = 1;
        for (u32 k = 1; k < len; k++) { u8 d = (u8)s[i + k]; if ((d & 0xc0) != 0x80) { ok = 0; break; } cp = (cp << 6) | (d & 0x3f); }
        if (!ok) { i++; continue; }
        i += len;
        if (cp >= 0xd800 && cp <= 0xdfff) continue;
        if (cp < 0x10000) w[o++] = (u16)cp;
        else if (cp <= 0x10ffff && o + 1 < cap) { cp -= 0x10000; w[o++] = (u16)(0xd800 | (cp >> 10)); w[o++] = (u16)(0xdc00 | (cp & 0x3ff)); }
    }
    return o;
}

/* GetPlayerDisplayName entry, BEFORE the engine runs: the handle resolves to
 * the player object whose +0x1c is the network user id (-1 = a local player
 * with no session).  Returns that id, or NAME_KEY_NONE when the handle is
 * not one we can read (the engine then prints "Unknown" and we leave it). */
i32 byoh_name_pre(void *out, void *handle)
{
    (void)out;
    if (!G.inited || !handle || !E.name_table_ptr || !E.name_invalid) return NAME_KEY_NONE;
    u32 id = *(u32*)handle;
    if (id == *(u32*)PTR(E.name_invalid)) return NAME_KEY_NONE;
    u8 *tab = *(u8**)PTR(E.name_table_ptr); if (!tab) return NAME_KEY_NONE;
    u8 *obj = *(u8**)(tab + (u64)id * 16); if (!obj) return NAME_KEY_NONE;
    i32 uid = *(i32*)(obj + 0x1c);
    return uid == NAME_KEY_NONE ? -2 : uid;
}

/* GetPlayerDisplayName exit: out = {u16 *ptr @0, u32 len+1 @8}, the engine's
 * "PlayerN".  Swap it for the name we know, if any. */
void byoh_name_post(void *out, i32 key)
{
    if (key == NAME_KEY_NONE || !out || !G.inited) return;
    void *nm = netmgr();
    i32 lid = nm ? nm_int(nm, NM_LOCAL_ID) : -1;
    const char *p; u8 len;
    if (key == -1 || (nm && key == lid)) { local_name(); p = G.my_name; len = G.my_len; }
    else p = name_find(key, &len);
    if (!p || !len) return;
    u16 w[NAME_MAX + 1];
    u32 n = utf8_to_utf16(w, NAME_MAX, p, len);
    if (!n) return;
    u16 *buf = xalloc((u64)(n + 1) * 2); if (!buf) return;
    memcpy(buf, w, n * 2); buf[n] = 0;
    u16 *old = *(u16**)out;
    *(u16**)out = buf;
    *(u32*)((u8*)out + 8) = n + 1;
    xfree(old);
    if (!G.name_logged) { G.name_logged = 1; log_line("[byoh] chat: showing player names instead of PlayerN"); }
}

/* ------------------------------------------------------- message class */
static void *msg_desc(void *self) { (void)self; return &G.desc; }
static void  msg_bind(void *self) { HeroMsg *m = self; m->prop.owner = m; }
static i32   msg_get_type(void *self) { (void)self; return G.type_id; }
static void  msg_set_type(void *self, i32 id) { (void)self; G.type_id = id; }
static const char *msg_name(void *self) { (void)self; return "ImyalaHeroMsg"; }
static void *msg_dtor(void *self, u32 flags)
{
    HeroMsg *m = self;
    FN(StreamDtor, E.stream_dtor)(&m->prop.s);
    if (flags & 1) xfree(m);
    return self;
}

static void msg_handle(void *self)
{
    HeroMsg *m = self;
    void *nm = netmgr(); if (!nm) return;
    Stream *s = &m->prop.s;
    BitsFn rb = FN(BitsFn, E.read_bits);
    ((StSet)VCALL(s, ST_SETPOS))(s, 0);
    u32 avail = s->bits;
    if (avail < PIECE_HDR * 8) return;
    u8 hdr[PIECE_HDR];
    for (int i = 0; i < PIECE_HDR; i++) rb(s, &hdr[i], 8, 1, 0);
    if (hdr[0] != 'I' || hdr[1] != 'M' || hdr[2] != 'Y' || hdr[3] != 'H') return;
    u8 kind = hdr[4], slot = hdr[5], gbase = hdr[6], proto = hdr[7];
    if (proto != PROTO) {
        static u8 warned; if (!warned) { warned = 1; logf_ii("peer runs protocol ", proto, " but this build is ", PROTO); log_line("[byoh] both players must run the same version - ignoring their messages"); }
        return;
    }
    /* group arrives as a chunk base; map it to our table index */
    u8 group = 0xff; for (u8 g = 0; g < NGROUP; g++) if (GROUP_BASE[g] == gbase) { group = g; break; }
    u32 total = rd32(hdr + 8), offset = rd32(hdr + 12); u16 len = rd16(hdr + 16);
    if ((u32)len * 8 + PIECE_HDR * 8 > avail) return;
    static u8 data[2048];
    if (len > sizeof data) return;
    for (u32 i = 0; i < len; i++) rb(s, &data[i], 8, 1, 0);
    i32 from = m->from;
    int host = nm_int(nm, NM_IS_HOST);

    if (kind == K_HELLO_C && host) {
        Pending *p = pend_find(from, 1);
        if (p) pend_free(p), p->user = from;
        logf_i("host: hello from user ", from);
        if (lobby_slot_of(from) >= 0) logf2("host: the lobby already says this user plays ", SLOT_NAME[lobby_slot_of(from)]);
        send_piece(from, K_HELLO_H, 0, 0, 0, 0, 0, 0);
        send_name_of(from, nm_int(nm, NM_LOCAL_ID));          /* 1.10: and this is what to call me in chat */
    } else if (kind == K_PRIMARY && host) {
        if (slot >= NSLOT) return;
        Pending *p = pend_find(from, 1); if (!p) return;
        p->primary = slot;
        logf_ii("host: user ", from, " controls slot ", slot);
        if (lobby_slot_of(from) >= 0 && lobby_slot_of(from) != slot)
            logf_i("host: the lobby says otherwise and wins, slot ", lobby_slot_of(from));
        slot = (u8)effective_primary(p);
        /* if we already lent out a slot this client does NOT control (an AI
         * companion), take it back now: restore the host's own hero there. */
        for (u32 s = 0; s < NSLOT; s++)
            if ((i32)s != slot && p->owns[s]) {
                if (G.host_saved[s]) sd_write_quiet(s, &G.host_orig[s]);
                p->owns[s] = 0; p->applied[s] = 0;
                logf_i("host: returned AI companion slot to its own hero, slot ", s);
            }
    } else if (kind == K_HELLO_H && !host) {
        if (G.c_state == 1) {
            logf_i("client: host runs the mod, sending heroes to user ", from);
            G.c_host = from; G.c_state = 2;
            send_name_of(from, nm_int(nm, NM_LOCAL_ID));      /* 1.10: our chat name goes first, it is one small message */
            client_send_heroes();
        }
    } else if (kind == K_HERO && host) {
        if (slot >= NSLOT) return;
        Pending *p = pend_find(from, 1); if (!p) return;
        int r = accept_piece(&p->slot[slot], group, total, offset, data, len);
        if (r == 2 && hs_complete(&p->slot[slot])) {
            u32 l = 0, x = 0; rec_level(&p->slot[slot].g[GROUP_RECORD], &l, &x);
            p->applied[slot] = 0;
            char t[200]; t[0] = 0; scat(t, sizeof t, "[byoh] host: received "); scat(t, sizeof t, SLOT_NAME[slot]); scat(t, sizeof t, " level "); scat_u(t, sizeof t, l); scat(t, sizeof t, " from user "); scat_i(t, sizeof t, from); log_line(t);
        }
    } else if (kind == K_BACK && !host) {
        if (slot >= NSLOT) return;
        int r = accept_piece(&G.back[slot], group, total, offset, data, len);
        if (r == 2 && hs_complete(&G.back[slot])) {
            bank_store(slot, &G.back[slot]);
            hs_free(&G.back[slot]);
        }
    } else if (kind == K_SYNC && host) {
        logf_i("host: sync requested by user ", from);
        void *mgr = FN(CpMgrFn, E.checkpoint_mgr)();
        if (mgr) FN(ReqSaveFn, E.request_save)(mgr);
    } else if (kind == K_NAME) {
        /* 1.10.  A guest names only itself (the host trusts the sender id, not
         * the payload's); the host names anyone (total = that user's id). */
        if (host) {
            name_set(from, data, len);
            logf_i("host: chat name received from user ", from);
            for (int i = 0; i < MAXUSER; i++) {
                i32 other = G.pend[i].user;
                if (other < 0 || other == from) continue;
                send_name_of(other, from);       /* the newcomer's name to every other guest */
                send_name_of(from, other);       /* and the other guests' names to the newcomer */
            }
        } else {
            i32 uid = (i32)total;
            if (uid < 0 || uid == nm_int(nm, NM_LOCAL_ID)) return;
            name_set(uid, data, len);
            logf_i("client: chat name received for user ", uid);
        }
    }
}

/* Called from the registration hook, right after the game registered its own
 * messages: append our prototype so its type id follows theirs. */
void byoh_register(void)
{
    if (G.inited) return;
    G.inited = 1;
    for (int i = 0; i < MAXUSER; i++) { G.pend[i].user = -1; G.pend[i].primary = -1; }
    G.c_primary = -1;
    names_clear(); lobby_clear();
    /* The sync key: GetKeyState only reflects keys that went through this
     * thread's message queue, and this engine reads the keyboard through raw
     * input, so it never saw F7.  GetAsyncKeyState reads the hardware state. */
    {
        void *u32m = IMP(GetModuleHandleA_t, E.iat_GetModuleHandleA)("user32.dll");
        if (u32m) G.async_key = (GetKeyState_t)IMP(GetProcAddress_t, E.iat_GetProcAddress)(u32m, "GetAsyncKeyState");
        log_line(G.async_key ? "[byoh] sync key: using GetAsyncKeyState" : "[byoh] sync key: GetAsyncKeyState not found, falling back to GetKeyState");
    }
    ensure_dir();
    /* runtime kill-switch: if byoh_nosend.txt sits in the save folder, we
     * register the message and hooks but never send - lets a crash be blamed
     * on registration/dispatch vs the send path without a new build. */
    if (G.dir[0]) {
        char mk[400]; mk[0] = 0; scat(mk, sizeof mk, G.dir); scat(mk, sizeof mk, "byoh_nosend.txt");
        u32 mn = 0; u8 *md = read_whole(mk, &mn);
        if (md) { G.nosend = 1; xfree(md); log_line("[byoh] byoh_nosend.txt present - sends suppressed (registration/dispatch test)"); }
    }
    /* Start from a full copy of the engine's base Message vtable, then
     * override only the slots we implement.  slots 0..10 are
     * dtor, 3 nops, hash, ClassDesc, BindFields, Handle, GetTypeId,
     * SetTypeId, GetName; slots 11..82 keep the engine defaults so the
     * network layer can call any of them without hitting garbage. */
    {
        void **base_vt = (void**)PTR(E.msg_vtable_base);
        for (u32 i = 0; i < MSG_VTABLE_SLOTS; i++) G.vtable[i] = base_vt[i];
    }
    G.vtable[0] = (void*)msg_dtor;
    G.vtable[5] = (void*)msg_desc;
    G.vtable[6] = (void*)msg_bind;
    G.vtable[7] = (void*)msg_handle;
    G.vtable[8] = (void*)msg_get_type;
    G.vtable[9] = (void*)msg_set_type;
    G.vtable[10] = (void*)msg_name;
    /* one field: the StreamProperty at +0x20, 0x40 bytes, element size 0x28 */
    G.desc.fields = &G.field; G.desc.bits = 0; G.desc.count = 0; G.desc.arrays = 0;
    FN(FieldCtor, E.field_ctor)(&G.field, &G.desc.bits, &G.desc.arrays, 0x28, 0x20, 0x40, 0, 1, 0, 0, 0);
    G.desc.count = 1;
    /* the prototype the dispatcher deserialises into */
    HeroMsg *m = FN(AllocFn, E.mem_new)(sizeof(HeroMsg));
    if (!m) return;
    memset(m, 0, sizeof *m);
    FN(MsgBaseCtor, E.msg_base_ctor)(m);
    m->vt = G.vtable; m->to = -1; m->from = -1;
    m->prop.vt = PTR(E.streamprop_vtable); m->prop.owner = m; m->prop.flags = 0;
    FN(StreamCtor, E.stream_ctor)(&m->prop.s);
    Vec *reg = (Vec*)PTR(E.msg_registry);
    u32 idx = reg->count;
    void *elem = m;
    FN(VecPush, E.vec_push)(reg, &elem);
    G.proto_msg = m;
    msg_set_type(m, (i32)idx + 1);
    logf_i("registered ImyalaHeroMsg as type ", G.type_id);
}

/* ------------------------------------------------------------ per frame */
void byoh_frame(void)
{
    if (!G.inited) return;
    void *nm = netmgr();
    if (!nm) return;
    int in_session = nm_int(nm, NM_IN_SESSION);
    if (!in_session) {
        if (G.c_state || G.session_seen) {
            log_line("[byoh] session over");
            G.c_state = 0; G.c_tries = 0; G.session_seen = 0;
            /* host: put our own heroes back into SaveData for every slot we
             * lent out, in case the game saves on leaving without a checkpoint
             * (a map reload may have re-lent the guest's copy just before). */
            for (int s = 0; s < NSLOT; s++) if (G.host_saved[s]) sd_write_quiet((u32)s, &G.host_orig[s]);
            for (int i = 0; i < MAXUSER; i++) pend_free(&G.pend[i]);
            for (int s = 0; s < NSLOT; s++) { hs_free(&G.back[s]); hs_free(&G.host_orig[s]); G.host_saved[s] = 0; }
            G.c_primary_read = 0;   /* re-read byoh_hero.txt next session in case it changed */
            names_clear(); G.my_read = 0; G.name_logged = 0;   /* 1.10: user ids are per session; byoh_name.txt may have changed */
            lobby_clear();                                      /* 1.11: so are the lobby picks */
            for (int i = 0; i < MAXUSER; i++) G.gate_logged[i] = 0;
            G.catchup_logged = 0; G.trace_n = 0;
        }
        return;
    }
    int host = nm_int(nm, NM_IS_HOST);
    if (host) { G.session_seen = 1; return; }
    i32 hid = nm_int(nm, NM_HOST_ID), lid = nm_int(nm, NM_LOCAL_ID);
    if (hid < 0 || lid < 0 || hid == lid) return;
    if (!G.session_seen) { G.session_seen = 1; logf_ii("client: joined, host user ", hid, " local ", lid); }
    /* keyboard: ask the host to save + sync our hero */
    short ks = G.async_key ? G.async_key((i32)E.sync_vk) : IMP(GetKeyState_t, E.iat_GetKeyState)((i32)E.sync_vk);
    u8 down = (ks & 0x8000) ? 1 : 0;
    if (down && !G.key_was && G.c_state == 2) { send_piece(hid, K_SYNC, 0, 0, 0, 0, 0, 0); log_line("[byoh] client: sync key pressed"); }
    G.key_was = down;
    if (G.c_state == 2) return;
    /* wait until the peer link to the host is actually built - the whole
     * point of the diagnostic round.  Only then attempt the hello. */
    if (!peer_ready(nm, hid)) return;
    if (G.c_state == 0 || (G.c_state == 1 && ++G.c_frames > 180)) {
        if (G.c_state == 1 && G.c_tries >= 20) return;
        G.c_state = 1; G.c_frames = 0; G.c_tries++; G.c_host = hid;
        crumb("frame: peer ready, about to hello");
        send_piece(hid, K_HELLO_C, 0, 0, 0, 0, 0, 0);
        logf_i("client: hello sent to host user ", hid);
    }
}

/* ------------------------------------------- after the host stored the party */
void byoh_after_store(void)
{
    if (!G.inited) return;
    void *nm = netmgr(); if (!nm) return;
    if (!nm_int(nm, NM_IN_SESSION) || !nm_int(nm, NM_IS_HOST)) return;
    /* StoreAll has just written the live party (including the client's hero in
     * the slots we lent out) into SaveData.  For each lent slot: read the
     * client's now-current hero out of SaveData, keep it as the client's
     * latest, ship it back to them, and re-arm substitution so a map reload
     * loads that latest copy rather than the host's hero.  THEN put the host's
     * own hero back into SaveData for those slots, so the disk save the engine
     * is about to write keeps the host's characters, not the client's.  The
     * host's own played hero is never a lent slot, so it saves normally. */
    for (int i = 0; i < MAXUSER; i++) {
        Pending *p = &G.pend[i];
        if (p->user < 0) continue;
        for (u32 s = 0; s < NSLOT; s++) {
            if (!p->owns[s]) continue;
            for (int g = 0; g < NGROUP; g++) {
                const u8 *b; u32 n = sd_bytes(GROUP_BASE[g] + s, &b);
                cb_set(&p->slot[s].g[g], b, n);
            }
            send_set(p->user, K_BACK, (u8)s, &p->slot[s]);
            u32 l = 0, x = 0; rec_level(&p->slot[s].g[GROUP_RECORD], &l, &x);
            char t[200]; t[0] = 0; scat(t, sizeof t, "[byoh] host: sent "); scat(t, sizeof t, SLOT_NAME[s]);
            scat(t, sizeof t, " level "); scat_u(t, sizeof t, l); scat(t, sizeof t, " back to user "); scat_i(t, sizeof t, p->user); log_line(t);
            p->applied[s] = 0;   /* a reload before the next checkpoint re-substitutes this latest copy */
        }
    }
    for (u32 s = 0; s < NSLOT; s++)
        if (G.host_saved[s]) sd_write_quiet(s, &G.host_orig[s]);
}

INL i32 slot_of_player(void *player);
/* ---------------------------------------------- the party-XP fence (1.8) */
/* Two engine paths level the HOST's own heroes to a guest's hero.  Both were
 * read out of the disassembly and both are stock behaviour that only shows
 * once a party holds heroes of different levels - which stock co-op never
 * does, and BYOH always does.
 *
 *  1. SaveStateMsg.  On every checkpoint the CLIENT serialises its local
 *     hero's persistent block (the group-15 chunk: every stat incl. XP, plus
 *     the inventory list) into a SaveStateMsg (CheckpointMgr event 4,
 *     0x1404657xx) and sends it to the host.  SaveStateMsg::Handle on the
 *     host (0x1404ca540 launch / 0x1404cae20 Patch 1) resolves the target
 *     entity with the FIRST LOCAL PLAYER iterator (0x1400edb20 over the
 *     local-player list 0x141c67ab8 - the same list GetNumLocalPlayers
 *     walks), i.e. the host's own controlled hero, and applies the block to
 *     it (0x140398610: writes every (stat,value) pair straight into the
 *     entity's stats, rebuilds its inventory from the message's item list).
 *     In stock co-op the client plays one of the host's own heroes at the
 *     same level with the same shared inventory, so nothing is visibly
 *     wrong; with a lent hero it hands the guest's level, XP and (foreign)
 *     item list to the host's hero.  The host's next checkpoint then stores
 *     that hero, and path 2 spreads it to the rest of the party.
 *     Fix: when the sender is a client whose own hero is lent, the handler
 *     is skipped (stub_savestate).  The host already simulates that hero
 *     itself, so the message carries nothing the host does not have.
 *
 *  2. XP catch-up.  SaveData::LoadAll (0x1404d3870 / 0x1404d4xxx) ends by
 *     raising every party member whose XP is below the party XP written in
 *     chunk 0 (taken from the first local player at StoreAll) up to it.
 *     That is how the stock game keeps all three heroes level.  Once path 1
 *     is closed the party XP is the host's own, so the host's spare hero is
 *     caught up to the HOST's level exactly as in solo; but a lent hero
 *     below the host's level would still be pulled up to it.  Fix: the
 *     catch-up's XP read (stub_catchup_xp) reports +infinity for a lent
 *     hero, so its "how far below" comes out negative and the loop leaves
 *     it alone.  Nothing else in the loop changes.                         */
INL int slot_is_lent(i32 slot)
{
    if (slot < 0 || slot >= NSLOT) return 0;
    for (int i = 0; i < MAXUSER; i++)
        if (G.pend[i].user >= 0 && G.pend[i].owns[slot]) return 1;
    return 0;
}
INL int hosting_now(void)
{
    void *nm = netmgr(); if (!nm) return 0;
    return nm_int(nm, NM_IN_SESSION) && nm_int(nm, NM_IS_HOST);
}

/* SaveStateMsg::Handle entry.  msg+0x18 is the sender's user id (the same
 * field StorePlayerMsg::Handle reads).  1 = swallow the message.          */
int byoh_savestate_gate(void *msg)
{
    if (!G.inited || !msg) return 0;
    if (!hosting_now()) return 0;
    i32 uid = *(i32*)((u8*)msg + 0x18);
    Pending *p = (uid >= 0) ? pend_find(uid, 0) : 0;
    if (!p) return 0;
    int lent = 0;
    for (int s = 0; s < NSLOT; s++) if (p->owns[s]) lent = 1;
    if (!lent) return 0;
    int i = (int)(p - G.pend);
    if (!G.gate_logged[i]) {
        G.gate_logged[i] = 1;
        logf_i("host: ignoring SaveStateMsg from user (own hero is lent, it would be written over the host's hero) ", uid);
    }
    return 1;
}

/* LoadAll's catch-up: the XP read for one party member.  Returns the real
 * value, or +inf for a hero on loan so the loop skips it.                 */
typedef float (*GetStatFn)(void *stats, u32 id);
float byoh_catchup_xp(void *stats, void *entity)
{
    float real = stats ? ((GetStatFn)VCALL(stats, 0x18))(stats, 0x3e) : 0.0f;
    if (!G.inited || !entity) return real;
    if (!hosting_now()) return real;
    i32 slot = slot_of_player(entity);
    if (!slot_is_lent(slot)) return real;
    if (!G.catchup_logged) {
        G.catchup_logged = 1;
        logf_i("host: XP catch-up skipped for lent hero, slot ", slot);
    }
    union { u32 u; float f; } inf; inf.u = 0x7f800000u;
    return inf.f;
}


/* ------------------------------------------- the spare-hero fence (1.9) */
/* 1.8 closed the two paths the disassembly showed.  The next two-machine
 * test still had the host's SPARE hero (the AI companion, never lent) jump
 * to the guest's level a few seconds after the join, so something else
 * levels a hero.  Every way a hero's level can change on the host is now
 * (a) LOGGED with the engine caller's address, so one more host log names
 * the path outright, and (b) FENCED: while a hero is on loan, no hero that
 * is NOT on loan may be pushed more than one level's worth of XP above the
 * rest of the host's own party in a single step.  Legitimate play never
 * does that - the game shares every XP award across the party - so the
 * fence only ever bites the bug.  Three entry points:
 *   AddXP(stats, entity, amount)         every XP award and the catch-up
 *   ApplyBlock(block, entity)            the group-15 persistent block:
 *                                        SaveStateMsg, LateJoinerMsg, LoadAll
 *   ApplyHeroRecord(save, entity)        the chunk 12+slot loader (trace)   */
#define FENCE_MARGIN_XP 1500.0f     /* more than any single honest award */
INL u32 lent_mask(void)
{
    u32 m = 0;
    for (int i = 0; i < MAXUSER; i++)
        if (G.pend[i].user >= 0)
            for (int s = 0; s < NSLOT; s++) if (G.pend[i].owns[s]) m |= 1u << s;
    return m;
}
/* the highest XP among the host's own (not lent) heroes, from the live
 * entities if the engine's party collector is reachable, else from the last
 * checkpoint's records in SaveData.  Returns 0 if nothing is known. */
INL float party_xp_ref(u32 lent)
{
    float best = 0.0f; int any = 0;
    for (u32 s = 0; s < NSLOT; s++) {
        if (lent & (1u << s)) continue;
        u32 l = 0, xb = 0;
        if (!sd_rec_level(s, &l, &xb)) continue;
        union { u32 u; float f; } x; x.u = xb;
        if (!any || x.f > best) best = x.f, any = 1;
    }
    return best;
}
typedef i32 (*GetLevelFn)(void *stats);
INL i32 stats_level(void *stats) { return stats ? ((GetLevelFn)VCALL(stats, 0xe8))(stats) : -1; }
INL float stats_xp(void *stats) { return stats ? ((GetStatFn)VCALL(stats, 0x18))(stats, 0x3e) : 0.0f; }
INL void trace_line(const char *what, i32 slot, i32 level, float xp, float amt, uptr caller, const char *verdict)
{
    char t[300]; t[0] = 0;
    scat(t, sizeof t, "[byoh] trace "); scat(t, sizeof t, what);
    scat(t, sizeof t, " hero="); scat(t, sizeof t, (slot >= 0 && slot < NSLOT) ? SLOT_NAME[slot] : "?");
    scat(t, sizeof t, " level="); scat_i(t, sizeof t, level);
    scat(t, sizeof t, " xp="); scat_i(t, sizeof t, (i32)xp);
    scat(t, sizeof t, " amount="); scat_i(t, sizeof t, (i32)amt);
    scat(t, sizeof t, " caller=0x"); { u32 r = (u32)(caller - BASE()); char h[9]; for (int i = 7; i >= 0; i--) { h[i] = "0123456789abcdef"[r & 15]; r >>= 4; } h[8] = 0; scat(t, sizeof t, h); }
    scat(t, sizeof t, " "); scat(t, sizeof t, verdict);
    log_line(t);
}

/* AddXP entry.  1 = swallow the award (the stub returns without awarding). */
int byoh_fence_addxp(void *stats, void *entity, float amount, uptr caller)
{
    if (!G.inited || !entity) return 0;
    if (!hosting_now()) return 0;
    u32 lent = lent_mask(); if (!lent) return 0;
    i32 slot = slot_of_player(entity);
    if (slot < 0) return 0;
    i32 level = stats_level(stats); float xp = stats_xp(stats);
    if (lent & (1u << slot)) {          /* the guest's own hero: anything goes */
        if (G.trace_n < 40 || amount >= 100.0f) { G.trace_n++; trace_line("addxp", slot, level, xp, amount, caller, "lent"); }
        return 0;
    }
    float ref = party_xp_ref(lent);
    int block = (amount >= FENCE_MARGIN_XP) || (ref > 0.0f && xp + amount > ref + FENCE_MARGIN_XP);
    if (block || G.trace_n < 40 || amount >= 100.0f) {
        G.trace_n++;
        trace_line("addxp", slot, level, xp, amount, caller, block ? "BLOCKED (would leap past the host's party)" : "ok");
    }
    return block;
}

/* --------------------------------------------- the reward giver (1.12) */
/* The friend's 1.10 host log named the spare-hero path: every few seconds
 * the engine's reward giver (0x1405dc5b0 [Patch 1]: entity, kind, name,
 * amount - a script "GiveItem" node behind it) hands the AI companion an XP
 * "item" whose amount is the LENT hero's whole XP total (39075 = Andriel's
 * XP, to the point), then posts the "<hero> gained a level" notice to the
 * owning player.  That is the game's own "keep the companions level with
 * the party" behaviour, which in stock co-op is invisible because every
 * hero is the host's; with a guest's hero in the party it is the bug.  The
 * 1.9 AddXP fence already swallowed the award (the level never moved), but
 * the giver still posted its notice every time - the popup.  1.12 fences
 * the giver itself with the same rule, so a blocked award never reaches
 * the pickup, the apply or the notice.  The AddXP fence stays as the
 * backstop for any other path.                                            */
int byoh_fence_give(void *entity, i32 kind, void *name, i32 amount)
{
    (void)name;
    if (kind != 0 || !G.inited || !entity) return 0;      /* kind 0 = XP; items, cash etc. pass */
    if (!hosting_now()) return 0;
    u32 lent = lent_mask(); if (!lent) return 0;
    i32 slot = slot_of_player(entity);
    if (slot < 0) return 0;
    void *stats = (u8*)entity + 0x5f20;
    i32 level = stats_level(stats); float xp = stats_xp(stats);
    float amt = (float)amount;
    if (lent & (1u << slot)) { if (G.trace_n < 40 || amt >= 100.0f) { G.trace_n++; trace_line("give-xp", slot, level, xp, amt, BASE(), "lent"); } return 0; }
    float ref = party_xp_ref(lent);
    int block = (amt >= FENCE_MARGIN_XP) || (ref > 0.0f && xp + amt > ref + FENCE_MARGIN_XP);
    if (block || G.trace_n < 40 || amt >= 100.0f) {
        G.trace_n++;
        trace_line("give-xp", slot, level, xp, amt, BASE(), block ? "BLOCKED at the source (no award, no popup)" : "ok");
    }
    return block;
}

/* ApplyBlock entry: block = the group-15 persistent block about to be written
 * into the entity's stats.  1 = skip the apply. */
int byoh_fence_apply(void *block, void *entity, uptr caller)
{
    if (!G.inited || !entity || !block) return 0;
    if (!hosting_now()) return 0;
    u32 lent = lent_mask(); if (!lent) return 0;
    i32 slot = slot_of_player(entity);
    if (slot < 0) return 0;
    /* the block's XP: (f32 value, u32 id) pairs at +0xf8, count at +0x108 */
    u8 *pairs = *(u8**)((u8*)block + 0xf8); u32 n = *(u32*)((u8*)block + 0x108);
    float bxp = -1.0f;
    if (pairs && n < 4096) for (u32 i = 0; i < n; i++) if (*(u32*)(pairs + i * 8 + 4) == 0x3e) { bxp = *(float*)(pairs + i * 8); break; }
    void *stats = (u8*)entity + 0x5f20;
    i32 level = stats_level(stats); float xp = stats_xp(stats);
    if (lent & (1u << slot)) { trace_line("apply-block", slot, level, xp, bxp, caller, "lent"); return 0; }
    float ref = party_xp_ref(lent);
    int block_it = (bxp >= 0.0f) && (ref > 0.0f) && (bxp > ref + FENCE_MARGIN_XP);
    trace_line("apply-block", slot, level, xp, bxp, caller, block_it ? "BLOCKED (block XP leaps past the host's party)" : "ok");
    return block_it;
}

/* ApplyHeroRecord entry: trace only (what SaveData holds for that slot). */
void byoh_trace_record(void *save, void *entity, uptr caller)
{
    (void)save;
    if (!G.inited || !entity) return;
    if (!hosting_now()) return;
    u32 lent = lent_mask(); if (!lent) return;
    i32 slot = slot_of_player(entity);
    if (slot < 0) return;
    u32 l = 0, xb = 0; sd_rec_level((u32)slot, &l, &xb);
    union { u32 u; float f; } x; x.u = xb;
    void *stats = (u8*)entity + 0x5f20;
    trace_line("hero-record", slot, stats_level(stats), stats_xp(stats), x.f, caller,
               (lent & (1u << slot)) ? "lent (chunk level applied)" : "host hero (chunk level applied)");
}

/* ----------------------------------------------------- the lobby (1.11) */
/* The one place the game itself says which hero a guest will play, BEFORE
 * anything is loaded: the Fellowship Lobby.  A guest's pick reaches the host
 * as ClientRequestLobbyStateChangeMsg - sender user id at +0x1c, the hero at
 * +0x58 as the lobby's own numbering (0 dwarf, 1 elf, 2 human, 3 none; the
 * engine's string->value map at 0x1403b7f40 [Patch 1]), +0x78 the lock-in
 * flag, +0x98 a third value, +0x38 the sender's player index.  The handler
 * (0x1404c9960 [Patch 1]) is entered through stub_lobby, which only READS
 * the message and lets the engine carry on; the host keeps the pick by user
 * id and prefers it over anything the client declares (byoh_hero.txt or
 * its own detection), because it is what the game will actually spawn.
 * Without it, 1.9/1.10 lent nothing to a guest who had no byoh_hero.txt -
 * the guest then played the host's own hero, at the host's level.        */
INL void lobby_clear(void) { for (int i = 0; i < MAXUSER; i++) { G.lobby[i].uid = -1; G.lobby[i].slot = -1; } }
INL i32 lobby_slot_of(i32 uid)
{
    if (uid < 0) return -1;
    for (int i = 0; i < MAXUSER; i++) if (G.lobby[i].uid == uid) return G.lobby[i].slot;
    return -1;
}
/* the hero a client will play: the lobby's word first, then what the client declared */
INL i32 effective_primary(const Pending *p)
{
    i32 l = lobby_slot_of(p->user);
    return l >= 0 ? l : p->primary;
}
void byoh_lobby_request(void *msg)
{
    if (!G.inited || !msg) return;
    if (!hosting_now()) return;
    i32 uid = *(i32*)((u8*)msg + 0x1c);
    i32 h = *(i32*)((u8*)msg + 0x58);
    if (uid < 0) return;
    i32 slot = (h == 0) ? 0 : (h == 2) ? 1 : (h == 1) ? 2 : -1;   /* lobby 0 dwarf / 1 elf / 2 human -> farin / eradan / andriel */
    int at = -1;
    for (int i = 0; i < MAXUSER; i++) if (G.lobby[i].uid == uid) { at = i; break; }
    if (at < 0) for (int i = 0; i < MAXUSER; i++) if (G.lobby[i].uid == -1) { at = i; break; }
    if (at < 0) return;
    if (G.lobby[at].uid == uid && G.lobby[at].slot == slot) return;      /* no change, no log */
    G.lobby[at].uid = uid; G.lobby[at].slot = slot;
    if (slot >= 0) logf_ii("host: lobby - user ", uid, " picked hero slot ", slot);
    else logf_ii("host: lobby - user ", uid, " has no hero (lobby value) ", h);
    if (slot >= 0) logf2("host: lobby hero is ", SLOT_NAME[slot]);
}

/* ------------------------------------------------ ChunkIndexForPlayer hook */
/* Called before the engine computes which chunk a player's data lives in.
 * player: the hero entity.  base: the chunk group (1, 5, 9, 12, ...).
 * ret: the caller - store functions are never a reason to substitute.      */
typedef void *(*EntVoid)(void*);
INL i32 slot_of_player(void *player)
{
    /* mirror of ChunkIndexForPlayer's class test: entity+0x20 -> +0x58 -> def name hash */
    u8 *e = player; if (!e) return -1;
    u8 *a = *(u8**)(e + 0x20); if (!a) return -1;
    u8 *b = *(u8**)(a + 0x58); if (!b) return -1;
    u8 *c = b + *(u32*)(b + 0x10); if (!c) return -1;
    u8 *d = *(u8**)c; if (!d) return -1;
    u8 *desc = ((EntVoid)VCALL(d, 0x48))(d); if (!desc) return -1;
    u32 h = *(u32*)(desc + 0x20);
    if (h == 0xacb5c0bb || h == 0xd8d588af) return 0;   /* dwarf  / dwarf_male       */
    if (h == 0xa562d5f5 || h == 0x4c0c572d) return 1;   /* human  / human_male_scout */
    if (h == 0xdcc4301f || h == 0xe72875f0) return 2;   /* elf    / elf_female_mage  */
    return -1;
}
INL i32 user_of_player(void *player)
{
    /* entity -> vtable[0x10]() -> player object, whose +0x18 is the user id */
    u8 *po = ((EntVoid)VCALL(player, 0x10))(player);
    if (!po) return -1;
    return *(i32*)(po + 0x18);
}
INL int is_store_caller(uptr ret)
{
    u32 rva = (u32)(ret - BASE());
    for (int i = 0; i < 10; i++) if (E.store_lo[i] && rva >= E.store_lo[i] && rva < E.store_hi[i]) return 1;
    return 0;
}

/* Fold the on-disk bank (the player's own hero, at its latest level from any
 * co-op session) into a SaveData slot when it is further along than what the
 * save currently holds.  Used for the player's own hero both when playing solo
 * and when hosting, so a hero that levelled up as a guest in someone else's
 * game carries that progress into the player's own campaign and their hosted
 * games alike. */
INL void fold_bank(u32 slot, const char *why)
{
    bank_load();
    campaign_scan();                 /* 1.13: which save is this? (also keeps byoh_campaign.txt current) */
    if (!G.bank_ok[slot]) return;
    u32 bl, bx, sl = 0, sx = 0;
    if (!rec_level(&G.bank[slot].g[GROUP_RECORD], &bl, &bx)) return;
    /* 1.13: only into the save the hero left from, or a later checkpoint of
     * it written before the bank - never into another campaign or a new game */
    const char *no = 0;
    if (G.bank_legacy[slot]) no = "it is a pre-1.13 bank with no campaign (sync-lobby.bat folds it by hand)";
    else if (!G.camp_ok) no = "this save could not be matched to a file in the save folder";
    else if (!bank_applies(slot, &G.camp_time)) no = "this save is a different campaign (or a new game)";
    if (no) {
        if (!G.fold_said[slot]) { G.fold_said[slot] = 1; char t[300]; t[0] = 0; scat(t, sizeof t, "[byoh] bank "); scat(t, sizeof t, SLOT_NAME[slot]); scat(t, sizeof t, " level "); scat_u(t, sizeof t, bl); scat(t, sizeof t, " not folded: "); scat(t, sizeof t, no); log_line(t); }
        return;
    }
    int have = sd_rec_level(slot, &sl, &sx);
    if (have && !further(bl, bx, sl, sx)) return;
    sd_apply(slot, &G.bank[slot], why);
    char t[200]; t[0] = 0; scat(t, sizeof t, "[byoh] bank level "); scat_u(t, sizeof t, bl); scat(t, sizeof t, " replaced save level "); scat_u(t, sizeof t, sl); log_line(t);
}

void byoh_on_chunk_index(void *save, void *player, u32 base, uptr ret)
{
    (void)save;
    if (!G.inited || !player) return;
    if (base < 1 || base > 23) return;
    if (is_store_caller(ret)) return;
    i32 slot = slot_of_player(player);
    if (slot < 0) return;
    void *nm = netmgr();
    int in_session = nm ? nm_int(nm, NM_IN_SESSION) : 0;
    if (in_session) {
        if (!nm_int(nm, NM_IS_HOST)) {
            /* CLIENT: the entity whose user id is ours is the hero we control.
             * Remember it, write byoh_hero.txt for next time and tell the host,
             * so the file is never the only thing standing between the guest's
             * heroes and the host's spare slots. */
            if (user_of_player(player) == nm_int(nm, NM_LOCAL_ID) && G.c_state == 2 && G.c_primary != slot) {
                G.c_primary = slot; G.c_primary_read = 1;
                send_piece(G.c_host, K_PRIMARY, (u8)slot, 0, 0, 0, 0, 0);
                char mk[400]; mk[0] = 0; scat(mk, sizeof mk, G.dir); scat(mk, sizeof mk, "byoh_hero.txt");
                ensure_dir(); write_whole(mk, (const u8*)SLOT_NAME[slot], slen(SLOT_NAME[slot]));
                logf2("client: the game says you control ", SLOT_NAME[slot]);
                log_line("[byoh] client: byoh_hero.txt written to match; the host was told");
            }
            return;
        }
        i32 uid = user_of_player(player);
        if (uid == nm_int(nm, NM_LOCAL_ID)) {                /* the host's OWN hero */
            fold_bank((u32)slot, "host's own hero, bank is further along");
            return;
        }
        Pending *p = 0;
        if (uid >= 0) p = pend_find(uid, 0);
        else {
            /* user not yet attached to this entity: if exactly one client is
             * waiting whose CONTROLLED hero is this class, it can only be theirs.
             * A client that declared a primary only matches its primary slot, so
             * an AI companion of a different class is never mistaken for theirs. */
            int n = 0;
            for (int i = 0; i < MAXUSER; i++) {
                Pending *q = &G.pend[i];
                if (q->user < 0 || q->applied[slot] || !hs_complete(&q->slot[slot])) continue;
                i32 qp = effective_primary(q);
                if (qp >= 0 && qp != (i32)slot) continue;
                p = q; n++;
            }
            if (n != 1) { if (n) logf_i("host: entity has no user yet and several clients wait for slot ", slot); return; }
            uid = p->user;
        }
        if (!p || p->applied[slot] || !hs_complete(&p->slot[slot])) return;
        /* substitute ONLY the hero the client controls.  Without a declared
         * primary nothing is lent (1.9): the old "substitute any class they
         * sent" fallback is how a guest's spare hero ended up in the host's
         * party.  The client now declares it from the engine itself. */
        i32 prim = effective_primary(p);
        if (prim < 0) {
            static u8 said; if (!said) { said = 1; logf_i("host: neither the lobby nor the client said which hero user plays - lending nothing to user ", uid); }
            return;
        }
        if ((i32)slot != prim) return;
        u32 l = 0, x = 0;
        if (!rec_level(&p->slot[slot].g[GROUP_RECORD], &l, &x)) return;
        host_snapshot((u32)slot);   /* keep the host's own hero for this slot before we lend it out */
        sd_apply((u32)slot, &p->slot[slot], "client's own hero");
        p->applied[slot] = 1;
        p->owns[slot] = 1;
        logf_ii("host: user ", uid, " now plays their own hero, slot ", slot);
        logf2("host: hero known from ", lobby_slot_of(uid) >= 0 ? "the lobby" : "the client's declaration");
    } else {
        /* solo: fold the bank in if it is further along than the save */
        fold_bank((u32)slot, "solo, bank is further along");
    }
}

/* ------------------------------------------------------------------ probe */
/* A safe diagnostic build (-DBYOH_PROBE).  It registers nothing, sends
 * nothing and writes nothing into the game - it only READS the session
 * singleton's well-known integer accessors and the 29 stream lengths, and
 * logs them once per session.  Running it in a real host+client session and
 * reading byoh.log tells us, with certainty rather than inference:
 *   - which vtable slot is "in a session" and its polarity,
 *   - the host and local user ids and the host/client distinction,
 *   - that the stream table is where we think and the per-hero chunk sizes
 *     match the save file.
 * That single log finalises the offsets the full build depends on, exactly
 * the way the F6 and split-screen probes decided the earlier mods.          */
#ifdef BYOH_PROBE
static u32 stream_bits(u32 idx)
{
    Stream *s = sd_stream(idx);
    return ((StU32)VCALL(s, ST_BITCOUNT))(s);
}
void byoh_probe_frame(void)
{
    static u8 logged;
    void *nm = netmgr();
    if (!nm) { if (!logged) { logged = 1; log_line("[byoh probe] no session singleton yet"); } return; }
    i32 in = nm_int(nm, NM_IN_SESSION);
    if (!in) { logged = 0; return; }
    if (logged) return;
    logged = 1;
    ensure_dir();
    log_line("[byoh probe] --- session up ---");
    logf_i("[byoh probe] slot 0x28  = ", in);
    logf_i("[byoh probe] slot 0xd0  (local id?) = ", nm_int(nm, NM_LOCAL_ID));
    logf_i("[byoh probe] slot 0xf8  (is-client?) = ", nm_int(nm, NM_IS_HOST));
    logf_i("[byoh probe] slot 0x100 (host id?)   = ", nm_int(nm, NM_HOST_ID));
    char t[300]; t[0] = 0; scat(t, sizeof t, "[byoh probe] stream bytes:");
    for (u32 i = 0; i < SAVE_NCHUNK; i++) { scat(t, sizeof t, " "); scat_u(t, sizeof t, (stream_bits(i) + 7) >> 3); }
    log_line(t);
    /* the three hero record chunks, as level numbers, prove chunk mapping */
    for (u32 s = 0; s < NSLOT; s++) {
        u32 l = 0, x = 0; int ok = sd_rec_level(s, &l, &x);
        char u[120]; u[0] = 0; scat(u, sizeof u, "[byoh probe] "); scat(u, sizeof u, SLOT_NAME[s]);
        scat(u, sizeof u, ok ? " level " : " (no record) "); if (ok) scat_u(u, sizeof u, l); log_line(u);
    }
}
#endif

/* keep the credit string alive in the binary */
const char *byoh_credit(void) { return g_credit; }

_Static_assert(sizeof(Stream) == 0x28, "Stream size");
_Static_assert(sizeof(StreamProp) == 0x40, "StreamProp size");
_Static_assert(sizeof(HeroMsg) == 0x60, "HeroMsg size");
_Static_assert(sizeof(FieldEntry) == 48, "FieldEntry size");
