"""Ethos Motion local video generation backend.
The user-facing identity is Ethos Motion (EM v1). The upstream checkpoint name is
kept only in the request payload and documentation because the local runtime
still needs the canonical model identifier.

The provider deliberately talks to an external local inference server instead
of importing a GPU stack into Ethos. The reference runtime is SGLang's
OpenAI-compatible ``/v1/videos`` API; any compatible local server can be used.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import requests

from agent.video_gen_provider import (
    DEFAULT_ASPECT_RATIO,
    DEFAULT_RESOLUTION,
    VideoGenProvider,
    error_response,
    save_bytes_video,
    success_response,
)

NAME = "ethos_motion_local"
DISPLAY_NAME = "Ethos Motion"
BRAND_CODE = "EM"
RELEASE = "v1"
UPSTREAM_MODEL = "MiniMaxAI/MiniMax-H3"
DEFAULT_BASE_URL = "http://127.0.0.1:30010/v1"
_DEFAULT_DURATION = 5
_MIN_DURATION = 4
_MAX_DURATION = 15
_DEFAULT_TIMEOUT = 1800


def _base_url() -> str:
    return os.environ.get("ETHOS_H3_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")


def _timeout(name: str, default: float) -> float:
    try:
        return max(0.1, float(os.environ.get(name, str(default))))
    except ValueError:
        return default


def _local_uri(value: str) -> str:
    """Return a server-readable URI without rewriting public URLs."""
    value = str(value or "").strip()
    if not value:
        return value
    parsed = urlparse(value)
    if parsed.scheme in {"http", "https", "file"}:
        return value
    return Path(value).expanduser().resolve().as_uri()


def _resolution(value: str) -> int:
    normalized = str(value or DEFAULT_RESOLUTION).strip().lower()
    if normalized in {"768p", "720p", "540p", "480p"}:
        return 768
    raise ValueError("Ethos Motion local currently supports 768p output; 2K requires the hosted regeneration stage")


def _duration(value: Optional[int]) -> int:
    if value is None:
        return _DEFAULT_DURATION
    return max(_MIN_DURATION, min(_MAX_DURATION, int(value)))


class EthosH3LocalProvider(VideoGenProvider):
    """Local Ethos-branded adapter for the H3 base video/audio runtime."""

    name = NAME
    display_name = DISPLAY_NAME

    def list_models(self) -> List[Dict[str, Any]]:
        return [{
            "id": f"{BRAND_CODE.lower()}-{RELEASE}",
            "display": f"{DISPLAY_NAME} {RELEASE}",
            "strengths": "Local 768p video with synchronized stereo audio",
        }]

    def capabilities(self) -> Dict[str, Any]:
        return {
            "modalities": ["text", "image"],
            "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"],
            "resolutions": ["768p"],
            "max_duration": _MAX_DURATION,
            "min_duration": _MIN_DURATION,
            "supports_audio": True,
            "supports_negative_prompt": False,
            "supports_seed": True,
            "supports_upscale": False,
            "max_reference_images": 0,
        }

    def get_setup_schema(self) -> Dict[str, Any]:
        return {
            "name": f"{DISPLAY_NAME} ({BRAND_CODE} {RELEASE})",
            "badge": "local",
            "tag": "Local video + synchronized audio; requires an Ethos Motion inference server",
            "env_vars": [{
                "key": "ETHOS_H3_BASE_URL",
                "prompt": "Ethos Motion local server URL",
                "default": DEFAULT_BASE_URL,
                "url": "https://docs.sglang.io/cookbook/diffusion/MiniMax/MiniMax-H3",
            }],
        }

    def is_available(self) -> bool:
        try:
            response = requests.get(f"{_base_url()}/health", timeout=_timeout("ETHOS_H3_HEALTH_TIMEOUT", 1.5))
            return response.ok
        except requests.RequestException:
            return False

    def runtime_status(self) -> Dict[str, Any]:
        """Return readiness without attempting installation or downloading weights."""
        from ethos_cli.web_routers.ethos_video_runtime import status

        return status()

    def generate(
        self,
        prompt: str,
        *,
        model: Optional[str] = None,
        image_url: Optional[str] = None,
        reference_image_urls: Optional[List[str]] = None,
        duration: Optional[int] = None,
        aspect_ratio: str = DEFAULT_ASPECT_RATIO,
        resolution: str = DEFAULT_RESOLUTION,
        negative_prompt: Optional[str] = None,
        audio: Optional[bool] = None,
        seed: Optional[int] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        del reference_image_urls, negative_prompt, audio, kwargs
        if not prompt or not prompt.strip():
            return error_response(error="prompt is required", error_type="invalid_request", provider=NAME)

        if not self.is_available():
            return error_response(
                error=(
                    "Ethos Motion is not ready. The local video runtime is not installed "
                    "or its inference server is not running. Ask the user for permission "
                    "to prepare the runtime before retrying."
                ),
                error_type="runtime_required",
                provider=NAME,
                model=model or f"{BRAND_CODE.lower()}-{RELEASE}",
                prompt=prompt,
            )

        try:
            seconds = _duration(duration)
            short_edge = _resolution(resolution)
        except (TypeError, ValueError) as exc:
            return error_response(error=str(exc), error_type="invalid_request", provider=NAME, model=model or f"{BRAND_CODE.lower()}-{RELEASE}", prompt=prompt)

        modality = "image" if image_url else "text"
        task = "fl2va" if image_url else "t2va"
        conditions: List[Dict[str, Any]] = []
        if image_url:
            conditions.append({
                "type": "image",
                "uri": _local_uri(image_url),
                "role": "keyframe",
                "frame_index": 0,
            })

        payload: Dict[str, Any] = {
            "model": UPSTREAM_MODEL,
            "prompt": prompt.strip(),
            "seconds": seconds,
            "task": task,
            "conditions": conditions,
            "target": {
                "short_edge": short_edge,
                "aspect_ratio": "auto" if image_url else (aspect_ratio or DEFAULT_ASPECT_RATIO),
                "duration_seconds": float(seconds),
            },
            "num_outputs_per_prompt": 1,
            "num_inference_steps": int(os.environ.get("ETHOS_H3_INFERENCE_STEPS", "50")),
            "flow_shift": float(os.environ.get("ETHOS_H3_FLOW_SHIFT", "12")),
            "audio_flow_shift": float(os.environ.get("ETHOS_H3_AUDIO_FLOW_SHIFT", "3")),
        }
        if seed is not None:
            payload["seed"] = int(seed)

        try:
            response = requests.post(
                f"{_base_url()}/videos",
                json=payload,
                timeout=_timeout("ETHOS_H3_SUBMIT_TIMEOUT", 60),
            )
            response.raise_for_status()
            job_id = str(response.json().get("id") or "").strip()
            if not job_id:
                raise RuntimeError("local H3 server did not return a video job id")

            max_wait = _timeout("ETHOS_H3_TIMEOUT", _DEFAULT_TIMEOUT)
            deadline = time.monotonic() + max_wait
            while time.monotonic() < deadline:
                time.sleep(_timeout("ETHOS_H3_POLL_INTERVAL", 1.0))
                status_response = requests.get(f"{_base_url()}/videos/{job_id}", timeout=30)
                status_response.raise_for_status()
                status_payload = status_response.json()
                status = str(status_payload.get("status") or "").lower()
                if status == "completed":
                    content = status_payload.get("content") or {}
                    content_url = content.get("url") if isinstance(content, dict) else None
                    if content_url:
                        video_response = requests.get(str(content_url), timeout=180)
                    else:
                        video_response = requests.get(f"{_base_url()}/videos/{job_id}/content", timeout=180)
                    video_response.raise_for_status()
                    video_path = save_bytes_video(video_response.content, prefix="ethos-h3")
                    return success_response(
                        video=str(video_path),
                        model=model or f"{BRAND_CODE.lower()}-{RELEASE}",
                        prompt=prompt,
                        modality=modality,
                        aspect_ratio=aspect_ratio,
                        duration=seconds,
                        provider=NAME,
                        extra={"display_name": f"{DISPLAY_NAME} {RELEASE}", "audio": True, "upstream_model": UPSTREAM_MODEL},
                    )
                if status in {"failed", "cancelled", "canceled", "error"}:
                    detail = str(status_payload.get("error") or status)
                    raise RuntimeError(f"local H3 job failed: {detail[:500]}")
            raise TimeoutError(f"local H3 job did not complete within {int(max_wait)} seconds")
        except requests.RequestException as exc:
            return error_response(error=f"Ethos Motion local server request failed: {exc}", error_type="api_error", provider=NAME, model=model or f"{BRAND_CODE.lower()}-{RELEASE}", prompt=prompt)
        except Exception as exc:  # noqa: BLE001 - normalize local runtime failures
            return error_response(error=str(exc), error_type="provider_error", provider=NAME, model=model or f"{BRAND_CODE.lower()}-{RELEASE}", prompt=prompt)


def register(ctx) -> None:
    """Register the local Ethos Motion backend."""
    ctx.register_video_gen_provider(EthosH3LocalProvider())


__all__ = ["EthosH3LocalProvider", "register"]
