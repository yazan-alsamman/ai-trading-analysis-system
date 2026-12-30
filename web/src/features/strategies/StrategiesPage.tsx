import { useState } from 'react';
import { useSearchParams } from 'react-router';
import { useServices, useToast } from '@/app/contexts';
import { Page, PageHeader } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { SourceTag } from '@/components/ui/SourceTag';
import type { CustomStrategySummary } from '@/domain/strategies';
import { tr } from '@/lib/i18n';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { ActivateDialog, type ActivatePreset } from './ActivateDialog';
import { ActivationsSection } from './ActivationsSection';
import { IndicatorLabSection } from './IndicatorLabSection';
import { CatalogSection } from './CatalogSection';
import { CustomSection } from './CustomSection';
import { PreviewDialog, type PreviewTarget } from './PreviewDialog';
import { PublicSection } from './PublicSection';
import { errorText } from './strategyUtils';
import { RecommendationsPanel } from './RecommendationsPanel';
import { SignalPlansSection } from './SignalPlansSection';
import { StrategySignalsPanel } from './StrategySignalsPanel';
import { StrategyFromText } from '@/features/apex/StrategyFromText';

const SECTIONS = [
  { value: 'mine', label: 'My strategies' },
  { value: 'library', label: 'Library' },
  { value: 'build', label: 'Build' },
  { value: 'indicators', label: 'Indicators' },
] as const;
type Section = (typeof SECTIONS)[number]['value'];

/** Sections that were joined into another one; links and bookmarks to them still work. */
const JOINED: Record<string, Section> = { catalog: 'library', community: 'library', custom: 'build', describe: 'build', plans: 'mine' };
const sectionFor = (v: string | null): Section => SECTIONS.find((s) => s.value === v)?.value ?? JOINED[v ?? ''] ?? 'mine';

/**
 * The backend's rule-based strategy engine: platform strategies, the user's
 * activations, custom (builder/composite) strategies, published strategies
 * and the server's signal plans. Nothing here is AI output, and nothing
 * places a trade.
 */
export function StrategiesPage() {
  usePageTitle(tr('Strategies'));
  const services = useServices();
  const { notify } = useToast();
  const [params, setParams] = useSearchParams();
  const tab = params.get('tab');
  const section = sectionFor(tab);

  const catalog = useResource('strategies:catalog', (signal) => services.strategies.catalog({ signal }));
  const instruments = useResource('instruments:all', (signal) => services.instruments.list({ signal }));
  const custom = useResource('strategies:custom', (signal) => services.strategies.listCustom({ signal }));
  const activations = useResource('strategies:activations', (signal) => services.strategies.listActivations({ signal }));

  // Each opening gets a fresh dialog instance (clean form state); the key changes only on open, so closing keeps focus return working.
  const [activate, setActivate] = useState<{ preset: ActivatePreset | null } | null>(null);
  const [activateKey, setActivateKey] = useState(0);
  const [preview, setPreview] = useState<PreviewTarget | null>(null);
  const [previewKey, setPreviewKey] = useState(0);

  const instrumentsReady = () => {
    if (instruments.data) return true;
    notify(instruments.status === 'error' ? errorText(instruments.error) : tr('Instruments are still loading. Try again in a moment.'), 'warning');
    return false;
  };
  const openActivate = (preset: ActivatePreset | null) => {
    if (!instrumentsReady()) return;
    setActivateKey((n) => n + 1);
    setActivate({ preset });
  };
  const openPreview = (target: PreviewTarget) => {
    if (!instrumentsReady()) return;
    setPreviewKey((n) => n + 1);
    setPreview(target);
  };
  const previewCustom = (s: CustomStrategySummary) => openPreview({ key: s.key, title: s.name, params: [] });

  const catalogList = catalog.data ?? [];
  const customList = custom.data ?? [];

  return (
    <Page>
      <PageHeader
        title={tr('Strategies')}
        meta={services.source === 'api' && <SourceTag kind="live" />}
        description={tr('Fixed rules checked on every closed bar. They notify you; they never place trades.')}
      />
      <div className="overflow-x-auto">
        <SegmentedControl
          label={tr('Strategy sections')}
          size="md"
          value={section}
          options={SECTIONS}
          onChange={(v) =>
            setParams(
              (p) => {
                const next = new URLSearchParams(p);
                if (v === 'mine') next.delete('tab');
                else next.set('tab', v);
                return next;
              },
              { replace: true },
            )
          }
        />
      </div>

      {section === 'mine' && (
        <ActivationsSection activations={activations} catalog={catalogList} custom={customList} instruments={instruments.data} onActivate={() => openActivate(null)} />
      )}
      {section === 'mine' && <RecommendationsPanel />}
      {section === 'mine' && <StrategySignalsPanel />}
      {section === 'build' && <StrategyFromText onSaved={custom.reload} />}
      {section === 'library' && (
        <CatalogSection
          catalog={catalog}
          onPreview={(d) => openPreview({ key: d.key, title: d.title, params: d.params })}
          onActivate={(d) => openActivate({ strategyKey: d.key })}
        />
      )}
      {section === 'build' && <CustomSection custom={custom} onPreview={previewCustom} />}
      {section === 'library' && (
        <PublicSection
          onCloned={(s) =>
            custom.setData((list = []) => [
              {
                id: s.id,
                key: s.key,
                name: s.name,
                description: s.description,
                kind: s.kind,
                visibility: s.visibility,
                version: s.version,
                clonedFrom: s.clonedFrom,
                createdAt: s.createdAt,
                updatedAt: s.updatedAt,
              },
              ...list.filter((x) => x.id !== s.id),
            ])
          }
        />
      )}
      {section === 'mine' && <SignalPlansSection catalog={catalogList} custom={customList} instruments={instruments.data} />}
      {section === 'indicators' && <IndicatorLabSection instruments={instruments.data} />}

      {instruments.data && (
        <ActivateDialog
          key={`activate-${activateKey}`}
          open={activate !== null}
          preset={activate?.preset ?? null}
          catalog={catalogList}
          custom={customList}
          instruments={instruments.data}
          onClose={() => setActivate(null)}
          onActivated={(a) => {
            activations.setData((list = []) => [a, ...list]);
            setActivate(null);
            notify(tr('Strategy activated. The server evaluates it on every closed bar.'), 'success');
            if (section !== 'mine') setParams({}, { replace: true });
          }}
        />
      )}
      {instruments.data && (
        <PreviewDialog key={`preview-${previewKey}`} target={preview} instruments={instruments.data} onClose={() => setPreview(null)} />
      )}
    </Page>
  );
}
