import { useState } from "react";
import type { AccountNode, InstrumentReport, ReportPayload } from "../types";
import { RadarChart } from "./RadarChart";

interface ReportViewProps {
  report: ReportPayload;
}

const POLE_PAIRS: Record<string, [string, string]> = {
  ie: ["Introversion (I)", "Extroversion (E)"],
  sn: ["Sensing (S)", "Intuition (N)"],
  ft: ["Feeling (F)", "Thinking (T)"],
  jp: ["Judging (J)", "Perceiving (P)"],
};

function DiscoveryTreeNodes({ nodes }: { nodes: AccountNode[] }) {
  if (!nodes.length) {
    return null;
  }
  return (
    <ul className="space-y-2 border-l border-[#d8d0c2] pl-4">
      {nodes.map((node) => (
        <li key={node.id} className="space-y-2">
          <div className="rounded-lg border border-[#d8d0c2] bg-[#fdfbf7] px-3.5 py-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-[#1c1b18]">
                {node.platform}/{node.username}
              </span>
              <span className="rounded-full bg-[#f7efe2] px-2.5 py-0.5 text-xs font-medium text-[#754a18]">
                {node.discovered_via}
              </span>
              <span className="text-xs font-medium text-[#524d44]">
                depth {node.depth}
              </span>
              <span className="ml-auto text-xs font-semibold text-[#244e3a]">
                confidence {node.confidence.toFixed(2)}
              </span>
            </div>
            <div className="mt-1 break-all font-mono text-xs text-[#524d44]">
              {node.url}
            </div>
            {node.signals.length > 0 && (
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {node.signals.map((signal) => (
                  <span
                    key={signal}
                    className="rounded bg-[#f1ece1] px-2 py-0.5 text-[11px] text-[#524d44]"
                  >
                    {signal}
                  </span>
                ))}
              </div>
            )}
          </div>
          {node.children && node.children.length > 0 && (
            <DiscoveryTreeNodes nodes={node.children} />
          )}
        </li>
      ))}
    </ul>
  );
}

