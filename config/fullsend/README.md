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
