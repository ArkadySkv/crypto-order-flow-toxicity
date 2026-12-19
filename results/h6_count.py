import glob, re, pandas as pd

rows = []
for f in glob.glob("results/h5_spectral_*USDT_*_p199_*.csv"):
    parts = f.split("/")[-1].split("_")
    sym, month = parts[2], parts[3]
    df = pd.read_csv(f)
    r = df[(df.variant == "resid") & df.j.between(1, 6)]
    for lvl, g in r.groupby("level"):
        sig = g[g.q_holm < 0.05]
        npos = int((sig.theta_s > 0).sum()); nneg = int((sig.theta_s < 0).sum())
        dom = "+" if npos > nneg else ("-" if nneg > npos else "mixed")
        consistent = len(sig) >= 4 and max(npos, nneg) >= 2/3*len(sig)
        pass_h5 = npos >= 3   # registered H5 PASS per level
        rows.append([sym, month, lvl, len(sig), npos, nneg, dom,
                     "OK " if consistent else ".  ", "PASS" if pass_h5 else "fail"])
t = pd.DataFrame(rows, columns=["symbol","month","lvl","sig","+","-","dom","consist","H5"])
print(t.sort_values(["symbol","month","lvl"]).to_string(index=False))

print("\n=== H6 verdict ===")
sup = t[(t.lvl=="1m")&(t.consist.str.strip()=="OK")&(t.dom=="+")].merge(
      t[(t.lvl=="5m")&(t.consist.str.strip()=="OK")&(t.dom=="-")],
      on=["symbol","month"], suffixes=("_1m","_5m"))
months_total = len(t.groupby(["symbol","month"]))
print(f"months supporting H6: {len(sup)}/{months_total} = {len(sup)/months_total:.0%}"
      f" -> {'SUPPORTED' if len(sup)/months_total >= 0.6 else 'NOT PORTABLE / below threshold'}")
