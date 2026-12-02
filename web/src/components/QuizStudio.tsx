import {
  Select,
  SelectContent,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@ui-sdk/react/select";
import { useCallback, useEffect, useState } from "react";
import type { BankDetail, BankSummary, ReportPayload } from "../types";
import { ReportView } from "./ReportView";

interface QuizStudioProps {
  banks: BankSummary[];
}

const LIKERT_LABELS: Record<number, string> = {
  1: "Strongly Disagree",
  2: "Disagree",
  3: "Neutral",
  4: "Agree",
  5: "Strongly Agree",
};

export function QuizStudio({ banks }: QuizStudioProps) {
  const [selectedSlug, setSelectedSlug] = useState<string>("mini-ipip6-24");
  const [bank, setBank] = useState<BankDetail | null>(null);
  const [loadingBank, setLoadingBank] = useState(false);
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [report, setReport] = useState<ReportPayload | null>(null);

  useEffect(() => {
    let active = true;
    setLoadingBank(true);
    setError("");
    setReport(null);
    setAnswers({});
    setIndex(0);

    fetch(`/api/self/banks/${selectedSlug}/`)
      .then((res) => {
        if (!res.ok) {
          throw new Error("Could not load instrument bank");
        }
        return res.json() as Promise<BankDetail>;
      })
      .then((data) => {
        if (active) {
          setBank(data);
        }
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load bank");
        }
      })
      .finally(() => {
        if (active) {
          setLoadingBank(false);
        }
      });

    return () => {
      active = false;
    };
  }, [selectedSlug]);

  const currentItem = bank?.items[index] ?? null;
  const totalItems = bank?.items.length ?? 0;
  const answeredCount = Object.keys(answers).length;

  const chooseScore = useCallback(
    (score: number) => {
      if (!currentItem) {
        return;
      }
      setAnswers((prev) => ({ ...prev, [currentItem.id]: score }));
      if (index + 1 < totalItems) {
        setIndex((prev) => prev + 1);
      }
    },
    [currentItem, index, totalItems],
  );

  useEffect(() => {
    if (!currentItem || report) {
      return;
    }
    const low = currentItem.min_score ?? 1;
    const high = currentItem.max_score ?? 5;

    function onKeyDown(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.isContentEditable)
      ) {
        return;
      }
      const digit = Number(event.key);
      if (Number.isInteger(digit) && digit >= low && digit <= high) {
        event.preventDefault();
        chooseScore(digit);
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [currentItem, chooseScore, report]);

  async function handleSubmitQuiz() {
    if (!bank) {
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const res = await fetch("/api/self/quiz/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slug: bank.framework.slug, answers }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Could not score quiz");
      }
      setReport(data as ReportPayload);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scoring failed");
    } finally {
      setSubmitting(false);
    }
  }

  const selectItems = banks.map((item) => ({
    value: item.slug,
    label: `${item.name} (${item.item_count} items)`,
  }));

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-[#d8d0c2] bg-white p-5">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-[1fr_auto] md:items-end">
          <div>
            <Select
              value={selectedSlug}
              items={selectItems}
              onValueChange={(value) => {
                if (typeof value === "string" && value) {
                  setSelectedSlug(value);
                }
              }}
            >
              <SelectLabel className="mb-1.5 block text-xs font-semibold tracking-wide text-[#524d44] uppercase">
                Choose Instrument (Zero API Key Required)
              </SelectLabel>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {selectItems.map((item) => (
                  <SelectItem key={item.value} value={item.value}>
                    {item.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {report && (
            <button
              type="button"
              onClick={() => {
                setReport(null);
                setAnswers({});
                setIndex(0);
              }}
              className="cursor-pointer rounded-lg border border-[#d8d0c2] bg-[#f8f5ee] px-4 py-2.5 text-sm font-semibold text-[#1c1b18] transition hover:bg-[#efe9dc]"
            >
              Retake Instrument
            </button>
          )}
        </div>

        {bank?.framework.description && (
          <p className="mt-3 text-sm text-[#524d44]">{bank.framework.description}</p>
        )}
      </div>

      {error && (
        <div className="rounded-lg border border-[#8f2d24]/30 bg-[#fbecea] px-4 py-3 text-sm text-[#8f2d24]">
          {error}
        </div>
      )}

      {report ? (
        <ReportView report={report} />
      ) : loadingBank || !currentItem ? (
        <div className="rounded-xl border border-[#d8d0c2] bg-white p-8 text-center text-sm text-[#524d44]">
          Loading instrument items...
        </div>
      ) : (
        <div className="rounded-xl border border-[#d8d0c2] bg-white p-6 sm:p-8">
          <div className="mb-4 flex items-center justify-between text-xs font-semibold text-[#524d44]">
            <span>
              Item {index + 1} of {totalItems} ({currentItem.id})
            </span>
            <span>
              {answeredCount} answered | Press keys 1-5 for quick entry
            </span>
          </div>

          <div className="mb-6 h-1.5 overflow-hidden rounded-full bg-[#ece6da]">
            <div
              className="h-full rounded-full bg-[#244e3a] transition-all duration-200"
              style={{
                width: `${Math.round(((index + 1) / Math.max(1, totalItems)) * 100)}%`,
              }}
            />
          </div>

          <p className="font-editorial mb-6 text-xl leading-relaxed text-[#1c1b18] sm:text-2xl">
            {currentItem.text}
          </p>

          <div className="grid grid-cols-5 gap-2 sm:gap-3">
            {[1, 2, 3, 4, 5].map((value) => {
              const selected = answers[currentItem.id] === value;
              return (
                <button
                  key={value}
                  type="button"
                  onClick={() => chooseScore(value)}
                  className={
                    selected
                      ? "cursor-pointer rounded-lg border-2 border-[#244e3a] bg-[#244e3a] px-2 py-3 text-center text-white transition"
                      : "cursor-pointer rounded-lg border border-[#d8d0c2] bg-[#fbf8f2] px-2 py-3 text-center text-[#1c1b18] transition hover:border-[#244e3a] hover:bg-[#e6efe9]"
                  }
                >
                  <div className="text-lg font-bold">{value}</div>
                  <div className="mt-0.5 hidden text-[11px] opacity-90 sm:block">
                    {LIKERT_LABELS[value]}
                  </div>
                </button>
              );
            })}
          </div>

          <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-[#ece6da] pt-5">
            <div className="flex gap-2">
              <button
                type="button"
                disabled={index === 0}
                onClick={() => setIndex((prev) => Math.max(0, prev - 1))}
                className="cursor-pointer rounded-lg border border-[#d8d0c2] px-3.5 py-2 text-sm font-semibold text-[#1c1b18] disabled:cursor-not-allowed disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={index + 1 >= totalItems}
                onClick={() => setIndex((prev) => Math.min(totalItems - 1, prev + 1))}
                className="cursor-pointer rounded-lg border border-[#d8d0c2] px-3.5 py-2 text-sm font-semibold text-[#1c1b18] disabled:cursor-not-allowed disabled:opacity-40"
              >
                Next
              </button>
            </div>

            <button
              type="button"
              disabled={answeredCount === 0 || submitting}
              onClick={handleSubmitQuiz}
              className="cursor-pointer rounded-lg bg-[#244e3a] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-[#1b3d2d] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {submitting
                ? "Scoring..."
                : `Score Now (${answeredCount}/${totalItems} answered)`}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
