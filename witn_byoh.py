#!/usr/bin/env python3
# ============================================================
#  War in the North - Bring Your Own Hero
#  Author:  Imyala
#  Version: 1.12.3
#  Licensed under MIT. Copyright (c) 2026 Imyala.
#  Keep this header intact in forks and redistributions.
# ============================================================
"""
War in the North (Legacy Edition) - Bring Your Own Hero patcher
===============================================================

Installs a new code section (.byoh) into witn.exe and wires it up.  It works
APPEND-ONLY on whatever witn.exe is there now, so it composes with the
Widescreen / Save-Keys mod (their .wsave section is left untouched) and is
undone by copying the .byoh backup back.

TWO BUILDS
  (default)  The full Bring-Your-Own-Hero mod.  BOTH players install it.
             Since 1.10 it also labels chat lines with the players' names
             (Steam persona name, or byoh_name.txt in the save folder)
             instead of the game's "PlayerN" - see README-BYOH.txt.
  --probe    A read-only diagnostic that only logs the session state and the
             29 save streams to %LOCALAPPDATA%\\Aspyr\\War in the North\\
             byoh.log.  It was used to confirm the engine offsets the
             full build relies on (see BYOH-FINDINGS.txt); keep it for
             troubleshooting a different game build.

USAGE
  python witn_byoh.py                 # install the mod
  python witn_byoh.py --probe         # the diagnostic build only
  python witn_byoh.py --revert        # remove it
  python witn_byoh.py --exe PATH
  python witn_byoh.py --sync-key 0x76 # (full) key that asks the host to save

Requires clang (x86_64-pc-windows-msvc target) to be on PATH the first time,
to compile byoh.c/stubs; a prebuilt object is used if clang is absent.
"""
__author__ = 'Imyala'
__license__ = 'MIT'
__credits__ = ['Imyala']

import argparse
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SEC_NAME = b'.byoh\0\0\0'
VERSION = '1.12.3'

# --------------------------------------------------------------------- COFF
IMAGE_REL_AMD64_ADDR64 = 1
IMAGE_REL_AMD64_ADDR32NB = 3
IMAGE_REL_AMD64_REL32 = 4
IMAGE_REL_AMD64_REL32_1 = 5
IMAGE_REL_AMD64_REL32_5 = 9


class CoffSym:
    __slots__ = ('name', 'value', 'section', 'storage', 'aux')

    def __init__(self, name, value, section, storage, aux):
        self.name = name
        self.value = value
        self.section = section
        self.storage = storage
        self.aux = aux


class Coff:
    """A parsed x64 COFF object (the .obj clang emits)."""

    def __init__(self, path):
        d = self.d = open(path, 'rb').read()
        machine, nsec, _ts, symptr, nsym, _osz, _ch = struct.unpack_from('<HHIIIHH', d, 0)
        if machine != 0x8664:
            raise SystemExit(f'{path}: not an x64 object')
        strtab = symptr + nsym * 18
        self.strings = d[strtab:]
        self.sections = []       # (name, flags, raw_off, raw_size, nrelocs, reloc_off, vsize)
        for i in range(nsec):
            e = 20 + i * 40
            raw = d[e:e + 8]
            name = self._name(raw)
            vsize, vaddr, rawsz, rawoff, reloff, _lnoff, nrel, _nln, flags = \
                struct.unpack_from('<IIIIIIHHI', d, e + 8)
            self.sections.append([name, flags, rawoff, rawsz, nrel, reloff, vsize, i + 1])
        self.symbols = []
        i = 0
        while i < nsym:
            o = symptr + i * 18
            raw = d[o:o + 8]
            if raw[:4] == b'\0\0\0\0':
                name = self._str(struct.unpack_from('<I', raw, 4)[0])
            else:
                name = raw.rstrip(b'\0').decode('latin1')
            value, secnum, _typ, storage, naux = struct.unpack_from('<IhHBB', d, o + 8)
            self.symbols.append(CoffSym(name, value, secnum, storage, naux))
            for _ in range(naux):
                self.symbols.append(None)
            i += 1 + naux

    def _name(self, raw):
        if raw[0] == ord('/'):
            return self._str(int(raw[1:].rstrip(b'\0')))
        return raw.rstrip(b'\0').decode('latin1')

    def _str(self, off):
        end = self.strings.find(b'\0', off)
        return self.strings[off:end].decode('latin1')

    def section_bytes(self, sec):
        _n, _f, off, sz, _nr, _ro, _vs, _idx = sec
        if _f & 0x80:          # uninitialised (.bss)
            return b'\0' * max(sz, _vs)
        return self.d[off:off + sz]

    def relocs(self, sec):
        _n, _f, _off, _sz, nrel, roff, _vs, _idx = sec
        out = []
        for i in range(nrel):
            va, symidx, typ = struct.unpack_from('<IIH', self.d, roff + i * 10)
            out.append((va, symidx, typ))
        return out


# --------------------------------------------------------------------- PE
class PE:
    def __init__(self, data):
        self.d = data
        self.pe = struct.unpack_from('<I', data, 0x3C)[0]
        self.nsec_off = self.pe + 6
        self.opt = self.pe + 24
        self.optsz = struct.unpack_from('<H', data, self.pe + 20)[0]
        self.base = struct.unpack_from('<Q', data, self.opt + 24)[0]
        self.secalign = struct.unpack_from('<I', data, self.opt + 32)[0]
        self.filealign = struct.unpack_from('<I', data, self.opt + 36)[0]
        self.sectab = self.opt + self.optsz
        self.nsec = struct.unpack_from('<H', data, self.nsec_off)[0]
        self.secs = []
        for i in range(self.nsec):
            e = self.sectab + 40 * i
            name = bytes(data[e:e + 8]).rstrip(b'\0').decode()
            vs, va, rs, rp = struct.unpack_from('<IIII', data, e + 8)
            self.secs.append((name, e, vs, va, rs, rp))

    def off2rva(self, off):
        for _n, _e, vs, va, rs, rp in self.secs:
            if rp <= off < rp + rs:
                return va + (off - rp)
        raise SystemExit(f'offset 0x{off:X} outside every section')

    def rva2off(self, rva):
        for _n, _e, vs, va, rs, rp in self.secs:
            if va <= rva < va + max(vs, rs):
                return rp + (rva - va)
        raise SystemExit(f'rva 0x{rva:X} outside every section')

    def datadir(self, i):
        return struct.unpack_from('<II', self.d, self.opt + 112 + 8 * i)

    def set_datadir(self, i, rva, size):
        struct.pack_into('<II', self.d, self.opt + 112 + 8 * i, rva, size)

    def import_iat(self, want):
        """RVA of the IAT slot for import `want` (bytes), or None."""
        rva, _ = self.datadir(1)
        o = self.rva2off(rva)
        i = 0
        while True:
            olt, _ts, _fc, _nrva, first = struct.unpack_from('<IIIII', self.d, o + 20 * i)
            if olt == 0 and first == 0:
                return None
            t = self.rva2off(olt or first)
            j = 0
            while True:
                q = struct.unpack_from('<Q', self.d, t + 8 * j)[0]
                if q == 0:
                    break
                if not q >> 63:
                    no = self.rva2off(q & 0x7FFFFFFF)
                    end = self.d.find(b'\0', no + 2)
                    if bytes(self.d[no + 2:end]) == want:
                        return first + 8 * j
                j += 1
            i += 1


def _align(v, a):
    return (v + a - 1) & ~(a - 1)


def find_all(data, pattern):
    n, hits, start, first = len(pattern), [], 0, pattern[0]
    while True:
        i = data.find(bytes([first]), start)
        if i < 0 or i + n > len(data):
            return hits
        start = i + 1
        if all(p is None or data[i + k] == p for k, p in enumerate(pattern)):
            hits.append(i)


def find_unique(data, pattern, what):
    n = len(pattern)
    hits = []
    start = 0
    first = pattern[0]
    while True:
        i = data.find(bytes([first]), start)
        if i < 0 or i + n > len(data):
            break
        start = i + 1
        if all(p is None or data[i + k] == p for k, p in enumerate(pattern)):
            hits.append(i)
    if not hits:
        raise SystemExit(f'{what}: pattern not found - wrong build or already patched')
    if len(hits) > 1:
        raise SystemExit(f'{what}: {len(hits)} matches {[hex(h) for h in hits]}; refusing to guess')
    return hits[0]


# -------------------------------------------------- engine symbol resolution
# The frame hook: App::Frame calls PumpMessages() exactly once per frame.  We
# retarget that call into stub_frame, and stub_frame chains whatever the call
# pointed at before (stock PumpMessages, OR the widescreen mod's .wsave stub),
# so BYOH and the widescreen mod compose in either install order.
HOOK = [
    0x48, 0x89, 0x5C, 0x24, 0x18,             # mov [rsp+0x18],rbx
    0x55, 0x56, 0x57,                         # push rbp/rsi/rdi
    0x48, 0x83, 0xEC, 0x50,                   # sub rsp,0x50
    0x48, 0x8B, 0xF9,                         # mov rdi,rcx
    0xE8, None, None, None, None,             # call PumpMessages   <- retargeted
    0x85, 0xC0,                               # test eax,eax
    0x75,                                     # jne short
]
HOOK_CALL = 15


