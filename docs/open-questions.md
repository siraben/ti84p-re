# Open questions and roadmap

The first two sections cover questions you can investigate with the ROM and an
emulator. The [hardware questions](#physical-hardware-work) need measurements
from identified calculators. Each link leads to the evidence for that subsystem.

## Static-analysis work

### Floating-point table semantics

What function do the eight rows at `02:7201` represent? Derive the relation
between the signed steps, the product from `02:7281`, and the final sine and
cosine. Check the residual and both coordinates, not just the display value.
See [Floating point](floating-point.md).

### Numerical calculus and finance

Identify the integration rule behind `4A83h` → `07:6365`. Which intervals does
it refine, and when does it report an error? Recover the root solver's update
and stopping rules. Trace finance commands from their callers rather than
assigning unidentified code on pages `33` and `3A` by proximity.
See [Solver and numerical methods](sub-solver-numeric.md).

### Graph raster details

- Find an OS state that selects `_DrawCirc2` for `Circle(`. Compare the 60
  segments with the [decoded schedule](sub-graphing.md#evidence-summary-and-open-items).
- Identify a caller of `_GrphCirc` and isolate that call in the `_CircCmd` trace.
- Compare thick, shade, animate and dotted styles. Vary `Xres`, the number of
  selected equations and the graph mode.

### TABLE evaluation

Trace the seven-row loop at `05:6205` with nonadjacent equations selected.
How does it choose an equation, compute X and evaluate the cell? Compare
parser errors in automatic and Ask modes. Test `TblRng` directly rather than
inferring its behavior from nearby comparisons. See [TABLE and Y-variables](sub-table-yvars.md).

### Statistics command families

Follow execution from the page-`38` parser into page `3A`. Identify the
DISTR algorithms, map the `3A:7DF4` pointers to test-menu entries and find
which tests store `TStat` at `3A:54D7`. Check candidate `PStat`–`SStat`
references against instruction boundaries and callers. Page `39` visits
while entering an expression may only draw it. See [Statistics](sub-statistics.md#remaining-questions).

### MathPrint runtime paths

Which template-editor state returns `0xFB` to `39:53A1`? Neither sequential
nor overlapping ALPHA and arrow presses did so in TilEm. Trace the window
advance at `39:5167` and the saved-operand dispatch at `39:59E0`/`39:59F9`
to `_FindAlphaUp` and `_FindAlphaDn`. Test arbitrary VAT sequences and
identify the two extra bytes in the page-`07` OP scratch registers.
See [MathPrint editor](sub-mathprint-editor.md#from-live-editor-state-to-settled-drawing).

### Matrix and list paths

Trace multiplication and inversion from parser entry to result. Check error
and archive behavior by command. For `seq(`, isolate numeric evaluation from
editor and parse-ahead visits. See [Matrices and lists](sub-matrix-list.md).

### Parser and archive residuals

Can a RAM assembly program call interactive BASIC commands or archived
programs through `_ParseInp`? Trace how the OS unwinds a direct call on error.
Use the [matched `_ParseInp` and `_ParseInpLastEnt` runs](sub-tibasic-examples.md#asm-to-basic)
as controls.

## Resident-runtime experiments

The compiled `Asm(` launcher, its `0x2000` internal-size cap, pointer repair,
archived lookup, scratch-buffer observations, and normal bank-A bcall restore
are documented. The following cases remain unresolved:

- Repeat the completed direct, unarchived compiled-launch heap snapshot under
  `_ExecAsm`, archived OS paths, and shell paths with boundary-size programs.
- Isolate scratch-buffer writes by bcall. Complete a successful
  `_DisableApd`/`_DelRes` guard run through `_GetKey`, ON-key handling, an OS
  error, APD, archive collection, link/USB, and shell interrupts.
- Run RAM-selector `0x83` guards through forced archive-GC, transfer, APD, and
  execution inside a Flash App. Probe selectors `0x84`–`0x87` on identified
  48 KiB and 128 KiB calculators; the bounded emulator matrix of normal
  workflows does not observe those selectors.
- Measure execution-protection ports and reset behavior on each ASIC. Recover
  Fullrene from an original artifact and test instruction fetch, operand read,
  stack access, and block copy at the same physical addresses.
- Repeat the direct-`Asm(` maximum-AppVar measurement with representative VAT
  states. Measure the same limit under shell move loaders and one- and
  multi-page Flash Apps.
- Force Flash-page, sector, and garbage-collection crossings while streaming an
  archived object. Reacquire its VAT result after each moving operation.
- Run one instrumented self-modifying payload under Ion, MirageOS, Doors CS, and
  zStart. Record peak RAM, self-lookup bytes, normal/error/forced-exit writeback,
  interrupt state, page selectors, and scratch restoration.
- Interrupt a two-slot AppVar update at each create, write, archive,
  garbage-collection, and delete boundary. Verify that startup selects the last
  committed generation.

## Physical-hardware work

The emulator pages distinguish ROM behavior from TilEm, Wabbitemu, and MAME
behavior. The items below require calculator measurements; emulator agreement
does not close them.

### Flash commands and interrupted collection

The Flash workers, top-boot geometry, archive-sector rotation,
certificate-sector journal, and all six ROM-written collector phases are
reconstructed. Cold TilEm and pinned Wabbitemu restart tests cover each phase,
but do not establish physical timing or power-loss guarantees. [confirmed]

On physical calculators:

- measure legal and illegal `0→1` programming, DQ toggle cadence, program and
  erase durations, erase suspend, and busy reads at all four top-boot boundaries;
- force DQ5 failure with `DE` first in Flash and then in restoring scratch RAM
  to test the worker's undocumented reset write; and
- cut power at each phase boundary and during active program and erase commands.

The reconstructed paths and emulator results are in [Flash memory](flash-memory.md)
and [Variables, archive and unarchive](sub-vat-archive.md#flash-garbage-collector-confirmed).

### Two-wire link and USB

Determine why the legacy backup path normalizes the restored system-flags word
at `0x89F0` to `0x0063`. The destination, section bounds, checksum coverage, and
affected indexed bits are pinned; the unresolved question is whether the value
is a canonical post-restore state or a compatibility state. [confirmed]

On physical calculators:

- measure port-`0x00` pull-ups, thresholds, rise times, both CPU-speed timeout
  durations, and the both-low pulse's voltage and duration;
- run the read-only USB snapshot on identified TA2 and TA3 units, connected and
  disconnected, before testing ports `0x49`, `0x51`, and `0x52`;
- test the FDRC-family register hypothesis, port `0x4B`, and the port-`0x4F`/`0x50`
  setup sequence;
- capture port-`0x5A` presentation traffic to test the proposed two-byte
  endpoint-2 LCD packets and host-mode dependency; and
- trace endpoint payload transfer and flash programming on OS 2.55MP and boot
  1.03. A [historical capture](sub-usb-asic.md#usb-traffic-during-an-os-transfer)
  records the host-side OS transfer on a Silver Edition running OS 2.40 with boot 1.00.

The prepared [raw two-wire link probe](hardware-probes.md#raw-two-wire-link-probe)
measures digital settling but not analog voltage or pull-up behavior. See
[Two-wire link port hardware](link-port-hardware.md#resolved-findings-and-open-hardware-tests),
[Link transfer](sub-link-transfer.md#open-items), and
[USB ASIC and link assist](sub-usb-asic.md#limits).

### MD5 accelerator

Run the [MD5 edge probe](hardware-probes.md#md5-edge-probe) on TA2 and TA3 units.
Add reset-retention and I/O wait-state measurements. The valid 64-step path,
boot API, TilEm and Wabbitemu models, and MAME's missing port block are already
reconciled in [MD5 accelerator and boot API](md5-hardware.md).

### Memory-mapper overlays

Determine whether ports `0x27` and `0x28` remain active in paired mode, whether
the `0xFB64` cutoff exists in the ASIC, and whether forced
[execution-protection overlays](execution-protection.md#mapping-and-forced-overlays)
follow the underlying window or a forced RAM page. The boot transition, selector
modes, and emulator differences are in [Paging](paging.md). Run the guarded
[mapper-overlay probe](hardware-probes.md#mapper-overlay-probe) on identified
TA2 and TA3 units.

### Bus timing and LCD controller

On TA2 and TA3 controller revisions:

- measure every port-`0x2E` access class, CPU-speed readback, and actual clock
  frequency;
- characterize port-`0x2D` low-power behavior and the port-`0x2F` mode-3 timer
  prescaler;
- measure LCD read-versus-write ready timing and controller-specific minimum
  delays; and
- test hidden-column bounds and status-read pointer behavior.

Use the [memory-bus timing probe](hardware-probes.md#memory-bus-timing-probe),
[prefix-M1 probe](hardware-probes.md#prefix-m1-timing-probe), and
[programmable-timer probe](hardware-probes.md#programmable-timer-physical-probe).
The [LCD-controller probe](hardware-probes.md#lcd-controller-probe) covers the
digital ready and hidden-column cases without issuing analog or power commands.
The established decode and emulator differences are in
[Bus timing and wait states](bus-timing.md) and
[LCD controller and display bus](lcd-hardware.md).

### ASIC identity, RAM, protection, and GPIO

Run the [battery-level probe](hardware-probes.md#battery-level-probe) and
[raw battery-selector probe](hardware-probes.md#raw-battery-selector-probe)
through upward and downward voltage sweeps on TA1, TA2, and TA3 units. Correlate
the [RAM alias probe](hardware-probes.md#ram-alias-probe) results and port-`0x15`
byte with PCB date and ASIC marking rather than assuming that a TA label fixes
RAM capacity.

Also test protected-register readback and high-value behavior, violation and
warm/cold reset behavior, the [execution-fetch suite](hardware-probes.md#execution-protection-fetch-probes),
port-`0x39` direction polarity, and port-`0x3A` electrical signals. See
[ASIC status, identity, protection, and GPIO](asic-status-gpio.md) and
[Execution protection](execution-protection.md).

### Timers, keypad, and interrupts

On TA2 and TA3 units:

- distinguish timer divisors `33`/`328`/`3277` from the emulator values
  `32`/`327`/`3276`;
- test the port-`0x2F` prescaler, counter zero, first- versus second-expiry
  status bit 2, and programmable-timer `HALT` behavior;
- run the [RTC rollover probe](hardware-probes.md#rtc-rollover-coherence-probe),
  then test disabled RTC reads and the larger `0x00FFFFFF` → `0x01000000`
  carry with a separately guarded mutating artifact;
- run the [keypad settling probe](hardware-probes.md#keypad-settling-probe) with
  worst-case chords, then measure switch bounce and ON-key edges separately;
- determine which ON and link transitions wake low power; and
- test whether simultaneous legacy requests are coalesced by the port-`0x03`
  clear-on-zero sequence and which timer configurations wake `HALT`.

See [Clock, timers, and power](clock-timers-power.md),
[Keypad and ON-key hardware](keypad-on-hardware.md#resolved-findings-and-open-hardware-tests),
and [Interrupts](interrupts.md#emulator-comparison).
Use the guarded [interrupt wake
probe](hardware-probes.md#interrupt-halt-probe) for the programmable-versus-
watchdog discriminator; ON, link, and electrical edge cases remain separate.

## Reproduction paths

Static work can extend the headless pipeline in `tools/` and rebuild with
`tools/build.sh`. Regions the decompiler leaves unanalyzed should be reduced
from raw bytes and reconciled with the generated database. Hardware work should
use the restoring probes in [Hardware probes](hardware-probes.md) and record the
calculator revision, PCB date, and ASIC marking with each result.
