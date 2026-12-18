#!/usr/bin/env python3
# ============================================================
#  War in the North - Bring Your Own Hero
#  Author:  Imyala
#  Version: 1.12.3
#  Licensed under MIT. Copyright (c) 2026 Imyala.
#  Keep this header intact in forks and redistributions.
# ============================================================
"""
Bring Your Own Hero - build byoh-apply.exe
==========================================
    python build-apply.py            (after make_delta.py)

Makes byoh-apply.exe (Windows / Winlator / GameHub) and, on a Linux host,
byoh-apply-deck (a static x86-64 binary for the Steam Deck) from the same
apply.c.

clang (x86_64-pc-windows-msvc target), llvm-dlltool and lld-link, all from
a stock LLVM install.  The result is a 64-bit console program with no C
runtime - kernel32 and user32's MessageBoxA only - so it runs under Wine,
Winlator and GameHub as well as Windows.
"""
__author__ = 'Imyala'
__license__ = 'MIT'
__credits__ = ['Imyala']
import os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'byoh')
OUT = os.path.join(HERE, 'byoh-apply.exe')
DEF_U32 = '''LIBRARY USER32.dll
EXPORTS
MessageBoxA
'''
DEF = '''LIBRARY KERNEL32.dll
EXPORTS
CreateFileA
ReadFile
WriteFile
CloseHandle
GetFileSizeEx
GetStdHandle
ExitProcess
VirtualAlloc
GetCommandLineA
'''


def main():
    cc = shutil.which('clang'); dt = shutil.which('llvm-dlltool'); ld = shutil.which('lld-link')
    if not (cc and dt and ld):
        raise SystemExit('needs clang, llvm-dlltool and lld-link on PATH')
    with tempfile.TemporaryDirectory() as td:
        deff = os.path.join(td, 'k32.def'); open(deff, 'w').write(DEF)
        lib = os.path.join(td, 'kernel32.lib')
        subprocess.check_call([dt, '-m', 'i386:x86-64', '-d', deff, '-l', lib])
        deff2 = os.path.join(td, 'u32.def'); open(deff2, 'w').write(DEF_U32)
        lib2 = os.path.join(td, 'user32.lib')
        subprocess.check_call([dt, '-m', 'i386:x86-64', '-d', deff2, '-l', lib2])
        objs = []
        for c in ('apply.c', 'delta_data.c'):
            o = os.path.join(td, c[:-2] + '.obj')
            subprocess.check_call([cc, '--target=x86_64-pc-windows-msvc', '-ffreestanding', '-nostdlib',
                                   '-fno-builtin', '-fno-stack-protector', '-Os', '-c', os.path.join(SRC, c), '-o', o])
            objs.append(o)
        subprocess.check_call([ld, '/subsystem:windows', '/entry:start', '/nodefaultlib', '/out:' + OUT, *objs, lib, lib2])
    print(f'wrote {OUT} ({os.path.getsize(OUT)} bytes)')
    # the same program as a native, static Linux binary for the Steam Deck
    deck = os.path.join(HERE, 'byoh-apply-deck')
    try:
        subprocess.check_call([cc, '-DAPPLY_POSIX', '-O2', '-w', '-static', '-o', deck,
                               os.path.join(SRC, 'apply.c'), os.path.join(SRC, 'delta_data.c')])
        st = shutil.which('strip')
        if st:
            subprocess.call([st, deck])
        print(f'wrote {deck} ({os.path.getsize(deck)} bytes)')
    except (subprocess.CalledProcessError, OSError) as e:
        print(f'byoh-apply-deck not built ({e}) - needs a Linux host with a static libc')


if __name__ == '__main__':
    main()
