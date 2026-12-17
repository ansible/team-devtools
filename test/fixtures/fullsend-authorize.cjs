// Exercise the actual GitHub Script step using only in-memory API responses.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const AsyncFunction = Object.getPrototypeOf(async () => {}).constructor;
const run = new AsyncFunction(
  "github",
  "context",
  "core",
  "process",
  fs.readFileSync(0, "utf8"),
);
const sha = "a".repeat(40);
const repo = { owner: "ansible", repo: "vscode-ansible" };
const fleet = { owner: "ansible", repo: "team-devtools" };

function fixture(review = false) {
  const repository = {
    default_branch: "main",
    full_name: "ansible/vscode-ansible",
    id: 325286676,
    private: false,
  };
  const sender = { id: 7, login: "maintainer", type: "User" };
  const issue = {
    number: 42,
    state: "open",
    url: "https://api.github.com/repos/ansible/vscode-ansible/issues/42",
  };
  if (review) issue.pull_request = {};
  const comment = {
    body: review ? "/fs-review" : "/fs-code",
    created_at: "t1",
    id: 99,
    updated_at: "t1",
    user: sender,
  };
  return {
    access: { role_name: "maintain", user: { id: sender.id } },
    context: {
      eventName: "issue_comment",
      payload: { action: "created", comment, issue, repository, sender },
      repo,
    },
    current: { ...issue },
    env: {
      CODE_ENABLED: "true",
      CODE_MODEL: review ? "" : "anthropic-vertex/example",
      ENABLED: "true",
      GITHUB_ACTOR: sender.login,
      GITHUB_ACTOR_ID: String(sender.id),
      GITHUB_REF: "refs/heads/main",
      GITHUB_REPOSITORY: repository.full_name,
      GITHUB_REPOSITORY_ID: String(repository.id),
      GITHUB_RUN_ATTEMPT: "1",
      REGION: "global",
      REVIEW_ENABLED: "true",
      REVIEW_MODEL: review ? "google-vertex/example" : "",
    },
    live: { ...comment, issue_url: issue.url },
    policy: {
      paused: false,
      repositories: {
        [repository.full_name]: {
          code: true,
          fork_comments: false,
          id: repository.id,
          review: true,
        },
      },
      version: 1,
    },
    pr: {
      base: { ref: "main", repo: repository },
      head: { repo: { ...repository }, sha },
      state: "open",
    },
    tips: [sha, sha],
  };
}

async function check(input) {
  const outputs = {};
  const respond = (expected, data) => async (args) => {
    assert.deepEqual(args, { ...repo, ...expected });
    return { data };
  };
  const github = {
    rest: {
      git: {
        getRef: async (args) => {
          assert.deepEqual(args, {
            ...fleet,
            headers: { "cache-control": "no-cache" },
            ref: "heads/main",
          });
          return { data: { object: { sha: input.tips.shift() } } };
        },
      },
      issues: {
        get: respond({ issue_number: 42 }, input.current),
        getComment: respond({ comment_id: 99 }, input.live),
      },
      pulls: { get: respond({ pull_number: 42 }, input.pr) },
      repos: {
        getCollaboratorPermissionLevel: respond(
          { username: "maintainer" },
          input.access,
        ),
        getContent: async (args) => {
          assert.deepEqual(args, {
            ...fleet,
            path: "config/fullsend/policy.json",
            ref: sha,
          });
          if (!input.policy) throw new Error("unavailable policy");
          return {
            data: {
              content: Buffer.from(JSON.stringify(input.policy)).toString(
                "base64",
              ),
              encoding: "base64",
              type: "file",
            },
          };
        },
      },
    },
  };
  await run(
    github,
    input.context,
    {
      setOutput: (key, value) => {
        outputs[key] = value;
      },
    },
    { env: input.env },
  );
  return outputs;
}

test("only the requested role needs a model", async () => {
  assert.deepEqual(await check(fixture()), { mode: "code" });
  const review = fixture(true);
  review.access.role_name = "admin";
  assert.deepEqual(await check(review), { head_sha: sha, mode: "review" });
});

test("fork comments require explicit policy and a separate route", async () => {
  const input = fixture(true);
  input.pr.head.repo = { fork: true, id: 88, private: false };
  assert.deepEqual(await check(structuredClone(input)), {});
  input.policy.repositories["ansible/vscode-ansible"].fork_comments = true;
  assert.deepEqual(await check(input), { head_sha: sha, mode: "fork-comment" });
});

test("missing policy fails the job", async () => {
  const input = fixture();
  input.policy = null;
  await assert.rejects(check(input), /unavailable policy/);
});

