# Solver and numerical methods

The mapped numeric paths implement root finding, numerical differentiation,
and integration. Root and derivative callbacks repeatedly evaluate a stored
expression through the [calculation engine](sub-calculation.md) and
the [TI-BASIC interpreter](sub-tibasic.md). The bracketed root loop uses
safeguarded secant steps; integration uses an embedded 7/15 rule.

Raw opcode checks supply banked-page evidence where Ghidra does not recover a
complete function body.

## Solver errors [confirmed]

The numerical routines raise four dedicated errors. Each has a tiny page-0 raiser stub
that loads an error code into `A` and branches to `_JError` (`ram:2793`).

| Error | bcall | page-0 stub | code | Message |
|-------|-------|-------------|------|---------|
| `_ErrSignChange` | `0x44C5` | `ram:2749` → `_JError(0x98)` | `0x98` | NO SIGN CHNG |
| `_ErrIterations` | `0x44C8` | `ram:274D` → `_JError(0x99)` | `0x99` | ITERATIONS |
| `_ErrBadGuess`   | `0x44CB` | `ram:2751` → `_JError(0x9A)` | `0x9A` | BAD GUESS |
| `_ErrTolTooSmall`| `0x44CE` | `ram:2755` → `_JError(0x9C)` | `0x9C` | TOL NOT MET |

`error_name_table` (`07:6B81`) is indexed by
`(code − 0x88)`, so codes `0x88…0x9C` map to consecutive strings:

```text
07:6B81 SYNTAX(88) DATA TYPE(89) ARGUMENT(8A) DIM MISMATCH(8B) INVALID DIM(8C)
        UNDEFINED(8D) MEMORY(8E) INVALID(8F) ILLEGAL NEST(90) BOUND(91)
        WINDOW RANGE(92) ZOOM(93) LABEL(94) STAT(95) SOLVER(96) SINGULARTY(97)
        NO SIGN CHNG(98) ITERATIONS(99) BAD GUESS(9A) STAT PLOT(9B) TOL NOT MET(9C)
```

`SOLVER` (`0x96`) and `SINGULARTY` (`0x97`) are separate error messages.
Their names alone do not establish the exact predicate at each caller.

---

## Equation Solver and `solve(` root finder [confirmed]

The interactive **Equation Solver** app and the numeric `solve(` token share one
root-finding engine living on flash page `0x39`. (The Solver app's UI — the
`EQUATION SOLVER` / `eqn:0=` / `bound=` / `left-rt=` screen — is drawn from strings at
`06:6ABB`, loaded by code at `06:6286`/`06:62EA`/`06:66F3`.)

### Function-value evaluator `f(x)` [confirmed]

A callback, given the trial value in `OP1`, returns `f(x) = left − right`
of the equation. Located around `39:468F`:

1. `_CkValidNum` (`ram:1E9B`), then `_MovFrOP1` (`ram:1B0C`) stores the current guess into
   the solve variable (its data pointer is loaded from `(9306)`, in the expression-stack
   region — the bytes are `ED 5B 06 93` = `LD DE,(9306)`).
2. It installs the error handler at `39:46C7`, then re-evaluates the stored
   equation through `parse_inp_current_state_bjump` (`ram:391B`). The stub's
   inline descriptor targets `parse_inp_current_state` (`38:5992`), an interior
   entry in `_ParseInp` that preserves the already selected parser state.
3. The error filter at `39:46C7` inspects the error code in `A`: codes below `0x86`
   (`OVERFLOW`/`DIV BY 0`/`SINGULAR MAT`/`DOMAIN`) and `0x87` (`NONREAL ANS`) are
   swallowed by these comparisons:

   ```z80
   CP 0x87
   JR Z
   CP 0x86
   JP NC,0x2799
   ```

   This `x` is treated as a point where `f` is undefined, so the solver can step
   past it, while `0x86` (`BREAK`) and
   codes `≥ 0x88` are
   re-raised via `_JErrorNo` (`JP 2799`). Before returning a swallowed error,
   `fix_temp_count_bjump` (`ram:327F`) dispatches to `_FixTempCnt` (`07:4FEC`)
   to repair temporary-object accounting. This is why `solve(` can skip
   singularities inside the bracket without aborting. [confirmed]

