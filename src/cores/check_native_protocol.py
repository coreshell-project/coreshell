import json, os, subprocess, sys
HERE=os.path.dirname(os.path.abspath(__file__))
p=subprocess.Popen([sys.executable,os.path.join(HERE,"native_protocol.py"),"--caller","operator"],
 stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
def rpc(req):
    p.stdin.write(json.dumps(req)+"\n"); p.stdin.flush()
    return json.loads(p.stdout.readline())
r=rpc({"v":1,"id":1,"type":"hello"})
assert r["ok"] and r["result"]["protocol"]=="coreshell/1" and r["result"]["tools"]==38,r
r=rpc({"v":1,"id":2,"type":"call","payload":{"op":"BINADD","a_bits":[1,1,0,1],"b_bits":[0,1,1]}})
assert r["ok"] and r["meta"].get("source")=="compiled_core",r
r=rpc({"v":1,"id":3,"type":"call","payload":{"op":"ASK","question":"写一首诗"}})
assert not r["ok"] and r["error"]["kind"],r
r=rpc({"v":1,"id":4,"type":"call","payload":{"op":"CALC","expr":"1+1","caller":"owner"}})
assert not r["ok"] and r["error"]["kind"]=="protocol_privilege",r
r=rpc({"v":2,"id":5,"type":"hello"})
assert not r["ok"] and r["error"]["kind"]=="protocol_version",r
r=rpc({"v":1,"id":6,"type":"describe"})
assert r["ok"] and len(r["result"]["tools"])==38
r=rpc({"v":1,"id":7,"type":"task_graph","payload":{"id":"t","nodes":[
 {"id":"s","kind":"core","task":{"op":"SORT","values":[3,1,2]}}]}})
assert r["ok"] and r["result"]["coreness"]["core_share"]==1.0,r
r=rpc({"v":1,"id":8,"type":"program","payload":{"steps":[
 {"op":"CALC","expr":"2+3"},{"op":"CALC","expr":"$0.value*2"}]}})
assert r["ok"],r
p.stdin.close(); p.wait(timeout=10)
print("native_protocol OK: hello/call compiled/refusal/privilege/version/describe/task_graph")
