# Fullsend for Ansible DevTools

The Fullsend configuration currently covers `ansible/vscode-ansible` and
`ansible/ansible-navigator`.

The [fleet manifest](repos.yaml) defines shared agent settings under
`defaults.config` and repository-specific settings under `github.repos`.

## Check the configuration

Run these read-only commands from the repository root with Fullsend v0.59.0.

```sh
fullsend repos status -f config/fullsend/repos.yaml
fullsend repos install -f config/fullsend/repos.yaml --dry-run
```
