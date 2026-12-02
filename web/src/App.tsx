import { Tabs, TabsList, TabsPanel, TabsTab } from "@ui-sdk/react/tabs";
import { useEffect, useState } from "react";
import { QuizStudio } from "./components/QuizStudio";
import { ReportView } from "./components/ReportView";
import { WritingStudio } from "./components/WritingStudio";
import type { BankSummary, ReportPayload } from "./types";

export function App() {
  const [banks, setBanks] = useState<BankSummary[]>([]);
  const [sample, setSample] = useState<ReportPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    Promise.all([
      fetch("/api/self/banks/").then((r) => r.json()),
      fetch("/api/self/sample/").then((r) => r.json()),
    ])
      .then(([banksData, sampleData]) => {
        setBanks(banksData.banks || []);
        setSample(sampleData as ReportPayload);
      })
      .catch(() => {
        setLoadError("Could not connect to the local PersonaliTree server.");
      })
      .finally(() => {
        setLoading(false);
      });
  }, []);

  return (
    <div className="min-h-screen bg-[#f8f5ee] text-[#1c1b18]">
      <header className="border-b border-[#d8d0c2] bg-white/85 backdrop-blur-sm">
        <div className="mx-auto flex max-w-5xl flex-wrap items-baseline justify-between gap-4 px-4 py-5 sm:px-6">
          <div>
            <p className="text-xs font-semibold tracking-[0.14em] text-[#244e3a] uppercase">
              PersonaliTree Studio
            </p>
            <h1 className="font-editorial mt-0.5 text-2xl font-semibold text-[#1c1b18] sm:text-3xl">
              Psychometric Self-Analysis & Evidence Archive
            </h1>
          </div>
          <p className="max-w-md text-xs leading-relaxed text-[#524d44]">
            10 citation-backed instruments, reverse-keyed scoring, verbatim evidence
            quotes, and standalone HTML/PDF export. Scraping and credentials stay
            CLI-only.
          </p>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-6 sm:px-6 sm:py-8">
        {loadError && (
          <div className="mb-6 rounded-lg border border-[#8f2d24]/30 bg-[#fbecea] px-4 py-3 text-sm text-[#8f2d24]">
            {loadError}
          </div>
        )}

        <Tabs defaultValue="sample">
          <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
            <TabsList aria-label="Self-Analysis Studio Views">
              <TabsTab value="sample">Sample Report</TabsTab>
              <TabsTab value="quiz">Interactive Quiz ({banks.length || 10})</TabsTab>
              <TabsTab value="writing">Own-Writing Analysis</TabsTab>
            </TabsList>
          </div>

          <TabsPanel value="sample">
            {loading || !sample ? (
              <div className="rounded-xl border border-[#d8d0c2] bg-white p-8 text-center text-sm text-[#524d44]">
                Loading sample psychometric report...
              </div>
            ) : (
              <ReportView report={sample} />
            )}
          </TabsPanel>

          <TabsPanel value="quiz">
            <QuizStudio banks={banks} />
          </TabsPanel>

          <TabsPanel value="writing">
            <WritingStudio banks={banks} />
          </TabsPanel>
        </Tabs>
      </main>
    </div>
  );
}
