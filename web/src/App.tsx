import { Tabs, TabsList, TabsPanel, TabsTab } from "@ui-sdk/react/tabs";
import { useEffect, useState } from "react";
import { TargetArchive } from "./components/TargetArchive";
import { WritingStudio } from "./components/WritingStudio";
import type { BankSummary } from "./types";

export function App() {
  const [banks, setBanks] = useState<BankSummary[]>([]);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    fetch("/api/self/banks/")
      .then((res) => res.json())
      .then((data) => {
        setBanks(data.banks || []);
      })
      .catch(() => {
        setLoadError("Could not connect to the local PersonaliTree server.");
      });
  }, []);

  return (
    <div className="min-h-screen bg-[#f8f5ee] text-[#1c1b18]">
      <header className="border-b border-[#d8d0c2] bg-white/85 backdrop-blur-sm">
        <div className="mx-auto flex max-w-6xl flex-wrap items-baseline justify-between gap-4 px-4 py-5 sm:px-6">
          <div>
            <p className="text-xs font-semibold tracking-[0.14em] text-[#244e3a] uppercase">
              PersonaliTree
            </p>
            <h1 className="font-editorial mt-0.5 text-2xl font-semibold text-[#1c1b18] sm:text-3xl">
              Identity Tree & AI Psychometric Reports
            </h1>
          </div>
          <p className="max-w-md text-xs leading-relaxed text-[#524d44]">
            Inspect real CLI target discovery trees and AI-answered personality tests
            across 10 psychometric frameworks, or run ephemeral AI analysis on pasted
            text. Scraping stays CLI-only.
          </p>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
        {loadError && (
          <div className="mb-6 rounded-lg border border-[#8f2d24]/30 bg-[#fbecea] px-4 py-3 text-sm text-[#8f2d24]">
            {loadError}
          </div>
        )}

        <Tabs defaultValue="targets">
          <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
            <TabsList aria-label="PersonaliTree Views">
              <TabsTab value="targets">Target Reports</TabsTab>
              <TabsTab value="writing">
                AI Text Analyzer ({banks.length || 10} tests)
              </TabsTab>
            </TabsList>
          </div>

          <TabsPanel value="targets">
            <TargetArchive />
          </TabsPanel>

          <TabsPanel value="writing">
            <WritingStudio banks={banks} />
          </TabsPanel>
        </Tabs>
      </main>
    </div>
  );
}
