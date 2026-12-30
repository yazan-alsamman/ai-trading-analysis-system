import { useCallback, useEffect, useRef } from 'react';
import { useAuth, usePreferences, useServices } from '@/app/contexts';
import type { RiskProfile } from '@/domain/risk';
import { useResource } from '@/hooks/useResource';
import type { ServerRiskProfile } from '@/services/types';
import { readSynced, reconcile, withServerValues, writeSynced } from './serverProfile';

export interface ServerRiskProfileState {
  /** The server's values when they contradict the ones saved here, for the person to choose. */
  conflict: ServerRiskProfile | null;
  useServer: () => void;
  /** Saves here and on the server, where signals and the assistant read it. Rejects when the server refuses. */
  save: (profile: RiskProfile) => Promise<void>;
}

/** Keeps the one risk profile the same in this browser and on the server. */
export function useServerRiskProfile(): ServerRiskProfileState {
  const services = useServices();
  const { prefs, setRiskProfile } = usePreferences();
  const local = prefs.riskProfile;
  const signedIn = useAuth().session !== null && services.source === 'api';
  const res = useResource(`server-risk-profile:${signedIn}`, async (signal) => (signedIn ? services.riskProfile.get({ signal }) : null));
  const server = res.data ?? null;
  const { setData } = res;
  const outcome = server ? reconcile(local, server, readSynced()) : null;

  useEffect(() => {
    if (!server) return;
    if (outcome === 'same') writeSynced(server);
    if (outcome === 'adopt') {
      setRiskProfile(withServerValues(local, server));
      writeSynced(server);
    }
  }, [outcome, server, local, setRiskProfile]);

  const useServer = useCallback(() => {
    if (!server) return;
    setRiskProfile(withServerValues(local, server));
    writeSynced(server);
  }, [server, local, setRiskProfile]);

  const save = useCallback(
    async (profile: RiskProfile) => {
      if (signedIn && profile.capital !== null) {
        const saved = await services.riskProfile.save({
          capital: profile.capital,
          currency: profile.currency,
          riskPerTradePct: profile.maxRiskPerTradePct,
          dailyLossLimitPct: profile.dailyLossLimitPct,
        });
        writeSynced(saved);
        setData(() => saved);
      }
      setRiskProfile(profile);
    },
    [services, signedIn, setData, setRiskProfile],
  );

  return { conflict: outcome === 'ask' && server ? server : null, useServer, save };
}

/**
 * Mounted in the shell, so every page sees the account's values and not only Capital.
 * It acts once: later changes are made on the Capital page, which has fresher server values than this one.
 */
export function RiskProfileSync() {
  const services = useServices();
  const { prefs, setRiskProfile } = usePreferences();
  const { data: server } = useResource('server-risk-profile', (signal) => services.riskProfile.get({ signal }));
  const done = useRef(false);
  const local = prefs.riskProfile;

  useEffect(() => {
    if (!server || done.current) return;
    done.current = true;
    if (reconcile(local, server, readSynced()) !== 'adopt') return;
    setRiskProfile(withServerValues(local, server));
    writeSynced(server);
  }, [server, local, setRiskProfile]);

  return null;
}