# --- full-build plant sites ---------------------------------------------------
# RegisterGameMessages: 'cmp [rip+flag],1 / je' guard, ... ; the flag store
# 'mov dword [rip+flag],1' at +0x8b is where our registration is planted.
REGISTER_FN = [
    0x48, 0x83, 0xEC, 0x28,                        # sub rsp,0x28
    0x83, 0x3D, None, None, None, None, 0x01,      # cmp dword [rip+flag],1
    0x0F, 0x84, None, None, None, None,            # je  done
    0x48, 0x89, 0x5C, 0x24, 0x30,                  # mov [rsp+0x30],rbx
    0x48, 0x89, 0x7C, 0x24, 0x20,                  # mov [rsp+0x20],rdi
    0xE8,                                          # call RegisterMessages1
]
REGISTER_SITE = 0x8B                               # mov dword [rip+flag],1 (10 bytes)
REGISTER_FLAG_DISP = REGISTER_SITE + 2             # its rel32

# DoCheckpointSave: after 'call StoreAll' the two instructions we replay.
AFTER_STORE = [
    0x48, 0x8D, 0x0D, None, None, None, None,      # lea rcx,[rip+SaveData]
    0x0F, 0x29, 0x45, 0xD0,                        # movaps [rbp-0x30],xmm0
    0xE8, None, None, None, None,                  # call StoreAll
    0x48, 0x8B, 0x55, 0x30,                        # mov rdx,[rbp+0x30]      <- site
    0x3B, 0x15, None, None, None, None,            # cmp edx,[rip+INVALID]
    0x74, 0x0C,                                    # je
]
AFTER_STORE_SITE = 16
AFTER_STORE_CMP_DISP = 22

# SaveData::ChunkIndexForPlayer: first instruction is the 5-byte
# 'mov [rsp+8],rbx' we displace into the stub.
CHUNK_INDEX = [
    0x48, 0x89, 0x5C, 0x24, 0x08, 0x57, 0x48, 0x83, 0xEC, 0x20,
    0x48, 0x8B, 0x4A, 0x20, 0x33, 0xDB, 0x41, 0x8B, 0xF8,
    0x48, 0x85, 0xC9, 0x74, 0x1D, 0x48, 0x8B, 0x49, 0x58,
]

# SaveStateMsg::Handle (1.8): its 8-byte prologue is displaced into
# stub_savestate; the rest pins it - the is-client test through the NetMgr
# vtable slot 0xF8 right at the top, unique in the image.
SAVESTATE = [
    0x40, 0x55,                                   # push rbp
    0x56,                                         # push rsi
    0x48, 0x8D, 0x6C, 0x24, 0xB1,                 # lea  rbp,[rsp-0x4f]   <- 8 bytes displaced
    0x48, 0x81, 0xEC, 0x98, 0x00, 0x00, 0x00,     # sub  rsp,0x98
    0x48, 0x8B, 0xF1,                             # mov  rsi,rcx
    0xE8, None, None, None, None,                 # call Session()
    0x48, 0x8B, 0xC8,                             # mov  rcx,rax
    0x48, 0x8B, 0x10,                             # mov  rdx,[rax]
    0xFF, 0x92, 0xF8, 0x00, 0x00, 0x00,           # call [rdx+0xF8]  is-client?
    0x85, 0xC0,                                   # test eax,eax
    0x0F, 0x85,                                   # jne  (client: nothing to do)
]
SAVESTATE_DISPLACED = 8

# SaveData::LoadAll's XP catch-up (1.8): the read of one party member's XP,
# followed by 'how far below the party XP is it'.  The stack slot the party
# XP lives in moved between builds (0x530 -> 0x540), so it is wild-carded.
CATCHUP = [
    0x48, 0x8B, 0x03,                             # mov  rax,[rbx]
    0xBA, 0x3E, 0x00, 0x00, 0x00,                 # mov  edx,0x3e   (XP)
    0x48, 0x8B, 0xCB,                             # mov  rcx,rbx
    0xFF, 0x50, 0x18,                             # call [rax+0x18]  GetStat   <- 14 bytes replaced
    0xF3, 0x0F, 0x10, 0xB5, None, None, 0x00, 0x00,   # movss xmm6,[rbp+partyXP]
    0xF3, 0x0F, 0x5C, 0xF0,                       # subss xmm6,xmm0
    0x0F, 0x2F, 0xF7,                             # comiss xmm6,xmm7
    0x76,                                         # jbe  skip
]
CATCHUP_LEN = 14

# --- 1.9: every path that can change a hero's level (trace + fence) ---------
# StatsComponent::AddXP(stats, entity, amount).  Its twin a few bytes on has
# the same opening but tests the flag the other way (je), so the trailing jne
# keeps this one unique.
ADDXP = [
    0x40, 0x56, 0x57, 0x41, 0x56, 0x48, 0x83, 0xEC, 0x40,   # push rsi/rdi/r14; sub rsp,0x40  <- 9 displaced
    0x33, 0xFF, 0x0F, 0x29, 0x7C, 0x24, 0x20,               # xor edi,edi; movaps [rsp+0x20],xmm7
    0x48, 0x85, 0xD2, 0x48, 0x8D, 0x82, 0xD0, 0x00, 0x00, 0x00,
    0x0F, 0x28, 0xFA, 0x4C, 0x8B, 0xF2, 0x48, 0x0F, 0x44, 0xC7,
    0x48, 0x8B, 0xF1, 0x48, 0x8B, 0x00, 0x44, 0x8B, 0x40, 0x10,
    0x49, 0xF7, 0xC0, 0x02, 0x08, 0x00, 0x00, 0x0F, 0x85,   # test r8,0x802; jne
]
ADDXP_DISPLACED = 9
# ApplyPersistentBlock(block, entity): writes every (stat,value) pair of the
# group-15 block into the entity's stats and rebuilds its inventory.
APPLY_BLOCK = [
    0x48, 0x89, 0x5C, 0x24, 0x10,                           # mov [rsp+0x10],rbx  <- 5 displaced
    0x48, 0x89, 0x6C, 0x24, 0x18, 0x48, 0x89, 0x74, 0x24, 0x20,
    0x57, 0x41, 0x54, 0x41, 0x55, 0x41, 0x56, 0x41, 0x57,
    0x48, 0x83, 0xEC, 0x30, 0x48, 0x8B, 0xF1, 0x45, 0x33, 0xED,
    0x48, 0x8B, 0x4A, 0x20, 0x4C, 0x8B, 0xF2,
]
APPLY_DISPLACED = 5
# Patch 2 / v1.000.004 rebuilt the function: callee-saved registers are now
# spilled after a new early-out on an entity flag, so it opens
# push rsi / push r14 / sub rsp,0x48 (8 bytes, all position-independent) and
# those are what stub_apply_block_p2 replays.  Arguments and everything the C
# gate reads (block+0xf8 pairs, block+0x108 count, entity+0x5f20 stats) are
# as before.
APPLY_BLOCK_P2 = [
    0x40, 0x56, 0x41, 0x56, 0x48, 0x83, 0xEC, 0x48,         # push rsi / push r14 / sub rsp,0x48  <- 8 displaced
    0x48, 0x8B, 0xF1, 0x4C, 0x8B, 0xF2, 0x48, 0x8B, 0xCA,   # mov rsi,rcx / mov r14,rdx / mov rcx,rdx
    0xE8, None, None, None, None,                           # call <entity flag test>
    0x85, 0xC0, 0x0F, 0x84, None, None, None, None,         # test eax,eax / je out
    0x49, 0x8B, 0x4E, 0x20,                                 # mov rcx,[r14+0x20]
    0x48, 0x89, 0x5C, 0x24, 0x60, 0x48, 0x89, 0x6C, 0x24, 0x68,
    0x48, 0x89, 0x7C, 0x24, 0x78, 0x4C, 0x89, 0x64, 0x24, 0x40,
    0x4C, 0x89, 0x6C, 0x24, 0x38, 0x45, 0x33, 0xED,         # ... / xor r13d,r13d
]
# (signature, bytes displaced into the stub, the stub that replays them)
APPLY_BLOCK_VARIANTS = [
    (APPLY_BLOCK, APPLY_DISPLACED, 'stub_apply_block'),
    (APPLY_BLOCK_P2, 8, 'stub_apply_block_p2'),
]
# what the body of either flavour must contain within its first 0xD0 bytes -
# the fields byoh_fence_apply reads, so a third flavour is refused, not guessed
APPLY_BODY = (b'\x20\x5F\x00\x00',                 # entity + 0x5f20 (stats)
              b'\x44\x39\xAE\x08\x01\x00\x00',    # cmp [rsi+0x108],r13d   (pair count)
              b'\x86\xF8\x00\x00\x00')            # [rsi+0xf8]             (pairs)
# SaveData::ApplyHeroRecord(save, entity): the chunk 12+slot loader (its
# first call is ChunkIndexForPlayer with base 12).
HERO_RECORD = [
    0x40, 0x53, 0x56, 0x57, 0x48, 0x81, 0xEC, 0xF0, 0x01, 0x00, 0x00,   # push rbx/rsi/rdi; sub rsp,0x1f0  <- 11 displaced
    0x41, 0xB8, 0x0C, 0x00, 0x00, 0x00,                     # mov r8d,12
    0x48, 0x8B, 0xF2, 0x48, 0x8B, 0xD9, 0xE8,               # mov rsi,rdx; mov rbx,rcx; call ChunkIndexForPlayer
]
RECORD_DISPLACED = 11

