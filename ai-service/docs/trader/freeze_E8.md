# Trader analysis: the E8 freeze (step E8a, part B)

Frozen on 24 December 2026, before the test split is opened. The code state is commit `6e7f8b8`
(the re-pinned price export); the commit that adds this file changes no served file.

**Rule:** from now on nothing that affects a score, type, band, grade, weak point or what-if may
change. Any later change is reported as "after the test". The E6 narrative (not built yet) may not
change any file below. `tests/trader/test_freeze_e8.py` fails if any hash below stops matching.

Hashes are SHA-256 with LF line ends (`app.trader.engine.config.file_hash`), as in the registry,
so they are the same on every checkout.

| Artifact | File | SHA-256 |
|---|---|---|
| score_v3 (Layer A rules, features, detectors, axes, caps) | `app/trader/config/score_v3.toml` | `20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e` |
| price pin (step E8a) | `app/trader/config/price_export.toml` | `562a701d9fcad75a1fb7821cf782d3a1cae7bcea27b74439013a050f52b8dcae` |
| calendar v2026.12.22-1 (CSV) | `app/trader/data/calendar/us_calendar_2016-01_2026-12_v2026.12.22-1.csv` | `0d7125c33d47a337df02d86acbfd919092afa2cc2a9b6d35256abc29d7ca7eb6` |
| calendar v2026.12.22-1 (manifest) | `app/trader/data/calendar/us_calendar_2016-01_2026-12_v2026.12.22-1.manifest.json` | `be93f41c73dc111cfea4db97e6f9e7ee86be7d3378a23cbaf941e179bd2fbd43` |
| classifier runtime manifest | `app/trader/models/classifier_runtime.json` | `48ebe245892faf54bf9d91c3d10bb891c0131cc33e05abe132fd91f40af8472b` |
| classifier trees | `app/trader/models/classifier_gbdt.json` | `1cdddee6a06d7b43686e5dc3638ad9b0a12296bf8491c90bfc3a9666f91ebbb7` |
| classifier isotonic calibrators | `app/trader/models/classifier_isotonic.json` | `e967d4e311676fd065158d85dcedd47cbf71c1703d97ffc6d1c139d7346e2aee` |
| classifier OOD forest | `app/trader/models/classifier_ood.json` | `a16de4d94f6d986fc4e3eda4903ec8960d1f33f70fbb6db212180f5868f07663` |
| classifier preprocessing | `app/trader/models/preprocessing.json` | `b7abb0ca84389939484aff92e083acf77450171a20900a0314a1187195906ac5` |
| classifier code (FLOOR 0.005, unclear below 0.40) | `app/trader/classifier.py` | `dc511513c82b8e6b4ac9b9420f73b613276a5ca63ff723c5092e61caeffc97bb` |
| numpy inference (trees, isotonic, forest, logistic with the E4c offset) | `app/trader/inference.py` | `3b6f71c888f1a46a44274ebe95fed1991c86d494c5569e10d9ee52daaacffd11` |
| Layer B v1.1 runtime manifest | `app/trader/models/layer_b_runtime.json` | `af787d371088e5cfbb3fb8f8d0150a34da37d3d78597248f2c16ff1c34f0c96c` |
| Layer B v1.1 logistic (intercept_offset 0.6382383475996606) | `app/trader/models/layer_b_logistic.json` | `1c3d42cb2e39aa2190461d9ea3cd5ac9174e70fdb9f957f84aa9728545d572ff` |
| final score, grade and band rules | `app/trader/final_score.py` | `6ca337b7a280961cb814cdda975c7cd1739f755188880d3a1694c12098bfa275` |
| band bootstrap (day slots, MIN_TRADING_DAYS 3) | `app/trader/engine/bootstrap.py` | `2b5b059a5509bac3cd0b2ecb352c5ba7c19ac0879292e581a2f0904e1b0b3a5b` |
| style-change rules | `app/trader/style_change.py` | `e568ca3466d52a1839be1bc3a9dc86dd1030e79266d1a1de913a0e096c3f1289` |
| weak-point and what-if rules (E5d) | `app/trader/weak_points.py` | `c7a100f34039cad9475998dbc20ea82f7b9a57a03d9279ac59f4fefde8bdaf71` |
| report v3 mapper (engine trader-eval/0.6.2) | `app/trader/engine/report_v3.py` | `39d78022bc55be0706e1f36d3d0c6d1a5a63208fbac589731c011ede7292b684` |
| report schema v3 | `app/trader/analysis/schema/report_v3.schema.json` | `52993ff66aebe0ef8cf9fecd276b0187cba98eefc717c3769e1c0c6f50e9ea2f` |

