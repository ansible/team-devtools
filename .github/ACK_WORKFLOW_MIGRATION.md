# ACK workflow migration

`ansible/team-devtools` was audited for AAP-103650. Its ACK event entry
point is `.github/workflows/ack-pr.yml`. The migration removes the privileged
PR trigger rather than requesting an event-policy exception.

## Checks and automation

- `ack-pr.yml` runs on `pull_request` with read-only contents and PR permissions.
  It does not receive inherited secrets, check out code, or write labels.
  Existing merge-group triggers are retained and complete without PR metadata.
- As in the Portal migration, an existing `breaking`, `chore`, `feat`, or `fix`
  label passes the check. A matching conventional title or breaking-change body
  also passes while the trusted follow-up applies its labels. This deliberately
  avoids waiting for a label-write event that GitHub's token does not retrigger.
- `ack-update.yml` listens for completed ACK runs. The shared implementation
  fetches the run and current PR through GitHub's API and matches repository,
  source workflow, branch, and head SHA. Closed, stale, and ambiguous PRs are
  skipped. Canceled or unrelated source runs cannot authorize writes.
- Only the trusted follow-up gets PR write permissions. It never checks out PR
  code, restores a PR cache, or reads PR artifacts. Labels use current API data.
- The optional `BOT_PAT` or `ANSIBUDDY_BOT_PAT` enables DevTools project enrollment
  and auto-merge for Dependabot, pre-commit.ci, and Renovate bot authors. Auto-merge
  requires the validated head SHA. Missing bot credentials skip those optional
  operations; label writes use the repository token.
- Existing push workflows remain responsible for release drafts. The previous
  ACK release-update step was unreachable with its configured PR event types.

Issue project enrollment moves from ACK to the trusted update workflow. Its issue
handler uses GitHub's trusted issue-event metadata and runs no issue-provided code.

## Coverage analysis boundary

The Sonar follow-up validates the completed source run through GitHub's API and
resolves PR identity by exact repository, branch, and SHA. It no longer accepts
a PR number from an artifact or runs a PR checkout helper from downloaded data.
Coverage artifacts come only from that run and are downloaded outside the source
checkout. The scanner reads allowlisted settings staged from the default branch,
uses pinned actions, and disables dependency/SCA execution for untrusted sources.
Checkout credentials are not persisted. Only analysis runs against PR source;
no PR build, dependency install, or script executes with the scanner token.
PR and same-repository push analysis remain supported. Custom post callers
also retain their scheduled, manual, release, and merge-group source events.

## Rollout and verification

1. Review and merge the shared team-devtools implementation and then the callers.
   Callers pin the shared implementation to a reviewed commit. A new trusted
   follow-up runs only after its definition exists on the default branch.
2. Smoke-test a same-repository PR and a fork PR. Verify conventional title edits,
   label additions/removals, and new commits rerun ACK, and labels are applied
   without 403 errors. Unclassified PRs must fail until classified.
3. Confirm the existing ACK required-check name and merge-queue behavior where
   configured. Verify stale runs cannot label or auto-merge a newer PR revision.
4. With the optional bot token configured in the existing `ack` environment,
   verify project enrollment and auto-merge for an eligible bot PR. Ordinary
   contributors must never become eligible through PR content.
5. Where Sonar is configured, verify source-commit analysis and coverage on a
   fork PR and a push to the default branch. Preserve required check names.
6. Record workflow-focused checks, CI results, and post-merge smoke results in
   AAP-103650. Local mocks do not establish that production permissions, secrets,
   or required-check settings are configured correctly.

Portal migrated independently in ansible-backstage-plugins PRs #971 and #1146.
It no longer calls the shared ACK workflow in that implementation.

[GitHub workflow-run security](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run)

## Shared interface compatibility

`ack-check.yml` is the new read-only reusable check. `ack.yml` remains a
workflow-call-only compatibility interface for consumers outside these 13 PRs.
It has no PR event trigger in this repository. Retaining that interface avoids
removing labeling, project enrollment, and bot automation for other teams while
they migrate their caller workflows. It is deprecated, not a policy exemption.

The wider inventory also includes ansible/ansible-content-actions,
ansible/ansible-sign, and pycontribs/subprocess-tee. API inspection on
2026-12-03 confirmed public ACK callers still using the privileged PR trigger;
they must be migrated separately. ansible/ansible-contributor-metrics returned
HTTP 404, so its status could not be verified. Code search
also found callers in other Ansible and community repositories. This change
does not claim those repositories have completed their migrations. Portal's
ansible-backstage-plugins migration uses its own replacement workflows.

The new `coverage.yml` interface contains the hardened Sonar processing and
optional source-commit check publisher. The original `finalize.yml` interface
is retained for external callers: changing its read-only permission contract
would reject their workflows. Migrated callers use the new pinned interface;
legacy consumers must adopt it separately.

