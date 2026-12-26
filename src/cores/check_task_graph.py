import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from task_graph import run_task, register_model
calls=[]
def fake_a(name,prompt,ctx):
    calls.append((name,prompt)); return {"text":"排序结果已确认,和为10。","cost":5}
def fake_b(name,prompt,ctx):
    calls.append((name,prompt)); return {"text":"终审通过:数字与引用一致。","cost":8}
def fake_fail(name,prompt,ctx): raise RuntimeError("provider down")
register_model("model-a",fake_a); register_model("model-b",fake_b)
register_model("model-down",fake_fail)
spec={"id":"report1","goal":"小报告","budget":{"max_cost":100},"nodes":[
 {"id":"sort1","kind":"core","task":{"op":"SORT","values":[3,1,4,1,5]}},
 {"id":"sum1","kind":"core","task":{"op":"MATH_SUM","values":{"$ref":"sort1.result"}},"depends_on":["sort1"]},
 {"id":"quote1","kind":"core","task":{"op":"QUOTE","source":"验算门先验后放行。数字须可重算。","anchor":"验算门先验后放行。"}},
 {"id":"draft","kind":"model","model":"model-down","prompt":"按排序 {sort1.result} 与和 {sum1.result} 写一句",
  "depends_on":["sort1","sum1"],"accept":{"contains":"和为10"},
  "fallbacks":[{"kind":"model","model":"model-a","prompt":"按排序 {sort1.result} 与和 {sum1.result} 写一句"}]},
 {"id":"review","kind":"model","model":"model-b","prompt":"审:{draft.text} 引:{quote1.quote}",
  "depends_on":["draft","quote1"],"accept":{"contains":"终审通过"}},
]}
with tempfile.TemporaryDirectory() as td:
    ck=os.path.join(td,"ck.json")
    r=run_task(spec,ck)
    assert r["ok"],r
    assert r["coreness"]=={"core_nodes":3,"model_nodes":2,"tool_nodes":0,"core_share":0.6},r["coreness"]
    assert r["artifacts"]["draft"]["fallback_used"] is True
    assert r["artifacts"]["draft"]["producer"]=="model:model-a"
    assert all(a["hash"] and a["input_hash"] for a in r["artifacts"].values())
    n=len(calls); r2=run_task(spec,ck)  # 续跑:已验收全跳过,模型不再被调
    assert r2["ok"] and len(calls)==n and r2["events"][0]["type"]=="resume"
# 环拒绝 / 无适配器拒绝不代答 / 预算停机 / 验收拦下
assert not run_task({"id":"c","nodes":[
 {"id":"a","kind":"core","task":{"op":"CALC","expr":"1+1"},"depends_on":["b"]},
 {"id":"b","kind":"core","task":{"op":"CALC","expr":"2+2"},"depends_on":["a"]}]})["ok"]
r=run_task({"id":"m","nodes":[{"id":"x","kind":"model","model":"nope","prompt":"hi"}]})
assert not r["ok"] and "无适配器" in r["error"]
r=run_task({"id":"bud","budget":{"max_cost":3},"nodes":[
 {"id":"x","kind":"model","model":"model-b","prompt":"hi"}]})
assert not r["ok"] and "预算" in r["error"]
r=run_task({"id":"acc","nodes":[
 {"id":"x","kind":"model","model":"model-a","prompt":"hi","accept":{"contains":"不存在的词"}}]})
assert not r["ok"] and "验收不过" in r["error"]
print("task_graph OK: DAG 3核+2模型 coreness0.6 fallback显式 续跑跳过 环/无适配器/预算/验收全拦")
