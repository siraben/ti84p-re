import unittest
from decimal import Decimal as D, ROUND_HALF_UP, localcontext

from tests.rom.test_numerics import TraceCase, number_keys, real
from ti84re.rom import logexp
from ti84re.rom.rotations import reduce_degrees, sincos_degrees


class Kernels(unittest.TestCase):
    def test_limits(self):
        self.assertEqual(logexp.log10(2), D(".30102999566398"))
        self.assertEqual(logexp.ten_power(-100), 0)
        self.assertEqual(logexp.ten_power(99), D("1e99"))
        with self.assertRaises(OverflowError):
            logexp.ten_power(100)
        with self.assertRaises(NotImplementedError):
            logexp.log10(".99")
        self.assertEqual(sincos_degrees(270), (-1, 0))


class Live(TraceCase):
    def test_logs(self):
        for value in [
            "2",
            "3",
            "7",
            "20",
            "123.456",
            "10",
            "5",
            "9.99",
            "1000",
            "2.5",
            ".02",
            ".9",
        ]:
            ev = self.run_keys("2", "6fb1,7046", "2c " + number_keys(value))
            coarse = []
            self.assertEqual(
                real(ev["7046"][0][0]),
                logexp.log10(value, lambda *pair: coarse.extend(pair)),
            )
            if ev["6fb1"]:
                self.assertEqual([int(x[4:20]) for x in ev["6fb1"][0][:2]], coarse)
        for value in [2, 3, 7]:
            ev = self.run_keys("2", "704f", "2b " + number_keys(value))
            with localcontext() as ctx:
                ctx.prec, ctx.rounding = 14, ROUND_HALF_UP
                self.assertEqual(logexp.ln(value), +real(ev["704f"][0][0], 16))

    def test_powers(self):
        for fn, key, values in [
            (
                logexp.ten_power,
                "36 2c ",
                [
                    ".5",
                    "-2.3",
                    "1.1",
                    ".001",
                    "-.001",
                    "7.25",
                    "99",
                    "-99",
                    "-99.5",
                    "100",
                    "-100",
                ],
            ),
            (logexp.exp, "36 2b ", ["1", "2", "-3"]),
        ]:
            for value in values:
                with self.subTest(value=value):
                    ev = self.run_keys("2", "7053,7142,7169", key + number_keys(value))
                    if abs(D(value)) == 100:
                        self.assertEqual(
                            ev["7053"][0][0][:2],
                            "80" if value.startswith("-") else "00",
                        )
                        self.assertFalse(ev["7142"])
                        continue
                    data = []
                    fn(value, lambda *row: data.extend(row))
                    digits, residual, m = data
                    self.assertEqual(tuple(map(int, ev["7142"][0][3][4:20])), digits)
                    self.assertEqual(int(ev["7142"][0][0][4:20]), residual)
                    self.assertEqual(int(ev["7169"][0][0][4:20]), m)

    def test_degree_reduction(self):
        for value in [
            0,
            1,
            "12.34",
            30,
            45,
            60,
            "88.9",
            90,
            120,
            180,
            225,
            270,
            360,
            390,
            -30,
            100000000000,
        ]:
            ev = self.run_keys(
                "2", "7489,7617", "37 1 1 3 9 36 37 26 " + number_keys(value)
            )
            (entry,) = ev["7489"]
            self.assertEqual(
                (real(entry[0], 16), int(entry[6][:2], 16) & 11), reduce_degrees(value)
            )
            self.assertEqual(
                tuple(real(x) for x in ev["7617"][0][:2]), sincos_degrees(value)
            )
