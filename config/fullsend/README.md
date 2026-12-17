# Fullsend for Ansible DevTools

The Fullsend configuration currently covers `ansible/vscode-ansible` and
`ansible/ansible-navigator`.

The [fleet template](repos.yaml.in) defines shared agent settings under
`defaults.config` and repository-specific settings under `github.repos`.

## GitHub Actions variables

Set these repository variables in `ansible/team-devtools`.

| Variable | Accepted values |
| --- | --- |
| `FULLSEND_GCP_REGION` | A Vertex AI region or `global` |
| `FULLSEND_INFERENCE_AUTH` | `vertex-wif` |
| `FULLSEND_CODER_MODEL` | A model ID prefixed with `anthropic-vertex/` or `google-vertex/` |
| `FULLSEND_REVIEW_MODEL` | Same format as the coder model |
| `FULLSEND_CODER_ENABLED` | `true` or `false` |
| `FULLSEND_REVIEW_ENABLED` | `true` or `false` |

Run **Validate Fullsend fleet configuration** to check the variable formats and
render a temporary manifest. The workflow leaves repository settings unchanged.
The fleet kill switch takes precedence over both agent switches.

## Check the configuration locally

Export the six variables above and run these read-only checks from the
repository root with Fullsend v0.59.0.

```sh
manifest="$(mktemp)"
python3 config/fullsend/render.py > "$manifest" && (
  fullsend repos status -f "$manifest"
  fullsend repos install -f "$manifest" --dry-run
)
rm -f "$manifest"
```

## Authorize commands

Call [Fullsend authorization](../../.github/workflows/fullsend-authorize.yml)
from an `issue_comment` workflow on the caller's default branch. Pin the
reusable workflow to a reviewed commit SHA. It needs read access to contents,
issues and pull requests. It never checks out a PR or starts an agent.

The workflow reads [policy.json](policy.json) from the current `main` commit
of `ansible/team-devtools` on each eligible command. Set `paused` to `true` to
stop new authorizations across the fleet. Each repository is matched by name
and numeric ID. Its `code`, `fix` and `review` switches control each role independently.
If the policy cannot be read or the branch moves during authorization, the
caller must skip dispatch. Changing policy does not cancel running jobs.

The caller must enable `FULLSEND_ENABLED` and set `FULLSEND_GCP_REGION`.
The following variables belong to the calling repository. Fullsend gives
the role's model variable precedence over the rendered manifest model.

| Command | Target | Local switch | Local model | Allowed mode |
| --- | --- | --- | --- | --- |
| `/fs-code` | Open issue | `FULLSEND_CODER_ENABLED` | `CODE_FULLSEND_MODEL` | `code` |
| `/fs-review` | Open PR targeting main | `FULLSEND_REVIEW_ENABLED` | `REVIEW_FULLSEND_MODEL` | `review` or `fork-comment` |
| `/fs-fix <instruction>` | Fullsend Coder PR targeting main | `FULLSEND_FIX_ENABLED` | `FIX_FULLSEND_MODEL` | `fix` |

Use a new top-level PR comment such as `/fs-fix Test the empty result case.`
Include the relevant review finding or CI error. Fix does not read inline
comments or CI logs. It can push to the same repository's `agent/` branch.
The labels `fullsend-no-fix` and `fs:fix:no-fix` block this command.

Only a maintainer or admin can request a run with a new, exact command.
Require a successful job and an exact `mode` match before dispatch. Skip
empty or unknown modes. Recheck `head_sha` before publishing a review.

Fork reviews also require `fork_comments`. Only route `fork-comment` to a
comment-only publisher that cannot approve or request changes. Skip this
mode if no such publisher is available. Never run fork code with privileges.
