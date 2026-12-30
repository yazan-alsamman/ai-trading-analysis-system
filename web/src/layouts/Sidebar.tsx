import { PanelLeftClose, PanelLeftOpen } from 'lucide-react';
import { Link, useLocation } from 'react-router';
import { BrandMark } from '@/components/brand/BrandMark';
import { IconButton } from '@/components/ui/Button';
import { tr } from '@/lib/i18n';
import { cn } from '@/lib/cn';
import { DemoPlanChip } from '@/features/membership/PlanGate';
import { MarketSessions } from './MarketSessions';
import { useAuth, useServices } from '@/app/contexts';
import { hasExpertStudio } from '@/domain/user';
import { useUiLang } from '@/features/apex/useUiLang';
import { ADMIN_NAV, EXPERT_STUDIO_NAV, isNavActive, navGroupsFor, navLabel, SETTINGS_NAV, type NavItem } from './navigation';

function Shortcut({ keys }: { keys: string }) {
  return (
    <span aria-hidden className="ml-auto hidden gap-0.5 group-hover:flex group-focus-visible:flex">
      {keys.split(' ').map((k) => (
        <kbd key={k} className="num rounded-sm border border-line px-1 text-xs leading-4 text-fg-3 uppercase">
          {k}
        </kbd>
      ))}
    </span>
  );
}

function NavEntry({ item, collapsed, onNavigate }: { item: NavItem; collapsed: boolean; onNavigate: (() => void) | undefined }) {
  const Icon = item.icon;
  const isActive = isNavActive(item, useLocation().pathname);
  const { source } = useServices();
  const label = navLabel(item.label, useUiLang()[0], source);
  return (
    <li>
      <Link
        to={item.to}
        aria-current={isActive ? 'page' : undefined}
        onClick={onNavigate}
        title={collapsed ? `${label} (${item.shortcut.toUpperCase()})` : undefined}
        className={cn(
          'group relative flex h-8 items-center gap-2.5 rounded-md px-2.5 text-sm transition-colors duration-150',
          isActive ? 'bg-selected font-medium text-fg shadow-[inset_0_0_0_1px_var(--line-strong)]' : 'text-fg-2 hover:bg-hover hover:text-fg',
          collapsed && 'justify-center px-0',
        )}
      >
        {isActive && <span aria-hidden className="absolute top-2 bottom-2 -left-2 w-[3px] rounded-full bg-accent" />}
        <Icon aria-hidden className={cn('size-4 shrink-0', isActive && 'text-accent')} />
        <span className={cn(collapsed && 'sr-only')}>{label}</span>
        {!collapsed && <Shortcut keys={item.shortcut} />}
      </Link>
    </li>
  );
}

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapsed?: () => void;
  onNavigate?: () => void;
  className?: string;
}

export function Sidebar({ collapsed, onToggleCollapsed, onNavigate, className }: SidebarProps) {
  const { session } = useAuth();
  const { source } = useServices();
  const isAdmin = source === 'api' && session?.user.role === 'admin';
  const isExpert = source === 'api' && hasExpertStudio(session?.user.role);
  return (
    <div className={cn('flex h-full flex-col bg-surface', className)}>
      <div className={cn('flex h-[var(--topbar-h)] shrink-0 items-center border-b border-line', collapsed ? 'justify-center' : 'px-3.5')}>
        <BrandMark collapsed={collapsed} />
      </div>
      <nav aria-label={tr('Primary')} className="flex min-h-0 flex-1 flex-col overflow-y-auto px-2 py-3">
        {navGroupsFor(source).map((group) => (
          <div key={group.label} className="mb-4">
            {!group.label ? null : collapsed ? (
              <span aria-hidden className="mx-auto mb-1.5 block h-px w-5 bg-line" />
            ) : (
              <h2 className="eyebrow mb-1.5 px-2.5 tracking-[0.12em]">{group.label}</h2>
            )}
            <ul className="flex flex-col gap-0.5">
              {group.items.map((item) => (
                <NavEntry key={item.to} item={item} collapsed={collapsed} onNavigate={onNavigate} />
              ))}
            </ul>
          </div>
        ))}
        <div className="mt-auto flex flex-col gap-3 border-t border-line pt-3">
          <DemoPlanChip collapsed={collapsed} />
          <MarketSessions collapsed={collapsed} />
          <ul className="flex flex-col gap-0.5">
            {isExpert && <NavEntry item={EXPERT_STUDIO_NAV} collapsed={collapsed} onNavigate={onNavigate} />}
            <NavEntry item={SETTINGS_NAV} collapsed={collapsed} onNavigate={onNavigate} />
            {isAdmin && <NavEntry item={ADMIN_NAV} collapsed={collapsed} onNavigate={onNavigate} />}
          </ul>
          {onToggleCollapsed && (
            <div className={cn('flex', collapsed ? 'justify-center' : 'justify-end')}>
              <IconButton
                icon={collapsed ? PanelLeftOpen : PanelLeftClose}
                label={collapsed ? tr('Expand sidebar') : tr('Collapse sidebar')}
                size="sm"
                onClick={onToggleCollapsed}
                tooltipSide="right"
              />
            </div>
          )}
        </div>
      </nav>
    </div>
  );
}
