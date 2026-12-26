"""OCR 感知核:图片转文本。

引擎:RapidOCR(Apache-2.0)+ PP-OCRv4 mobile 中英模型(det 4.6MB +
rec 11MB + cls 0.6MB,模型约 16MB),ONNX Runtime CPU 推理。
权重不随仓库分发:装 `pip install rapidocr-onnxruntime` 后可用;
或设 CORESHELL_OCR_PYTHON 指向装了 rapidocr 的 python。
本机默认探测 ~/workspace/ocr-venv/bin/python。

感知核是近似核:verified=None,不冒充验算过;置信度低拒绝,
无文本拒绝,引擎没装拒绝并给安装命令,不猜字。
"""
import base64
import json
import os
import subprocess
import sys
import tempfile

ENGINE = "RapidOCR PP-OCRv4 mobile (Apache-2.0)"
MODEL_MB = 16
DEFAULT_MIN_CONFIDENCE = 0.75

_RUNNER = r"""
import json, sys
from rapidocr_onnxruntime import RapidOCR
engine = RapidOCR()
result, _ = engine(sys.argv[1])
lines = []
for box, text, conf in (result or []):
    lines.append({"text": text, "confidence": round(float(conf), 4),
                  "box": [[round(float(x), 1), round(float(y), 1)]
                          for x, y in box]})
print(json.dumps(lines, ensure_ascii=False))
"""


def _engine_python():
    """找能 import rapidocr_onnxruntime 的 python,找不到回 None。"""
    candidates = []
    env = os.environ.get("CORESHELL_OCR_PYTHON")
    if env:
        candidates.append(env)
    candidates.append(sys.executable)
    candidates.append(os.path.expanduser("~/workspace/ocr-venv/bin/python"))
    for py in candidates:
        if not py or not os.path.exists(py):
            continue
        if py == sys.executable:
            try:
                import rapidocr_onnxruntime  # noqa: F401
                return py
            except ImportError:
                continue
        probe = subprocess.run(
            [py, "-c", "import rapidocr_onnxruntime"],
            capture_output=True, timeout=60)
        if probe.returncode == 0:
            return py
    return None


def _run_engine(image_path):
    py = _engine_python()
    if py is None:
        raise ValueError(
            "OCR 引擎未安装: pip install rapidocr-onnxruntime"
            "(模型约16MB,Apache-2.0),或设 CORESHELL_OCR_PYTHON")
    if py == sys.executable:
        from rapidocr_onnxruntime import RapidOCR
        result, _ = RapidOCR()(image_path)
        return [{"text": t, "confidence": round(float(c), 4),
                 "box": [[round(float(x), 1), round(float(y), 1)]
                         for x, y in box]}
                for box, t, c in (result or [])]
    proc = subprocess.run([py, "-c", _RUNNER, image_path],
                          capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        raise ValueError(f"OCR 引擎失败: {proc.stderr.strip()[-300:]}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


def ocr(task):
    """task: image_path 或 image_base64;可选 min_confidence(默认0.75),
    action=info 查引擎状态。低置信/无文本/引擎缺失抛 ValueError 拒绝。"""
    if task.get("action") in ("info", "list"):
        py = _engine_python()
        return {"result": {"engine": ENGINE, "model_mb": MODEL_MB,
                           "installed": py is not None,
                           "languages": ["zh", "en"],
                           "install": "pip install rapidocr-onnxruntime"},
                "verified": None}
    min_conf = task.get("min_confidence", DEFAULT_MIN_CONFIDENCE)
    if not isinstance(min_conf, (int, float)) or not 0 <= min_conf <= 1:
        raise ValueError("min_confidence 须在 [0,1]")
    tmp = None
    image_path = task.get("image_path")
    if task.get("image_base64"):
        try:
            raw = base64.b64decode(task["image_base64"], validate=True)
        except Exception:
            raise ValueError("image_base64 不是合法 base64")
        if len(raw) > 20 * 1024 * 1024:
            raise ValueError("图片超过 20MB 上限")
        fd, tmp = tempfile.mkstemp(suffix=".img")
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
        image_path = tmp
    if not image_path or not isinstance(image_path, str):
        raise ValueError("须给 image_path 或 image_base64")
    if not os.path.isfile(image_path):
        raise ValueError(f"图片不存在: {image_path}")
    try:
        lines = _run_engine(image_path)
    finally:
        if tmp:
            os.unlink(tmp)
    kept = [l for l in lines if l["confidence"] >= min_conf]
    dropped = len(lines) - len(kept)
    if not kept:
        raise ValueError(
            f"OCR 低置信拒绝: 检出{len(lines)}行全部低于{min_conf},不猜字")
    mean_conf = round(sum(l["confidence"] for l in kept) / len(kept), 4)
    return {"result": "\n".join(l["text"] for l in kept),
            "lines": kept,
            "mean_confidence": mean_conf,
            "dropped_low_confidence": dropped,
            "engine": ENGINE,
            "verified": None}
