#!/usr/bin/env python3
"""核壳原生协议 HTTP/WebSocket 绑定(协议第15节)。

信封与传输分离:本文件只是传输皮,语义全部走 native_protocol.handle,
与 stdio JSON Lines 同一请求同一响应,不新增字段、不改拒绝口径。

HTTP:POST /coreshell,body 是一个请求信封 JSON,回一个响应信封 JSON。
  状态码只标传输层结果,body 恒为信封:ok 200 / protocol_* 错误 400 /
  核拒绝 422 / 畸形 JSON 400 / Content-Type 非 JSON 415 / 超限 413。
  GET /health 回协议名与启动身份,其余 GET 405。
WebSocket:GET /ws 升级(RFC6455,标准库手写帧),一条 text 消息 =
  一个请求信封,回一条 text 响应信封;ping 回 pong,close 回 close,
  binary 与畸形 JSON 回 protocol_bad_request 信封不断连接,
  分片消息重组,超限消息以 1009 关闭。
身份只由启动参数 --caller/--profile 定,payload 自报不一致由
native_protocol 以 protocol_privilege 拒;query 里带 caller/profile/
grants 同样拒,不给消息留第二条身份通道。
默认绑 127.0.0.1;绑非回环地址必须带 --token(或环境变量
CORESHELL_TOKEN),否则拒启动——无鉴权的核调用面不许裸奔到局域网。
token 经 Authorization: Bearer <token> 或 X-Coreshell-Token 头传,
HTTP 与 WS 握手同口径。TLS 不在本绑定内:要加密在前面放反代,
本文件不冒充已加密。
"""
import argparse
import base64
import hashlib
import json
import os
import struct
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cores import native_protocol

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_BODY = 1_000_000
LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def _envelope_error(kind, message, rid=None):
    return {"v": 1, "id": rid, "ok": False,
            "error": {"kind": kind, "message": message}, "meta": {}}


def validate_bind(host, token):
    if host not in LOOPBACK and not token:
        raise ValueError(
            f"绑非回环地址 {host} 必须带 token(--token 或 CORESHELL_TOKEN),"
            "无鉴权不启动")


