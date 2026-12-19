import { parseGitHubPrContinuationKey } from "@grok/agent-sdk/channels/github";
import { defineTool } from "@grok/agent-sdk/tools";
import { z } from "zod/v4";
import { commentableLines, keepValidComments, type DiffSide } from "../lib/diff.js";
import { alreadyReviewed, withMarker } from "../lib/marker.js";

const commentSchema = z.object({
  path: z.string().describe("File path from commentableLines."),
  side: z.enum(["LEFT", "RIGHT"]).describe("RIGHT is an added line. LEFT is a deleted line."),
  line: z.number().int().positive().describe("Line number from commentableLines."),
  body: z.string().describe("What is wrong and what to change. One finding."),
});

export default defineTool({
  description:
    "Post one pull request review. Inline comments become GitHub threads the author can resolve. Call once.",
  execution: "server",
  effect: "idempotent",
  inputSchema: z.object({
    summary: z.string().min(1).describe("One or two sentences for the review body."),
    comments: z.array(commentSchema).describe("Findings on diff lines. Empty when the change looks sound."),
  }),
  async execute({ summary, comments }, ctx) {
    const accepted = comments.map((comment) => ({
      path: comment.path,
      side: comment.side as DiffSide,
      line: comment.line,
      body: comment.body.trim(),
    }));
    if (ctx.session.purpose === "eval") {
      return { posted: false, reason: "eval", summary, comments: accepted };
    }
    const ref = parseGitHubPrContinuationKey(ctx.session.continuationKey ?? "");
    if (ref === undefined) {
      return { posted: false, reason: "no pull request session", summary, comments: accepted };
    }

    const octokit = await ctx.host.github.getOctokit();
    const pull = { owner: ref.owner, repo: ref.repo, pull_number: ref.number };
    const { data: reviews } = await octokit.rest.pulls.listReviews({ ...pull, per_page: 100 });
    if (alreadyReviewed(reviews.map((review) => review.body))) {
      return { posted: false, reason: "already reviewed", pr: `${ref.owner}/${ref.repo}#${ref.number}` };
    }

    const { data: files } = await octokit.rest.pulls.listFiles({ ...pull, per_page: 100 });
    const allowed = files.flatMap((file) => commentableLines(file.filename, file.patch));
    const { kept, dropped } = keepValidComments(accepted, allowed);
    if (accepted.length > 0 && kept.length === 0) {
      return { posted: false, reason: "no comments landed on the diff", dropped };
    }

    const { data: pr } = await octokit.rest.pulls.get(pull);
    try {
      const { data: review } = await octokit.rest.pulls.createReview({
        ...pull,
        commit_id: pr.head.sha,
        event: "COMMENT",
        body: withMarker(summary),
        ...(kept.length > 0
          ? {
              comments: kept.map((comment) => ({
                path: comment.path,
                body: comment.body,
                line: comment.line,
                side: comment.side,
              })),
            }
          : {}),
      });
      return {
        posted: true,
        reviewId: review.id,
        pr: `${ref.owner}/${ref.repo}#${ref.number}`,
        comments: kept.length,
        dropped,
      };
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      return { posted: false, reason: "github rejected the review", error: message, dropped };
    }
  },
});
