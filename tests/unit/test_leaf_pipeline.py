from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pytest
from app.core.errors import ModelLoadError
from app.domain import ResultStatus
from app.inference import leaf_pipeline
from app.inference.leaf_pipeline import LeafFeaturePredictor
from app.inference.manifest import load_manifest
from app.inference.predictor import build_predictor
from app.services.decision import build_disease_result
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
VERSION = "disease-mango-v0.2.0"

# The Docker test stage copies neither the models nor the training code.
pytestmark = pytest.mark.skipif(
    not (ROOT / "ML").is_dir() or not (ROOT / "models" / VERSION / "model.onnx").is_file(),
    reason="needs the full repository checkout",
)


@pytest.fixture
def model_dir(tmp_path: Path) -> Path:
    """The shipped classifier, with itself standing in for the 168 MB segmenter."""
    shutil.copytree(ROOT / "models" / VERSION, tmp_path / VERSION)
    (tmp_path / "shared").mkdir()
    shutil.copy(tmp_path / VERSION / "model.onnx", tmp_path / "shared" / "u2net.onnx")
    return tmp_path


def _leaf() -> tuple[np.ndarray, np.ndarray]:
    mask = Image.new("L", (640, 480))
    ImageDraw.Draw(mask).ellipse((80, 140, 560, 340), fill=255)
    alpha = np.asarray(mask)
    rng = np.random.default_rng(1)
    photo = rng.normal((60, 130, 50), 12, (480, 640, 3)).clip(0, 255).astype(np.uint8)
    photo[alpha == 0] = 235
    return photo, alpha


def _predictor(model_dir: Path) -> LeafFeaturePredictor:
    manifest = load_manifest(model_dir, VERSION, "mango")
    predictor = build_predictor(manifest, model_dir, backend="onnx", intra_op_threads=1)
    assert isinstance(predictor, LeafFeaturePredictor)
    return predictor


@pytest.mark.parametrize("name", ["leafprep.py", "features.py"])
def test_serving_code_equals_training_code(name: str) -> None:
    served = (ROOT / "app" / "inference" / "leafpipe" / name).read_text(encoding="utf-8")
    assert served == (ROOT / "ML" / "code" / name).read_text(encoding="utf-8")


def test_leaf_is_scored(model_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    predictor = _predictor(model_dir)
    photo, alpha = _leaf()
    monkeypatch.setattr(predictor, "_mask", lambda _image: alpha)
    prediction = predictor.predict(photo)
    assert prediction.rejected == ()
    assert set(prediction.probabilities) == set(predictor.manifest.labels)
    assert sum(prediction.probabilities.values()) == pytest.approx(1.0)


def test_photo_without_leaf_is_rejected(model_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    predictor = _predictor(model_dir)
    photo, alpha = _leaf()
    monkeypatch.setattr(predictor, "_mask", lambda _image: np.zeros_like(alpha))
    prediction = predictor.predict(photo)
    assert prediction.rejected == ("mask_kosong",)
    result = build_disease_result(
        prediction, commodity_code="mango", status=ResultStatus.INVALID_IMAGE, top_k=3
    )
    assert result.top is None and result.alternatives == []


def test_mask_is_scaled_to_the_photo(model_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Segmenter:
        def run(self, _outputs: None, feeds: dict[str, np.ndarray]) -> list[np.ndarray]:
            (batch,) = feeds.values()
            assert batch.shape == (1, 3, 320, 320) and batch.dtype == np.float32
            saliency = np.zeros((1, 1, 320, 320), np.float32)
            saliency[..., 100:200, 100:200] = 0.8
            return [saliency]

    predictor = _predictor(model_dir)
    monkeypatch.setattr(predictor, "_segmenter", Segmenter())
    mask = predictor._mask(Image.new("RGB", (640, 480), (10, 200, 10)))
    assert mask.shape == (480, 640)
    assert mask[225, 300] == 255 and mask[0, 0] == 0


def test_missing_segmenter_names_the_fix(model_dir: Path) -> None:
    (model_dir / "shared" / "u2net.onnx").unlink()
    with pytest.raises(ModelLoadError, match="fetch_segmenter"):
        _predictor(model_dir)


def test_other_feature_version_is_refused(model_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(leaf_pipeline.features, "FEATURE_VERSION", "9.9")
    with pytest.raises(ModelLoadError, match="prep/fitur"):
        _predictor(model_dir)


def test_segmenter_path_cannot_escape(model_dir: Path) -> None:
    path = model_dir / VERSION / "manifest.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**raw, "segmenter": "../u2net.onnx"}), encoding="utf-8")
    with pytest.raises(ModelLoadError, match="segmenter"):
        load_manifest(model_dir, VERSION, "mango")
