#!/usr/bin/env python3
"""Verify the frozen TT16b TBLEND source set and physical outputs."""

import argparse
import hashlib
import json
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "tt_submission"
TOP = "tt_um_openblastcore32_tt16"
EXPECTED_SOURCE_DIGEST = "1db39fd0b03c0d5b5a60ee8b15b84f9e89666ab68866646bc1059c29eff8b5b3"
EXPECTED_GDS_SHA256 = "230705923c77b09ecea55c5cebc58e5388398d3920b3e911d46696a26ce1ba05"
EXPECTED_SUBMISSION_SHA256 = {
    "pdk.json": "ce17ddee0d7971e8e6dd7399326ad86dfde273a5daa8f69efb9c617b181a913a",
    "resolved.json": "0cb7c00202301678bf1a2bfb6daa8936da6fe33dc57abb0da72f3480a843329a",
    "stats/metrics.csv": "3aa080f992a2fbf99f06f1bfbff08f9c228340c908d85f24c003f7e0db07e8c7",
    "stats/synthesis-stats.txt": "f97ad103a8e7d3c96c8b067ff487a3833bbf568b440a555ca1e27d43a1aa3d06",
    f"{TOP}.gds": "230705923c77b09ecea55c5cebc58e5388398d3920b3e911d46696a26ce1ba05",
    f"{TOP}.lef": "5f73a427ef350be0cf1c60f42e909078dae2fc4439ff9793a0d656a5ad61fd5d",
    f"{TOP}.max.spef": "3cfa8f3291822cf9f0777c2aa70f1ab65ca0fa2d7f855ceaa125e7e24e3462e2",
    f"{TOP}.min.spef": "f40a714a87e2e355b48a7a1aa7b38c487ebf4d30b786991fe827cf4c6d52bc21",
    f"{TOP}.nom.spef": "86e02062944f635bc090b4ec8ee4cd4230c7bc3687f238c9c53bb6bb53fc50d6",
    f"{TOP}.oas": "1071fe4382f7a3a670859f8075fecbc69771d72f90d02b18180582079f29159c",
    f"{TOP}.v": "a4d698059643c5682b344802d8751881d4bb1faaf680d3710b67507b1b52a18d",
}
MANIFEST_NAME = "release_manifest.json"
SUMS_NAME = "SHA256SUMS.txt"


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def source_inventory():
    project = yaml.safe_load((ROOT / "info.yaml").read_text(encoding="utf-8"))["project"]
    require(project["top_module"] == TOP, "Project top does not match the release top")
    declared = project["source_files"]
    require(len(declared) == len(set(declared)), "Duplicate source files in info.yaml")

    require("phase2_ps2.v" not in declared, "PS/2 source must not be included")
    all_sources = {path.name: path for path in (ROOT / "src").glob("*.v")}
    require(
        set(all_sources) == set(declared) | {"phase2_ps2.v"},
        "RTL source files differ from the expected inventory",
    )
    sources = {name: all_sources[name] for name in declared}
    require(
        (ROOT / "src" / "vendor" / "gamepad_pmod" / "LICENSE-2.0.txt").is_file(),
        "Missing Gamepad PMOD license",
    )
    hashes = {name: sha256(sources[name]) for name in sorted(sources)}
    digest = hashlib.sha256(
        json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()
    require(digest == EXPECTED_SOURCE_DIGEST, "Release RTL source digest mismatch")
    project_files = {
        ".github/workflows/docs.yaml": ROOT / ".github" / "workflows" / "docs.yaml",
        ".github/workflows/gds.yaml": ROOT / ".github" / "workflows" / "gds.yaml",
        ".gitignore": ROOT / ".gitignore",
        "LICENSE": ROOT / "LICENSE",
        "README.md": ROOT / "README.md",
        "docs/info.md": ROOT / "docs" / "info.md",
        "info.yaml": ROOT / "info.yaml",
        "scripts/verify_release.py": ROOT / "scripts" / "verify_release.py",
        "src/config.json": ROOT / "src" / "config.json",
        "src/vendor/gamepad_pmod/LICENSE-2.0.txt":
            ROOT / "src" / "vendor" / "gamepad_pmod" / "LICENSE-2.0.txt",
    }
    return hashes, digest, {
        name: sha256(path) for name, path in sorted(project_files.items())
    }


def package_inventory():
    gds_name = f"{TOP}.gds"
    require((PACKAGE / gds_name).is_file(), "Missing release GDS")
    require(sha256(PACKAGE / gds_name) == EXPECTED_GDS_SHA256, "Release GDS hash mismatch")

    required = {
        gds_name,
        f"{TOP}.oas",
        f"{TOP}.lef",
        f"{TOP}.v",
        f"{TOP}.min.spef",
        f"{TOP}.nom.spef",
        f"{TOP}.max.spef",
        "pdk.json",
        "resolved.json",
        "stats/metrics.csv",
        "stats/synthesis-stats.txt",
    }
    actual = {
        path.relative_to(PACKAGE).as_posix()
        for path in PACKAGE.rglob("*")
        if path.is_file() and path.name not in {MANIFEST_NAME, SUMS_NAME}
    }
    require(actual == required, "Submission package file inventory mismatch")
    require(not (PACKAGE / "commit_id.json").exists(), "Unexpected build provenance file")

    pdk = json.loads((PACKAGE / "pdk.json").read_text(encoding="utf-8"))
    require(pdk["PDK"] == "sky130A", "Unexpected PDK")
    require(
        pdk["PDK_VERSION"] == "8afc8346a57fe1ab7934ba5a6056ea8b43078e71",
        "Unexpected PDK revision",
    )
    hashes = {
        name: sha256(PACKAGE / name)
        for name in sorted(actual)
    }
    require(hashes == EXPECTED_SUBMISSION_SHA256, "Submission artifact hash mismatch")
    return hashes


def write_manifests(source_hashes, source_digest, project_hashes, package_hashes):
    manifest = {
        "release_top": TOP,
        "rtl_source_digest": source_digest,
        "rtl_source_sha256": source_hashes,
        "project_file_sha256": project_hashes,
        "submission_file_sha256": package_hashes,
    }
    manifest_path = PACKAGE / MANIFEST_NAME
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    files = sorted(
        path for path in PACKAGE.rglob("*")
        if path.is_file() and path.name != SUMS_NAME
    )
    sums = "".join(
        f"{sha256(path)}  ./{path.relative_to(PACKAGE).as_posix()}\n"
        for path in files
    )
    (PACKAGE / SUMS_NAME).write_text(sums, encoding="utf-8")


def verify_manifests(source_hashes, source_digest, project_hashes, package_hashes):
    manifest = json.loads((PACKAGE / MANIFEST_NAME).read_text(encoding="utf-8"))
    require(manifest["release_top"] == TOP, "Manifest release top mismatch")
    require(manifest["rtl_source_digest"] == source_digest, "Manifest source digest mismatch")
    require(manifest["rtl_source_sha256"] == source_hashes, "Manifest source hashes mismatch")
    require(
        manifest["project_file_sha256"] == project_hashes,
        "Manifest project file hashes mismatch",
    )
    require(
        manifest["submission_file_sha256"] == package_hashes,
        "Manifest submission file hashes mismatch",
    )

    expected_sums = {
        path.relative_to(PACKAGE).as_posix(): sha256(path)
        for path in PACKAGE.rglob("*")
        if path.is_file() and path.name != SUMS_NAME
    }
    recorded_sums = {}
    for line in (PACKAGE / SUMS_NAME).read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        require(name.startswith("./"), f"Invalid checksum path: {name}")
        recorded_sums[name[2:]] = digest
    require(recorded_sums == expected_sums, "Package checksum file mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write-manifest",
        action="store_true",
        help="write the package hash manifest and SHA256SUMS.txt",
    )
    args = parser.parse_args()

    source_hashes, source_digest, project_hashes = source_inventory()
    package_hashes = package_inventory()
    if args.write_manifest:
        write_manifests(source_hashes, source_digest, project_hashes, package_hashes)
    verify_manifests(source_hashes, source_digest, project_hashes, package_hashes)
    print("Release source and submission package hashes verified.")


if __name__ == "__main__":
    main()