for (const [name, patch] of Object.entries({
  "changed permission": { access: { role_name: "write", user: { id: 7 } } },
  "closed issue": { current: { state: "closed" } },
  "different account": { access: { role_name: "admin", user: { id: 8 } } },
  "issue became a PR": { current: { pull_request: {}, state: "open" } },
  "policy changed during check": { tips: [sha, "b".repeat(40)] },
})) {
  test(name, async () =>
    assert.deepEqual(await check({ ...fixture(), ...patch }), {}),
  );
}

for (const [field, value] of Object.entries({
  CODE_ENABLED: "false",
  CODE_MODEL: "",
  ENABLED: "false",
  GITHUB_ACTOR_ID: "8",
  GITHUB_REF: "refs/heads/topic",
  GITHUB_REPOSITORY_ID: "1",
  GITHUB_RUN_ATTEMPT: "2",
  REGION: "",
})) {
  test(`reject invalid ${field}`, async () => {
    const input = fixture();
    input.env[field] = value;
    assert.deepEqual(await check(input), {});
  });
}

// Each case changes one field in an otherwise eligible review.
for (const [field, value] of [
  ["policy.paused", true],
  ["policy.repositories", {}],
  ["policy.repositories.ansible/vscode-ansible.id", 9],
  ["policy.repositories.ansible/vscode-ansible.review", false],
  ["env.REVIEW_ENABLED", "false"],
  ["env.REVIEW_MODEL", ""],
  ["env.REVIEW_MODEL", "other/model"],
  ["context.payload.action", "edited"],
  ["context.payload.comment.created_at", "t0"],
  ["live.updated_at", "t2"],
  ["live.body", "/fs-code"],
  ["live.issue_url", "other"],
  ["context.payload.comment.body", "/fs-code"],
  ["context.payload.sender.type", "Bot"],
  ["pr.state", "closed"],
  ["pr.base.ref", "topic"],
  ["pr.head.repo", null],
  ["pr.head.sha", ""],
]) {
  test(`deny review when ${field} is ${JSON.stringify(value)}`, async () => {
    const input = fixture(true);
    const path = field.split(".");
    const key = path.pop();
    const parent = path.reduce((object, part) => object[part], input);
    parent[key] = value;
    assert.deepEqual(await check(input), {});
  });
}

function fixRequest() {
  const input = fixture(true);
  input.live.body = input.context.payload.comment.body =
    "/fs-fix Cover the empty result.\nRun tests.";
  input.policy.repositories["ansible/vscode-ansible"].fix = true;
  input.env.FIX_ENABLED = "true";
  input.env.FIX_MODEL = "anthropic-vertex/example";
  input.env.REVIEW_ENABLED = "false";
  input.pr.head.ref = "agent/42-empty-result";
  input.pr.user = {
    id: 278716306,
    login: "fullsend-ai-coder[bot]",
    type: "Bot",
  };
  input.pr.labels = [];
  return input;
}

test("maintainers and admins can fix a Coder PR independently of review", async () => {
  for (const role of ["maintain", "admin"]) {
    const input = fixRequest();
    input.access.role_name = role;
    assert.deepEqual(await check(input), { head_sha: sha, mode: "fix" });
  }
});

for (const [field, value] of [
  ["policy.repositories.ansible/vscode-ansible.fix", false],
  ["env.FIX_ENABLED", ""],
  ["env.FIX_MODEL", ""],
  ["env.ENABLED", "false"],
  ["access.role_name", "write"],
  ["context.payload.issue.pull_request", null],
  ["pr.head.ref", "main"],
  ["pr.user.type", "User"],
  ["pr.user.id", 42],
  ["pr.user.login", "other[bot]"],
  ["pr.labels", [{ name: "fullsend-no-fix" }]],
  ["pr.labels", [{ name: "fs:fix:no-fix" }]],
  ["pr.head.repo", { fork: true, id: 1234, private: false }],
]) {
  test(`deny fix when ${field} is ${JSON.stringify(value)}`, async () => {
    const input = fixRequest();
    input.policy.repositories["ansible/vscode-ansible"].fork_comments = true;
    const path = field.split(".");
    const key = path.pop();
    const parent = path.reduce((object, part) => object[part], input);
    parent[key] = value;
    assert.deepEqual(await check(input), {});
  });
}

test("require a bounded, explicit fix instruction", async () => {
  for (const body of [
    "/fs-fix",
    "/fs-fix   ",
    "/fs-fixes x",
    `/fs-fix ${"x".repeat(10001)}`,
  ]) {
    const input = fixRequest();
    input.live.body = input.context.payload.comment.body = body;
    assert.deepEqual(await check(input), {});
  }
});