# --- 1.10: the chat name ------------------------------------------------------
# GetPlayerDisplayName(out, handle*): validates the handle, resolves the player
# object from the handle table, and swprintf's L"Player%d" with the user id.
# Its first instruction (mov [rsp+8],rbx, five bytes) is displaced into
# stub_name.  The same match hands us the handle table (the rip-relative load
# at +0x4D), the INVALID handle id (the load at +0x145) and, as a check that
# this really is the function, the L"Player%d" the lea at +0xA5 points at.
NAME_BUILDER = [
    0x48, 0x89, 0x5C, 0x24, 0x08,                 # mov [rsp+8],rbx        <- 5 displaced
    0x48, 0x89, 0x74, 0x24, 0x10,                 # mov [rsp+0x10],rsi
    0x57,                                         # push rdi
    0x48, 0x83, 0xEC, 0x50,                       # sub rsp,0x50
    0x48, 0x8B, 0xF9,                             # mov rdi,rcx   (out)
    0x48, 0x8B, 0xDA,                             # mov rbx,rdx   (handle*)
    0x48, 0x8B, 0xCA,                             # mov rcx,rdx
    0xE8, None, None, None, None,                 # call HandleValid
    0x85, 0xC0, 0x0F, 0x84, None, None, None, None,   # test eax,eax / je "Unknown"
    0x0F, 0x57, 0xC0, 0x33, 0xC0, 0x48, 0x8B, 0xCB,   # xorps xmm0,xmm0 / xor eax,eax / mov rcx,rbx
    0x66, 0x89, 0x44, 0x24, 0x40,                 # mov [rsp+0x40],ax
    0x0F, 0x11, 0x44, 0x24, 0x20, 0x0F, 0x11, 0x44, 0x24, 0x30,   # movups x2 (the 17-wchar buffer)
    0xE8, None, None, None, None,                 # call HandleValid
    0x33, 0xF6, 0x85, 0xC0, 0x75, 0x04, 0x8B, 0xCE, 0xEB, 0x10,
    0x8B, 0x0B,                                   # mov ecx,[rbx]  (handle id)
    0x48, 0x8B, 0x05, None, None, None, None,     # mov rax,[rip+HandleTable]
    0x48, 0x03, 0xC9, 0x48, 0x8B, 0x0C, 0xC8,     # add rcx,rcx / mov rcx,[rax+rcx*8]
]
NAME_DISPLACED = 5
NAME_TABLE_LOAD = 0x4D        # mov rax,[rip+X]  (7 bytes, disp at +3)
NAME_FMT_LEA = 0xA5           # lea r8,[rip+L"Player%d"]  (7 bytes)
NAME_INVALID_LOAD = 0x145     # mov eax,[rip+INVALID]  (6 bytes, disp at +2)

# The game's own ISteamFriends* fetcher: SteamAPI_GetHSteamUser, then
# SteamInternal_FindOrCreateUserInterface(hUser, "SteamFriends017").  Six
# sibling helpers share the shape; the interface string picks this one.
STEAM_HELPER = re.compile(
    rb'\x40\x53\x48\x83\xec\x20\x48\x8b\xd9\xff\x15....\x8b\xc8'
    rb'\x48\x8d\x15....\xff\x15....\x48\x89\x03', re.S)
STEAM_HELPER_LEA = 17
STEAM_IFACE = b'SteamFriends017\0'


# --- 1.11: the lobby ------------------------------------------------------------
# ClientRequestLobbyStateChangeMsg::Handle on the host: GetPlayerByUserId(msg
# +0x1c) through NetMgr slot 0x1E0, the is-host test through slot 0xF8, then
# the sender's player index at +0x38.  Its first two instructions (push rbx /
# sub rsp,0x30 - six bytes) are displaced into stub_lobby.
LOBBY_REQ = [
    0x40, 0x53, 0x48, 0x83, 0xEC, 0x30,           # push rbx / sub rsp,0x30   <- 6 displaced
    0x48, 0x8B, 0xD9,                             # mov rbx,rcx (msg)
    0xE8, None, None, None, None,                 # call Session()
    0x48, 0x8B, 0xC8, 0x48, 0x8B, 0x10,           # mov rcx,rax / mov rdx,[rax]
    0x4C, 0x8B, 0x82, 0xE0, 0x01, 0x00, 0x00,     # mov r8,[rdx+0x1e0]   GetPlayerByUserId
    0x8B, 0x53, 0x1C,                             # mov edx,[rbx+0x1c]   sender user id
    0x41, 0xFF, 0xD0,                             # call r8
    0x48, 0x85, 0xC0, 0x0F, 0x84, None, None, None, None,
    0xE8, None, None, None, None,                 # call NetMgr()
    0x48, 0x8B, 0x08, 0x48, 0x8B, 0x91, 0xF8, 0x00, 0x00, 0x00,   # mov rcx,[rax] / mov rdx,[rcx+0xf8]  is-host
    0x48, 0x8B, 0xC8, 0xFF, 0xD2, 0x85, 0xC0, 0x0F, 0x84, None, None, None, None,
    0x8B, 0x53, 0x38,                             # mov edx,[rbx+0x38]   player index
    0x48, 0x8D, 0x4C, 0x24, 0x40,                 # lea rcx,[rsp+0x40]
]
LOBBY_DISPLACED = 6
LOBBY_FIELDS = (b'\x8B\x53\x58', b'\x44\x8B\x43\x78', b'\x44\x8B\x8B\x98\x00\x00\x00')   # the hero / lock / third field reads


# --- 1.12: the reward giver -----------------------------------------------------
# GiveReward(entity, kind, name, amount): the function every script "GiveItem"
# lands in.  Its first instruction (mov [rsp+0x20],rbx, five bytes) is
# displaced into stub_give.
GIVE = [
    0x48, 0x89, 0x5C, 0x24, 0x20,                 # mov [rsp+0x20],rbx     <- 5 displaced
    0x89, 0x54, 0x24, 0x10,                       # mov [rsp+0x10],edx
    0x55, 0x56, 0x57, 0x41, 0x56, 0x41, 0x57,     # push rbp/rsi/rdi/r14/r15
    0x48, 0x8D, 0x6C, 0x24, 0xD9,                 # lea rbp,[rsp-0x27]
    0x48, 0x81, 0xEC, 0xD0, 0x00, 0x00, 0x00,     # sub rsp,0xd0
    0x41, 0x8B, 0xD9,                             # mov ebx,r9d   (amount)
    0x49, 0x8B, 0xF8,                             # mov rdi,r8    (name)
    0x44, 0x8B, 0xF2,                             # mov r14d,edx  (kind)
    0x4C, 0x8B, 0xF9,                             # mov r15,rcx   (entity)
    0xE8, None, None, None, None, 0x85, 0xC0, 0x0F, 0x84, None, None, None, None,
    0x49, 0x8B, 0xCF, 0xE8,                       # mov rcx,r15 / call
]
GIVE_DISPLACED = 5


def resolve_name_sites(pe):
    d = pe.d
    nb = find_unique(d, NAME_BUILDER, 'GetPlayerDisplayName (the chat name)')
    def rip(at, oplen, displen_at):
        disp = struct.unpack_from('<i', d, nb + at + displen_at)[0]
        return pe.off2rva(nb + at + oplen) + disp
    if bytes(d[nb + NAME_TABLE_LOAD:nb + NAME_TABLE_LOAD + 3]) != b'\x48\x8B\x05':
        raise SystemExit('GetPlayerDisplayName: handle-table load is not where expected')
    if bytes(d[nb + NAME_FMT_LEA:nb + NAME_FMT_LEA + 3]) != b'\x4C\x8D\x05':
        raise SystemExit('GetPlayerDisplayName: format lea is not where expected')
    if bytes(d[nb + NAME_INVALID_LOAD:nb + NAME_INVALID_LOAD + 2]) != b'\x8B\x05':
        raise SystemExit('GetPlayerDisplayName: INVALID load is not where expected')
    table = rip(NAME_TABLE_LOAD, 7, 3)
    fmt = rip(NAME_FMT_LEA, 7, 3)
    invalid = rip(NAME_INVALID_LOAD, 6, 2)
    fo = pe.rva2off(fmt)
    if fo is None or bytes(d[fo:fo + 18]) != 'Player%d\0'.encode('utf-16-le'):
        raise SystemExit('GetPlayerDisplayName: the function found does not format L"Player%d"')
    io = pe.rva2off(invalid)
    if io is None or struct.unpack_from('<I', d, io)[0] != 0xFFFFFFFF:
        raise SystemExit('GetPlayerDisplayName: the INVALID handle id is not -1')
    hits = []
    for m in STEAM_HELPER.finditer(d):
        lea = m.start() + STEAM_HELPER_LEA
        disp = struct.unpack_from('<i', d, lea + 3)[0]
        srva = pe.off2rva(lea + 7)
        if srva is None:
            continue
        so = pe.rva2off(srva + disp)
        if so is not None and bytes(d[so:so + len(STEAM_IFACE)]) == STEAM_IFACE:
            hits.append(m.start())
    if len(hits) != 1:
        raise SystemExit(f'found {len(hits)} candidates for the SteamFriends017 helper, expected one')
    return {
        'nb_site': nb, 'nb_resume': pe.off2rva(nb) + NAME_DISPLACED,
        'name_table': table, 'name_invalid': invalid, 'steam_friends': pe.off2rva(hits[0]),
    }


