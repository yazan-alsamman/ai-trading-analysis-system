import { MessageSquareText, RotateCw } from "lucide-react";
import { Fragment, useState } from "react";
import { usePreferences, useServices } from "@/app/contexts";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Panel, Stat } from "@/components/ui/Panel";
import {
  EmptyState,
  ErrorState,
  Loading,
  SkeletonRows,
} from "@/components/ui/StateViews";
import { TableRegion, Td, Th } from "@/components/ui/Table";
import type { TriadExplanation, TriadSetup } from "@/domain/aiInsights";
import { useResource } from "@/hooks/useResource";
import { formatDateTime, formatNumber } from "@/lib/format";
import { isApiError, userMessage } from "@/services/errors";

const r = (v: number | null) =>
  v === null ? "—" : `${v > 0 ? "+" : ""}${formatNumber(v, 2)} R`;

/**
 * TRIAD, Fadi's automated gold engine on a demo account (docs/triad.md): its open setups,
 * its latest demo-account results and, per setup, the SHAP factors it pushed with the signal.
 * A forward test shown with the backend's advisory, never as a recommendation.
 */
export function TriadPanel() {
  const services = useServices();
  const { timeZone } = usePreferences();
  const res = useResource("ai:triad", (signal) =>
    services.aiInsights.triadBoard(20, { signal }),
  );
  const [openRow, setOpenRow] = useState<string | null>(null);
  const board = res.data;

  if (
    res.status === "error" &&
    isApiError(res.error) &&
    res.error.status === 403
  ) {
    return (
      <Panel title="TRIAD (demo forward test)">
        <EmptyState
          title="TRIAD is for admins on this server"
          description="The server shows TRIAD signals to admins only."
          compact
        />
      </Panel>
    );
  }

  return (
    <Panel
      title="TRIAD (demo forward test)"
      meta={
        <span>Automated gold engine on a demo account · advisory only</span>
      }
      actions={
        <Button
          size="sm"
          icon={RotateCw}
          onClick={res.reload}
          loading={res.isRefreshing}
          disabled={res.status === "loading"}
          aria-label="Refresh TRIAD"
        />
      }
      flush
    >
      {res.status === "loading" ? (
        <Loading label="Loading TRIAD">
          <SkeletonRows rows={4} className="p-4" />
        </Loading>
      ) : res.status === "error" && !board ? (
        <ErrorState error={res.error} onRetry={res.reload} compact />
      ) : board ? (
        <>
          <p className="border-b border-line px-4 py-2 text-xs text-fg-2">
            <Badge tone="demo">Demo / forward test</Badge> {board.advisory}
          </p>
          <dl
            className="grid grid-cols-2 gap-4 border-b border-line p-4 sm:grid-cols-4"
            aria-label="TRIAD demo-account results"
          >
            <Stat
              label="Closed demo trades"
              value={<span className="num">{board.summary.trades}</span>}
              hint="latest 20 shown below"
            />
            <Stat
              label="Won / lost"
              value={
                <span className="num">{`${board.summary.wins} / ${board.summary.losses}`}</span>
              }
            />
            <Stat
              label="Total R"
              value={<span className="num">{r(board.summary.totalR)}</span>}
              hint="Past R does not predict future R"
            />
            <Stat
              label="Mean R"
              value={<span className="num">{r(board.summary.meanR)}</span>}
            />
          </dl>
          {board.open.length === 0 && board.closed.length === 0 ? (
            <EmptyState
              title="No TRIAD signals yet"
              description="Signals appear here once the engine on the VPS starts pushing them."
              compact
            />
          ) : (
            <TableRegion label="TRIAD setups">
              <thead>
                <tr>
                  <Th>Signal</Th>
                  <Th>Brain</Th>
                  <Th>Side</Th>
                  <Th numeric>Price</Th>
                  <Th>State</Th>
                  <Th numeric>Result</Th>
                  <Th>Why</Th>
                </tr>
              </thead>
              <tbody>
                {[...board.open, ...board.closed].map((s) => (
                  <Fragment key={s.setupId}>
                    <tr className="hover:bg-hover">
                      <Td className="text-fg-2">
                        {s.signalAt === null
                          ? "—"
                          : formatDateTime(s.signalAt, timeZone)}
                      </Td>
                      <Td className="font-medium">{s.brain}</Td>
                      <Td>
                        {s.side ? (
                          <Badge tone={s.side === "buy" ? "up" : "down"}>
                            {s.side === "buy" ? "Buy" : "Sell"}
                          </Badge>
                        ) : (
                          "—"
                        )}
                      </Td>
                      <Td numeric className="num">
                        {s.refPrice === null
                          ? "—"
                          : formatNumber(s.refPrice, 2)}
                      </Td>
                      <Td className="text-fg-2">{stateText(s)}</Td>
                      <Td numeric className="num">
                        {s.state === "closed" ? r(s.r) : "—"}
                      </Td>
                      <Td>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() =>
                            setOpenRow(openRow === s.setupId ? null : s.setupId)
                          }
                          aria-expanded={openRow === s.setupId}
                        >
                          {openRow === s.setupId ? "Hide" : "Why?"}
                        </Button>
                      </Td>
                    </tr>
                    {openRow === s.setupId && (
                      <tr>
                        <td colSpan={7} className="bg-inset px-4 py-3">
                          <TriadWhy setup={s} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </TableRegion>
          )}
        </>
      ) : null}
    </Panel>
  );
}

function stateText(s: TriadSetup): string {
  if (s.state === "closed")
    return s.exitReason ? `Closed (${s.exitReason})` : "Closed";
  if (s.state === "open") return "Trade open";
  if (s.state === "skipped") return "Skipped";
  return s.expired ? "Signal expired" : "Signalled";
}

/** The signal's top SHAP factors, then an optional explanation by the assistant from the same data. */
function TriadWhy({ setup }: { setup: TriadSetup }) {
  const services = useServices();
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<TriadExplanation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const language: "ar" | "en" =
    document.documentElement.lang === "ar" ? "ar" : "en";

  const explain = async () => {
    setBusy(true);
    setError(null);
    try {
      setAnswer(
        await services.aiInsights.explainTriad(setup.setupId, language),
      );
    } catch (e) {
      setError(
        isApiError(e) && e.status === 503
          ? "The assistant is not available right now. Try again later."
          : userMessage(e),
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="space-y-3 text-sm"
      aria-label={`Why TRIAD took ${setup.setupId}`}
    >
      {setup.score !== null && setup.threshold !== null && (
        <p className="text-fg-2">
          Model score{" "}
          <span className="num text-fg">{formatNumber(setup.score, 3)}</span> vs
          threshold{" "}
          <span className="num text-fg">
            {formatNumber(setup.threshold, 3)}
          </span>
          {setup.scoreUnit ? ` (${setup.scoreUnit})` : ""}.
        </p>
      )}
      {setup.factors.length === 0 ? (
        <p className="text-fg-3">
          TRIAD sent no factor breakdown with this signal.
        </p>
      ) : (
        <ul className="space-y-1" aria-label="Top factors">
          {setup.factors.map((f) => (
            <li key={f.feature} className="flex items-baseline gap-2">
              <Badge tone={f.effect === "for" ? "up" : "down"}>
                {f.effect === "for" ? "For" : "Against"}
              </Badge>
              <span className="text-fg">{f.meaning ?? f.feature}</span>
              {f.valueText && (
                <span className="text-fg-3">({f.valueText})</span>
              )}
              <span className="num ml-auto text-fg-3">{`${f.shap > 0 ? "+" : ""}${formatNumber(f.shap, 3)}`}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="text-xs text-fg-3">
        Each factor shows how much one input pushed the engine’s own score up or
        down at that minute (SHAP). It is not a cause of the market move and not
        a forecast.
      </p>
      {answer ? (
        <div className="rounded border border-line p-3">
          <p className="whitespace-pre-line text-fg">{answer.text}</p>
          <p className="mt-2 text-xs text-fg-3">{answer.disclaimer}</p>
        </div>
      ) : (
        <Button
          size="sm"
          icon={MessageSquareText}
          onClick={() => void explain()}
          loading={busy}
        >
          Explain with the assistant
        </Button>
      )}
      {error && <p className="text-xs text-danger">{error}</p>}
    </div>
  );
}