The sign test `39:463A` reads `OP1.value.type` (`8478`) and `OP2.value.type` (`8483`), masks `0x80`
and XORs them: Z = same sign, NZ = opposite sign — the bracket sign-change predicate. [confirmed]

### Finding a bracket from zero [confirmed]

With default bounds and guess zero, the solver tries 0 and `1e-7`. It needs
**distinct residuals** before it can choose a direction. For `X²−2` the first
two residuals both round to −2. `39:41E9` keeps the right endpoint and moves
the left one halfway toward it. The helper at `4650` computes the half-step
before adding it to the moving point. After 40 midpoint evaluations the
aligned subtraction cancels to zero. The solver samples zero again, then
tries `2e-7` and `4e-7`. Only the latter changes the rounded residual.

At `42EA` the smaller absolute residual determines the direction. On the
improving path `430B`–`4317` doubles the displacement **from a fixed anchor**.
For `X+2` the anchor is `1e-7` and the successive probes are `−1e-7`,
`−3e-7`, `−7e-7`, not successive powers of two. A sign change at `4354`
transfers the last pair through `43A3`. The model reproduces every search
argument for `X+2` and the four powers below, including 67 evaluations per
power before the bracketed steps.

An undefined sample need not end the search. `40FF`–`414A` tries the other
side and bounds. With only one valid side, `4153` bisects toward it.
`4650` rejects a half-step no larger than `1e-13` times the magnitude of the
reference point, or `1e-99` at zero (`46EA` and `46E1`). In TilEm:

| Expression | Search observations at `4692` |
|---|---|
| `ln(X)` | `0, −1e-7, −1e99, 1e-7, 0, 5e-8`; four errors, 31 evaluations through the sign change |
| `√(−X)−1` | After `1e-7` and `1e99` fail, 305 positive midpoints fail. `471D` supplies `−1e-13`; the bracket appears on evaluation 353. |
| `1/X−2` | `−1e-7` and `1e-7` straddle a pole. The solver enters `45B1` 110 times and exits via `45A2` with `99h` (ITERATIONS), not a root. |

The replay checks the first two argument streams, not the pole recovery loop.
It stops on unsupported restarts, including a worsening residual without a
sign change. A sign change alone does not prove continuity.

### Iteration loop [confirmed]

