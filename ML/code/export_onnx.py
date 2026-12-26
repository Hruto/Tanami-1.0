"""Ekspor model klasik (.joblib) ke ONNX + manifest.json untuk layanan tanami-vision.

Dijalankan tim ML setelah training, bukan oleh server. Butuh lingkungan training:
    pip install scikit-learn==1.6.1 skl2onnx onnx onnxruntime scipy scikit-image joblib pillow

Contoh (dari root repo):
    python ML/code/export_onnx.py --source ML/models/mangga-v0.2 --version disease-mango-v0.2.0

Skor mentah dibagi temperature di dalam graf, jadi softmax atas output `logits`
sama dengan `TempScaledModel.predict_proba`. Ekspor dibatalkan bila hasilnya berbeda.
"""
import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper, numpy_helper
from skl2onnx import to_onnx

import predict  # noqa: F401  (kelas TempScaledModel dibutuhkan joblib)

COMMODITY = {"mangga": "mango"}
# Label training -> kode penyakit di design.md 11.5.
LABELS = {
    "mango": {
        "healthy": "healthy",
        "anthracnose": "mango_anthracnose",
        "bacterial_canker": "mango_bacterial_canker",
        "cutting_weevil": "mango_cutting_weevil",
        "die_back": "mango_die_back",
        "gall_midge": "mango_gall_midge",
        "powdery_mildew": "mango_powdery_mildew",
        "sooty_mold": "mango_sooty_mould",
    }
}


def build_graph(model, n_features):
    base = model.base
    onx = to_onnx(base, np.zeros((1, n_features), np.float32), target_opset=17,
                  options={id(base): {"zipmap": False, "raw_scores": True}})
    graph = onx.graph
    scores = graph.output[1].name
    graph.initializer.append(numpy_helper.from_array(np.array(model.T, np.float32), "temperature"))
    graph.node.append(helper.make_node("Div", [scores, "temperature"], ["logits"]))
    del graph.output[:]
    graph.output.append(helper.make_tensor_value_info("logits", TensorProto.FLOAT, [None, len(model.classes_)]))
    onnx.checker.check_model(onx)
    return onx


def check_parity(model, payload, ref, names, n=5000):
    """Bandingkan dengan model asli di titik acak sekitar nilai fitur tipikal tiap kelas."""
    rng = np.random.default_rng(0)
    table = np.array([[row[k] for k in names] for row in ref.values()])
    pick = rng.integers(0, len(table), (n, len(names)))
    x = (np.take_along_axis(table, pick, 0) * rng.normal(1, 0.3, pick.shape)).astype(np.float32)
    session = ort.InferenceSession(payload, providers=["CPUExecutionProvider"])
    z = session.run(["logits"], {session.get_inputs()[0].name: x})[0].astype(np.float64)
    z -= z.max(axis=1, keepdims=True)
    p = np.exp(z) / np.exp(z).sum(axis=1, keepdims=True)
    diff = float(np.abs(p - model.predict_proba(x)).max())
    if diff > 1e-4:
        raise SystemExit(f"hasil ONNX berbeda dari model asli (selisih maks {diff:.2e})")
    return diff


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--version", required=True, help="mis. disease-mango-v0.2.0")
    ap.add_argument("--out", type=Path, default=Path("models"))
    args = ap.parse_args()

    cfg = json.loads((args.source / "config.json").read_text(encoding="utf-8"))
    ref = json.loads((args.source / "explain_ref.json").read_text(encoding="utf-8"))
    model = joblib.load(args.source / "model.joblib")
    if model.kind != "decision":
        raise SystemExit(f"hanya mendukung kind='decision', didapat '{model.kind}'")
    commodity = COMMODITY[cfg["crop"]]
    names = cfg["feature_names"]
    onx = build_graph(model, len(names))
    payload = onx.SerializeToString()
    diff = check_parity(model, payload, ref, names)

    target = args.out / args.version
    target.mkdir(parents=True, exist_ok=True)
    (target / "model.onnx").write_bytes(payload)
    m = cfg["metrics"]
    manifest = {
        "model_version": args.version,
        "scan_type": "disease",
        "commodity_code": commodity,
        "artifact": "model.onnx",
        "labels": [LABELS[commodity][c] for c in model.classes_],
        "input_size": 512,
        "input_name": onx.graph.input[0].name,
        "output_name": "logits",
        "output_activation": "softmax",
        "pipeline": "leaf_features",
        "segmenter": "shared/u2net.onnx",
        "prep_version": cfg["prep_version"],
        "feature_version": cfg["feature_version"],
        "feature_names": names,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "metrics": {
            "source": cfg["model_version"],
            "lodo_macro_f1": m["lodo_macro_f1_rata2"],
            "holdout20_macro_f1": m["holdout20_macro_f1"],
            "ece": m["ece_sesudah"],
        },
    }
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"{target}: {len(payload)} byte, selisih probabilitas maks {diff:.2e}")


if __name__ == "__main__":
    main()
