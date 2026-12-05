#!/usr/bin/env python3
"""Capture README images from real browser viewports using disposable demo data.

Run with the project's Python environment. Chrome/Chromium must be installed.
The script uses Chrome's DevTools protocol and does not add runtime dependencies.
"""
import base64
import hashlib
import io
import json
import math
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from urllib.parse import urlparse
from wsgiref.simple_server import make_server, WSGIRequestHandler

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/screenshots"
sys.path.insert(0, str(ROOT))


class DevTools:
    def __init__(self, address):
        url = urlparse(address)
        self.socket = socket.create_connection((url.hostname, url.port), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        self.socket.sendall((
            f"GET {url.path} HTTP/1.1\r\nHost: {url.netloc}\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        ).encode())
        header = b""
        while not header.endswith(b"\r\n\r\n"):
            header += self.read(1)
        if b"101" not in header.split(b"\r\n")[0]:
            raise RuntimeError("Chrome refused the DevTools connection")
        self.sequence = 0
        self.errors = []
        self.failed_responses = []

    def read(self, length):
        chunks = bytearray()
        while len(chunks) < length:
            chunk = self.socket.recv(length - len(chunks))
            if not chunk:
                raise EOFError("Chrome closed the DevTools connection")
            chunks.extend(chunk)
        return bytes(chunks)

    def receive(self):
        result = bytearray()
        while True:
            first, second = self.read(2)
            length = second & 127
            if length == 126:
                length = struct.unpack("!H", self.read(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self.read(8))[0]
            mask = self.read(4) if second & 128 else None
            data = self.read(length)
            if mask:
                data = bytes(value ^ mask[i % 4] for i, value in enumerate(data))
            if first & 15 == 8:
                raise EOFError("Chrome closed the WebSocket")
            result.extend(data)
            if first & 128:
                return json.loads(result)

    def call(self, method, params=None):
        self.sequence += 1
        data = json.dumps({"id": self.sequence, "method": method, "params": params or {}}).encode()
        length = len(data)
        if length < 126:
            prefix = bytes([0x81, 0x80 | length])
        elif length < 65536:
            prefix = bytes([0x81, 0x80 | 126]) + struct.pack("!H", length)
        else:
            prefix = bytes([0x81, 0x80 | 127]) + struct.pack("!Q", length)
        mask = os.urandom(4)
        self.socket.sendall(prefix + mask + bytes(value ^ mask[i % 4] for i, value in enumerate(data)))
        while True:
            message = self.receive()
            if message.get("method") == "Runtime.exceptionThrown":
                self.errors.append(message["params"]["exceptionDetails"]["text"])
            if message.get("method") == "Network.responseReceived":
                response = message["params"]["response"]
                if response["status"] >= 400:
                    self.failed_responses.append({"url": response["url"], "status": response["status"]})
            if message.get("id") == self.sequence:
                if "error" in message:
                    raise RuntimeError(message["error"])
                return message.get("result", {})

    def evaluate(self, expression):
        result = self.call("Runtime.evaluate", {
            "expression": expression, "returnByValue": True, "awaitPromise": True,
        })
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"])
        return result.get("result", {}).get("value")

    def wait_for(self, expression):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if self.evaluate(expression):
                return
            time.sleep(0.1)
        raise RuntimeError("Browser condition did not become true: " + expression)

    def viewport(self, width=1440, height=1050, mobile=False):
        self.call("Emulation.setDeviceMetricsOverride", {
            "width": width, "height": height, "deviceScaleFactor": 1, "mobile": mobile,
        })

    def settle(self):
        self.evaluate("document.fonts.ready.then(() => true)")
        self.evaluate("Promise.all(Array.from(document.images).map(i => i.decode().catch(() => {})))")
        # Allow resize handlers and initial CSS animations to reach their visible state.
        time.sleep(0.4)

    def navigate(self, base, path):
        self.call("Page.navigate", {"url": base + path})
        expected = path.split("?")[0]
        self.wait_for(f"location.pathname === {json.dumps(expected)} && document.readyState === 'complete'")
        self.settle()

    def capture(self, name, mobile=False):
        if not mobile:
            # Fixed backgrounds and viewport-sized canvases must render at the
            # actual capture height. Expanding a clip beyond the viewport leaves
            # white compositor regions in Chrome. Resize first, then capture only
            # the real viewport. Cap runaway vh-dependent document heights.
            for _ in range(3):
                dimensions = self.evaluate("({height:innerHeight,content:document.documentElement.scrollHeight})")
                height = min(4000, max(1050, math.ceil(dimensions["content"])))
                if height <= dimensions["height"]:
                    break
                self.viewport(height=height)
                self.settle()
        self.evaluate("window.scrollTo(0, 0)")
        self.settle()
        result = self.call("Page.captureScreenshot", {
            "format": "png", "fromSurface": True, "captureBeyondViewport": False,
        })
        data = base64.b64decode(result["data"])
        (OUTPUT / name).write_bytes(data)
        return {"file": name, "viewport": self.evaluate("[innerWidth,innerHeight]"),
                "sha256": hashlib.sha256(data).hexdigest()}


class QuietRequests(WSGIRequestHandler):
    def log_message(self, *_args):
        pass


def main():
    chrome = next((path for name in ("google-chrome", "chromium", "chromium-browser")
                   if (path := shutil.which(name))), None)
    if not chrome:
        raise SystemExit("Install Chrome or Chromium before capturing screenshots.")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ospyral-screenshots-") as temporary:
        workspace = Path(temporary)
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "mysite.settings")
        import django
        from django.conf import settings
        from django.contrib.staticfiles.handlers import StaticFilesHandler
        from django.core.management import call_command
        from django.core.wsgi import get_wsgi_application
        from django.db import connections

        settings.DATABASES["default"]["NAME"] = workspace / "screenshots.sqlite3"
        settings.MEDIA_ROOT = workspace / "media"
        settings.ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
        django.setup()
        from demo.services import ACCOUNTS, DEMO_PASSWORD

        call_command("demo_setup", stdout=io.StringIO())
        server = make_server("127.0.0.1", 0, StaticFilesHandler(get_wsgi_application()), handler_class=QuietRequests)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        browser = None
        tools = None
        try:
            with (workspace / "chrome.log").open("w") as log:
                browser = subprocess.Popen([
                    chrome, "--headless", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
                    "--disable-background-networking", "--disable-component-update", "--disable-sync",
                    "--no-first-run", "--no-default-browser-check", "--remote-debugging-port=0",
                    f"--user-data-dir={workspace / 'chrome'}", "about:blank",
                ], stdout=log, stderr=log)
                port_file = workspace / "chrome/DevToolsActivePort"
                deadline = time.monotonic() + 30
                while not port_file.exists():
                    if browser.poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError("Chrome did not start; see " + str(workspace / "chrome.log"))
                    time.sleep(0.1)
                port = port_file.read_text().splitlines()[0]
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=10) as response:
                    target = next(tab for tab in json.load(response) if tab["type"] == "page")
                tools = DevTools(target["webSocketDebuggerUrl"])
                for domain in ("Page", "Runtime", "Network"):
                    tools.call(domain + ".enable")
                captures = []
                for path, name in (("/", "home"), ("/login/", "login"), ("/register/", "register")):
                    tools.viewport()
                    tools.navigate(base, path)
                    captures.append(tools.capture(name + ".png"))
                tools.navigate(base, "/")
                tools.evaluate("document.querySelector('a[href=\"/login/\"]').click()")
                tools.wait_for("location.pathname === '/login/' && document.readyState === 'complete'")
                credentials = json.dumps({"email": ACCOUNTS["reader"]["email"], "password": DEMO_PASSWORD})
                tools.evaluate(f"Object.entries({credentials}).forEach(([name,value]) => document.querySelector('[name=\"'+name+'\"]').value=value)")
                tools.evaluate("document.querySelector('input[name=\"agree_rules\"]').click()")
                tools.evaluate("document.querySelector('form.auth-form button[type=\"submit\"]').click()")
                tools.wait_for("location.pathname === '/dashboard/' && document.readyState === 'complete'")
                for path, name in (
                    ("/dashboard/", "dashboard"), ("/text-products/catalog/", "catalog"),
                    ("/artwork/store/", "gallery"), ("/edit_profile/", "profile"),
                    ("/portfolio/", "portfolio"), ("/create/", "workshop"),
                    ("/settings/", "settings"), ("/wallets/", "wallets"),
                    ("/text-products/public/1/", "text-detail"), ("/artwork/1/", "art-detail"),
                    ("/buy/text/1/confirm/", "checkout"),
                ):
                    tools.viewport()
                    tools.navigate(base, path)
                    captures.append(tools.capture(name + ".png"))
                tools.evaluate("document.querySelector('input[name=\"agree\"]').click()")
                tools.evaluate("document.querySelector('#confirmSubmit').click()")
                tools.wait_for("document.readyState === 'complete' && document.body.innerText.includes('Заказ оформлен')")
                captures.append(tools.capture("purchase-result.png"))
                for path, name in (("/text-products/1/read/", "reader"), ("/purchases/", "library")):
                    tools.viewport()
                    tools.navigate(base, path)
                    captures.append(tools.capture(name + ".png"))
                tools.viewport(390, 844, mobile=True)
                tools.navigate(base, "/text-products/catalog/")
                captures.append(tools.capture("mobile.png", mobile=True))
                if tools.errors or tools.failed_responses:
                    raise RuntimeError({"javascript_errors": tools.errors, "failed_responses": tools.failed_responses})
                report = {"method": "Real browser viewport captures; resize to content before capturing; never capture beyond viewport",
                          "source_ui_modified": False, "isolated_sample_data": True, "captures": captures,
                          "javascript_errors": tools.errors, "failed_responses": tools.failed_responses}
                (OUTPUT.parent / "screenshot-capture.json").write_text(json.dumps(report, indent=2) + "\n")
                print(f"Captured {len(captures)} screenshots using isolated sample data; no browser errors.")
        finally:
            if tools:
                tools.socket.close()
            if browser:
                browser.terminate()
                try:
                    browser.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    browser.kill()
                    browser.wait()
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
            connections.close_all()


if __name__ == "__main__":
    main()
