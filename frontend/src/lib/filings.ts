import type { Patent } from "../api/types";

/** First filing first, then the subsequent filings in filing order. */
export function orderedFilings(patents: Patent[]): Patent[] {
  return [...patents].sort(
    (a, b) =>
      Number(a.filing_role !== "first") - Number(b.filing_role !== "first") ||
      (a.filing_date ?? "9999").localeCompare(b.filing_date ?? "9999") ||
      a.id - b.id,
  );
}