**Manifest hash:** `c032904abece2e94ca3dfc5a4e6890333514bbaadc680da863ca078eb488f990`. It is the SHA-256 of the UTF-8 text that has one line
`<sha256>  <file>` per row above, in table order, each ending in LF.

Not served, so not frozen: the training tools under `tools/trader_synth/` and the private
training artefacts (`calibrator.joblib`, `model_lightgbm.txt`, `ood.joblib`, `manifest.json`).
The run-time manifests above record their hashes.

The price export itself (`GOLD_M1_201601190100_202612241233.csv`, SHA-256
`65645162a960076fe0360cc849d4b4b2eae681c9b661730235bbcbdb2219167c`) stays private. The pin
above names it, and the loader checks it every time.

## After the test (step E8a2, 2026-12-24)

**This is a change after the test.** The manifest above is the one the final test (step E8a)
ran on and stays as it was. Step E8a2 (preregistration `E8a2-price-guard-v1`,
`tools/trader_synth/config/preregistration_E8a2.toml`, SHA-256
`bdd24fdf00c5541ecfeca8ccd22a86e9a2c0bc97d71e04640a8c2522703144d8`) added a guard for missing
prices.

**Why.** E8a showed that without prices Layer B still ranks traders (test AUC 0.862) but is far
too optimistic: mean 0.842 predicted against 0.551 observed. A deployment without the price file
would publish wrong outcome and final scores.

**What changed.** With 10 or more closed trades and a price coverage below 0.90, or no price
source, the report withholds:

- the outcome score;
- the final score, with its band and grade;
- the confidence;
- the model explanations.

The reason given is `prices_unavailable`, with the coverage. With coverage at or above 0.90 the
report is byte-identical to E8a apart from `engine.version`.

No model, threshold, cap, calibration, offset, band rule, weak-point rule or what-if rule
changed. The 17 unchanged rows keep their hashes. The E8 tool (`tools/trader_synth/e8.py`) still
checks the original manifest, so it now refuses to open the test split.

Changed files: `app/trader/engine/report_v3.py` and
`app/trader/analysis/schema/report_v3.schema.json`. New file: `app/trader/price_guard.py`.

