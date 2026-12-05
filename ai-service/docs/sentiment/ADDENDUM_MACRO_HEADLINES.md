# Addendum 2: macro headlines labelled for gold (M1, retraining F2)

**Status: approved by Fadi 2026-12-02 at `c6e2b79` (§10).** Addendum to `PREREG_SENTIMENT.md` (approved 2026-12-01 at `a9df605`). Author: Yazan
(with Claude). Nothing below is labelled, trained or scored before approval; the approving commit
and date go in §10. Collection runs are logged in `docs/phase3/TRIALS.md`.

## 1. Why

The served classifier F2 (`finbert-gold-v1`; S1 test macro-F1 0.8911) reads general macro
headlines with no gold word wrongly: "USD/JPY jumps as the AI rebound continues" gets positive
0.99. Live feeds are mostly such headlines. M1 is meant to learn the usual gold implication of
macro news (dollar, Fed and rates, yields, inflation, jobs, growth, risk mood, FX pairs,
geopolitics, trade, oil) without losing F2's gold accuracy.

**Disclosure.** This addendum, the guide and the idea were prompted by F2's live outputs on the
platform's investingLive headlines (the served model had already scored them). Those headlines are
therefore not used as a test (§4).

## 2. What this is not

The label is the implication for gold **read from the headline text alone**, as F2's Price
Sentiment label is. No price, return or bar is joined to any headline at any stage. **No price,
return or bar from 2026-01-10 on is loaded by this work.** Nothing is scored against gold returns;
it is not a direction model. A later study relating these labels to returns needs its own
registration. S2 (the daily index and volatility study) stays on F2 as registered.

## 3. Data

Kept on a private server only (`/root/macro-headlines`, root-only). This public repository holds
code, counts and hashes, never headline text. Collector: `ai-service/tools/research/macro_headlines/`
(`collect.py`, `multisource.py`). Pool after the macro keyword filter and exact dedup: **56,052 headlines**, `pool.csv` SHA-256
`7f13607dbf83c82119b37da01da87afdb35856e40d4c13fe2037f17b5fd7c132` (run of 2026-12-02; each run in
TRIALS.md). The keyword filter is loose, more so on general-news sites (sport "gold" medals,
human-interest war stories): such rows get `not_macro` at labelling, and `geopolitics`-only rows
are at most 25% of each sample.

