export type DiffSide = "LEFT" | "RIGHT";

export type CommentableLine = {
  path: string;
  side: DiffSide;
  line: number;
  text: string;
};

export type ReviewComment = {
  path: string;
  side: DiffSide;
  line: number;
  body: string;
};

const HUNK = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/;

/** Lines a GitHub review thread can attach to. Additions use the new file. Deletions use the old file. */
export function commentableLines(path: string, patch: string | undefined): CommentableLine[] {
  if (!patch) return [];
  const lines: CommentableLine[] = [];
  let oldLine = 0;
  let newLine = 0;
  for (const raw of patch.split("\n")) {
    if (raw.startsWith("@@")) {
      const match = HUNK.exec(raw);
      if (!match) continue;
      oldLine = Number(match[1]);
      newLine = Number(match[2]);
      continue;
    }
    if (raw.startsWith("\\")) continue;
    if (raw.startsWith("+")) {
      lines.push({ path, side: "RIGHT", line: newLine, text: raw.slice(1) });
      newLine += 1;
      continue;
    }
    if (raw.startsWith("-")) {
      lines.push({ path, side: "LEFT", line: oldLine, text: raw.slice(1) });
      oldLine += 1;
      continue;
    }
    if (raw.startsWith(" ")) {
      oldLine += 1;
      newLine += 1;
    }
  }
  return lines;
}

export function keepValidComments(
  comments: ReviewComment[],
  allowed: CommentableLine[],
  max = 8,
): { kept: ReviewComment[]; dropped: { path: string; side: DiffSide; line: number; reason: string }[] } {
  const allowedKeys = new Set(allowed.map((line) => `${line.path}:${line.side}:${line.line}`));
  const kept: ReviewComment[] = [];
  const dropped: { path: string; side: DiffSide; line: number; reason: string }[] = [];
  for (const comment of comments) {
    const body = comment.body.trim();
    if (!body) {
      dropped.push({ path: comment.path, side: comment.side, line: comment.line, reason: "empty body" });
      continue;
    }
    if (!allowedKeys.has(`${comment.path}:${comment.side}:${comment.line}`)) {
      dropped.push({ path: comment.path, side: comment.side, line: comment.line, reason: "line is not in the diff" });
      continue;
    }
    if (kept.length >= max) {
      dropped.push({ path: comment.path, side: comment.side, line: comment.line, reason: "over the 8 comment cap" });
      continue;
    }
    kept.push({ ...comment, body });
  }
  return { kept, dropped };
}
