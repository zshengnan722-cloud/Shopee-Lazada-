# -*- coding: utf-8 -*-
"""Local API server: static files + Shopee Open API proxy + CSV-friendly endpoints."""
import json
import os
import urllib.error
import urllib.request
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

from shopee_api import fetch_from_url, parse_item_url

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "api_config.json"
PORT = 8765


def load_config():
    if not CONFIG_PATH.exists():
        return {}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def shopee_status(cfg):
    s = cfg.get("shopee") or {}
    ok = all(str(s.get(k) or "").strip() for k in ("partner_id", "partner_key", "shop_id", "access_token"))
    return {
        "configured": ok,
        "partner_id": s.get("partner_id") or "",
        "shop_id": s.get("shop_id") or "",
        "host": s.get("host") or "https://partner.shopeemobile.com",
        "has_partner_key": bool(str(s.get("partner_key") or "").strip()),
        "has_access_token": bool(str(s.get("access_token") or "").strip()),
    }


def json_response(handler, code, obj):
    body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def read_json_body(handler):
    length = int(handler.headers.get("Content-Length", 0))
    raw = handler.rfile.read(length).decode("utf-8") if length else "{}"
    return json.loads(raw) if raw.strip() else {}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        if self.path == "/api/shopee/status":
            json_response(self, 200, {"ok": True, **shopee_status(load_config())})
            return
        return super().do_GET()

    def do_POST(self):
        if self.path == "/api/shopee/save-config":
            try:
                payload = read_json_body(self)
                cfg = load_config()
                shopee = cfg.setdefault("shopee", {})
                for key in ("partner_id", "shop_id", "access_token", "host"):
                    if key in payload and payload[key] is not None:
                        shopee[key] = str(payload[key]).strip()
                if payload.get("partner_key"):
                    shopee["partner_key"] = str(payload["partner_key"]).strip()
                save_config(cfg)
                json_response(self, 200, {"ok": True, **shopee_status(cfg)})
            except Exception as e:
                json_response(self, 500, {"ok": False, "error": str(e)})
            return

        if self.path == "/api/shopee/fetch-item":
            try:
                payload = read_json_body(self)
                cfg = load_config()
                shopee = cfg.get("shopee") or {}
                url = (payload.get("url") or "").strip()
                item_id = payload.get("item_id")
                if url:
                    listing = fetch_from_url(shopee, url)
                elif item_id:
                    from shopee_api import fetch_item_listing
                    listing = fetch_item_listing(shopee, item_id)
                    listing["source_url"] = ""
                else:
                    raise ValueError("请提供商品链接 url")
                json_response(self, 200, {"ok": True, "listing": listing})
            except urllib.error.HTTPError as e:
                err = e.read().decode("utf-8", errors="replace")[:400]
                json_response(self, 500, {"ok": False, "error": f"Shopee API HTTP {e.code}: {err}"})
            except Exception as e:
                json_response(self, 500, {"ok": False, "error": str(e)})
            return

        if self.path == "/api/shopee/parse-url":
            try:
                payload = read_json_body(self)
                url = (payload.get("url") or "").strip()
                shop_id, item_id = parse_item_url(url)
                if not item_id:
                    raise ValueError("无法解析链接")
                json_response(self, 200, {"ok": True, "shop_id": shop_id, "item_id": item_id})
            except Exception as e:
                json_response(self, 500, {"ok": False, "error": str(e)})
            return

        self.send_error(404)

    def log_message(self, fmt, *args):
        print("[%s] %s" % (self.log_date_time_string(), fmt % args))


def main():
    os.chdir(ROOT)
    server = HTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Toolbox server: http://127.0.0.1:{PORT}")
    print("Edit api_config.json for Shopee partner_key / access_token")
    print("Press Ctrl+C to stop")
    server.serve_forever()


if __name__ == "__main__":
    main()
