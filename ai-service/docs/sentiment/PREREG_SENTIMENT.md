# Gold-news sentiment (FinBERT) and next-day volatility (registration)

**Status: written 2026-11-18; amendments §12.1-12.5 to 2026-12-01. Approved by Fadi on 2026-12-01 at commit `a9df605` (§13). Data gates have been run. The S1
candidates were trained and chosen on validation (§12.5); the test split is unopened and the
volatility study (S2) has not started.**
Author: Yazan (with Claude). Reviewer: Fadi. Repository home once approved:
`ai-service/docs/sentiment/PREREG_SENTIMENT.md`. No model may be scored on the test years, and no
volatility outcome may be computed, before Fadi approves this text (date and approving commit in
§13). Changes after approval are dated addenda, written before the run they affect.

This delivers the plan's promised feature "news sentiment via fine-tuned FinBERT" for gold. It has
two parts: (1) a headline classifier that reads sentiment **from gold's point of view**, and (2) a
daily sentiment index and a test of whether it adds to the forecast of gold's **next-day
volatility**. Direction is not the product: the research record says gold's direction is not
forecastable for trading, and nothing here changes that claim. No trade is simulated.

It is separate from `docs/news/PREREG_NEWS.md` (scheduled US releases). The sentiment index is not
a feature of that registration; adding it there later needs a new registration.

## 1. Questions and hypotheses

| Id | Part | Question | Role |
| --- | --- | --- | --- |
| **S1** | Classifier | A fine-tuned transformer beats TF-IDF + logistic regression on gold-perspective sentiment (macro-F1, test years) | **primary** |
| **S2** | Index | Adding the sentiment index to HAR + news count improves the out-of-sample forecast of next-day log volatility | **primary** |
| S3 | Classifier | Stage-1 training on FinancialPhraseBank helps (FPB → gold vs gold only) | secondary, ablation |
| S4 | Index | Negative sentiment matters more than positive (asymmetry) | secondary |
| S5 | Index | An index built only from forward-looking headlines (Future Information = 1) does better than the full index | secondary |
| S6 | Classifier | Accuracy holds on live 2026 headlines (hand-labelled set, §2.4) | secondary, domain shift |

H0 for every row: no improvement. S1 and S2 decide what is served (§11); secondary results are
reported whatever they show.

## 2. Data

### 2.1 Headlines (labelled)

