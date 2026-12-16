# Fullsend pilot

This inventory stages VS Code Ansible first and Ansible Navigator second.
All agents are disabled in the proposed configuration. The inventory has no
effect on installed workflows until applied. Run read-only checks from the
root of this repository with Fullsend v0.59.0.

```sh
fullsend repos status -f config/fullsend/repos.yaml
fullsend repos install -f config/fullsend/repos.yaml --dry-run
```

Check the proposed workflow and variable changes before adopting an existing
installation. A difference from the standard template can be intentional.
Keep manual commands restricted to maintainers and administrators. Keep
model selection in Actions variables and confirm each requested role has
a model before dispatch. Verify the publisher and its tests for each target.
The VS Code publisher refers to its own repository and must stay scoped to it.

Use the inventory for reviewed configuration changes. Leave a small
`issue_comment` workflow in each repository to receive local commands.
Preserve each caller's identity, local pause controls and project-specific
test instructions. Grant cloud access separately for each target.