| Artifact | File | SHA-256 | E8a2 |
| --- | --- | --- | --- |
| score_v3 (Layer A rules, features, detectors, axes, caps) | `app/trader/config/score_v3.toml` | `20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e` | unchanged |
| price pin (step E8a) | `app/trader/config/price_export.toml` | `562a701d9fcad75a1fb7821cf782d3a1cae7bcea27b74439013a050f52b8dcae` | unchanged |
| calendar v2026.12.22-1 (CSV) | `app/trader/data/calendar/us_calendar_2016-01_2026-12_v2026.12.22-1.csv` | `0d7125c33d47a337df02d86acbfd919092afa2cc2a9b6d35256abc29d7ca7eb6` | unchanged |
| calendar v2026.12.22-1 (manifest) | `app/trader/data/calendar/us_calendar_2016-01_2026-12_v2026.12.22-1.manifest.json` | `be93f41c73dc111cfea4db97e6f9e7ee86be7d3378a23cbaf941e179bd2fbd43` | unchanged |
| classifier runtime manifest | `app/trader/models/classifier_runtime.json` | `48ebe245892faf54bf9d91c3d10bb891c0131cc33e05abe132fd91f40af8472b` | unchanged |
| classifier trees | `app/trader/models/classifier_gbdt.json` | `1cdddee6a06d7b43686e5dc3638ad9b0a12296bf8491c90bfc3a9666f91ebbb7` | unchanged |
| classifier isotonic calibrators | `app/trader/models/classifier_isotonic.json` | `e967d4e311676fd065158d85dcedd47cbf71c1703d97ffc6d1c139d7346e2aee` | unchanged |
| classifier OOD forest | `app/trader/models/classifier_ood.json` | `a16de4d94f6d986fc4e3eda4903ec8960d1f33f70fbb6db212180f5868f07663` | unchanged |
| classifier preprocessing | `app/trader/models/preprocessing.json` | `b7abb0ca84389939484aff92e083acf77450171a20900a0314a1187195906ac5` | unchanged |
| classifier code (FLOOR 0.005, unclear below 0.40) | `app/trader/classifier.py` | `dc511513c82b8e6b4ac9b9420f73b613276a5ca63ff723c5092e61caeffc97bb` | unchanged |
| numpy inference (trees, isotonic, forest, logistic with the E4c offset) | `app/trader/inference.py` | `3b6f71c888f1a46a44274ebe95fed1991c86d494c5569e10d9ee52daaacffd11` | unchanged |
| Layer B v1.1 runtime manifest | `app/trader/models/layer_b_runtime.json` | `af787d371088e5cfbb3fb8f8d0150a34da37d3d78597248f2c16ff1c34f0c96c` | unchanged |
| Layer B v1.1 logistic (intercept_offset 0.6382383475996606) | `app/trader/models/layer_b_logistic.json` | `1c3d42cb2e39aa2190461d9ea3cd5ac9174e70fdb9f957f84aa9728545d572ff` | unchanged |
| final score, grade and band rules | `app/trader/final_score.py` | `6ca337b7a280961cb814cdda975c7cd1739f755188880d3a1694c12098bfa275` | unchanged |
| band bootstrap (day slots, MIN_TRADING_DAYS 3) | `app/trader/engine/bootstrap.py` | `2b5b059a5509bac3cd0b2ecb352c5ba7c19ac0879292e581a2f0904e1b0b3a5b` | unchanged |
| style-change rules | `app/trader/style_change.py` | `e568ca3466d52a1839be1bc3a9dc86dd1030e79266d1a1de913a0e096c3f1289` | unchanged |
| weak-point and what-if rules (E5d) | `app/trader/weak_points.py` | `c7a100f34039cad9475998dbc20ea82f7b9a57a03d9279ac59f4fefde8bdaf71` | unchanged |
| report v3 mapper (engine trader-eval/0.6.3, the E8a2 guard) | `app/trader/engine/report_v3.py` | `8c8fd8a7004cb92c6c9587c154c90b4fd5167a6c771caeef3ee4287f024ab2d2` | changed |
| report schema v3 | `app/trader/analysis/schema/report_v3.schema.json` | `f330021ec4d1a96795890d898183155543169539066a59bde872671f18f14183` | changed |
| missing-price guard (coverage, threshold 0.90) | `app/trader/price_guard.py` | `691a3e18310388dd24cb28a357325543b848be0307fb3580d77c93ef066e8a59` | new |

**New manifest hash:** `47c3b23ecedbfc7a2b8c48302f021ca170ef250c6cf42bb72ecf256a3e44da95`. It is computed the same way as the original, over the 20 rows
of this table.

## After the test (narrative, step E6, 2026-12-24)

**This is a change after the test.** The two manifests above stay as they were: the original one
(the final test of step E8a) and the E8a2 one.

**What and why.** Step E6 adds the written explanation (decision 79, guide section 10):
- **Design:** `E6-narrative-v1`, `app/trader/config/narrative_v1.toml`, SHA-256
  `82ae0d42a9e8f2ef7c881efcec6fdc4d9d6c54eab08ba31825ac525878e5c1db`, in the registry before
  any language-model call.
- **Effect:** it adds the report's `narrative` field, sets the engine to `trader-eval/0.7` and
  empties `not_yet_available`. Every other field is unchanged: checked on 40 synthetic
  validation histories with and without prices, the real trader and the revenge persona (all
  identical).
- **Unchanged:** no model, threshold, cap, calibration, offset, band, grade, weak-point, what-if
  or guard rule.

**Files.**
- **Changed:** `app/trader/engine/report_v3.py` and
  `app/trader/analysis/schema/report_v3.schema.json`.
- **New:** the narrative package and its config, and the route, which was not frozen before. The
  route is listed because its new query parameters choose the narrative's language and mode.

