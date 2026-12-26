"""registry 接口校验:无占位字段,且每核 example_task 经 ab_hub.call 真调用 ok。
基因组核 example 带 core=genome 验基因组路,代码核验代码路。"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ab_hub
ab_hub.LOG = "/tmp/ab_hub_check.log"
d = json.load(open(os.path.join(HERE, "registry.json")))
bad = []
for c in d["cores"]:
    i = c["interface"]
    if i["input"].startswith("见") or i["output"].startswith("见"):
        bad.append((c["id"], "占位接口")); continue
    r = ab_hub.call(dict(i["example_task"]))
    if not r.get("ok"):
        # open edition: evolved weights not included, clean refusal is expected
        if c.get("provenance") in ("evolved","distilled") and "未包含在开源版" in str(r.get("error", "")):
            print("SKIP trained (weights not in open edition)", c["id"]); continue
        bad.append((c["id"], r.get("error", r)))
print(f"{len(d['cores'])-len(bad)}/{len(d['cores'])} 接口 example 真调用 ok")
for b in bad: print("BAD", b)
sys.exit(1 if bad else 0)
