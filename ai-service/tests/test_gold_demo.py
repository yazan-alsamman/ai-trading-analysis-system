"""Gold demo check (app/research/gold_demo.py) on a hand-built MT5 history report."""

import numpy as np
import pandas as pd
import pytest

from app.research import gold_demo as gd

HEAD = "<html><body><table>"
TAIL = "</table></body></html>"


def row(*cells: str, hidden: dict[int, str] | None = None) -> str:
    out = []
    for k, c in enumerate(cells):
        if hidden and k in hidden:
            out.append(f'<td class="hidden" colspan="8">{hidden[k]}</td>')
        out.append(f"<td>{c}</td>")
    return "<tr>" + "".join(out) + "</tr>"


def report() -> bytes:
    """A sell filled at a stop order (LVL4H PDL) that hits its SL, a buy at market (PIVOT R1)
    closed by the EA, and a position of another program."""
    html = [
        HEAD,
        row("Trade History Report"),
        row("Positions"),
        row(
            "Time",
            "Position",
            "Symbol",
            "Type",
            "Volume",
            "Price",
            "S / L",
            "T / P",
            "Time",
            "Price",
            "Commission",
            "Swap",
            "Profit",
        ),  # fmt: skip
        row(
            "2026.11.10 12:18:07",
            "101",
            "GOLD",
            "sell",
            "0.03",
            "4080.10",
            "4096.27",
            "",
            "2026.11.10 13:01:00",
            "4096.37",
            "-0.21",
            "0.00",
            "-48.81",
            hidden={4: "LVL4H PDL"},
        ),  # fmt: skip
        row(
            "2026.11.10 15:00:02",
            "102",
            "GOLD",
            "buy",
            "0.01",
            "4100.50",
            "4090.00",
            "",
            "2026.11.10 23:45:00",
            "4110.50",
            "-0.07",
            "0.00",
            "10.00",
            hidden={4: "PIVOT R1"},
        ),  # fmt: skip
        row(
            "2026.11.10 16:00:00",
            "103",
            "GOLD",
            "buy",
            "0.10",
            "4100.00",
            "4090.00",
            "",
            "2026.11.10 16:30:00",
            "4101.00",
            "0.00",
            "0.00",
            "10.00",
            hidden={4: "other bot"},
        ),  # fmt: skip
        row(""),
        row("Orders"),
        row(
            "Open Time",
            "Order",
            "Symbol",
            "Type",
            "Volume",
            "Price",
            "S / L",
            "T / P",
            "Time",
            "State",
            "Comment",
        ),  # fmt: skip
        row(
            "2026.11.10 12:15:00",
            "101",
            "GOLD",
            "sell stop",
            "0.03 / 0.03",
            "4080.17",
            "4096.27",
            "",
            "2026.11.10 12:18:07",
            "filled",
            "LVL4H PDL",
        ),  # fmt: skip
        row(
            "2026.11.10 15:00:01",
            "102",
            "GOLD",
            "buy",
            "0.01 / 0.01",
            "market",
            "4089.00",
            "",
            "2026.11.10 15:00:02",
            "filled",
            "PIVOT R1",
        ),  # fmt: skip
        row(
            "2026.11.10 16:00:00",
            "103",
            "GOLD",
            "buy",
            "0.10 / 0.10",
            "market",
            "4090.00",
            "",
            "2026.11.10 16:00:00",
            "filled",
            "other bot",
        ),  # fmt: skip
        row(""),
        row("Deals"),
        row(
            "Time",
            "Deal",
            "Symbol",
            "Type",
            "Direction",
            "Volume",
            "Price",
            "Order",
            "Commission",
            "Fee",
            "Swap",
            "Profit",
            "Balance",
            "Comment",
        ),  # fmt: skip
        row(
            "2026.11.10 13:01:00",
            "9",
            "GOLD",
            "buy",
            "out",
            "0.03",
            "4096.37",
            "201",
            "0.00",
            "0.00",
            "0.00",
            "-48.81",
            "9 951.19",
            "[sl 4096.27]",
        ),  # fmt: skip
        row(
            "2026.11.10 23:45:00",
            "10",
            "GOLD",
            "sell",
            "out",
            "0.01",
            "4110.50",
            "202",
            "0.00",
            "0.00",
            "0.00",
            "10.00",
            "9 961.19",
            "",
        ),  # fmt: skip
        row(""),
        TAIL,
    ]
    return "".join(html).encode("utf-16")


def test_the_report_gives_the_eas_trades() -> None:
    t = gd.demo_trades(gd.report_tables(gd._decode(report())))
    assert t["strategy"].tolist() == ["LVL4H", "PIVOT"]  # the other program's trade is left out
    s, b = t.iloc[0], t.iloc[1]
    assert (s["kind"], s["dir"], s["bar_server"], s["exit"]) == (
        "PDL",
        -1,
        "2026.11.10 12:15:00",
        "sl",
    )
    assert s["level"] == pytest.approx(4080.17)
    assert s["risk"] == pytest.approx(16.10)  # the stop order's level to its first SL
    assert s["gross"] == pytest.approx(-(4096.37 - 4080.17) / 16.10)
    assert s["net"] == pytest.approx((-48.81 - 0.21) / (16.10 * 0.03 * 100))
    assert s["slip"] == pytest.approx(0.07)  # filled $0.07 below a sell stop
    assert np.isnan(b["level"])  # a market entry: D from the fill
    assert b["risk"] == pytest.approx(4100.50 - 4089.00)
    assert b["exit"] == "ea"


