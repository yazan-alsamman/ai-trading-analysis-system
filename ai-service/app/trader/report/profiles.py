"""Format profiles: every word the parser looks for in a report, per report language.

Adding a language means adding a ``FormatProfile`` to ``PROFILES``; the parser does not change.
Column and label keys are the parser's own names; the values are the report's words. A column may
list alternatives. A repeated header gets a suffix in order of appearance ("Time", "Time_2").
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SectionFormat:
    title: str
    required: dict[str, tuple[str, ...]]
    optional: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class FormatProfile:
    name: str
    report_title: str
    sections: dict[str, SectionFormat]  # keys: the parser's section names
    results_title: str
    header_labels: dict[str, str]
    summary_labels: dict[str, str]
    words: dict[str, str]  # report word -> canonical value
    close_tags: dict[str, str]  # first word of a "[...]" deal comment -> close reason
    # True: "," is always a thousands separator and "." the decimal point (never "1,234" = 1.234).
    comma_is_thousands: bool = False
    # False: the report's "Open Positions" / "Working Orders" titles in this language are not known
    open_sections_known: bool = True


def _columns(**names: str | tuple[str, ...]) -> dict[str, tuple[str, ...]]:
    return {key: (v,) if isinstance(v, str) else v for key, v in names.items()}


MT5_EN = FormatProfile(
    name="mt5_en",
    report_title="Trade History Report",
    sections={
        "Positions": SectionFormat(
            "Positions",
            _columns(
                time="Time",
                ticket="Position",
                symbol="Symbol",
                type="Type",
                volume="Volume",
                price="Price",
                sl="S / L",
                tp="T / P",
                close_time="Time_2",
                close_price="Price_2",
                commission="Commission",
                swap="Swap",
                profit="Profit",
            ),
            _columns(comment="Comment"),
        ),
        "Orders": SectionFormat(
            "Orders",
            _columns(
                time="Open Time",
                ticket="Order",
                symbol="Symbol",
                type="Type",
                volume="Volume",
                price="Price",
                sl="S / L",
                tp="T / P",
                done_time="Time",
                state="State",
                comment="Comment",
            ),
            {},
        ),
        "Deals": SectionFormat(
            "Deals",
            _columns(
                time="Time",
                ticket="Deal",
                symbol="Symbol",
                type="Type",
                direction="Direction",
                volume="Volume",
                price="Price",
                order="Order",
                commission="Commission",
                fee="Fee",
                swap="Swap",
                profit="Profit",
                balance="Balance",
                comment="Comment",
            ),
            {},
        ),
        "Open Positions": SectionFormat(
            "Open Positions",
            _columns(
                time="Time",
                ticket="Position",
                symbol="Symbol",
                type="Type",
                volume="Volume",
                price="Price",
            ),
            _columns(
                sl="S / L",
                tp="T / P",
                current_price=("Market Price", "Price_2"),
                swap="Swap",
                profit="Profit",
                comment="Comment",
            ),
        ),
        "Working Orders": SectionFormat(
            "Working Orders",
            _columns(
                time="Open Time",
                ticket="Order",
                symbol="Symbol",
                type="Type",
                volume="Volume",
                price="Price",
            ),
            _columns(
                sl="S / L",
                tp="T / P",
                current_price=("Market Price", "Price_2"),
                state="State",
                comment="Comment",
            ),
        ),
    },
    results_title="Results",
    header_labels={"account": "Account:", "company": "Company:", "date": "Date:", "name": "Name:"},
    summary_labels={
        "balance": "Balance:",
        "equity": "Equity:",
        "credit": "Credit Facility:",
        "floating_pl": "Floating P/L:",
        "margin": "Margin:",
        "free_margin": "Free Margin:",
        "margin_level_pct": "Margin Level:",
    },
    words={
        "buy": "buy",
        "sell": "sell",
        "buy limit": "buy limit",
        "sell limit": "sell limit",
        "buy stop": "buy stop",
        "sell stop": "sell stop",
        "buy stop limit": "buy stop limit",
        "sell stop limit": "sell stop limit",
        "balance": "balance",
        "in": "in",
        "out": "out",
        "out by": "out_by",  # Close By: two opposite positions closed against each other
        "in/out": "in_out",  # netting: a reversal that closes one position and opens the next
        "filled": "filled",
        "placed": "placed",
        "canceled": "canceled",
        "market": "market",
        "demo": "demo",
        "real": "real",
        "Hedge": "Hedge",
        "Netting": "Netting",
    },
    close_tags={"sl": "sl", "tp": "tp", "so": "stop_out"},
)


def _arabic_sections() -> dict[str, SectionFormat]:
    return {
        "Positions": SectionFormat(
            "الأوضاع",
            _columns(
                time="الوقت",
                ticket="موقف",
                symbol="الرمز",
                type="النوع",
                volume="الحجم",
                price="سعر",
                sl="S / L",
                tp="T / P",
                close_time="الوقت_2",
                close_price="سعر_2",
                commission="عمولة",
                swap="مقايضة",
                profit="ربح",
            ),
            _columns(comment="ملاحظة"),
        ),
        "Orders": SectionFormat(
            "الأوامر",
            _columns(
                time="وقت الفتح",
                ticket="الطلب",
                symbol="الرمز",
                type="النوع",
                volume="الحجم",
                price="سعر",
                sl="S / L",
                tp="T / P",
                done_time="الوقت",
                state="حالة",
                comment="ملاحظة",
            ),
            {},
        ),
        "Deals": SectionFormat(
            "الصفقات",
            _columns(
                time="الوقت",
                ticket="صفقة",
                symbol="الرمز",
                type="النوع",
                direction="الاتجاه",
                volume="الحجم",
                price="سعر",
                order="الطلب",
                commission="عمولة",
                fee="رسوم",
                swap="مقايضة",
                profit="ربح",
                balance="الرصيد",
                comment="ملاحظة",
            ),
            {},
        ),
        "Open Positions": SectionFormat(
            "المراكز المفتوحة",
            _columns(
                time="الوقت",
                ticket="موقف",
                symbol="الرمز",
                type="النوع",
                volume="الحجم",
                price="سعر",
            ),
            _columns(
                sl="S / L",
                tp="T / P",
                current_price=("سعر السوق", "سعر_2"),
                swap="مقايضة",
                profit="ربح",
                comment="ملاحظة",
            ),
        ),
        "Working Orders": SectionFormat(
            "أوامر العمل",
            _columns(
                time="وقت الفتح",
                ticket="الطلب",
                symbol="الرمز",
                type="النوع",
                volume="الحجم",
                price="سعر",
            ),
            _columns(
                sl="S / L",
                tp="T / P",
                current_price=("سعر السوق", "سعر_2"),
                state="حالة",
                comment="ملاحظة",
            ),
        ),
    }


# MT5 with the Arabic interface. Every data value (buy, sell, close by, filled, market ...) stays
# English; only titles, column names and labels are Arabic, and the thousands separator is ",".
# The Arabic titles of "Open Positions" and "Working Orders" come from a report with open trades.
# MT5 Arabic UI could not export XLSX in testing: Arabic users upload HTML.
MT5_AR = FormatProfile(
    name="mt5_ar",
    report_title="تقرير تاريخ التجارة",
    sections=_arabic_sections(),
    results_title="النتائج",
    header_labels={
        "account": "الحساب:",
        "company": "الشركة:",
        "date": "التاريخ:",
        "name": "الاسم:",
    },
    summary_labels={
        "balance": "الرصيد:",
        "equity": "أسهم عادية:",
        "credit": "تسهيل ائتماني:",
        "floating_pl": "عائم P/L:",
        "margin": "الهامش:",
        "free_margin": "الهامش الحر:",
        "margin_level_pct": "مستوى الهامش:",
    },
    words=MT5_EN.words,
    close_tags=MT5_EN.close_tags,
    comma_is_thousands=True,
)

PROFILES: tuple[FormatProfile, ...] = (MT5_EN, MT5_AR)
