"""M14: among manual closes, losses held longer than wins, or larger than them."""

from random import Random
from statistics import fmean, median

from app.ledger import Level
from app.rules.context import Context, Outcome, Trade
from app.rules.models import Scope


def _seconds(trades: list[Trade]) -> list[float]:
    return [(t.close_time - t.entry_time).total_seconds() for t in trades]


def _lower_bound(losers: list[float], winners: list[float], settings: dict) -> float | None:
    """The bootstrap lower bound of median(losers) / median(winners); seeded, so repeatable."""
    random = Random(settings["m14_bootstrap_seed"])
    ratios = []
    for _ in range(settings["m14_bootstrap_iterations"]):
        top = median(random.choices(losers, k=len(losers)))
        bottom = median(random.choices(winners, k=len(winners)))
        ratios.append(top / bottom if bottom else float("inf"))
    ratios.sort()
    return ratios[int((1 - settings["m14_confidence"]) / 2 * len(ratios))]


def disposition(context: Context) -> Outcome:
    outcome = Outcome("M14")
    settings = context.config.rules
    manual = [t for t in context.closes() if t.close_reason == "manual_or_unknown"]
    wins = [t for t in manual if t.net > 0]
    losses = [t for t in manual if t.net < 0]
    short_wins = max(settings["m14_min_wins"] - len(wins), 0)
    short_losses = max(settings["m14_min_losses"] - len(losses), 0)
    if short_wins or short_losses:
        needed = (
            f"{short_wins} more winning and {short_losses} more losing manual closes "
            f"(have {len(wins)} and {len(losses)})"
        )
        outcome.status("insufficient_evidence", (), needed)
        return outcome

    loss_times, win_times = _seconds(losses), _seconds(wins)
    ratio, bound = None, None
    if median(win_times):
        ratio = median(loss_times) / median(win_times)
        bound = _lower_bound(loss_times, win_times, settings)
    held_longer = (
        ratio is not None
        and ratio >= settings["m14_holding_ratio"]
        and bound > settings["m14_interval_floor"]
    )

    # In R (result over initial risk) only if every trade has that risk, else in money.
    in_r = all(
        t.position.initial_sl is not None and t.risk.risk_amount_usd.value for t in wins + losses
    )

    def size(t: Trade) -> float:
        return abs(t.net / t.risk.risk_amount_usd.value) if in_r else abs(t.net)

    win_to_loss = fmean(map(size, wins)) / fmean(map(size, losses))
    smaller_wins = win_to_loss < settings["m14_win_to_loss"]

    if held_longer or smaller_wins:
        outcome.hit(
            context,
            Scope("trader", tuple(t.ticket for t in wins + losses)),
            {"trades": max((t.level for t in wins + losses), default=Level.U)},
            "behavioural_warning",
            measured=ratio if held_longer else win_to_loss,
            threshold=settings["m14_holding_ratio" if held_longer else "m14_win_to_loss"],
            holding_ratio=ratio,
            holding_ratio_lower_bound=bound,
            win_to_loss=win_to_loss,
            unit="R" if in_r else "account currency",
            held_longer=held_longer,
            smaller_wins=smaller_wins,
        )
    return outcome