function InstrumentCard({ instrument }: { instrument: InstrumentReport }) {
  const summary = instrument.summary_code || instrument.type;
  const isDichotomy = instrument.type_declared === true;
  const traitEntries = Object.entries(instrument.traits);

  return (
    <article className="rounded-xl border border-[#d8d0c2] bg-white p-5 sm:p-6">
      <div className="mb-5 flex flex-wrap items-start justify-between gap-3 border-b border-[#ece6da] pb-4">
        <div className="min-w-0 flex-1">
          <h3 className="font-editorial text-xl font-semibold text-[#1c1b18]">
            {instrument.name}
          </h3>
          {instrument.citation && (
            <p className="mt-1 text-xs text-[#524d44]">{instrument.citation}</p>
          )}
        </div>
        {summary && (
          <span className="rounded-full bg-[#244e3a] px-4 py-1.5 text-sm font-bold tracking-wide text-white">
            {summary}
          </span>
        )}
      </div>

      <div
        className={
          isDichotomy
            ? "space-y-4"
            : "grid grid-cols-1 items-start gap-6 md:grid-cols-[270px_1fr]"
        }
      >
        {!isDichotomy && (
          <div className="flex items-center justify-center rounded-lg bg-[#fbf8f2] p-3">
            <RadarChart traits={instrument.traits} />
          </div>
        )}

        <div className="space-y-3.5">
          {traitEntries.map(([slug, trait]) => {
            const avg = trait.average;
            const pct =
              avg === null ? 0 : Math.round((Math.max(0, Math.min(5, avg)) / 5) * 100);
            const poles = POLE_PAIRS[slug];
            return (
              <div key={slug} className="space-y-1.5">
                <div className="flex flex-wrap items-baseline gap-2 text-sm">
                  <span className="font-semibold text-[#1c1b18]">{trait.name}</span>
                  {trait.label && (
                    <span className="rounded-full bg-[#e6efe9] px-2 py-0.5 text-xs font-bold text-[#244e3a]">
                      {trait.label}
                    </span>
                  )}
                  {typeof trait.coverage === "number" && (trait.total_items ?? 0) > 0 && (
                    <span className="text-xs text-[#524d44]">
                      {Math.round(trait.coverage * 100)}% coverage ({trait.answers}/
                      {trait.total_items})
                    </span>
                  )}
                  <span className="ml-auto font-semibold text-[#1c1b18]">
                    {avg === null ? "No evidence" : `${avg.toFixed(2)} / 5.00`}
                  </span>
                </div>

                {isDichotomy && poles ? (
                  <div>
                    <div className="mb-1 flex justify-between text-xs text-[#524d44]">
                      <span>{poles[0]}</span>
                      <span>Midpoint 3.0</span>
                      <span>{poles[1]}</span>
                    </div>
                    <div className="relative h-2.5 overflow-hidden rounded-full bg-[#ece6da]">
                      <div
                        className="h-full rounded-full bg-[#244e3a]"
                        style={{ width: `${pct}%` }}
                      />
                      <div className="absolute top-0 bottom-0 left-[60%] w-0.5 bg-[#1c1b18]/50" />
                    </div>
                  </div>
                ) : (
                  <div className="h-2 overflow-hidden rounded-full bg-[#ece6da]">
                    <div
                      className="h-full rounded-full bg-[#244e3a]"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                )}

                {trait.evidence && trait.evidence.length > 0 && (
                  <div className="space-y-1.5 pt-1">
                    {trait.evidence.map((item) => (
                      <blockquote
                        key={`${item.question_id}-${item.quote}`}
                        className="rounded-r-md border-l-3 border-[#9a6627] bg-[#fbf8f1] px-3 py-2 text-xs text-[#1c1b18]"
                      >
                        <p className="font-editorial italic">"{item.quote}"</p>
                        <footer className="mt-1 flex items-center gap-2 text-[11px] text-[#524d44]">
                          <span>{item.platform || "source"}</span>
                          <span>
                            {item.verified ? "Verified verbatim" : "Unverified"}
                          </span>
                        </footer>
                      </blockquote>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </article>
  );
}

export function ReportView({ report }: ReportViewProps) {
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");

  async function handleExportHtml() {
    setExporting(true);
    setExportError("");
    try {
      const response = await fetch("/api/self/export-html/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(report),
      });
      if (!response.ok) {
        throw new Error("Could not generate HTML report");
      }
      const html = await response.text();
      const blob = new Blob([html], { type: "text/html;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "personalitree-report.html";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "Export failed");
    } finally {
      setExporting(false);
    }
  }

  const evaluatedInstruments = report.instruments.filter((inst) => inst.evaluated);

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#d8d0c2] bg-white px-5 py-4">
        <div>
          <h2 className="font-editorial text-2xl font-semibold text-[#1c1b18]">
            {report.target.username}
          </h2>
          <p className="text-xs text-[#524d44]">
            Status: {report.target.status} | {evaluatedInstruments.length} AI-evaluated
            instrument(s)
            {report.accounts.length > 0
              ? ` | ${report.accounts.length} discovered account(s)`
              : ""}
            {report.ephemeral ? " | Ephemeral in-memory session" : ""}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleExportHtml}
            disabled={exporting}
            className="cursor-pointer rounded-lg bg-[#244e3a] px-4 py-2 text-sm font-semibold text-white transition hover:bg-[#1b3d2d] disabled:opacity-60"
          >
            {exporting ? "Preparing HTML..." : "Download HTML / PDF Report"}
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="cursor-pointer rounded-lg border border-[#d8d0c2] bg-[#f8f5ee] px-3.5 py-2 text-sm font-semibold text-[#1c1b18] transition hover:bg-[#efe9dc]"
          >
            Print
          </button>
        </div>
      </div>

      {report.target.last_error && (
        <div className="rounded-lg border border-[#8f2d24]/30 bg-[#fbecea] px-4 py-3 text-sm text-[#8f2d24]">
          Last error: {report.target.last_error}
        </div>
      )}

      {exportError && (
        <p className="rounded-lg border border-[#8f2d24]/30 bg-[#fbecea] px-4 py-2 text-sm text-[#8f2d24]">
          {exportError}
        </p>
      )}

      {report.disclaimer && (
        <div className="rounded-lg border-l-4 border-[#244e3a] bg-[#e6efe9] px-4 py-3 text-sm text-[#1c1b18]">
          {report.disclaimer}
        </div>
      )}

      {report.account_tree && report.account_tree.length > 0 && (
        <section className="rounded-xl border border-[#d8d0c2] bg-white p-5 sm:p-6">
          <h3 className="font-editorial mb-2 text-xl font-semibold text-[#1c1b18]">
            Identity Discovery Tree
          </h3>
          <p className="mb-4 text-xs text-[#524d44]">
            Parent-child provenance from seed handle through verified bio links and
            discovered accounts.
          </p>
          <DiscoveryTreeNodes nodes={report.account_tree} />
        </section>
      )}

      {evaluatedInstruments.length === 0 ? (
        <div className="rounded-xl border border-[#d8d0c2] bg-white p-6 text-sm text-[#524d44]">
          No psychometric instruments have been evaluated for this target yet.
        </div>
      ) : (
        evaluatedInstruments.map((instrument) => (
          <InstrumentCard key={instrument.slug} instrument={instrument} />
        ))
      )}
    </section>
  );
}
