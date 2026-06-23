# -*- coding: utf-8 -*-
"""Shopee Open Platform v2 helpers (local server only)."""
import hashlib
import hmac
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request


def parse_item_url(url):
    """Extract (shop_id, item_id) from Shopee product URLs."""
    if not url:
        return None, None
    patterns = [
        r"[./-]i\.(\d+)\.(\d+)",
        r"/product/(\d+)/(\d+)",
    ]
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return int(m.group(1)), int(m.group(2))
    return None, None


def _sign(partner_key, partner_id, path, timestamp, access_token, shop_id=None):
    base = f"{partner_id}{path}{timestamp}{access_token}{shop_id or ''}"
    return hmac.new(
        partner_key.encode("utf-8"),
        base.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _request(path, params, cfg):
    partner_id = int(cfg["partner_id"])
    partner_key = (cfg.get("partner_key") or "").strip()
    access_token = (cfg.get("access_token") or "").strip()
    shop_id = int(cfg["shop_id"])
    host = (cfg.get("host") or "https://partner.shopeemobile.com").rstrip("/")

    if not partner_key or not access_token:
        raise ValueError("请在 api_config.json 配置 partner_key 与 access_token")

    timestamp = int(time.time())
    sign = _sign(partner_key, partner_id, path, timestamp, access_token, shop_id)
    query = {
        "partner_id": partner_id,
        "timestamp": timestamp,
        "sign": sign,
        "access_token": access_token,
        "shop_id": shop_id,
        **params,
    }
    url = f"{host}{path}?{urllib.parse.urlencode(query)}"
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("error"):
        raise ValueError(data.get("message") or str(data.get("error")))
    return data.get("response") or data


def fetch_item_listing(cfg, item_id, shop_id=None):
    """Fetch base + extra info for one item."""
    item_id = int(item_id)
    if shop_id and int(cfg.get("shop_id", 0)) != int(shop_id):
        pass  # use token's shop; item must belong to authorized shop

    base_path = "/api/v2/product/get_item_base_info"
    extra_path = "/api/v2/product/get_item_extra_info"
    id_str = str(item_id)

    base = _request(base_path, {"item_id_list": id_str}, cfg)
    extra = _request(extra_path, {"item_id_list": id_str}, cfg)

    item_list = (base.get("item_list") or []) if isinstance(base, dict) else []
    extra_list = (extra.get("item_list") or []) if isinstance(extra, dict) else []
    if not item_list:
        raise ValueError("未找到商品，请确认 item_id 与 shop 授权")

    item = item_list[0]
    ex = extra_list[0] if extra_list else {}

    price_info = item.get("price_info") or {}
    price = price_info.get("current_price") or price_info.get("original_price")
    if price is not None:
        price = float(price) / 100000 if float(price) > 100000 else float(price)

    stock = (item.get("stock_info_v2") or {}).get("summary_info") or {}
    images = item.get("image") or {}
    image_url = (images.get("image_url_list") or images.get("image_id_list") or [None])[0]

    return {
        "item_id": item.get("item_id") or item_id,
        "item_name": item.get("item_name") or "",
        "item_sku": item.get("item_sku") or "",
        "price": price,
        "currency": item.get("currency") or "",
        "item_status": item.get("item_status") or "",
        "weight_g": item.get("weight"),
        "sale": ex.get("sale"),
        "views": ex.get("views"),
        "likes": ex.get("likes"),
        "rating_star": ex.get("rating_star"),
        "comment_count": ex.get("comment_count"),
        "image_url": image_url,
    }


def fetch_from_url(cfg, url):
    shop_id, item_id = parse_item_url(url)
    if not item_id:
        raise ValueError("无法从链接解析 item_id，请检查 Shopee 商品 URL")
    listing = fetch_item_listing(cfg, item_id, shop_id)
    listing["shop_id"] = shop_id
    listing["source_url"] = url
    return listing
