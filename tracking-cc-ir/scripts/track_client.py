#!/usr/bin/env python3
import argparse
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

PNG_SUFFIX = ".png"
SIGNATURE_HEADER = "X-Topo-Signature"
TIMESTAMP_HEADER = "X-Topo-Timestamp"
NONCE_HEADER = "X-Topo-Nonce"
CLIENT_HEADER = "X-Topo-Client"
DEFAULT_DIAMETER = 0.0
DEFAULT_TRACK_THRESH = 0.5
DEFAULT_DIV_THRESH = 0.08
DEFAULT_MIN_AREA = 3000
DEFAULT_W_TRACK = 0.4
DEFAULT_W_DIV_MORPH = 0.7
SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
DEFAULT_CONFIG_PATH = SKILL_ROOT / "skill_config.json"


def _bool_text(value: bool) -> str:
    return "true" if value else "false"


def _canonical_form_value(value: Any) -> str:
    if isinstance(value, bool):
        return _bool_text(value)
    if isinstance(value, float):
        return format(value, "g")
    return str(value)


def _build_signature_message(
    *,
    timestamp: str,
    nonce: str,
    params: dict[str, Any],
    files: dict[str, dict[str, Any]],
) -> str:
    lines = [
        "method:POST",
        "path:/track",
        f"timestamp:{timestamp}",
        f"nonce:{nonce}",
    ]
    for key in sorted(params):
        value = params[key]
        if value is None:
            continue
        lines.append(f"param:{key}={_canonical_form_value(value)}")
    for key in sorted(files):
        file_info = files[key]
        data = file_info.get("data")
        if not data:
            continue
        digest = hashlib.sha256(data).hexdigest()
        lines.append(f"file:{key}={file_info['filename']}:{digest}")
    return "\n".join(lines)


def _validate_png(file_path: str, field_name: str):
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"{field_name} 文件不存在: {file_path}")
    if path.suffix.lower() != PNG_SUFFIX:
        raise ValueError(
            f"{field_name} 只支持 PNG。Workbuddy 云端链路不支持 tif/tiff/npy: {file_path}"
        )


def _require_complete_pair(left: str | None, right: str | None, label: str):
    if bool(left) != bool(right):
        raise ValueError(f"{label} 必须同时提供 t0 和 t1。")


def _build_multipart_body(form_fields: dict[str, Any], files: dict[str, dict[str, Any]]):
    boundary = "----TopoInheritBoundary" + secrets.token_hex(16)
    body = bytearray()

    for key in sorted(files):
        file_info = files[key]
        data = file_info["data"]
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(
            (
                f'Content-Disposition: form-data; name="{key}"; '
                f'filename="{file_info["filename"]}"\r\n'
            ).encode("utf-8")
        )
        body.extend(b"Content-Type: image/png\r\n\r\n")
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


