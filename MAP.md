# MAP.md — research tree, 60-second overview

| Ветка | Статус | Критерий PASS/FAIL |
|---|---|---|
| Статья (FRL) | PARKED per #234; Methodology draft 2026-12-06; v2-план: verified H4 + permutation + свёрнутый single-day caveat (см. Updates 2026-12-18) | SSRN upload (abstract_id=7704859) |
| H2 sensitivity (BTC/ETH) | CLOSED — PASS 9/9 grid points (BTC + ETH) | Total >= matched baseline по грид-точкам |
| H3 сессии | CLOSED — триплет (BTC/ETH confirmed, DOGE partial; ранжирование инструментозависимо; Monday-пик 3/3) | секция в статье готова |
| CASE-flip заметка | queued после возвращения статьи | 1-2 дня, forensics готов |
| H4 book-state x toxicity | CLOSED 4/4 — capture FAIL unanimous; level effect 18/18 cross-instrument (см. H4_summary_verdict.md); числа к верификации по логам (#370) | Δ(thin−thick) capture@20 >= +3pp per fold median — зарегистрирован, FAIL |
| H5 spectral / coherence | CLOSED — зарегистрированный вердикт 4/10 месяцев PASS (docs/H5_verdict.md, 2026-12-07) | >=3/6 scales на ОБОИХ уровнях |
| SOL+DOGE pilot | SOL: aggTrades 10/10, книги 2023-10..2024-01 verified, v1/v2/v2a 4 мес, WF 2 фолда landed (partial); 2023-09 запаркован .nobook | 4 фолда после Feb/Mar книг (append) |
| EUR/USD | BACKLOG | отдельный дата-пайплайн, после препринта |
| Live/testnet | после sensitivity + DSR; контекст #321: research-first, maker-only | порядок: sensitivity -> DSR -> testnet (без ордеров) |
| Uplift / PyMC / NN | BACKLOG (#218) | не до вердикта H2 |
| WF permutation test | UNBLOCKED (H5 закрыта 2026-12-07); следующий шаг после верификации H4 | эмпирический нуль для AUC/gain |

## Updates 2026-12-06 (afternoon)

- H3 CLOSED триплетом: BTC/ETH HETEROGENEOUS (Late_NY best, London worst, CI-disjoint), DOGE partial (Asian best +0.380, adverse +1.12 bps / base 43.6%, CIs overlap). Monday-пик реплицирован 3/3. Canon-блок вставлен в HYPOTHESIS аддендум.
- SOL chain исправлен: aggTrades в data/raw/aggTrades/SOLUSDT/ (tier-раскладка); CRC-фейл 2023-10 = транспортная порча после resume (actual-sha разный при фиксированном expected) — правило: перед перезапуском удалять зип. Конверсия 10/10, fingerprint 8 колонок = spot-канон, ЕДИН с DOGE. 2023-09 запаркован.
- Урок канона (v2 vs v2a): walk_forward потребляет ТОЛЬКО v2a; success фич-билдера != WF-readiness; build_v2a принимает месяцы вторым аргументом через запятую. Цепочка нового инструмента: aggTrades -> convert -> book rebuild -> v1 -> v2 -> v2a(месяцы!) -> WF.
- SOL WF: 2 фолда, gain +0.161 / +0.224 bps, CIs нуля не касаются; AUCe 0.6485/0.6702 — первый эмпирический намёк H4; decoupling instance #4 (оракул x3 при падении capture до 7.1%).
- Бот-вопрос (#321): research-first; стек Python+DuckDB (MQL5 inapplicable); maker-only как обязательное условие (gain ~0.3 bps = уровень комиссий); после статьи — минимальный live-эксперимент.
- Открытые риски до статьи: git-инициализация (L3 — статус проверить), permutation-тест, SOL фолды 3-4.
- Далее: мониторинг книг 2024-02/03 (sol_books_watch.sh) -> append цепочка -> Tier 1 чтения (Cont S3 depth) -> H4/H5 прогоны -> permutation -> Results.

## Status update (2026-12-07)
- H4: **CLOSED 4/4** — see H4_summary_verdict.md; per-symbol verdict files
  H4_{SOL,BTCUSDT,DOGEUSDT,ETHUSDT}_verdict.md committed.
- H5: FROZEN design (decisions #364); pipeline src/h5_spectral.py next.
  Freeze blocked on H&K sec-4 extraction: bandwidth/scale grid, significance
  procedure, small-sample failure modes.
- ETH pipeline provenance: WF overwrites CSV with computed folds only
  (--force regen required for uniform grids; decisions #362–#364).
