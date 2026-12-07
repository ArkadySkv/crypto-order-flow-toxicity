# LESSONS.md — dated appendix to append (cat >> LESSONS.md)

## Dated appendix — 2026-12-06 (SOL day)

### L17. Stage suffixes are contracts (v2 vs v2a)
- **Rule.** Pipeline stages are identified by exact output suffixes, and
  every consumer's glob is a contract: feature-build SUCCESS does not imply
  walk-forward readiness.
- **Example.** `walk_forward.py` globs `*_toxicity_features_v2a_*` while the
  day's chain produced only `_v2_` files; WF reported "v2 months on disk:
  []" against four SUCCESS lines in the feature log. Second trap in the same
  stage: `build_v2a.py` takes an explicit comma-joined month list — a bare
  call builds only the last month.
- **Check.** For every new instrument, run the full named chain:
  aggTrades -> convert -> book rebuild -> v1 -> v2 -> v2a(months!) -> WF;
  verify the consumer's glob matches the producer's output before launch.

### L18. Resume corruption has a fingerprint (varying sha, fixed expected)
- **Rule.** On a CRC/checksum failure, delete the artifact BEFORE rerunning;
  if the actual hash differs across attempts while the expected hash is
  fixed, the cause is transport corruption (resume onto a truncated file),
  not a source revision.
- **Example.** SOL aggTrades 2023-10: two failed attempts produced different
  actual sha256 (3d62..., 5034...) against one expected sha (550f...); after
  a clean delete + re-download the file verified in 105 s with no advisory.
- **Check.** Does every redownload loop start from a clean slate for the
  failed artifact, and does the diagnostic distinguish "varying actual sha"
  (transport) from "stable mismatch" (portal revision, canon-note)?
