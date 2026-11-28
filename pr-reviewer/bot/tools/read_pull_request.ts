import { parseGitHubPrContinuationKey } from "@grok/agent-sdk/channels/github";
import { defineTool } from "@grok/agent-sdk/tools";
import { z } from "zod/v4";
import { commentableLines } from "../lib/diff.js";

const LINE_CAP = 200;

export default defineTool({
  description: "Read the pull request this session is pinned to, including lines a review thread can use.",
  execution: "server",
  effect: "read",
  inputSchema: z.object({}),
  async execute(_input, ctx) {
    const ref = parseGitHubPrContinuationKey(ctx.session.continuationKey ?? "");
    if (ref === undefined) {
      return { ok: false, reason: "no pull request session" };
    }
    const octokit = await ctx.host.github.getOctokit();
    const { data: pr } = await octokit.rest.pulls.get({
      owner: ref.owner,
      repo: ref.repo,
      pull_number: ref.number,
    });
    const { data: files } = await octokit.rest.pulls.listFiles({
      owner: ref.owner,
      repo: ref.repo,
      pull_number: ref.number,
      per_page: 100,
    });
    let remaining = LINE_CAP;
    const described = files.map((file) => {
      const lines = commentableLines(file.filename, file.patch).slice(0, remaining);
      remaining -= lines.length;
      return {
        path: file.filename,
        status: file.status,
        additions: file.additions,
        deletions: file.deletions,
        patchMissing: file.patch == null,
        commentableLines: lines.map((line) => ({
          side: line.side,
          line: line.line,
          text: line.text.slice(0, 240),
        })),
      };
    });
    return {
      ok: true,
      title: pr.title,
      url: pr.html_url,
      draft: pr.draft ?? false,
      headSha: pr.head.sha,
      baseRef: pr.base.ref,
      body: (pr.body ?? "").slice(0, 4000),
      files: described,
    };
  },
});
