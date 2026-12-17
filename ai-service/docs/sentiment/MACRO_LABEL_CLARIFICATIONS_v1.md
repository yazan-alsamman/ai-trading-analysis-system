# Macro labelling guide v1: clarification note 1

Dated 2026-12-04, written before the isolated labelling run (Addendum 2, §6, change to steps 3
and 4, at Fadi's request of 2026-12-04). It adds to `MACRO_LABEL_GUIDE_v1.md` (SHA-256
`a59593f00556c29bc1df2fa92bbee3c0b5991fa68dd9f6264a9a1bc127c9dd88`), which stays frozen; where a
case is not covered below, the guide alone decides. The cases come from a first labelling pass
whose labels were discarded (TRIALS.md). Each clarification is given to the labeller with the
guide and applies to every split, V2 included.

**C1. Non-US data and policy.** Rule 5 holds: neutral, unless the headline names a move of the US
dollar, of a currency against the dollar, or of global risk. A named move of a currency against
the dollar is read through the USD-pairs row (euro, sterling, yen, Swiss franc, Australian, New
Zealand or Canadian dollar). A move between two non-US currencies is neutral.

**C2. Treasury auctions.** A result with no word on demand is neutral, with no flag. Weak demand,
a tail or a higher-than-expected yield: yields rise, negative. Strong demand or a stop-through:
yields fall, positive.

**C3. Data near or without a forecast.** A print described as in line or as expected, or within
the rounding of the forecast it names, is neutral (rule 9). A print with no forecast and no
direction word is neutral. A direction word in the headline decides (beats, misses, slumps, surges,
worst or best since, weaker or stronger than expected), through the guide's driver row.

**C4. Talks and diplomacy.** Progress in talks, proposals, a positive response, a mediator's draft:
de-escalation, negative. Talks failing, a proposal rejected, "no deal" or "not ready to negotiate":
escalation, positive. Commentary on a conflict with no new event: neutral, with no flag.

**C5. Gold's own move.** When the headline states what gold did, the "Gold itself" row decides,
even if other drivers in the same headline point the other way.

**C6. Fiscal.** A record or widening US budget deficit, a shutdown, a debt-ceiling or fiscal-cliff
fight, a US downgrade: positive. A deficit shrinking, a shutdown averted, a fiscal deal: negative.
A stimulus package or spending bill on its own: neutral + `unsure`.

**C7. Fed holds.** "Fed holds" with no stated context is neutral. A pause or hold described as after
hikes is positive; a hold described as hawkish is negative.

**C8. Fed officials on inflation.** A Fed official worried about inflation, or calling for tighter
policy, has a rate angle: Fed and rates, negative. A Fed official worried about growth or calling
for easier policy: positive. The inflation row's "no rate angle" applies only to data and to
inflation fears not voiced by a central banker.

**C9. Oil.** A plain oil move is neutral (rule 6). An oil move whose stated cause is a geopolitical
event is read through the geopolitics row by the event's direction.

**C10. Market wraps.** Two drivers pointing the same way: that label. Two drivers pointing opposite
ways with no stated cause: neutral + `mixed` (rule 1).

**C11. Equity declines.** Falls, drops, tumbles, slides, sinks, plunges, sell-off, rout: risk mood,
positive. Slips, edges lower, ends lower, little changed: neutral. A rally alone stays neutral
(rule 4).

**C12. Sovereign downgrades.** A US downgrade is positive (trade and fiscal row). A downgrade of
another sovereign or a non-US institution follows rule 5: neutral, unless the headline names
contagion, global risk or a dollar move.

**C13. Attacks and conflicts.** An attack, strike or escalation involving the United States,
Russia, Ukraine, Israel, Iran, North Korea, China or Taiwan, or the wider Middle East: positive. A
local incident elsewhere, with no wider escalation named: neutral.

**C14. Commodities and metals.** A broad commodities move with no metal named: neutral. Gold,
precious metals or "metals" named: the "Gold itself" row. Physical demand, fund flows and bank
forecasts for gold: the "Official and ETF demand" row or "Gold itself" by direction.

**C15. Yield-curve inversion.** With recession named: jobs and growth, positive. Without: neutral +
`unsure`.

**C16. FX analysis and forecasts.** A stated direction or forecast for a dollar pair counts as an
expectation (rule 3) and is read through the USD-pairs row. Range-bound, "indecision" or
level-only pieces: neutral.

**C17. Scope of `not_macro`.** Use it only when there is no macro channel at all (guide, Flags).
War, diplomacy and policy commentary with no new event is neutral without the flag.

**C18. Appointments.** A nomination or appointment at a central bank is neutral unless the headline
calls the person hawkish or dovish.

**C19. Trade between non-US parties.** Rule 5: neutral, unless the headline names the United States,
the dollar or global risk.
