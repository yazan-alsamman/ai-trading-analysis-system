import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { canPostToSubscribers, canPublishStrategy, hasExpertStudio, type UserRole } from '@/domain/user';
import { RoleBadge } from '@/features/community/socialUi';
import { visibilityOptions } from '@/features/community/socialFormat';
import { allNavFor, breadcrumbFor } from '@/layouts/navigation';

const ROLES: UserRole[] = ['trader', 'analyst', 'expert', 'admin'];

describe('role rules (mirror the backend)', () => {
  it('only analysts, experts and admins may publish a strategy (PUBLISH_ROLES)', () => {
    expect(ROLES.filter(canPublishStrategy)).toEqual(['analyst', 'expert', 'admin']);
    expect(canPublishStrategy(undefined)).toBe(false);
  });

  it('only experts may post to subscribers; admins are refused too (_check_visibility)', () => {
    expect(ROLES.filter(canPostToSubscribers)).toEqual(['expert']);
  });

  it('the expert studio belongs to experts only', () => {
    expect(ROLES.filter(hasExpertStudio)).toEqual(['expert']);
    expect(hasExpertStudio(null)).toBe(false);
  });
});

describe('post visibility options', () => {
  it('offers "Subscribers only" to experts and nobody else', () => {
    expect(visibilityOptions('expert')).toEqual(['public', 'followers', 'subscribers']);
    for (const role of ['trader', 'analyst', 'admin', undefined]) expect(visibilityOptions(role)).toEqual(['public', 'followers']);
  });

  it('keeps a value the post already has, so an edit never changes it silently', () => {
    expect(visibilityOptions('analyst', 'subscribers')).toEqual(['public', 'followers', 'subscribers']);
    expect(visibilityOptions('analyst', 'public')).toEqual(['public', 'followers']);
  });
});

describe('role-aware navigation', () => {
  const paths = (role: string | null, source: 'demo' | 'api' = 'api') => allNavFor(source, role).map((n) => n.to);

  it('shows the expert studio to experts only, in backend mode', () => {
    expect(paths('expert')).toContain('/expert-studio');
    for (const role of ['trader', 'analyst', 'admin', null]) expect(paths(role)).not.toContain('/expert-studio');
    expect(paths('expert', 'demo')).not.toContain('/expert-studio');
  });

  it('keeps the admin console for admins only', () => {
    expect(paths('admin')).toContain('/admin');
    expect(paths('expert')).not.toContain('/admin');
  });

  it('names the expert studio in the breadcrumb', () => {
    expect(breadcrumbFor('/expert-studio')).toEqual(['Expert studio']);
  });

  it('names the section, then the page, in backend mode; the group in the demo', () => {
    expect(breadcrumbFor('/backtests', 'api')).toEqual(['Strategies', 'Backtests']);
    expect(breadcrumbFor('/community/news/42', 'api')).toEqual(['News', 'Article']);
    expect(breadcrumbFor('/alerts', 'api')).toEqual(['Alerts']);
    expect(breadcrumbFor('/signals', 'demo')).toEqual(['Research', 'Signals']);
    expect(breadcrumbFor('/nowhere', 'api')).toEqual(['Not found']);
  });

  it('gives every page a distinct shortcut', () => {
    const shortcuts = allNavFor('api', 'expert').map((n) => n.shortcut);
    expect(new Set(shortcuts).size).toBe(shortcuts.length);
  });
});

describe('RoleBadge', () => {
  it('labels experts, analysts and admins distinctly, and leaves traders unbadged', () => {
    const { container } = render(
      <p>
        {ROLES.map((r) => (
          <RoleBadge key={r} role={r} />
        ))}
      </p>,
    );
    expect(screen.getByText('Expert')).toHaveAttribute('title', expect.stringMatching(/^Expert:/));
    expect(screen.getByText('Analyst')).toHaveAttribute('title', expect.stringMatching(/^Analyst:/));
    expect(screen.getByText('Admin')).toBeInTheDocument();
    expect(screen.queryByText('Trader')).toBeNull();
    expect(container.querySelectorAll('[title]')).toHaveLength(3);
  });
});
