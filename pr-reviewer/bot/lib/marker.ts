export const REVIEW_MARKER = "<!-- pr-reviewer -->";

export function withMarker(summary: string): string {
  const text = summary.trim();
  if (text.includes(REVIEW_MARKER)) return text;
  return `${text}\n\n${REVIEW_MARKER}`;
}

export function alreadyReviewed(bodies: readonly (string | null | undefined)[]): boolean {
  return bodies.some((body) => (body ?? "").includes(REVIEW_MARKER));
}
