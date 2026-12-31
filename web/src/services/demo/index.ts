import { z } from 'zod';
import type { OpportunityAlertPreferences, PriceAlert } from '@/domain/alerts';
import type { ChatMessage, Comment, Post } from '@/domain/community';
import { INSTRUMENT_SYMBOLS } from '@/domain/instruments';
import { TIMEFRAMES } from '@/domain/market';
import type { Session } from '@/domain/user';
import { buildDemoComments, buildDemoConversation, buildDemoExperts, buildDemoNews, buildDemoPosts } from '@/fixtures/community';
import { buildDemoOpportunity } from '@/fixtures/opportunities';
import { buildDemoPredictionHistory } from '@/fixtures/predictions';
import { localId } from '@/lib/cn';
import { readStored, writeStored } from '@/lib/storage';
import { ApiError } from '../errors';
import { OpportunityPreferencesSchema, PriceAlertSchema } from '../schemas';
import type {
  AccountService,
  AlertService,
  AIInsightsService,
  AISetupService,
  ApiKeyService,
  CalendarService,
  CoachService,
  AdminService,
  ApexService,
  MarketContextService,
  AssistantService,
  AuthService,
  BacktestService,
  CommunityService,
  ExpertStudioService,
  InboxService,
  InstrumentDirectoryService,
  MarketDataService,
  NotificationSettingsService,
  OpportunityService,
  PredictionService,
  RiskProfileService,
  Services,
  SocialService,
  StrategyService,
  StrategySignalService,
  WorkspaceSyncService,
} from '../types';
import { composeReply, DEMO_ASSISTANT } from './assistant';
import { DemoMarket } from './demoMarket';
import { demoList, simulateRequest } from './scenario';
import { demoSignalDetector } from './signalDetector';

const ALERTS_KEY = 'ata.demo.alerts.v1';
const OPP_PREFS_KEY = 'ata.demo.opportunityAlerts.v1';
const DEMO_USER_ID = 'demo-user';

function demoMarketService(market: DemoMarket): MarketDataService {
  return {
    async getCandles(symbol, timeframe, options) {
      await simulateRequest(options?.signal, 260);
      const all = market.candles(symbol, timeframe);
      return {
        symbol,
        timeframe,
        candles: demoList(options?.limit ? all.slice(-options.limit) : all),
        volumeKind: 'tick',
        provenance: 'demo',
        asOf: Date.now(),
      };
    },
    async getQuotes(options) {
      await simulateRequest(options?.signal, 120);
      return market.quotes();
    },
    subscribeCandles(symbol, timeframe, { onCandle, onStatus }) {
      onStatus(market.marketStatus());
      return market.subscribe(() => {
        const candle = market.latestCandle(symbol, timeframe);
        if (candle) onCandle(candle);
        onStatus(market.marketStatus());
      });
    },
    subscribeQuotes({ onQuotes, onStatus }) {
      onStatus(market.marketStatus());
      return market.subscribe(() => {
        onQuotes(market.quotes());
        onStatus(market.marketStatus());
      });
    },
  };
}

function demoOpportunityService(market: DemoMarket): OpportunityService {
  return {
    async getLatest(symbol, timeframe, options) {
      await simulateRequest(options?.signal, 380);
      return buildDemoOpportunity(symbol, timeframe, market.candles(symbol, timeframe));
    },
    async list(query, options) {
      await simulateRequest(options?.signal, 420);
      const symbols = query?.symbol ? [query.symbol] : INSTRUMENT_SYMBOLS;
      const timeframes = query?.timeframe ? [query.timeframe] : TIMEFRAMES.map((t) => t.id);
      return demoList(symbols.flatMap((s) => timeframes.map((tf) => buildDemoOpportunity(s, tf, market.candles(s, tf)))));
    },
  };
}

function demoPredictionService(): PredictionService {
  const history = buildDemoPredictionHistory(Date.now());
  return {
    async listHistory(options) {
      await simulateRequest(options?.signal, 300);
      return demoList(history);
    },
  };
}

const AlertListSchema = z.array(PriceAlertSchema);

function seedAlerts(): PriceAlert[] {
  const now = Date.now();
  return [
    {
      id: 'demo-alert-1',
      symbol: 'EURUSD',
      condition: 'crosses_above',
      price: 1.1,
      channels: ['app', 'email'],
      note: 'Example alert created by demo data',
      status: 'active',
      createdAt: now - 3 * 24 * 3600 * 1000,
    },
    {
      id: 'demo-alert-2',
      symbol: 'XAUUSD',
      condition: 'crosses_below',
      price: 2300,
      channels: ['app'],
      note: 'Example alert created by demo data',
      status: 'paused',
      createdAt: now - 26 * 3600 * 1000,
    },
  ];
}