The **bracketed** path matches the safeguarded secant iteration of
[SLATEC DFZERO, labels 2–9](https://www.netlib.org/slatec/src/dfzero.f)
(Shampine and Watts, Sandia report SC-TM-70-631, September 1970; source
revision 1992-05-01). The four-step reduction check, factor eight, sign
normalization, minimum step, midpoint fallback and evaluation limit agree
as a sequence. This is an algorithm comparison, not evidence that TI copied
that source. TI also has unbracketed search and undefined-sample recovery.

Using DFZERO's notation, the nine-byte FPS slots relative to `(9302h)` are
`1:a`, `2:initial maximum residual magnitude`, `3:reference width`, `4:f(c)`,
`5:f(b)`, `6:c`, `7:b`, `8:half-width`, `9:f(a)`. Here `b` is the current
best estimate, `c` the other bracket endpoint, `a` the previous estimate.
The helper at `39:473D` loads `b,c` into OP1,OP2. `39:4730` saves `b,f(b)`
as `a,f(a)` and `39:47AE` copies that pair to `c,f(c)`. The old equation-display
labels on those helpers did not describe their use in the solver.

1. `39:43EC`–`4410` initializes the reference width to $|b-c|$ and saves
   the larger absolute residual. At `4413`, `4798` interchanges the endpoints
   if $|f(c)|<|f(b)|$, retaining the old best as `a`. `443C`–`4442` stores
   $h=(c-b)/2$, **not** the midpoint. `445D`–`4463` accepts a zero residual.
2. `476A` computes $T=10^{-13}|b|$ for nonzero `b`, otherwise `1e-99`.
   At `446F`–`4472`, $|h|\le T$ enters the exit checks at `4608`: require
   opposite endpoint signs and reject a residual larger than the initial
   maximum as `SINGULARTY` (`4616`). The separate `467D` check belongs to
   the earlier search, not this exit.
3. `4482`–`44B6` forms $Q=f(a)-f(b)$ in OP6 and $P=(b-a)f(b)$ in OP5,
   negating **both** if $P<0$. `44B9` saves the current pair. After four
   steps since the last reset, `44CB`–`44DA` forces bisection if
   $8|h|$ is at least the reference width. Otherwise `44DC`–`44E9` resets
   the count and replaces the reference with $|h|$. A forced bisection does
   not itself reset the count.
4. `44EC`–`4509` chooses a signed minimum step toward `c` when
   $P\le |QT|$. On the ordinary bracketed path `4511`–`4542` compares
   $hQ$ with $P$. If $P\ge hQ$, `4547`–`4551` averages the endpoints;
   otherwise `4553`–`4568` takes $b+P/Q$. Comparing products before division
   avoids dividing by a small denominator on a rejected step.
5. `4569` saves the trial; `4581` calls the evaluator. On ordinary success
   `45DD` saves its residual. `45FC`–`4605` replaces `c` with `a` when the
   new residual has the same sign as `f(c)`. Carry at `4589` instead enters
   the separate retry path.

Two iteration checks compare a 16-bit counter with `01F3h` (499).
At `39:4479`–`39:447F`, `499-DE` branches to ITERATIONS on
borrow. At `39:458B`–`39:4591`, `HL-499` takes the retry path
only below the threshold. These are distinct control states; an 8-bit
`INC A` elsewhere does not define the total iteration count.

The constants at `39:46E1` and `39:46EA` are
`00 1D 10 00 00 00 00 00 00` (`1e-99`) and
`00 73 10 00 00 00 00 00 00` (`1e-13`).
The latter is multiplied into an operand at `39:4673`–`39:4676`
before the magnitude comparison at `39:467D`. It therefore does not
establish a universal absolute stopping rule `|b-a| < 1e-13`.

**Emulator observed.** From reset, `MATH`, up, Enter, `X²−2`, Enter,
ALPHA, Enter produces one `43EC` initialization, 73 `4692` evaluations
including the search, seven `4413` entries and **six** new bracketed trials.
The last two search arguments are `.8388608` and `1.6777216`. DE at `4479`
runs from zero through five. The earlier whole-run count of 808 visits is
not the count for this invocation.

| Equation | New trials | Bisections | Final OP1 estimate |
|---|---:|---:|---|
| `X²−2` | 6 | 0 | `1.4142135623731` |
| `X^3−2` | 7 | 0 | `1.2599210498949` |
| `X^8−2` | 10 | 2 | `1.0905077326653` |
| `X^10−2` | 10 | 2 | `1.0717734625363` |

The [bracketed model](https://github.com/siraben/ti84p-re/blob/main/tools/ti84re/rom/solver.py)
reproduces every `443C` endpoint pair before a trial and all 33 `4569` and
`4581` arguments. For the tenth power, trial two rejects extrapolation
and trial four fails the width-reduction test. Plain 14-digit subtraction
predicts a spurious extra trial for powers 3, 8 and 10. Applying the
`ram:234A` cancellation rule to the function value removes it. These cases
terminate at zero residual; they do not exercise every narrow-bracket exit.

`left-rt` shown on the Solver screen is the final residual `f(root)` (the
`left-side − right-side` value the evaluator computed). [standard]

---

## `nDeriv(` and `fnInt(` numeric calculus

The source tokens are single bytes: `22h` for `solve(`,
`24h` for `fnInt(`, and `25h` for `nDeriv(`.
The SDK's `IMUN=12h` defines these offsets. They are distinct from the
`BB` extensions with the same second byte. [confirmed]

### `nDeriv(` symmetric difference quotient [confirmed]

The `25h` compare at `02:6904` leads through `02:690B`
to `02:6AF3`. The default-argument entry at `02:6AF6` saves the
operand, constructs one, and sets its exponent to `7Dh` at
`02:6AFB`–`02:6AFD`, giving `ε=1e-3`.

The calculation forms the two trial arguments with addition at `02:6B30`
and subtraction at `02:6B41`. Both call the expression evaluator
helper at `02:6B7C`, which reaches the parser through `ram:391B`
at `02:6B86`. The difference at `02:6B4A`, doubling at
`02:6B51`, and division at `02:6B58` implement the centered
quotient:

$$
\frac{f(x+\varepsilon)-f(x-\varepsilon)}{2\varepsilon}.
$$

The wrapper installs cleanup at `02:6B13`–`02:6B16` and frees
its temporary frame at `02:6B5E`–`02:6B61`. Full error-path and
variable-restoration coverage remains open.

### `fnInt(` adaptive numeric integration [confirmed]

The `24h` compare at `02:68F3` selects the integration path.
Its default-tolerance setup constructs one, sets exponent `7Bh`
(`1e-5`), then executes `EF 83 4A` at `02:6900`.
Bcall ID `4A83h` has table bytes `65 63 07`, so the callee is
`07:6365`.

That body checks the nesting flag at `07:6365`, prepares FP work
storage, sets the flag at `07:63D3`, and installs its error handler
at `07:63D7`. Its loop can reach `_ErrTolTooSmall` through
`07:6412`. It uses **Gauss 7 / Kronrod 15**. The 19 entries are ordinary
nine-byte real values with 14 packed mantissa digits, not extended OP slots.

| Page 07 | Entries | Access |
|---|---:|---|
| `667C`–`66C3` | 8 | Kronrod weights, center first, then increasing distance |
| `66C4`–`6702` | 7 | Positive abscissae, addressed as `66BB + 9*i` for `i=1…7` |
| `6703`–`6726` | 4 | Gauss weights, center then pairs 2, 4 and 6 |

The [executable table and model](https://github.com/siraben/ti84p-re/blob/main/tools/ti84re/rom/gauss_kronrod.py)
use decimal values. The symmetric moments agree with the integral of each
monomial through degrees 13 and 23 respectively within `3e-14`; degrees 14
and 24 miss by about `1.85e-4` and `5.73e-9`. The nodes and weights correspond
to [QUADPACK DQK15](https://www.netlib.org/quadpack/dqk15.f), but evaluation
order and error processing differ. This identifies the rule, not code ancestry.

#### One panel [confirmed]

For original lower bound $a$, division count $N$, signed half-width
$h=(b-a)/(2N)$ and zero-based panel $j$, the center is $c=a+(2j+1)h$.
The `07:6642` boundary receives each argument in `OP1`. `07:6649` loads
`HL=8483h` in the variable setup, and `07:6656` calls `ram:391B` with
`982Ah` saved. It is not an archive worker.

| Address | Decoded operations |
|---|---|
| `07:6583`–`65B2` | Save state, double the index, add one, multiply by half-width and add the origin. Evaluate the center once and seed both weighted sums. |
| `07:65B5`–`65DA` | For each positive node in increasing order, evaluate `c+h*x` first and `c-h*x` second. Add the two results. |
| `07:65DB`–`6601` | Save the pair sum, weight it for K, then `SRL A` skips G on odd indices. Even indices reuse the pair without reevaluation. |
| `07:6603`–`6621` | Multiply each sum by signed `h`. At `661E`, `OP1=G`, `OP2=K`. `_FPSub` computes **signed** `G-K`. |
| `07:6624`–`6641` | Add K to the running integral, increment the word at `84B4h` and add the signed difference to the running error. |

The error is not the sum of absolute local differences or DQK15's rescaled
absolute estimate. `_FPSub` enters `ram:2297`; before left normalization,
`ram:234A`–`235A` tests six whole bytes and the high nibble of the seventh.
If those 13 aligned digits vanish, the ordinary path returns zero. For
`X²` on `[1,2]`, `661E` has `2.3333333333333` and `2.3333333333334`;
`6621` has zero. The returned estimate is K. [confirmed]

#### Refinement and termination

`07:6736`–`674D` takes the larger of the supplied tolerance and
$10^{-12}|K_{\rm total}|$ (`74h` biased exponent). `07:63FE`–`6401`
accepts if this is at least the magnitude of the accumulated signed error.
The test runs after each split, not just after a complete level. [confirmed]

`84AFh` counts queued panels, `84B1h` those left at the current level.
At a level change `07:641C`–`643B` copies the count, doubles $N$ and
recomputes $h$. `07:6499`–`64C3` removes the parent's contributions and
decrements both counts. `07:64C4`–`64D6` evaluates children `2*j` and
`2*j+1` from scratch. `07:64E6`–`6543` retains each child only if its
absolute difference exceeds the local target. A queued record occupies
`1Bh` bytes (K, signed difference, index); `07:677A` moves existing records
with `LDDR`. This is level-ordered bisection, not recursion or a largest-error
priority queue. [confirmed]

**Local budget.** Let $T$ be the global threshold, $E$ the total
signed difference, $P$ the sum still queued, $Q$ the queue length and $R$
the current-level remainder. The model reads `07:6457`–`6496` as
$\max(T/N,(T-|E-P|)/(Q+R))$. For `X^32` over `[-1,1]`, `6496` receives
`5e-6`, `2.5e-6`, `4.623057312735e-6`. The peaked case below distinguishes
$Q+R$ from $2R$: at the third `6481`, `84AFh=2`, `84B1h=1`, OP1 is
`9.9999999581e-6` and OP2 is **3**. `6496` gives `3.3333333193667e-6`.
The lower bound uses `T/N`, not the panel half-width. [confirmed]

`07:6730` sets bit 0 of `84B3h`, suppressing new queue entries. The guards
include `visits + 2*queued >= 255` at `6546`–`6555`, a half-width exponent
gap of 12 at `6449`–`6454`, and a failed 27-byte allocation at `651C`–`6529`.
`642C` compares the **packed first mantissa byte** of doubled $N$ with `35h`,
not the recursion depth with 53. With no work left, `640B`–`6412` distinguish
the allocation flag at `84B7h` from tolerance failure. [confirmed]

**Emulator observed, canonical retail 2.55MP.** The
[direct-core tests](https://github.com/siraben/ti84p-re/blob/main/tools/notes/dynamic-tracing.md#numeric-register-traces-os-255mp)
compare every callback argument for the first eight cases below. The model
rounds Decimal operations to 14 digits, half up. A discontinuity exposes the
importance of alignment before rounding: callback 375 subtracts
`.00024205453396504` from `.100341796875`. Truncating the aligned offset
to the 16-digit working scale before subtraction gives `.10009974234104`
like the ROM; a single Decimal subtraction gives `.10009974234103`.

| Input | Observation |
|---|---|
| `X²`, `[1,2]` | 15 evaluations, center `1.5` first |
| `X²`, `[1,-1]` | 15 evaluations, center then negative node first; result `-.66666666666667` |
| `X^32`, `[-1,1]` | 105 evaluations; centers `0,-.5,.5,-.75,-.25,.25,.75`; result `.060606060606062` |
| `sin(100X)`, `[0,1]`, radians | 375 evaluations, 25 panels, one still queued at acceptance; result `.0013768112771500` |
| `X²`, `[1,1]` | 15 callbacks at 1, zero integral; no empty-interval shortcut |
| `X>.1`, `[-1,1]` | 29 panels, `.90000418269756` |
| `1/(1+10000X²)`, `[-1,1]` | Nine panels, `.031134756985969` |
| `X^1000`, `[-1,1]` | One panel, nine zero integrand returns, `.0000086040852157114` |
| `X^1000`, `[1,2]` | First callback at `1.5`, handler `6669` with `A=81h` (overflow) |
| `ln(X)`, `[-2,-1]` | First callback at `-1.5`, handler `6669` with `A=87h` (nonreal) |
| `1/X`, `[-1,1]` | First callback at zero, then handler `6669`; no subdivision around the pole |
| `1/X`, `[0,1]` | No endpoint sample. After 73 panels the exponent-gap guard has stopped further queuing; `6412` then `6669`. |

`X^1000` demonstrates that tolerance bounds an **estimate**, not actual
error. Both rules miss the endpoint peaks. The largest sampled magnitude is
`.99145537112081`; the absolute difference is below `1e-5`, yet the exact
integral is $2/1001$ and the absolute error exceeds `.0019`. Eight nonzero
arguments produce zero results in addition to the center zero.

The allocation failure and complete caught-error semantics remain unverified. The visit guard is a queue budget, not evidence of a hard
255-call integrand limit.

The labels `fnint_body` at `33:4D00` and `nderiv_body` at
`33:4C80` do not establish those functions' identities. Neither is
the callee selected by the dispatch above. In particular, the absence of
quadrature weights in that page-`33` span cannot exclude
Gauss–Kronrod from `fnInt(`. Its instruction pair
`LD A,60h` followed by `CALL 1B65h` stores packed BCD `60h` into a mantissa,
constructing 6 rather than decimal 96. [confirmed]

## Finance and other iterative routines

Finance commands use the `BB` extension family. For example,
`BB 00` is `npv(`, `BB 01` is `irr(`, and
`BB 20`–`BB 24` are the TVM payment, rate, present-value,
period-count, and future-value functions. Their numerical bodies remain
unmapped on this page. [standard]

The iterative body at `3A:70A2` allocates five FP slots, uses a
64-pass counter, and calls `_SinH` at `3A:710B`. It also calls
`_ROWECHELON = 462Ah`, body `02:4663`. Those instructions
describe an iterative matrix-based calculation; they do not establish a
TVM interest-rate solver. Its exact command caller and recurrence remain
[hypothesis].

## Parser feedback loop [confirmed]

The root and derivative evaluators store trial values and evaluate the existing
token stream again. They do not tokenize visible source text on each iteration.
The root callback at `39:46A9` and the derivative callback at
`02:6B86` both call `ram:391B`, whose inline descriptor selects
the prepared-state parser entry at `38:5992`.

The root solver's caught-error behavior belongs to `39:46C7`; it
must not be generalized to integration or derivative errors without following
their respective cleanup handlers.

### Parser routing for `tFnInt`, `tNDeriv`, and `tRoot` [confirmed]

| Source byte | Dispatch | Next numeric entry |
|-------------|----------|--------------------|
| `24h`, `fnInt(` | `02:68F3` → bcall `4A83h` at `02:6900` | `07:6365` |
| `25h`, `nDeriv(` | `02:6904` → call at `02:690B` | `02:6AF3` |
| `22h`, `solve(` | `02:690F` → bcall `4B94h` at `02:6927` on the shown argument path | `_ITSOLVERB`, `39:4039` |

The `BB` scanner at `33:504E` belongs to
`_GetVarVersion` (`33:5023`). Its compatibility-tier comparisons
do not dispatch these numerical functions.

## Routine index [confirmed]

| Address | Role |
|---------|------|
| `39:4039` | `_ITSOLVERB = 4B94h`, root-solver entry |
| `39:4413` | Root-iteration region |
| `39:463A` | Saved-value and sign-comparison helper |
| `39:468F` | Root trial-value evaluator |
| `39:46C7` | Root caught-error filter |
| `ram:391B` | Prepared-state parser stub to `38:5992` |
| `02:6AF3` / `02:6AF6` | Derivative entries with supplied/default step |
| `02:6B7C` | Derivative trial-value evaluator |
| `07:6365` | Integration bcall `4A83h` body |
| `ram:2749` / `ram:274D` | NO SIGN CHNG / ITERATIONS raisers |
| `ram:2751` / `ram:2755` | BAD GUESS / TOL NOT MET raisers |

## Resolved behavior and remaining questions

The token widths and caller-to-body mappings above come from ROM bytes and the
SDK token definitions. The centered derivative formula and default step are
decoded, as are the integration entry/default tolerance and root error filter.

Remaining work includes integration queue and memory limits, nonzero guesses,
search restarts and post-bracket retries, finance-command caller mapping, and each
function's variable restoration after non-local errors. Five-byte natural-loop
OPS records belong to page `38`, as documented in
[TI-BASIC execution](sub-tibasic.md); they are not established by the
page-`33` dispatcher table.
