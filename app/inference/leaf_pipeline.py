"""Predictor for classic-ML leaf models (``pipeline: leaf_features``).

Photo -> U2-Net leaf mask -> mask checks -> cutout -> handmade features -> ONNX
classifier. Every step up to the features is the training code in ``leafpipe``;
only U2-Net is called directly instead of through ``rembg``, which would pull in
OpenCV and Numba for the few lines reproduced in ``_mask``.
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from PIL import Image

from app.core.errors import ModelLoadError
from app.inference.leafpipe import features, leafprep
from app.inference.manifest import ModelManifest, resolve_artifact, resolve_segmenter
from app.inference.predictor import RawPrediction, create_session, softmax

_SEGMENTER_SIDE = 320
_MEAN = np.array([0.485, 0.456, 0.406])
_STD = np.array([0.229, 0.224, 0.225])


class LeafFeaturePredictor:
    uses_original_pixels = True

    def __init__(self, manifest: ModelManifest, model_dir: Path, *, intra_op_threads: int) -> None:
        expected = (leafprep.PREP_VERSION, features.FEATURE_VERSION)
        if (manifest.prep_version, manifest.feature_version) != expected:
            msg = (
                f"model {manifest.model_version} dilatih dengan prep/fitur "
                f"{manifest.prep_version}/{manifest.feature_version}, "
                f"layanan memakai {expected[0]}/{expected[1]}"
            )
            raise ModelLoadError(msg)
        self._manifest = manifest
        self._classifier = create_session(resolve_artifact(manifest, model_dir), intra_op_threads)
        self._segmenter = create_session(resolve_segmenter(manifest, model_dir), intra_op_threads)
        self._segmenter_input = self._segmenter.get_inputs()[0].name

    @property
    def manifest(self) -> ModelManifest:
        return self._manifest

    def _mask(self, image: Image.Image) -> np.ndarray:
        """Leaf alpha (0-255), numerically the same as ``rembg`` with ``u2net``."""
        side = (_SEGMENTER_SIDE, _SEGMENTER_SIDE)
        pixels = np.asarray(image.resize(side, Image.Resampling.LANCZOS))
        scaled = (pixels / max(int(pixels.max()), 1e-6) - _MEAN) / _STD
        batch = scaled.transpose(2, 0, 1)[None].astype(np.float32)
        saliency = np.asarray(self._segmenter.run(None, {self._segmenter_input: batch})[0])[0, 0]
        low, high = float(saliency.min()), float(saliency.max())
        if high <= low:
            return np.zeros((image.height, image.width), dtype=np.uint8)
        alpha = ((saliency - low) / (high - low)).clip(0, 1) * 255
        mask = Image.fromarray(alpha.astype(np.uint8))
        return np.asarray(mask.resize(image.size, Image.Resampling.LANCZOS), dtype=np.uint8)

    def predict(self, image: np.ndarray) -> RawPrediction:
        """Score ``image`` (uint8 RGB, original resolution)."""
        started = time.perf_counter()
        photo = leafprep.load_image(Image.fromarray(image))
        quality, keep = leafprep.mask_qc(self._mask(photo))
        rejected = tuple(leafprep.qc_reasons(quality))
        probabilities: dict[str, float] = {}
        if not rejected:
            values = features.handmade(*leafprep.cutout(photo, keep))
            row = np.array([[values[name] for name in self._manifest.feature_names]], np.float32)
            logits = self._classifier.run(
                [self._manifest.output_name], {self._manifest.input_name: row}
            )[0]
            scores = softmax(np.asarray(logits, dtype=np.float64).reshape(-1))
            probabilities = {
                label: float(score)
                for label, score in zip(self._manifest.labels, scores, strict=True)
            }
        return RawPrediction(
            model_version=self._manifest.model_version,
            probabilities=probabilities,
            inference_ms=round((time.perf_counter() - started) * 1000, 2),
            rejected=rejected,
        )
