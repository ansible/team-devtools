// Run the actual inline workflow scripts against an in-memory GitHub API.
const fs = require("node:fs");
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const outputs = {};
const mutations = [];
const notices = [];
let failure;
const github = {
  paginate: async () => input.candidates || [input.pr],
  rest: {
    actions: { getWorkflowRun: async () => ({ data: input.run }) },
    issues: { addLabels: async (value) => mutations.push(value) },
    pulls: {
      get: async () => ({ data: input.fresh || input.pr }),
      list: () => {},
    },
    repos: { get: async () => ({ data: { default_branch: "main" } }) },
  },
};
const context = {
  eventName: input.eventName || "workflow_run",
  payload: input.payload || { workflow_run: { id: 12 } },
  repo: { owner: "ansible", repo: "example" },
};
const core = {
  info: (message) => notices.push(message),
  notice: (message) => notices.push(message),
  setFailed: (message) => {
    failure = message;
  },
  setOutput: (key, value) => {
    outputs[key] = value;
  },
};
Object.assign(process.env, input.env || {});
const AsyncFunction = Object.getPrototypeOf(async () => {}).constructor;
(async () => {
  try {
    await new AsyncFunction(
      "github",
      "context",
      "core",
      "require",
      input.script,
    )(github, context, core, require);
    console.log(JSON.stringify({ failure, mutations, notices, outputs }));
  } catch (error) {
    console.log(JSON.stringify({ error: error.message, mutations, outputs }));
  }
})();
