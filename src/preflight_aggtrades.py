import sys
import pandas as pd

path = sys.argv[1]
df = pd.read_csv(path, nrows=200000, header=None)
nf = df.shape[1]
assert nf in (7, 8), f"unexpected NF={nf}"
if nf == 8:
    assert df[7].isin(["True", "False", True, False]).all(), \
"""Docstring removed: contained non-English (Cyrillic) text."""
    print(f"[OK] spot-podpis (8 kolonOK, is_best_match validen)")
else:
    print(f"[OK] futures-podpis (7 kolonOK)")
assert df[1].notna().all() and df[2].notna().all(), "NaN in price/qty"
ts = pd.to_numeric(df[5], errors="raise")
assert ts.between(1.5e12, 1.9e12).all(), "epoch outside 2023-2030: columns misaligned"
print(f"[OK] dtype/saniti po pervym 200k rows: {path}")