- **Gold news dataset** (Sinha and Khandait, "Impact of News on the Commodity Market: Dataset and
  Results", arXiv:2009.04202; Kaggle). About 10,570 English headlines, about 2000 to 2019, with a
  publication **date** (no time), and labels: Price Sentiment (positive / negative / neutral /
  none), Price Direction Up / Constant / Down, Past Information, Future Information, Asset
  Comparison. Licence **CC BY-NC-ND 4.0**.
- **Dates (decided 2026-11-19):** the file's dates are DD-MM-YYYY (checked: 6,275 rows have a day
  above 12; the article URL's date equals the file date in 5,338 of 5,400 rows that carry one).
  165 rows have a truncated year (e.g. `0201-04-27`). Their date is **recovered from the URL**
  when the URL carries a date whose month and day equal the raw value's; otherwise the row is
  dropped and counted.
- **FinancialPhraseBank** (Malo et al. 2014), subset `Sentences_AllAgree`, used only for stage-1
  training (S3). Licence **CC BY-NC-SA 3.0**.
- **Licence rules (decided 2026-11-18):** the project is non-commercial. Neither dataset is
  committed to this public repository; the repository holds only a download script with the
  files' SHA-256. Trained weights are not published; they live on the server only (§11). Both
  datasets are cited in the report.

### 2.2 Labels (decided 2026-11-18)

- Target = the gold dataset's **Price Sentiment**, which is from gold's point of view. "none"
  (headline not about gold's price) is mapped to **neutral** for training and given weight 0 in the
  index (§5).
- FinancialPhraseBank's labels are from a company / equity investor's point of view; they are
  never used as the target, only as stage-1 training (S3).

### 2.3 Prices

- **Primary (decided 2026-11-18):** Dukascopy XAUUSD **daily** candles, bid, volumes, flats
  excluded, downloaded 2026-11-18 with `npx dukascopy-node -i xauusd -from 2000-01-01
  -to 2026-11-18 -t d1 -f csv -p bid -v`: 8,183 bars, 2000-01-03 to 2026-11-16, day boundary
  **00:00 UTC**. Not committed (terms unclear); the repository keeps the command and the file's
  SHA-256.
- **Known issues (checked 2026-11-18, prices only, no headline or model touched):** 2000-2002 have
  rounded prices, a different volume unit and 94 bars with impossible OHLC (high below open/close
  or low above): those years are not used for any volatility figure. From 2003 there is a short
  **Sunday bar** (the Sunday evening open; median range 0.3% vs 1.2-1.4% on weekdays): it is
  **merged into Monday** (open = Sunday open, high/low = max/min of both, close = Monday close).
- **Cross-check only (decided 2026-11-19):** FxPro MT5 XAUUSD D1 export (requested from Fadi on
  2026-11-18); if it has not arrived when the gates are rerun, Yahoo Finance gold futures `GC=F`
  daily (a different instrument; Stooq answered 404). Used for gate G2; never fills missing years. Years Dukascopy does not
  cover are dropped from the study.
- None of these years touch the lockbox (from 2026-01-10).

### 2.4 Live headlines (S6 and serving)

- Finnhub (forex and general news) and the backend's existing `investinglive_rss`, filtered by the
  frozen keyword list in Appendix A, pushed through `POST /ingest/news`.
- **Live test set:** about 300 live gold headlines collected from the start of the live feed,
  labelled independently by two people (Yazan and one teammate) with the guide in Appendix B
  **before** any model scores them. Agreement reported as Cohen's kappa; disagreements resolved by
  discussion, and the resolved label is the truth.

### 2.5 Splits (by date, never random)

| Split | Dates | Use |
| --- | --- | --- |
| Train | first date to 2012-12-31 | fitting |
| Validation | 2013-01-01 to 2015-12-31 | model and hyperparameter choice, early stopping |
| **Test** | 2016-01-01 to end of data | read **once** for S1; the only years used for S2 |

If the test split has fewer than 1,500 headlines after deduplication, the boundaries move to
train ≤ 2011 / validation 2012-2014 / test 2015+ (decided on the count, before any model).

## 3. Data gates (before any model; each must pass or be reported)

| Gate | Check | Pass rule |
| --- | --- | --- |
| G1 duplicates | Two sets (decided 2026-11-19). **Classifier set:** normalise (lower case, strip punctuation and digits); drop exact duplicates at any distance in time (so recurring price-report templates cannot sit in two splits); near-duplicates (token Jaccard ≥ 0.8 within ±3 days) keep the first. **Index set (§5):** the same normalisation, but exact and near duplicates are dropped only within ±3 days (the same story on several sites); a template headline on another day is that day's news and stays | counts per year for both sets; no normalised text of the classifier set appears in two splits |
| G2 prices | Dukascopy D1 vs the cross-check series on common dates from 2003: correlation of daily log returns, close correlation, share of days with \|log return difference\| > 0.5% | MT5: close correlation ≥ 0.99; `GC=F` (futures): return correlation ≥ 0.95; flagged days listed and investigated |
| G3 day alignment | Price days are Dukascopy's 00:00-24:00 UTC days (Sunday merged into Monday). Count headlines whose date has no price day (weekend or holiday) | reported; such headlines move to the next price day (`trade_date`) |
| G4 label balance | Class shares per split | reported; class weights set from train only |
| G5 coverage | Trading days with zero headlines, per year | reported |

## 4. Classifier (part 1)

### 4.1 Baselines

| Id | Model |
| --- | --- |
| C0 | Majority class of train |
| C1 | Loughran-McDonald lexicon: (positive − negative word count), thresholds tuned on validation |
| **C2** | TF-IDF (word 1-2 grams + char 3-5 grams) + logistic regression, C tuned on validation |
| C3 | ProsusAI/finbert, no fine-tuning, labels used as given |
| C4 | Gemini zero-shot with the frozen prompt in Appendix C (temperature 0) |

The proposed local replacement and the status of the original C4 attempt are in §12.2.

### 4.2 Candidates

| Id | Model |
| --- | --- |
| F1 | ProsusAI/finbert fine-tuned on gold train |
| F2 | ProsusAI/finbert: stage 1 on FinancialPhraseBank, stage 2 on gold train |
| D1 | microsoft/deberta-v3-base fine-tuned on gold train |

Fine-tuning: max length 64, AdamW, learning rate in {2e-5, 3e-5, 5e-5}, batch 32, up to 5 epochs
with early stopping on validation macro-F1, class-weighted cross-entropy, warm-up 10%. Grid chosen
on validation only. Each final configuration trained with **5 seeds** (20261118 to 20261122).

### 4.3 Evaluation

- **Metric:** macro-F1 over positive / negative / neutral; also per-class F1, confusion matrix,
  accuracy.
- The candidate with the best mean validation macro-F1 is the **chosen model**, decided before the
  test split is opened.
- **S1 passes** if the chosen model's test macro-F1 (mean of 5 seeds) is above C2's, and the
  headline-level bootstrap (10,000 resamples, seed 20261119) 95% interval of the difference is
  above zero.
- **S3:** F2 vs F1 on test, same bootstrap; reported.
- **S6:** chosen model and C2 scored on the live test set; macro-F1 with bootstrap interval.

## 5. Daily index (part 2)

For price day t (00:00 UTC day, §3 G3), over the **index set** (§3 G1) headlines of the test
years whose `trade_date` is t, scored by the
**chosen model** (frozen, never trained on these years):

- `sent_mean` = mean of P(positive) − P(negative) over headlines (excluding "none"-type headlines
  predicted neutral with P(neutral) > 0.9, which carry no gold-price content);
- `neg_share` = share of headlines predicted negative;
- `news_count` = log(1 + number of headlines);
- `sent_disp` = standard deviation of P(positive) − P(negative) (0 if fewer than 2 headlines);
- `no_news` = 1 if there are no headlines (then the other three are 0).

S5 repeats the index with Future Information = 1 headlines only.

## 6. Volatility study

- **Target:** y_{t+1} = log of the Garman-Klass daily variance of day t+1 from the Dukascopy D1 bar.
- **Baseline (B):** HAR on log GK variance (day t, mean of t−4..t, mean of t−21..t), |r_t|,
  1{r_t < 0}·|r_t|, weekday dummies, **plus `news_count` and `no_news`**.
- **Model (S):** B + `sent_mean` + `neg_share` + `sent_disp`.
- **S4 model:** B + positive and negative parts of `sent_mean` separately.
- Fitted by OLS (Newey-West errors, 5 lags, for the in-sample table only).
- **Out of sample:** expanding window inside the test years: first forecast after 250 trading
  days, refit every 20 days, one-step-ahead forecasts to the end.
- **Robustness:** the same with a two-day lead (index of t predicting y_{t+2}), because headlines
  carry a date but no time.

### 6.1 S2 pass rule (all must hold)

1. Mean QLIKE of S below B, Diebold-Mariano one-sided p < 0.05 (Newey-West variance, 5 lags);
2. **Permutation:** the three sentiment columns shuffled together across days (1,000 times,
   refit each, seed 20261120); the real QLIKE gain beats at least 95% of the shuffled gains;
3. the sign of the gain is the same in the two-day-lead robustness run (reported; not required to
   be significant).

The test years give about 1,000 trading days; low power is stated in the report. A null result
is a valid result.

## 7. Reported with it (decide nothing)

1. Gate results G1-G5 in full.
2. Error analysis: 50 test headlines misclassified by the chosen model, with the labels.
3. In-sample OLS table of S with Newey-West errors.
4. Plot of `sent_mean` (20-day mean) against GK volatility over the test years.
5. Calibration (reliability) of the chosen model's probabilities on test.
6. Inference time per headline on the server CPU (ONNX vs PyTorch).

## 8. Data use

- Train + validation: everything in §3-§4 up to choosing the model. No look at test.
- Test (2016+): one run for S1/S3, then one run for S2/S4/S5 with the frozen chosen model. A rerun
  only after a dated addendum (bug fix), logged as a new look.
- Live test set: labelled before scoring; read once for S6.

## 9. Bookkeeping

Training notebooks (Colab/Kaggle): `ai-service/notebooks/sentiment/`; code
`app/research/news_sentiment.py`, `python -m app research sentiment gates|classify|index|vol`,
committed before each run. Reports: `docs/sentiment/gates.md`, `docs/sentiment/classifier_result.md`,
`docs/sentiment/vol_result.md`. Every run logged in `docs/phase3/TRIALS.md` as a forecast look; it
simulates no trade and adds nothing to N for any strategy's Deflated Sharpe.

## 10. Leakage rules (decided 2026-11-18)

1. The index of day t is used only for day t+1 (and t+2 in robustness), never for day t.
2. The baseline already holds day t's volatility and return: the question is what sentiment adds
   beyond prices and beyond news count.
3. The index is built only from headlines the model never trained on (test years).
4. Deduplication (G1) happens before the split.

## 11. Serving (after the result; not part of the test)

- Served if S1 passes; otherwise the better of C2 and the chosen model is served and the report
  says so. The daily index is shown as a dashboard figure in any case; it is used as a volatility
  input only if S2 passes.
- Separate container `news-nlp` (no torch): ONNX export of the chosen model, **fp32**,
  onnxruntime on CPU. Parity check before deployment: ONNX vs PyTorch probabilities on the test
  headlines, max absolute difference < 1e-4.
- Backend Celery task every 5 minutes: unscored gold-tagged articles → `news-nlp` → existing
  columns `sentiment_label`, `sentiment_score` (= P(positive) − P(negative)),
  `sentiment_model = "finbert-gold-v1"`. Daily task computes and stores the §5 index.
- Weights in `/opt/trading/models/finbert-gold-v1/` on the server, mounted as a volume; never in
  the repository. Feature flag in `.env`, off by default.
- A frozen model version changes only by a new registration.

## 12. Open before approval

1. G2: Yazan accepted the scoped amendment in §12.1 on 2026-11-19. Fadi approves it with this text (§13).
2. Confirm the Kaggle file's exact row count and date range; set the split boundaries by §2.5.
3. Pin Hugging Face model revisions (ProsusAI/finbert, microsoft/deberta-v3-base) in an addendum
   before training.
4. Finnhub free-tier terms and rate limit checked before the live feed.
5. Name the second annotator for the live test set.

### 12.1 G2 amendment (2026-11-19, accepted by Yazan)

The original Dukascopy D1 vs Yahoo `GC=F` daily return check failed (0.8826 vs a 0.95 threshold).
The result and flagged-day investigation are recorded in [gates.md](gates.md#g2-prices). The proposal
was made after seeing this result. Keep that comparison as descriptive evidence, including its
different instrument and session-close conventions.

Use the existing [FxPro vs Dukascopy check](../data_quality/dukascopy.md#xauusd)
for the classifier test years (2016–2019; the headline data end on 2019-02-01, so this covers the
whole test split). On its sampled bid M1 data, the reported correlations
range from 0.9954 to 0.9985 and the best lag is zero in each of those years. Apply that report's
existing per-year criterion (correlation ≥ 0.9 and zero lag) within the stated years.

This checks source agreement in the sampled years. The full-history XAUUSD check failed, and the
sampled M1 result does not independently validate the D1 file, its UTC boundaries, or its Sunday
aggregation. The gate report records Yazan's scoped acceptance and the original daily result.

### 12.2 Local zero-shot baseline (2026-11-19)

Yazan decided to drop the external Gemini dependency after the published model accepted a synthetic
headline but the validation run returned its free-tier daily request quota error. No C4 validation
score was produced. C0–C3 validation results were already available when this change was proposed.

Add C4-L as a descriptive zero-shot baseline using
[Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B), whose weights are Apache-2.0 licensed.
Use the unchanged Appendix C text with deterministic decoding and the model's non-thinking mode.
**This, and only this, is C4-L on the test split** (decided 2026-12-01 after Fadi's review). The
Qwen pipeline tuned on validation (§12.3) is a separate model, **C4-LT**, reported on the test
descriptively and deciding nothing.
Record the runtime version, checkpoint revision, quantization and weight checksum before scoring.
Evaluate the same validation records and label order as C0–C3. Report invalid responses separately
as classification failures and include them in the evaluation denominator.

Run this baseline as a private research job on a server with sufficient measured spare capacity.
The baseline requires inference only. FinBERT F1/F2 and DeBERTa D1 remain the supervised candidates
under §4.2. Any Qwen fine-tuning would require a separate dated amendment before training.
The held-out split and the S1 comparison against C2 remain governed by §4.3 and §13.

### 12.3 Disclosure of validation use · 2026-12-01 (corrected after Fadi's review the same day)

Before approval, the validation split (2013-2015, 1,813 headlines) was used for about twelve
successive Qwen prompt, few-shot and review-rule versions designed from its own errors
(`notebooks/sentiment/04_qwen_validation.ipynb`). Most of them targeted, by name, the headlines C2
classified correctly and Qwen did not (groups of 63, then 27, 22, 19 and 15 headlines), so the tuning
aimed at overtaking C2. Qwen's validation scores (0.6955 frozen prompt, up to 0.8762) are therefore
development-biased and are not compared with C2 as evidence. On the test split, C4-L is the
unchanged Appendix C prompt (§12.2); the tuned pipeline is reported only as C4-LT, frozen before the
test is opened. Notebook 10 calls that pipeline "approved": it was Yazan's internal choice, not an
approval under §13. Five Finnhub pilot batches were scored against AI (Codex) labels, not human
labels; they inform no hypothesis. The F1, F2 and D1 runs of §12.4 also took place before approval
(train and validation only, which §4.3 allows); their outcome is in §12.5. All looks are logged in
`docs/phase3/TRIALS.md`. The test split has not been opened.

### 12.4 Fine-tuning details fixed before training · 2026-12-01

Written before any F1, F2 or D1 model is trained by `app/research/sentiment/finetune.py`
(`python -m app research sentiment pin | finetune | select`). It fills in what §4.2 leaves open;
nothing in §4.2 or §4.3 changes.

1. **Checkpoints.** FinBERT: `ProsusAI/finbert` at `0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031`
   (weights SHA-256 `e5897858…9f00`, already used for C3). DeBERTa: `microsoft/deberta-v3-base`,
   pinned on 2026-12-01 before any D1 training at `8ccc9b6f36199bec6961081d44eb72fb3f7353f3`
   (`pytorch_model.bin` SHA-256 `691d48a2800b926a19e3051def466fc2cca4f59a15e42ce4a0cf7f1b380b5e33`).
   Training stops if the weights differ from the pin.
2. **Heads.** F1 and F2 keep FinBERT's released 3-way head (rows reordered to negative, neutral,
   positive). D1 gets a new 3-way head.
3. **Shared settings.** Max length 64, AdamW (weight decay 0.01), batch 32, linear schedule with
   10% warm-up, gradient clipping 1.0, class-weighted cross-entropy with w_c = n / (3 n_c) on the
   gold train split, up to 5 epochs. Early stopping: training ends at the first epoch whose
   validation macro-F1 does not beat the best so far; the best epoch's weights are kept.
   Precision: fp16 mixed precision for FinBERT on GPU; DeBERTa in fp32 (TF32 matrix products on
   GPU). Change of 2026-12-01: the first D1 run used bf16 and collapsed in every trial to a single
   class (validation macro-F1 0.1832 at every rate and seed, the signature of non-finite logits);
   it is a failed run, not a result, and is rerun in fp32 with a stop on any non-finite loss. No
   other setting changes, and F1 / F2 are not retrained. Second change, same day: the fp32 rerun
   also stopped with a non-finite loss in the first epoch, so the cause is not precision. D1 now
   uses DeBERTa-v3's slow SentencePiece tokenizer (the converted fast one warned of a wrong
   regex), initialises its new pooler and head itself (Normal(0, 0.02) weights, zero biases),
   and checks that all weights and the first batch's logits are finite before training. The
   failed attempts produced no validation scores. Cause found the same day (one-batch diagnose
   on train rows only): transformers 5 loads a checkpoint in its stored dtype, and the DeBERTa-v3
   weights are stored in fp16, so AdamW ran on fp16 weights and every weight became NaN after the
   first step (eps 1e-8 underflows; 0/0 for rows with no gradient). This was also the cause of the
   first "bf16" collapse. All checkpoints are now loaded explicitly as fp32 and training refuses
   any other weight dtype. FinBERT is stored in fp32, so F1 / F2 are unaffected and not retrained.
4. **Grid and seeds.** Each candidate's learning rate is chosen from {2e-5, 3e-5, 5e-5} with seed
   20261118 by validation macro-F1 (ties to the smaller rate); the chosen rate is then trained
   with the five seeds 20261118-20261122.
5. **F2 stage 1.** FinancialPhraseBank AllAgree (all 2,264 sentences), learning rate 2e-5,
   2 epochs, same batch, warm-up and clipping, class weights from FPB, no early stopping and no
   gold data. Stage 2 is then exactly F1. Note for S3: `ProsusAI/finbert` was itself fine-tuned on
   FinancialPhraseBank, so F2 repeats a stage its starting point has already seen; a small F2-F1
   difference is expected and is reported as found.
6. **Choice.** The chosen model is the candidate with the best mean validation macro-F1 over its
   five seeds (§4.3). Only the train and validation splits are read; the test split is opened
   once, after this choice and after Fadi's approval (§13).
7. **Compute.** Runs on a rented Colab GPU from Yazan's account, with the processed train /
   validation files uploaded privately; weights and predictions are never published.

Note added 2026-12-01: points 1 and 3 were changed twice after F1 and F2 had finished (D1
precision, tokenizer, head initialisation, fp32 loading). They fixed a failure that produced no D1
score, and the diagnosis read train rows only.

### 12.5 S1 choice on validation · 2026-12-01

Run on Colab (NVIDIA L4, torch 2.14.1+cu130, transformers 5.22.1) at commit `b92e767`. Mean
validation macro-F1 over the five registered seeds:

| Candidate | Rate | Mean | SD | Seeds 20261118-22 |
| --- | --- | --- | --- | --- |
| **F2** | 5e-5 | **0.8903** | 0.0019 | 0.8915, 0.8893, 0.8897, 0.8930, 0.8881 |
| D1 | 5e-5 | 0.8895 | 0.0068 | 0.8969, 0.8910, 0.8786, 0.8922, 0.8887 |
| F1 | 3e-5 | 0.8853 | 0.0053 | 0.8925, 0.8841, 0.8812, 0.8890, 0.8797 |

**Chosen model: F2** (§4.3). For reference, C2 scored 0.8644 on the same split; this is not the S1
test. S3 on validation (F2 minus F1): +0.0050, reported only; S3 is decided on the test. D1's grid:
0.8957 / 0.8969 / 0.8969 at 2e-5 / 3e-5 / 5e-5 with seed 20261118. **D1's settings are frozen as
run here**: any further failure is reported as failed, with no more changes. The SHA-256 of each
final trial's `result.json` and validation predictions (row id, label, prediction; no headline
text) are committed in `docs/sentiment/finetune_summary.json` (15 trials, from `select` run at
`5cebe4d` on the trial files trained at `b92e767`, unchanged scores) before the test split is
opened. The test read recomputes these hashes first and stops if any differs.

Learning-rate grid (§4.2: seed 20261118, best epoch by validation macro-F1, unrounded; the rule
takes the highest value and goes to the smaller rate only on an exact tie):

| Candidate | 2e-5 | 3e-5 | 5e-5 | Chosen |
| --- | --- | --- | --- | --- |
| F1 | 0.8902204405020688 | **0.8924648581500213** | 0.8830387249615731 | 3e-5 |
| F2 | 0.8820668209357271 | 0.8845852281340223 | **0.8915228976480695** | 5e-5 |
| D1 | 0.8957035035530932 | 0.8968945669472369 | **0.896923844742472** | 5e-5 |

D1's 3e-5 and 5e-5 agree to four decimals but are not tied: 5e-5 is higher by 0.0000293, so the
registered rule chose it. The grid trials' `result.json` and `validation.csv` hashes are in the same
file (`grid` and `files`, 21 trials; the three chosen-rate grid trials are the first final seed).
They were computed from the copies in Yazan's Drive on 2026-12-01; for the three shared trials they
equal the hashes `select` produced, and `select` now writes the grid hashes itself. The file also
lists, as not used, the four files left from D1's first failed attempt (bf16, one class predicted,
macro-F1 0.1832).

## 13. Approval

Approved by: **Fadi** · Date: **2026-12-01** · Commit: **`a9df605b8a18a5d07cd041a82f28a68e52e6deb3`**
(email to Yazan, 2026-12-01 16:52 UTC: "I checked a9df605 and approve both registrations as written
at that commit"). Any later change to this text is a dated addendum written before the run it
affects.

Addenda: **Addendum 2** (macro headlines labelled for gold, model M1, 2026-12-02):
`ADDENDUM_MACRO_HEADLINES.md`, with its own approval line (§10 there).

## Appendix A: live keyword filter (case-insensitive, whole word)

gold, bullion, XAU, XAUUSD, precious metal(s), Comex gold, SPDR Gold, GLD, central bank gold,
safe haven, Fed, FOMC, Powell, Treasury yields, real yields, dollar index, DXY.
An article is "gold-tagged" if its title or summary has at least one of gold / bullion / XAU /
XAUUSD / precious metal(s) / Comex gold / SPDR Gold / GLD, or at least two of the remaining terms.

## Appendix B: labelling guide (live test set)

Label each headline by its likely effect on **gold's price**, as written, without looking up what
happened next:
- **positive:** good for gold (gold up, dollar or yields down, risk-off, dovish Fed, inflation fear);
- **negative:** bad for gold (gold down, dollar or yields up, risk-on, hawkish Fed);
- **neutral:** about gold but no clear effect, or not about gold's price.

## Appendix C: Gemini zero-shot prompt (C4)

"You classify financial news headlines by their likely effect on the price of gold. Answer with
exactly one word: positive, negative, or neutral. Headline: {headline}"
