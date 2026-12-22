from base64 import b64encode
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image, ImageOps

from app.config import Settings


GROQ_COMPLETIONS_URL = "https://api.groq.com/openai/v1/chat/completions"
COMPARISON_PHOTO_LABELS = ("Photo A", "Photo B", "Photo C")
DEFAULT_COMPARISON_QUESTION = (
    "Compare where the apples are concentrated and how easy they are to see."
)
VISION_PROMPT = """
Compare the supplied orchard photos. Refer to each photo by its provided label.
Treat the supplied YOLO counts as estimates for the whole photo, including
any detected background or fallen fruit. Preserve each count's photo label.
Describe visible fruit distribution and visibility when relevant to the
question. Mention uncertainty when lighting, foliage, or framing makes an
observation unclear. Avoid inferring fruit density from the counts alone.
""".strip()


@dataclass(frozen=True, slots=True)
class ComparisonPhoto:
    path: Path
    detected_apple_count: int | None


class VisionNotConfiguredError(Exception):
    """Raised when the Groq API key is missing."""


class VisionImageError(Exception):
    """Raised when a comparison photo cannot be read."""


class VisionProviderError(Exception):
    """Raised when Groq fails to return a usable comparison."""


def _image_data_url(path: Path) -> str:
    """Encode a local image as a data URL for the vision request."""
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
        image.thumbnail((1280, 1280), Image.Resampling.LANCZOS)

    with BytesIO() as buffer:
        image.save(buffer, format="JPEG", quality=85)
        encoded = b64encode(buffer.getvalue()).decode("ascii")

    return f"data:image/jpeg;base64,{encoded}"


def compare_photos(
    photos: list[ComparisonPhoto],
    question: str,
    settings: Settings,
) -> str:
    """Send the selected photos and question to Groq and return the comparison text."""
    if not 2 <= len(photos) <= len(COMPARISON_PHOTO_LABELS):
        raise ValueError("Select two or three photos to compare.")

    api_key = settings.groq_api_key
    if api_key is None or not api_key.get_secret_value().strip():
        raise VisionNotConfiguredError("Set GROQ_API_KEY to enable photo comparison.")

    question = question.strip()
    if not question:
        raise ValueError("A comparison question is required.")

    content: list[dict[str, str | dict[str, str]]] = [
        {"type": "text", "text": question},
    ]
    for index, photo in enumerate(photos):
        label = COMPARISON_PHOTO_LABELS[index]
        try:
            data_url = _image_data_url(photo.path)
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            raise VisionImageError(f"Could not read {label} for comparison.") from error

        count = photo.detected_apple_count
        count_text = (
            "YOLO count unavailable."
            if count is None
            else f"YOLO detected {count} apples."
        )
        content.extend([
            {"type": "text", "text": f"{label} — {count_text}"},
            {"type": "image_url", "image_url": {"url": data_url}},
        ])

    try:
        response = httpx.post(
            GROQ_COMPLETIONS_URL,
            headers={"Authorization": f"Bearer {api_key.get_secret_value()}"},
            json={
                "model": settings.groq_vision_model,
                "messages": [
                    {"role": "system", "content": VISION_PROMPT},
                    {"role": "user", "content": content},
                ],
                "max_completion_tokens": 1024,
            },
            timeout=httpx.Timeout(30.0, connect=5.0),
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise VisionProviderError("The vision model request failed.") from error

    try:
        choice = response.json()["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError("The vision model did not finish its response.")
        comparison = choice["message"]["content"]
        if not isinstance(comparison, str) or not comparison.strip():
            raise ValueError("The vision model returned an empty comparison.")
        return comparison.strip()
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise VisionProviderError("The vision model returned an invalid comparison.") from error
