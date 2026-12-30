import { Check, Pencil, Scissors, X } from 'lucide-react';
import { useState } from 'react';
import { Badge } from '@/components/ui/Badge';
import { Button, IconButton } from '@/components/ui/Button';
import { Checkbox, Field, Input } from '@/components/ui/Form';
import { Panel } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { COACH_TAGS, plannedRisk, type CoachOrderInput, type CoachOrderType, type CoachPosition, type CoachSession, type CoachSide, type CoachTag } from '@/domain/coach';
import { tr } from '@/lib/i18n';
import { cn } from '@/lib/cn';
import { halfLots } from './coachFormat';
import { formatDateTime, formatMoney, formatPct, formatPrice } from '@/lib/format';

const parse = (v: string): number | null => {
  const n = Number(v.replace(',', '.'));
  return v.trim() !== '' && Number.isFinite(n) ? n : null;
};

export function OrderTicket({ session, busy, onSubmit }: { session: CoachSession; busy: boolean; onSubmit: (input: CoachOrderInput) => void }) {
  const sc = session.scenario;
  const [side, setSide] = useState<CoachSide>('buy');
  const [type, setType] = useState<CoachOrderType>('market');
  const [lots, setLots] = useState(String(sc.minLot * 10));
  const [price, setPrice] = useState('');
  const [stop, setStop] = useState('');
  const [target, setTarget] = useState('');
  const [tags, setTags] = useState<CoachTag[]>([]);
  const [note, setNote] = useState('');
  const last = session.account.lastPrice ?? 0;
  const entry = type === 'market' ? last : (parse(price) ?? last);
  const lotsN = parse(lots) ?? 0;
  const risk = plannedRisk(entry, parse(stop), lotsN, sc);
  const riskPct = risk === null ? null : (risk / session.account.equity) * 100;
  const sl = parse(stop);
  const tp = parse(target);
  const rr = sl !== null && tp !== null && Math.abs(entry - sl) > 0 ? Math.abs(tp - entry) / Math.abs(entry - sl) : null;

  const submit = () => {
    onSubmit({
      side,
      type,
      lots: lotsN,
      price: parse(price),
      stopLoss: sl,
      takeProfit: tp,
      tags,
      note,
    });
    // the levels belonged to that price: start the next order clean
    setNote('');
    setStop('');
    setTarget('');
    setPrice('');
  };
  return (
    <Panel title={tr('New order')}>
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap gap-2">
          <SegmentedControl
            label={tr('Side')}
            value={side}
            onChange={setSide}
            options={[
              { value: 'buy', label: tr('Buy') },
              { value: 'sell', label: tr('Sell') },
            ]}
          />
          <SegmentedControl
            label={tr('Order type')}
            value={type}
            onChange={setType}
            options={[
              { value: 'market', label: tr('Market') },
              { value: 'limit', label: tr('Limit') },
              { value: 'stop', label: tr('Stop') },
            ]}
          />
        </div>
        <div className="grid grid-cols-2 gap-2">
          <Field label={tr('Lots ({0}–{1})', [sc.minLot, sc.maxLot])}>{({ id }) => <Input id={id} inputMode="decimal" value={lots} onChange={(e) => setLots(e.target.value)} />}</Field>
          {type !== 'market' ? (
            <Field label={tr('Order price')}>
              {({ id }) => <Input id={id} inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} placeholder={formatPrice(last, sc.precision)} />}
            </Field>
          ) : (
            <Field label={tr('Fills at')}>{({ id }) => <Input id={id} value={formatPrice(last, sc.precision)} readOnly />}</Field>
          )}
          <Field label={tr('Stop loss')} optional>
            {({ id }) => <Input id={id} inputMode="decimal" value={stop} onChange={(e) => setStop(e.target.value)} />}
          </Field>
          <Field label={tr('Take profit')} optional>
            {({ id }) => <Input id={id} inputMode="decimal" value={target} onChange={(e) => setTarget(e.target.value)} />}
          </Field>
        </div>
        <p className={cn('text-xs', riskPct === null ? 'text-warning' : riskPct > 2 ? 'text-down' : 'text-fg-3')}>
          {riskPct === null
            ? tr('No stop loss: the risk of this trade has no limit.')
            : tr('Risk at the stop: {0} ({1} of equity){2}', [formatMoney(risk, 'USD'), formatPct(riskPct), rr !== null ? tr(' · reward:risk {0}', [rr.toFixed(2)]) : ''])}
        </p>
        <fieldset className="flex flex-wrap gap-x-3 gap-y-1">
          <legend className="mb-1 text-xs text-fg-3">{tr('Why this trade? (kept in your decision log)')}</legend>
          {COACH_TAGS.map((t) => (
            <Checkbox
              key={t.value}
              label={t.label}
              checked={tags.includes(t.value)}
              onChange={(e) => setTags((prev) => (e.target.checked ? [...prev, t.value] : prev.filter((x) => x !== t.value)))}
            />
          ))}
        </fieldset>
        <Input value={note} maxLength={280} onChange={(e) => setNote(e.target.value)} placeholder={tr('Note (optional)')} aria-label={tr('Note')} />
        <Button
          variant="primary"
          onClick={submit}
          loading={busy}
          disabled={lotsN <= 0 || (type !== 'market' && parse(price) === null)}
          className={side === 'sell' ? 'bg-down' : ''}
        >
          {side === 'buy' ? tr('Buy') : tr('Sell')} {lotsN || ''} {type === 'market' ? tr('at market') : tr('{0} at {1}', [type, price || '—'])}
        </Button>
      </div>
    </Panel>
  );
}

