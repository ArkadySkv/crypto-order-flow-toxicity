# EXPERIMENTS.md — entry to append (cat >> EXPERIMENTS.md)

2026-12-06 — SOL instrument day: chain repair, H3 close, first SOL folds

[SOL chain v3] Idempotent pipeline executed end-to-end: unzip -n (tier dir
data/raw/aggTrades/SOLUSDT/), 10/10 conversions via convert_csv_duckdb.py —
ALL months report "8 cols -> 7-col canon" (spot tier fingerprint; verified
identical to DOGE: unified canon). 2023-09 trades parked as .nobook (no
bookTicker archive/URL at source; restores on backfill). Features v1 and v2
built for 2023-10..2024-01; 2024-02/03 gracefully skipped ("input not
found") — builder iterates by available v1 inputs, no crash.
[Incident: resume corruption] aggTrades 2023-10 CRC-failed twice with
DIFFERENT actual sha256 per attempt vs fixed expected — transport corruption
from resume onto a truncated zip (chain kill aftermath); clean delete +
re-download verified in 105 s. Canon rule: delete before rerun (L18).
[Incident: v2 vs v2a] walk_forward globs _v2a_ (line 62) but chain built
_v2_; build_v2a without months arg builds only the final month. Fixed by
explicit month list; REF_COLS anchored to BTC v2a schema -> preflight clean.
[SOL walk-forward, 2 folds] f1 (train 10-11 -> test 2023-12): AUCe 0.6485,
Spearman +0.106, gain top-20% +0.161 [+0.149,+0.172], oracle +1.14, capture
14.0%. f2 (train 10-12 -> test 2024-01): AUCe 0.6702, Spearman +0.145, gain
+0.224 [+0.137,+0.330], oracle +3.13, capture 7.1%. Econ-positive 4/4
instruments; AUCe in DOGE band -> H4 thin-book hint; decoupling instance #4.
[H3 close, DOGE] Session breakdown DOGE: Asian best (+0.380; mean adverse
+1.116 bps, base 43.6%), Late_NY worst (+0.181), CIs overlap -> partial
heterogeneity; Monday peak +0.587 bps (replicated 3/3). Triplet closes H3;
ranking instrument-dependent; DOGE AUCe band triangulates DSR fragility.
[Ops] Book 2024-02 download alive (wget -c, PID 154623); sol_books_watch.sh
queued to auto-run the append chain (rebuild -> v1 -> v2 -> v2a -> WF) when
CHECKSUM markers appear. Methodology skeleton drafted (METHODOLOGY.md).
