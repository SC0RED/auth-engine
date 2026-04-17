"""Check that backend runtime dependencies are present in the Lambda layer.

Compares pyproject.toml [project.dependencies] against the backend-layer
requirements.txt (fetched from GitHub or read from a local sibling directory).

Usage:
    uv run python scripts/check_layer_deps.py
    uv run python scripts/check_layer_deps.py --local ../backend-layer/requirements.txt

Exit codes:
    0 - All runtime dependencies are covered by the layer
    1 - Missing dependencies detected
"""

from __future__ import annotations

import argparse
import base64
import re
import subprocess
import sys
import tomllib
from pathlib import Path

# Packages that are only used by CDK/infra, not by Lambda runtime code.
# These do not need to be in the Lambda layer.
INFRA_ONLY_PACKAGES = frozenset(
    {
        "aws-cdk-lib",
        "constructs",
    }
)


def normalize_package_name(name: str) -> str:
    """Normalize a package name for comparison (PEP 503)."""
    return re.sub(r"[-_.]+", "-", name).lower().split("[")[0]


def parse_pyproject_deps(pyproject_path: Path) -> set[str]:
    """Extract runtime dependency names from pyproject.toml."""
    with open(pyproject_path, "rb") as file:
        data = tomllib.load(file)

    raw_deps = data["project"]["dependencies"]
    names: set[str] = set()
    for dep in raw_deps:
        # Extract package name before version specifier
        match = re.match(r"([a-zA-Z0-9_.-]+(?:\[[a-zA-Z0-9_,.-]+\])?)", dep)
        if match:
            name = normalize_package_name(match.group(1))
            if name not in INFRA_ONLY_PACKAGES:
                names.add(name)
    return names


def parse_requirements_deps(content: str) -> set[str]:
    """Extract package names from a requirements.txt content string."""
    names: set[str] = set()
    for raw_line in content.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"([a-zA-Z0-9_.-]+(?:\[[a-zA-Z0-9_,.-]+\])?)", stripped)
        if match:
            names.add(normalize_package_name(match.group(1)))
    return names


def fetch_layer_requirements_from_github() -> str:
    """Fetch requirements.txt from the backend-layer repo on GitHub."""
    result = subprocess.run(
        [
            "gh",
            "api",
            "repos/App/backend-layer/contents/requirements.txt",
            "--jq",
            ".content",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return base64.b64decode(result.stdout.strip()).decode()


def read_layer_requirements(local_path: str | None) -> str:
    """Read layer requirements from local file or GitHub."""
    if local_path:
        return Path(local_path).read_text()

    # Try local sibling directory first
    sibling_path = Path(__file__).parent.parent.parent / "backend-layer" / "requirements.txt"
    if sibling_path.exists():
        return sibling_path.read_text()

    # Fall back to GitHub API
    return fetch_layer_requirements_from_github()


def main() -> int:
    """Run the dependency check."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--local",
        help="Path to local backend-layer requirements.txt",
        default=None,
    )
    args = parser.parse_args()

    repo_root = Path(__file__).parent.parent
    pyproject_path = repo_root / "pyproject.toml"

    backend_deps = parse_pyproject_deps(pyproject_path)
    layer_content = read_layer_requirements(args.local)
    layer_deps = parse_requirements_deps(layer_content)

    missing = backend_deps - layer_deps
    if missing:
        print(f"ERROR: {len(missing)} runtime dependencies missing from Lambda layer:")
        for name in sorted(missing):
            print(f"  - {name}")
        print()
        print("Add these to backend-layer/requirements.txt, publish a new layer")
        print("version, and update the SSM parameter before deploying.")
        return 1

    print(f"OK: All {len(backend_deps)} runtime dependencies are in the layer.")
    extra = layer_deps - backend_deps
    if extra:
        print(f"  Layer also includes {len(extra)} extra packages: {', '.join(sorted(extra))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
