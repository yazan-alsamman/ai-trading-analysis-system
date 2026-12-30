import {
  BadgeCheck,
  BellRing,
  Bot,
  CalendarDays,
  CandlestickChart,
  FlaskConical,
  GraduationCap,
  Workflow,
  Compass,
  Sun,
  Gauge,
  ImageUp,
  MessagesSquare,
  Newspaper,
  Radar,
  Scale,
  ScanSearch,
  Settings,
  ShieldCheck,
  Users,
  type LucideIcon,
} from 'lucide-react';
import type { UiLang } from '@/features/apex/apexText';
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
  /** Pages of this section, shown as tabs above the page. The section's own page is the first one. */
  pages?: readonly NavItem[];
  /** Belongs to the section but opened from one of its pages, not from a tab. */
  linked?: boolean;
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
const SIGNALS: NavItem = { to: '/signals', label: 'Signals', icon: Radar, description: 'Open signals, results and what may come next', shortcut: 'g s' };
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
const CHART_IMAGE: NavItem = {
  to: '/chart-image',
  label: 'Chart image',
  icon: ImageUp,
  description: 'Upload a chart screenshot and get its trend, patterns and levels read',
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

/** The demo's navigation, grouped by the research workflow. */
export const NAV_GROUPS: readonly NavGroup[] = [
  { label: 'Research', items: [SIGNALS, WORKSPACE, SIGNAL_DETECTOR, ASSISTANT] },
  { label: 'Risk & monitoring', items: [RISK, ALERTS] },
  { label: 'Review', items: [INSIGHTS] },
  { label: 'Market intelligence', items: [COMMUNITY] },
];

/** Backend mode: eight sections; related pages are tabs inside their section. */
export const LIVE_NAV: readonly NavItem[] = [
  { ...OVERVIEW_NAV, label: 'Today', icon: Sun, description: 'Price, open signals, the next event and the assistant' },
  SIGNALS,
  { ...WORKSPACE, label: 'Chart', description: 'Live chart with indicators, the watchlist and the open signals' },
  { ...ASSISTANT, pages: [{ ...ASSISTANT, label: 'Chat' }, { ...SIGNAL_DETECTOR, label: 'Check a signal' }, CHART_IMAGE] },
  { ...STRATEGIES, pages: [{ ...STRATEGIES, label: 'Strategies' }, BACKTESTS] },
  { ...RISK, label: 'Capital' },
  {
    ...COMMUNITY,
    label: 'News',
    icon: Newspaper,
    pages: [
      { ...COMMUNITY, to: '/community/news', label: 'News', icon: Newspaper, description: 'Market news with discussion' },
      CALENDAR,
      { ...COMMUNITY, to: '/community/posts', label: 'Posts', description: 'Posts from other traders', shortcut: 'g f' },
      { ...COMMUNITY, to: '/community/experts', label: 'Experts', icon: BadgeCheck, description: 'Experts, their plans and conversations', shortcut: 'g u' },
      { ...COMMUNITY, to: '/community/people', label: 'People', linked: true, icon: Users, description: 'Follow other traders', shortcut: 'g q' },
      { ...NEWS_SENTIMENT, label: 'Headline check', linked: true },
    ],
  },
  { ...COACH, label: 'Coach' },
];

const NAV_AR: Record<string, string> = {
  Today: 'اليوم',
  Signals: 'الإشارات',
  Chart: 'الشارت',
  Assistant: 'المساعد',
  Chat: 'المحادثة',
  'Check a signal': 'افحص إشارة',
  'Chart image': 'صورة شارت',
  Strategies: 'الاستراتيجيات',
  Backtests: 'الاختبار على الماضي',
  Capital: 'رأس المال',
  News: 'الأخبار',
  'Economic calendar': 'التقويم الاقتصادي',
  Posts: 'المنشورات',
  Experts: 'الخبراء',
  People: 'الأشخاص',
  'Headline check': 'افحص عنواناً',
  Coach: 'المدرب',
  Alerts: 'التنبيهات',
  Settings: 'الإعدادات',
  Admin: 'الإدارة',
  'Expert studio': 'استوديو الخبير',
  Result: 'النتيجة',
  Profile: 'الملف',
  Article: 'المقال',
};

/** A menu, tab or breadcrumb name in the site's language. The demo is English only. */
export const navLabel = (label: string, lang: UiLang, source: DataSource): string => (source === 'api' && lang === 'ar' ? (NAV_AR[label] ?? label) : label);

const isAt = (to: string, pathname: string) => pathname === to || pathname.startsWith(`${to}/`);

/** Whether a menu entry covers the current page, its own or one of its tabs. */
export function isNavActive(item: NavItem, pathname: string): boolean {
  return isAt(item.to, pathname) || (item.pages?.some((p) => isAt(p.to, pathname)) ?? false);
}

/** The tabs to show above the current page: those of its section, in backend mode only. */
export function sectionPagesFor(source: DataSource, pathname: string): NavItem | null {
  if (source !== 'api') return null;
  return LIVE_NAV.find((n) => n.pages && isNavActive(n, pathname)) ?? null;
}

/** The menu for a data source. A group without a label has no heading. */
export function navGroupsFor(source: DataSource): NavGroup[] {
  return source === 'api' ? [{ label: '', items: LIVE_NAV }] : [{ label: '', items: [OVERVIEW_NAV] }, ...NAV_GROUPS];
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

const ACCOUNT_NAV: readonly NavItem[] = [EXPERT_STUDIO_NAV, SETTINGS_NAV, ADMIN_NAV];
export const ALL_NAV: readonly NavItem[] = [OVERVIEW_NAV, ...NAV_GROUPS.flatMap((g) => g.items), ...ACCOUNT_NAV];
/** Every page a search or shortcut can open in backend mode. Alerts has no menu entry: the bell opens it. */
const ALL_LIVE_NAV: readonly NavItem[] = [...LIVE_NAV.flatMap((n) => n.pages ?? [n]), ALERTS, ...ACCOUNT_NAV];

/** What a viewer may open: backend-only pages need api mode, admin pages the admin role, the expert studio the expert role. */
export function allNavFor(source: DataSource, role?: string | null): NavItem[] {
  return (source === 'api' ? ALL_LIVE_NAV : ALL_NAV).filter((n) => (source === 'api' || !n.backendOnly) && (!n.adminOnly || role === 'admin') && (!n.expertOnly || role === 'expert'));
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

/** Breadcrumb for the top bar: group or section › page (› sub-page). */
export function breadcrumbFor(pathname: string, source: DataSource = 'api'): string[] {
  if (/^\/workspaces\/shared\/[^/]+$/.test(pathname)) return ['Shared workspace'];
  const crumbs: string[] = [];
  if (source === 'api') {
    const section = LIVE_NAV.find((n) => isNavActive(n, pathname));
    const page = section?.pages?.find((p) => isAt(p.to, pathname));
    const other = [ALERTS, ...ACCOUNT_NAV].find((n) => isAt(n.to, pathname));
    crumbs.push(...[section?.label, page?.label, other?.label].filter((l) => l !== undefined));
  } else {
    const item = ALL_NAV.find((n) => isAt(n.to, pathname));
    const group = item && NAV_GROUPS.find((g) => g.items.includes(item))?.label;
    crumbs.push(...[group, item?.label].filter((l) => l !== undefined));
  }
  if (crumbs.length === 0) return ['Not found'];
  const sub = SUB_PAGES[pathname] ?? (/^\/backtests\/[^/]+$/.test(pathname) ? 'Result' : /^\/community\/(experts|people)\/[^/]+$/.test(pathname) ? 'Profile' : /^\/community\/news\/[^/]+$/.test(pathname) ? 'Article' : undefined);
  return [...new Set(sub ? [...crumbs, sub] : crumbs)];
}

/** Shortcut-key → path, for the global hotkey handler. */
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
    status: (s) => (s === 'demo' ? { state: 'simulated', label: 'Works on simulated outputs' } : { state: 'working', label: 'Live signal engine' }),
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
    status: (s) => (s === 'demo' ? { state: 'rules', label: 'Rule-based demo' } : { state: 'working', label: 'AI model on the server' }),
  },
];