def test_match_and_the_stop_rules() -> None:
    demo = gd.demo_trades(gd.report_tables(gd._decode(report())))
    py = pd.DataFrame({
        "strategy": ["LVL4H", "ASIA"],
        "bar_server": ["2026.11.10 12:15:00", "2026.11.10 10:00:00"],
        "dir": [-1.0, 1.0], "level": [4080.17, 4070.0], "risk": [16.10, 15.0],
        "gross": [-1.0, 0.5], "net": [-1.02, 0.48], "net_slip": [-1.03, 0.48],
        "exit": ["sl", "time"],
    })  # fmt: skip
    j = gd.match(py, demo)
    assert sorted(j["_merge"].astype(str)) == ["both", "left_only", "right_only"]
    st = {n: (c, s) for n, c, _, s in gd.stop_status(demo)}
    assert st["LVL4H"][0] == 1 and st["LVL4H"][1].startswith("first check at 100")
    many = pd.DataFrame({"strategy": "ASIA", "net": [-0.2] * 120})
    st = {n: s for n, _, _, s in gd.stop_status(many)}
    assert "checked at 100" in st["ASIA"] and "stop" in st["ASIA"]


def test_python_trades_count_from_when_the_ea_turned_the_strategy_on() -> None:
    py = pd.DataFrame(
        {
            "strategy": ["LVL4H", "ROUND", "ROUND", "ROUND", "ASIA"],
            "bar_server": [
                "2026.11.10 11:00:00",  # not listed: from --start
                "2026.11.12 10:25:00",  # before ROUND was on
                "2026.11.12 14:10:00",  # the bar it was turned on
                "2026.11.13 09:00:00",
                "2026.11.10 20:35:00",  # the bar before
            ],
        }
    )
    on = {"ROUND": "2026.11.12 14:10:00", "ASIA": "2026.11.10 20:40:00"}
    out = gd.after_ea_on(py, on)
    assert out["bar_server"].tolist() == [
        "2026.11.10 11:00:00",
        "2026.11.12 14:10:00",
        "2026.11.13 09:00:00",
    ]


def xlsx(rows: list[list[str]]) -> bytes:
    """A minimal .xlsx with inline strings, as MT5's "Open XML" report lays it out."""
    import io
    import zipfile

    def cell(r: int, c: int, v: str) -> str:
        ref = chr(65 + c) + str(r + 1)
        return f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>'

    body = "".join(
        f'<row r="{r + 1}">' + "".join(cell(r, c, v) for c, v in enumerate(row) if v) + "</row>"
        for r, row in enumerate(rows)
    )
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        sheet = f'<worksheet xmlns="{ns}"><sheetData>{body}</sheetData></worksheet>'
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


def test_the_xlsx_report_takes_the_comment_from_the_order(tmp_path) -> None:
    pos_head = ["Time", "Position", "Symbol", "Type", "Volume", "Price", "S / L", "T / P",
                "Time", "Price", "Commission", "Swap", "Profit"]  # fmt: skip
    rows = [
        ["Trade History Report"],
        ["Positions"],
        pos_head,
        [
            "2026.11.10 12:17:00",
            "101",
            "GOLD",
            "sell",
            "0.03",
            "4080.17",
            "4062.11",
            "",
            "2026.11.10 16:20:00",
            "4053.86",
            "-0.22",
            "0.00",
            "78.93",
        ],  # fmt: skip
        ["Orders"],
        [
            "Open Time",
            "Order",
            "Symbol",
            "Type",
            "Volume",
            "Price",
            "S / L",
            "T / P",
            "Time",
            "State",
            "",
            "Comment",
        ],  # fmt: skip
        [
            "2026.11.10 12:15:00",
            "101",
            "GOLD",
            "sell stop",
            "0.03 / 0.03",
            "4080.22",
            "4096.27",
            "",
            "2026.11.10 12:17:00",
            "filled",
            "",
            "PIVOT S1",
        ],  # fmt: skip
        ["Deals"],
    ]
    path = tmp_path / "r.xlsx"
    path.write_bytes(xlsx(rows))
    t = gd.demo_trades(gd.read_report(path))
    assert t[["strategy", "kind", "bar_server"]].values.tolist() == [
        ["PIVOT", "S1", "2026.11.10 12:15:00"]
    ]
    assert t["risk"].iloc[0] == pytest.approx(16.05)
    assert t["net"].iloc[0] == pytest.approx((78.93 - 0.22) / (16.05 * 3))


def test_the_monitor_reads_the_five_and_round_only() -> None:
    demo = pd.DataFrame({"strategy": ["LVL4H", "PWREJ", "ROUND"], "net": [0.1, -1.0, 0.2]})
    out = gd.monitored(demo)
    assert out["strategy"].tolist() == ["LVL4H", "ROUND"]
    assert "PWREJ" in gd.STRATEGIES and "PWREJ" in gd.EA_ON


def test_positions_the_ea_did_not_open_are_listed_apart() -> None:
    tables = gd.report_tables(gd._decode(report()))
    man = gd.manual_positions(tables)
    assert len(man) == 1  # the other program's trade
    assert len(gd.demo_trades(tables)) == 2  # and not among the EA's
    lines = gd.left_out(tables)
    assert lines[0].startswith("Left out: 1 positions not opened by the EA")
    assert any("2026.11.20" in x for x in lines)


def test_python_trades_of_an_excluded_day_are_not_expected() -> None:
    py = pd.DataFrame({"strategy": ["ASIA", "PIVOT", "ASIA"],
                       "bar_server": ["2026.11.19 23:55:00", "2026.11.20 10:00:00",
                                      "2026.11.21 00:00:00"]})  # fmt: skip
    out = gd.without_excluded(py, {"2026.11.20": "test"})
    assert out["bar_server"].tolist() == ["2026.11.19 23:55:00", "2026.11.21 00:00:00"]
