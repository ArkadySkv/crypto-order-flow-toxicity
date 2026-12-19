# H4 verification vs logs (2026-12-18)

Verification: the H4_summary_verdict.md table against logs/h4_*.log.

## SOLUSDT (logs/h4_sol.log)
- fold count: OK parsed=4 base_decl=None claim=4
- folds complete: OK
- delta median: OK log=-6.85pp claim=-6.8pp
- against n: OK log=3/4 claim=3
- level effect thin>thick: OK 4/4
- REPRO: OK gates=4/4 exact=4 within0.005=4 claim_exact=4
- DELTA==thin-thick cap: OK
  2023-12: adv t/m/k=0.651/0.54/0.442 cap t/k=13.5/14.4 delta=-0.9 AUCe=0.6485/0.6485
  2024-01: adv t/m/k=0.716/0.583/0.654 cap t/k=18.2/4.1 delta=14.1 AUCe=0.6702/0.6702
  2024-02: adv t/m/k=1.301/0.415/0.374 cap t/k=4.0/18.2 delta=-14.2 AUCe=0.7008/0.7008
  2024-03: adv t/m/k=0.871/0.558/0.523 cap t/k=4.8/17.6 delta=-12.8 AUCe=0.6555/0.6555

## BTCUSDT (logs/h4_btc.log)
- fold count: OK parsed=8 base_decl=8 claim=8
- folds complete: OK
- delta median: OK log=-24.90pp claim=-24.9pp
- against n: OK log=8/8 claim=8
- level effect thin>thick: OK 8/8
- REPRO: OK gates=8/8 exact=8 within0.005=8 claim_exact=8
- DELTA==thin-thick cap: OK
  2023-08: adv t/m/k=0.924/0.497/0.364 cap t/k=27.2/62.5 delta=-35.3 AUCe=0.8420/0.8420
  2023-09: adv t/m/k=0.839/0.585/0.443 cap t/k=28.7/59.5 delta=-30.8 AUCe=0.8154/0.8154
  2023-10: adv t/m/k=1.1/0.714/0.493 cap t/k=21.2/49.5 delta=-28.3 AUCe=0.7791/0.7791
  2023-11: adv t/m/k=1.075/0.728/0.598 cap t/k=30.7/53.7 delta=-23.0 AUCe=0.7725/0.7725
  2023-12: adv t/m/k=1.009/0.755/0.646 cap t/k=31.3/54.4 delta=-23.2 AUCe=0.7763/0.7763
  2024-01: adv t/m/k=1.361/0.927/0.82 cap t/k=26.2/27.3 delta=-1.1 AUCe=0.7403/0.7403
  2024-02: adv t/m/k=0.968/0.766/0.667 cap t/k=21.4/48.1 delta=-26.6 AUCe=0.7691/0.7691
  2024-03: adv t/m/k=1.293/1.04/0.975 cap t/k=26.6/44.5 delta=-17.9 AUCe=0.7037/0.7037

## DOGEUSDT (logs/h4_doge.log)
- fold count: OK parsed=2 base_decl=2 claim=2
- folds complete: MISMATCH
- delta median: OK log=-10.75pp claim=-10.8pp
- against n: OK log=2/2 claim=2
- level effect thin>thick: MISMATCH 1/2
- REPRO: OK gates=2/2 exact=1 within0.005=2 claim_exact=None
- DELTA==thin-thick cap: OK
  2023-12: adv t/m/k=1.295/0.966/0.645 cap t/k=13.8/34.1 delta=-20.3 AUCe=0.6690/0.6695
  2024-01: adv t/m/k=-/-/- cap t/k=-/- delta=-1.2 AUCe=0.6594/0.6594

## ETHUSDT (logs/h4_eth.log)
- fold count: OK parsed=4 base_decl=4 claim=4
- folds complete: OK
- delta median: OK log=-18.20pp claim=-18.2pp
- against n: OK log=4/4 claim=4
- level effect thin>thick: OK 4/4
- REPRO: OK gates=4/4 exact=4 within0.005=4 claim_exact=4
- DELTA==thin-thick cap: OK
  2023-12: adv t/m/k=1.131/0.851/0.769 cap t/k=30.9/49.4 delta=-18.5 AUCe=0.7416/0.7416
  2024-01: adv t/m/k=1.135/0.854/0.739 cap t/k=24.3/42.2 delta=-17.9 AUCe=0.7140/0.7140
  2024-02: adv t/m/k=1.123/0.858/0.761 cap t/k=26.5/49.1 delta=-22.7 AUCe=0.7357/0.7357
  2024-03: adv t/m/k=1.39/1.102/1.044 cap t/k=29.9/44.7 delta=-14.8 AUCe=0.6825/0.6825

## Cross-run (h4_btc vs h4_btc_partial_4folds): overlap=['2023-12', '2024-01', '2024-02', '2024-03'], AUCe mismatches=['2023-12', '2024-02', '2024-03']