def resolve_full_sites(pe):
    """Return dict of plant sites (file offsets) and engine RVAs for the stubs."""
    d = pe.d
    reg_fn = find_unique(d, REGISTER_FN, 'RegisterGameMessages')
    reg_site = reg_fn + REGISTER_SITE
    if bytes(d[reg_site:reg_site + 2]) != b'\xC7\x05' or bytes(d[reg_site + 6:reg_site + 10]) != b'\x01\x00\x00\x00':
        raise SystemExit('RegisterGameMessages flag store does not look as expected')
    disp = struct.unpack_from('<i', d, reg_site + 2)[0]
    reg_flag = pe.off2rva(reg_site + 10) + disp

    st = find_unique(d, AFTER_STORE, 'DoCheckpointSave (after StoreAll)')
    st_site = st + AFTER_STORE_SITE
    disp = struct.unpack_from('<i', d, st + AFTER_STORE_CMP_DISP)[0]
    invalid = pe.off2rva(st + AFTER_STORE_CMP_DISP + 4) + disp

    ci = find_unique(d, CHUNK_INDEX, 'SaveData::ChunkIndexForPlayer')
    ss = find_unique(d, SAVESTATE, 'SaveStateMsg::Handle')
    cu = find_unique(d, CATCHUP, "LoadAll's XP catch-up")
    ax = find_unique(d, ADDXP, 'StatsComponent::AddXP')
    # ApplyPersistentBlock: exactly one of the known prologues, exactly once
    ab_hits = [(h, disp, stub) for pat, disp, stub in APPLY_BLOCK_VARIANTS for h in find_all(d, pat)]
    if len(ab_hits) != 1:
        raise SystemExit(f'ApplyPersistentBlock: {len(ab_hits)} matches over the known prologues '
                         f'(want exactly 1) - wrong build or already patched')
    ab, ab_disp, ab_stub = ab_hits[0]
    ab_body = bytes(d[ab:ab + 0xD0])
    if not all(f in ab_body for f in APPLY_BODY):
        raise SystemExit('ApplyPersistentBlock: the block/stat field reads are not where expected')
    hr = find_unique(d, HERO_RECORD, 'SaveData::ApplyHeroRecord')
    lr = find_unique(d, LOBBY_REQ, 'ClientRequestLobbyStateChangeMsg::Handle')
    body = bytes(d[lr:lr + 0xE0])
    if not all(f in body for f in LOBBY_FIELDS):
        raise SystemExit('ClientRequestLobbyStateChangeMsg::Handle: the hero/lock field reads are not where expected')
    gv = find_unique(d, GIVE, 'GiveReward (the reward giver)')
    sites = resolve_name_sites(pe)
    sites.update({
        'gv_site': gv, 'gv_resume': pe.off2rva(gv) + GIVE_DISPLACED,
        'lr_site': lr, 'lr_resume': pe.off2rva(lr) + LOBBY_DISPLACED,
        'ax_site': ax, 'ax_resume': pe.off2rva(ax) + ADDXP_DISPLACED,
        'ab_site': ab, 'ab_resume': pe.off2rva(ab) + ab_disp, 'ab_disp': ab_disp, 'ab_stub': ab_stub,
        'hr_site': hr, 'hr_resume': pe.off2rva(hr) + RECORD_DISPLACED,
        'reg_site': reg_site, 'reg_flag': reg_flag,
        'store_site': st_site, 'invalid_handle': invalid,
        'ci_site': ci, 'ci_resume': pe.off2rva(ci) + 5,
        'ss_site': ss, 'ss_resume': pe.off2rva(ss) + SAVESTATE_DISPLACED,
        'cu_site': cu,
    })
    return sites


def resolve_frame_call(pe):
    hook_off = find_unique(pe.d, HOOK, 'frame loop (per-frame hook site)')
    call_off = hook_off + HOOK_CALL
    disp = struct.unpack_from('<i', pe.d, call_off + 1)[0]
    prev_rva = pe.off2rva(call_off + 5) + disp
    return call_off, prev_rva


# The four imports the code uses that are already in witn.exe's import table.
NEEDED_IMPORTS = [
    b'SHGetSpecialFolderPathA', b'CreateFileA', b'ReadFile', b'WriteFile',
    b'CloseHandle', b'FindFirstFileA', b'FindNextFileA', b'FindClose',
    b'GetFileSize', b'CompareFileTime', b'GetLocalTime', b'OutputDebugStringA',
    b'GetKeyState', b'GetModuleHandleA', b'GetProcAddress',
]


# ------------------------------------------------------------------ linker
def compile_objects(probe, force=False):
    """Return the (byoh.obj, stubs.obj) to link.  The prebuilt objects in the
    package are what ships; they are rebuilt from byoh.c / stubs.S only when
    clang is on PATH AND a source is newer than its object (or --compile is
    given), and a compiler that cannot do it (a Linux clang without the
    Windows target, say - Steam Deck, Termux) is reported and the prebuilt
    objects are used as they are.  Nothing about the install depends on
    having a compiler."""
    cc = shutil.which('clang')
    cobj = os.path.join(HERE, 'byoh', 'byoh_probe.obj' if probe else 'byoh.obj')
    sobj = os.path.join(HERE, 'byoh', 'probe.obj' if probe else 'stubs.obj')
    src = os.path.join(HERE, 'byoh', 'byoh.c')
    asm = os.path.join(HERE, 'byoh', 'probe.S' if probe else 'stubs.S')

    def newer(a, b):
        return os.path.isfile(a) and (not os.path.isfile(b) or os.path.getmtime(a) > os.path.getmtime(b) + 1)

    want = force or newer(src, cobj) or newer(asm, sobj)
    if cc and want:
        cflags = ['--target=x86_64-pc-windows-msvc', '-Os', '-ffreestanding',
                  '-fno-builtin', '-nostdlib', '-fno-stack-protector',
                  '-funwind-tables', '-mno-red-zone', '-fno-jump-tables']
        if probe:
            cflags.append('-DBYOH_PROBE')
        try:   # build beside the shipped objects; they are replaced only when both compiles succeed
            if os.path.isfile(src):
                subprocess.check_call([cc, *cflags, '-c', src, '-o', cobj + '.new'])
            if os.path.isfile(asm):
                subprocess.check_call([cc, '--target=x86_64-pc-windows-msvc', '-c', asm, '-o', sobj + '.new'])
            for o in (cobj, sobj):
                if os.path.isfile(o + '.new'):
                    os.replace(o + '.new', o)
            print('  objects    : rebuilt from source with clang')
        except (subprocess.CalledProcessError, OSError) as e:
            for o in (cobj, sobj):
                if os.path.isfile(o + '.new'):
                    os.remove(o + '.new')
            print(f'  objects    : clang could not build them ({e}); using the prebuilt objects')
    elif want and not cc:
        print('  objects    : sources are newer than the prebuilt objects but clang is not '
              'installed - using the prebuilt objects')
    for o in (cobj, sobj):
        if not os.path.isfile(o):
            raise SystemExit(f'{o} is missing from the package and clang is not available to build it')
    return cobj, sobj


class Linker:
    """Concatenate the input objects' sections into one blob at a chosen RVA,
    resolve symbols, apply relocations."""

    # section merge order and 16-byte alignment
    def __init__(self, objs, base_rva, image_base):
        self.base_rva = base_rva
        self.image_base = image_base
        self.blob = bytearray()
        self.placed = []          # (coff, secidx1, blob_off)
        self.sym = {}             # name -> rva
        self.func_bounds = []     # (start_rva, end_rva) for .pdata (our text funcs)
        self.pdata_src = []       # (coff, sec) raw .pdata to relocate & append
        self.xdata_off = {}       # (coff, sec_idx) -> blob_off
        self.objs = objs

    def _emit_section(self, coff, sec):
        while len(self.blob) % 16:
            self.blob.append(0xCC if sec[0].startswith('.text') else 0)
        off = len(self.blob)
        self.blob += coff.section_bytes(sec)
        self.placed.append((coff, sec[7], off))
        return off

    def layout(self):
        # 1. .text from every object first (so relative calls stay in range)
        for coff in self.objs:
            for sec in coff.sections:
                if sec[0].startswith('.text'):
                    self._emit_section(coff, sec)
        # 2. rdata / data
        for coff in self.objs:
            for sec in coff.sections:
                if sec[0] in ('.rdata', '.data') or sec[0].startswith('.rdata$'):
                    self._emit_section(coff, sec)
        # 3. bss (zeroed)
        for coff in self.objs:
            for sec in coff.sections:
                if sec[0] == '.bss':
                    self._emit_section(coff, sec)
        # 4. xdata (needed by pdata)
        for coff in self.objs:
            for sec in coff.sections:
                if sec[0] == '.xdata':
                    self.xdata_off[(id(coff), sec[7])] = self._emit_section(coff, sec)
        # record symbol RVAs now that sections are placed
        placed_off = {(id(c), i): o for c, i, o in self.placed}
        for coff in self.objs:
            for s in coff.symbols:
                if s is None or s.section <= 0:
                    continue
                key = (id(coff), s.section)
                if key in placed_off:
                    self.sym.setdefault((id(coff), s.name),
                                        self.base_rva + placed_off[key] + s.value)

    def sym_rva(self, coff, name, externs):
        v = self.sym.get((id(coff), name))
        if v is not None:
            return v
        # search the other objects for a defined symbol of this name
        for other in self.objs:
            v = self.sym.get((id(other), name))
            if v is not None:
                return v
        if name in externs:
            return externs[name]
        raise SystemExit(f'unresolved symbol: {name}')

    def relocate(self, externs):
        placed_off = {(id(c), i): o for c, i, o in self.placed}
        for coff in self.objs:
            for sec in coff.sections:
                if (id(coff), sec[7]) not in placed_off:
                    continue
                sbase = placed_off[(id(coff), sec[7])]
                for va, symidx, typ in coff.relocs(sec):
                    sym = coff.symbols[symidx]
                    name = sym.name
                    if sym.section > 0 and (id(coff), sym.section) in placed_off:
                        target = self.base_rva + placed_off[(id(coff), sym.section)] + sym.value
                    else:
                        target = self.sym_rva(coff, name, externs)
                    field = sbase + va
                    site_rva = self.base_rva + field
                    if typ == IMAGE_REL_AMD64_REL32:
                        val = target - (site_rva + 4)
                        struct.pack_into('<i', self.blob, field, val + struct.unpack_from('<i', self.blob, field)[0])
                    elif typ in (IMAGE_REL_AMD64_REL32_1, IMAGE_REL_AMD64_REL32_5):
                        extra = 1 if typ == IMAGE_REL_AMD64_REL32_1 else 5
                        val = target - (site_rva + 4 + extra)
                        struct.pack_into('<i', self.blob, field, val + struct.unpack_from('<i', self.blob, field)[0])
                    elif typ == IMAGE_REL_AMD64_ADDR32NB:
                        cur = struct.unpack_from('<I', self.blob, field)[0]
                        struct.pack_into('<I', self.blob, field, (target + cur) & 0xFFFFFFFF)
                    elif typ == IMAGE_REL_AMD64_ADDR64:
                        cur = struct.unpack_from('<Q', self.blob, field)[0]
                        struct.pack_into('<Q', self.blob, field, self.image_base + target + cur)
                    else:
                        raise SystemExit(f'unhandled relocation type {typ} for {name}')

    def pdata_entries(self):
        """Collect (fn_start_rva, fn_end_rva, unwind_rva) from each object's
        .pdata, rebased into the new section."""
        placed_off = {(id(c), i): o for c, i, o in self.placed}
        out = []
        for coff in self.objs:
            for sec in coff.sections:
                if sec[0] != '.pdata':
                    continue
                raw = coff.section_bytes(sec)
                # .pdata entries are 12 bytes of RVAs into this object; the
                # relocations turned the fields into section+addend, which we
                # convert to our-section RVAs.
                relmap = {}
                for va, symidx, typ in coff.relocs(sec):
                    sym = coff.symbols[symidx]
                    if sym.section > 0 and (id(coff), sym.section) in placed_off:
                        relmap[va] = self.base_rva + placed_off[(id(coff), sym.section)]
                for k in range(0, len(raw), 12):
                    s, e, u = struct.unpack_from('<III', raw, k)
                    s += relmap.get(k, 0)
                    e += relmap.get(k + 4, 0)
                    u += relmap.get(k + 8, 0)
                    if s or e or u:
                        out.append((s, e, u))
        return out


