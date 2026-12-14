"""Derive the 02:7201/7281 tables and replay circular and hyperbolic rotations."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP, localcontext

UNIT = 10**16
TURN = Decimal("6.2831853071796")
HALF = Decimal("3.1415926535898")
QUARTER = Decimal("1.5707963267949")
OCTANT = Decimal(".78539816339745")


def reduce_radians(value):
    """02:735D..7489. Return reduced magnitude and low quadrant/swap bits."""
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        x = +Decimal(value)
        if abs(x) >= 10**12:
            raise ValueError("DOMAIN")
        # The digit-at-a-time remainder is not a rounded quotient times TURN.
        ctx.prec = 32
        r = abs(x) % TURN
        negative = x < 0
        if r >= HALF:
            negative = not negative
            r = TURN - r
        flags = 3 if negative else 0
        if r >= QUARTER:
            r -= QUARTER
            flags = (flags ^ 1) | 8
        if r >= OCTANT:
            # 744C discards a digit to align a sub-unit value with pi/2.
            r = QUARTER - r.quantize(Decimal("1e-13"), ROUND_DOWN)
            flags ^= 8
        return r, flags


def sincos(value):
    """Ordinary real radians, OP1/OP2 at 02:7617; no signed-zero metadata."""
    return _reduced_pair(*reduce_radians(value))


def reduce_degrees(value):
    """Degree-mode branch at 737C. Keep the two guard digits from 7472."""
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        x = +Decimal(value)
        if abs(x) >= 10**12:
            raise ValueError("DOMAIN")
        r = abs(x) % 360
        negative = x < 0
        if r > 180:
            r = 360 - r
            negative = not negative
        flags = 3 if negative else 0
        if r >= 90:
            r -= 90
            flags = (flags ^ 1) | 8
        if r >= 45:
            r = 90 - r
            flags ^= 8
        ctx.prec, ctx.rounding = 16, ROUND_DOWN
        return r * Decimal(".01745329251994330"), flags


def sincos_degrees(value):
    return _reduced_pair(*reduce_degrees(value))


def _reduced_pair(r, flags):
    if r < Decimal("1e-8"):
        return orient(r, Decimal(1), flags)
    exponent = r.adjusted()
    mantissa = int(r.scaleb(15 - exponent))
    return rotate(mantissa, 128 + exponent).outputs(flags)


def orient(sine, cosine, flags):
    if flags & 8:
        sine, cosine = cosine, sine
    if flags & 2:
        sine = -sine
    if flags & 3 in (1, 2):
        cosine = -cosine
    return sine, cosine


def tables(hyperbolic=False, *, double_round=False):
    """Integer mantissas, not binary floats. The two B columns differ in scale."""
    with localcontext() as ctx:
        ctx.prec = 60
        ctx.rounding = ROUND_HALF_UP
        sign = -1 if hyperbolic else 1
        angles, gains = [], []
        gain = Decimal(1)
        for i in range(8, 0, -1):
            q = sign * Decimal(10) ** (-2 * i)
            # atan(s)/s or atanh(s)/s; omitted tail < 2e-62.
            ratio = sum((-q) ** n / (2 * n + 1) for n in range(31))
            gain /= (1 + q) ** 5
            angles.append(int((ratio * 10**15).to_integral_value()))
            scale = 10**15 if hyperbolic else UNIT
            value = gain * scale
            if double_round:
                value = value.quantize(Decimal("0.1"))
            gains.append(int(value.to_integral_value()))
        return angles[::-1], gains[::-1]


def shift(x, places):
    divisor = 10**places
    return (x + divisor // 2) // divisor


@dataclass(frozen=True)
class Rotation:
    digits: tuple[int, ...]
    residual: int
    gain: int
    # OP1 and OP2 mantissas after each executed row; OP1 scale can change.
    states: tuple[tuple[int, int], ...]
    exponents: tuple[int, ...]
    hyperbolic: bool

    def outputs(self, flags=0):
        """Rounded OP1/OP2 at 7617, given OP5's swap and quadrant bits."""
        y, x = self.states[-1]
        with localcontext() as ctx:
            ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
            places = 15 if self.hyperbolic else 16
            sine = Decimal(y).scaleb(self.exponents[-1] - 0x7F - places)
            cosine = Decimal(x).scaleb(-places)
            return orient(sine, cosine, flags)


def rotate(angle: int, exponent=0x7F, *, hyperbolic=False) -> Rotation:
    """Normalized OP1 mantissa and biased exponent at 74A4, after reduction."""
    if not 10**15 <= angle < UNIT or not 0x78 <= exponent <= 0x7F:
        raise ValueError("expected a normalized mantissa and exponent 78h..7Fh")
    first = 0x7F - exponent
    extra = int(not hyperbolic and angle <= 1002 * 10**12)  # 7475..7486
    angles, bases = tables(hyperbolic, double_round=True)
    sign = -1 if hyperbolic else 1
    u = angle
    digits = []
    gain = bases[first]
    for k in range(first, 8):
        step = shift(angles[k], k - first)
        # Cross zero once. If the step count was odd, undo the last
        # step. This encodes an even number of rotations and a sign bit.
        if u >= 0:
            d = u // step + 1
            u -= (d & ~1) * step
        else:
            d = (-u + step - 1) // step
            u += (d & ~1) * step
        digits.append(d)
        for _ in range((11 - d) // 2):
            gain += sign * shift(gain, 2 * (k + 1))
    if u < 0:
        u += step
    scale = first + extra
    y, x = u * gain * 10**extra // UNIT, gain
    direction = 1
    states, exponents = [], []
    for i, d in enumerate(digits, first + 1):
        count = (d & ~1) if i < 8 else d - int(direction > 0)
        for _ in range(count):
            y, x = (
                y + direction * shift(x, i - scale),
                x - sign * direction * shift(y, i + scale),
            )
            if y >= UNIT:  # carry at 7590: shift the sum including the leading one
                y //= 10
                scale -= 1
            if not (0 <= y < UNIT and 0 <= x < UNIT):
                raise ValueError("outside ordinary rotation path")
        states.append((y, x))
        exponents.append(0x7F - scale)
        if d % 2 == 0:
            direction = -direction
    return Rotation(tuple(digits), u, gain, tuple(states), tuple(exponents), hyperbolic)
