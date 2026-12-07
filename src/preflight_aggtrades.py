# Preflight raw aggTrades (L14): NF in {7,8}; 8 = spot-подпись
# (is_best_match в {True,False}), 7 = futures-подпись. Canon-check
# на 7 канонических колонках — после конверсии, не на raw.
import sys
import pandas as pd

path = sys.argv[1]
df = pd.read_csv(path, nrows=200000, header=None)
nf = df.shape[1]
assert nf in (7, 8), f"неожиданный NF={nf}"
if nf == 8:
    assert df[7].isin(["True", "False", True, False]).all(), \
        "spot-подпись сломана: колонка 8 не boolean"
    print(f"[OK] spot-подпись (8 колонок, is_best_match валиден)")
else:
    print(f"[OK] futures-подпись (7 колонок)")
assert df[1].notna().all() and df[2].notna().all(), "NaN в price/qty"
ts = pd.to_numeric(df[5], errors="raise")
assert ts.between(1.5e12, 1.9e12).all(), "эпоха вне 2023-2030: колонки разъехались"
print(f"[OK] dtype/санити по первым 200k строк: {path}")