| Artifact | File | SHA-256 | E6 |
| --- | --- | --- | --- |
| score_v3 (Layer A rules, features, detectors, axes, caps) | `app/trader/config/score_v3.toml` | `20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e` | unchanged in E6 |
| price pin (step E8a) | `app/trader/config/price_export.toml` | `562a701d9fcad75a1fb7821cf782d3a1cae7bcea27b74439013a050f52b8dcae` | unchanged in E6 |
| calendar v2026.12.22-1 (CSV) | `app/trader/data/calendar/us_calendar_2016-01_2026-12_v2026.12.22-1.csv` | `0d7125c33d47a337df02d86acbfd919092afa2cc2a9b6d35256abc29d7ca7eb6` | unchanged in E6 |
| calendar v2026.12.22-1 (manifest) | `app/trader/data/calendar/us_calendar_2016-01_2026-12_v2026.12.22-1.manifest.json` | `be93f41c73dc111cfea4db97e6f9e7ee86be7d3378a23cbaf941e179bd2fbd43` | unchanged in E6 |
| classifier runtime manifest | `app/trader/models/classifier_runtime.json` | `48ebe245892faf54bf9d91c3d10bb891c0131cc33e05abe132fd91f40af8472b` | unchanged in E6 |
| classifier trees | `app/trader/models/classifier_gbdt.json` | `1cdddee6a06d7b43686e5dc3638ad9b0a12296bf8491c90bfc3a9666f91ebbb7` | unchanged in E6 |
| classifier isotonic calibrators | `app/trader/models/classifier_isotonic.json` | `e967d4e311676fd065158d85dcedd47cbf71c1703d97ffc6d1c139d7346e2aee` | unchanged in E6 |
| classifier OOD forest | `app/trader/models/classifier_ood.json` | `a16de4d94f6d986fc4e3eda4903ec8960d1f33f70fbb6db212180f5868f07663` | unchanged in E6 |
| classifier preprocessing | `app/trader/models/preprocessing.json` | `b7abb0ca84389939484aff92e083acf77450171a20900a0314a1187195906ac5` | unchanged in E6 |
| classifier code (FLOOR 0.005, unclear below 0.40) | `app/trader/classifier.py` | `dc511513c82b8e6b4ac9b9420f73b613276a5ca63ff723c5092e61caeffc97bb` | unchanged in E6 |
| numpy inference (trees, isotonic, forest, logistic with the E4c offset) | `app/trader/inference.py` | `3b6f71c888f1a46a44274ebe95fed1991c86d494c5569e10d9ee52daaacffd11` | unchanged in E6 |
| Layer B v1.1 runtime manifest | `app/trader/models/layer_b_runtime.json` | `af787d371088e5cfbb3fb8f8d0150a34da37d3d78597248f2c16ff1c34f0c96c` | unchanged in E6 |
| Layer B v1.1 logistic (intercept_offset 0.6382383475996606) | `app/trader/models/layer_b_logistic.json` | `1c3d42cb2e39aa2190461d9ea3cd5ac9174e70fdb9f957f84aa9728545d572ff` | unchanged in E6 |
| final score, grade and band rules | `app/trader/final_score.py` | `6ca337b7a280961cb814cdda975c7cd1739f755188880d3a1694c12098bfa275` | unchanged in E6 |
| band bootstrap (day slots, MIN_TRADING_DAYS 3) | `app/trader/engine/bootstrap.py` | `2b5b059a5509bac3cd0b2ecb352c5ba7c19ac0879292e581a2f0904e1b0b3a5b` | unchanged in E6 |
| style-change rules | `app/trader/style_change.py` | `e568ca3466d52a1839be1bc3a9dc86dd1030e79266d1a1de913a0e096c3f1289` | unchanged in E6 |
| weak-point and what-if rules (E5d) | `app/trader/weak_points.py` | `c7a100f34039cad9475998dbc20ea82f7b9a57a03d9279ac59f4fefde8bdaf71` | unchanged in E6 |
| report v3 mapper (engine trader-eval/0.7, the narrative) | `app/trader/engine/report_v3.py` | `96b104853106804e9daf11569c3492628cb659aab080c37d615b87b919ecc77b` | changed in E6 |
| report schema v3 (with the narrative) | `app/trader/analysis/schema/report_v3.schema.json` | `ca825c2bcd07bf32e76525b86b0154f0e96932f16bcbadca72b1f2211440c2d9` | changed in E6 |
| missing-price guard (coverage, threshold 0.90) | `app/trader/price_guard.py` | `691a3e18310388dd24cb28a357325543b848be0307fb3580d77c93ef066e8a59` | unchanged in E6 |
| narrative design: payload, structure, wording, advice, check, LLM settings, prompt | `app/trader/config/narrative_v1.toml` | `82ae0d42a9e8f2ef7c881efcec6fdc4d9d6c54eab08ba31825ac525878e5c1db` | new in E6 |
| narrative: section, regeneration and fallback | `app/trader/narrative/__init__.py` | `852095c221847f69fc4f914fc1efbd54558b344a5a9dd848e1ecdbe869efde55` | new in E6 |
| narrative: facts payload | `app/trader/narrative/payload.py` | `017132592b17c67439bd38e07188ab878da6c56b56fc70a91d734e363763b57c` | new in E6 |
| narrative: outline and template | `app/trader/narrative/template.py` | `055a6ecee3c865da4901073d447b93b01c9683ef1c436b900abcfc4bd6ac8409` | new in E6 |
| narrative: number and wording check | `app/trader/narrative/check.py` | `631263e8b64923ea9ccf990528d3bcd4ce9c6f54a1d1f7f9c1af262130e9336f` | new in E6 |
| narrative: language-model call (team client setup) | `app/trader/narrative/llm.py` | `b6cc937d31dcd6d0d0a05f08fa96b2d56f062957c01e4ed92f6aad8c98c5303d` | new in E6 |
| route (lang and narrative query parameters) | `app/trader/api.py` | `85340d857e0ad1d6cf4bf4c9609de3d4f9621c22790a5da3a86aae818d5f767d` | new in E6 |

