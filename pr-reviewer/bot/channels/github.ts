import { defaultGitHubAuth, githubChannel } from "@grok/agent-sdk/channels/github";

export default githubChannel({
  botName: "pr-reviewer",
  cursorAccount: true,
  onPullRequest: (_ctx, pr) => {
    if (pr.draft || pr.merged) return null;
    if (pr.action !== "opened" && pr.action !== "ready_for_review") return null;
    return {
      auth: defaultGitHubAuth(_ctx),
      context: [
        "Call read_pull_request, then call post_review_comments once.",
        "Put each finding on a path, side, and line from commentableLines.",
        "Do not approve the pull request and do not request changes.",
        "Each inline comment becomes a GitHub thread the author resolves by hand.",
      ],
    };
  },
  onComment: () => null,
});
