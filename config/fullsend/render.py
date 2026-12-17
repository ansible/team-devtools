#!/usr/bin/env python3
"""Render the Fullsend fleet manifest from validated GitHub Actions variables."""

import os
import re
import sys
from pathlib import Path
from string import Template


MODEL = r"(?:anthropic-vertex|google-vertex)/[a-zA-Z0-9][a-zA-Z0-9._@-]*"
RULES = {
    "FULLSEND_INFERENCE_AUTH": "vertex-wif",
    "FULLSEND_GCP_REGION": r"global|[a-z]+-[a-z]+[0-9]+",
    "FULLSEND_CODER_MODEL": MODEL,
    "FULLSEND_REVIEW_MODEL": MODEL,
    "FULLSEND_CODER_ENABLED": "true|false",
    "FULLSEND_REVIEW_ENABLED": "true|false",
}


def main() -> None:
    """Reject missing or unsupported values before writing any YAML."""
    values = {}
    for name, pattern in RULES.items():
        value = os.environ.get(name, "")
        if not re.fullmatch(pattern, value):
            message = f"Missing or invalid GitHub variable {name}"
            raise SystemExit(message)
        values[name] = value
    template = Path(__file__).with_name("repos.yaml.in").read_text(encoding="utf-8")
    sys.stdout.write(Template(template).substitute(values))


if __name__ == "__main__":
    main()
