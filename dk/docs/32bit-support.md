# 32-bit Support for `dk.dll`

> **Status:** Implementation in progress (Phases 1–3 started, see [§8](#8-implementation-log) for detailed log).
> **Snapshot date:** 2026-06-14 (audit), updated 2026-06-15 (implementation)
> **Upstream reference:** `long123king/dk` v1.0.4 (2026-03-22), source at `/tmp/dk-main/`
> **Audience:** Maintainers of `long123king/dk` and this wrapper (`dk-mcp-design`).

---

## 8. Implementation Log

## TL;DR

`dk.dll` is **x64-only in practice**, even though `dk.vcxproj` declares Win32
(x86) configurations. The Win32 configs in the vcxproj are **stubs**: no
`IncludePath`, no `LibraryPath`, no `dbgeng.lib` link dependency. The CI
workflow only builds `Platform=x64`. There is no source code in `dk-main`
that detects the target pointer size at runtime — every assumption is
hard-coded for 64-bit.

To support 32-bit, we need a phased migration. The good news: many changes
are mechanical (use `size_t`/`uintptr_t` instead of `uint64_t` in size-only
contexts), the architecture is mostly already pointer-sized via `size_t`,
and a clean design is to add a single **"target pointer size" introspection
helper** at extension-init time and route the rest through it.

The Python wrapper (`dk-mcp-design`) can land partial 32-bit awareness
**without any C++ changes** by reading the `pointerSize` field from
`/api/capabilities` and adding arch-aware input validation.

---

## 1. WinDbg extension architecture

Per Microsoft Learn, [Building DbgEng Extensions](https://learn.microsoft.com/en-us/windows-hardware/drivers/debugger/building-dbgeng-extensions):

- A debugger extension is a **DLL built against `dbgeng.h` + `engextcpp.hpp`**.
- The DLL's **bitness must match the host debugger's bitness** (the WinDbg
  or KD process running on the host), **not the target's**. A 64-bit
  debugger loads 64-bit extensions; a 32-bit debugger loads 32-bit
  extensions.
- Modern Windows SDK ships **both** x86 and x64 versions of the debugger
  in `C:\Program Files (x86)\Windows Kits\10\Debuggers\x86\` and `…\x64\`.
- Per [Choosing 32/64-bit Debugging Tools](https://learn.microsoft.com/en-us/windows-hardware/drivers/debugger/choosing-a-32-bit-or-64-bit-debugger-package):
  for live user-mode debugging of 32-bit code on a separate target machine,
  you need the 32-bit debugger package + a 32-bit extension DLL.

### 1.1 Two meanings of "32-bit support"

| Scenario | Debugger | Target | Required build of `dk.dll` |
|----------|----------|--------|----------------------------|
| Native 64-bit debug | x64 WinDbg | 64-bit process | x64 `dk.dll` (works today) |
| WOW64 debug (32-bit on 64-bit OS) | x64 WinDbg | 32-bit process | x64 `dk.dll` (works today — dbgeng handles cross-bitness) |
| **Native 32-bit debug** | **x86 WinDbg** | **32-bit process (no WOW64)** | **x86 `dk.dll` (does not exist today)** |

This document targets scenario 3: producing a buildable **x86** `dk.dll`.
Scenarios 1 and 2 already work; we'll also tighten the wrapper to make
that explicit.

---

## 2. Current state of `long123king/dk`

- `dk.vcxproj` declares 4 configurations: `Debug|Win32`, `Release|Win32`,
  `Debug|x64`, `Release|x64`.
- **Only x64 builds actually link.** The Win32 configs have:
  - No `<IncludePath>` pointing at the debugger SDK
  - No `<LibraryPath>` pointing at `Debuggers\lib\x86`
  - No `<AdditionalDependencies>dbgeng.lib</AdditionalDependencies>` in the
    Link block
  - No `<LanguageStandard>stdcpp20</LanguageStandard>` (x64 only) — needed
    for `std::format` and structured bindings
  - No `<AdditionalOptions>/D _HAS_STD_BYTE=0</AdditionalOptions>` —
    workaround for `std::byte` clash with `winnt.h`
- `.github/workflows/build.yml` only does
  `msbuild … /p:Platform=x64` and uploads only
  `x64\Configuration\dk.dll`.

---

## 3. 32-bit incompatibilities in source

22 distinct issues, categorized by severity:

- **[H]** hard blocker (compile error or wrong results on 32-bit)
- **[M]** medium (works in WOW64, broken in native 32-bit)
- **[L]** low (cosmetic, would format 8-byte addresses with leading zeros
  on 32-bit)

### 3.1 Register name hardcoding [H]
**File:** `dk_server.cpp:2019–2029`
```cpp
{"rax", {"rax", "Rax", "RAX"}}, … {"rip", {"rip", "Rip", "RIP", "pc", "Pc", "IP"}},
{"r8", {"r8", "R8"}}, {"r9", {"r9", "R9"}}
```
On x86 the GPRs are `eax, ecx, edx, ebx, esp, ebp, esi, edi, eip`. R8/R9
don't exist.

### 3.2 4-level page-table math [H]
**Files:** `page.cpp:72–85, 102–114, 131, 159, 176`, `memory.cpp:1359–1363, 1367–1370, 1470, 1501`
```cpp
size_t pxe_index = (addr >> 39) & 0x1FF;   // PML4 index — only AMD64
size_t ppe_index = (addr >> 30) & 0x1FF;   // PDPT — AMD64
size_t pde_index = (addr >> 21) & 0x1FF;   // PD
size_t pte_index = (addr >> 12) & 0x1FF;   // PT
EXT_F_READX<size_t>(cr3 + pxe_index * 8);  // 8-byte read stride
```
32-bit PAE uses 3-level paging with different bit positions:
`>> 30 / 21 / 12` (PDE/PT only; PDPTR is loaded into CR3 directly as 4
entries).

### 3.3 `PTE64` struct hard-coded [H]
**File:** `page.h:12–73`
The struct is named `PTE64`, has bitfields totaling 64 bits, and is
initialized by `memcpy(this, &source, 8)`. The bit layout is identical for
AMD64 and 32-bit PAE, but the **name and 8-byte size assumption** are
x64-specific. The PFN field is 28 bits on AMD64 vs 20 bits on 32-bit PAE.

### 3.4 `analyze_qword()` reads 8 bytes per slot [H]
**Files:** `memory.cpp:1270, 1397, 1406, 1470, 1501`; `MemoryAnalyzer.cpp:12, 162–166`
```cpp
void analyze_qword(size_t value) { ... *(size_t*)(buffer + i * 8) ... }
uint64_t* qwords = (uint64_t*)m_data.data();
for (auto i = 0; i < m_len / 8; i++) { uint64_t qw = *(qwords + i); ... }
```
On a 32-bit target, `size_t` is 4 bytes, so this would read dwords but
with `analyze_qword` semantics (pointer dereferences, page-table math).
Result: half the data is misaligned or wrong. Needs a
target-pointer-size-aware analyzer.

### 3.5 Hard-coded 8-byte `memcpy` of PTE [H]
**File:** `page.h:33`
```cpp
PTE64(size_t source) { memcpy(this, &source, 8); }
```
`size_t` is 4 on x86 → reads only 4 bytes, but the struct expects 8.
**32-bit PAE PTEs are 8 bytes**, so this needs `sizeof(size_t)`-aware read.

### 3.6 `as_qword` command name is misleading [H]
**File:** `memory.cpp:51`
```cpp
DEFINE_CMD(as_qword)
```
This name is wrong for 32-bit (would be `as_dword`). We need an aliasing
layer: `as_qword` keeps its name for 64-bit sessions, `as_dword` for
32-bit. Or rename internally to `as_pointer` and dispatch.

### 3.7 Hard-coded x64 register read in analyze [M]
**File:** `memory.cpp:1247, 1252, 1257, 1262`
```cpp
analyze_qword(rcx); analyze_qword(rdx); analyze_qword(r8); analyze_qword(r9);
```
These are x64 calling convention argument registers; not present on x86.

### 3.8 `std::format` requires C++20 [L]
**File:** `hexsvg.cpp:24`, plus many other files
The x64 config sets `<LanguageStandard>stdcpp20</LanguageStandard>`. The
Win32 config doesn't. `std::format` works on VS 2022 17.5+ in both
arches, but the project must opt in.

### 3.9 `_HAS_STD_BYTE=0` workaround not applied to Win32 [L]
The flag disables C++17 `std::byte` to avoid conflict with `winnt.h`'s
`byte`. If Win32 builds without this flag, the entire project fails to
compile when `winnt.h` is included after a `<cstddef>` include.

### 3.10 `0x7fffffff0000` user-mode address cap [L]
**Files:** `usermode.cpp:235, 329, 409, 504, 576`, `dk_server.cpp:4155, 4196, 4244`
```cpp
ULONG64 end = 0x7fffffff0000;
```
This is the 32-bit user-mode address ceiling — it's the right default for
both 32-bit and WOW64. But for a 64-bit-only build, it would skip the
entire high half. Not a blocker for 32-bit support, but the
documentation/comments are misleading.

### 3.11 `0xFFFFFFFFFFE00000` mask [H]
**File:** `page.cpp:131`
Hard-coded 64-bit mask. Would need to be `0xFFC00000` for 32-bit PAE
(2 MB large page mask).

### 3.12 `DK_MGET_PVAL<uint64_t, VT_UI8>` for `ImageBaseAddress` [M]
**File:** `dk_server.cpp:3407, 3413, 3426, 3428`
Hard-coded `uint64_t` for image base. On 32-bit, this is
`uint32_t, VT_UI4`.

### 3.13 Default search range constants [L]
**Files:** `dk_server.cpp:4212, 4262`, `memory.cpp:2582`, `usermode.cpp:235`
`0x8000000` (128 MB) is a reasonable chunk size for both, but should be
documented as "32-bit default range".

### 3.14 %I64x / %llx / %lx format specifiers [L]
**Files:** `page.cpp:144, 146`, `dk_server.cpp` (extensive), others
These are mostly safe (`%I64x` is explicit 64-bit) but `%p` is the only
pointer-size-safe choice. A focused audit would catch ~30+ callsites
that should use `PRIxPTR` or `%p`.

### 3.15 `size_t` is correct everywhere it appears [✓]
**Files:** `MemoryAnalyzer.h` and most of `hexsvg.cpp`/`svg/`
The author **correctly used `size_t`** in most data-structure fields. This
is the one place where 32-bit support is essentially free — `size_t` is 4
on x86 and 8 on x64, and the code naturally adapts.

### 3.16 `EXT_F_READX<size_t>` is correct [✓]
**File:** `memory.cpp`, `page.cpp` widely
Already uses `size_t` template parameter, so the call size adapts.

### 3.17 Build matrix stub [H]
**File:** `dk.vcxproj` (Win32 configs)
The Win32 configs need: `IncludePath`, `LibraryPath` with `lib\x86`
subdir, `dbgeng.lib`, `LanguageStandard>stdcpp20`, `_HAS_STD_BYTE=0` flag.

### 3.18 CI workflow [H]
**File:** `.github/workflows/build.yml`
Only runs `Platform=x64`. Needs a `Platform: [x64, Win32]` matrix.

### 3.19 `engextcpp.cpp` patches [L]
**File:** README step 2 mentions 3 patches to `engextcpp.cpp` to make it
compile with strict warnings
The patches (`const_cast<PSTR>` etc.) apply to both arches — no change
needed.

### 3.20 SVG visualizer assumes 16-digit addresses [L]
**Files:** `hexsvg.cpp`, `page.cpp:90–95, 130, 144–146`
Uses `std::setw(18)` for column alignment. On 32-bit, addresses are at
most 10 hex digits, so the columns will have leading spaces instead of
zeros. Cosmetic, but the user explicitly mentioned SVG is "8 bytes
aligned" so they care.

### 3.21 0x1000/0x200/0x10000 constants are arch-agnostic [✓]
These page-table/walk constants are correct for both modes.

### 3.22 Address printout width 16/18 [L]
**Files:** `page.cpp:90–95, 130, 144–146`, `dk_server.cpp:3517` (FormatHex)
The DML `<link>` commands use `%I64x` and `FormatHex` uses `uint64_t`. The
width is consistent for both arches.

---

## 4. Migration plan (3 phases)

### Phase 1: Make Win32 build link

Pure build-system work. **Zero source-code changes.**

1. **`dk.vcxproj`**: add `<PropertyGroup>` blocks for `Debug|Win32` and
   `Release|Win32` that set:
   - `<WindowsSDKDebuggerLibPath>` → `…\Debuggers\lib\x86` (per-platform,
     not a single default)
   - `<IncludePath>` and `<LibraryPath>` from these
   - `<LanguageStandard>stdcpp20</LanguageStandard>`
   - `<AdditionalOptions>/D _HAS_STD_BYTE=0</AdditionalOptions>`
   - In the Link block: `<AdditionalDependencies>dbgeng.lib</AdditionalDependencies>`
2. **CI matrix**: change `build.yml` to `Platform: [x64, Win32]`, fix the
   verifier to look in `Win32\Configuration\` and `x64\Configuration\`
   respectively. Upload both artifacts.
3. **First compile attempt** will surface whatever is still broken in the
   source.

### Phase 2: Mechanical 32-bit fixes

Targeted changes where the type system already gives us the right answer;
we just need to use it.

1. **Replace hard-coded `uint64_t` with `size_t` where the value is an
   in-process address or pointer-sized quantity.** The codebase already
   does this in most places (good!). The stragglers are mostly in:
   - `dk_server.cpp`: `DK_MGET_PVAL<uint64_t, VT_UI8>` for
     `ImageBaseAddress` (4 places) → template on `size_t` and
     `VT_UI4`/`VT_UI8` based on `sizeof(size_t)`
   - `memory.cpp:1367–1370`: `EXT_F_READX<size_t>(cr3 + pxe_index * 8)` —
     already correct, no change
2. **Use `PRIxPTR` / `%p` instead of `%I64x` / `%llx`** in `<link>`
   commands (page.cpp:144, 146, etc.)
3. **`std::format` works in both arches** with
   `<LanguageStandard>stdcpp20</LanguageStandard>` in Win32 too
4. **SVG address width**: parameterize on `sizeof(size_t)*2` (16 for
   64-bit, 8 for 32-bit) so columns align
5. **No-op for 64-bit** — these changes are all backwards-compatible

### Phase 3: Architecture-aware page-table + register handling

The hard part. **Two options:**

**Option A (recommended): runtime dispatch via `g_PointerSize` global**
- At `DebugExtensionInitialize`, call `m_PtrSize = m_Ifs->GetPointerSize()`
  (this is the standard dbgeng extension API that returns 4 or 8).
- Replace `PTE64` with `PTE` (no suffix), reading 4 or 8 bytes based on
  `g_PointerSize`.
- In `dump_page_info`, branch on `g_PointerSize`:
  - 8: AMD64 4-level paging (current logic)
  - 4 with PAE: 3-level PAE paging (`>> 30 / 21 / 12`, single 64-bit PTE
    size)
  - 4 without PAE: 2-level legacy paging (32-bit PDE/PT, 4-byte PTE size)
    — almost no Windows ≥Vista still does this; can be a "not supported"
    error
- Replace hard-coded GPR name table with a runtime selection based on
  `g_PointerSize == 8` → AMD64 names; else → x86 names. Both tables can
  live side-by-side as `const char*` arrays.
- `analyze_qword()` becomes `analyze_pointer_slot()` and reads
  `g_PointerSize` bytes per slot.

**Option B: full compile-time `#ifdef _WIN64` everywhere**
- Simpler mentally but doubles the binary's logic surface; harder to keep
  in sync. Recommend **A**.

**Recommendation: ship Option A in the wrapper-side first** — expose
`g_PointerSize` in `/api/capabilities` as `"pointerSize": 4` or `8`. The
Python wrapper then knows whether to expect `eax` vs `rax` in register
dumps, and can show that in `dk_capabilities` output. The MCP layer can
also do a sanity check on address widths in `dk_strings` / `dk_pe` /
`dk_page` / `dk_page_svg` — if a 32-bit session sends
`0xffffffff80000000`, that's a clear sign of a confused agent.

---

## 5. What this means for the `dk-mcp-design` Python wrapper

Three additions, **none of which require touching the C++ side first**:

### 5.1 Document the arch in the capabilities schema

Extend the existing `DkCapabilities` dataclass (in `envelope.py`) and
`dk_capabilities` tool to expose `pointerSize` and `addressBits`. Then
update `routes.py`'s `compute_advertised_tools()` to add an `arch` mode
tag. Tools like `dk_ttd_seek` and `dk_page` should be tagged for both
arches; `dk_pe` already supports 32-bit PE (`nt32` vs `nt64`); nothing
else needs arch-specific gating in the wrapper.

### 5.2 Validate address strings by arch

Add a small helper in `dk_http_client.py`:

```python
def _validate_address_param(name: str, value: str, pointer_size: int) -> None:
    """Raise DK_BAD_ARGUMENT if `value` doesn't fit the target's pointer size."""
    try:
        n = int(value, 16) if value.startswith("0x") else int(value, 16)
    except ValueError:
        return  # let the backend decide
    mask = (1 << (pointer_size * 8)) - 1
    if n & ~mask:
        raise DKBackendError(
            "DK_BAD_ARGUMENT",
            f"{name}={value} does not fit in {pointer_size*8}-bit address space",
        )
```

Call it on `dk_pe(image_base=...)`, `dk_page(address=...)`,
`dk_strings(range_start=...)`, `dk_vad(address=...)`,
`dk_page_table(address=...)`, etc. when `pointer_size == 4`.

### 5.3 Add tests for the new arch-aware path

A new test file `tests/test_arch_awareness.py` with a `MockClient` that
returns `pointerSize: 4` and verifies:
- addresses `> 0xffffffff` are rejected with `DK_BAD_ARGUMENT`
- addresses `≤ 0xffffffff` are accepted
- `dk_capabilities` surfaces `pointerSize`

---

## 6. Snapshots / risk

The tarball at `/tmp/dk-main/` is the live `main` branch snapshot
(2026-03-22 release, v1.0.4). All audit findings are based on that.
Since the `dk` repo is not under version control in this project, no
`rsync` snapshot of upstream is needed; the tarball itself is the audit
reference.

Risk levels per phase:
- **Phase 1** (build link): low — purely additive vcxproj edits
- **Phase 2** (mechanical fixes): low — types already mostly correct
- **Phase 3** (arch-aware logic): medium — touches core code, needs
  careful testing on real WinDbg sessions of both arches

---

## 7. Implementation order (this repo)

In-scope for **`dk-mcp-design` Python wrapper** (can land immediately, no
C++ needed):

1. Add `pointerSize` / `addressBits` to `DkCapabilities` and the
   `/api/capabilities` route response
2. Add `_validate_address_param()` helper
3. Wire it into address-taking methods (with the cap `0x7fffffff0000` for
   `usermode` searches on 32-bit)
4. Add `arch` mode tag in `routes.py` and update
   `compute_advertised_tools()`
5. Add `tests/test_arch_awareness.py`
6. Document the new schema in `dk/mcp/README.md`

Out-of-scope for this repo (requires changes to `long123king/dk`
upstream):

- Phase 1: vcxproj + CI fixes — submit PR to `long123king/dk`
- Phase 2: mechanical pointer-size fixes — submit PR to `long123king/dk`
- Phase 3: arch-aware dispatch — submit PR to `long123king/dk`

---

## 8. Implementation Log

> **Date:** 2026-06-15  |  **Working directory:** `/tmp/dk-main/` (rsync snapshot at `~/Backups/dk-mcp-design/<timestamp>/`)

### Python wrapper (`dk-mcp-design`) — all 6 items DONE

| # | Item | File(s) | Status |
|---|------|---------|--------|
| 1 | `pointerSize` / `addressBits` in `DkCapabilities` | `envelope.py` | ✅ |
| 2 | `validate_address_param()` helper | `dk_http_client.py` | ✅ |
| 3 | Address validation wired into all address-taking tools via `_a()` | `server.py` | ✅ |
| 4 | `arch` mode tag / `pointer_size` in `compute_advertised_tools()` | `routes.py` | ✅ |
| 5 | `tests/test_arch_awareness.py` (51 tests) | `dk/tests/` | ✅ |
| 6 | README documents arch awareness | `dk/mcp/README.md` | ✅ |
| — | `pointerSize`/`addressBits` surfaced explicitly in `get_capabilities()` response | `dk_http_client.py` | ✅ (added 2026-06-15) |

### C++ upstream (`/tmp/dk-main/`) — Phases 1–3 underway

#### Phase 1: Build system (DONE)
- `dk.vcxproj`: Win32 configs now set `IncludePath`, `LibraryPath` (lib\x86), `NotUsing` precompiled header, `stdcpp20`, `_HAS_STD_BYTE=0`, `dbgeng.lib`
- CI workflows: `build.yml` and `release.yml` now use `platform: [x64, Win32]` matrix
- `WindowsSDKDebuggerLibPath` renamed to `WindowsSDKDebuggerLibBase`; per-platform suffix appended in per-config PropertyGroups

#### Phase 2: Mechanical fixes (DONE)
- `page.h`: `memcpy(this, &source, 8)` → `memcpy(this, &source, sizeof(PTE64))`
- `page.cpp`: `constexpr int ADDR_HEX_WIDTH = sizeof(size_t) * 2 + 2` for address column widths
- `page.cpp`: `%I64x` DML links → `if constexpr (sizeof(size_t) == 8)` branching with `%I64x`/`%x`
- `page.cpp`: All `setw(18)`/`setw(16)` → `setw(ADDR_HEX_WIDTH)`
- `dk_server.cpp`: 4× `ImageBaseAddress`/`BaseAddress`/`Address` reads now try `VT_UI8` then fall back to `VT_UI4`
- `hexsvg.cpp`: SVG row header `{:016X}` → `if constexpr (sizeof(size_t) == 8)` branching for 8 vs 16 hex digits

#### Phase 3: Arch-aware dispatch (IN PROGRESS)
- `CmdExt.h` / `CmdExt.cpp`: Added `pointer_size()` method (cached, via `m_Control->GetPointerSize()`), `EXT_F_POINTER_SIZE` macro
- `CmdExt.h`: `HEX_ADDR`/`WHEX_ADDR`/`HEX_DATA`/`WHEX_DATA` macros now use `EXT_F_POINTER_SIZE * 2 + 2` instead of hardcoded 18
- `CmdExt.cpp`: `is_reg()` now selects x64 vs x86 register name table at runtime
- `dk_server.cpp`: `reg_aliases` now has `reg_aliases_x86` (eax..eip) alongside `reg_aliases_x64`
- `page.cpp`: `dump_page_info()` and `dump_pages_around()` now branch on `EXT_F_POINTER_SIZE` for 4-level AMD64 vs 3-level PAE paging
- `page.cpp`: Page mask (large-page alignment) uses runtime `EXT_F_POINTER_SIZE` check

#### Remaining Phase 3 work
- [x] `PTE64` → `PTE` rename (cosmetic, backward-compatible)
- [x] `memory.cpp`: `analyze_qword()` page-table walk → runtime dispatch on `EXT_F_POINTER_SIZE`
- [x] `memory.cpp`: `dump_args()` → arch-aware registers (rcx/rdx/r8/r9 → ecx/edx on x86)
- [x] `memory.cpp`: `dump_regs()` → arch-aware register name list (x64 vs x86)
- [x] `usermode.cpp`: Verified `0x7fffffff0000` usermode cap (explanatory comments added)
- [x] `usermode.cpp`: `usermode_regs()` → arch-aware registers + address width
- [x] `memory.cpp`: `as_dword` command alias added + registered in `CmdList.cpp` + `memory.h`
- [x] `%I64x` format specifiers: all `size_t` values cast to `(unsigned long long)` across pool.cpp, list.cpp, stack.cpp, session.cpp, module.cpp, token.cpp, type.cpp
- [ ] Real WinDbg testing on both x64 and x86 targets
