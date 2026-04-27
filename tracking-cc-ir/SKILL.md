---
name: tracking-cc-ir
description: "Use this skill when the user wants to send two PNG images or two PNG masks to the TopoInherit tracking service, either locally or on a remote server, retrieve tracking/division JSON, save Ce3Label-compatible artifacts, and return a concise user-facing summary. Supports Linux and Windows entrypoints, request signing, Workbuddy cloud calls, and CLIXML-safe PowerShell output."
metadata:
  openclaw:
    emoji: "🧬"
    requires:
      bins:
        - python3
    envOptional:
      - TRACKING_CC_IR_BASE_URL
      - TRACKING_CC_IR_SHARED_SECRET
---

# Tracking CC IR Skill

Call the TopoInherit tracking / division-inference service exposed by
`tracking_cc_ir_service.py`.

This skill is PNG-only and now supports:

- local or remote base URLs
- HMAC-style shared-secret signing
- Linux entrypoint: `scripts/track.sh`
- Windows entrypoints: `scripts/track.cmd` or `scripts/track.ps1`
- CLIXML-safe PowerShell output
- saving Ce3Label-compatible JSON artifacts
- local `skill_config.json` for base URL and shared-secret defaults
- compact stdout on Windows so long cloud calls do not flood Workbuddy with giant JSON payloads
- fast `/health` preflight checks so unreachable cloud endpoints fail quickly

## Service overview

| Item | Default | Override |
|---|---|---|
| Base URL | `skill_config.json` -> `http://127.0.0.1:8765` | `--base-url URL` or `TRACKING_CC_IR_BASE_URL` |
| Shared secret | `skill_config.json` | `--shared-secret SECRET` or `TRACKING_CC_IR_SHARED_SECRET` |
| Connect timeout | `skill_config.json` -> `8` seconds | `--connect-timeout SECONDS` or `TRACKING_CC_IR_CONNECT_TIMEOUT` |
| Request timeout | `skill_config.json` -> `1200` seconds | `--timeout SECONDS` or `TRACKING_CC_IR_TIMEOUT` |
| Linux helper | `{baseDir}/scripts/track.sh` | — |
| Windows helper | `{baseDir}/scripts/track.ps1` / `{baseDir}/scripts/track.cmd` | — |

For cloud deployment, a typical base URL is:

```text
http://117.50.183.153:8765
```

## Modes

| Mode | Required inputs | Notes |
|---|---|---|
| Mask mode | `--mask-t0`, `--mask-t1` | Use 16-bit grayscale PNG masks; pair with `--no-registration` if no images are present |
| Image mode | `--image-t0`, `--image-t1` | Use PNG images; server will segment first, then track |
| Mixed mode | all four file flags | Images are used for registration; masks are used for tracking |

## Recommended workflow

1. Resolve absolute paths for all files.
2. Confirm every uploaded file is `.png`.
3. Choose the correct entrypoint:
   - Linux/macOS: `scripts/track.sh`
   - Windows preferred: `scripts/track.cmd`
   - Windows PowerShell fallback: `scripts/track.ps1`
4. If needed, edit `{baseDir}/skill_config.json` so `base_url` and `shared_secret` match the deployed service.
5. Pass `--base-url` / `--shared-secret` only when you want to override the local skill config.
6. Use `--out-dir` when you want a full report plus Ce3Label-compatible JSON artifacts saved locally.
7. Surface `summary`, `warnings`, and saved file paths to the user.

## Default behavior for short Workbuddy prompts

When the user gives a short prompt such as "directly call the cloud TopoInherit service, upload these PNG files, and give a brief analysis", use these defaults unless the user explicitly overrides them:

1. Treat the request as a real remote invocation, not text-only analysis.
2. On Windows, prefer `scripts/track.cmd`. Use `scripts/track.ps1` only if a PowerShell-only entrypoint is required.
3. Default to the cloud base URL from `skill_config.json` when the user asks for the cloud service and does not provide another URL.
4. Keep `apply_registration=true` for image mode unless the user explicitly asks to disable registration.
5. Always provide `--out-dir` if the caller did not specify one. On Windows/Workbuddy, create a timestamped folder under the active Workbuddy workspace or result directory, for example `C:\Users\23370\WorkBuddy\<timestamp>\tracking_out`.
6. Do not print the full raw response JSON into the chat unless the user explicitly asks for it. Prefer the compact stdout summary and read the saved report file when more detail is needed.
7. Return a brief Chinese report by default. Keep it focused on:
   - 是否成功
   - frame0_cells
   - frame1_cells
   - final_track_count
   - division_count
   - warnings
   - 保存结果文件的路径
