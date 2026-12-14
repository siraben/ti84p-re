"""Page 02 log/antilog kernels. Working units are 1e-16 for logs, 1e-15 for products."""

from decimal import Decimal as D, ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_UP, localcontext

from ti84re.rom.rotations import shift

UNIT = 10**16


def _table():
    with localcontext() as ctx:
        ctx.prec = 48
        return tuple(round((1 + D(10) ** -i).log10() * UNIT) for i in range(16))


LOG = _table()


def log10(value, trace=None):
    """Table path at 6F80. Excludes the separate near-one recurrence."""
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        x = +D(value)
        if x <= 0 or abs(x.adjusted()) > 99:
            raise ValueError("positive TI real required")
        if D(".9") < x < 2 and x != 1:
            raise NotImplementedError("near-one branch")
        e = x.adjusted()
        m = int(x.scaleb(15 - e))
        if m == UNIT // 10:
            return D(e)
        total = 0
        for i in range(9):
            while (trial := m + shift(m, i)) <= UNIT:
                m = trial
                total += LOG[i]
                if m == UNIT:
                    break
            if m == UNIT:
                break
        if trace:
            trace(m, total)
        # 6FB1..6FEC: consume the first seven digits of the deficit.
        for digit, row in zip(f"{UNIT - m:08d}"[:7], LOG[9:], strict=True):
            total += int(digit) * row
        with localcontext() as work:
            work.prec = 20
            answer = D(e + 1) - D(total) / UNIT
        return +answer


def _constant_product(value, constant):
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 16, ROUND_DOWN
        return value * D(constant)


def ln(value):
    """704C: rounded common log times constant 6."""
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        return +_constant_product(log10(value), "2.302585092994046")


def exp(value, trace=None):
    return ten_power(value, trace, natural=True)


def ten_power(value, trace=None, *, natural=False):
    """7066 or 705C entry. Return rounded real or raise on overflow."""
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        x = +D(value)
        if natural:
            x = _constant_product(x, ".4342944819032518")
        if x >= 100:
            raise OverflowError("TI exponent overflow")
        if x <= -100:
            return D(0)
        if abs(x) < D("1e-15"):
            return D(1)
        e = int(x.to_integral_value(rounding=ROUND_FLOOR))
        with localcontext() as work:
            work.prec = 32
            residual = int(((x - e) * UNIT).to_integral_value())
        counts = []
        for row in LOG:
            count = min(9, residual // row)
            residual -= count * row
            counts.append(count)
        # 714B..7156 copies the low seven count digits into the seed.
        m = 10**15 + sum(c * 10 ** (15 - i) for i, c in enumerate(counts) if i >= 9)
        for i, count in enumerate(counts[:9]):
            for _ in range(count):
                m += shift(m, i)
                if m >= UNIT:
                    m = 10**15
                    e += 1
                    break
            else:
                continue
            break
        if trace:
            trace(tuple(counts), residual, m)
        answer = D(m).scaleb(e - 15)
        if answer.adjusted() > 99:
            raise OverflowError("TI exponent overflow")
        return answer if answer.adjusted() >= -99 else D(0)
