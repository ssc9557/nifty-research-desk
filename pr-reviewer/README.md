# pr-reviewer

This agent reviews a pull request on `ssc9557/nifty-research-desk` when the pull request is opened, or when a draft is marked ready. It posts one GitHub review. Each finding is an inline comment. You resolve those threads yourself on the pull request. The agent does not approve the pull request and does not request changes.

A second delivery for the same pull request does not post again.

## Deploy

Sign in, then deploy from this directory:

```bash
npx @grok/agent-sdk login
npx @grok/agent-sdk validate --dir .
npx @grok/agent-sdk deploy --dir . --cursor-events-repo ssc9557/nifty-research-desk
```

The repository must already be connected to Cursor. The first deploy prints an alias token once. Save it in a password manager.

Manage the agent at https://cursor.com/dashboard/deployed-agents.
