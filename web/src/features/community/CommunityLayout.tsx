import { Outlet } from 'react-router';
import { useServices } from '@/app/contexts';
import { DemoBadge } from '@/components/ui/Badge';
import { Page, PageHeader } from '@/components/ui/Panel';
import { RouteTabs } from '@/components/ui/Tabs';
import { tr } from '@/lib/i18n';
import { usePageTitle } from '@/hooks/usePageTitle';

/** SF11 news & comments, SF12 posts, SF13 expert conversations. */
export function CommunityLayout() {
  usePageTitle(tr('Community'));
  const { source } = useServices();
  // Backend mode: the section's tabs (news, calendar, posts, experts…) sit above the page.
  if (source === 'api')
    return (
      <Page width="reading">
        <h1 className="sr-only">{tr('Community')}</h1>
        <Outlet />
      </Page>
    );
  return (
    <Page width="reading">
      <PageHeader
        title={tr('Community')}
        meta={<DemoBadge label={tr('Sample content')} detail={tr('Demo: placeholder news, people and posts. Nothing here is real.')} />}
        description={tr('Market news with discussion, posts from other traders, and conversations with human trading experts.')}
      />
      <RouteTabs
        label={tr('Community sections')}
        tabs={[
          { to: '/community/news', label: tr('News') },
          { to: '/community/posts', label: tr('Posts') },
          // Expert detail pages keep the Experts tab active.
          { to: '/community/experts', label: tr('Experts'), end: false },
        ]}
      />
      <Outlet />
    </Page>
  );
}
