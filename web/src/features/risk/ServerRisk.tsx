import { CloudCheck, Server } from 'lucide-react';
import { useState } from 'react';
import { useServices, useToast } from '@/app/contexts';
import { Button } from '@/components/ui/Button';
import { SourceTag } from '@/components/ui/SourceTag';
import type { Instrument } from '@/domain/instruments';
import type { Timeframe } from '@/domain/market';
import type { RiskProfile, TradeRisk } from '@/domain/risk';
import { tr, trx } from '@/lib/i18n';
import { formatMoney, formatNumber, formatPct } from '@/lib/format';
import { userMessage } from '@/services/errors';
import type { ServerPositionPlan, ServerRiskProfile } from '@/services/types';
import { accountCurrency } from './serverProfile';

/** Two different balances were entered, here and on the account (another device or the app). The person picks one. */
export function ProfileConflict({ local, server, onUseServer, onKeepLocal }: { local: RiskProfile; server: ServerRiskProfile; onUseServer: () => void; onKeepLocal: () => Promise<void> }) {
  const { notify } = useToast();
  const [busy, setBusy] = useState(false);
  const currency = accountCurrency(server.currency);
  const keep = async () => {
    setBusy(true);
    try {
      await onKeepLocal();
      notify(tr('Saved to your account.'), 'success');
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setBusy(false);
    }
  };
  const summary = (capital: string, riskPct: number | null, daily: number | null) =>
    `${capital}${riskPct !== null ? `, ${formatPct(riskPct)} per trade` : ''}${daily !== null ? `, ${formatPct(daily)} daily limit` : ''}`;

  return (
    <div role="status" className="flex flex-wrap items-center gap-3 rounded-xl border border-info/40 bg-info-soft px-4 py-3 text-sm">
      <Server aria-hidden className="size-4 shrink-0 text-info" />
      <p className="min-w-0 flex-1 text-fg-2">{trx('Signals are sized with {0}. This page has {1}. Which one is right?', [<span className="num text-fg">{summary(currency ? formatMoney(server.capital, currency) : `${formatNumber(server.capital, 2)} ${server.currency}`, server.riskPerTradePct, server.dailyLossLimitPct)}</span>, <span className="num text-fg">{summary(formatMoney(local.capital ?? 0, local.currency), local.maxRiskPerTradePct, local.dailyLossLimitPct)}</span>])}</p>
      <div className="flex flex-wrap gap-2">
        {currency && (
          <Button size="sm" onClick={onUseServer}>{tr('Use the signals’ values')}</Button>
        )}
        {local.capital !== null && (
          <Button size="sm" onClick={keep} loading={busy}>{tr('Use this page’s values')}</Button>
        )}
      </div>
    </div>
  );
}

/**
 * Backend mode: asks the server to size the same trade (POST /risk/position-size)
 * and shows both results. The browser calculation stays the primary display;
 * the server applies its own rules (fees, maximum position size), so small
 * differences are expected and explained, not hidden.
 */
export function ServerCrossCheck({ instrument, timeframe, risk, entry, stop, profile, riskPct }: { instrument: Instrument; timeframe: Timeframe; risk: TradeRisk; entry: number; stop: number; profile: RiskProfile; riskPct: number }) {
  const services = useServices();
  const [plan, setPlan] = useState<ServerPositionPlan | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // The server sizes in the instrument's quote currency: compare only when no conversion is involved.
  const comparable = profile.capital !== null && instrument.quote === profile.currency;

  const run = async () => {
    if (!comparable || profile.capital === null) return;
    setBusy(true);
    setError(null);
    try {
      setPlan(
        await services.riskProfile.positionSize({
          symbol: instrument.symbol,
          timeframe,
          side: risk.direction === 'long' ? 'buy' : 'sell',
          entry,
          stop,
          capital: profile.capital,
          riskPct,
        }),
      );
    } catch (e) {
      setPlan(null);
      setError(userMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-labelledby="server-check-title" className="rounded-xl border border-line bg-inset p-4">
      <div className="flex flex-wrap items-center gap-2">
        <CloudCheck aria-hidden className="size-4 text-fg-2" />
        <h3 id="server-check-title" className="text-sm font-semibold text-fg">{tr('Server cross-check')}</h3>
        <SourceTag kind="live" className="ms-auto" />
      </div>
      {!comparable ? (
        <p className="mt-2 text-xs text-fg-3">{tr('Available when capital is set and the account currency equals the instrument’s quote currency ({0}); the server sizes in that currency.', [instrument.quote])}</p>
      ) : (
        <>
          <p className="mt-1 text-xs text-fg-3">{tr('Ask the server to size this trade with your server-side rules. It applies its own fees and position cap.')}</p>
          <Button size="sm" className="mt-3" onClick={run} loading={busy}>{tr('Cross-check with the server')}</Button>
        </>
      )}
      {error && (
        <p role="alert" className="mt-3 text-xs text-danger">
          {error}
        </p>
      )}
      {plan && (
        <dl aria-live="polite" className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-4">
          <div>
            <dt className="text-xs text-fg-3">{tr('Server quantity')}</dt>
            <dd className="num text-fg">{plan.quantity !== null ? formatNumber(plan.quantity, 4) : '—'}</dd>
          </div>
          <div>
            <dt className="text-xs text-fg-3">{tr('This browser')}</dt>
            <dd className="num text-fg">{formatNumber(risk.units, 4)}</dd>
          </div>
          <div>
            <dt className="text-xs text-fg-3">{tr('Server risk amount')}</dt>
            <dd className="num text-fg">{plan.riskAmount !== null ? formatMoney(plan.riskAmount, profile.currency) : '—'}</dd>
          </div>
          <div>
            <dt className="text-xs text-fg-3">{tr('Browser loss at stop')}</dt>
            <dd className="num text-fg">{formatMoney(risk.monetaryRisk, profile.currency)}</dd>
          </div>
          {plan.invalidReason && <p className="col-span-full text-xs text-warning">{tr('Server: {0}', [plan.invalidReason])}</p>}
        </dl>
      )}
    </section>
  );
}
