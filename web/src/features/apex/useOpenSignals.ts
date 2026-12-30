import { useEffect } from 'react';
import { useServices } from '@/app/contexts';
import type { ApexOpenPage, ApexOverview } from '@/domain/apex';
import { useResource, type Resource } from '@/hooks/useResource';

/** Pushes can be missed while a connection drops, so the list also re-reads now and then. */
const REFRESH_MS = 60_000;

/** The engine's open signals and its status, kept current while the page is open. */
export function useOpenSignals(): { open: Resource<ApexOpenPage>; overview: Resource<ApexOverview> } {
  const services = useServices();
  const overview = useResource('apex:overview', (signal) => services.apex.overview({ signal }));
  const open = useResource('apex:open', (signal) => services.apex.openSetups({ limit: 50 }, { signal }));
  const entitled = overview.data?.entitled === true;
  const { reload: reloadOpen } = open;
  const { reload: reloadOverview } = overview;

  useEffect(() => {
    if (!entitled) return;
    return services.apex.subscribe((event) => {
      if (event === 'setup') reloadOpen();
    });
  }, [services, entitled, reloadOpen]);

  useEffect(() => {
    const timer = setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      reloadOverview();
      reloadOpen();
    }, REFRESH_MS);
    return () => clearInterval(timer);
  }, [reloadOverview, reloadOpen]);

  return { open, overview };
}
