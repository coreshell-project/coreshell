"""OCR 感知核校验:中英样图字符准确率、低置信拒绝、域外拒绝。

样图用 PIL 现场渲染(干净印刷体);引擎没装时明说 SKIP 并失败,
不冒充过。真实拍照/手写准确率不在本 check 承诺内。
"""
import difflib
import os
import random
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ocr_core import ocr  # noqa: E402

passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"ok {name} {detail}")
    else:
        failed += 1
        print(f"FAIL {name} {detail}")


def render(lines, path):
    from PIL import Image, ImageDraw, ImageFont
    font = None
    for cand in ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
                 "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"):
        if os.path.exists(cand):
            font = ImageFont.truetype(cand, 40)
            break
    if font is None:
        font = ImageFont.load_default()
    img = Image.new("RGB", (1250, 90 * len(lines) + 40), "white")
    d = ImageDraw.Draw(img)
    for i, t in enumerate(lines):
        d.text((30, 25 + i * 90), t, fill="black", font=font)
    img.save(path)


def main():
    info = ocr({"action": "info"})["result"]
    check("info", info["model_mb"] == 16 and "zh" in info["languages"],
          str(info))
    if not info["installed"]:
        print("FAIL engine not installed: pip install rapidocr-onnxruntime")
        return 1
    zh = ["核壳系统把精确执行交给小核", "高考数学第三题求斜边长度",
          "定理公式前提不满足就拒绝", "图片上的字先转成文本再派核"]
    en = ["CoreShell routes exact work to cores",
          "Verification gates reject bad answers",
          "OCR turns pictures into plain text",
          "Confidence below threshold means refuse"]
    with tempfile.TemporaryDirectory() as td:
        for name, lines in (("zh", zh), ("en", en)):
            p = os.path.join(td, f"{name}.png")
            render(lines, p)
            r = ocr({"image_path": p})
            got = r["result"].replace("\n", "").replace(" ", "")
            want = "".join(lines).replace(" ", "")
            acc = difflib.SequenceMatcher(None, want, got).ratio()
            check(f"{name}_char_acc>=0.95", acc >= 0.95,
                  f"acc={acc:.4f} mean_conf={r['mean_confidence']}")
            check(f"{name}_verified_none", r["verified"] is None)
        # 噪声图:低置信拒绝不猜字
        from PIL import Image
        random.seed(1)
        img = Image.new("RGB", (600, 300))
        img.putdata([(random.randint(0, 255),) * 3 for _ in range(600 * 300)])
        p = os.path.join(td, "noise.png")
        img.save(p)
        try:
            ocr({"image_path": p})
            check("noise_refused", False, "噪声图被硬读出文本")
        except ValueError:
            check("noise_refused", True)
    for name, task in (("missing_file", {"image_path": "/tmp/nope.png"}),
                       ("no_input", {}),
                       ("bad_b64", {"image_base64": "!!!"}),
                       ("bad_min_conf", {"image_path": "/tmp/x.png",
                                         "min_confidence": 2})):
        try:
            ocr(task)
            check(name, False, "应拒绝未拒绝")
        except ValueError:
            check(name, True)
    print(f"{passed}/{passed + failed} OCR 核校验过")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
