# S1 / S3 result: gold headline sentiment on the test split

The one read of the test split under PREREG_SENTIMENT.md §4.3 and §8, approved by Fadi at
`a9df605`. Run 2026-12-01 (result saved 17:38 UTC) on Colab (Tesla T4, torch 2.14.1+cu130) with
`notebooks/sentiment/12_s1_test_colab.ipynb` at commit `780396d`
(`python -m app research sentiment s1-test`, `app/research/sentiment/heldout.py`). Full numbers:
[`s1_result.json`](s1_result.json) (no headline text; SHA-256 `0c2248d5…c6425`). Per-row
predictions stay in Yazan's Drive.

## Checks before the test labels were read (all passed)

- SHA-256 of all 42 trial files (21 trials: grid and final) equal to `finetune_summary.json`.
- The 15 final models were trained on the current train / validation rows (fingerprints), and
  their saved weights reproduce their validation predictions: 0 changed rows for 14 models, 1 of
  1,813 for D1 seed 20261121 (limit 2; GPU arithmetic on a T4 instead of the L4 used for training).
- C2 re-derived on validation: C = 100, macro-F1 0.8644206 (registered 0.8644).

## Test split

3,963 classifier-set headlines, 2016-01-01 to 2019-02-01: positive 38.8%, negative 34.2%,
neutral 27.0%. Fingerprint `578802d9…719982`.

## Results (macro-F1; fine-tuned models: mean and SD of the 5 registered seeds)

| Model | Test macro-F1 | SD | Accuracy | Validation |
| --- | --- | --- | --- | --- |
| **F2** (chosen) | **0.8911** | 0.0038 | 0.894 | 0.8903 |
| F1 | 0.8883 | 0.0050 | 0.892 | 0.8853 |
| D1 | 0.8966 | 0.0048 | 0.900 | 0.8895 |
| C2 (TF-IDF + LR) | 0.8626 | | 0.867 | 0.8644 |
| C3 (FinBERT as released) | 0.7282 | | 0.744 | 0.7274 |
| C0 (majority) | 0.1864 | | 0.388 | |

Accuracy for F1 / F2 / D1 is the mean over seeds. C2 is fitted on train with the C chosen on
validation, the same model that scored 0.8644 there.

## Decisions

- **S1 passes.** F2 minus C2 = **+0.0285** macro-F1, headline bootstrap 95% interval
  **+0.0191 to +0.0379** (10,000 resamples, seed 20261119; no resample at or below zero).
- **S3 (reported): no clear gain from stage 1 on FinancialPhraseBank.** F2 minus F1 = +0.0028,
  95% interval −0.0007 to +0.0064 (5.8% of resamples at or below zero).

## Reported, deciding nothing

- D1 scored higher than F2 on test (0.8966 against 0.8911). F2 stays the chosen model: the choice
  was fixed on validation before the test was read (§4.3), and this is not a reason to change it.
- Calibration of F2 (top-class probability, pooled over seeds): expected calibration error 0.058.
  The model is overconfident below 0.93: at a stated 0.84 it was right 65% of the time, at 0.91
  73%; 84% of its predictions are at 0.93 or above (mean 0.99), and those were right 94.5% of the
  time.
- C1 (Loughran-McDonald) was not run: the dictionary file was not on Colab. Scoring it now would be
  a second look at the test labels, so it is reported as not run.
- C4-L (Qwen, Appendix C prompt) and C4-LT (tuned Qwen pipeline) are descriptive (§12.2) and were
  not part of this run. If they are run, each is a new look, logged in TRIALS.
- §7 item 2 (50 misclassified test headlines with labels) contains licensed headline text and is
  kept out of the public repository.

This is the only read of the test split for S1 / S3. The S2 volatility study uses the frozen F2
(§8) and has not started.