function LevelsEditor({
  position,
  precision,
  busy,
  onSave,
  onCancel,
}: {
  position: CoachPosition;
  precision: number;
  busy: boolean;
  onSave: (l: { stopLoss: number | null; takeProfit: number | null }) => void;
  onCancel: () => void;
}) {
  const [sl, setSl] = useState(position.stopLoss?.toFixed(precision) ?? '');
  const [tp, setTp] = useState(position.takeProfit?.toFixed(precision) ?? '');
  return (
    <div className="mt-2 flex items-end gap-2">
      <Field label={tr('SL')}>{({ id }) => <Input id={id} inputMode="decimal" value={sl} onChange={(e) => setSl(e.target.value)} />}</Field>
      <Field label={tr('TP')}>{({ id }) => <Input id={id} inputMode="decimal" value={tp} onChange={(e) => setTp(e.target.value)} />}</Field>
      <IconButton icon={Check} label={tr('Save levels')} size="sm" disabled={busy} onClick={() => onSave({ stopLoss: parse(sl), takeProfit: parse(tp) })} />
      <IconButton icon={X} label={tr('Cancel')} size="sm" onClick={onCancel} />
    </div>
  );
}

function PartialClose({
  position,
  minLot,
  lotStep,
  busy,
  onClose,
  onCancel,
}: {
  position: CoachPosition;
  minLot: number;
  lotStep: number;
  busy: boolean;
  onClose: (lots: number) => void;
  onCancel: () => void;
}) {
  const [lots, setLots] = useState(String(halfLots(position.lots, lotStep, minLot) ?? minLot));
  const n = parse(lots);
  const ok = n !== null && n >= minLot - 1e-9 && position.lots - n >= minLot - 1e-9;
  return (
    <div className="mt-2 flex flex-col gap-1">
      <div className="flex items-end gap-2">
        <Field label={tr('Lots to close (of {0})', [position.lots])}>{({ id }) => <Input id={id} inputMode="decimal" value={lots} onChange={(e) => setLots(e.target.value)} />}</Field>
        <Button size="sm" disabled={busy || !ok} onClick={() => n !== null && onClose(n)}>{tr('Close part')}</Button>
        <IconButton icon={X} label={tr('Cancel')} size="sm" onClick={onCancel} />
      </div>
      <p className="text-xs text-fg-3">{tr('Securing part of a winner at 1R or more, or moving the stop to your entry, is scored under trade management.')}</p>
    </div>
  );
}