const DEFAULT_OPP_PREFS: OpportunityAlertPreferences = {
  enabled: false,
  minProbability: 0.7,
  symbols: ['EURUSD', 'GBPUSD', 'XAUUSD'],
  timeframes: ['15m', '1h'],
  directions: ['long', 'short'],
  channels: ['app'],
};

/** Alerts persist in this browser only — clearly labelled in the UI. */
function demoAlertService(): AlertService {
  let alerts = readStored(ALERTS_KEY, AlertListSchema, seedAlerts());
  const save = () => writeStored(ALERTS_KEY, alerts);
  const find = (id: string) => {
    const found = alerts.find((a) => a.id === id);
    if (!found) throw new ApiError('not_found', 'Alert not found');
    return found;
  };

  return {
    async list(options) {
      await simulateRequest(options?.signal, 200);
      return demoList([...alerts]);
    },
    async create(draft) {
      await simulateRequest(undefined, 250);
      const alert: PriceAlert = { ...draft, id: localId('alert'), status: 'active', createdAt: Date.now() };
      alerts = [alert, ...alerts];
      save();
      return alert;
    },
    async update(id, patch) {
      await simulateRequest(undefined, 200);
      const updated: PriceAlert = { ...find(id), ...patch };
      alerts = alerts.map((a) => (a.id === id ? updated : a));
      save();
      return updated;
    },
    async remove(id) {
      await simulateRequest(undefined, 200);
      find(id);
      alerts = alerts.filter((a) => a.id !== id);
      save();
    },
    history: () => Promise.reject(new ApiError('not_available', 'Alert trigger history is kept by the backend. This app is running on simulated demo data.')),
    async getOpportunityPreferences(options) {
      await simulateRequest(options?.signal, 150);
      return readStored(OPP_PREFS_KEY, OpportunityPreferencesSchema, DEFAULT_OPP_PREFS);
    },
    async saveOpportunityPreferences(prefs) {
      await simulateRequest(undefined, 250);
      writeStored(OPP_PREFS_KEY, prefs);
      return prefs;
    },
  };
}

function demoCommunityService(getSession: () => Session | null): CommunityService {
  const now = Date.now();
  const news = buildDemoNews(now);
  let comments: Comment[] = buildDemoComments(now);
  let posts: Post[] = buildDemoPosts(now);
  const experts = buildDemoExperts();

  const currentAuthor = () => {
    const s = getSession();
    return s ? { id: s.user.id, name: s.user.name, role: s.user.role } : { id: DEMO_USER_ID, name: 'You (demo)', role: 'trader' as const };
  };

  return {
    async listNews(options) {
      await simulateRequest(options?.signal, 280);
      return demoList(news.map((n) => ({ ...n, commentCount: comments.filter((c) => c.threadId === n.id).length })));
    },
    async listComments(threadId, options) {
      await simulateRequest(options?.signal, 180);
      return comments.filter((c) => c.threadId === threadId).sort((a, b) => a.createdAt - b.createdAt);
    },
    async addComment(threadId, body) {
      await simulateRequest(undefined, 200);
      const comment: Comment = { id: localId('comment'), threadId, author: currentAuthor(), body, createdAt: Date.now() };
      comments = [...comments, comment];
      return comment;
    },
    async listPosts(options) {
      await simulateRequest(options?.signal, 250);
      return demoList([...posts].sort((a, b) => b.createdAt - a.createdAt));
    },
    async createPost({ body, symbols }) {
      await simulateRequest(undefined, 250);
      const post: Post = { id: localId('post'), author: currentAuthor(), body, symbols, createdAt: Date.now(), commentCount: 0, provenance: 'demo' };
      posts = [post, ...posts];
      return post;
    },
    async listExperts(options) {
      await simulateRequest(options?.signal, 250);
      return demoList(experts);
    },
    async getConversation(expertId, options) {
      await simulateRequest(options?.signal, 200);
      return buildDemoConversation(expertId, now);
    },
    async sendMessage(): Promise<ChatMessage> {
      // Honest boundary: there is no simulated expert on the other end.
      throw new ApiError('not_available', 'Expert chat needs the realtime chat service, which is not connected yet.');
    },
  };
}

