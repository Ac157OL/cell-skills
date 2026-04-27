# Tracking CC IR — Service API Reference

## Endpoint

```text
POST {BASE_URL}/track
```

Typical values:

- local: `http://127.0.0.1:8765`
- cloud: `http://117.50.183.153:8765`

The bundled client reads defaults from `{baseDir}/skill_config.json`, then allows environment variables and CLI flags to override them.
On Windows, `track.cmd` is the preferred entrypoint because it calls the Python client directly and avoids nested PowerShell stream noise. The PowerShell wrapper remains available when a `.ps1` entrypoint is required.

## Request content type

```text
multipart/form-data
```

## File fields

| Field | Required | Description |
|---|---|---|
| `image_t0` | conditional | PNG image at time 0 |
| `image_t1` | conditional | PNG image at time 1 |
| `mask_t0` | conditional | 16-bit grayscale PNG mask at time 0 |
| `mask_t1` | conditional | 16-bit grayscale PNG mask at time 1 |

At least one complete pair is required:

- image pair: `image_t0` + `image_t1`
- mask pair: `mask_t0` + `mask_t1`
- mixed mode: provide both pairs

TIFF, TIFF, and NPY uploads are rejected.

## Form fields

| Field | Type | Default | Description |
|---|---|---|---|
| `apply_registration` | bool | `true` | Whether to run image registration |
| `diameter` | float | `0.0` | Cellpose diameter hint |
| `track_thresh` | float | `0.5` | Tracking score threshold |
| `div_thresh` | float | `0.08` | Division score threshold |
| `min_area` | int | `3000` | Minimum cell area |
| `w_track` | float | `0.4` | Tracking feature weight |
| `w_div_morph` | float | `0.7` | Division morphology weight |

## Optional signing headers

When the server is configured with `TRACKING_SERVICE_SHARED_SECRET`, clients must send:

| Header | Description |
|---|---|
| `X-Topo-Timestamp` | Unix timestamp in seconds |
| `X-Topo-Nonce` | Client-generated random nonce |
| `X-Topo-Signature` | HMAC-SHA256 over canonical params and file digests |
| `X-Topo-Client` | Optional client name for logging |

The bundled client scripts build these headers automatically when a shared secret is available from:

1. `--shared-secret`
2. `TRACKING_CC_IR_SHARED_SECRET`
3. `tracking-cc-ir/skill_config.json`

## Client timeout

The bundled client uses the following timeout resolution order:

### Connect timeout

1. `--connect-timeout`
2. `TRACKING_CC_IR_CONNECT_TIMEOUT`
3. `tracking-cc-ir/skill_config.json`

The current skill config default is `8` seconds. This timeout is used only for a quick `/health` preflight probe so unreachable servers fail fast.

### Request timeout

1. `--timeout`
2. `TRACKING_CC_IR_TIMEOUT`
3. `tracking-cc-ir/skill_config.json`

The current skill config default is `1200` seconds for the main `/track` request. For cloud jobs, keep the effective main request timeout at or above `900` seconds unless the user explicitly asks for a shorter one.

## Console output behavior

By default, the Python client prints a compact JSON summary to stdout:

```json
{
  "success": true,
  "summary": {},
  "warnings": [],
  "out_dir": "C:\\WorkBuddy\\tracking_out",
  "saved_paths": []
}
```

This keeps long-running cloud jobs from flooding Workbuddy with a giant raw response payload. Use `--full-json` only when you explicitly need the complete response on stdout. The raw full response can always be saved with `--out`, and `--out-dir` still writes the report plus Ce3Label JSON artifacts locally.

## Success response

```json
{
  "success": true,
  "summary": {
    "generated_masks": false,
    "registration_requested": true,
    "registration_applied": true,
    "frame0_cells": 120,
    "frame1_cells": 118,
    "direct_track_count": 115,
    "final_track_count": 117,
    "division_count": 3,
    "inferred_track_count": 2
  },
  "tracks": [],
  "divisions": [],
  "warnings": [],
  "debug": {
    "conflict_logs": [],
    "registration_matrix": []
  },
  "artifacts": {
    "filenames": {
      "report_json": "A2_0808__to__A2_0809.report.json",
      "tracking_json": "A2_0808__to__A2_0809.tracking.json",
      "source_annotation_json": "A2_0808.json",
      "target_annotation_json": "A2_0809.json"
    },
    "ce3label_tracking": {
      "source_image": "A2_0808.png",
      "target_image": "A2_0809.png",
      "track_pairs": [],
      "division_pairs": [],
      "meta": {}
    },
    "ce3label_annotations": {
      "source": {
        "version": "5.5.0",
        "flags": {},
        "shapes": [],
        "imagePath": "A2_0808.png",
        "imageData": null,
        "imageHeight": 2160,
        "imageWidth": 3840
      },
      "target": {
        "version": "5.5.0",
        "flags": {},
        "shapes": [],
        "imagePath": "A2_0809.png",
        "imageData": null,
        "imageHeight": 2160,
        "imageWidth": 3840
      }
    }
  }
}
```

## Error response

```json
{
  "success": false,
  "error": "Description of what went wrong"
}
```

Common reasons:

- non-PNG upload
- mask is not single-channel integer PNG
- signature missing / expired / invalid
- missing required pair of files

## Client-side artifact saving

The bundled clients can save the returned JSON locally:

- `--out` writes the raw service response
- `--out-dir` writes:
  - report JSON
  - Ce3Label relation JSON
  - source LabelMe JSON
  - target LabelMe JSON

This keeps the save location on the Workbuddy machine even when the tracking service itself runs on a remote server.
