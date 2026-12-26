"""Model manifests and artifact resolution.

A manifest is written next to the exported artifact by the training pipeline
(`tanami-ml`). The service refuses to load a model whose manifest disagrees
with the contract, because a silent label-order mismatch produces confident
but wrong diagnoses (TQA 8.4).

In v2 every manifest belongs to exactly one commodity and to ``disease`` only.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.errors import ModelLoadError
from app.domain import DISEASE_LABELS_BY_COMMODITY, ScanType, known_labels


@dataclass(frozen=True, slots=True)
class ModelManifest:
    model_version: str
    scan_type: ScanType
    commodity_code: str
    artifact: str
    labels: tuple[str, ...]
    input_size: int
    input_name: str
    output_name: str
    normalization: str
    output_activation: str
    sha256: str
    metrics: dict[str, Any] = field(default_factory=dict)
    # ``pixels`` feeds the resized photo to the network; ``leaf_features`` runs
    # the segmentation + handmade-feature pipeline in ``leaf_pipeline``.
    pipeline: str = "pixels"
    segmenter: str = ""
    prep_version: str = ""
    feature_version: str = ""
    feature_names: tuple[str, ...] = ()


def _require(data: dict[str, Any], key: str) -> Any:
    if key not in data:
        msg = f"manifest tidak memiliki field wajib '{key}'"
        raise ModelLoadError(msg)
    return data[key]


def _relative_path(data: dict[str, Any], key: str, model_version: str) -> str:
    value = str(_require(data, key))
    if Path(value).is_absolute() or ".." in Path(value).parts:
        msg = f"{key} pada manifest {model_version} harus berupa path relatif"
        raise ModelLoadError(msg)
    return value


def load_manifest(model_dir: Path, model_version: str, commodity_code: str) -> ModelManifest:
    """Load ``model_version`` and assert it matches ``commodity_code``.

    Both the manifest's own ``commodity_code`` and its label set must agree with
    the requested commodity; otherwise an apple model could silently answer a
    citrus request with confident but wrong labels.
    """
    manifest_path = model_dir / model_version / "manifest.json"
    if not manifest_path.is_file():
        msg = f"manifest model tidak ditemukan: {manifest_path}"
        raise ModelLoadError(msg)

    try:
        raw: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        msg = f"manifest model tidak dapat dibaca: {manifest_path}"
        raise ModelLoadError(msg) from exc

    if commodity_code not in DISEASE_LABELS_BY_COMMODITY:
        msg = f"komoditas '{commodity_code}' tidak didukung"
        raise ModelLoadError(msg)

    raw_scan_type = str(_require(raw, "scan_type"))
    if raw_scan_type != ScanType.DISEASE.value:
        msg = f"scan_type pada manifest {model_version} tidak dikenal: {raw_scan_type}"
        raise ModelLoadError(msg)

    manifest_commodity = str(_require(raw, "commodity_code"))
    if manifest_commodity != commodity_code:
        msg = (
            f"manifest {model_version} untuk komoditas '{manifest_commodity}', "
            f"tetapi diminta sebagai '{commodity_code}'"
        )
        raise ModelLoadError(msg)

    labels = tuple(str(item) for item in _require(raw, "labels"))
    expected = known_labels(ScanType.DISEASE, commodity_code)
    if sorted(labels) != sorted(expected):
        msg = f"label pada manifest {model_version} tidak sesuai kontrak: {list(labels)}"
        raise ModelLoadError(msg)

    input_size = int(_require(raw, "input_size"))
    if input_size <= 0:
        msg = f"input_size pada manifest {model_version} tidak valid"
        raise ModelLoadError(msg)

    artifact = _relative_path(raw, "artifact", model_version)

    pipeline = str(raw.get("pipeline", "pixels"))
    if pipeline not in {"pixels", "leaf_features"}:
        msg = f"pipeline '{pipeline}' pada manifest {model_version} tidak didukung"
        raise ModelLoadError(msg)
    is_leaf = pipeline == "leaf_features"
    segmenter = _relative_path(raw, "segmenter", model_version) if is_leaf else ""
    feature_names = tuple(str(n) for n in _require(raw, "feature_names")) if is_leaf else ()

    normalization = str(raw.get("normalization", "zero_one"))
    if normalization not in {"zero_one", "imagenet"}:
        msg = f"normalization '{normalization}' pada manifest {model_version} tidak didukung"
        raise ModelLoadError(msg)

    output_activation = str(raw.get("output_activation", "softmax"))
    if output_activation not in {"softmax", "none"}:
        msg = (
            f"output_activation '{output_activation}' pada manifest {model_version} tidak didukung"
        )
        raise ModelLoadError(msg)

    return ModelManifest(
        model_version=str(_require(raw, "model_version")),
        scan_type=ScanType.DISEASE,
        commodity_code=manifest_commodity,
        artifact=artifact,
        labels=labels,
        input_size=input_size,
        input_name=str(_require(raw, "input_name")),
        output_name=str(_require(raw, "output_name")),
        normalization=normalization,
        output_activation=output_activation,
        sha256=str(raw.get("sha256", "")),
        metrics=dict(raw.get("metrics", {})),
        pipeline=pipeline,
        segmenter=segmenter,
        prep_version=str(raw.get("prep_version", "")),
        feature_version=str(raw.get("feature_version", "")),
        feature_names=feature_names,
    )


def resolve_artifact(manifest: ModelManifest, model_dir: Path) -> Path:
    path = model_dir / manifest.model_version / manifest.artifact
    if not path.is_file():
        msg = f"artefak model tidak ditemukan: {path}"
        raise ModelLoadError(msg)
    return path


def resolve_segmenter(manifest: ModelManifest, model_dir: Path) -> Path:
    """The segmenter is shared between versions, so it is relative to ``model_dir``."""
    path = model_dir / manifest.segmenter
    if not path.is_file():
        msg = f"model segmentasi tidak ditemukan: {path} (jalankan scripts/fetch_segmenter.py)"
        raise ModelLoadError(msg)
    return path
