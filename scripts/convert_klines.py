# -*- coding: utf-8 -*-
"""
convert_klines.py -- تبدیل کندل‌های ۱ثانیه‌ای Binance (BTCUSDT) به فرمت تیک برای بک‌تست
"""
import csv
import io
import sys
import zipfile


def rows(path):
    if path.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            name = z.namelist()[0]
            yield from csv.reader(io.TextIOWrapper(z.open(name), encoding="utf-8"))
    else:
        with open(path, newline="") as f:
            yield from csv.reader(f)


def main(src, dst, spread_bps=1.0):
    n = 0
    with open(dst, "w", newline="") as out:
        w = csv.writer(out)
        for r in rows(src):
            try:
                t = float(r[0])
                close, vol, tbuy = float(r[4]), float(r[5]), float(r[9])
            except (ValueError, IndexError):
                continue
            t = t / 1e6 if t > 1e14 else t / 1e3
            h = close * spread_bps / 2e4
            w.writerow([t, close - h, close + h, tbuy, max(vol - tbuy, 0.0)])
            n += 1
    print(f"{n} ticks -> {dst}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
    else:
        main(sys.argv[1], sys.argv[2])
