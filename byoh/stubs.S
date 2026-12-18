/* ============================================================
 *  War in the North - Bring Your Own Hero (BYOH)
 *  Author:  Imyala
 *  Version: 1.12.3
 *  Licensed under MIT. Copyright (c) 2026 Imyala.
 *  Keep this header intact in forks and redistributions.
 * ============================================================
 *
 * The twelve detours (one of them, ApplyBlock, in two per-build flavours).
 * Every eng_* symbol is resolved by witn_byoh.py to an
 * address inside witn.exe (rel32, so ASLR-safe); every byoh_* symbol is in
 * byoh.c.  Each stub carries SEH unwind data so the game's own exception
 * handling can still walk through it.
 */
    .intel_syntax noprefix
    .text

/* --- 1. SaveData::ChunkIndexForPlayer(save, player, base) -------------------
 * Entered by a jmp planted over the function's first instruction
 * (mov [rsp+8],rbx - exactly five bytes).  Reports the call to C, then
 * replays the displaced instruction and continues in the original.       */
    .globl stub_chunk_index
    .seh_proc stub_chunk_index
stub_chunk_index:
    push rcx
    .seh_pushreg rcx
    push rdx
    .seh_pushreg rdx
    push r8
    .seh_pushreg r8
    push r9
    .seh_pushreg r9
    sub  rsp, 0x28
    .seh_stackalloc 0x28
    .seh_endprologue
    mov  r9, [rsp + 0x28 + 0x20]        /* the engine caller's return address */
    call byoh_on_chunk_index            /* (save, player, base, caller) */
    add  rsp, 0x28
    pop  r9
    pop  r8
    pop  rdx
    pop  rcx
    mov  [rsp + 8], rbx                  /* displaced first instruction */
    jmp  eng_chunk_index_resume         /* original + 5 */
    .seh_endproc

/* --- 2. after DoCheckpointSave has stored the party into SaveData ----------
 * Planted as a call over 'mov rdx,[rbp+0x30] / cmp edx,[rip+X]' (10 bytes);
 * both are replayed here, so the flags the following je needs are intact.   */
    .globl stub_after_store
    .seh_proc stub_after_store
stub_after_store:
    sub  rsp, 0x28
    .seh_stackalloc 0x28
    .seh_endprologue
    call byoh_after_store
    add  rsp, 0x28
    mov  rdx, [rbp + 0x30]
    cmp  edx, dword ptr [rip + eng_invalid_handle]
    ret
    .seh_endproc

/* --- 3. message registration ------------------------------------------------
 * Planted as a call over 'mov dword [rip+flag],1' (10 bytes) at the end of
 * the game's own RegisterGameMessages, so our type id follows theirs.       */
    .globl stub_register
    .seh_proc stub_register
stub_register:
    sub  rsp, 0x28
    .seh_stackalloc 0x28
    .seh_endprologue
    call byoh_register
    add  rsp, 0x28
    mov  dword ptr [rip + eng_register_flag], 1
    ret
    .seh_endproc

/* --- 4. once per frame --------------------------------------------------------
 * Replaces App::Frame's call to PumpMessages (or whatever that call already
 * points at - the widescreen mod's hook, for instance - it is chained).      */
    .globl stub_frame
    .seh_proc stub_frame
stub_frame:
    sub  rsp, 0x28
    .seh_stackalloc 0x28
    .seh_endprologue
    call eng_pump_prev
    mov  [rsp + 0x20], eax
    call byoh_frame
    mov  eax, [rsp + 0x20]
    add  rsp, 0x28
    ret
    .seh_endproc

/* --- 5. SaveStateMsg::Handle entry (1.8) -----------------------------------
 * Entered by a jmp planted over the first 8 bytes of the handler
 * (push rbp / push rsi / lea rbp,[rsp-0x4f]).  Asks C whether the sender is
 * a client whose own hero is lent; if so the handler is skipped outright
 * (it would write that hero over the host's own), otherwise the displaced
 * prologue is replayed and the handler continues.                          */
    .globl stub_savestate
    .seh_proc stub_savestate
stub_savestate:
    push rcx
    .seh_pushreg rcx
    push rdx
    .seh_pushreg rdx
    push r8
    .seh_pushreg r8
    push r9
    .seh_pushreg r9
    sub  rsp, 0x28
    .seh_stackalloc 0x28
    .seh_endprologue
    call byoh_savestate_gate            /* (msg) -> 1 = swallow */
    add  rsp, 0x28
    pop  r9
    pop  r8
    pop  rdx
    pop  rcx
    test eax, eax
    jz   1f
    xor  eax, eax                       /* handled: nothing to do */
    ret
1:  push rbp                            /* displaced prologue */
    push rsi
    lea  rbp, [rsp - 0x4f]
    jmp  eng_savestate_resume           /* original + 8 */
    .seh_endproc