# --------------------------------------------------- EngineTable population
# Field order MUST match struct EngineTable in byoh.c (all u32, packed).
TABLE_FIELDS = [
    'self_rva', 'magic', 'netmgr_ptr', 'netmgr_get', 'msg_registry', 'savedata',
    'msg_base_ctor', 'msg_hash_slot4', 'msg_nop', 'stream_ctor', 'stream_dtor',
    'write_bits', 'read_bits', 'streamprop_vtable', 'msg_vtable_base', 'field_ctor', 'vec_push',
    'mem_alloc', 'mem_free', 'mem_new', 'set_chunk', 'checkpoint_mgr', 'request_save',
    'iat_SHGetSpecialFolderPathA', 'iat_CreateFileA', 'iat_ReadFile', 'iat_WriteFile',
    'iat_CloseHandle', 'iat_FindFirstFileA', 'iat_FindNextFileA', 'iat_FindClose',
    'iat_GetFileSize', 'iat_CompareFileTime', 'iat_GetLocalTime',
    'iat_OutputDebugStringA', 'iat_GetKeyState', 'iat_GetModuleHandleA', 'iat_GetProcAddress',
]
# store_lo[10], store_hi[10] then sync_vk, piece_bytes, proto follow.

# ----------------------------------------------------------- engine builds
# Engine RVAs (image base 0x140000000), ONE TABLE PER GAME BUILD.  Steam
# replaces witn.exe on every game update and every address below moves, so
# the installer identifies the build first (PE link timestamp + .text size,
# which survive the widescreen mod's .wsave section and our own .byoh one),
# refuses anything it does not know, and then CROSS-CHECKS the chosen table
# against the executable (verify_build) before a single byte is written.
#
# Adding a build: run rebase_witn.py (objdump-based) against the old
# and the new stock witn.exe; it maps every entry below by matching
# normalised instruction sequences and reports whether each function body is
# still identical.  Paste the result here as a new entry.
#
# store_funcs: RVA ranges of the SaveData store routines; a call into
# ChunkIndexForPlayer whose return address lies inside one of them is a WRITE
# (the checkpoint storing a hero), anything else is a read.  Ranges are the
# full function extents, not .pdata chunks.

BUILDS = {
    # Launch build (linked 2026-07-24, Steam depot as shipped 2026-08-13).
    # witn.exe.original sha256 adf1753f4f182e3c4287eeea19ceddb5b91f3386c73d1d17b8f0b8171a9c219f
    1784922545: {
        'name': 'launch build (linked 2026-07-24)',
        'text_vsize': 0x9e46af,
        'eng': {
            'netmgr_get':   0x2b0900,     # * Session()/NetMgr singleton getter
            'netmgr_ptr':   0x1c68058,    # * the cached NetMgr pointer it fills
            'savedata':     0x1caf730,    # * SaveData header; 29 streams at +0x10
            'msg_registry': 0xb91688,     # Vec<Msg*>{items; u64 cap; u32 count@+0x10}
            'msg_base_ctor':0x0741d0,     # Msg base constructor
            'msg_hash_slot4':0x075600,    # base vtable slot 4 (hash)
            'msg_nop':      0x04ac60,     # 'ret 0'
            'stream_ctor':  0x05efc0,     # Stream constructor
            'stream_dtor':  0x05f0d0,     # Stream destructor
            'write_bits':   0x05f240,     # append bits
            'read_bits':    0x05f320,     # read bits
            'streamprop_vtable': 0xa02dd8,# StreamProperty vtable (SaveStateMsg's stream field: slot5=stream write, dtor frees 0x40).  Was 0x9f4268 = a scalar/int property vtable (only wrote 4 bytes), fixed in v1.2.
            'streamprop_write': 0x2b3900, # (verification only) what slot 5 of that vtable must hold
            'msg_vtable_base': 0x9f30b8,  # base Message vtable (83 slots of generic defaults); we copy it and override our 8 slots so a high-slot virtual call never reads past our table into garbage
            'field_ctor':   0x074150,     # field descriptor ctor
            'vec_push':     0x05ee90,     # Vec push_back
            'mem_alloc':    0x04d530,     # allocate
            'mem_free':     0x04d560,     # free
            'mem_new':      0x04d4e0,     # object allocate
            'set_chunk':    0x4d16b0,     # SaveData::SetChunk(this, idx, data, bytes): Reset + WriteBits
            'checkpoint_mgr':0x04a3a0,    # CheckpointMgr()
            'request_save': 0x42bdf0,     # RequestSave(mgr)
        },
        'store_funcs': [
            (0x4cf820, 0x4cfcda),   # store hero record   (12+slot)
            (0x4cffa0, 0x4d01f2),   # store group 15
            (0x4d0430, 0x4d0698),   # store group 18
            (0x4d0860, 0x4d09af),   # store inventory     (5+slot)
            (0x4d0a50, 0x4d0dcc),   # store group 23
            (0x4d07c0, 0x4d084f),   # store group 9
            (0x4d5020, 0x4d54bf),   # store group 9 (from the inventory loader)
            (0x4d2e30, 0x4d30c8),   # store whole player  (1+slot)
            (0x4d1730, 0x4d2e29),   # StoreAll (checkpoint)
        ],
    },
    # Patch 1 / v1.000.003 (linked 2026-08-19, on Steam 2026-09-15, changelist
    # 530219).  Every function below is instruction-for-instruction identical
    # to the launch build - only its address moved (.text grew by 0x1570 bytes
    # ahead of them; .rdata/.data/.pdata each slid 0x1000).
    # stock witn.exe sha256 1d6cdb1afe5478d5c72df473af5fd7091158e060bdc324d89a592866b0235aa9
    1787159334: {
        'name': 'Patch 1 / v1.000.003 (linked 2026-08-19)',
        'text_vsize': 0x9e5c1f,
        'eng': {
            'netmgr_get':   0x2b0c90,
            'netmgr_ptr':   0x1c69058,
            'savedata':     0x1cb0730,
            'msg_registry': 0xb92688,
            'msg_base_ctor':0x074550,
            'msg_hash_slot4':0x075980,
            'msg_nop':      0x04ae90,
            'stream_ctor':  0x05f340,
            'stream_dtor':  0x05f450,
            'write_bits':   0x05f5c0,
            'read_bits':    0x05f6a0,
            'streamprop_vtable': 0xa03df8,
            'streamprop_write': 0x2b3c90,
            'msg_vtable_base': 0x9f40d8,
            'field_ctor':   0x0744d0,
            'vec_push':     0x05f210,
            'mem_alloc':    0x04d8a0,
            'mem_free':     0x04d8d0,
            'mem_new':      0x04d850,
            'set_chunk':    0x4d2840,
            'checkpoint_mgr':0x04a5d0,
            'request_save': 0x42c530,
        },
        'store_funcs': [
            (0x4d0990, 0x4d0e4a),   # store hero record   (12+slot)
            (0x4d1110, 0x4d1362),   # store group 15
            (0x4d15a0, 0x4d1808),   # store group 18
            (0x4d19d0, 0x4d1b1f),   # store inventory     (5+slot)
            (0x4d1be0, 0x4d1f5c),   # store group 23
            (0x4d1930, 0x4d19bf),   # store group 9
            (0x4d61d0, 0x4d666f),   # store group 9 (from the inventory loader)
            (0x4d3fc0, 0x4d4258),   # store whole player  (1+slot)
            (0x4d28c0, 0x4d3fb9),   # StoreAll (checkpoint)
        ],
    },
    # Patch 2 / v1.000.004 (linked 2026-10-08, on Steam 2026-11-03, changelist
    # 558552).  Derived with rebase_witn.py from the Patch 1 table.  Every
    # table function is instruction-for-instruction identical to Patch 1 except
    # two store routines, both read by hand:
    #   * StoreAll: one constant (mov ecx,0x60 -> 0x63, the floor it clamps
    #     the counter at [this+0x588] to) - same length, same extent.
    #   * store group 9 (from the inventory loader): one helper call gained a
    #     third argument (mov r8d,1), so the function is 6 bytes longer -
    #     extent re-derived from .pdata (ends 0x4d7725).
    # Outside the table: ApplyPersistentBlock has a new prologue (see
    # APPLY_BLOCK_VARIANTS), and the build no longer imports
    # USER32!GetKeyState (see fill_table).  All 64 NetMgr vtable slots and
    # every other detour site are unchanged.
    # stock witn.exe sha256 68bc57f6fd464242a786360e1dd4d963769401e46aa47fc85085d0f0c9935ef2
    1791447717: {
        'name': 'Patch 2 / v1.000.004 (on Steam 2026-11-03)',
        'text_vsize': 0x9e80bf,
        'eng': {
            'netmgr_get':   0x2b0f10,
            'netmgr_ptr':   0x1c71698,
            'savedata':     0x1cb8d90,
            'msg_registry': 0xb9acc8,
            'msg_base_ctor':0x074750,
            'msg_hash_slot4':0x075b80,
            'msg_nop':      0x04b090,
            'stream_ctor':  0x05f540,
            'stream_dtor':  0x05f650,
            'write_bits':   0x05f7c0,
            'read_bits':    0x05f8a0,
            'streamprop_vtable': 0xa06ea8,
            'streamprop_write': 0x2b3f10,
            'msg_vtable_base': 0x9f7118,
            'field_ctor':   0x0746d0,
            'vec_push':     0x05f410,
            'mem_alloc':    0x04daa0,
            'mem_free':     0x04dad0,
            'mem_new':      0x04da50,
            'set_chunk':    0x4d38f0,
            'checkpoint_mgr':0x04a7d0,
            'request_save': 0x42d290,
        },
        'store_funcs': [
            (0x4d1860, 0x4d1d1a),   # store hero record   (12+slot)
            (0x4d1fe0, 0x4d2232),   # store group 15
            (0x4d2470, 0x4d26d8),   # store group 18
            (0x4d28a0, 0x4d29ef),   # store inventory     (5+slot)
            (0x4d2ac0, 0x4d2e3c),   # store group 23
            (0x4d2800, 0x4d288f),   # store group 9
            (0x4d7280, 0x4d7725),   # store group 9 (from the inventory loader)
            (0x4d5070, 0x4d5308),   # store whole player  (1+slot)
            (0x4d3970, 0x4d5069),   # StoreAll (checkpoint)
        ],
    },
}

