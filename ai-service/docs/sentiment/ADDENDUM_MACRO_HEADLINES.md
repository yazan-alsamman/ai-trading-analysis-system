# Addendum: macro headlines labelled for gold (F2 retraining)

**Status: draft 2026-12-02, awaiting Fadi's approval.** Addendum to `PREREG_SENTIMENT.md`
(approved 2026-12-01, `a9df605`). Author: Yazan (with Claude). Nothing below is labelled, trained
or scored before approval; the date and commit of approval go in §8.

## 1. Why

The served classifier F2 (FinBERT fine-tuned on gold headlines; S1 validation macro-F1 0.890)
reads general macro headlines with no gold word wrongly: "USD/JPY jumps as the AI rebound
continues" gets positive 0.99. Live feeds are mostly such headlines. Goal: teach the classifier the
usual gold implication of macro news (dollar, Fed and rates, yields, inflation, jobs, growth, risk
mood, FX pairs, geopolitics, trade, oil).

## 2. What this is not

The label is the implication for gold **read from the headline text alone**, by standard macro
reasoning, as F2's Price Sentiment label is. No price is joined to any headline at any stage of
labelling; nothing is scored against gold returns. It is not a direction model. A later study
relating these labels to gold returns needs its own registration.

## 3. Data (collected 2026-12-02, collector `ai-service/tools/research/macro_headlines/collect.py`)

Kept on the server only (`/root/macro-headlines`, root-only); this public repository holds the code
and hashes, never the data. Pool after macro keyword filter and exact dedup: 30,267 headlines,
`pool.csv` SHA-256 `4e71013484c7f1c8bd0a02bf79ab132545fdb6627aef363fc0b683c8d7e27a3f`.

| Source | Rows | Dates | Licence |
| --- | --- | --- | --- |
| Reuters Financial News (HF `danidanou/Reuters_Financial_News`) | 25,287 | 2006-10 to 2013-11 | apache-2.0 tag |
| Twitter financial news topic (HF `zeroshot/twitter-financial-news-topic`), macro topics only | 2,666 | undated | MIT |
| Forex News Annotated (Zenodo 7976208), ForexLive + FXStreet; its pair labels unused | 1,953 | 2023-01 to 2023-05 | CC BY 4.0 |
| investingLive RSS from the platform DB (`news_articles`) | 361 | 2026-10-15 to 2026-12-02 | internal research use |

Not used: Finnhub (terms); GDELT (HTTP 429 from the server). Optional, if Yazan accepts its terms:
HF `Brianferrell787/financial-news-multisource` for 2014-2025 (validation only).

## 4. Splits (by date, fixed now)

| Split | Dates | Rows (pool) | Labels by |
| --- | --- | --- | --- |
| Train | to 2022-12-31 + undated | ~27,950 | 2 LLMs + human review |
| Validation | 2023-01-01 to 2025-12-31 | 1,953 | 2 LLMs + human review |
| **Test** | from 2026-01-01 | 361 | two humans, blind, read once |

A normalised headline found in an earlier split is dropped from later ones (G1 rule).
**Lockbox:** test headlines are dated after 2026-01-10. They are used as text only, with no price
loaded, as the S6 live set already is. **Asked of Fadi: approve this use.**

## 5. Labels

Guide: three labels (positive / negative / neutral for gold) plus flags `not_macro`, `mixed`,
`unsure`; a table of drivers (dollar up = negative, USD/JPY up = negative, hawkish Fed / higher
yields = negative, weak jobs / recession / risk-off / war / tariffs = positive, scheduled event
with no outcome = neutral, plain equity rally = neutral, cause named wins when drivers conflict).
Full guide: Claude Doc "Macro headlines for gold: data and labeling guide" (copied into this file's
Appendix A before the first label).

Procedure: freeze guide and splits; stratified sample (seed fixed in the code) of about 4,000 train,
800 validation (all available if fewer), all test rows; gold-mention rows at most 15%. Train and
validation: two different LLMs (OpenRouter) see only the guide and the headline, then Yazan reviews
every disagreement and flag plus a random 10% of agreed rows; Cohen's kappa on that 10% must be at
least 0.6, otherwise the guide is revised and the step rerun. Test: Yazan and a teammate label
independently with no model output shown; kappa reported; disagreements settled by discussion.

## 6. Model and evaluation

- M1 = F2 recipe continued on gold train + macro train (`not_macro` rows weight 0.5); same
  hyperparameter grid as §12.5, chosen on macro validation macro-F1 **and** F2's gold validation
  macro-F1 (must not fall more than 0.01 below F2's 0.890).
- Primary: macro test macro-F1, M1 vs F2 vs TF-IDF + LR baseline, read once.
- Gold check: the S1 test is spent; gold performance is reported on the S6 live gold set (or a new
  blind gold set labelled the same way). M1 replaces F2 in serving only if it wins the primary and
  passes the gold check.

## 7. Open

- Validation years 2014-2025 are thin without the gated multisource dataset.
- Keyword filter is loose (company news); handled by `not_macro`.

## 8. Approval

Approved by: — Date: — Commit: —