export function PositionsPanel({
  session,
  busy,
  onClose,
  onLevels,
  onCancel,
}: {
  session: CoachSession;
  busy: boolean;
  onClose: (positionId: number, lots?: number) => void;
  onLevels: (positionId: number, levels: { stopLoss: number | null; takeProfit: number | null }) => void;
  onCancel: (orderId: number) => void;
}) {
  const [editing, setEditing] = useState<number | null>(null);
  const [parting, setParting] = useState<number | null>(null);
  const sc = session.scenario;
  const p = session.scenario.precision;
  const active = session.status === 'active';
  if (session.positions.length === 0 && session.orders.length === 0) return null;
  return (
    <Panel title={tr('Open positions & orders')}>
      <ul className="flex flex-col gap-3 text-sm">
        {session.positions.map((pos) => (
          <li key={pos.id} className="rounded-md border border-line p-2">
            <div className="flex items-center gap-2">
              <Badge tone={pos.side === 'buy' ? 'up' : 'down'}>
                #{pos.id} {pos.side} {pos.lots}
              </Badge>
              <span className="tabular-nums">@ {formatPrice(pos.entryPrice, p)}</span>
              <span className={cn('ms-auto tabular-nums', pos.openPnl > 0 && 'text-up', pos.openPnl < 0 && 'text-down')}>{formatMoney(pos.openPnl, 'USD', { signed: true })}</span>
            </div>
            <div className="mt-1 flex items-center gap-2 text-xs text-fg-3">{tr('SL {0} · TP {1}', [formatPrice(pos.stopLoss, p), formatPrice(pos.takeProfit, p)])}
              {active && (
                <span className="ms-auto flex gap-1">
                  <IconButton
                    icon={Pencil}
                    label={tr('Edit stop and target')}
                    size="sm"
                    onClick={() => {
                      setParting(null);
                      setEditing(pos.id);
                    }}
                  />
                  {halfLots(pos.lots, sc.lotStep, sc.minLot) !== null && (
                    <IconButton
                      icon={Scissors}
                      label={tr('Close part of the position')}
                      size="sm"
                      onClick={() => {
                        setEditing(null);
                        setParting(pos.id);
                      }}
                    />
                  )}
                  <Button size="sm" onClick={() => onClose(pos.id)} disabled={busy}>{tr('Close')}</Button>
                </span>
              )}
            </div>
            {editing === pos.id && (
              <LevelsEditor
                position={pos}
                precision={p}
                busy={busy}
                onCancel={() => setEditing(null)}
                onSave={(levels) => {
                  onLevels(pos.id, levels);
                  setEditing(null);
                }}
              />
            )}
            {parting === pos.id && (
              <PartialClose
                position={pos}
                minLot={sc.minLot}
                lotStep={sc.lotStep}
                busy={busy}
                onCancel={() => setParting(null)}
                onClose={(lots) => {
                  onClose(pos.id, lots);
                  setParting(null);
                }}
              />
            )}
          </li>
        ))}
        {session.orders.map((o) => (
          <li key={o.id} className="flex items-center gap-2 rounded-md border border-dashed border-line p-2">
            <Badge>
              #{o.id} {o.type} {o.side} {o.lots}
            </Badge>
            <span className="tabular-nums">@ {formatPrice(o.price, p)}</span>
            {active && <IconButton icon={X} label={tr('Cancel order #{0}', [o.id])} size="sm" className="ms-auto" onClick={() => onCancel(o.id)} disabled={busy} />}
          </li>
        ))}
      </ul>
    </Panel>
  );
}

const KIND_LABEL: Record<string, string> = {
  order_placed: 'Order placed',
  order_filled: 'Filled',
  order_rejected: 'Rejected',
  order_cancelled: 'Cancelled',
  levels_changed: 'Levels changed',
  position_closed: 'Closed',
  stop_out: 'Stop out',
};

export function DecisionLog({ session, timeZone }: { session: CoachSession; timeZone: string }) {
  const p = session.scenario.precision;
  return (
    <Panel title={tr('Decision log')} meta={tr('{0} closed trades', [session.trades.length])}>
      {session.log.length === 0 ? (
        <p className="text-sm text-fg-3">{tr('Nothing yet. Every order, fill, stop change and exit is recorded here and scored at the end.')}</p>
      ) : (
        <ol className="flex max-h-64 flex-col gap-1 overflow-auto text-xs">
          {[...session.log].reverse().map((e) => {
            const d = e.data;
            const detail = [
              d.side && `${String(d.side)} ${String(d.lots ?? '')}`,
              d.reason && String(d.reason).replace('_', ' '),
              d.partial === true && `partial, ${String(d.remaining_lots ?? '')} left`,
              typeof d.pnl === 'number' && formatMoney(d.pnl, 'USD', { signed: true }),
              d.note && `“${String(d.note)}”`,
            ]
              .filter(Boolean)
              .join(' · ');
            return (
              <li key={e.seq} className="flex gap-2">
                <span className="w-32 shrink-0 text-fg-3">{formatDateTime(e.at, timeZone)}</span>
                <span className="w-24 shrink-0 font-medium">{KIND_LABEL[e.kind] ?? e.kind}</span>
                <span className="tabular-nums">{e.price !== null ? formatPrice(e.price, p) : ''}</span>
                <span className="text-fg-2">
                  {e.positionId !== null ? `#${e.positionId} ` : e.orderId !== null ? tr('order #{0} ', [e.orderId]) : ''}
                  {detail}
                </span>
              </li>
            );
          })}
        </ol>
      )}
    </Panel>
  );
}
