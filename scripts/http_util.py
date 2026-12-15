"""세 로컬 서버(home_server.py·server.py·split_server.py)가 같이 쓰는 HTTP 처리.

응답 쓰기(JSON·파일·Range 영상), 요청 읽기(경로·쿼리·본문), web/ 정적 파일, 서버 띄우기를 한 곳에 둔다 -
예전엔 세 서버가 같은 메서드를 따로 들고 있어서 한쪽만 고쳐지는 일이 생겼다(검토 서버만 JSON에
no-store가 빠져 있었고, /static/ 경로 탈출 검사는 어디에도 없었다).
"""
from __future__ import annotations
import json
import mimetypes
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HOST = "127.0.0.1"
_CHUNK = 1 << 20
# 브라우저가 다른 위치로 탐색하며 끊은 요청 - 정상이라 오류로 남기지 않는다
_CLIENT_GONE = (BrokenPipeError, ConnectionResetError, TimeoutError, OSError)


class BadRequest(ValueError):
    """요청 본문·헤더가 잘못됐다 - 400으로 돌려준다."""


class BaseHandler(BaseHTTPRequestHandler):
    # None: 접속 로그를 전부 끈다. 문자열 튜플: 요청 줄에 그중 하나가 들어 있으면 끈다(나머지는 남긴다).
    QUIET: tuple[str, ...] | None = None

    def log_message(self, format, *args):  # noqa: A002 - stdlib signature
        if self.QUIET is None:
            return
        req = str(args[0] if args else "")
        if not any(q in req for q in self.QUIET):
            super().log_message(format, *args)

    # ------------------------------------------------------------------ 요청 읽기
    @property
    def route(self) -> str:
        """쿼리를 뺀 경로."""
        return urlsplit(self.path).path

    def query(self, name: str, default: str = "") -> str:
        return (parse_qs(urlsplit(self.path).query).get(name) or [default])[0]

    def query_dict(self) -> dict[str, str]:
        return {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}

    def content_length(self) -> int:
        try:
            return max(0, int(self.headers.get("Content-Length") or 0))
        except ValueError:
            raise BadRequest("Content-Length가 올바르지 않습니다")

    def read_body(self) -> bytes:
        return self.rfile.read(self.content_length())

    def json_body(self) -> dict:
        """본문 JSON 객체. 비어 있으면 {}. JSON 객체가 아니면 BadRequest."""
        raw = self.read_body()
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            raise BadRequest("요청 본문이 JSON이 아닙니다")
        if not isinstance(data, dict):
            raise BadRequest("요청 본문은 JSON 객체여야 합니다")
        return data

    # ------------------------------------------------------------------ 응답 쓰기
    def send_bytes(self, data: bytes, ctype: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, obj, status: int = 200) -> None:
        self.send_bytes(json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8", status)

    def send_file(self, path: Path, ctype: str | None = None, fallback: str = "application/octet-stream") -> None:
        """ctype을 안 주면 확장자로 짐작하고, 모르는 확장자면 fallback."""
        self.send_bytes(path.read_bytes(), ctype or mimetypes.guess_type(str(path))[0] or fallback)

    def send_html(self, path: Path) -> None:
        self.send_file(path, "text/html; charset=utf-8")

    def send_no_content(self) -> None:
        self.send_response(204)
        self.end_headers()

    def send_redirect(self, location: str) -> None:
        self.send_response(302)
        self.send_header("Location", location)
        self.end_headers()

    def send_static(self, root: Path, rel: str) -> None:
        """root 아래 파일만 내보낸다. BaseHTTPRequestHandler는 경로의 `..`를 정리하지 않아서
        `/static/../.env`처럼 root 밖(API 키가 든 .env 등)을 가리키는 요청을 여기서 막는다."""
        root = root.resolve()
        f = (root / rel).resolve()
        if not f.is_relative_to(root) or not f.is_file():
            return self.send_error(404)
        self.send_file(f)

    def send_range(self, path: Path, ctype: str = "video/mp4") -> None:
        """Range 요청을 받아 파일 일부를 보낸다 - 없으면 <video>가 탐색(seek)을 못 한다.
        범위를 읽을 수 없으면(여러 범위, 숫자가 아님) 전체를 보내고, 파일 밖이면 416."""
        size = path.stat().st_size
        start, end, status = 0, size - 1, 200
        rng = self.headers.get("Range") or ""
        if rng.startswith("bytes=") and "," not in rng:
            a, _, b = rng[6:].strip().partition("-")
            try:
                if a:
                    start, end = int(a), min(int(b), size - 1) if b else size - 1
                elif b:
                    start = max(0, size - int(b))
                else:
                    raise ValueError
                status = 206
            except ValueError:
                start, end, status = 0, size - 1, 200
            if status == 206 and (start >= size or start > end):
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with open(path, "rb") as f:
            f.seek(start)
            remaining = length
            try:
                while remaining > 0:
                    chunk = f.read(min(_CHUNK, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            except _CLIENT_GONE:
                pass


# 영상을 Range로 내보내는 핸들러에 붙인다(검토·분할 화면). 짧은 컷이 몰린 구간을 재생하면 플레이어가
# 탐색을 연달아 하며 진행 중인 /media 요청을 버리는데, 시간 제한이 없으면 아무도 안 읽는 소켓의
# wfile.write()에 스레드가 영원히 묶여 쌓이고 재생이 한 시각에 멈춘다(2026-09-29). 시간 제한이 있으면
# 스레드가 포기하고 연결을 풀어 같은 범위의 새 요청이 성공한다. 홈 서버에는 붙이지 않는다 - 수 GB
# 업로드의 rfile.read()에도 소켓 동작마다 걸리기 때문이다.
MEDIA_SOCKET_TIMEOUT = 10


def run_server(handler_cls: type[BaseHandler], port: int, open_browser: bool, label: str, note: str = "") -> None:
    """127.0.0.1:port에 띄우고 Ctrl-C까지 돈다."""
    httpd = ThreadingHTTPServer((HOST, port), handler_cls)
    url = f"http://{HOST}:{port}/"
    print(f"{label}: {url}{note}")
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
