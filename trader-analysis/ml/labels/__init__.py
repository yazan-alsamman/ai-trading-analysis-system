"""Candidate entries and triple-barrier labels (milestone 2, step 3). Training and validation
periods only; the sealed final test is never read (``ml.lockbox``). No features, no model.

Leakage rules this package follows (each is tested):
  * an entry at ``t`` (the close of a bar = the open of the next M1 bar) uses only bars that had
    CLOSED at or before ``t``: R, the entry price and the entry spread;
  * the label reads bars that open in [t, t + T) only, and stops at the first touch;
  * a candidate whose window would cross a period boundary is dropped by ``ml.splits`` BEFORE any
    bar beyond the boundary is requested; reading of a period stops at the period's end;
  * long and short candidates of one timestamp are always kept or dropped together by the period
    rules, and share one set of exclusions that depend on the timestamp only.
"""