# RequestSaveMsg::Handle - unique in the image, hands us CheckpointMgr() and
# RequestSave() for the cross-check (same signature the widescreen mod uses).
CSAVE = [
    0x48, 0x83, 0xEC, 0x28,                      # sub rsp,0x28
    0xE8, None, None, None, None,                # call Session()
    0x48, 0x8B, 0x08,                            # mov rcx,[rax]
    0x48, 0x8B, 0x91, 0xF8, 0x00, 0x00, 0x00,    # mov rdx,[rcx+0xF8]
    0x48, 0x8B, 0xC8,                            # mov rcx,rax
    0xFF, 0xD2,                                  # call rdx
    0x85, 0xC0,                                  # test eax,eax
    0x74, 0x11,                                  # je  +0x11
    0xE8, None, None, None, None,                # call CheckpointMgr()   <- [28]
    0x48, 0x8B, 0xC8,                            # mov rcx,rax
    0x48, 0x83, 0xC4, 0x28,                      # add rsp,0x28
    0xE9, None, None, None, None,                # jmp RequestSave        <- [40]
]
CSAVE_MGR, CSAVE_REQ = 28, 40


def build_id(path):
    """(PE link timestamp, .text VirtualSize) of an executable on disk - the
    GAME BUILD, unaffected by the sections the mods append."""
    with open(path, 'rb') as f:
        hdr = f.read(0x600)
    pe = struct.unpack_from('<I', hdr, 0x3C)[0]
    ts = struct.unpack_from('<I', hdr, pe + 8)[0]
    nsec = struct.unpack_from('<H', hdr, pe + 6)[0]
    opt = struct.unpack_from('<H', hdr, pe + 20)[0]
    for i in range(nsec):
        e = pe + 24 + opt + i * 40
        if hdr[e:e + 8].rstrip(b'\0') == b'.text':
            return ts, struct.unpack_from('<I', hdr, e + 8)[0]
    return ts, 0


def build_name(bid):
    b = BUILDS.get(bid[0])
    return b['name'] if b and b['text_vsize'] == bid[1] else f'unknown build {bid}'


def identify_build(pe):
    """Pick the BUILDS entry for this executable or refuse."""
    ts = struct.unpack_from('<I', pe.d, pe.pe + 8)[0]
    text = next((s for s in pe.secs if s[0] == '.text'), None)
    b = BUILDS.get(ts)
    if b is None or text is None or text[2] != b['text_vsize']:
        known = '\n'.join(f'    {k}  {v["name"]}' for k, v in BUILDS.items())
        raise SystemExit(
            f'this witn.exe is a game build Bring Your Own Hero {VERSION} does not know '
            f'(PE timestamp {ts}, .text size 0x{text[2] if text else 0:X}).\n'
            f'  Known builds:\n{known}\n'
            f'  The game has probably been updated since this version of the mod was made.\n'
            f'  Nothing was changed.  Get the newest version of the mod; if there is none\n'
            f'  yet, the game simply runs unmodded until there is.\n'
            f'  (For modders: derive the new table with rebase_witn.py and add it to BUILDS.)')
    return b


def _rel32_target(pe, off):
    """target RVA of a rel32 whose 4 bytes start at file offset off"""
    return pe.off2rva(off + 4) + struct.unpack_from('<i', pe.d, off)[0]


def _u64_at_rva(pe, rva):
    return struct.unpack_from('<Q', pe.d, pe.rva2off(rva))[0]


def verify_build(pe, build, sites=None):
    """Cross-check the chosen address table against the executable itself.
    Each check ties a table entry to something found by byte SIGNATURE, so a
    stale table can never be installed silently."""
    d, base = pe.d, pe.base
    eng = build['eng']
    fail = []
    def rd(rva, n):
        o = pe.rva2off(rva)
        return bytes(d[o:o + n])

    # netmgr_get:  sub rsp,28 / mov rax,[rip+netmgr_ptr]
    o = pe.rva2off(eng['netmgr_get'])
    if rd(eng['netmgr_get'], 7) != b'\x48\x83\xEC\x28\x48\x8B\x05':
        fail.append('netmgr_get prologue')
    elif _rel32_target(pe, o + 7) != eng['netmgr_ptr']:
        fail.append('netmgr_get does not read netmgr_ptr')

    # msg_nop is 'ret 0'
    if rd(eng['msg_nop'], 3) != b'\xC2\x00\x00':
        fail.append('msg_nop is not "ret 0"')

    # base Message vtable: slots 1-3 are msg_nop, slot 4 the hash
    vt = eng['msg_vtable_base']
    for s in (1, 2, 3):
        if _u64_at_rva(pe, vt + 8 * s) != base + eng['msg_nop']:
            fail.append(f'msg_vtable_base slot {s} != msg_nop')
    if _u64_at_rva(pe, vt + 32) != base + eng['msg_hash_slot4']:
        fail.append('msg_vtable_base slot 4 != msg_hash_slot4')

    # StreamProperty vtable slot 5 is the stream writer
    if _u64_at_rva(pe, eng['streamprop_vtable'] + 40) != base + eng['streamprop_write']:
        fail.append('streamprop_vtable slot 5 != streamprop_write')

    # CheckpointMgr() / RequestSave() from RequestSaveMsg::Handle's signature
    cs = find_unique(d, CSAVE, 'RequestSaveMsg::Handle')
    if _rel32_target(pe, cs + CSAVE_MGR + 1) != eng['checkpoint_mgr']:
        fail.append('checkpoint_mgr')
    if _rel32_target(pe, cs + CSAVE_REQ + 1) != eng['request_save']:
        fail.append('request_save')

    # SaveData: the lea before StoreAll in DoCheckpointSave
    st = find_unique(d, AFTER_STORE, 'DoCheckpointSave (after StoreAll)')
    if _rel32_target(pe, st + 3) != eng['savedata']:
        fail.append('savedata')
    # StoreAll itself is the last store_funcs range
    storeall = _rel32_target(pe, st + 12)
    if storeall != build['store_funcs'][-1][0]:
        fail.append('store_funcs[-1] is not StoreAll')

    # set_chunk prologue
    if rd(eng['set_chunk'], 23) != bytes([0x48,0x89,0x5C,0x24,0x08, 0x48,0x89,0x74,0x24,0x10,
                                          0x57, 0x48,0x83,0xEC,0x30, 0x8B,0xC2, 0x41,0x8B,0xD9,
                                          0x49,0x8B,0xF0]):
        fail.append('set_chunk prologue')

    # every store routine except StoreAll calls ChunkIndexForPlayer exactly once
    ci = find_unique(d, CHUNK_INDEX, 'SaveData::ChunkIndexForPlayer')
    ci_rva = pe.off2rva(ci)
    for lo, hi in build['store_funcs'][:-1]:
        n = 0
        for i in range(pe.rva2off(lo), pe.rva2off(hi) - 4):
            if d[i] == 0xE8 and _rel32_target(pe, i + 1) == ci_rva:
                n += 1
        if n != 1:
            fail.append(f'store range 0x{lo:X}-0x{hi:X} calls ChunkIndexForPlayer {n}x (want 1)')

    # plain sanity on the rest: each code entry starts on a non-padding byte
    for k in ('msg_base_ctor', 'stream_ctor', 'stream_dtor', 'write_bits', 'read_bits',
              'field_ctor', 'vec_push', 'mem_alloc', 'mem_free', 'mem_new'):
        if rd(eng[k], 1) == b'\xCC':
            fail.append(f'{k} points at padding')

    if fail:
        raise SystemExit('the address table for "' + build['name'] + '" does not match this '
                         'witn.exe:\n    ' + '\n    '.join(fail) +
                         '\n  Refusing to install.')
    return True


