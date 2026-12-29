# استورد النماذج هنا حتى يراها Alembic
from app.db.base import Base
from app.models.ai import (
    AIAlertFollow,
    AIEvaluationRun,
    AIModelVersion,
    AISetup,
    AISetupEvent,
    AISetupExplanation,
    AISetupOutbox,
    AISetupSize,
    AISetupTake,
    AIVolatilityDaily,
)
from app.models.apex import (
    ApexEvent,
    ApexModelChallenger,
    ApexPillarHealth,
    ApexRadarSnapshot,
    ApexSetup,
    ApexTraderProfile,
)
from app.models.api_key import ApiKey, Scope
from app.models.backtest import Backtest, BacktestStatus, BacktestTrade
from app.models.candle import Candle, Timeframe
from app.models.chart_analysis import ChartAnalysisRecord
from app.models.chat import Conversation, ConversationStatus, Message
from app.models.custom_strategy import CustomStrategy, CustomStrategyKind, Visibility
from app.models.economic_event import EconomicEvent, EventImpact, EventSource
from app.models.expert import (
    CheckoutSession,
    CheckoutStatus,
    ExpertProfile,
    Invoice,
    InvoiceStatus,
    PaymentEvent,
    PlanInterval,
    Subscription,
    SubscriptionPlan,
    SubscriptionStatus,
)
from app.models.feed import FeedCredential
from app.models.instrument import Instrument, MarketType
from app.models.news import (
    NewsArticle,
    NewsArticleInstrument,
    NewsComment,
    NewsSource,
    NewsSourceKind,
    SentimentLabel,
)
from app.models.notification import (
    Channel,
    DeliveryStatus,
    LoginFingerprint,
    Notification,
    NotificationDelivery,
    NotificationPreference,
    NotificationType,
    Platform,
    Severity,
    TelegramLink,
    UserDevice,
)
from app.models.paper import PaperAccount, PaperOrder, PaperPosition
from app.models.prediction import SignalOutcome
from app.models.price_alert import AlertCondition, AlertRepeat, PriceAlert
from app.models.refresh_token import RefreshToken
from app.models.risk import RiskProfile, SignalPlan
from app.models.sim import SimCandle, SimSession
from app.models.social import (
    Comment,
    ContentReport,
    ContentStatus,
    Follow,
    Post,
    PostDirection,
    PostLike,
    PostVisibility,
    ReportStatus,
    ReportTarget,
)
from app.models.strategy import Signal, SignalSide, UserStrategy
from app.models.triad import TriadEvent, TriadExplain
from app.models.user import User, UserRole
from app.models.workspace import Workspace

__all__ = [
    "AIAlertFollow",
    "AIEvaluationRun",
    "AISetupOutbox",
    "AIModelVersion",
    "AISetup",
    "AISetupEvent",
    "AISetupExplanation",
    "AISetupSize",
    "AISetupTake",
    "AIVolatilityDaily",
    "ChartAnalysisRecord",
    "CheckoutSession",
    "CheckoutStatus",
    "Conversation",
    "ConversationStatus",
    "ExpertProfile",
    "Invoice",
    "InvoiceStatus",
    "Message",
    "PaymentEvent",
    "PlanInterval",
    "Subscription",
    "SubscriptionPlan",
    "SubscriptionStatus",
    "AlertCondition",
    "AlertRepeat",
    "Comment",
    "ContentReport",
    "ContentStatus",
    "Follow",
    "NewsArticle",
    "NewsArticleInstrument",
    "NewsSource",
    "NewsSourceKind",
    "Post",
    "PostDirection",
    "PostLike",
    "PostVisibility",
    "PriceAlert",
    "ReportStatus",
    "ReportTarget",
    "SentimentLabel",
    "Channel",
    "DeliveryStatus",
    "LoginFingerprint",
    "Notification",
    "NotificationDelivery",
    "NotificationPreference",
    "NotificationType",
    "Platform",
    "Severity",
    "TelegramLink",
    "UserDevice",
    "ApiKey",
    "Backtest",
    "BacktestStatus",
    "BacktestTrade",
    "Base",
    "Candle",
    "CustomStrategy",
    "CustomStrategyKind",
    "EconomicEvent",
    "EventImpact",
    "EventSource",
    "Instrument",
    "MarketType",
    "RefreshToken",
    "RiskProfile",
    "Scope",
    "SignalOutcome",
    "Signal",
    "SignalPlan",
    "SignalSide",
    "Timeframe",
    "User",
    "FeedCredential",
    "UserRole",
    "UserStrategy",
    "Visibility",
    "Workspace",
    "NewsComment",
    "PaperAccount",
    "PaperOrder",
    "PaperPosition",
    "SimCandle",
    "SimSession",
    "TriadEvent",
    "TriadExplain",
    "ApexEvent",
    "ApexModelChallenger",
    "ApexPillarHealth",
    "ApexRadarSnapshot",
    "ApexSetup",
    "ApexTraderProfile",
]
