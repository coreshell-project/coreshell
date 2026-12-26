#!/usr/bin/env python3
"""HTTP/WebSocket 绑定契约检查:与 native_protocol.handle 同信封等价。

起真服务器(回环随机端口),HTTP 走 http.client,WS 走裸 socket 手写
客户端帧(掩码/分片/ping/close),不靠第三方库背书。
"""
import base64
import hashlib
import http.client
import json
import os
import socket
import struct
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cores import http_ws_binding, native_protocol

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("PASS " if cond else "FAIL ") + name +
          (f"  {detail}" if detail and not cond else ""))


def strip_trust(o):
    if isinstance(o, dict):
        return {k: strip_trust(v) for k, v in o.items()
                if k != "trust_belief"}
    if isinstance(o, list):
        return [strip_trust(x) for x in o]
    return o


def start(**kw):
    srv = http_ws_binding.make_server(port=0, **kw)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def http_req(port, method, path, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request(method, path, body=body, headers=headers or {})
    r = c.getresponse()
    data = r.read()
    c.close()
    try:
        return r.status, json.loads(data)
    except ValueError:
        return r.status, data


def post_env(port, env, headers=None):
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    return http_req(port, "POST", "/coreshell",
                    json.dumps(env).encode(), h)


BINADD = {"v": 1, "id": "t1", "type": "call",
          "payload": {"op": "BINADD", "a_bits": [1, 1, 1], "b_bits": [1]}}


# --- WS 裸客户端 -----------------------------------------------------
class WS:
    def __init__(self, port, headers=None):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=10)
        self.buf = b""
        key = base64.b64encode(os.urandom(16)).decode()
        lines = ["GET /ws HTTP/1.1", f"Host: 127.0.0.1:{port}",
                 "Upgrade: websocket", "Connection: Upgrade",
                 f"Sec-WebSocket-Key: {key}", "Sec-WebSocket-Version: 13"]
        for k, v in (headers or {}).items():
            lines.append(f"{k}: {v}")
        self.sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                break
            head += chunk
        self.head, self.buf = head.split(b"\r\n\r\n", 1)
        expect = base64.b64encode(hashlib.sha1(
            (key + http_ws_binding.WS_GUID).encode()).digest()).decode()
        self.accept_ok = expect.encode() in self.head
        self.status = int(self.head.split()[1])

    def send(self, opcode, payload, fin=True):
        mask = os.urandom(4)
        b0 = (0x80 if fin else 0) | opcode
        n = len(payload)
        if n < 126:
            head = bytes([b0, 0x80 | n])
        elif n < 65536:
            head = bytes([b0, 0x80 | 126]) + struct.pack(">H", n)
        else:
            head = bytes([b0, 0x80 | 127]) + struct.pack(">Q", n)
        masked = bytes(c ^ mask[i % 4] for i, c in enumerate(payload))
        self.sock.sendall(head + mask + masked)

    def _exact(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def recv(self):
        b0, b1 = self._exact(2)
        n = b1 & 0x7F
        if n == 126:
            n = struct.unpack(">H", self._exact(2))[0]
        elif n == 127:
            n = struct.unpack(">Q", self._exact(8))[0]
        return b0 & 0x0F, self._exact(n) if n else b""

    def call(self, env):
        self.send(0x1, json.dumps(env).encode())
        op, payload = self.recv()
        assert op == 0x1, op
        return json.loads(payload)


def main():
    srv, port = start(caller="operator")
    try:
        st, body = http_req(port, "GET", "/health")
        check("health", st == 200 and body["protocol"] == "coreshell/1"
              and body["caller"] == "operator")

        st, http_resp = post_env(port, BINADD)
        direct = native_protocol.handle(
            json.loads(json.dumps(BINADD)), caller="operator")
        check("http BINADD 与进程内等价", st == 200
              and strip_trust(http_resp) == strip_trust(direct),
              f"{st} {http_resp}")
        check("http BINADD 7+1 verified",
              http_resp["ok"] and http_resp["meta"].get("verified") is True)

        st, resp = post_env(port, {"v": 1, "id": 2, "type": "hello",
                                   "payload": {}})
        check("http hello", st == 200
              and resp["result"]["protocol"] == "coreshell/1"
              and resp["result"]["tools"] >= 35)

        st, resp = post_env(port, {"v": 1, "id": 3, "type": "call",
                                   "payload": {"op": "BINADD",
                                               "a_bits": [2],
                                               "b_bits": [1]}})
        check("核拒绝 422 信封 ok=false", st == 422 and not resp["ok"]
              and "error" in resp, f"{st} {resp}")

        st, resp = post_env(port, {"v": 1, "id": 4, "type": "call",
                                   "payload": {"op": "BINADD",
                                               "caller": "owner",
                                               "a_bits": [1],
                                               "b_bits": [1]}})
        check("payload 自报身份 400 protocol_privilege", st == 400
              and resp["error"]["kind"] == "protocol_privilege")

        st, resp = http_req(port, "POST", "/coreshell?caller=owner",
                            json.dumps(BINADD).encode(),
                            {"Content-Type": "application/json"})
        check("query 身份字段拒", st == 400
              and resp["error"]["kind"] == "protocol_privilege")

        st, resp = http_req(port, "POST", "/coreshell", b"{bad json",
                            {"Content-Type": "application/json"})
        check("畸形 JSON 400 不断服务", st == 400
              and resp["error"]["kind"] == "protocol_bad_request")
        st, _ = http_req(port, "GET", "/health")
        check("畸形后服务仍活", st == 200)

        st, resp = http_req(port, "POST", "/coreshell",
                            json.dumps(BINADD).encode(),
                            {"Content-Type": "text/plain"})
        check("非 JSON Content-Type 415", st == 415)

        st, resp = http_req(port, "GET", "/coreshell")
        check("GET /coreshell 405", st == 405)
        st, resp = http_req(port, "POST", "/nope", b"{}",
                            {"Content-Type": "application/json"})
        check("未知路径 404", st == 404)

        big = b'{"v":1,"id":1,"type":"hello","payload":{"pad":"' \
            + b"x" * http_ws_binding.MAX_BODY + b'"}}'
        st, resp = http_req(port, "POST", "/coreshell", big,
                            {"Content-Type": "application/json"})
        check("超限 body 413", st == 413, str(st))

        # --- WS ---
        ws = WS(port)
        check("ws 握手 101 + accept 正确",
              ws.status == 101 and ws.accept_ok, ws.head[:120])
        ws_resp = ws.call(BINADD)
        check("ws BINADD 与 http 等价",
              strip_trust(ws_resp) == strip_trust(http_resp))
        ws.send(0x9, b"pingdata")
        op, payload = ws.recv()
        check("ws ping->pong 原样", op == 0xA and payload == b"pingdata")
        raw = json.dumps({"v": 1, "id": "frag", "type": "hello",
                          "payload": {}}).encode()
        ws.send(0x1, raw[:10], fin=False)
        ws.send(0x0, raw[10:], fin=True)
        op, payload = ws.recv()
        check("ws 分片重组", op == 0x1
              and json.loads(payload)["id"] == "frag")
        ws.send(0x2, b"\x00\x01")
        op, payload = ws.recv()
        check("ws binary 回拒不断连", op == 0x1
              and json.loads(payload)["error"]["kind"]
              == "protocol_bad_request")
        ws.send(0x1, b"not json")
        op, payload = ws.recv()
        bad_ok = json.loads(payload)["ok"] is False
        again = ws.call({"v": 1, "id": "after", "type": "hello",
                         "payload": {}})
        check("ws 畸形后下一条照常", bad_ok and again["ok"])
        ws.send(0x8, struct.pack(">H", 1000))
        op, payload = ws.recv()
        check("ws close 回 close", op == 0x8)
        ws.sock.close()
    finally:
        srv.shutdown()

    # --- token 面 ---
    srv2, port2 = start(caller="operator", token="s3cret-test")
    try:
        st, _ = post_env(port2, BINADD)
        check("token 面无头 401", st == 401)
        st, resp = post_env(port2, BINADD,
                            {"Authorization": "Bearer s3cret-test"})
        check("token 面 Bearer 放行", st == 200 and resp["ok"])
        st, resp = post_env(port2, BINADD,
                            {"X-Coreshell-Token": "wrong"})
        check("token 错 401", st == 401)
        ws = WS(port2)
        check("ws 无 token 握手 401", ws.status == 401, str(ws.status))
        ws.sock.close()
        ws = WS(port2, {"Authorization": "Bearer s3cret-test"})
        check("ws 带 token 握手 101", ws.status == 101)
        ws.send(0x8, struct.pack(">H", 1000))
        ws.recv()
        ws.sock.close()
    finally:
        srv2.shutdown()

    try:
        http_ws_binding.validate_bind("0.0.0.0", None)
        check("非回环无 token 拒启动", False)
    except ValueError:
        check("非回环无 token 拒启动", True)
    try:
        http_ws_binding.validate_bind("0.0.0.0", "tok")
        http_ws_binding.validate_bind("127.0.0.1", None)
        check("非回环带 token / 回环无 token 放行", True)
    except ValueError:
        check("非回环带 token / 回环无 token 放行", False)

    print(f"\n{len(PASS)}/{len(PASS) + len(FAIL)} passed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
