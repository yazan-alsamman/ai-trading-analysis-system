import { zodResolver } from '@hookform/resolvers/zod';
import { ExternalLink, Monitor, Moon, Save, Sun } from 'lucide-react';
import { useForm } from 'react-hook-form';
import { useAuth, usePreferences, useServices, useToast } from '@/app/contexts';
import { Badge, DemoBadge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select, Switch } from '@/components/ui/Form';
import { Page, PageHeader, Panel } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { TIME_ZONE_OPTIONS } from '@/domain/preferences';
import { tr } from '@/lib/i18n';
import { useDemoScenario, useNow } from '@/hooks/useEnvironment';
import { useHashScroll } from '@/hooks/useHashScroll';
import { usePageTitle } from '@/hooks/usePageTitle';
import { cn } from '@/lib/cn';
import { formatClock, timeZoneLabel } from '@/lib/format';
import { config } from '@/services/config';
import { DEMO_SCENARIOS } from '@/services/demo/scenario';
import { channelSettingsSchema, type ChannelSettingsForm } from './schemas';
import { useDemoMembership } from '@/app/membershipStore';
import { MembershipSettings } from '@/features/membership/MembershipSettings';
import { WorkspacesSection } from './WorkspacesSection';
import { AccountSection } from './AccountSection';
import { ApiKeysSection } from './ApiKeysSection';
import { NotificationSettingsSection } from './NotificationSettingsSection';
import { ServerWorkspacesSection } from './ServerWorkspacesSection';
import { SubscriptionsSection } from './SubscriptionsSection';

function ChannelsSection() {
  const { prefs, setChannels } = usePreferences();
  const { source } = useServices();
  const { notify } = useToast();
  const form = useForm<ChannelSettingsForm>({ resolver: zodResolver(channelSettingsSchema), defaultValues: prefs.channels, mode: 'onTouched' });
  const { register, watch, setValue, formState, handleSubmit, reset } = form;
  const [app, email, telegram] = watch(['app.enabled', 'email.enabled', 'telegram.enabled']);

  const submit = handleSubmit((values) => {
    setChannels(values);
    reset(values);
    notify(tr('Channel settings saved in this browser (demo).'), 'success');
  });

  // Backend mode: delivery is the server's (notification preferences, Telegram linking, push devices),
  // edited in NotificationSettingsSection instead of this browser-only form.
  if (source === 'api') return <NotificationSettingsSection />;

  return (
    <div id="channels" className="scroll-mt-4">
      <Panel
        title={tr('Notification channels')}
        meta={<span>{tr('Where alerts and opportunity notifications are delivered')}</span>}
        actions={
          <Button size="sm" variant="primary" icon={Save} type="submit" form="channels-form" disabled={!formState.isDirty}>{tr('Save')}</Button>
        }
      >
        <form id="channels-form" noValidate onSubmit={submit} className="flex flex-col divide-y divide-line">
          <div className="pb-4">
            <Switch checked={app} onChange={(v) => setValue('app.enabled', v, { shouldDirty: true })} label={tr('In-app')} description={tr('Notifications inside this website.')} />
          </div>
          <div className="flex flex-col gap-3 py-4">
            <Switch
              checked={email}
              onChange={(v) => setValue('email.enabled', v, { shouldDirty: true, shouldValidate: formState.isSubmitted })}
              label={tr('Email')}
              description={tr('Sent to the address below.')}
            />
            {email && (
              <Field label={tr('Email address')} error={formState.errors.email?.address?.message} className="max-w-sm">
                {({ id, describedBy, invalid }) => <Input id={id} type="email" autoComplete="email" aria-describedby={describedBy} invalid={invalid} {...register('email.address')} />}
              </Field>
            )}
          </div>
          <div className="flex flex-col gap-3 pt-4">
            <Switch
              checked={telegram}
              onChange={(v) => setValue('telegram.enabled', v, { shouldDirty: true, shouldValidate: formState.isSubmitted })}
              label={tr('Telegram')}
              description={tr('Delivered by the project\'s Telegram bot once the backend links your account.')}
            />
            {telegram && (
              <Field label={tr('Telegram username')} error={formState.errors.telegram?.handle?.message} className="max-w-sm">
                {({ id, describedBy, invalid }) => <Input id={id} placeholder={tr('@username')} aria-describedby={describedBy} invalid={invalid} {...register('telegram.handle')} />}
              </Field>
            )}
          </div>
        </form>
        {source === 'demo' && <p className="mt-4 text-xs text-fg-3">{tr('Demo: settings are stored in this browser. No notification is sent until the backend service is connected.')}</p>}
      </Panel>
    </div>
  );
}

