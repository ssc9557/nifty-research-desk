import { defineEval } from "@grok/agent-sdk/evals";

export default defineEval({
  tags: ["smoke"],
  description: "A bad added line produces one inline review comment and does not read GitHub.",
  async test(t) {
    await t.send(
      [
        "Review this pull request. The diff is already here. Do not call read_pull_request.",
        "File src/tax.ts added line 4, side RIGHT:",
        "+  return price * 1.18;",
        "The function argument is `amount`. `price` is not defined.",
        "Call post_review_comments once.",
        "Leave one comment on src/tax.ts line 4 side RIGHT that says price is not defined.",
        "Summary: the tax helper uses an undefined variable.",
      ].join("\n"),
    );
    t.succeeded();
    t.notCalledTool("read_pull_request");
    t.calledTool("post_review_comments", {
      input: {
        comments: [{ path: "src/tax.ts", side: "RIGHT", line: 4 }],
      },
    });
  },
});
