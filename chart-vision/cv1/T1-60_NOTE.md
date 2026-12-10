# T1-60: stored bytes differ from the frozen hash, pixels identical

Found 2026-12-09 18:30 UTC when the LLM arm's server check failed on T1-60 only (before any arm ran).

- `t1_SHA256SUMS` (frozen 16:31 UTC in 00d8a81) has T1-60 = e55d120b..., which is the hash of the
  original screenshot file. The project file store re-encoded that JPEG a moment after it was
  hashed, so the file in the frozen Drive zip `cv1-t1.zip` (sha256 72860cb0..., unchanged) holds
  T1-60 as 5b19aaab... . The other 89 screenshots were hashed after their re-encode and match.
- The two files decode to the same pixels: sha256 of the decoded RGB bytes (Pillow) is
  c49cfd5c281be7247eebd033fda544b957d48662f9012c3264d9b34fc9a7ce01 for both, 1408 x 638.
- Both arms read the zip's file. `t1_zip_contents_SHA256SUMS` = `t1_SHA256SUMS` with that one
  line replaced; runners check against it, and the Colab run also checks the decoded-pixel hash.
- Nothing about the screenshot, its content or the test changed. Reported to Fadi with the results.
