import { useState } from 'react';
import { useServices, useToast } from '@/app/contexts';
import { Button } from '@/components/ui/Button';
import { Panel } from '@/components/ui/Panel';
import { tr } from '@/lib/i18n';
import { useResource } from '@/hooks/useResource';
import { userMessage } from '@/services/errors';

/**
 * Alerts a user once asked for from the older rule-based engine. Its page is gone,
 * so this is where they can be stopped. Nothing is shown to anyone without them.
 */
export function OldEngineAlerts() {
  const services = useServices();
  const { notify } = useToast();
  const follows = useResource('ai:follows', (signal) => services.aiSetups.follows({ signal }));
  const [busy, setBusy] = useState(false);
  const list = follows.data ?? [];
  if (list.length === 0) return null;

  const stop = async () => {
    setBusy(true);
    try {
      for (const f of list) await services.aiSetups.unfollow(f.instrumentId, f.profile);
      notify(tr('Old engine alerts stopped.'), 'success');
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setBusy(false);
      follows.reload();
    }
  };

  return (
    <Panel
      title={tr('Alerts from the older engine')}
      actions={
        <Button size="sm" loading={busy} onClick={stop}>{tr('Stop them')}</Button>
      }
    >
      <p className="text-sm text-fg-2">{tr('You still get alerts from the older rule-based engine. They are separate from the signals on the Signals page.')}</p>
    </Panel>
  );
}
