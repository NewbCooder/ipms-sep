/** "Doe, Jane" and "Jane Doe" give the same key (case and accents ignored). Mirrors the backend. */
export function nameKey(name: string | null | undefined): string {
  return (name ?? "")
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/,/g, " ")
    .split(/\s+/)
    .filter(Boolean)
    .sort()
    .join(" ");
}

export function isInventor(displayName: string, inventors: string[]): boolean {
  const key = nameKey(displayName);
  return key !== "" && inventors.some((n) => nameKey(n) === key);
}
