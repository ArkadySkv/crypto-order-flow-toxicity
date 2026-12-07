#!/bin/bash
set -e
cd ~/Documents/crypto-order-flow-toxicity

echo "=== [1/6] CASE patch (idempotent) ==="
python3 - <<'EOF'
from pathlib import Path
p = Path("src/toxicity_features.py")
s = p.read_text()
old_case = """                WHEN is_buyer_maker = False AND future_mid < book_mid THEN 1
                WHEN is_buyer_maker = True  AND future_mid > book_mid THEN 1"""
new_case = """                WHEN is_buyer_maker = False AND future_mid > book_mid THEN 1
                WHEN is_buyer_maker = True  AND future_mid < book_mid THEN 1"""
if new_case in s:
    print("CASE already patched, skipping")
else:
    assert old_case in s, "CASE anchor not found - inspect manually"
    s = s.replace(old_case, new_case, 1)
    p.write_text(s)
    print("CASE patched")
EOF

echo "=== [2/6] rebuild base 2024-01..03 ==="
rm -f data/processed/BTCUSDT_toxicity_features_2024-01.parquet \
      data/processed/BTCUSDT_toxicity_features_2024-02.parquet \
      data/processed/BTCUSDT_toxicity_features_2024-03.parquet
python3 src/toxicity_features.py --months 2024-01,2024-02,2024-03

echo "=== [3/6] rebuild v2 2024-01..03 ==="
rm -f data/processed/BTCUSDT_toxicity_features_v2_2024-01.parquet \
      data/processed/BTCUSDT_toxicity_features_v2_2024-02.parquet \
      data/processed/BTCUSDT_toxicity_features_v2_2024-03.parquet
python3 src/toxicity_features_v2.py BTCUSDT

echo "=== [4/6] sign verification (gate) ==="
python3 - <<'EOF'
import pyarrow.parquet as pq
import numpy as np
import sys
ok = True
for m in ["2023-10", "2023-11", "2023-12", "2024-01", "2024-02", "2024-03"]:
    p = f"data/processed/BTCUSDT_toxicity_features_v2_{m}.parquet"
    d = pq.read_table(p, columns=["is_toxic", "is_buyer_maker", "book_mid", "future_mid"]).to_pandas()
    d = d[d["future_mid"].notna() & d["book_mid"].notna()]
    dir_ = np.where(d["is_buyer_maker"].values.astype(bool), -1.0, 1.0)
    move = (d["future_mid"].values - d["book_mid"].values) / d["book_mid"].values * 1e4
    adv = dir_ * move
    t = d["is_toxic"].values.astype(bool)
    c = np.corrcoef(t.astype(float), adv)[0, 1]
    status = "OK" if c > 0 else "FAIL"
    if c <= 0: ok = False
    print(f"{m}: corr {c:+.4f} | toxic {adv[t].mean():+.4f} | non-toxic {adv[~t].mean():+.4f} [{status}]")
sys.exit(0 if ok else 1)
EOF

echo "=== [5/6] pilot walk-forward (fresh) ==="
rm -f data/processed/walk_forward_BTCUSDT_pilot.csv
python3 src/walk_forward.py BTCUSDT --sample 2000000 --tag pilot

echo "=== [6/6] done - all results above; pilot CSV in data/processed/ ==="
