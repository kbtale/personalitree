import { Switch, SwitchThumb } from "@ui-sdk/react/switch";
import { useState } from "react";
import type { BankSummary, ReportPayload } from "../types";
import { ReportView } from "./ReportView";

interface WritingStudioProps {
  banks: BankSummary[];
}

export function WritingStudio({ banks }: WritingStudioProps) {
  const [text, setText] = useState("");
  const [selectedSlugs, setSelectedSlugs] = useState<string[]>([
    "mini-ipip6-24",
    "oejts-1.2",
  ]);
  const [consent, setConsent] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [unconfigured, setUnconfigured] = useState(false);
  const [report, setReport] = useState<ReportPayload | null>(null);

  function toggleSlug(slug: string) {
    setSelectedSlugs((prev) =>
      prev.includes(slug) ? prev.filter((item) => item !== slug) : [...prev, slug],
    );
  }

  async function handleAnalyze() {
    setRunning(true);
    setError("");
    setUnconfigured(false);
    setReport(null);

    try {
      const response = await fetch("/api/self/analyze-text/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text,
          slugs: selectedSlugs,
          consent,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        if (response.status === 503 || data.code === "provider_unconfigured") {
          setUnconfigured(true);
        }
        throw new Error(data.error || "Could not analyze writing sample");
      }
      setReport(data as ReportPayload);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-[#d8d0c2] bg-white p-5 sm:p-6">
        <div className="mb-4 rounded-lg border-l-4 border-[#9a6627] bg-[#f7efe2] px-4 py-3 text-sm text-[#1c1b18]">
          Ephemeral in-memory analysis: your writing is never saved to the database.
          Text-inferred traits are exploratory approximations, not clinical diagnoses.
        </div>

        <label
          htmlFor="writing-input"
          className="mb-1.5 block text-xs font-semibold tracking-wide text-[#524d44] uppercase"
        >
          Paste Your Own Writing Sample (essays, journals, notes, posts)
        </label>
        <textarea
          id="writing-input"
          rows={7}
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="Paste 2-4 paragraphs of your own writing so the model can cite verbatim evidence quotes and abstain when evidence is missing..."
          className="w-full rounded-lg border border-[#d8d0c2] bg-[#fdfbf7] p-3.5 text-sm text-[#1c1b18] placeholder:text-[#787266]"
        />

        <div className="mt-4">
          <div className="mb-2 text-xs font-semibold tracking-wide text-[#524d44] uppercase">
            Select Instruments ({selectedSlugs.length} selected)
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {banks.map((bank) => {
              const checked = selectedSlugs.includes(bank.slug);
              return (
                <label
                  key={bank.slug}
                  className={
                    checked
                      ? "flex cursor-pointer items-start gap-2.5 rounded-lg border border-[#244e3a] bg-[#e6efe9] p-2.5 text-xs"
                      : "flex cursor-pointer items-start gap-2.5 rounded-lg border border-[#d8d0c2] bg-[#fbf8f2] p-2.5 text-xs"
                  }
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleSlug(bank.slug)}
                    className="mt-0.5 accent-[#244e3a]"
                  />
                  <span>
                    <strong className="block text-[#1c1b18]">{bank.name}</strong>
                    <span className="text-[#524d44]">{bank.item_count} items</span>
                  </span>
                </label>
              );
            })}
          </div>
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-4 border-t border-[#ece6da] pt-4">
          <label className="flex cursor-pointer items-center gap-3 text-sm text-[#1c1b18]">
            <Switch
              checked={consent}
              onCheckedChange={(checked) => setConsent(Boolean(checked))}
            >
              <SwitchThumb />
            </Switch>
            <span>
              I consent to sending this text to my configured LLM provider for
              ephemeral analysis.
            </span>
          </label>

          <button
            type="button"
            disabled={
              running || !consent || !text.trim() || selectedSlugs.length === 0
            }
            onClick={handleAnalyze}
            className="cursor-pointer rounded-lg bg-[#244e3a] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-[#1b3d2d] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {running ? "Evaluating..." : "Analyze Ephemerally"}
          </button>
        </div>
      </div>

      {unconfigured && (
        <div className="rounded-lg border border-[#9a6627]/40 bg-[#f7efe2] px-4 py-3 text-sm text-[#1c1b18]">
          No LLM provider key is configured yet. Set <code>OPENAI_API_KEY</code>,{" "}
          <code>ANTHROPIC_API_KEY</code>, <code>GOOGLE_API_KEY</code>,{" "}
          <code>OPENROUTER_API_KEY</code>, or <code>LLM_PROVIDER=ollama</code> in{" "}
          <code>.env</code>, or use the Interactive Quiz tab with zero API key.
        </div>
      )}

      {error && !unconfigured && (
        <div className="rounded-lg border border-[#8f2d24]/30 bg-[#fbecea] px-4 py-3 text-sm text-[#8f2d24]">
          {error}
        </div>
      )}

      {report && <ReportView report={report} />}
    </div>
  );
}
