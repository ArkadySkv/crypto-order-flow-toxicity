#!/usr/bin/env python3
months, y, m = [], 2024, 4
while (y, m) <= (2026, 11):
    months.append(f"{y}-{m:02d}"); m += 1
    if m == 13: y, m = y + 1, 1
pairs = [f"{s} {mo}" for s in ["ETHUSDT", "SOLUSDT", "DOGEUSDT"] for mo in months]
W = 8
for i in range(0, len(pairs), W):
    with open(f"/tmp/ingest_w{i//W+1}.txt", "w") as f:
        f.write("\n".join(pairs[i:i+W]) + "\n")
print(f"ingest waves: {(len(pairs)+W-1)//W}, runs: {len(pairs)} ({months[0]}..{months[-1]})")
