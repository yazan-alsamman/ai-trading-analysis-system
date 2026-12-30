import { ChevronRight, Keyboard, LogIn, LogOut, Menu, Moon, Search, Sun, UserRound } from 'lucide-react';
import { useId } from 'react';
import { Link, useLocation, useNavigate } from 'react-router';
import { useAuth, usePreferences, useServices, useToast } from '@/app/contexts';
import { BrandGlyph } from '@/components/brand/BrandMark';
import { Badge } from '@/components/ui/Badge';
import { IconButton } from '@/components/ui/Button';
import { Popover } from '@/components/ui/Popover';
import { sessionSummary } from '@/domain/sessions';
import { ROLE_LABELS } from '@/domain/user';
import { tr } from '@/lib/i18n';
import { useNow, useOnlineStatus } from '@/hooks/useEnvironment';
import { cn } from '@/lib/cn';
import { formatClock } from '@/lib/format';
import { LanguageSwitch } from '@/features/apex/apexUi';
import { useUiLang } from '@/features/apex/useUiLang';
import { breadcrumbFor, navLabel } from './navigation';
import { NotificationCenter } from './NotificationCenter';

function Breadcrumb() {
  const { pathname } = useLocation();
  const { source } = useServices();
  const [lang] = useUiLang();
  const crumbs = breadcrumbFor(pathname, source).map((c) => navLabel(c, lang, source));
  return (
    <nav aria-label={tr('Breadcrumb')} className="hidden min-w-0 md:block">
      <ol className="flex items-center gap-1 text-sm">
        {crumbs.map((c, i) => {
          const last = i === crumbs.length - 1;
          return (
            <li key={c} className="flex min-w-0 items-center gap-1">
              {i > 0 && <ChevronRight aria-hidden className="size-3.5 shrink-0 text-fg-3" />}
              <span aria-current={last ? 'page' : undefined} className={cn('truncate', last ? 'font-medium text-fg' : 'text-fg-3')}>
                {c}
              </span>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

/** Global market status: session, UTC clock and data mode. Visible on every page. */
function MarketStatus() {
  const now = useNow(1000);
  const online = useOnlineStatus();
  const { source } = useServices();
  const summary = sessionSummary(now);
  const closed = summary.startsWith('Market closed');
  return (
    <div className="hidden items-center gap-3 rounded-md border border-line bg-inset px-2.5 py-1 text-xs whitespace-nowrap 2xl:flex" aria-label={tr('Market status')}>
      <span className="flex items-center gap-1.5">
        <span aria-hidden className={cn('size-1.5 rounded-full', !online ? 'bg-danger' : closed ? 'bg-fg-3' : 'bg-accent')} />
        <span className="text-fg-2">{!online ? tr('Offline') : tr(summary)}</span>
      </span>
      <span aria-hidden className="h-3 w-px bg-line-strong" />
      <span className="num text-fg" title={tr('Coordinated Universal Time — the reference for all market data')}>
        {formatClock(now, 'UTC')} <span className="text-fg-3">{tr('UTC')}</span>
      </span>
      {source === 'demo' && (
        <>
          <span aria-hidden className="h-3 w-px bg-line-strong" />
          <span className="font-medium text-demo" title={tr('All market data, AI output and statistics are simulated in the browser.')}>{tr('Demo data')}</span>
        </>
      )}
    </div>
  );
}

/** Below 1440px the full market status is hidden; the demo indicator must stay visible. */
function DemoPill() {
  const { source } = useServices();
  if (source !== 'demo') return null;
  return (
    <span
      title={tr('All market data, AI output and statistics are simulated in the browser.')}
      className="hidden h-7 items-center rounded-md border border-dashed border-demo/50 bg-demo-soft px-2 text-xs font-medium whitespace-nowrap text-demo sm:inline-flex 2xl:hidden"
    >{tr('Demo data')}</span>
  );
}

function WorkspaceSwitcher() {
  const { prefs, setActiveWorkspace } = usePreferences();
  const id = useId();
  return (
    <div className="flex min-w-0 items-center">
      <label htmlFor={id} className="sr-only">{tr('Active workspace')}</label>
      <select
        id={id}
        value={prefs.activeWorkspaceId}
        onChange={(e) => setActiveWorkspace(e.target.value)}
        className="h-8 max-w-36 min-w-0 cursor-pointer truncate rounded-md border border-line bg-inset px-2 text-sm text-fg hover:border-line-strong sm:max-w-44"
      >
        {prefs.workspaces.map((w) => (
          <option key={w.id} value={w.id}>
            {tr(w.name)}
          </option>
        ))}
      </select>
    </div>
  );
}

function UserMenu({ onShowShortcuts }: { onShowShortcuts: () => void }) {
  const { session, logout } = useAuth();
  const { notify } = useToast();
  const navigate = useNavigate();

  if (!session) {
    return (
      <Link to="/login" className="inline-flex h-8 items-center gap-1.5 rounded-md px-2.5 text-sm font-medium whitespace-nowrap text-fg-2 hover:bg-hover hover:text-fg">
        <LogIn aria-hidden className="size-4" />
        <span className="sr-only xl:not-sr-only">{tr('Sign in')}</span>
      </Link>
    );
  }

  const initials = session.user.name
    .split(/\s+/)
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  return (
    <Popover
      label={tr('Account')}
      align="end"
      trigger={(t) => (
        <button
          type="button"
          {...t}
          aria-label={tr('Account menu for {0}', [session.user.name])}
          className="inline-flex size-8 items-center justify-center rounded-full bg-selected text-xs font-semibold text-fg ring-1 ring-line-strong hover:ring-accent"
        >
          {initials || <UserRound aria-hidden className="size-4" />}
        </button>
      )}
    >
      {(close) => (
        <div className="w-64">
          <div className="border-b border-line px-2.5 pt-1.5 pb-2.5">
            <p className="truncate text-sm font-medium text-fg">{session.user.name}</p>
            <p className="truncate text-xs text-fg-3">{session.user.email}</p>
            <div className="mt-2 flex gap-1.5">
              <Badge>{tr(ROLE_LABELS[session.user.role])}</Badge>
              {session.isDemo && <Badge tone="demo">{tr('Demo session')}</Badge>}
            </div>
          </div>
          <div className="mt-1 flex flex-col">
            <button
              type="button"
              onClick={() => {
                close();
                onShowShortcuts();
              }}
              className="flex h-9 items-center gap-2 rounded-md px-2.5 text-sm text-fg-2 hover:bg-hover hover:text-fg"
            >
              <Keyboard aria-hidden className="size-4" />{' '}{tr('Keyboard shortcuts')}</button>
            <button
              type="button"
              onClick={async () => {
                close();
                await logout();
                notify(tr('Signed out.'), 'info');
                navigate('/login');
              }}
              className="flex h-9 items-center gap-2 rounded-md px-2.5 text-sm text-fg-2 hover:bg-hover hover:text-fg"
            >
              <LogOut aria-hidden className="size-4" />{' '}{tr('Sign out')}</button>
          </div>
        </div>
      )}
    </Popover>
  );
}

export function TopBar({ onOpenMenu, onOpenSearch, onShowShortcuts }: { onOpenMenu: () => void; onOpenSearch: () => void; onShowShortcuts: () => void }) {
  const { resolvedTheme, setTheme } = usePreferences();
  const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform);

  const { source } = useServices();
  const [lang, setLang] = useUiLang();
  return (
    <header className="flex h-[var(--topbar-h)] shrink-0 items-center gap-2 border-b border-line bg-surface px-3 sm:gap-3 sm:px-4">
      {/* Wrappers own responsive display so it never fights a component's own display class. */}
      <div className="lg:hidden">
        <IconButton icon={Menu} label={tr('Open navigation')} onClick={onOpenMenu} tooltipSide="right" />
      </div>
      <div className="hidden sm:block lg:hidden">
        <BrandGlyph className="size-7" />
      </div>
      <Breadcrumb />
      <span aria-hidden className="hidden h-5 w-px bg-line md:block" />
      <WorkspaceSwitcher />

      <div className="ms-auto flex items-center gap-1 sm:gap-1.5">
        <div className="hidden md:block">
          <button
            type="button"
            onClick={onOpenSearch}
            aria-keyshortcuts="Control+K Meta+K"
            className="inline-flex h-8 w-52 items-center gap-2 rounded-md border border-line bg-inset px-2.5 text-sm text-fg-3 hover:border-line-strong hover:text-fg-2"
          >
            <Search aria-hidden className="size-4" />
            <span className="flex-1 text-start">{tr('Search…')}</span>
            <kbd className="num rounded-sm border border-line px-1 text-xs">{isMac ? '⌘K' : tr('Ctrl K')}</kbd>
          </button>
        </div>
        <div className="md:hidden">
          <IconButton icon={Search} label={tr('Search instruments and pages')} onClick={onOpenSearch} />
        </div>
        <MarketStatus />
        <DemoPill />
        {source === 'api' && <LanguageSwitch lang={lang} onChange={setLang} />}
        <NotificationCenter />
        <IconButton
          icon={resolvedTheme === 'dark' ? Sun : Moon}
          label={resolvedTheme === 'dark' ? tr('Switch to light theme') : tr('Switch to dark theme')}
          onClick={() => setTheme(resolvedTheme === 'dark' ? 'light' : 'dark')}
          tooltipSide="left"
        />
        <UserMenu onShowShortcuts={onShowShortcuts} />
      </div>
    </header>
  );
}