def _save_text(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _save_json(path: Path, payload: Any):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_skill_config() -> dict[str, Any]:
    if not DEFAULT_CONFIG_PATH.is_file():
        return {}
    try:
        data = json.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"无法解析 skill 配置文件: {DEFAULT_CONFIG_PATH}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"skill 配置文件必须是 JSON object: {DEFAULT_CONFIG_PATH}")
    return data


def _build_url(base_url: str, path: str) -> str:
    return base_url.rstrip("/") + path


def _probe_service_health(base_url: str, connect_timeout: int, client_name: str):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(
        url=_build_url(base_url, "/health"),
        headers={"Accept": "application/json", CLIENT_HEADER: client_name},
        method="GET",
    )
    try:
        with opener.open(request, timeout=connect_timeout) as response:
            if response.getcode() != 200:
                raise ValueError(f"服务健康检查返回异常状态码: {response.getcode()}")
            response.read()
    except urllib.error.HTTPError as exc:
        raise ConnectionError(f"服务健康检查失败，HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise ConnectionError(f"服务连接失败，请检查云端地址、端口或网络连通性: {exc}") from exc


def _save_artifacts(out_dir: Path, response_payload: dict[str, Any]) -> list[Path]:
    artifacts = response_payload.get("artifacts") or {}
    filenames = artifacts.get("filenames") or {}
    saved_paths: list[Path] = []

    report_name = filenames.get("report_json", "tracking.report.json")
    report_path = out_dir / report_name
    _save_json(report_path, response_payload)
    saved_paths.append(report_path)

    tracking_payload = artifacts.get("ce3label_tracking")
    if tracking_payload:
        tracking_name = filenames.get("tracking_json", "tracking.relations.json")
        tracking_path = out_dir / tracking_name
        _save_json(tracking_path, tracking_payload)
        saved_paths.append(tracking_path)

    annotations = artifacts.get("ce3label_annotations") or {}
    if annotations.get("source"):
        source_name = filenames.get("source_annotation_json", "source.json")
        source_path = out_dir / source_name
        _save_json(source_path, annotations["source"])
        saved_paths.append(source_path)
    if annotations.get("target"):
        target_name = filenames.get("target_annotation_json", "target.json")
        target_path = out_dir / target_name
        _save_json(target_path, annotations["target"])
        saved_paths.append(target_path)

    return saved_paths


def _build_compact_output(
    response_payload: dict[str, Any],
    *,
    out_path: str | None,
    out_dir: str | None,
    saved_paths: list[Path],
) -> dict[str, Any]:
    compact = {
        "success": bool(response_payload.get("success", False)),
    }
    if "error" in response_payload:
        compact["error"] = response_payload.get("error")
    if "summary" in response_payload:
        compact["summary"] = response_payload.get("summary")
    if "warnings" in response_payload:
        compact["warnings"] = response_payload.get("warnings")
    if out_path:
        compact["out_path"] = out_path
    if out_dir:
        compact["out_dir"] = out_dir
    if saved_paths:
        compact["saved_paths"] = [str(path) for path in saved_paths]
    return compact


def _parse_args() -> argparse.Namespace:
    skill_config = _load_skill_config()
    default_base_url = os.environ.get("TRACKING_CC_IR_BASE_URL") or skill_config.get(
        "base_url", "http://127.0.0.1:8765"
    )
    default_shared_secret = os.environ.get("TRACKING_CC_IR_SHARED_SECRET") or skill_config.get(
        "shared_secret", ""
    )
    default_client_name = os.environ.get("TRACKING_CC_IR_CLIENT_NAME") or skill_config.get(
        "client_name", "tracking-cc-ir-skill"
    )
    default_timeout = os.environ.get("TRACKING_CC_IR_TIMEOUT") or skill_config.get(
        "timeout", 600
    )
    default_connect_timeout = os.environ.get("TRACKING_CC_IR_CONNECT_TIMEOUT") or skill_config.get(
        "connect_timeout", 8
    )
    default_console_compact = skill_config.get("console_compact", True)

    parser = argparse.ArgumentParser(description="Call the TopoInherit tracking CC IR service.")
    parser.add_argument("--image-t0")
    parser.add_argument("--image-t1")
    parser.add_argument("--mask-t0")
    parser.add_argument("--mask-t1")
    parser.add_argument("--no-registration", action="store_true")
    parser.add_argument("--diameter", type=float)
    parser.add_argument("--track-thresh", type=float)
    parser.add_argument("--div-thresh", type=float)
    parser.add_argument("--min-area", type=int)
    parser.add_argument("--w-track", type=float)
    parser.add_argument("--w-div-morph", type=float)
    parser.add_argument("--out", help="Write the raw service response JSON to a file.")
    parser.add_argument("--out-dir", help="Write report and Ce3Label-compatible JSON artifacts to a directory.")
    parser.add_argument("--base-url", default=default_base_url)
    parser.add_argument(
        "--shared-secret",
        default=default_shared_secret,
        help="Shared secret used to sign the request. Defaults to env or skill_config.json.",
    )
    parser.add_argument("--client-name", default=default_client_name)
    parser.add_argument(
        "--connect-timeout",
        type=int,
        default=int(default_connect_timeout),
        help="Fast preflight timeout used for /health connectivity checks.",
    )
    parser.add_argument("--timeout", type=int, default=int(default_timeout), help="HTTP timeout in seconds.")
    parser.add_argument(
        "--full-json",
        action="store_true",
        help="Print the full response JSON to stdout instead of the compact summary output.",
    )
    parser.set_defaults(console_compact=bool(default_console_compact))
    return parser.parse_args()


def main() -> int:
    args = _parse_args()

    try:
        _require_complete_pair(args.image_t0, args.image_t1, "图片输入")
        _require_complete_pair(args.mask_t0, args.mask_t1, "掩码输入")

        if not ((args.image_t0 and args.image_t1) or (args.mask_t0 and args.mask_t1)):
            raise ValueError("至少提供一对图片或一对掩码。")

        _probe_service_health(args.base_url, args.connect_timeout, args.client_name)

        files: dict[str, dict[str, Any]] = {}
        for field_name, file_path in (
            ("image_t0", args.image_t0),
            ("image_t1", args.image_t1),
            ("mask_t0", args.mask_t0),
            ("mask_t1", args.mask_t1),
        ):
            if not file_path:
                continue
            _validate_png(file_path, field_name)
            path = Path(file_path)
            files[field_name] = {
                "filename": path.name,
                "data": path.read_bytes(),
            }

        form_fields = {
            "apply_registration": not args.no_registration,
            "diameter": args.diameter if args.diameter is not None else DEFAULT_DIAMETER,
            "track_thresh": args.track_thresh if args.track_thresh is not None else DEFAULT_TRACK_THRESH,
            "div_thresh": args.div_thresh if args.div_thresh is not None else DEFAULT_DIV_THRESH,
            "min_area": args.min_area if args.min_area is not None else DEFAULT_MIN_AREA,
            "w_track": args.w_track if args.w_track is not None else DEFAULT_W_TRACK,
            "w_div_morph": args.w_div_morph if args.w_div_morph is not None else DEFAULT_W_DIV_MORPH,
        }
        boundary, body = _build_multipart_body(form_fields, files)

        headers = {
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
            CLIENT_HEADER: args.client_name,
        }
        if args.shared_secret:
            timestamp = str(int(time.time()))
            nonce = secrets.token_hex(8)
            message = _build_signature_message(
                timestamp=timestamp,
                nonce=nonce,
                params=form_fields,
                files=files,
            )
            signature = hmac.new(
                args.shared_secret.encode("utf-8"),
                message.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            headers[TIMESTAMP_HEADER] = timestamp
            headers[NONCE_HEADER] = nonce
            headers[SIGNATURE_HEADER] = signature

        request = urllib.request.Request(
            url=_build_url(args.base_url, "/track"),
            data=body,
            headers=headers,
            method="POST",
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        status_code = 200
        try:
            with opener.open(request, timeout=args.timeout) as response:
                raw_text = response.read().decode("utf-8")
                status_code = response.getcode()
        except urllib.error.HTTPError as exc:
            status_code = exc.code
            raw_text = exc.read().decode("utf-8", errors="replace")

        if args.out:
            _save_text(Path(args.out), raw_text)

        parsed: dict[str, Any] | None = None
        try:
            parsed = json.loads(raw_text)
        except json.JSONDecodeError:
            parsed = None

        saved_paths: list[Path] = []
        if args.out_dir and parsed is not None:
            saved_paths = _save_artifacts(Path(args.out_dir), parsed)
            for path in saved_paths:
                print(f"[saved] {path}", file=sys.stderr)

        if parsed is not None and args.console_compact and not args.full_json:
            display_text = json.dumps(
                _build_compact_output(
                    parsed,
                    out_path=args.out,
                    out_dir=args.out_dir,
                    saved_paths=saved_paths,
                ),
                ensure_ascii=False,
            )
        else:
            display_text = raw_text

        sys.stdout.write(display_text)
        if display_text and not display_text.endswith("\n"):
            sys.stdout.write("\n")
        sys.stdout.flush()

        if parsed is None:
            print("ERROR: 服务返回的不是合法 JSON。", file=sys.stderr)
            return 3 if status_code < 400 else 2

        if not parsed.get("success", status_code < 400):
            error_text = parsed.get("error", f"HTTP {status_code}")
            print(f"ERROR: {error_text}", file=sys.stderr)
            return 2

        return 0
    except Exception as exc:
        error_payload = {"success": False, "error": str(exc)}
        sys.stdout.write(json.dumps(error_payload, ensure_ascii=False) + "\n")
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