| Source | Rows kept | Dates | Licence and use |
| --- | --- | --- | --- |
| Reuters Financial News (HF `danidanou/Reuters_Financial_News`) | 25,287 | 2006-10 to 2013-11 | uploader's apache-2.0 tag; headlines are Reuters copyright; private research use only, never redistributed |
| HF `Brianferrell787/financial-news-multisource`, subsets `headlines_10sites_2007_2022`, `nyt_headlines_1990_2020`, `cnbc_headlines`; first line of `text` only; 2014-2025; at most 3,000 per year (seed 20261202) | 25,989 | 2014 to 2022 (2023: 65, 2024: 5); mostly day-only dates | gated, research-only non-commercial terms accepted by Yazan 2026-12-02; private research use only. `gold_news_kaggle` (F2's own data) excluded; `nyt_headlines_2010_2021` excluded (its first line is the abstract, not the headline) |
| HF `zeroshot/twitter-financial-news-topic`, macro topics only | 2,666 | undated | MIT |
| Forex News Annotated (Zenodo 7976208), ForexLive + FXStreet; its pair labels unused | 1,953 | 2023-01 to 2023-05 | CC BY 4.0 |
| investingLive RSS, platform DB `news_articles` (title, time, URL only; `sentiment_label` and `sentiment_score` never exported) | 361 | 2026-10-15 to 2026-12-02 | publisher's copyright; internal research use |

Not used: Finnhub (terms); GDELT DOC API (HTTP 429 from the server, 0 rows). The multisource
dataset is **in** (decided 2026-12-02).

## 4. Splits (by date, fixed now)

| Split | Rows | Contents | Labels by |
| --- | --- | --- | --- |
| Train | pool rows dated to 2019-12-31 + undated | Reuters (25,287), multisource 2014-2019 (17,081), twitter topic (2,662) | 2 LLMs + human review (§6) |
| Validation V1 | pool rows dated 2020-01-01 to 2025-12-31 | multisource 2020-2024 (8,708), Zenodo 2023 (1,953) | 2 LLMs + human review |
| Validation V2 | the 361 investingLive rows (2026-10-15 to 2026-12-02) | already seen by served F2 | 2 LLMs + human review |
| **Test** | **400** | **forward only**: macro headlines from the frozen feed list of `rss_forward.py` (investingLive news, MarketWatch top stories, Bloomberg markets, NYT economy, Guardian economics, BBC business, Investing.com economy; polled every 30 minutes from 2026-12-02; rows from feeds not on this list are never test rows) with **both `published_at` and `fetched_at` after the approval commit's time** (RSS dates can be backdated or updated), filtered by the same keywords, deduplicated (also against every earlier split), the first 400 in time order | two humans, blind, read once |

- **Overlap with the gold dataset (decided 2026-12-02, Fadi):** before sampling, every macro row
  (all splits, including the test) whose normalised text (G1 normalisation) equals, or is a
  near-duplicate (token Jaccard >= 0.8) of, any row of the gold dataset (all splits) is dropped,
  and the count per source and split is reported in TRIALS.md. This keeps F2's gold validation
  (2013-2015, the 0.8803 guardrail) and the S1 test years (2016-2019) free of copies.
- A normalised headline found in an earlier split is dropped from later ones (G1 rule). Any
  headline that is in the S6 live gold set is removed from the macro test.
- Expected wait for the test: investingLive alone gives about 7.5 macro headlines a day (361 in
  48 days); with the other feeds the 400 are expected in about three weeks. A feed that stops
  working is logged in TRIALS.md; the list is not changed after approval.
- Labellers never see F2's `sentiment_label` or `sentiment_score`, or any model output on the test.

## 5. Labels

Three labels (positive / negative / neutral for gold) and three flags: `not_macro` (no macro
channel, e.g. a single company's news), `mixed` (drivers pull both ways with no stated cause),
`unsure`. Driver table (dollar up = negative; USD/JPY, USD/CHF up = negative; hawkish Fed, higher
yields = negative; weak jobs, recession, risk-off, war, tariffs, central-bank buying = positive;
scheduled event with no outcome = neutral; plain equity rally = neutral; when drivers conflict the
cause named in the headline wins; `mixed` and `unsure` rows are labelled neutral). The full guide
is copied into Appendix A before the first label and frozen with its SHA-256.

**Handling in training:** every row keeps its final (human-reviewed) label. `not_macro` rows get
loss weight 0.5; `mixed` and `unsure` rows weight 1 with their neutral label. **Handling in the
test metric:** all 400 rows count in the primary macro-F1, with their final label; macro-F1
without `not_macro` rows is reported descriptively.

## 6. Labelling procedure

1. **Freeze.** Guide (Appendix A), split dates, sampling seed and pool SHA-256 are committed
   before the first label.
2. **Sample.** Train about 4,000 and V1 about 800 rows, stratified by tag and source, seed
   20261202; all V2 rows; gold-mention rows at most 15% of each split.
3. **LLM pre-labels (train, V1, V2).** Two models from different vendors through OpenRouter, with
   provider data collection denied (providers that do not train on inputs). Each sees only the
   guide and the headline (no date, source or model output), temperature 0. The exact model ids
   and versions, provider, and the SHA-256 of the prompt are written in TRIALS.md before the
   first call.
4. **Human review.** Yazan labels every row where the two models disagree or flag `mixed` /
   `unsure`. He also labels a random 10% of the rows where the models agree **without seeing the
   models' label**; the 10% audit compares the agreed LLM label with Yazan's blind label (Cohen's
   kappa). Under 0.6 the guide is revised and steps 1-4 are rerun before any training.
5. **Test.** Yazan and one teammate label the 400 test rows independently, with no model output
   shown, before any model scores them. Kappa between them is reported; **a kappa below 0.6 is
   reported, not fixed by rerunning**. Disagreements are settled by discussion; the settled label
   is the truth.

**Change to steps 3 and 4 (2026-12-04, after approval; Yazan's decision, accepted by Fadi by
email the same day with the conditions below).** The OpenRouter models were not run. One LLM
pre-labeller is used instead: Claude, run as a fresh Claude Code session on the private server (the
exact model is recorded with the labels on the server). Differences from the registered steps: no
temperature setting; one vendor, not two; the guide was drafted with help from the same assistant
(disclosed). Fadi's conditions:

- **Isolation.** The labeller runs in a directory holding only the frozen guide, clarification note
  1 and the chunk files (uid and headline; no date, source, split or model output), with no access
  to the repository, `pool.csv`, the platform DB or the network, in a fresh session with no prior
  context about F2 or the study. The SHA-256 of every input and output chunk is logged.
- **Clarifications.** The readings of unclear cases are written down before labelling as
  `MACRO_LABEL_CLARIFICATIONS_v1.md` (SHA-256 `ffb96cfd1511b4937c539754654162c5f006951371117327aaa1abd3702692b5`) and apply to every split.
- **Human checks (step 4).** Yazan labels every row the pre-labeller flags `mixed` or `unsure`,
  plus a random **20%** of the other rows of V1 and of V2 and **10%** of train, **blind** (no LLM
  label shown). Order: V2 is labelled and audited first; V1 and train are labelled only if
  Cohen's kappa on the V2 audit is at least 0.6. The same gate then applies to the V1 and train
  audits; below 0.6 the guide is revised and steps 1-4 are rerun before any training.

**V2 gate not passed, rerun (2026-12-05).** The V2 audit gave kappa 0.288. The review of the 31
disagreements found that most came from the human labeller reading drivers against the guide's
own table; Yazan confirmed the guide's rules stand (2026-12-05). The guide is not changed;
clarification note 2 (`MACRO_LABEL_CLARIFICATIONS_v2.md`) settles the remaining cases, and the
review tool shows a summary of the guide's table. V2 is labelled again by a fresh isolated
labeller with both notes, and Yazan audits 20% of V2 drawn only from rows he has not seen; V1
and train wait for that gate.

Steps 1, 2 and 5 and sections 7-9 are unchanged. A first pass made before these conditions (all
splits, without isolation) is discarded and never used (TRIALS.md).

## 7. Model and selection

- **M1 starts from F2's served weights** (`finbert-gold-v1`, seed 20261118) and is trained on
  gold train + macro train together, with §12.4's settings (max length 64, AdamW 0.01, batch 32,
  10% warm-up, clipping 1.0, class weights from the combined train, up to 5 epochs, early stopping
  on V1 + V2 macro-F1).
- Grid: learning rate in {1e-5, 2e-5, 3e-5}, each with the five seeds 20261202-20261206.
- **Selection:** among grid points whose mean gold validation macro-F1 (F2's 2013-2015 split) is
  at least **0.8803** (F2's 0.8903 minus 0.01), the one with the best mean macro validation
  macro-F1 (V1 and V2 pooled; each also reported). Ties go to the smaller rate. Within the chosen
  point the served seed is 20261202.
- Baseline C2-M: TF-IDF + logistic regression (C2's features), trained on gold train + the same
  macro train, C tuned on V1 + V2.

## 8. Evaluation (each read once)

The decisions in §8 and §9 compare the **served M1 (seed 20261202) with the served F2 (seed
20261118)**; the five-seed means of M1 and of the chosen grid point are reported beside them.
Every bootstrap here is headline-level, 10,000 resamples, **seed 20261203**.

- **Macro test (primary, M1 vs F2):** M1 minus F2 macro-F1 on the 400 test rows, with a
  bootstrap 95% interval (10,000 resamples, seed 20261203, as S1).
- **Gold check on S6:** S6 is read once, in one run with F2, C2 and M1. Rule: M1 minus F2 macro-F1
  on S6 is at least **−0.02**.
- The S1 test may be reported for M1 descriptively only; it decides nothing.

## 9. Serving

M1 replaces F2 in serving only if all hold: (a) M1 − F2 > 0 on the macro test with the bootstrap
95% interval above zero; (b) M1 ≥ C2-M on the macro test; (c) the S6 gold check passes. It is then
served as **`finbert-gold-v2`**; `finbert-gold-v1` is kept. S2 stays on F2.

## 10. Approval

Approved by: **Fadi** · Date: **2026-12-02** · Commit: **`c6e2b7921ce525c2ca3cf67bab001818750acf1d`**
(committed 2026-12-02T14:33:58Z; Fadi's OK reported by Yazan in the project chat at 15:23 UTC;
no email copy found when this was written). **The forward test window opens at
2026-12-02T14:33:58Z**: a test row needs `published_at` and `fetched_at` after it.

## Appendix A: labelling guide

Frozen 2026-12-02 before the first label: `MACRO_LABEL_GUIDE_v1.md`, SHA-256 `a59593f00556c29bc1df2fa92bbee3c0b5991fa68dd9f6264a9a1bc127c9dd88`.
It expands §5 (examples, a gold-itself row, rules for "gold" in another sense and "as expected"
data) without changing any label rule.