def _status_for(resp):
    if resp.get("ok"):
        return 200
    kind = (resp.get("error") or {}).get("kind", "")
    return 400 if kind.startswith("protocol_") else 422


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "CoreShell/1"

    # --- helpers -----------------------------------------------------
    def log_message(self, *a):  # 静默,不把请求打进日志
        pass

    def _send_json(self, status, obj):
        body = json.dumps(obj, ensure_ascii=False, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def _authed(self):
        token = self.server.coreshell_token
        if not token:
            return True
        auth = self.headers.get("Authorization", "")
        if auth == f"Bearer {token}":
            return True
        return self.headers.get("X-Coreshell-Token", "") == token

    def _identity_query_reject(self, parsed):
        qs = parse_qs(parsed.query)
        bad = [k for k in ("caller", "profile", "grants") if k in qs]
        if bad:
            self._send_json(400, _envelope_error(
                "protocol_privilege",
                f"query 带身份字段 {bad},身份只由启动参数定"))
            return True
        return False

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers",
                         "Authorization, Content-Type, X-Coreshell-Token")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Length", "0")
        self.end_headers()

    # --- HTTP --------------------------------------------------------
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/ws":
            return self._ws_upgrade(parsed)
        if parsed.path == "/health":
            if not self._authed():
                return self._send_json(401, _envelope_error(
                    "protocol_privilege", "token 缺失或不对"))
            return self._send_json(200, {
                "ok": True, "protocol": native_protocol.PROTOCOL,
                "caller": self.server.coreshell_caller,
                "profile": self.server.coreshell_profile,
                "bindings": ["http", "websocket"]})
        self._send_json(405, _envelope_error(
            "protocol_bad_request",
            "只认 POST /coreshell、GET /health、GET /ws 升级"))

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path not in ("/coreshell", "/"):
            return self._send_json(404, _envelope_error(
                "protocol_bad_request", f"未知路径 {parsed.path}"))
        if not self._authed():
            return self._send_json(401, _envelope_error(
                "protocol_privilege", "token 缺失或不对"))
        if self._identity_query_reject(parsed):
            return
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip()
        if ctype != "application/json":
            return self._send_json(415, _envelope_error(
                "protocol_bad_request",
                f"Content-Type 须 application/json,收到 {ctype or '无'}"))
        length = self.headers.get("Content-Length")
        if length is None:
            return self._send_json(411, _envelope_error(
                "protocol_bad_request", "须带 Content-Length,不支持 chunked"))
        try:
            n = int(length)
        except ValueError:
            return self._send_json(400, _envelope_error(
                "protocol_bad_request", "Content-Length 不是整数"))
        if n > MAX_BODY:
            # 先把已声明的 body 读完(封顶 8MB,防超大声明拖住连接)
            # 再回 413:直接关连接会让还在发送的客户端吃 BrokenPipe,
            # 响应也读不到。超封顶的剩余部分放弃,回完即关。
            self.close_connection = True
            remaining = min(n, 8 * MAX_BODY)
            try:
                self.connection.settimeout(2)
                while remaining > 0:
                    chunk = self.rfile.read(min(65536, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
            except (ConnectionError, BrokenPipeError, OSError):
                pass
            return self._send_json(413, _envelope_error(
                "protocol_bad_request", f"body 超 {MAX_BODY} 字节上限"))
        raw = self.rfile.read(n)
        try:
            req = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            return self._send_json(400, _envelope_error(
                "protocol_bad_request", f"JSON 解析失败: {e}"))
        resp = native_protocol.handle(
            req, caller=self.server.coreshell_caller,
            profile=self.server.coreshell_profile)
        self._send_json(_status_for(resp), resp)

    # --- WebSocket ---------------------------------------------------
    def _ws_upgrade(self, parsed):
        if not self._authed():
            return self._send_json(401, _envelope_error(
                "protocol_privilege", "token 缺失或不对"))
        if self._identity_query_reject(parsed):
            return
        key = self.headers.get("Sec-WebSocket-Key")
        upgrade = (self.headers.get("Upgrade") or "").lower()
        conn = (self.headers.get("Connection") or "").lower()
        if upgrade != "websocket" or "upgrade" not in conn or not key:
            return self._send_json(400, _envelope_error(
                "protocol_bad_request",
                "WS 升级须 Upgrade: websocket + Connection: Upgrade + "
                "Sec-WebSocket-Key"))
        accept = base64.b64encode(hashlib.sha1(
            (key + WS_GUID).encode()).digest()).decode()
        self.send_response(101, "Switching Protocols")
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.close_connection = True
        self._ws_loop()

    def _ws_send(self, opcode, payload: bytes):
        head = bytes([0x80 | opcode])
        n = len(payload)
        if n < 126:
            head += bytes([n])
        elif n < 65536:
            head += bytes([126]) + struct.pack(">H", n)
        else:
            head += bytes([127]) + struct.pack(">Q", n)
        self.connection.sendall(head + payload)

    def _ws_read_exact(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.rfile.read(n - len(buf))
            if not chunk:
                raise ConnectionError("ws closed")
            buf += chunk
        return buf

    def _ws_read_frame(self):
        b0, b1 = self._ws_read_exact(2)
        fin, opcode = bool(b0 & 0x80), b0 & 0x0F
        masked, n = bool(b1 & 0x80), b1 & 0x7F
        if n == 126:
            n = struct.unpack(">H", self._ws_read_exact(2))[0]
        elif n == 127:
            n = struct.unpack(">Q", self._ws_read_exact(8))[0]
        mask = self._ws_read_exact(4) if masked else None
        payload = self._ws_read_exact(n) if n else b""
        if mask:
            payload = bytes(c ^ mask[i % 4] for i, c in enumerate(payload))
        return fin, opcode, masked, payload

    def _ws_reply_envelope(self, resp):
        self._ws_send(0x1, json.dumps(
            resp, ensure_ascii=False, default=str).encode())

    def _ws_loop(self):
        frag_op, frag = None, b""
        try:
            while True:
                fin, opcode, masked, payload = self._ws_read_frame()
                if not masked:  # RFC6455:客户端帧必须掩码
                    self._ws_send(0x8, struct.pack(">H", 1002))
                    return
                if opcode == 0x8:  # close
                    self._ws_send(0x8, payload[:2])
                    return
                if opcode == 0x9:  # ping
                    self._ws_send(0xA, payload)
                    continue
                if opcode == 0xA:  # pong
                    continue
                if opcode in (0x1, 0x2):
                    if frag_op is not None:
                        self._ws_send(0x8, struct.pack(">H", 1002))
                        return
                    frag_op, frag = opcode, payload
                elif opcode == 0x0:  # continuation
                    if frag_op is None:
                        self._ws_send(0x8, struct.pack(">H", 1002))
                        return
                    frag += payload
                else:
                    self._ws_send(0x8, struct.pack(">H", 1002))
                    return
                if len(frag) > MAX_BODY:
                    self._ws_send(0x8, struct.pack(">H", 1009))
                    return
                if not fin:
                    continue
                msg_op, msg = frag_op, frag
                frag_op, frag = None, b""
                if msg_op == 0x2:
                    self._ws_reply_envelope(_envelope_error(
                        "protocol_bad_request",
                        "只认 text 信封,binary 不收"))
                    continue
                try:
                    req = json.loads(msg.decode("utf-8"))
                except (ValueError, UnicodeDecodeError) as e:
                    self._ws_reply_envelope(_envelope_error(
                        "protocol_bad_request", f"JSON 解析失败: {e}"))
                    continue
                resp = native_protocol.handle(
                    req, caller=self.server.coreshell_caller,
                    profile=self.server.coreshell_profile)
                self._ws_reply_envelope(resp)
        except (ConnectionError, BrokenPipeError, OSError):
            return


def make_server(host="127.0.0.1", port=8765, caller="external",
                profile=None, token=None):
    validate_bind(host, token)
    srv = ThreadingHTTPServer((host, port), _Handler)
    srv.daemon_threads = True
    srv.coreshell_caller = caller
    srv.coreshell_profile = profile
    srv.coreshell_token = token
    return srv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--caller", default="external")
    ap.add_argument("--profile", default=None)
    ap.add_argument("--token", default=os.environ.get("CORESHELL_TOKEN"))
    args = ap.parse_args()
    try:
        srv = make_server(args.host, args.port, args.caller,
                          args.profile, args.token)
    except ValueError as e:
        sys.exit(str(e))
    print(f"coreshell/1 http+ws on {args.host}:{args.port} "
          f"caller={args.caller} profile={args.profile} "
          f"token={'有' if args.token else '无(仅回环)'}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
