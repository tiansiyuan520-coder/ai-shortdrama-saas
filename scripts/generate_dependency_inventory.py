"""Generate a reviewable inventory from actual installed dependency metadata."""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from urllib.parse import quote


def normalize_license(value: str | None) -> str:
    if not value:
        return "NOASSERTION"
    compact = " ".join(value.split())
    lower = compact.lower()
    if lower.startswith("mit license"):
        return "MIT"
    if "apache license" in lower and "version 2.0" in lower:
        return "Apache-2.0"
    if lower.startswith("bsd 3-clause"):
        return "BSD-3-Clause"
    if lower.startswith("bsd 2-clause"):
        return "BSD-2-Clause"
    if len(compact) > 180 or "\n" in value:
        return "NOASSERTION"
    return compact


def python_source(name: str, version: str, project_url: str | None) -> str:
    if project_url:
        first_url = next((part.strip() for part in project_url.split(",") if part.strip()), "")
        if first_url.startswith("http"):
            return first_url
    return f"https://pypi.org/project/{quote(name)}/{quote(version)}/"


def backend_packages() -> list[dict[str, str]]:
    packages = []
    for distribution in metadata.distributions():
        raw_name = distribution.metadata.get("Name")
        if not raw_name:
            continue
        name = raw_name
        version = distribution.version
        license_value = distribution.metadata.get("License-Expression")
        if not license_value:
            license_value = distribution.metadata.get("License")
        if not license_value:
            classifiers = distribution.metadata.get_all("Classifier") or []
            license_value = next(
                (
                    classifier.split(" :: ", 1)[1]
                    for classifier in classifiers
                    if classifier.startswith("License :: ")
                ),
                None,
            )
        project_url = distribution.metadata.get("Home-page")
        if not project_url:
            project_url = distribution.metadata.get("Project-URL")
        packages.append(
            {
                "name": name,
                "version": version,
                "license": normalize_license(license_value),
                "source": python_source(name, version, project_url),
                "ecosystem": "PyPI",
            }
        )
    return sorted(packages, key=lambda package: (package["name"].lower(), package["version"]))


def frontend_packages(license_groups: dict[str, object]) -> list[dict[str, str]]:
    packages: list[dict[str, str]] = []
    for group_license, entries in license_groups.items():
        if not isinstance(entries, list):
            continue
        for raw_entry in entries:
            if not isinstance(raw_entry, dict):
                continue
            name = raw_entry.get("name")
            versions = raw_entry.get("versions")
            if not isinstance(name, str) or not isinstance(versions, list):
                continue
            homepage = raw_entry.get("homepage")
            declared_license = raw_entry.get("license")
            for version in versions:
                if not isinstance(version, str):
                    continue
                source = (
                    homepage
                    if isinstance(homepage, str) and homepage.startswith("http")
                    else f"https://www.npmjs.com/package/{quote(name, safe='@/')}/v/{version}"
                )
                packages.append(
                    {
                        "name": name,
                        "version": version,
                        "license": normalize_license(
                            declared_license if isinstance(declared_license, str) else group_license
                        ),
                        "source": source,
                        "ecosystem": "npm",
                    }
                )
    return sorted(packages, key=lambda package: (package["name"].lower(), package["version"]))


def license_summary(packages: Iterable[dict[str, str]]) -> dict[str, int]:
    counts = Counter(package["license"] for package in packages)
    return dict(sorted(counts.items(), key=lambda item: item[0].lower()))


def read_lock_versions(lock_path: Path) -> dict[str, str]:
    data = tomllib.loads(lock_path.read_text(encoding="utf-8"))
    versions: dict[str, str] = {}
    for package in data.get("package", []):
        name = package.get("name")
        version = package.get("version")
        if isinstance(name, str) and isinstance(version, str):
            versions[name] = version
    return versions


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--frontend-licenses", type=Path, required=True)
    parser.add_argument("--backend-lock", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    license_groups = json.loads(args.frontend_licenses.read_text(encoding="utf-8"))
    if not isinstance(license_groups, dict):
        raise TypeError("pnpm license output must be an object")

    frontend = frontend_packages(license_groups)
    backend = backend_packages()
    lock_versions = read_lock_versions(args.backend_lock)
    backend_lock_verified = {
        package["name"]: lock_versions.get(package["name"]) == package["version"]
        for package in backend
        if package["name"] in lock_versions
    }

    generated_at = datetime.now(UTC).isoformat()
    common = {
        "generated_at": generated_at,
        "python": sys.version.split()[0],
        "notice": (
            "License strings come from installed package metadata. "
            "A NOASSERTION value requires manual review before commercial release."
        ),
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "frontend-inventory.json").write_text(
        json.dumps(
            {
                **common,
                "ecosystem": "npm",
                "package_count": len(frontend),
                "licenses": license_summary(frontend),
                "packages": frontend,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    (args.output_dir / "backend-inventory.json").write_text(
        json.dumps(
            {
                **common,
                "ecosystem": "PyPI",
                "package_count": len(backend),
                "licenses": license_summary(backend),
                "uv_lock_matches_installed_versions": backend_lock_verified,
                "packages": backend,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
