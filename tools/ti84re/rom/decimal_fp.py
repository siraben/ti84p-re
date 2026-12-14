"""Ordinary 14-digit real operations shared by the numeric replays."""

from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP, localcontext


def integer_power(base, exponent):
    """33:63DD small positive exponent path, finite real results only."""
    if not isinstance(exponent, int) or not 1 <= exponent <= 99:
        raise ValueError("expected an integer exponent in 1..99")
    with localcontext() as ctx:
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        value = base = +Decimal(base)
        for _ in range(exponent - 1):
            value *= base
        return value


def subtract(a, b):
    """Model 00:2297 on normalized inputs, without exponent traps or flags.

    Align by truncating to 16 digits at the larger exponent. The cancellation
    test at 234A precedes normalization and the 249E half-up rounding step.
    """
    if not a or not b:
        return a - b
    exponent = max(a.adjusted(), b.adjusted())
    with localcontext() as ctx:
        ctx.prec = 17
        unit = Decimal(1).scaleb(exponent - 15)
        value = a.quantize(unit, ROUND_DOWN) - b.quantize(unit, ROUND_DOWN)
        if abs(value) < 1000 * unit:
            return Decimal(0)
        ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
        return +value
