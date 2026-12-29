import {
  BadgeCheck,
  BellRing,
  Bot,
  CalendarDays,
  Crosshair,
  CandlestickChart,
  FlaskConical,
  GraduationCap,
  Workflow,
  Compass,
  Gauge,
  MessagesSquare,
  Newspaper,
  Radar,
  Scale,
  ScanSearch,
  Settings,
  ShieldCheck,
  Sparkles,
  type LucideIcon,
} from 'lucide-react';
import type { DataSource } from '@/services/config';

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  description: string;
  /** Two-key shortcut, e.g. "g w". */
  shortcut: string;
  /** Needs the backend (hidden in demo mode, where it could only say "not available"). */
  backendOnly?: boolean;
  /** Shown to admins only (the server enforces it; this only keeps the menu honest). */
  adminOnly?: boolean;
  /** Shown to experts only (the server refuses the expert studio to every other role, admins included). */
  expertOnly?: boolean;
}

export interface NavGroup {
  label: string;
  items: readonly NavItem[];
}

export const OVERVIEW_NAV: NavItem = {
  to: '/overview',
  label: 'Overview',
  icon: Compass,
  description: 'What the platform does, today’s research state and the next step',
  shortcut: 'g o',
};

const WORKSPACE: NavItem = { to: '/workspace', label: 'Workspace', icon: CandlestickChart, description: 'Chart, watchlist and AI research panel', shortcut: 'g w' };
const SIGNALS: NavItem = { to: '/signals', label: 'Signals', icon: Radar, description: 'Model outputs filtered by your profile and risk limits', shortcut: 'g s' };
const ASSISTANT: NavItem = { to: '/assistant', label: 'Assistant', icon: Bot, description: 'Ask about the analysis, its evidence and your risk', shortcut: 'g p' };
const RISK: NavItem = { to: '/risk', label: 'Capital & risk', icon: Scale, description: 'Position size, money at risk and your limits', shortcut: 'g r' };
const ALERTS: NavItem = { to: '/alerts', label: 'Alerts', icon: BellRing, description: 'Price alerts and opportunity notifications', shortcut: 'g a' };
const INSIGHTS: NavItem = { to: '/insights', label: 'Insights', icon: Gauge, description: 'Model accuracy, calibration and history', shortcut: 'g i' };
const COMMUNITY: NavItem = { to: '/community', label: 'Community', icon: MessagesSquare, description: 'Market news, posts and experts', shortcut: 'g c' };
const STRATEGIES: NavItem = {
  to: '/strategies',
  label: 'Strategies',
  icon: Workflow,
  description: 'Rule-based strategies: activate, build your own, preview on a chart',
  shortcut: 'g t',
  backendOnly: true,
};
const AI_SETUPS: NavItem = {
  to: '/ai-setups',
  label: 'Rule-based setups',
  icon: Crosshair,
  description: 'Follow instruments, see the setups the AI engine’s rules armed (v1, no trained model), size and record them',
  shortcut: 'g e',
  backendOnly: true,
};
const GOLD_APEX: NavItem = {
  to: '/apex',
  label: 'GOLD APEX v5.06',
  icon: Sparkles,
  description: 'Live 17-pillar GOLD APEX signals, Fit Score, Multi-TP, TreeSHAP, Near-Miss Radar, What-If & AI Strategy Builder',
  shortcut: 'g z',
  backendOnly: true,
};
const AI_INSIGHTS: NavItem = {
  to: '/ai-insights',
  label: 'AI insights',
  icon: Sparkles,
  description: 'Today’s typical range, recommendations and chart-image analysis',
  shortcut: 'g x',
  backendOnly: true,
};
const NEWS_SENTIMENT: NavItem = {
  to: '/news-sentiment',
  label: 'News sentiment',
  icon: Newspaper,
  description: 'Type a headline and see whether the news model reads it as positive, negative or neutral for gold',
  shortcut: 'g h',
  backendOnly: true,
};
const SIGNAL_DETECTOR: NavItem = {
  to: '/signal-detector',
  label: 'Signal detector',
  icon: ScanSearch,
  description: 'Paste a channel signal and check its stop loss, reward to risk, entry and hype wording',
  shortcut: 'g v',
};
const CALENDAR: NavItem = { to: '/calendar', label: 'Economic calendar', icon: CalendarDays, description: 'Scheduled macro events by currency and impact', shortcut: 'g n', backendOnly: true };
const COACH: NavItem = {
  to: '/coach',
  label: 'Trading coach',
  icon: GraduationCap,
  description: 'Practise on historical gold crises bar by bar and get a score and an AI coaching report',
  shortcut: 'g l',
  backendOnly: true,
};
const BACKTESTS: NavItem = { to: '/backtests', label: 'Backtests', icon: FlaskConical, description: 'Replay a strategy on historical candles', shortcut: 'g b', backendOnly: true };

