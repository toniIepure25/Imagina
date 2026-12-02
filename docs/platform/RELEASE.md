# Release provenance and SBOM

IMAGINA is a local prototype, not a certified product. These commands inventory dependencies and
produce a provenance record; they do not approve a release, establish identity, or prove that tests
passed.

## Generate the SBOM

```bash
python scripts/generate_sbom.py --output data/exports/imagina-sbom.cdx.json
```

The CycloneDX 1.5 document covers:

- every declared direct Python dependency in `backend/pyproject.toml`, with the installed version;
- every production package in `frontend/package-lock.json`, with the lockfile version and SHA-512
  integrity where present.

It excludes Python transitive dependencies (there is no Python lockfile), frontend development
packages, licences, vulnerability status, and build provenance. A missing declared Python dependency
makes generation fail rather than emit an incomplete inventory.

## Create and sign a manifest

```bash
# Optional: use an existing local Ed25519 key
python scripts/release_manifest.py create \
  --sbom data/exports/imagina-sbom.cdx.json \
  --output data/exports/imagina-release.json \
  --signing-key path/to/export-signing-key.pem

python scripts/release_manifest.py verify \
  data/exports/imagina-release.json \
  --sbom data/exports/imagina-sbom.cdx.json
```

The manifest records the project name/version, claim ceiling, git commit/branch/dirty state, Python
and platform versions, SBOM filename/serial/SHA-256/component count, and explicit limitations. It
does **not** claim that verification ran: `verification.quick_gate` is `not_run_by_this_script`.

A signature covers every field except `signature`. It proves integrity relative to the embedded
public key only. It is not a trusted timestamp, institutional identity, reproducible-build attestation,
or external registration. Without `--signing-key` the manifest is written unsigned, and `verify`
returns `valid: false` with `manifest is unsigned`.

## Before calling something a release

- Run `python scripts/verify.py --quick` and record the result separately.
- Review `docs/platform/REPORT.md` and `docs/ai/KNOWN_ISSUES.md`.
- Produce the SBOM and manifest from the exact tree being shipped.
- Keep the signing private key outside the repository; back it up if past signatures must remain
  verifiable.
- Treat passing local tests as engineering evidence, not scientific validation, clinical approval,
  or commercial readiness.