8. Use a main request timeout of at least `900` seconds for cloud jobs. The bundled skill config default is already `1200`, so do not lower it unless the user explicitly asks.

The bundled `skill_config.json` currently contains the agreed shared secret, so the signature headers will be generated automatically as long as the server uses the same `TRACKING_SERVICE_SHARED_SECRET`.

## Linux examples

```bash
{baseDir}/scripts/track.sh \
  --image-t0 /abs/path/A2_0808.png \
  --image-t1 /abs/path/A2_0809.png \
  --base-url http://117.50.183.153:8765 \
  --shared-secret "$TRACKING_CC_IR_SHARED_SECRET" \
  --out-dir /tmp/topoinherit_result

{baseDir}/scripts/track.sh \
  --mask-t0 /abs/path/t0_mask.png \
  --mask-t1 /abs/path/t1_mask.png \
  --no-registration \
  --out-dir /tmp/topoinherit_result
```

## Windows examples

```powershell
{baseDir}\scripts\track.cmd --image-t0 "C:\data\A2_0808.png" --image-t1 "C:\data\A2_0809.png" --base-url "http://117.50.183.153:8765" --out-dir "C:\WorkBuddy\Claw\tracking_out"

{baseDir}\scripts\track.ps1 `
  --mask-t0 "C:\data\t0_mask.png" `
  --mask-t1 "C:\data\t1_mask.png" `
  --no-registration `
  --out-dir "C:\WorkBuddy\Claw\tracking_out"
```

`track.cmd` now calls the Python client directly and is the cleanest Windows entrypoint for Workbuddy because it avoids nested PowerShell output streams. `track.ps1` remains available as a fallback wrapper; it writes only sparse wait heartbeats and replays the Python client's compact stdout by default. The Python client also performs a quick `/health` probe first, so disconnected cloud endpoints fail fast instead of burning the full request timeout.

## Important flags

| Flag | Description |
|---|---|
| `--image-t0 PATH` | Input PNG image at time 0 |
| `--image-t1 PATH` | Input PNG image at time 1 |
| `--mask-t0 PATH` | Precomputed 16-bit PNG mask at time 0 |
| `--mask-t1 PATH` | Precomputed 16-bit PNG mask at time 1 |
| `--no-registration` | Skip image registration |
| `--diameter PX` | Cellpose diameter hint |
| `--track-thresh FLOAT` | Tracking score threshold |
| `--div-thresh FLOAT` | Division score threshold |
| `--min-area PX2` | Minimum cell area |
| `--w-track FLOAT` | Tracking feature weight |
| `--w-div-morph FLOAT` | Division morphology weight |
| `--base-url URL` | Service base URL |
| `--shared-secret SECRET` | Request signing secret |
| `--connect-timeout SECONDS` | Fast preflight timeout for connectivity probing |
| `--timeout SECONDS` | HTTP timeout; defaults to `skill_config.json` |
| `--full-json` | Print the full raw response JSON to stdout instead of the compact summary |
| `--out PATH` | Save the raw service response JSON |
| `--out-dir DIR` | Save report JSON, tracking JSON, and Ce3Label annotation JSONs |

## Response shape

The service still returns the same core fields:

```json
{
  "success": true,
  "summary": {},
  "tracks": [],
  "divisions": [],
  "warnings": [],
  "debug": {}
}
```

It now also returns:

```json
{
  "artifacts": {
    "filenames": {},
    "ce3label_tracking": {},
    "ce3label_annotations": {
      "source": {},
      "target": {}
    }
  }
}
```

When `--out-dir` is used, the client saves:

- one full report JSON
- one Ce3Label tracking relation JSON
- two Ce3Label-compatible LabelMe annotation JSONs

## Failure handling

- `success=false`: report the `error` field directly.
- PNG-only validation errors: tell the user to convert files before retrying.
- Signature errors: tell the user to verify `TRACKING_CC_IR_SHARED_SECRET`.
- On Windows, prefer `track.cmd`; use `track.ps1` only when a PowerShell entrypoint is required. Do not call `track.sh`.
