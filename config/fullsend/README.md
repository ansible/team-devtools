# Fullsend for Ansible DevTools

DevTools maintainers use `repos.yaml` to manage Fullsend across Ansible
DevTools projects. The manifest defines shared agent settings and lists
each participating repository. The first two entries are
`ansible/vscode-ansible` and `ansible/ansible-navigator`.

## Add a repository

1. Add the repository by its full GitHub name under `github.repos`.
2. Inherit the shared defaults and specify only the settings unique to that
   project. For example, the VS Code review publisher is specific to
   `ansible/vscode-ansible`.
3. Preview the changes and submit the manifest update for review.

Agents are disabled by default. Merging a manifest change does not update
installed workflows. Maintainers apply the reviewed configuration separately
and enable agents for each repository as it is onboarded.

## Preview changes

Run these read-only checks from the repository root with Fullsend v0.59.0.

```sh
fullsend repos status -f config/fullsend/repos.yaml
fullsend repos install -f config/fullsend/repos.yaml --dry-run
```

Compare the proposed workflows and variables with the existing installation.
Keep intentional project-specific settings when adopting a repository.

## Repository requirements

- Keep a small `issue_comment` workflow in each repository so it can receive
  commands. Restrict commands to maintainers and administrators.
- Configure cloud access for each repository and select models through
  GitHub Actions variables. Verify each role has a model before enabling it.
- Verify review publishing, local pause controls and project-specific tests.
