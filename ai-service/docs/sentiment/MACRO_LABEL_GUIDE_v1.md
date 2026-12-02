# Macro headline labelling guide, v1 (Addendum 2, Appendix A)

Frozen 2026-12-02 before the first label. Used by both human labellers and, word for word, as the
instruction text given to the two LLM pre-labellers.

## The question

Reading **only this headline**, would a typical gold trader see it as good, bad or irrelevant for
the **gold price** right now? Do not look up what gold or any market did afterwards; if you know,
ignore it.

Answer with one label and, where they apply, flags.

- **positive**: usually good for gold.
- **negative**: usually bad for gold.
- **neutral**: no clear effect on gold, or the effects cancel.

Flags (zero or more):

- `not_macro`: no macro channel at all (a single company's product or results, sport, culture,
  crime, a human-interest story, a local event). Label it neutral.
- `mixed`: two drivers pull opposite ways and the headline names no cause. Label it neutral.
- `unsure`: you cannot decide within about 20 seconds. Label it neutral.

## Drivers

| Driver | Usually positive for gold | Usually negative for gold | Example and label |
| --- | --- | --- | --- |
| US dollar | dollar falls, DXY lower | dollar rises, DXY higher | "Dollar extends gains after strong data": negative |
| USD pairs | EUR/USD, GBP/USD, AUD/USD up; USD/JPY, USD/CHF, USD/CAD down | USD/JPY, USD/CHF, USD/CAD up; EUR/USD, GBP/USD down | "USD/JPY jumps as the AI rebound continues": negative |
| Fed and rates | cut, dovish, pause after hikes, QE, rate-cut bets rise | hike, hawkish, higher for longer, QT, cut bets fade | "Powell signals more hikes": negative |
| Yields and real rates | yields fall, real yields fall | yields rise, real yields rise | "10-year yield hits 5%": negative |
| Inflation | hotter than expected or inflation fears, with no rate angle | cooler than expected | "CPI hotter than forecast": positive; "Hot CPI lifts bets on another hike": negative |
| Jobs and growth | weak payrolls, rising jobless claims, recession fears, slowdown | strong payrolls, upbeat GDP, soft landing | "US adds 350k jobs, beats forecasts": negative |
| Risk mood | stocks slump, sell-off, risk-off, VIX up, haven demand, bank stress | (plain rally: neutral, see below) | "Wall St sinks on bank fears": positive |
| Geopolitics | war, attack, missile strike, escalation, sanctions shock | ceasefire, peace deal, de-escalation | "Iran fires missiles at Israel": positive |
| Trade and fiscal | new tariffs, trade war, debt-ceiling fight, shutdown, downgrade of a sovereign | trade deal, crisis averted | "US slaps new tariffs on China": positive |
| Official and ETF demand | central-bank buying, ETF inflows | central-bank selling, ETF outflows | "China central bank adds gold for 10th month": positive |
| Gold itself | gold rises, record high | gold falls | "Gold slides as dollar firms": negative |

## Rules for unclear cases

1. Two drivers pulling opposite ways: the driver named as the cause wins ("Stocks rally as yields
   fall": yields fall, positive). No cause named: neutral + `mixed`.
2. A scheduled event with no outcome yet ("Fed decision due Wednesday", "Traders await CPI"):
   neutral.
3. Expectations count as news: "Traders boost bets on a June cut": positive.
4. An equity rally alone, with no dollar or rate angle: neutral. A crash or panic: positive.
5. Non-US data: neutral, unless the headline says it moves the dollar or global risk ("ECB hikes,
   euro jumps": positive through a weaker dollar).
6. Oil: a supply shock tied to war or attack is geopolitics (positive); a plain oil price move is
   neutral.
7. Past-tense recaps and opinion pieces are labelled like news. Questions and teasers with no
   stance: neutral.
8. "Gold" in another sense (a gold medal, a gold card, "golden"): `not_macro`, neutral.
9. Data released "as expected" or "in line": neutral.
