"""M14: among manual closes, losses held longer than wins, or larger than them."""

from random import Random
from statistics import fmean, median

from app.trader.blocks import Blocks
from app.trader.ledger import Level
from app.trader.rules.context import Context, Outcome, Trade
from app.trader.rules.models import Scope


def _seconds(trades: list[Trade]) -> list[float]:
    return [(t.close_time - t.entry_time).total_seconds() for t in trades]


def ratio_interval(
    losers: list[float], winners: list[float], settings: dict, loser_days=None, winner_days=None
) -> tuple:
    """The bootstrap interval of median(losers) / median(winners); seeded, so repeatable. Whole
    report days are resampled together (``*_days``: each value's day)."""
    random = Random(settings["m14_bootstrap_seed"])
    top_blocks, bottom_blocks = Blocks(losers, loser_days), Blocks(winners, winner_days)
    ratios = []
    for _ in range(settings["m14_bootstrap_iterations"]):
        top = median(top_blocks.sample(random))
        bottom = median(bottom_blocks.sample(random))
        ratios.append(top / bottom if bottom else float("inf"))
    ratios.sort()
    tail = int((1 - settings["m14_confidence"]) / 2 * len(ratios))
    return ratios[tail], ratios[-1 - tail]


def manual_closes(context: Context) -> tuple[list[Trade], list[Trade]]:
    """Manually closed winners and losers."""
    manual = [t for t in context.closes() if t.close_reason == "manual_or_unknown"]
    return [t for t in manual if t.net > 0], [t for t in manual if t.net < 0]


def measure(wins: list[Trade], losses: list[Trade], settings: dict) -> dict:
    """Both parts of M14: how long losses are held, and how big wins are, against each other."""
    loss_times, win_times = _seconds(losses), _seconds(wins)
    ratio, interval = None, None
    if median(win_times):
        ratio = median(loss_times) / median(win_times)
        interval = ratio_interval(
            loss_times,
            win_times,
            settings,
            [t.entry_time.date() for t in losses],
            [t.entry_time.date() for t in wins],
        )

    # In R (result over initial risk) only if every trade has that risk, else in money.
    in_r = all(
        t.position.initial_sl is not None and t.risk.risk_amount_usd.value for t in wins + losses
    )

    def size(t: Trade) -> float:
        return abs(t.net / t.risk.risk_amount_usd.value) if in_r else abs(t.net)

    win_to_loss = fmean(map(size, wins)) / fmean(map(size, losses))
    return {
        "holding_ratio": ratio,
        "interval": interval,
        "win_to_loss": win_to_loss,
        "unit": "R" if in_r else "account currency",
        "held_longer": ratio is not None
        and ratio >= settings["m14_holding_ratio"]
        and interval[0] > settings["m14_interval_floor"],
        "smaller_wins": win_to_loss < settings["m14_win_to_loss"],
    }


def disposition(context: Context) -> Outcome:
    outcome = Outcome("M14")
    settings = context.config.rules
    wins, losses = manual_closes(context)
    short_wins = max(settings["m14_min_wins"] - len(wins), 0)
    short_losses = max(settings["m14_min_losses"] - len(losses), 0)
    if short_wins or short_losses:
        needed = (
            f"{short_wins} more winning and {short_losses} more losing manual closes "
            f"(have {len(wins)} and {len(losses)})"
        )
        outcome.status("insufficient_evidence", (), needed)
        return outcome

    found = measure(wins, losses, settings)
    ratio, win_to_loss = found["holding_ratio"], found["win_to_loss"]
    held_longer, smaller_wins = found["held_longer"], found["smaller_wins"]
    if held_longer or smaller_wins:
        outcome.hit(
            context,
            Scope("trader", tuple(t.ticket for t in wins + losses)),
            {"trades": max((t.level for t in wins + losses), default=Level.U)},
            "behavioural_warning",
            measured=ratio if held_longer else win_to_loss,
            threshold=settings["m14_holding_ratio" if held_longer else "m14_win_to_loss"],
            holding_ratio=ratio,
            holding_ratio_lower_bound=found["interval"] and found["interval"][0],
            win_to_loss=win_to_loss,
            unit=found["unit"],
            held_longer=held_longer,
            smaller_wins=smaller_wins,
        )
    return outcome
