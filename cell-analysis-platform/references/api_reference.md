# Cell Analysis Platform API Reference

## Endpoint

```text
POST {BASE_URL}/api/cell-analysis
```

Typical cloud base URL:

```text
http://117.50.183.153:8000
```

Health endpoint:

```text
GET {BASE_URL}/health
```

## Request content type

```text
multipart/form-data
```

## Required fields

| Field | Type | Description |
|---|---|---|
| `image_t0` | file | Optional PNG image at time 0 |
| `image_t1` | file | Optional PNG image at time 1 |
| `question` | text | User question for retrieval and report generation |

## Optional fields

| Field | Type | Default |
|---|---|---|
| `mask_t0` | file | none |
| `mask_t1` | file | none |
| `top_k` | int | `5` |
| `diameter` | float | `0.0` |
| `min_area` | int | `3000` |
| `track_thresh` | float | `0.5` |
| `div_thresh` | float | `0.08` |
| `w_track` | float | `0.4` |
| `w_div_morph` | float | `0.7` |
| `apply_registration` | bool | `true` |
| `disable_llm_rerank` | bool | `false` |

## Success response

```json
{
  "success": true,
  "task_type": "cell_analysis_pipeline",
  "algorithm_result": {
    "frame0_cell_count": 376,
    "frame1_cell_count": 294,
    "track_count": 250,
    "division_event_count": 13,
    "confidence": 0.9,
    "summary": "..."
  },
  "retrieval_result": {
    "runtime": {
      "mode": "heuristic_only",
      "warning": null
    },
    "results": []
  },
  "report_result": {
    "mode": "llm",
    "model": "qwen3.6-plus",
    "warning": null,
    "report_markdown": "..."
  },
  "runtime": {
    "algorithm_mode": "tracking_http",
    "retrieval_mode": "heuristic_only",
    "report_mode": "llm"
  },
  "payload": {}
}
```

## Text-only mode

If `question` is provided without an image pair, the server enters `text_only` mode.

In that mode:

- no tracking algorithm is invoked
- retrieval and report generation still run normally
- `algorithm_result.algorithm_runtime.mode = "text_only"`
- metric fields such as `track_count` and `division_event_count` are returned as `0`

## Compact client stdout

By default, the bundled client prints a compact JSON summary:

```json
{
  "success": true,
  "summary": {
    "frame0_cell_count": 376,
    "frame1_cell_count": 294,
    "track_count": 250,
    "division_event_count": 13,
    "retrieval_mode": "heuristic_only",
    "report_mode": "llm",
    "report_model": "qwen3.6-plus"
  },
  "saved_paths": []
}
```

Use `--full-json` when you need the complete server response on stdout.
