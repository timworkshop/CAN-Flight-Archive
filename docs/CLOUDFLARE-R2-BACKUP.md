# CAN-Flight-Archive Cloudflare R2 backup

This is an additive backup. It does not modify FR24 collection timing, collector code, GitHub Pages, or the rolling archive branch.

## Destination

- Bucket: \`personal-cloud-archive\`
- Prefix: \`05-project-backups/CAN-Flight-Archive/\`

## Backed-up content

- \`main/data/\`: complete raw FR24 API page responses and collection metadata.
- \`main/web-data/\`: compact normalized snapshots, latest pointer, and manifest.
- \`main/reports/\` and \`main/index.html\`: generated HTML reports and index.
- \`historical-rollback/rolling-archive/\`: durable arrival history from the independent \`rolling-24h-arrival-archive\` branch.
- \`historical-rollback/releases/\`: original compressed FR24 raw snapshot release assets.
- \`historical-rollback/actions-artifacts/\`: non-expired GitHub Actions artifacts whose names start with \`fr24-\`.
- \`metadata/\`: per-run backup manifests.
- \`versions/\`: previous versions of any object key that must be replaced.

JSON and HTML files are gzip-compressed on upload and stored with a \`.gz\` suffix. Existing \`.json.gz\` release assets and ZIP artifacts are not compressed a second time. SHA-256 is recorded in object metadata and the run manifest. Unchanged files are skipped. R2 objects are never deleted; old versions are preserved before replacement.

## One-time credentials setup

Create a dedicated Cloudflare R2 API token:
- Permission: **Object Read & Write**
- Scope: **Apply to specific buckets only** → \`personal-cloud-archive\`
- Suggested name: \`CAN-Flight-Archive GitHub backup\`

In GitHub, open **Settings → Secrets and variables → Actions → New repository secret** and add:

- \`CAN_ARCHIVE_R2_ACCESS_KEY_ID\`: the token's Access Key ID
- \`CAN_ARCHIVE_R2_SECRET_ACCESS_KEY\`: the token's Secret Access Key

Never put these credentials in repository files, workflow YAML, or chat.

## Run and verify

After saving both secrets, open **Actions → Backup CAN Flight Archive to Cloudflare R2 → Run workflow**. The first run is the initial full backup and may take some time because the repository contains several gigabytes of JSON data.

Subsequent successful runs are triggered after the existing FR24 collection workflow and the rolling 24-hour durable archive workflow. Only new or changed objects are uploaded. Existing schedules are not changed.

A successful run writes:
\`05-project-backups/CAN-Flight-Archive/metadata/latest-manifest.json\`.

## Restore

Download the required object from R2. Decompress objects ending in \`.gz\` with a standard gzip utility to recover the original file. Release assets retain their original \`.json.gz\` format and Actions artifacts retain their original ZIP format.