/** Primary navigation, grouped by the research workflow. */
export const NAV_GROUPS: readonly NavGroup[] = [
  { label: 'Research', items: [GOLD_APEX, WORKSPACE, SIGNALS, AI_SETUPS, AI_INSIGHTS, NEWS_SENTIMENT, SIGNAL_DETECTOR, STRATEGIES, ASSISTANT] },
  { label: 'Risk & monitoring', items: [RISK, ALERTS] },
  { label: 'Review', items: [BACKTESTS, COACH, INSIGHTS] },
  { label: 'Market intelligence', items: [CALENDAR, COMMUNITY] },
];

/** The groups shown for a data source (backend-only pages are hidden in demo mode). */
export function navGroupsFor(source: DataSource): NavGroup[] {
  return NAV_GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => source === 'api' || !i.backendOnly) })).filter((g) => g.items.length > 0);
}

export const SETTINGS_NAV: NavItem = {
  to: '/settings',
  label: 'Settings',
  icon: Settings,
  description: 'Theme, time zone, channels, workspaces',
  shortcut: 'g ,',
};

export const ADMIN_NAV: NavItem = {
  to: '/admin',
  label: 'Admin',
  icon: ShieldCheck,
  description: 'Users, moderation, content, market data, AI engine, payments and system status',
  shortcut: 'g m',
  backendOnly: true,
  adminOnly: true,
};

export const EXPERT_STUDIO_NAV: NavItem = {
  to: '/expert-studio',
  label: 'Expert studio',
  icon: BadgeCheck,
  description: 'Your expert profile, subscription plans and earnings',
  shortcut: 'g d',
  backendOnly: true,
  expertOnly: true,
};

export const ALL_NAV: readonly NavItem[] = [OVERVIEW_NAV, ...NAV_GROUPS.flatMap((g) => g.items), EXPERT_STUDIO_NAV, SETTINGS_NAV, ADMIN_NAV];

/** What a viewer may open: backend-only pages need api mode, admin pages the admin role, the expert studio the expert role. */
export function allNavFor(source: DataSource, role?: string | null): NavItem[] {
  return ALL_NAV.filter((n) => (source === 'api' || !n.backendOnly) && (!n.adminOnly || role === 'admin') && (!n.expertOnly || role === 'expert'));
}

const SUB_PAGES: Record<string, string> = {
  '/community/news': 'News',
  '/community/posts': 'Posts',
  '/community/experts': 'Experts',
  '/community/people': 'People',
  '/admin/users': 'Users',
  '/admin/moderation': 'Moderation',
  '/admin/content': 'Content',
  '/admin/market-data': 'Market data',
  '/admin/ai': 'AI engine',
  '/admin/payments': 'Payments',
  '/admin/access': 'API access',
};

/** Breadcrumb for the top bar: group › page (› sub-page). */
export function breadcrumbFor(pathname: string): string[] {
  if (/^\/workspaces\/shared\/[^/]+$/.test(pathname)) return ['Shared workspace'];
  const item = ALL_NAV.find((n) => pathname === n.to || pathname.startsWith(`${n.to}/`));
  if (!item) return ['Not found'];
  const group = NAV_GROUPS.find((g) => g.items.includes(item))?.label;
  const crumbs = [...(group ? [group] : []), item.label];
  const sub = SUB_PAGES[pathname] ?? (/^\/backtests\/[^/]+$/.test(pathname) ? 'Result' : /^\/community\/(experts|people)\/[^/]+$/.test(pathname) ? 'Profile' : /^\/community\/news\/[^/]+$/.test(pathname) ? 'Article' : undefined);
  return sub ? [...crumbs, sub] : crumbs;
}