## Review clarifications

The trusted ACK updater only authorizes writes for a successful source ACK run.
It re-fetches the source run and current PR from GitHub; failed/cancelled runs
cannot label, enroll a PR, or enable bot auto-merge. Both the new and legacy
bot auto-merge commands use `--match-head-commit` to reject a changed head.
The three inline classification blocks are kept in parity by a regression test.
The reusable check is named `ack check`, compatibility ACK is named
`ack compatibility`, and only the direct PR entry is named `ack`. Job IDs remain
unchanged. Reusable calls belong to the caller run; they do not create an
independent workflow-run completion with their own display name.

`workflow_call` preserves the caller's GitHub context and event payload. Call
`ack-update.yml` from a `workflow_run` caller whose source event is
`pull_request`; an ordinary PR or manual caller is intentionally ineligible for
privileged execution. The direct issue handler remains supported. Adding a
catch-all `workflow_call` authorization path would weaken this event boundary.

Extra-label rules are trusted caller configuration, but PR content is untrusted.
The updater accepts at most 20 rules and 60 string patterns, each at most 256
characters, in at most 64 KiB of JSON. All extra-pattern matching runs as fixed,
synchronous code with a 100 ms execution limit. Invalid or pathological patterns
fail before any label write. Pattern values are data, never JavaScript source.

`coverage-run.yml` connects this repository's completed `test` runs to the new
hardened coverage interface. The local reusable reference selects the same
trusted default-branch revision as the workflow-run caller. Neither PR numbers
nor checkout refs are read from coverage artifacts. The old reusable finalizer
and `pr_number` producer remain for external compatibility; this repository's
new analysis path does not consume them.

Coverage resolution fails when there is no unique open PR matching the source
run, or when the PR changes during the validation re-fetch. Stale/closed runs
therefore report failure without scanning or publishing a source-commit check.
This stricter result avoids relying on each caller's required-check settings
to distinguish a no-analysis wrapper run from completed analysis.

[Reusable workflow GitHub context](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations#github-context)

## Sonar privileged-checkout control review

CodeQL alert #66 was reviewed and dismissed as a false positive at commit
`1e3dcd5`. This is a scoped control review, not a general waiver for privileged
checkouts. The selected PR revision is static-analysis input; no PR build,
package manager, local action, or repository script executes with credentials.

- Source identity is fetched from the GitHub API and matched against the current
  PR repository, branch, and SHA. Checkout must match that exact SHA.
- Checkout credentials are not persisted. Coverage artifacts are downloaded
  outside the checkout and cannot supply PR identity or scanner configuration.
- Scanner properties are allowlisted from the default branch before checkout of
  PR source, then stored outside the workspace. An absolute `project.settings`
  argument overrides the PR properties file; host URL is fixed and SCA is off.
- The pinned Sonar action `d209202bc7d53ff1cc128f7f907dac145c9d6ae9` installs and
  verifies its scanner, then invokes that scanner. Its Maven/Gradle detection
  only emits warnings; it does not execute either build system. The Sonar token
  is supplied only to this scan step.
- The CodeQL high-severity query flags potential execution even when it finds no
  known poisonable step. The control review found no PR-controlled execution
  path in this workflow and pinned action. Trusted static analyzers processing
  hostile source remain the normal residual parser/supply-chain risk.

Reopen the security review if the action pin, executable-property allowlist,
post-checkout commands, or dependency/SCA behavior changes. Dismissal does not
replace live fork/Sonar permission and secret validation during rollout.

[Reviewed scanner entrypoint](https://github.com/SonarSource/sonarqube-scan-action/blob/d209202bc7d53ff1cc128f7f907dac145c9d6ae9/src/main/index.js)
[Reviewed scanner execution](https://github.com/SonarSource/sonarqube-scan-action/blob/d209202bc7d53ff1cc128f7f907dac145c9d6ae9/src/main/run-sonar-scanner.js)
[CodeQL high-severity checkout query](https://github.com/github/codeql/blob/main/actions/ql/src/Security/CWE-829/UntrustedCheckoutHigh.ql)

## External Python coverage discovery

Coverage artifacts remain outside the source checkout. After download, the
trusted follower enumerates Python coverage files and passes concrete absolute
filenames to the sensor, whose absolute-file fallback accepts existing files.
An absolute wildcard cannot use that fallback. Report paths must remain inside
the artifact directory and must not contain property/list separators.
Unit checks establish path generation and rejection behavior. A live
[scan](https://github.com/ansible/team-devtools/actions/runs/49475241280)
imported external Python reports for PR #555 and published 42.7% coverage
across 462 lines to cover. Consumers must re-pin after the shared fix merges.
The temporary manual smoke job was removed after recording the evidence.