function demoAuthService(): AuthService {
  const sessionFor = (email: string, name?: string): Session => ({
    user: {
      id: DEMO_USER_ID,
      email,
      name: name?.trim() || email.split('@')[0] || 'Demo user',
      role: 'trader',
    },
    isDemo: true,
  });
  return {
    async login({ email }) {
      await simulateRequest(undefined, 400);
      return sessionFor(email);
    },
    async register({ email, name }) {
      await simulateRequest(undefined, 500);
      return sessionFor(email, name);
    },
    async logout() {
      await simulateRequest(undefined, 100);
    },
  };
}

function demoAssistantService(): AssistantService {
  return {
    describe: () => DEMO_ASSISTANT,
    async reply(messages, context, options) {
      await simulateRequest(options?.signal, 350);
      const question = [...messages].reverse().find((m) => m.role === 'user')?.content ?? '';
      return composeReply(question, context, Date.now());
    },
  };
}

const backendOnly = (what: string) => () => Promise.reject(new ApiError('not_available', `${what} comes from the backend. This app is running on simulated demo data.`));

function demoAccountService(getSession: () => Session | null): AccountService {
  return {
    async getProfile() {
      const s = getSession();
      if (!s) throw new ApiError('unauthorized', 'Not signed in');
      return s.user;
    },
    async updateProfile({ name }) {
      const s = getSession();
      if (!s) throw new ApiError('unauthorized', 'Not signed in');
      await simulateRequest(undefined, 200);
      return { ...s.user, name: name.trim() };
    },
    changePassword: () => Promise.reject(new ApiError('not_available', 'Demo sessions have no password. Connect the backend to manage a real account.')),
  };
}

const demoInboxService = (): InboxService => ({
  list: backendOnly('The server notification inbox'),
  markRead: backendOnly('The server notification inbox'),
  markAllRead: backendOnly('The server notification inbox'),
  remove: backendOnly('The server notification inbox'),
  unreadCount: backendOnly('The server notification inbox'),
  subscribe: () => () => undefined,
});
const demoStrategySignals = (): StrategySignalService => ({ list: backendOnly('Strategy-engine signals') });
const demoRiskProfile = (): RiskProfileService => ({
  get: backendOnly('The server risk profile'),
  save: backendOnly('The server risk profile'),
  positionSize: backendOnly('Server position sizing'),
});

/**
 * Capabilities that exist only on the backend. In demo mode every method says so
 * (`not_available`); none is simulated, so nothing can be mistaken for a real result.
 */
const demoInstruments = (): InstrumentDirectoryService => ({ list: backendOnly('The instrument directory'), candles: backendOnly('Backend candles') });
const demoStrategies = (): StrategyService => {
  const no = backendOnly('The strategy engine');
  return {
    catalog: no,
    listActivations: no,
    activate: no,
    updateActivation: no,
    removeActivation: no,
    preview: no,
    signalPlans: no,
    listCustom: no,
    getCustom: no,
    createCustom: no,
    replaceCustom: no,
    updateCustom: no,
    removeCustom: no,
    cloneCustom: no,
    builderCatalog: no,
    validate: no,
    listPublic: no,
    clonePublic: no,
  };
};
const demoBacktests = (): BacktestService => {
  const no = backendOnly('Backtesting');
  return { create: no, list: no, get: no, remove: no, trades: no, exportTradesCsv: no, compare: no, subscribe: () => () => undefined };
};
const demoWorkspaceSync = (): WorkspaceSyncService => {
  const no = backendOnly('Workspace synchronisation');
  return { list: no, get: no, create: no, replaceState: no, update: no, remove: no, duplicate: no, reorder: no, share: no, unshare: no, shared: no, importShared: no, subscribe: () => () => undefined };
};
const demoNotificationSettings = (): NotificationSettingsService => {
  const no = backendOnly('Notification delivery settings');
  return { getPreferences: no, savePreferences: no, channels: no, sendTest: no, linkTelegram: no, unlinkTelegram: no, devices: no, removeDevice: no };
};
const demoSocial = (): SocialService => {
  const no = backendOnly('This community feature');
  return {
    likePost: no,
    unlikePost: no,
    updatePost: no,
    deletePost: no,
    updateComment: no,
    deleteComment: no,
    report: no,
    profile: no,
    follow: no,
    unfollow: no,
    following: no,
    followers: no,
    expert: no,
    expertSignals: no,
    checkout: no,
    subscriptions: no,
    cancelSubscription: no,
    resumeSubscription: no,
    conversations: no,
    markConversationRead: no,
    conversation: no,
    blockConversation: no,
    unblockConversation: no,
    editMessage: no,
    deleteMessage: no,
  };
};
const demoExpertStudio = (): ExpertStudioService => {
  const no = backendOnly('The expert studio');
  return { getProfile: no, saveProfile: no, listPlans: no, createPlan: no, updatePlan: no, deactivatePlan: no, earnings: no };
};
const demoApiKeys = (): ApiKeyService => {
  const no = backendOnly('API keys');
  return { list: no, scopes: no, create: no, update: no, revoke: no, usage: no };
};

