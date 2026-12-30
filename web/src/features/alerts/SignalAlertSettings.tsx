import { useServices, useToast } from '@/app/contexts';
import { Field, Input, Select, Switch } from '@/components/ui/Form';
import { Panel } from '@/components/ui/Panel';
import { ErrorState, SkeletonRows } from '@/components/ui/StateViews';
import { Button } from '@/components/ui/Button';
import { traderUpdate, type ApexNotifyMode, type ApexTraderProfileUpdate } from '@/domain/apex';
import { useUiLang } from '@/features/apex/useUiLang';
import { tr } from '@/lib/i18n';
import { useResource } from '@/hooks/useResource';
import { userMessage } from '@/services/errors';
import { useState } from 'react';

type Choice = Pick<ApexTraderProfileUpdate, 'notify_mode' | 'min_fit_score' | 'notify_open_updates'>;

/** Which of the engine's signals send a notification. */
export function SignalAlertSettings() {
  const services = useServices();
  const { notify } = useToast();
  const ar = useUiLang()[0] === 'ar';
  const res = useResource('apex:profile', (signal) => services.apex.getTraderProfile({ signal }));
  const [edit, setEdit] = useState<Partial<Choice>>({});
  const [saving, setSaving] = useState(false);
  const value = res.data ? { ...res.data, ...edit } : null;

  const save = async () => {
    setSaving(true);
    try {
      // Read again first: the rest of the profile may have changed on another page since this one opened.
      const latest = await services.apex.getTraderProfile();
      const saved = await services.apex.saveTraderProfile({ ...traderUpdate(latest), ...edit });
      res.setData(() => saved);
      setEdit({});
      notify(ar ? 'تم الحفظ.' : tr('Saved.'), 'success');
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div dir={ar ? 'rtl' : 'ltr'}>
      <Panel title={ar ? 'تنبيهات الإشارات' : tr('Signal alerts')}>
        {!value ? (
          res.status === 'error' ? (
            <ErrorState error={res.error} onRetry={res.reload} compact />
          ) : (
            <SkeletonRows rows={2} />
          )
        ) : (
          <div className="flex flex-col gap-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label={ar ? 'أي إشارات تصلك' : tr('Which signals to send me')}>
                {({ id }) => (
                  <Select id={id} value={value.notify_mode} onChange={(e) => setEdit({ ...edit, notify_mode: e.target.value as ApexNotifyMode })}>
                    <option value="all">{ar ? 'كل الإشارات' : tr('All signals')}</option>
                    <option value="matched_only">{ar ? 'المناسبة لي فقط' : tr('Only those that fit me')}</option>
                  </Select>
                )}
              </Field>
              {value.notify_mode === 'matched_only' && (
                <Field label={ar ? 'أقل درجة تناسب (0 إلى 100)' : tr('Lowest fit score (0–100)')}>
                  {({ id }) => (
                    <Input id={id} type="number" min="0" max="100" value={value.min_fit_score} onChange={(e) => setEdit({ ...edit, min_fit_score: Number(e.target.value) })} />
                  )}
                </Field>
              )}
            </div>
            <Switch
              checked={value.notify_open_updates}
              onChange={(v) => setEdit({ ...edit, notify_open_updates: v })}
              label={ar ? 'أرسل تحديثات الصفقات المفتوحة' : tr('Send updates on open trades')}
            />
            <div>
              <Button loading={saving} disabled={Object.keys(edit).length === 0} onClick={save}>
                {ar ? 'حفظ' : tr('Save')}
              </Button>
            </div>
          </div>
        )}
      </Panel>
    </div>
  );
}
