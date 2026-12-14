"""TI-OS 2.55MP page 07 integration, ordinary real path (not an FP emulator)."""

from dataclasses import dataclass
from decimal import Decimal as D, ROUND_HALF_UP, localcontext

from ti84re.rom.decimal_fp import subtract

# Center first. Keep trailing zeros: these are the 14-digit stored values.
K = tuple(
    map(
        D,
        """.20948214108473 .20443294007530 .19035057806479
    .16900472663927 .14065325971553 .10479001032225 .063092092629979
    .022935322010529""".split(),
    )
)
X = tuple(
    map(
        D,
        """.20778495500790 .40584515137740 .58608723546769
    .74153118559939 .86486442335977 .94910791234276 .99145537112081""".split(),
    )
)
G = tuple(
    map(D, ".41795918367347 .38183005050512 .27970539148928 .12948496616887".split())
)


@dataclass(frozen=True)
class Panel:
    index: int
    center: D
    half: D
    gauss: D
    kronrod: D
    error: D


def panel(f, origin, half, index=0):
    """07:6583. f receives a Decimal and should return a real Decimal."""
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        center = subtract(origin, -(2 * index + 1) * half)
        value = +f(center)
        k, g = value * K[0], value * G[0]
        for i, node in enumerate(X, 1):
            offset = half * node
            pair = +f(subtract(center, -offset)) + +f(subtract(center, offset))
            k += pair * K[i]
            if i % 2 == 0:
                g += pair * G[i // 2]
        k *= half
        g *= half
        return Panel(index, center, half, g, k, subtract(g, k))


def integrate(f, a, b, tol=D("1e-5"), *, trace=None):
    """Bounded breadth-first reconstruction. No ROM memory or domain handling.

    trace receives every Panel in evaluation order, including discarded parents.
    Raises ArithmeticError instead of entering the ROM error dispatcher.
    """
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        a, b, tol = D(a), D(b), D(tol)
        if tol <= 0:
            raise ValueError("positive tolerance required")
        width = b - a
        endpoint = max(abs(a), abs(b))
        divisions = 1

        def evaluate(index):
            p = panel(f, a, width / (2 * divisions), index)
            if trace is not None:
                trace(p)
            return p

        first = evaluate(0)
        result, error = first.kronrod, first.error
        active, pending = [first], first.error
        visits = 1
        drain = False
        while abs(error) > max(tol, abs(result) * D("1e-12")):
            if not active:
                raise ArithmeticError("tolerance not reached")
            divisions *= 2
            # 642C compares the leading packed BCD byte, not a binary depth.
            half = width / (2 * divisions)
            if (
                str(divisions).startswith("35")
                or not half
                or endpoint.adjusted() - half.adjusted() >= 12
            ):
                drain = True
            next_level = []
            for remaining, parent in zip(range(len(active), 0, -1), active):
                queued = remaining + len(next_level)
                target = max(
                    tol / divisions, (tol - abs(error - pending)) / (remaining + queued)
                )
                result -= parent.kronrod
                error -= parent.error
                pending -= parent.error
                for index in (2 * parent.index, 2 * parent.index + 1):
                    child = evaluate(index)
                    visits += 1
                    result += child.kronrod
                    error += child.error
                    if not drain and abs(child.error) > target:
                        next_level.append(child)
                        pending += child.error
                if visits + 2 * (remaining - 1 + len(next_level)) >= 255:
                    drain = True
                if abs(error) <= max(tol, abs(result) * D("1e-12")):
                    return result
            active = next_level
        return result