**Narrative manifest hash:** `807313155311c9e55bbdb07b552e431cd56e6b33a05a0d0ba2916df28b9715ec`. It is computed the same way as the others, over the 27
rows of this table.

### After the test: the narrative's time limits (step E6b, 2026-12-24)

**This is a change after the test.** The narrative manifest above stays as it was.

- **Why:** two test calls timed out at the 10 s limit per call. A diagnostic call with a 60 s
  limit answered in 11.8 s.
- **Reason for the limits:** the route budget is 60 s and the 878-trade analysis takes about
  20 s, so a 30 s total keeps the worst case near 50 s.
- **Change:** 20 s a call and 30 s of language-model time a request. The regeneration runs only
  if at least 10 s of that budget is left; otherwise the template answers at once. No call is
  made with less than 30 s of the report's time budget left.
- **Registry entry:** `E6b-narrative-v1.1`, config SHA-256
  `a464d0273ec2feb2d624210f3138dac6188726dd1622c0de15a311f3cfd5693d`.
- **Unchanged:** wording, rules, template, number check and every report field outside
  `narrative` (checked with the E6 B2 equality check).

| Artifact | File | SHA-256 | E6b |
| --- | --- | --- | --- |
| score_v3 (Layer A rules, features, detectors, axes, caps) | `app/trader/config/score_v3.toml` | `20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e` | unchanged in E6b |
| price pin (step E8a) | `app/trader/config/price_export.toml` | `562a701d9fcad75a1fb7821cf782d3a1cae7bcea27b74439013a050f52b8dcae` | unchanged in E6b |
| calendar v2026.12.22-1 (CSV) | `app/trader/data/calendar/us_calendar_2016-01_2026-12_v2026.12.22-1.csv` | `0d7125c33d47a337df02d86acbfd919092afa2cc2a9b6d35256abc29d7ca7eb6` | unchanged in E6b |
| calendar v2026.12.22-1 (manifest) | `app/trader/data/calendar/us_calendar_2016-01_2026-12_v2026.12.22-1.manifest.json` | `be93f41c73dc111cfea4db97e6f9e7ee86be7d3378a23cbaf941e179bd2fbd43` | unchanged in E6b |
| classifier runtime manifest | `app/trader/models/classifier_runtime.json` | `48ebe245892faf54bf9d91c3d10bb891c0131cc33e05abe132fd91f40af8472b` | unchanged in E6b |
| classifier trees | `app/trader/models/classifier_gbdt.json` | `1cdddee6a06d7b43686e5dc3638ad9b0a12296bf8491c90bfc3a9666f91ebbb7` | unchanged in E6b |
| classifier isotonic calibrators | `app/trader/models/classifier_isotonic.json` | `e967d4e311676fd065158d85dcedd47cbf71c1703d97ffc6d1c139d7346e2aee` | unchanged in E6b |
| classifier OOD forest | `app/trader/models/classifier_ood.json` | `a16de4d94f6d986fc4e3eda4903ec8960d1f33f70fbb6db212180f5868f07663` | unchanged in E6b |
| classifier preprocessing | `app/trader/models/preprocessing.json` | `b7abb0ca84389939484aff92e083acf77450171a20900a0314a1187195906ac5` | unchanged in E6b |
| classifier code (FLOOR 0.005, unclear below 0.40) | `app/trader/classifier.py` | `dc511513c82b8e6b4ac9b9420f73b613276a5ca63ff723c5092e61caeffc97bb` | unchanged in E6b |
| numpy inference (trees, isotonic, forest, logistic with the E4c offset) | `app/trader/inference.py` | `3b6f71c888f1a46a44274ebe95fed1991c86d494c5569e10d9ee52daaacffd11` | unchanged in E6b |
| Layer B v1.1 runtime manifest | `app/trader/models/layer_b_runtime.json` | `af787d371088e5cfbb3fb8f8d0150a34da37d3d78597248f2c16ff1c34f0c96c` | unchanged in E6b |
| Layer B v1.1 logistic (intercept_offset 0.6382383475996606) | `app/trader/models/layer_b_logistic.json` | `1c3d42cb2e39aa2190461d9ea3cd5ac9174e70fdb9f957f84aa9728545d572ff` | unchanged in E6b |
| final score, grade and band rules | `app/trader/final_score.py` | `6ca337b7a280961cb814cdda975c7cd1739f755188880d3a1694c12098bfa275` | unchanged in E6b |
| band bootstrap (day slots, MIN_TRADING_DAYS 3) | `app/trader/engine/bootstrap.py` | `2b5b059a5509bac3cd0b2ecb352c5ba7c19ac0879292e581a2f0904e1b0b3a5b` | unchanged in E6b |
| style-change rules | `app/trader/style_change.py` | `e568ca3466d52a1839be1bc3a9dc86dd1030e79266d1a1de913a0e096c3f1289` | unchanged in E6b |
| weak-point and what-if rules (E5d) | `app/trader/weak_points.py` | `c7a100f34039cad9475998dbc20ea82f7b9a57a03d9279ac59f4fefde8bdaf71` | unchanged in E6b |
| report v3 mapper (engine trader-eval/0.7, the narrative) | `app/trader/engine/report_v3.py` | `96b104853106804e9daf11569c3492628cb659aab080c37d615b87b919ecc77b` | unchanged in E6b |
| report schema v3 (with the narrative) | `app/trader/analysis/schema/report_v3.schema.json` | `ca825c2bcd07bf32e76525b86b0154f0e96932f16bcbadca72b1f2211440c2d9` | unchanged in E6b |
| missing-price guard (coverage, threshold 0.90) | `app/trader/price_guard.py` | `691a3e18310388dd24cb28a357325543b848be0307fb3580d77c93ef066e8a59` | unchanged in E6b |
| narrative design v1.1 (E6b time limits; wording unchanged) | `app/trader/config/narrative_v1.toml` | `a464d0273ec2feb2d624210f3138dac6188726dd1622c0de15a311f3cfd5693d` | changed in E6b |
| narrative: section, regeneration (with 10 s left) and fallback | `app/trader/narrative/__init__.py` | `386cc0b05f3acabf6e4ffcd80c633143903726198f94882c2b45d6f7ebb2531e` | changed in E6b |
| narrative: facts payload | `app/trader/narrative/payload.py` | `017132592b17c67439bd38e07188ab878da6c56b56fc70a91d734e363763b57c` | unchanged in E6b |
| narrative: outline and template | `app/trader/narrative/template.py` | `055a6ecee3c865da4901073d447b93b01c9683ef1c436b900abcfc4bd6ac8409` | unchanged in E6b |
| narrative: number and wording check | `app/trader/narrative/check.py` | `631263e8b64923ea9ccf990528d3bcd4ce9c6f54a1d1f7f9c1af262130e9336f` | unchanged in E6b |
| narrative: language-model call (team client setup) | `app/trader/narrative/llm.py` | `b6cc937d31dcd6d0d0a05f08fa96b2d56f062957c01e4ed92f6aad8c98c5303d` | unchanged in E6b |
| route (lang and narrative query parameters) | `app/trader/api.py` | `85340d857e0ad1d6cf4bf4c9609de3d4f9621c22790a5da3a86aae818d5f767d` | unchanged in E6b |

