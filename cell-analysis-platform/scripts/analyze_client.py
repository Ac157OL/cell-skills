#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PNG_SUFFIX = ".png"
SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
DEFAULT_CONFIG_PATH = SKILL_ROOT / "skill_config.json"


def _load_json_config(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        return {}
    return json.loads(config_path.read_text(encoding="utf-8"))


def _bool_text(value: bool) -> str:
    return "true" if value else "false"


def _canonical_form_value(value: Any) -> str:
    if isinstance(value, bool):
        return _bool_text(value)
    if isinstance(value, float):
        return format(value, "g")
    return str(value)


def _validate_png(file_path: str, field_name: str) -> Path:
    path = Path(file_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"{field_name} file does not exist: {file_path}")
    if path.suffix.lower() != PNG_SUFFIX:
        raise ValueError(f"{field_name} only supports PNG uploads: {file_path}")
    return path


def _build_multipart_body(form_fields: dict[str, Any], files: dict[str, Path]) -> tuple[str, bytes]:
    boundary = "----CellAnalysisBoundary" + secrets.token_hex(16)
    body = bytearray()

    for key in sorted(files):
        path = files[key]
        data = path.read_bytes()
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(
            (
                f'Content-Disposition: form-data; name="{key}"; '
                f'filename="{path.name}"\r\n'
            ).encode("utf-8")
        )
        body.extend(f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"))
        body.extend(data)
        body.extend(b"\r\n")

    for key in sorted(form_fields):
        value = form_fields[key]
        if value is None:
            continue
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"))
        body.extend(_canonical_form_value(value).encode("utf-8"))
        body.extend(b"\r\n")

    body.extend(f"--{boundary}--\r\n".encode("utf-8"))
    return boundary, bytes(body)


def _save_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _save_json(path: Path, payload: Any) -> None:
    _save_text(path, json.dumps(payload, ensure_ascii=False, indent=2))


def _brief_summary(response_payload: dict[str, Any], saved_paths: list[str]) -> dict[str, Any]:
    algorithm_result = response_payload.get("algorithm_result", {}) or {}
    retrieval_result = response_payload.get("retrieval_result", {}) or {}
    report_result = response_payload.get("report_result", {}) or {}
    return {
        "success": bool(response_payload.get("success")),
        "summary": {
            "frame0_cell_count": algorithm_result.get("frame0_cell_count"),
            "frame1_cell_count": algorithm_result.get("frame1_cell_count"),
            "track_count": algorithm_result.get("track_count"),
            "division_event_count": algorithm_result.get("division_event_count"),
            "confidence": algorithm_result.get("confidence"),
            "retrieval_mode": (retrieval_result.get("runtime") or {}).get("mode"),
            "report_mode": report_result.get("mode"),
            "report_model": report_result.get("model"),
        },
        "saved_paths": saved_paths,
        "report_excerpt": (report_result.get("report_markdown") or "")[:400],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Call the remote cell analysis platform API.")
    parser.add_argument("--image-t0", help="Optional PNG image at time 0")
    parser.add_argument("--image-t1", help="Optional PNG image at time 1")
    parser.add_argument("--question", required=True, help="User question")
    parser.add_argument("--mask-t0", help="Optional PNG mask at time 0")
    parser.add_argument("--mask-t1", help="Optional PNG mask at time 1")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--diameter", type=float, default=0.0)
    parser.add_argument("--min-area", type=int, default=3000)
    parser.add_argument("--track-thresh", type=float, default=0.5)
    parser.add_argument("--div-thresh", type=float, default=0.08)
    parser.add_argument("--w-track", type=float, default=0.4)
    parser.add_argument("--w-div-morph", type=float, default=0.7)
    parser.add_argument("--no-registration", action="store_true")
    parser.add_argument("--disable-llm-rerank", action="store_true")
    parser.add_argument("--base-url", default="")
    parser.add_argument("--connect-timeout", type=float, default=None)
    parser.add_argument("--timeout", type=float, default=None)
    parser.add_argument("--full-json", action="store_true")
    parser.add_argument("--out", default="")
    parser.add_argument("--out-dir", default="")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config = _load_json_config(DEFAULT_CONFIG_PATH)

    base_url = (
        args.base_url
        or os.getenv("CELL_ANALYSIS_PLATFORM_BASE_URL")
        or config.get("base_url")
        or "http://127.0.0.1:8000"
    ).rstrip("/")
    connect_timeout = float(
        args.connect_timeout
        if args.connect_timeout is not None
        else os.getenv("CELL_ANALYSIS_PLATFORM_CONNECT_TIMEOUT")
        or config.get("connect_timeout")
        or 8
    )
    timeout = float(
        args.timeout
        if args.timeout is not None
        else os.getenv("CELL_ANALYSIS_PLATFORM_TIMEOUT")
        or config.get("timeout")
        or 2400
    )

    if bool(args.image_t0) != bool(args.image_t1):
        raise ValueError("image_t0 and image_t1 must be provided together")
    image_t0 = _validate_png(args.image_t0, "image_t0") if args.image_t0 else None
    image_t1 = _validate_png(args.image_t1, "image_t1") if args.image_t1 else None
    mask_t0 = _validate_png(args.mask_t0, "mask_t0") if args.mask_t0 else None
    mask_t1 = _validate_png(args.mask_t1, "mask_t1") if args.mask_t1 else None
    if bool(mask_t0) != bool(mask_t1):
        raise ValueError("mask_t0 and mask_t1 must be provided together")
    if not image_t0 and not image_t1 and (mask_t0 or mask_t1):
        raise ValueError("mask-only mode is not supported by this platform skill; provide an image pair or use text-only mode")

    health_url = f"{base_url}/health"
    try:
        with urllib.request.urlopen(health_url, timeout=connect_timeout) as response:
            if response.status != 200:
                raise RuntimeError(f"health probe failed: {response.status}")
    except Exception as exc:
        raise RuntimeError(f"platform health probe failed: {exc}") from exc

    form_fields = {
        "question": args.question,
        "top_k": args.top_k,
        "diameter": args.diameter,
        "min_area": args.min_area,
        "track_thresh": args.track_thresh,
        "div_thresh": args.div_thresh,
        "w_track": args.w_track,
        "w_div_morph": args.w_div_morph,
        "apply_registration": not args.no_registration,
        "disable_llm_rerank": args.disable_llm_rerank,
    }
    files: dict[str, Path] = {}
    if image_t0 and image_t1:
        files["image_t0"] = image_t0
        files["image_t1"] = image_t1
    if mask_t0 and mask_t1:
        files["mask_t0"] = mask_t0
        files["mask_t1"] = mask_t1

    boundary, body = _build_multipart_body(form_fields, files)
    request = urllib.request.Request(
        f"{base_url}/api/cell-analysis",
        data=body,
        method="POST",
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response_text = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"platform request failed: HTTP {exc.code}: {payload}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"platform request failed: {exc}") from exc

    response_payload = json.loads(response_text)
    saved_paths: list[str] = []

    if args.out:
        out_path = Path(args.out).expanduser().resolve()
        _save_json(out_path, response_payload)
        saved_paths.append(str(out_path))

    if args.out_dir:
        out_dir = Path(args.out_dir).expanduser().resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        response_path = out_dir / "response.json"
        report_path = out_dir / "report.md"
        retrieval_path = out_dir / "retrieval_result.json"
        payload_path = out_dir / "payload.json"
        algorithm_path = out_dir / "algorithm_result.json"

        _save_json(response_path, response_payload)
        _save_text(report_path, ((response_payload.get("report_result") or {}).get("report_markdown") or ""))
        _save_json(retrieval_path, response_payload.get("retrieval_result") or {})
        _save_json(payload_path, response_payload.get("payload") or {})
        _save_json(algorithm_path, response_payload.get("algorithm_result") or {})
        saved_paths.extend(
            [
                str(response_path),
                str(report_path),
                str(retrieval_path),
                str(payload_path),
                str(algorithm_path),
            ]
        )

    if args.full_json:
        json.dump(response_payload, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    else:
        json.dump(_brief_summary(response_payload, saved_paths), sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
