A frozen-model marker `<model_version>.json` goes here when a model is frozen, and only then
(`{"model_version": "...", "frozen_at": "...", "model_sha256": "..."}`). Without it
`ml.lockbox.open_final_test` refuses to open the sealed final test period.