/** Shortcut-key → path, for the global hotkey handler. */
export const NAV_SHORTCUTS: Record<string, string> = Object.fromEntries(ALL_NAV.map((n) => [n.shortcut, n.to]));

export function navShortcutsFor(source: DataSource, role?: string | null): Record<string, string> {
  return Object.fromEntries(allNavFor(source, role).map((n) => [n.shortcut, n.to]));
}

/* ------------------------------------------------------------ modules */

/**
 * The seven product modules, presented as one research workflow. The same
 * names are used in the Overview, page eyebrows and the command palette.
 * `status` is honest about what each module runs on today.
 */
export type ModuleState = 'working' | 'simulated' | 'rules' | 'pending';

export interface ProductModule {
  n: string;
  name: string;
  question: string;
  summary: string;
  to: string;
  icon: LucideIcon;
  status: (source: DataSource) => { state: ModuleState; label: string };
}

export const MODULES: readonly ProductModule[] = [
  {
    n: '01',
    name: 'Market intelligence',
    question: 'What is the market doing?',
    summary: 'Sessions, prices across the watchlist and market news with impact tags.',
    to: '/community/news',
    icon: MessagesSquare,
    status: (s) => (s === 'demo' ? { state: 'simulated', label: 'Sample content' } : { state: 'working', label: 'Backend news' }),
  },
  {
    n: '02',
    name: 'Chart analysis',
    question: 'How is price behaving?',
    summary: 'Candles on 15m, 1h and 4h with indicators, a NOW boundary and the model’s levels drawn apart from observed prices.',
    to: '/workspace',
    icon: CandlestickChart,
    status: (s) => (s === 'demo' ? { state: 'simulated', label: 'Simulated prices' } : { state: 'working', label: 'Backend feed' }),
  },
  {
    n: '03',
    name: 'AI research',
    question: 'What does the model see — and why?',
    summary: 'Direction, probability, zones, contributing factors, invalidation conditions and missing data.',
    to: '/workspace',
    icon: Radar,
    status: (s) => (s === 'demo' ? { state: 'simulated', label: 'Demo heuristic' } : { state: 'pending', label: 'Model endpoint pending' }),
  },
  {
    n: '04',
    name: 'Risk management',
    question: 'What does it mean for my capital?',
    summary: 'Position size from your capital and stop, money at risk, and every limit checked before you decide.',
    to: '/risk',
    icon: Scale,
    status: () => ({ state: 'working', label: 'Fully working' }),
  },
  {
    n: '05',
    name: 'Personalised signals',
    question: 'Which setups fit me?',
    summary: 'Model outputs filtered by your saved profile, with each preference and risk check shown.',
    to: '/signals?view=for-you',
    icon: Radar,
    status: (s) => (s === 'demo' ? { state: 'simulated', label: 'Works on simulated outputs' } : { state: 'rules', label: 'Strategy-engine signals; model pending' }),
  },
  {
    n: '06',
    name: 'Performance insights',
    question: 'How reliable has the model been?',
    summary: 'Hit rate, Brier score and calibration over resolved predictions, with every metric defined.',
    to: '/insights',
    icon: Gauge,
    status: (s) => (s === 'demo' ? { state: 'simulated', label: 'Simulated history' } : { state: 'pending', label: 'History endpoint pending' }),
  },
  {
    n: '07',
    name: 'AI assistant',
    question: 'Can I question the evidence?',
    summary: 'Ask about the analysis, its invalidation and your risk — answered only from the data you can see.',
    to: '/assistant',
    icon: Bot,
    status: (s) => (s === 'demo' ? { state: 'rules', label: 'Rule-based demo' } : { state: 'rules', label: 'Rule-based; no AI provider yet' }),
  },
];