def fill_table(pe, blob, table_off, base_rva, probe, sync_vk, build, sites=None):
    ENG = build['eng']
    STORE_FUNCS = build['store_funcs']
    vals = {k: 0 for k in TABLE_FIELDS}
    vals['self_rva'] = base_rva + table_off
    vals['magic'] = 0x48594D49       # 'IMYH'
    for k, rva in ENG.items():
        if k in vals:
            vals[k] = rva
    # imports
    imp = {b'SHGetSpecialFolderPathA': 'iat_SHGetSpecialFolderPathA',
           b'CreateFileA': 'iat_CreateFileA', b'ReadFile': 'iat_ReadFile',
           b'WriteFile': 'iat_WriteFile', b'CloseHandle': 'iat_CloseHandle',
           b'FindFirstFileA': 'iat_FindFirstFileA', b'FindNextFileA': 'iat_FindNextFileA',
           b'FindClose': 'iat_FindClose', b'GetFileSize': 'iat_GetFileSize',
           b'CompareFileTime': 'iat_CompareFileTime', b'GetLocalTime': 'iat_GetLocalTime',
           b'OutputDebugStringA': 'iat_OutputDebugStringA', b'GetKeyState': 'iat_GetKeyState',
           b'GetModuleHandleA': 'iat_GetModuleHandleA', b'GetProcAddress': 'iat_GetProcAddress'}
    for nm, field in imp.items():
        slot = pe.import_iat(nm)
        if slot is None:
            if nm == b'GetKeyState':
                # Patch 2 dropped this import.  The sync key has read the
                # keyboard through user32!GetAsyncKeyState (found at run time
                # with GetModuleHandleA/GetProcAddress, both still imported)
                # since 1.6; GetKeyState was only the fallback.  0 tells
                # byoh.c there is no fallback on this build.
                print('  key input  : this build does not import GetKeyState - the sync key uses '
                      'GetAsyncKeyState, resolved at run time')
                slot = 0
            else:
                raise SystemExit(f'{nm.decode()} is not imported by this executable - this is a game '
                                 f'build the mod has not seen.  Nothing was changed.')
        vals[field] = slot
    out = bytearray()
    for k in TABLE_FIELDS:
        out += struct.pack('<I', vals[k])
    for i in range(10):
        out += struct.pack('<I', STORE_FUNCS[i][0] if i < len(STORE_FUNCS) else 0)
    for i in range(10):
        out += struct.pack('<I', STORE_FUNCS[i][1] if i < len(STORE_FUNCS) else 0)
    out += struct.pack('<III', sync_vk, 512, 2)   # proto 2: hero sets carry the whole-player chunk; must match PROTO in byoh.c
    # 1.10: the chat-name entries, all found by signature (0 in the probe build)
    out += struct.pack('<III', sites['name_table'] if sites else 0,
                       sites['name_invalid'] if sites else 0,
                       sites['steam_friends'] if sites else 0)
    blob[table_off:table_off + len(out)] = out


# ------------------------------------------------------------------- main
def _sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()