/* --- 6. LoadAll's XP catch-up read (1.8) ------------------------------------
 * Planted as a call over 'mov rax,[rbx] / mov edx,0x3e / mov rcx,rbx /
 * call [rax+0x18]' (14 bytes) - the read of one party member's XP.  rbx is
 * that member's stats component, rsi the entity; the result goes back in
 * xmm0 exactly as the virtual call's would.                                */
    .globl stub_catchup_xp
    .seh_proc stub_catchup_xp
stub_catchup_xp:
    sub  rsp, 0x28
    .seh_stackalloc 0x28
    .seh_endprologue
    mov  rcx, rbx                       /* stats  */
    mov  rdx, rsi                       /* entity */
    call byoh_catchup_xp                /* -> xmm0 */
    add  rsp, 0x28
    ret
    .seh_endproc

/* --- 7. AddXP entry (1.9) ----------------------------------------------------
 * Entered by a jmp over the first 9 bytes (push rsi / push rdi / push r14 /
 * sub rsp,0x40).  rcx = stats component, rdx = entity, xmm2 = amount; the
 * engine caller's return address is on top of the stack.  C traces it and
 * says whether to swallow the award.                                       */
    .globl stub_addxp
    .seh_proc stub_addxp
stub_addxp:
    push rcx
    .seh_pushreg rcx
    push rdx
    .seh_pushreg rdx
    push r8
    .seh_pushreg r8
    push r9
    .seh_pushreg r9
    sub  rsp, 0x48
    .seh_stackalloc 0x48
    .seh_endprologue
    movaps [rsp + 0x30], xmm2
    mov  r9, [rsp + 0x48 + 0x20]        /* the engine caller */
    call byoh_fence_addxp               /* (stats, entity, amount, caller) */
    movaps xmm2, [rsp + 0x30]
    add  rsp, 0x48
    pop  r9
    pop  r8
    pop  rdx
    pop  rcx
    test eax, eax
    jz   1f
    ret                                 /* swallowed */
1:  push rsi                            /* displaced prologue */
    push rdi
    push r14
    sub  rsp, 0x40
    jmp  eng_addxp_resume               /* original + 9 */
    .seh_endproc

/* --- 8. ApplyBlock entry (1.9) - the group-15 persistent block -> stats ------
 * Entered by a jmp over 'mov [rsp+0x10],rbx' (5 bytes).  rcx = block,
 * rdx = entity.                                                             */
    .globl stub_apply_block
    .seh_proc stub_apply_block
stub_apply_block:
    push rcx
    .seh_pushreg rcx
    push rdx
    .seh_pushreg rdx
    push r8
    .seh_pushreg r8
    push r9
    .seh_pushreg r9
    sub  rsp, 0x28
    .seh_stackalloc 0x28
    .seh_endprologue
    mov  r8, [rsp + 0x28 + 0x20]        /* the engine caller */
    call byoh_fence_apply               /* (block, entity, caller) */
    add  rsp, 0x28
    pop  r9
    pop  r8
    pop  rdx
    pop  rcx
    test eax, eax
    jz   1f
    ret                                 /* skipped */
1:  mov  [rsp + 0x10], rbx              /* displaced first instruction */
    jmp  eng_apply_resume               /* original + 5 */
    .seh_endproc

/* --- 8b. ApplyBlock entry on Patch 2 (1.12.2) ---------------------------------
 * Patch 2 / v1.000.004 rebuilt this function with a different prologue: it
 * now opens 'push rsi / push r14 / sub rsp,0x48' (8 bytes) and tests an
 * entity flag before doing anything.  Same arguments (rcx = block,
 * rdx = entity), same C gate; only the displaced bytes and the resume point
 * (original + 8) differ.  witn_byoh.py plants whichever of the two stubs
 * matches the executable in front of it.                                    */
    .globl stub_apply_block_p2
    .seh_proc stub_apply_block_p2
stub_apply_block_p2:
    push rcx
    .seh_pushreg rcx
    push rdx
    .seh_pushreg rdx
    push r8
    .seh_pushreg r8
    push r9
    .seh_pushreg r9
    sub  rsp, 0x28
    .seh_stackalloc 0x28
    .seh_endprologue
    mov  r8, [rsp + 0x28 + 0x20]        /* the engine caller */
    call byoh_fence_apply               /* (block, entity, caller) */
    add  rsp, 0x28
    pop  r9
    pop  r8
    pop  rdx
    pop  rcx
    test eax, eax
    jz   1f
    ret                                 /* skipped */
1:  push rsi                            /* displaced prologue */
    push r14
    sub  rsp, 0x48
    jmp  eng_apply_resume               /* original + 8 */
    .seh_endproc

/* --- 9. ApplyHeroRecord entry (1.9) - trace only -----------------------------
 * Entered by a jmp over the first 11 bytes (push rbx / push rsi / push rdi /
 * sub rsp,0x1f0).  rcx = SaveData, rdx = entity.                            */
    .globl stub_record
    .seh_proc stub_record