**Narrative time-limit manifest hash:** `64cb18513cdf710beea32d2cd15679944cf343e7478cbc2526372bb9061b228a`. It is computed the same way as the others, over
the 27 rows of this table.

### After the test: the price sources (step E12, 2026-12-25)

**This is a change after the test.** The four manifests above stay as they were.

- **Why:** Amendment 2's production price source (the team's REST endpoint) and a `hybrid` mode
  (the pinned export up to its last bar, the backend after it). Off by default
  (`TRADER_PRICE_SOURCE`); [DEPLOYMENT.md](DEPLOYMENT.md) section 5.
- **Change, approved by the owner:** only `default_sources()` in `app/trader/api.py`. It no longer
  caches its result: it calls `request_sources` in the new `app/trader/market/backend_candles.py`
  for each request, which builds a new backend source each time and keeps the export (checked
  against its SHA-256) and the calendar built once per process, as before. The four imports only
  that function used were removed with it.
- **Unchanged:** with the new settings absent the route's sources are the same as before E12;
  every other file of this manifest, the report schema, the classifier and Layer B, the price
  guard and the engine's window logic.

| Artifact | File | SHA-256 | E12 |
| --- | --- | --- | --- |
| score_v3 (Layer A rules, features, detectors, axes, caps) | `app/trader/config/score_v3.toml` | `20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e` | unchanged in E12 |
| price pin (step E8a) | `app/trader/config/price_export.toml` | `562a701d9fcad75a1fb7821cf782d3a1cae7bcea27b74439013a050f52b8dcae` | unchanged in E12 |
| calendar v2026.12.22-1 (CSV) | `app/trader/data/calendar/us_calendar_2016-01_2026-12_v2026.12.22-1.csv` | `0d7125c33d47a337df02d86acbfd919092afa2cc2a9b6d35256abc29d7ca7eb6` | unchanged in E12 |
| calendar v2026.12.22-1 (manifest) | `app/trader/data/calendar/us_calendar_2016-01_2026-12_v2026.12.22-1.manifest.json` | `be93f41c73dc111cfea4db97e6f9e7ee86be7d3378a23cbaf941e179bd2fbd43` | unchanged in E12 |
| classifier runtime manifest | `app/trader/models/classifier_runtime.json` | `48ebe245892faf54bf9d91c3d10bb891c0131cc33e05abe132fd91f40af8472b` | unchanged in E12 |
| classifier trees | `app/trader/models/classifier_gbdt.json` | `1cdddee6a06d7b43686e5dc3638ad9b0a12296bf8491c90bfc3a9666f91ebbb7` | unchanged in E12 |
| classifier isotonic calibrators | `app/trader/models/classifier_isotonic.json` | `e967d4e311676fd065158d85dcedd47cbf71c1703d97ffc6d1c139d7346e2aee` | unchanged in E12 |
| classifier OOD forest | `app/trader/models/classifier_ood.json` | `a16de4d94f6d986fc4e3eda4903ec8960d1f33f70fbb6db212180f5868f07663` | unchanged in E12 |
| classifier preprocessing | `app/trader/models/preprocessing.json` | `b7abb0ca84389939484aff92e083acf77450171a20900a0314a1187195906ac5` | unchanged in E12 |
| classifier code (FLOOR 0.005, unclear below 0.40) | `app/trader/classifier.py` | `dc511513c82b8e6b4ac9b9420f73b613276a5ca63ff723c5092e61caeffc97bb` | unchanged in E12 |
| numpy inference (trees, isotonic, forest, logistic with the E4c offset) | `app/trader/inference.py` | `3b6f71c888f1a46a44274ebe95fed1991c86d494c5569e10d9ee52daaacffd11` | unchanged in E12 |
| Layer B v1.1 runtime manifest | `app/trader/models/layer_b_runtime.json` | `af787d371088e5cfbb3fb8f8d0150a34da37d3d78597248f2c16ff1c34f0c96c` | unchanged in E12 |
| Layer B v1.1 logistic (intercept_offset 0.6382383475996606) | `app/trader/models/layer_b_logistic.json` | `1c3d42cb2e39aa2190461d9ea3cd5ac9174e70fdb9f957f84aa9728545d572ff` | unchanged in E12 |
| final score, grade and band rules | `app/trader/final_score.py` | `6ca337b7a280961cb814cdda975c7cd1739f755188880d3a1694c12098bfa275` | unchanged in E12 |
| band bootstrap (day slots, MIN_TRADING_DAYS 3) | `app/trader/engine/bootstrap.py` | `2b5b059a5509bac3cd0b2ecb352c5ba7c19ac0879292e581a2f0904e1b0b3a5b` | unchanged in E12 |
| style-change rules | `app/trader/style_change.py` | `e568ca3466d52a1839be1bc3a9dc86dd1030e79266d1a1de913a0e096c3f1289` | unchanged in E12 |
| weak-point and what-if rules (E5d) | `app/trader/weak_points.py` | `c7a100f34039cad9475998dbc20ea82f7b9a57a03d9279ac59f4fefde8bdaf71` | unchanged in E12 |
| report v3 mapper (engine trader-eval/0.7, the narrative) | `app/trader/engine/report_v3.py` | `96b104853106804e9daf11569c3492628cb659aab080c37d615b87b919ecc77b` | unchanged in E12 |
| report schema v3 (with the narrative) | `app/trader/analysis/schema/report_v3.schema.json` | `ca825c2bcd07bf32e76525b86b0154f0e96932f16bcbadca72b1f2211440c2d9` | unchanged in E12 |
| missing-price guard (coverage, threshold 0.90) | `app/trader/price_guard.py` | `691a3e18310388dd24cb28a357325543b848be0307fb3580d77c93ef066e8a59` | unchanged in E12 |
| narrative design v1.1 (E6b time limits; wording unchanged) | `app/trader/config/narrative_v1.toml` | `a464d0273ec2feb2d624210f3138dac6188726dd1622c0de15a311f3cfd5693d` | unchanged in E12 |
| narrative: section, regeneration (with 10 s left) and fallback | `app/trader/narrative/__init__.py` | `386cc0b05f3acabf6e4ffcd80c633143903726198f94882c2b45d6f7ebb2531e` | unchanged in E12 |
| narrative: facts payload | `app/trader/narrative/payload.py` | `017132592b17c67439bd38e07188ab878da6c56b56fc70a91d734e363763b57c` | unchanged in E12 |
| narrative: outline and template | `app/trader/narrative/template.py` | `055a6ecee3c865da4901073d447b93b01c9683ef1c436b900abcfc4bd6ac8409` | unchanged in E12 |
| narrative: number and wording check | `app/trader/narrative/check.py` | `631263e8b64923ea9ccf990528d3bcd4ce9c6f54a1d1f7f9c1af262130e9336f` | unchanged in E12 |
| narrative: language-model call (team client setup) | `app/trader/narrative/llm.py` | `b6cc937d31dcd6d0d0a05f08fa96b2d56f062957c01e4ed92f6aad8c98c5303d` | unchanged in E12 |
| route (lang and narrative query parameters; price source chosen per request, E12) | `app/trader/api.py` | `422e0957629cc3c74c45dcbec8ac9fd0118926fc0fc182205c265279bc0148d2` | changed in E12 |
| price sources: backend and hybrid (Amendment 2), selection, 8 s budget, 250,000-bar cap | `app/trader/market/backend_candles.py` | `9d2134524dc44f0a5152a8399662688e13b690a92e4d46470e9c77fb6f9fd3dd` | new in E12 |