function DemoControls() {
  const [scenario, setScenario] = useDemoScenario();
  return (
    <Panel title={tr('Demo controls')} meta={<DemoBadge label={tr('Demo only')} />}>
      <fieldset>
        <legend className="mb-3 text-sm text-fg-2">{tr('Simulate backend conditions to inspect every interface state. Resets when the page reloads.')}</legend>
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
          {DEMO_SCENARIOS.map((s) => (
            <label
              key={s.id}
              className={cn(
                'flex cursor-pointer gap-2.5 rounded-md border p-3 transition-colors',
                scenario === s.id ? 'border-accent/60 bg-selected' : 'border-line hover:bg-hover',
              )}
            >
              <input type="radio" name="demo-scenario" value={s.id} checked={scenario === s.id} onChange={() => setScenario(s.id)} className="mt-0.5 accent-[var(--accent)]" />
              <span>
                <span className="block text-sm font-medium text-fg">{s.label}</span>
                <span className="block text-xs text-fg-3">{s.description}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
    </Panel>
  );
}

export function SettingsPage() {
  const { prefs, setTheme, setDensity, setTimeZone, timeZone } = usePreferences();
  const { source } = useServices();
  const { session } = useAuth();
  const signedIn = source === 'api' && !!session && !session.isDemo;
  const now = useNow(1000);
  useHashScroll();
  const planPreview = useDemoMembership() !== null;
  usePageTitle(tr('Settings'));

  return (
    <Page width="reading">
      <PageHeader
        title={tr('Settings')}
        description={source === 'api' ? tr('Display preferences, notifications, workspaces, account, subscriptions and API keys.') : tr('Display preferences, notification channels and workspaces.')}
      />

      <Panel title={tr('Appearance')}>
        <div className="flex flex-col gap-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm font-medium text-fg">{tr('Theme')}</p>
              <p className="text-xs text-fg-3">{tr('System follows your operating-system setting.')}</p>
            </div>
            <SegmentedControl
              label={tr('Theme')}
              size="md"
              value={prefs.theme}
              onChange={setTheme}
              options={[
                { value: 'system', label: tr('System'), icon: Monitor },
                { value: 'dark', label: tr('Dark'), icon: Moon },
                { value: 'light', label: tr('Light'), icon: Sun },
              ]}
            />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm font-medium text-fg">{tr('Table density')}</p>
              <p className="text-xs text-fg-3">{tr('Compact fits more rows on screen.')}</p>
            </div>
            <SegmentedControl
              label={tr('Table density')}
              size="md"
              value={prefs.density}
              onChange={setDensity}
              options={[
                { value: 'comfortable', label: tr('Comfortable') },
                { value: 'compact', label: tr('Compact') },
              ]}
            />
          </div>
        </div>
      </Panel>

      <Panel title={tr('Time & display')}>
        <div className="flex flex-wrap items-end gap-4">
          <Field label={tr('Time zone')} hint={tr('Market data is stored in UTC; this changes only how times are displayed.')} className="w-full max-w-sm">
            {({ id, describedBy }) => (
              <Select id={id} aria-describedby={describedBy} value={prefs.timeZone} onChange={(e) => setTimeZone(e.target.value)}>
                {TIME_ZONE_OPTIONS.map((t) => (
                  <option key={t.id} value={t.id}>
                    {tr(t.label)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <p className="pb-7 text-sm tabular-nums text-fg-2">{tr('Now: {0} {1}', [formatClock(now, timeZone), timeZoneLabel(timeZone)])}
          </p>
        </div>
      </Panel>

      <ChannelsSection />

      {/* Plans cannot be bought yet, so outside the demo this only lets someone leave a preview. */}
      {(source === 'demo' || planPreview) && <MembershipSettings />}

      <WorkspacesSection
        persistenceNote={
          source === 'demo'
            ? 'Demo: workspaces are saved in this browser only. Server sync per account is pending the backend workspace API.'
            : tr('Saved in this browser. To use one on another device, save it to your account below.')
        }
      />

      {signedIn && <ServerWorkspacesSection />}

      {source === 'api' && <AccountSection />}

      {signedIn && <SubscriptionsSection />}

      {signedIn && <ApiKeysSection />}

      <div id="data-source" className="scroll-mt-4">
        <Panel title={tr('Data source')} meta={source === 'demo' ? <Badge tone="demo">{tr('Demo mode')}</Badge> : <Badge tone="info">{tr('API mode')}</Badge>}>
          <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-[180px_1fr]">
            <dt className="text-fg-3">{tr('Mode')}</dt>
            <dd className="text-fg">
              {source === 'demo'
                ? tr('Demo — all prices, AI opportunities, statistics and community content are generated in the browser and labelled “Simulated”.')
                : tr('Backend — account, prices, alerts, notifications, news, posts and experts come from the project backend. The AI model’s analysis is not exposed by the backend yet, so those panels say so.')}
            </dd>
            <dt className="text-fg-3">{tr('Backend URL')}</dt>
            <dd className="num break-all text-fg-2">{source === 'api' ? config.apiBaseUrl : tr('Not used in demo mode')}</dd>
            <dt className="text-fg-3">{tr('Price updates')}</dt>
            <dd className="text-fg-2">
              {source === 'demo'
                ? tr('Simulated tick every second while the market is open (Sun 22:00 – Fri 22:00 UTC).')
                : tr('Streamed over the backend WebSocket ({0}), reconnecting automatically.', [config.wsUrl.replace(/\?.*$/, '')])}
            </dd>
            <dt className="text-fg-3">{tr('Disclaimer')}</dt>
            <dd className="text-fg-2">{tr('AI Trading Assistance provides analysis and decision support only. Predictions are probabilistic and can be wrong. Nothing on this site is financial advice, and the platform never places, modifies or closes trades.')}</dd>
          </dl>
        </Panel>
      </div>

      {source === 'demo' && <DemoControls />}

      <Panel title={tr('Third-party notices')}>
        <p className="text-sm text-fg-2">{tr('Charts are rendered with TradingView Lightweight Charts™ (Apache License 2.0), Copyright © TradingView, Inc.')}{' '}
          <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-accent underline-offset-2 hover:underline">{tr('tradingview.com')}{' '}<ExternalLink aria-hidden className="size-3.5" />
            <span className="sr-only">{tr('(opens in a new tab)')}</span>
          </a>
        </p>
      </Panel>
    </Page>
  );
}
