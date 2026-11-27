# Dependency inventory

Current audit supplement (2026-11-21): the runtime lock now selects **cryptography 50.0.2** and **Pillow 13.0.0**. The former `<50` / `<13` caps blocked published security fixes. The application uses RSA verification, AES-GCM and JPEG/PNG/WebP decoding, so their existing behavioral tests are rerun with the new versions. See the [cryptography changelog](https://cryptography.io/en/latest/changelog/#v50-0-0), [Pillow 13 release notes](https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html) and [audit results](../release-evidence/technical-audit-2026-11-21.md). No service, framework or runtime-major architectural change was made. The historical inventory below remains the source for original choices; current exact versions/hashes are in the lockfiles.

Recorded 2026-11-07. Exact dependency graphs are in `frontend/package-lock.json`
and `uv.lock`. Container references in Compose and Dockerfile use verified registry digests.
Local infrastructure has no production availability or security approval.

| Component | License / source |
| --- | --- |
| Python 3.13 | PSF, https://docs.python.org/3.13/license.html |
| Node 24 | MIT plus bundled notices, https://github.com/nodejs/node/blob/main/LICENSE |
| React, Vite, React Router, TanStack Query | MIT; installed npm package metadata |
| TypeScript | Apache-2.0; installed npm package metadata |
| ESLint, typescript-eslint, Prettier | MIT; installed npm package metadata |
| Django, DRF, Channels | BSD-3-Clause; distribution metadata |
| psycopg | LGPL-3.0; binary distribution also includes PostgreSQL notices |
| Kafka, confluent-kafka, OpenTelemetry, boto3 | Apache-2.0; upstream/distribution notices |
| PostgreSQL, pgvector | PostgreSQL license; https://github.com/pgvector/pgvector |
| Redis 8 | RSALv2 OR SSPLv1 OR AGPLv3; https://redis.io/legal/licenses/ |
| SeaweedFS community | Apache-2.0; https://github.com/seaweedfs/seaweedfs |
| Mailpit | MIT; https://github.com/axllent/mailpit |
| Ruff | MIT; distribution metadata |
| mypy | MIT; distribution metadata |

Redis remains an unmodified local infrastructure dependency. Production distribution
and license obligations require the release review; no commercial license is asserted.
Container operating-system packages carry their own notices and require image scanning.

## Local object storage

Use SeaweedFS mini with explicit credentials and private buckets. Both attempted MinIO
registries rejected anonymous image access. SeaweedFS preserves the planned S3 adapter
boundary. See https://github.com/seaweedfs/seaweedfs for its documented mini command.
Do not expose internal filer/admin interfaces or unauthenticated original objects.
Public derivative delivery is a later Marketplace responsibility.

## Frontend tooling advisory

ESLint 10 is the supported branch: https://eslint.org/version-support/.
Pin minimatch 11.0.1 via overrides for GHSA-g3hv-75wg-m249
(https://github.com/advisories/GHSA-g3hv-75wg-m249). Validate lint after updates.
The npm install audit reports zero vulnerabilities after this override.

## Service environments

Each service uses a separate environment/container because its application package is
named `kapo`. Never install all service packages into one environment. For example:

```powershell
uv sync --package kapo-identity --locked
uv run --package kapo-identity --locked python -c "import django; print(django.get_version())"
```

The root development group can be installed with `uv sync --only-group dev --locked`.
This replaces the active workspace environment; use dedicated environment paths when
running several services concurrently.
