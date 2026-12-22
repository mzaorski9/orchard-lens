from functools import lru_cache
from itertools import batched
from math import ceil, floor
from pathlib import Path

import torch
from PIL import Image as PillowImage
from torch.nn.functional import normalize

from app.models.detection import Detection


COLORS = ("green", "red", "yellow")
CROP_BATCH_SIZE = 8


@lru_cache(maxsize=1)
def get_clip_model():
    import clip

    return clip.load("ViT-B/32", device="cpu")


@lru_cache(maxsize=1)
def get_clip_color_vectors():
    import clip

    model, _ = get_clip_model()
    prompts = [f"a close-up photo of a {color} apple" for color in COLORS]
    return normalize(model.encode_text(clip.tokenize(prompts)), dim=-1)


@torch.inference_mode()
def classify_apple_colors(path: Path, detections: list[Detection]) -> dict[str, int]:
    color_counts = dict.fromkeys(COLORS, 0) # { color: count }
    if not detections:
        return color_counts

    model, preprocess = get_clip_model()
    color_vectors = get_clip_color_vectors()
    with PillowImage.open(path) as source, source.convert("RGB") as photo:
        width, height = photo.size
        for group in batched(detections, CROP_BATCH_SIZE):
            crops = []
            for detection in group:
                box = (
                    floor(detection.x_min * width), # * width since detection.coords are normalized
                    floor(detection.y_min * height),
                    ceil(detection.x_max * width),
                    ceil(detection.y_max * height),
                )
                with photo.crop(box) as crop:
                    crops.append(preprocess(crop))

            crop_vectors = normalize(model.encode_image(torch.stack(crops)), dim=-1)
            color_scores = crop_vectors @ color_vectors.T
            chosen_colors = color_scores.topk(1, dim=-1).indices.flatten() # indices of the most probable colors
            group_counts = torch.bincount(chosen_colors, minlength=len(COLORS)).tolist()
            for color, count in zip(COLORS, group_counts, strict=True):
                color_counts[color] += count

    return color_counts
