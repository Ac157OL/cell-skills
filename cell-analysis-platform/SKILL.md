---
name: cell-analysis-platform
description: "Use this skill when the user wants Workbuddy to send a text question, optionally with two local PNG images and optional PNG masks, to the remote cell-analysis platform API, then return algorithm metrics when images are provided, retrieval status, and the final qwen3.6-plus report. Supports Linux and Windows entrypoints, local skill_config defaults, health preflight checks, compact stdout, and saved local artifacts."
metadata:
  openclaw:
    emoji: "🧪"
    requires:
      bins:
        - python3
    envOptional:
      - CELL_ANALYSIS_PLATFORM_BASE_URL
---

# Cell Analysis Platform Skill

Call the unified platform API exposed by `platform_api.py`.

This skill is the Workbuddy-facing entrypoint for the full pipeline:

- optionally upload `image_t0` and `image_t1`
- optionally upload `mask_t0` and `mask_t1`
- send the user question
- invoke the remote platform API
- receive algorithm output, retrieval output, and final report

It does not call the raw tracking service directly. The server platform API handles:

1. tracking algorithm invocation
2. knowledge-base retrieval
3. structured prompt assembly
4. final report generation

## Service overview

| Item | Default | Override |
|---|---|---|
| Base URL | `skill_config.json` -> `http://117.50.183.153:8000` | `--base-url URL` or `CELL_ANALYSIS_PLATFORM_BASE_URL` |
| Connect timeout | `skill_config.json` -> `8` seconds | `--connect-timeout SECONDS` or `CELL_ANALYSIS_PLATFORM_CONNECT_TIMEOUT` |
| Request timeout | `skill_config.json` -> `2400` seconds | `--timeout SECONDS` or `CELL_ANALYSIS_PLATFORM_TIMEOUT` |
| Linux helper | `{baseDir}/scripts/analyze.sh` | — |
| Windows helper | `{baseDir}/scripts/analyze.cmd` / `{baseDir}/scripts/analyze.ps1` | — |

Main endpoints:

```text
GET  {BASE_URL}/health
POST {BASE_URL}/api/cell-analysis
```

## Required inputs

- `--question`

Optional:

- `--image-t0`
- `--image-t1`

Additional optional:

- `--mask-t0`
- `--mask-t1`
- `--top-k`
- `--diameter`
- `--min-area`
- `--track-thresh`
- `--div-thresh`
- `--w-track`
- `--w-div-morph`
- `--no-registration`
- `--disable-llm-rerank`
- `--out`
- `--out-dir`
- `--full-json`

## Default Workbuddy behavior

When the user gives a short prompt such as "run the cloud cell analysis platform on these two frames and summarize the result", use these defaults unless explicitly overridden:

1. Treat the request as a real remote invocation.
2. On Windows, prefer `scripts/analyze.cmd`.
3. Use the cloud base URL from `skill_config.json` when the user does not provide another URL.
4. Keep `apply_registration=true` unless the user explicitly disables it.
5. Provide `--out-dir` if the caller did not specify one.
6. Do not print the full raw JSON into the chat unless the user explicitly asks for it.
7. Return a brief Chinese summary by default.
8. Keep the main timeout high enough for real cloud inference; the bundled default is `2400` seconds.

## Recommended workflow

1. Resolve absolute paths for input files.
2. Confirm every uploaded image or mask is `.png`.
3. If images are provided, require a complete `t0/t1` pair.
4. If masks are provided, require a complete `mask_t0/mask_t1` pair.
5. Choose the correct entrypoint:
   - Linux/macOS: `scripts/analyze.sh`
   - Windows preferred: `scripts/analyze.cmd`
   - Windows PowerShell fallback: `scripts/analyze.ps1`
6. If needed, edit `{baseDir}/skill_config.json` so `base_url` matches the deployed server platform API.
7. Use `--out-dir` when you want the full server response plus saved report files.
8. Surface `algorithm_result`, `retrieval_result.runtime`, `report_result.mode`, and the saved file paths to the user.

## Linux example

```bash
{baseDir}/scripts/analyze.sh \
  --question "请结合追踪结果和文献，分析该样本中的细胞分裂情况，并给出基于证据的解释。" \
  --image-t0 /abs/path/A2_0808.png \
  --image-t1 /abs/path/A2_0809.png \
  --out-dir /tmp/cell_analysis_result
```

## Text-only example

```bash
{baseDir}/scripts/analyze.sh \
  --question "请总结高温胁迫下与细胞分裂异常相关的文献证据，并给出后续实验建议。" \
  --out-dir /tmp/cell_analysis_text_only
```

## Windows example

```powershell
{baseDir}\scripts\analyze.cmd --image-t0 "C:\data\A2_0808.png" --image-t1 "C:\data\A2_0809.png" --question "请结合追踪结果和文献，分析该样本中的细胞分裂情况，并给出基于证据的解释。" --out-dir "C:\WorkBuddy\Claw\cell_analysis_out"
```

## Important flags

| Flag | Description |
|---|---|
| `--image-t0 PATH` | Optional PNG image at time 0 |
| `--image-t1 PATH` | Optional PNG image at time 1 |
| `--mask-t0 PATH` | Optional PNG mask at time 0 |
| `--mask-t1 PATH` | Optional PNG mask at time 1 |
| `--question TEXT` | User question for retrieval and report generation |
| `--top-k N` | Retrieval candidate count |
| `--no-registration` | Set `apply_registration=false` |
| `--disable-llm-rerank` | Force heuristic retrieval only |
| `--base-url URL` | Platform API base URL |
| `--connect-timeout SECONDS` | Fast `/health` preflight timeout |
| `--timeout SECONDS` | Main HTTP timeout |
| `--full-json` | Print full response JSON to stdout |
| `--out PATH` | Save full response JSON |
| `--out-dir DIR` | Save response JSON, report markdown, retrieval markdown, payload JSON, algorithm JSON |

## Response shape

The platform API returns:

```json
{
  "success": true,
  "task_type": "cell_analysis_pipeline",
  "algorithm_result": {},
  "retrieval_result": {},
  "report_result": {},
  "runtime": {},
  "payload": {}
}
```

The client prints a compact JSON summary by default. Use `--full-json` only when you need the complete response on stdout.

When no image pair is provided, the platform switches to `text_only` mode. In that mode the response still includes:

- `retrieval_result`
- `report_result`
- `payload`

but algorithm metrics are placeholders instead of real tracking outputs.

## Failure handling

- `success=false`: report the error directly.
- PNG validation errors: tell the user to convert files before retrying.
- `health` failure: tell the user the platform API is unreachable.
- `report_result.mode=template_fallback`: tell the user the server fell back to template mode.
- On Windows, prefer `analyze.cmd`; use `analyze.ps1` only when a PowerShell entrypoint is required.

## Additional reference

Read `references/api_reference.md` when you need the exact request and response field details.