stub_record:
    push rcx
    .seh_pushreg rcx
    push rdx
    .seh_pushreg rdx
    push r8
    .seh_pushreg r8
    push r9
    .seh_pushreg r9
    sub  rsp, 0x28
    .seh_stackalloc 0x28
    .seh_endprologue
    mov  r8, [rsp + 0x28 + 0x20]
    call byoh_trace_record              /* (save, entity, caller) */
    add  rsp, 0x28
    pop  r9
    pop  r8
    pop  rdx
    pop  rcx
    push rbx                            /* displaced prologue */
    push rsi
    push rdi
    sub  rsp, 0x1f0
    jmp  eng_record_resume              /* original + 11 */
    .seh_endproc


/* --- 10. GetPlayerDisplayName(out, handle*) (1.10) - the chat name ------------
 * Entered by a jmp over the function's first instruction (mov [rsp+8],rbx,
 * five bytes).  rcx = the string object to fill {u16 *ptr, u32 len+1},
 * rdx = the player handle.  Order matters: the engine RELEASES the handle
 * on its way out, so C reads the user id first; then the engine builds its
 * "PlayerN" exactly as before (through name_tramp, which replays the
 * displaced instruction and continues at original+5 - our frame is a normal
 * caller's frame, so the engine's own rbx/rsi spills land in our shadow
 * space just as they would for any caller); then C swaps the string.     */
    .globl stub_name
    .seh_proc stub_name
stub_name:
    push rbx
    .seh_pushreg rbx
    push rsi
    .seh_pushreg rsi
    sub  rsp, 0x38
    .seh_stackalloc 0x38
    .seh_endprologue
    mov  rbx, rcx                       /* out     */
    mov  rsi, rdx                       /* handle* */
    call byoh_name_pre                  /* (out, handle*) -> eax = user id, or NAME_KEY_NONE */
    mov  [rsp + 0x20], eax
    mov  rcx, rbx
    mov  rdx, rsi
    call name_tramp                     /* the engine's own builder */
    mov  rcx, rbx
    mov  edx, [rsp + 0x20]
    call byoh_name_post                 /* (out, user id) */
    mov  rax, rbx                       /* the engine returns `out` in rax; so do we */
    add  rsp, 0x38
    pop  rsi
    pop  rbx
    ret
    .seh_endproc

/* the replayed first instruction, then straight into the engine: a leaf as
 * far as the unwinder is concerned, which is exactly what it is */
    .globl name_tramp
name_tramp:
    mov  [rsp + 8], rbx
    jmp  eng_name_resume


/* --- 11. ClientRequestLobbyStateChangeMsg::Handle entry (1.11) --------------
 * Entered by a jmp over the first 6 bytes (push rbx / sub rsp,0x30).
 * rcx = the message.  C reads the sender's hero pick; the handler then runs
 * exactly as before - nothing is swallowed or changed.                    */
    .globl stub_lobby
    .seh_proc stub_lobby
stub_lobby:
    push rcx
    .seh_pushreg rcx
    push rdx
    .seh_pushreg rdx
    push r8
    .seh_pushreg r8
    push r9
    .seh_pushreg r9
    sub  rsp, 0x28
    .seh_stackalloc 0x28
    .seh_endprologue
    call byoh_lobby_request             /* (msg) */
    add  rsp, 0x28
    pop  r9
    pop  r8
    pop  rdx
    pop  rcx
    push rbx                            /* displaced prologue */
    sub  rsp, 0x30
    jmp  eng_lobby_resume               /* original + 6 */
    .seh_endproc


/* --- 12. the reward giver (1.12) --------------------------------------------
 * GiveReward(entity, kind, name, amount) - entered by a jmp over its first
 * instruction (mov [rsp+0x20],rbx, five bytes).  The arguments are already
 * in rcx/rdx/r8/r9, so C sees them as they are; 1 = skip the whole thing
 * (nothing given, nothing shown), 0 = replay the displaced instruction and
 * let the engine carry on.                                                 */
    .globl stub_give
    .seh_proc stub_give
stub_give:
    push rcx
    .seh_pushreg rcx
    push rdx
    .seh_pushreg rdx
    push r8
    .seh_pushreg r8
    push r9
    .seh_pushreg r9
    sub  rsp, 0x28
    .seh_stackalloc 0x28
    .seh_endprologue
    call byoh_fence_give                /* (entity, kind, name, amount) */
    add  rsp, 0x28
    pop  r9
    pop  r8
    pop  rdx
    pop  rcx
    test eax, eax
    jz   1f
    xor  eax, eax                       /* swallowed: nothing was given */
    ret
1:  mov  [rsp + 0x20], rbx              /* displaced first instruction */
    jmp  eng_give_resume                /* original + 5 */
    .seh_endproc

    .section .rdata,"dr"
    .globl byoh_stub_credit
byoh_stub_credit:
    .asciz "Bring Your Own Hero - Imyala"