def install(exe, probe, sync_vk, compile_=False):
    coff_paths = compile_objects(probe, compile_)
    objs = [Coff(p) for p in coff_paths]
    data = bytearray(open(exe, 'rb').read())
    pe = PE(data)
    if any(s[0] == '.byoh' for s in pe.secs):
        raise SystemExit('this exe already has a .byoh section - --revert first')
    build = identify_build(pe)
    verify_build(pe, build)
    print(f'  game build : {build["name"]}')

    call_off, prev_rva = resolve_frame_call(pe)

    # geometry of the new section
    if pe.sectab + 40 * (pe.nsec + 1) > min(s[5] for s in pe.secs):
        raise SystemExit('no room in the PE header for another section')
    new_va = _align(max(va + max(vs, rs) for _n, _e, vs, va, rs, rp in pe.secs), pe.secalign)
    new_rp = _align(len(data), pe.filealign)

    lk = Linker(objs, new_va, pe.base)
    lk.layout()

    # externs the stubs reference in the engine
    externs = {'eng_pump_prev': prev_rva}
    sites = None
    if not probe:
        sites = resolve_full_sites(pe)
        externs.update({
            'eng_chunk_index_resume': sites['ci_resume'],
            'eng_invalid_handle': sites['invalid_handle'],
            'eng_register_flag': sites['reg_flag'],
            'eng_savestate_resume': sites['ss_resume'],
            'eng_addxp_resume': sites['ax_resume'],
            'eng_apply_resume': sites['ab_resume'],
            'eng_record_resume': sites['hr_resume'],
            'eng_name_resume': sites['nb_resume'],
            'eng_lobby_resume': sites['lr_resume'],
            'eng_give_resume': sites['gv_resume'],
        })
    lk.relocate(externs)

    # locate the EngineTable symbol E and fill it
    e_rva = lk.sym_rva(objs[0], 'E', {})
    fill_table(pe, lk.blob, e_rva - new_va, new_va, probe, sync_vk, build, sites)

    blob = lk.blob

    # .pdata: the game's unwind table plus ours, sorted (the lookup binary-
    # searches it).  It goes back into .pdata's raw block when it fits; when
    # it does not (1.11: the widescreen mod's entries plus our eleven exhaust
    # the slack on the launch build), the whole merged table is carried in
    # .byoh instead and the exception directory is pointed at it - any
    # readable section will do for the loader.
    pd_rva, pd_size = pe.datadir(3)
    pd_off = pe.rva2off(pd_rva)
    entries = [struct.unpack_from('<III', data, pd_off + i * 12) for i in range(pd_size // 12)]
    entries += lk.pdata_entries()
    entries = [x for x in entries if x[0]]
    entries.sort(key=lambda x: x[0])
    need = len(entries) * 12
    pdsec = next(s for s in pe.secs if s[0] == '.pdata')
    _n, pd_ent, pd_vs, pd_va, pd_rs, pd_rp = pdsec
    table_in_byoh = need > pd_rs
    if table_in_byoh:
        while len(blob) % 16:
            blob.append(0)
        table_off = len(blob)
        for s_, en, u in entries:
            blob += struct.pack('<III', s_, en, u)
    while len(blob) % pe.filealign:
        blob.append(0)

    # append the section
    if new_rp != len(data):
        data.extend(b'\0' * (new_rp - len(data)))
    data.extend(blob)
    e = pe.sectab + 40 * pe.nsec
    vsize = len(blob)
    data[e:e + 40] = (SEC_NAME + struct.pack('<IIII', vsize, new_va, len(blob), new_rp)
                      + b'\0' * 12 + struct.pack('<I', 0xE0000020))  # RWX, code
    struct.pack_into('<H', data, pe.nsec_off, pe.nsec + 1)
    struct.pack_into('<I', data, pe.opt + 56, _align(new_va + vsize, pe.secalign))  # SizeOfImage
    struct.pack_into('<I', data, pe.opt + 4,
                     struct.unpack_from('<I', data, pe.opt + 4)[0] + len(blob))      # SizeOfCode

    pe2 = PE(data)
    if table_in_byoh:
        pe2.set_datadir(3, new_va + table_off, need)
        print(f'  unwind     : {len(entries)} entries, table moved into .byoh at rva 0x{new_va + table_off:X} '
              f'(.pdata raw block holds {pd_rs // 12})')
    else:
        for i, (s_, en, u) in enumerate(entries):
            struct.pack_into('<III', data, pd_rp + i * 12, s_, en, u)
        # zero any slots between the new end and the old table end (within raw)
        for i in range(len(entries), pd_size // 12):
            struct.pack_into('<III', data, pd_rp + i * 12, 0, 0, 0)
        pe2.set_datadir(3, pd_va, need)
        struct.pack_into('<I', data, pd_ent + 8, max(pd_vs, need))     # grow VirtualSize

    # retarget the frame call into stub_frame
    stub = lk.sym_rva(objs[-1], 'stub_frame', {})
    struct.pack_into('<i', data, call_off + 1, stub - pe.off2rva(call_off + 5))

    if sites:
        def plant_call(off, target_rva, length):
            rel = target_rva - pe.off2rva(off + 5)
            data[off:off + length] = b'\xE8' + struct.pack('<i', rel) + b'\x90' * (length - 5)

        def plant_jmp(off, target_rva):
            rel = target_rva - pe.off2rva(off + 5)
            data[off:off + 5] = b'\xE9' + struct.pack('<i', rel)

        s_reg = lk.sym_rva(objs[-1], 'stub_register', {})
        s_st = lk.sym_rva(objs[-1], 'stub_after_store', {})
        s_ci = lk.sym_rva(objs[-1], 'stub_chunk_index', {})
        s_ss = lk.sym_rva(objs[-1], 'stub_savestate', {})
        s_cu = lk.sym_rva(objs[-1], 'stub_catchup_xp', {})
        plant_call(sites['reg_site'], s_reg, 10)
        plant_call(sites['store_site'], s_st, 10)
        plant_jmp(sites['ci_site'], s_ci)
        plant_jmp(sites['ss_site'], s_ss)
        data[sites['ss_site'] + 5:sites['ss_site'] + SAVESTATE_DISPLACED] = b'\x90' * (SAVESTATE_DISPLACED - 5)
        plant_call(sites['cu_site'], s_cu, CATCHUP_LEN)
        s_gv = lk.sym_rva(objs[-1], 'stub_give', {})
        plant_jmp(sites['gv_site'], s_gv)
        print(f'  reward     : GiveReward @ 0x{sites["gv_site"]:X} -> stub_give 0x{s_gv:X} '
              f'(resume 0x{sites["gv_resume"]:X}) - a companion is not handed a guest\'s XP total')
        s_lb = lk.sym_rva(objs[-1], 'stub_lobby', {})
        plant_jmp(sites['lr_site'], s_lb)
        data[sites['lr_site'] + 5:sites['lr_site'] + LOBBY_DISPLACED] = b'\x90' * (LOBBY_DISPLACED - 5)
        print(f'  lobby      : ClientRequestLobbyStateChangeMsg::Handle @ 0x{sites["lr_site"]:X} -> stub_lobby 0x{s_lb:X} '
              f'(resume 0x{sites["lr_resume"]:X}) - the host learns each guest\'s hero from the lobby')
        s_nm = lk.sym_rva(objs[-1], 'stub_name', {})
        plant_jmp(sites['nb_site'], s_nm)
        print(f'  chat name  : GetPlayerDisplayName @ 0x{sites["nb_site"]:X} -> stub_name 0x{s_nm:X} '
              f'(resume 0x{sites["nb_resume"]:X}; handle table 0x{sites["name_table"]:X}, '
              f'ISteamFriends helper 0x{sites["steam_friends"]:X}) - chat shows names, not PlayerN')
        for key, sym, disp in (('ax_site', 'stub_addxp', ADDXP_DISPLACED),
                               ('ab_site', sites['ab_stub'], sites['ab_disp']),
                               ('hr_site', 'stub_record', RECORD_DISPLACED)):
            tgt = lk.sym_rva(objs[-1], sym, {})
            plant_jmp(sites[key], tgt)
            data[sites[key] + 5:sites[key] + disp] = b'\x90' * (disp - 5)
            print(f'  fence      : {sym:19s} @ 0x{sites[key]:X} -> 0x{tgt:X} '
                  f'(resume 0x{pe.off2rva(sites[key]) + disp:X})')
        print(f'  register   : @ 0x{sites["reg_site"]:X} -> stub_register 0x{s_reg:X} '
              f'(flag 0x{sites["reg_flag"]:X})')
        print(f'  checkpoint : @ 0x{sites["store_site"]:X} -> stub_after_store 0x{s_st:X}')
        print(f'  chunk index: @ 0x{sites["ci_site"]:X} -> stub_chunk_index 0x{s_ci:X} '
              f'(resume 0x{sites["ci_resume"]:X})')
        print(f'  save state : SaveStateMsg::Handle @ 0x{sites["ss_site"]:X} -> stub_savestate 0x{s_ss:X} '
              f'(resume 0x{sites["ss_resume"]:X}) - a lent hero\'s state no longer lands on the host\'s hero')
        print(f'  xp catch-up: LoadAll @ 0x{sites["cu_site"]:X} -> stub_catchup_xp 0x{s_cu:X} '
              f'- a lent hero is not levelled to the host\'s party XP')

    # PE checksum: recompute only if the vendor had filled it
    if struct.unpack_from('<I', data, pe.opt + 64)[0]:
        struct.pack_into('<I', data, pe.opt + 64, 0)
        struct.pack_into('<I', data, pe.opt + 64, _checksum(data))

    with open(exe, 'wb') as f:
        f.write(data)
    print(f'  section    : .byoh at rva 0x{new_va:X} ({vsize} bytes), file off 0x{new_rp:X}')
    print(f'  frame hook : call @ 0x{call_off:X} -> stub_frame 0x{stub:X} '
          f'(chains previous target 0x{prev_rva:X})')
    print(f'  table      : EngineTable at rva 0x{e_rva:X}')
    print(f'  build      : {"PROBE (safe, read-only diagnostic)" if probe else "FULL"}')


def _checksum(data):
    total = 0
    pe = struct.unpack_from('<I', data, 0x3C)[0]
    csum_off = pe + 24 + 64
    for i in range(0, len(data) & ~1, 2):
        if i == csum_off or i == csum_off + 2:
            continue
        total += struct.unpack_from('<H', data, i)[0]
        total = (total & 0xFFFF) + (total >> 16)
    if len(data) & 1:
        total += data[-1]
        total = (total & 0xFFFF) + (total >> 16)
    return (total + len(data)) & 0xFFFFFFFF


def revert(exe):
    backup = exe + '.byohbak'
    if os.path.isfile(backup):
        if build_id(exe) != build_id(backup):
            raise SystemExit(f'{backup} is from {build_name(build_id(backup))} but the game is now '
                             f'{build_name(build_id(exe))} - restoring it would DOWNGRADE the game.  '
                             f'Use Steam\'s "Verify integrity of game files" instead.')
        shutil.copyfile(backup, exe)
        os.remove(backup)
        print(f'restored {exe} from {backup}')
        return
    # no backup: strip our section if we can
    data = bytearray(open(exe, 'rb').read())
    pe = PE(data)
    if not any(s[0] == '.byoh' for s in pe.secs):
        print('no .byoh section present - nothing to revert')
        return
    raise SystemExit('no .byohbak backup found; use the widescreen mod\'s '
                     '--revert or Steam "Verify integrity of game files"')


def log_hint():
    """where byoh.log lands - the game's save folder, which under Proton or
    Wine is inside the prefix (the game itself never knows the difference)"""
    if os.name == 'nt':
        return '%LOCALAPPDATA%\\Aspyr\\War in the North\\byoh.log'
    here = os.path.abspath(os.getcwd()).replace('\\', '/')
    i = here.lower().rfind('/steamapps/')
    if i >= 0:        # Steam Deck / Steam on Linux: the compatdata prefix beside the game
        return (here[:i] + '/steamapps/compatdata/2523770/pfx/drive_c/users/steamuser/'
                'AppData/Local/Aspyr/War in the North/byoh.log')
    return '<wine prefix>/drive_c/users/<user>/AppData/Local/Aspyr/War in the North/byoh.log'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exe', default='witn.exe')
    ap.add_argument('--probe', action='store_true',
                    help='install the read-only diagnostic build instead of the '
                         'full mod (writes only byoh.log)')
    ap.add_argument('--full', dest='probe', action='store_false',
                    help='the full Bring-Your-Own-Hero build (default)')
    ap.add_argument('--sync-key', default='0x76',
                    help='(full) virtual-key code that asks the host to save + '
                         'sync your hero (default 0x76 = F7)')
    ap.add_argument('--revert', action='store_true')
    ap.add_argument('--compile', action='store_true',
                    help='rebuild byoh/*.obj from source with clang before installing '
                         '(otherwise the prebuilt objects are used unless a source is newer)')
    a = ap.parse_args()

    # the version goes first in the output, so a pasted log always says which
    # release of the mod produced it
    print(f'Bring Your Own Hero {VERSION} - by Imyala (MIT licence)')
    if not os.path.isfile(a.exe):
        raise SystemExit(f'{a.exe} not found - run from the game folder or use --exe')
    if a.revert:
        revert(a.exe)
        return
    try:
        sync_vk = int(a.sync_key, 0)
    except ValueError:
        raise SystemExit('--sync-key must be a number like 0x76')

    backup = a.exe + '.byohbak'
    with open(a.exe, 'rb') as f:
        has_byoh = b'.byoh' in f.read(0x600)
    # A game update leaves a stock exe of a NEW build next to a backup of the
    # OLD one.  That backup must never be restored or built on again (it would
    # downgrade the game); park it under a build-tagged name and start fresh.
    if os.path.isfile(backup) and build_id(a.exe) != build_id(backup):
        if has_byoh:
            raise SystemExit(f'{a.exe} carries a .byoh section but {backup} is from a different '
                             f'game build ({build_name(build_id(backup))}) - use Steam\'s '
                             f'"Verify integrity of game files" to get a stock exe, then run again')
        keep = f'{backup}.build-{build_id(backup)[0]}'
        if os.path.exists(keep):
            os.remove(backup)
        else:
            os.replace(backup, keep)
        print(f'GAME UPDATE detected: {a.exe} is {build_name(build_id(a.exe))}; the old backup '
              f'({build_name(build_id(backup if os.path.exists(backup) else keep))}) is kept as {keep}')
    if has_byoh:
        if not os.path.isfile(backup):
            raise SystemExit(f'{a.exe} already carries a .byoh section but {backup} is '
                             f'missing - restore witn.exe (Steam verify) and run again')
        shutil.copyfile(backup, a.exe)          # upgrade in place: probe -> full etc.
        print(f'replaced the existing .byoh build (restored from {backup} first)')
    elif not os.path.isfile(backup):
        shutil.copyfile(a.exe, backup)
        print(f'backup written: {backup}')
    install(a.exe, a.probe, sync_vk, a.compile)
    if a.probe:
        print('done.  Launch the game; the probe writes to ' + log_hint())
    else:
        print('done.  Both players need this installed.  Log: ' + log_hint())


if __name__ == '__main__':
    try:
        main()
    except PermissionError as e:
        raise SystemExit(
            f'Windows would not let the installer write {os.path.basename(str(e.filename or "witn.exe"))}.\n'
            f'  1. Fully quit the game (and check Task Manager for a leftover witn.exe).\n'
            f'  2. If the game is installed under "Program Files", right-click the\n'
            f'     installer and choose "Run as administrator".\n'
            f'  3. If an antivirus or "Controlled folder access" is guarding the folder,\n'
            f'     allow Python there, then run this again.\n'
            f'  The game executable was not left half-written: it is only replaced in\n'
            f'  one go at the very end.')
