"""The historical scenarios of the coach simulator (docs/coach-simulator.md).

Only the definitions live here. The bars are imported on the server into ``sim_candles``
(``python -m app.cli sim-import``); a scenario whose bars are missing is listed as not
available. The briefings describe the market as it stood at the start, never what came after.
Times are UTC.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta


@dataclass(frozen=True)
class Scenario:
    key: str
    symbol: str
    title_ar: str
    title_en: str
    briefing_ar: str
    briefing_en: str
    start: datetime  # the replay starts here
    end: datetime  # and finishes here (the account is closed at the last price)
    history_days: int  # the bars shown before the start, for context
    difficulty: str  # beginner | intermediate | advanced
    skills_ar: tuple[str, ...]
    initial_balance: float = 10_000.0
    leverage: int = 100
    contract_size: float = 100.0  # gold: 1 lot = 100 oz
    cost_per_lot: float = 30.0  # USD round trip per lot (about a 0.30 spread)
    min_lot: float = 0.01
    lot_step: float = 0.01
    max_lot: float = 20.0
    price_precision: int = 2

    @property
    def history_start(self) -> datetime:
        return self.start - timedelta(days=self.history_days)

    @property
    def days(self) -> float:
        return (self.end - self.start).total_seconds() / 86400


def _t(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        key="gold-nfp-2024-08",
        symbol="XAUUSD",
        title_ar="يوم الوظائف الأمريكية (NFP)",
        title_en="A US jobs report day (NFP)",
        briefing_ar=(
            "الجمعة، أول آب 2024 قبل التقرير الشهري للوظائف الأمريكية. الذهب قريب من قمته "
            "التاريخية والسوق ينتظر الرقم ليقرر هل يخفض الفيدرالي الفائدة قريباً. مهمتك: "
            "إدارة صفقة واحدة أو اثنتين حول الخبر بدون مخاطرة زائدة."
        ),
        briefing_en=(
            "Friday, early August 2024, before the monthly US jobs report. Gold trades near its "
            "record and the market waits for the number to judge how soon the Fed cuts. Your "
            "task: manage one or two trades around the release without excess risk."
        ),
        start=_t(2024, 8, 2, 6, 0),
        end=_t(2024, 8, 2, 20, 0),
        history_days=3,
        difficulty="beginner",
        skills_ar=("حجم الصفقة قبل الخبر", "وقف الخسارة", "الصبر"),
    ),
    Scenario(
        key="gold-covid-2020-03",
        symbol="XAUUSD",
        title_ar="انهيار كورونا (آذار 2020)",
        title_en="The COVID crash (March 2020)",
        briefing_ar=(
            "آذار 2020. الفيروس ينتشر خارج الصين، الأسهم تهبط بقوة، والفيدرالي خفّض الفائدة "
            "بشكل طارئ. الذهب ارتفع كملاذ آمن لكن السيولة تشحّ في كل الأسواق. التقلب أعلى بكثير "
            "من الطبيعي: الحجم الصحيح أهم من الاتجاه."
        ),
        briefing_en=(
            "March 2020. The virus spreads beyond China, stocks fall hard and the Fed made an "
            "emergency cut. Gold rallied as a haven, but liquidity is drying up everywhere. "
            "Volatility is far above normal: the right size matters more than the direction."
        ),
        start=_t(2020, 3, 9, 0, 0),
        end=_t(2020, 3, 27, 20, 0),
        history_days=5,
        difficulty="advanced",
        skills_ar=("التحجيم بالتقلب", "الهامش", "تحمّل التراجع"),
    ),
    Scenario(
        key="gold-ath-2020-08",
        symbol="XAUUSD",
        title_ar="قمة الذهب التاريخية (آب 2020)",
        title_en="Gold's record high (August 2020)",
        briefing_ar=(
            "آب 2020. الذهب صاعد بقوة لأسابيع وتجاوز 2000 دولار لأول مرة، والجميع يتحدث عن "
            "أهداف أعلى. هل تلحق بالترند، وأين تضع وقفك إذا انعكس السوق؟"
        ),
        briefing_en=(
            "August 2020. Gold has rallied for weeks and crossed 2,000 USD for the first time; "
            "everyone talks about higher targets. Do you chase the trend, and where is your stop "
            "if it turns?"
        ),
        start=_t(2020, 8, 5, 0, 0),
        end=_t(2020, 8, 14, 20, 0),
        history_days=5,
        difficulty="intermediate",
        skills_ar=("ملاحقة الترند", "تحريك الوقف", "جني الأرباح"),
    ),
    Scenario(
        key="gold-ukraine-2022-02",
        symbol="XAUUSD",
        title_ar="الحرب في أوكرانيا (شباط 2022)",
        title_en="War in Ukraine (February 2022)",
        briefing_ar=(
            "نهاية شباط 2022. التوتر على حدود أوكرانيا في أعلى درجاته والتضخم الأمريكي عند أعلى "
            "مستوى منذ عقود. الأخبار الجيوسياسية قد تحرك الذهب عشرات الدولارات بدقائق."
        ),
        briefing_en=(
            "Late February 2022. Tension on the Ukrainian border is at its peak and US inflation "
            "is the highest in decades. Geopolitical headlines can move gold tens of dollars "
            "within minutes."
        ),
        start=_t(2022, 2, 22, 0, 0),
        end=_t(2022, 3, 11, 20, 0),
        history_days=5,
        difficulty="advanced",
        skills_ar=("الفجوات السعرية", "الوقف على الأخبار", "عدم الانتقام"),
    ),
    Scenario(
        key="gold-rates-2022-09",
        symbol="XAUUSD",
        title_ar="أزمة الفائدة: CPI والفيدرالي (أيلول 2022)",
        title_en="Rate crisis: CPI and the Fed (September 2022)",
        briefing_ar=(
            "أيلول 2022. الفيدرالي يرفع الفائدة بأسرع وتيرة منذ الثمانينات والدولار قوي جداً. "
            "هذا الأسبوعان فيهما تقرير التضخم (CPI) واجتماع الفيدرالي. خطط لحجمك قبل كل خبر."
        ),
        briefing_en=(
            "September 2022. The Fed hikes at the fastest pace since the 1980s and the dollar "
            "is very strong. These two weeks hold the CPI report and a Fed meeting. Plan your "
            "size before each release."
        ),
        start=_t(2022, 9, 12, 0, 0),
        end=_t(2022, 9, 23, 20, 0),
        history_days=5,
        difficulty="intermediate",
        skills_ar=("التداول حول الأخبار", "نسبة العائد للمخاطرة", "الانضباط"),
    ),
    Scenario(
        key="gold-svb-2023-03",
        symbol="XAUUSD",
        title_ar="أزمة بنك SVB (آذار 2023)",
        title_en="The SVB bank crisis (March 2023)",
        briefing_ar=(
            "آذار 2023. بنك وادي السيليكون يواجه سحوبات ضخمة والأسواق تخاف من أزمة مصرفية. "
            "الذهب كان يهبط مع توقع رفع الفائدة. كيف ستتصرف إذا تغيّر المزاج فجأة؟"
        ),
        briefing_en=(
            "March 2023. Silicon Valley Bank faces a run and markets fear a banking crisis. "
            "Gold had been falling on rate-hike bets. How will you act if the mood flips "
            "suddenly?"
        ),
        start=_t(2023, 3, 9, 0, 0),
        end=_t(2023, 3, 24, 20, 0),
        history_days=5,
        difficulty="intermediate",
        skills_ar=("تغيّر الاتجاه", "قطع الخاسر", "ترك الرابح"),
    ),
)

BY_KEY: dict[str, Scenario] = {s.key: s for s in SCENARIOS}


def get(key: str) -> Scenario | None:
    return BY_KEY.get(key)