**Price-source manifest hash:** `584fc3b698190d16616c8e9c91cf0ee1d4132907070dd949e18ac650a314bb5c`. It is computed the same way as the others, over the 28
rows of this table.

### After the test: GOLD APEX dependencies (2026-12-29, recorded 2026-12-31)

**This is not a trader-engine change.** The five manifests above stay as they were, and every
served file still matches the price-source manifest.

- **What:** commit `9c88a949` (GOLD APEX v5.06, Fadi Elias, 2026-12-29) added `lightgbm>=4.5`
  and `httpx>=0.27` to ai-service's core dependencies, and a `libgomp1` install to its
  Dockerfile. They serve the separate `/v1/apex/*` routes.
- **Effect on the trader engine:** none. No file under `app/trader/` changed after PR #150. The
  trader run-time path still imports neither LightGBM nor scikit-learn (tested). Run from the
  freeze commit `6e7f8b8` and from `main` at `bd6f6618` on the committed scenario reports
  (`tests/trader/fixtures/mt5_reports`, 10 files), with synthetic candles through each report's
  own fill prices, the reports were identical in every field apart from the narrative and the
  version labels: scores, grade, band, sub-scores, type probabilities, detectors, weak points
  and what-ifs. Without prices the freeze commit scores the reports and `main` withholds the
  scores, which is the E8a2 guard above.
- **The guard:** `test_core_dependencies_and_dockerfile_are_as_before_e4a` now expects the
  dependencies from before step E4a plus exactly these two, and the Dockerfile from before step
  E4a plus exactly the `libgomp1` block. Any other change still fails it.
