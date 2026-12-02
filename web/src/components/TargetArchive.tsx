import { useCallback, useEffect, useState } from "react";
import type { ReportPayload, TargetSummary } from "../types";
import { ReportView } from "./ReportView";

export function TargetArchive() {
  const [targets, setTargets] = useState<TargetSummary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [report, setReport] = useState<ReportPayload | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingReport, setLoadingReport] = useState(false);
  const [error, setError] = useState("");

  const loadTargets = useCallback(() => {
    setLoadingList(true);
    setError("");
    fetch("/api/reports/")
      .then((res) => {
        if (!res.ok) {
          throw new Error("Could not load local target reports");
        }
        return res.json() as Promise<{ targets: TargetSummary[] }>;
      })
      .then((data) => {
        const rows = data.targets || [];
        setTargets(rows);
        setSelectedId((prev) => {
          if (prev !== null && rows.some((row) => row.id === prev)) {
            return prev;
          }
          return rows.length > 0 ? rows[0].id : null;
        });
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load targets");
      })
      .finally(() => {
        setLoadingList(false);
      });
  }, []);

  useEffect(() => {
    loadTargets();
  }, [loadTargets]);

  useEffect(() => {
    if (selectedId === null) {
      setReport(null);
      return;
    }
    let active = true;
    setLoadingReport(true);
    setError("");
    fetch(`/api/reports/${selectedId}/`)
      .then((res) => {
        if (!res.ok) {
          throw new Error("Could not load target report");
        }
        return res.json() as Promise<ReportPayload>;
      })
      .then((data) => {
        if (active) {
          setReport(data);
        }
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load report");
        }
      })
      .finally(() => {
        if (active) {
          setLoadingReport(false);
        }
      });

    return () => {
      active = false;
    };
  }, [selectedId]);

  if (loadingList) {
    return (
      <div className="rounded-xl border border-[#d8d0c2] bg-white p-8 text-center text-sm text-[#524d44]">
        Loading local target reports...
      </div>
    );
  }

  if (targets.length === 0) {
    return (
      <section className="space-y-4 rounded-xl border border-[#d8d0c2] bg-white p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-editorial text-2xl font-semibold text-[#1c1b18]">
              No Target Runs Yet
            </h2>
            <p className="mt-1 text-sm text-[#524d44]">
              Run a real username from the CLI so PersonaliTree discovers its
              cross-platform identity tree, gathers public content, and has the AI
              answer all loaded personality tests as that person.
            </p>
          </div>
          <button
            type="button"
            onClick={loadTargets}
            className="cursor-pointer rounded-lg border border-[#d8d0c2] bg-[#f8f5ee] px-4 py-2 text-sm font-semibold text-[#1c1b18] transition hover:bg-[#efe9dc]"
          >
            Refresh
          </button>
        </div>

        <div className="rounded-lg border border-[#d8d0c2] bg-[#fbf8f2] p-4 font-mono text-xs leading-6 text-[#1c1b18]">
          <div># 1. Configure your LLM provider in .env (e.g. Google Gemini)</div>
          <div>LLM_PROVIDER=google</div>
          <div>GOOGLE_API_KEY=your_api_key</div>
          <div className="mt-2"># 2. Load the personality tests you want the AI to answer</div>
          <div>uv run python manage.py load_questionnaire banks/mini-ipip6-24.json</div>
          <div>uv run python manage.py load_questionnaire banks/oejts-1.2.json</div>
          <div>uv run python manage.py load_questionnaire banks/riasec-48.json</div>
          <div className="mt-2"># 3. Add a seed username and run discovery + AI evaluation</div>
          <div>uv run python manage.py add_target seed_username</div>
          <div>
            uv run python manage.py run_target 1 --platforms github,dev.to,reddit
          </div>
        </div>
      </section>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[280px_1fr]">
      <aside className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-semibold tracking-wide text-[#524d44] uppercase">
            CLI Targets ({targets.length})
          </h2>
          <button
            type="button"
            onClick={loadTargets}
            className="cursor-pointer rounded border border-[#d8d0c2] bg-white px-2.5 py-1 text-xs font-semibold text-[#1c1b18] transition hover:bg-[#f1ece1]"
          >
            Refresh
          </button>
        </div>

        <div className="space-y-2">
          {targets.map((target) => {
            const active = target.id === selectedId;
            return (
              <button
                key={target.id}
                type="button"
                onClick={() => setSelectedId(target.id)}
                className={
                  active
                    ? "w-full cursor-pointer rounded-xl border-2 border-[#244e3a] bg-white p-3.5 text-left transition"
                    : "w-full cursor-pointer rounded-xl border border-[#d8d0c2] bg-white/80 p-3.5 text-left transition hover:border-[#244e3a]/50 hover:bg-white"
                }
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-semibold text-[#1c1b18]">
                    {target.username}
                  </span>
                  <span className="rounded-full bg-[#e6efe9] px-2 py-0.5 text-[11px] font-semibold text-[#244e3a]">
                    {target.status}
                  </span>
                </div>
                <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-xs text-[#524d44]">
                  <span>{target.accounts_count} account(s)</span>
                  <span>{target.instruments_count} test(s)</span>
                  <span>#{target.id}</span>
                </div>
                {target.last_error && (
                  <p className="mt-1.5 line-clamp-2 text-[11px] text-[#8f2d24]">
                    {target.last_error}
                  </p>
                )}
              </button>
            );
          })}
        </div>
      </aside>

      <div className="min-w-0 space-y-4">
        {error && (
          <div className="rounded-lg border border-[#8f2d24]/30 bg-[#fbecea] px-4 py-3 text-sm text-[#8f2d24]">
            {error}
          </div>
        )}

        {loadingReport || !report ? (
          <div className="rounded-xl border border-[#d8d0c2] bg-white p-8 text-center text-sm text-[#524d44]">
            Loading target discovery tree and AI scores...
          </div>
        ) : (
          <ReportView report={report} />
        )}
      </div>
    </div>
  );
}