const demoAISetups = (): AISetupService => {
  const no = backendOnly('Rule-based setups');
  // Demo mode streams nothing: there is no simulated stand-in for the AI engine.
  return { follows: no, follow: no, unfollow: no, recent: no, size: no, explanation: no, take: no, untake: no, trades: no, subscribe: () => () => undefined };
};
const demoAIInsights = (): AIInsightsService => {
  const no = backendOnly('AI insights');
  return { volatilityToday: no, recommendations: no, analyseChart: no, chartHistory: no, chartQuota: no, chatQuota: no, classifyHeadlines: no, triadBoard: no, explainTriad: no };
};

/** Every method rejects with `not_available`: an admin console has no meaning without a backend. */
const demoAdmin = (): AdminService => {
  const no = backendOnly('The admin console');
  return { systemStatus: no, readiness: no, realtimeStats: no, rateLimitStats: no, notificationStats: no, paymentStats: no, users: no, setRole: no, setActive: no, reports: no, resolveReport: no, conversations: no, subscriptions: no, refundInvoice: no, fastForward: no, apiKeys: no, revokeApiKey: no, broadcast: no, newsSources: no, updateNewsSource: no, publishArticle: no, setSentiment: no, refreshCalendar: no, importCalendar: no, instruments: no, createInstrument: no, updateInstrument: no, uploadCandles: no, ctraderStatus: no, ctraderConnect: no, ctraderCode: no, ctraderAccount: no, ctraderBackfill: no, aiSetups: no, aiSetup: no, aiOutbox: no, retryOutbox: no, aiModels: no, registerModel: no, activateModel: no };
};
const demoMarketContext = (): MarketContextService => {
  const no = backendOnly('This market data');
  return { article: no, sentiment: no, newsSources: no, indicatorCatalog: no, computeIndicators: no, riskSchema: no, dataHealth: no };
};
const demoCalendar = (): CalendarService => {
  const no = backendOnly('The economic calendar');
  return { events: no, history: no };
};

const demoCoach = (): CoachService => {
  const no = backendOnly('The coach simulator');
  return {
    scenarios: no,
    sessions: no,
    start: no,
    get: no,
    bars: no,
    advance: no,
    placeOrder: no,
    cancelOrder: no,
    updateLevels: no,
    closePosition: no,
    finish: no,
    abandon: no,
    regenerateReport: no,
  };
};

const demoApex = (): ApexService => {
  const no = backendOnly('GOLD APEX v5.06');
  return {
    subscribe: () => () => undefined,
    overview: no,
    openSetups: no,
    closedSetups: no,
    setup: no,
    radar: no,
    whatIf: no,
    getTraderProfile: no,
    saveTraderProfile: no,
    riskPreview: no,
    chatSuggestions: no,
    auditBacktest: no,
    strategyFromText: no,
    adminEvents: no,
    adminPillarHealth: no,
    adminEvaluateHealth: no,
    adminOverrideHealth: no,
    adminChallengers: no,
    adminPromoteChallenger: no,
    adminRollbackChallenger: no,
  };
};

export function createDemoServices(getSession: () => Session | null): Services {
  const market = new DemoMarket();
  return {
    source: 'demo',
    market: demoMarketService(market),
    opportunities: demoOpportunityService(market),
    predictions: demoPredictionService(),
    alerts: demoAlertService(),
    community: demoCommunityService(getSession),
    auth: demoAuthService(),
    account: demoAccountService(getSession),
    inbox: demoInboxService(),
    strategySignals: demoStrategySignals(),
    riskProfile: demoRiskProfile(),
    assistant: demoAssistantService(),
    instruments: demoInstruments(),
    strategies: demoStrategies(),
    backtests: demoBacktests(),
    workspacesSync: demoWorkspaceSync(),
    notificationSettings: demoNotificationSettings(),
    social: demoSocial(),
    expertStudio: demoExpertStudio(),
    apiKeys: demoApiKeys(),
    aiSetups: demoAISetups(),
    aiInsights: demoAIInsights(),
    calendar: demoCalendar(),
    coach: demoCoach(),
    marketContext: demoMarketContext(),
    admin: demoAdmin(),
    signalDetector: demoSignalDetector(),
    apex: demoApex(),
  };
}
