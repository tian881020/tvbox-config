# -*- coding: utf-8 -*-
# 小黄书 xchina.co TVBox Python源（用户2026-12-25发来，与2026-12-16已学references/xiaohuangshu.py哈希一致）
# 备件最小修复：base.spider三级继承（原plain版碎光没内容）、补getDependence/action/destroy、localProxy补四项；homeContent原已带list未改。
# 实测2026-12-25我方网络：xchina.co全站Cloudflare 403，home/category/search全空，未能验封面/播放；用户网络可能不同，放[测试]待壳里确认。
# 栏目：日本AV/国产/电影/AI视频/其他+动态series（敏感词过滤）；只GET公开页，不登录不绕CF。
import sys
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append("..")
        from base.spider import Spider as _BaseSpider
    except Exception:
        _BaseSpider = object
import html
import json
import re
import time
from collections import OrderedDict
from urllib.parse import quote, urljoin, urlparse
from urllib.request import Request, urlopen

try:
    import requests
except Exception:
    requests = None


class Spider(_BaseSpider):
    _BLOCK_WORDS = (
        "偷拍", "学生", "萝莉", "强奸", "迷奸", "乱伦", "未成年", "幼女",
        "换脸", "泄露", "流出", "私拍", "街拍", "门事件", "探花", "网曝",
    )
    _CLASSES = [
        ("jav", "日本AV"), ("cn", "国产"), ("movie", "电影"),
        ("ai", "AI视频"), ("other", "其他"),
    ]
    _VALID_MARKERS = ("xChina", "小黄书", "/video-category/", "/video/")

    def __init__(self):
        self.name = "小黄书"
        self.hosts = ["https://xchina.co"]
        self.host = self.hosts[0]
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": self.host + "/",
        }
        self._session = requests.Session() if requests else None
        self._cache = OrderedDict()
        self._meta_cache = OrderedDict()
        self._play_cache = OrderedDict()
        self._cooldown = {}
        self._classes_cache = None
        self._classes_at = 0.0
        self._last_request_at = 0.0

    def getName(self):
        return self.name

    def getDependence(self):
        return []

    def destroy(self):
        return None

    def action(self, action):
        return {}

    def init(self, extend=""):
        hosts = []
        data = extend if isinstance(extend, dict) else {}
        if isinstance(extend, (list, tuple)):
            hosts = [str(x) for x in extend]
        elif isinstance(extend, str):
            text = extend.strip()
            if text.startswith("{"):
                try:
                    data = json.loads(text)
                except Exception:
                    data = {}
            elif text:
                hosts = re.split(r"[,;\s]+", text)
        if data:
            if data.get("host"):
                hosts.append(str(data["host"]))
            extra = data.get("hosts", [])
            hosts += [str(x) for x in extra] if isinstance(extra, (list, tuple)) else [str(extra)]
        cleaned = []
        for host in hosts:
            host = host.strip().rstrip("/")
            if host.startswith("http://"):
                host = "https://" + host[7:]
            if re.fullmatch(r"https://[A-Za-z0-9.-]+(?::\d+)?", host) and host not in cleaned:
                cleaned.append(host)
        if cleaned:
            self.hosts = cleaned + [h for h in self.hosts if h not in cleaned]
            self.host = self.hosts[0]
            self.headers["Referer"] = self.host + "/"
            self._cache.clear()
            self._classes_cache = None
        return None

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|mkv|flv|avi|mov|ts)(\?|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    @staticmethod
    def _clean(value):
        value = re.sub(r"<script\b[^>]*>.*?</script>", " ", str(value or ""), flags=re.I | re.S)
        value = re.sub(r"<style\b[^>]*>.*?</style>", " ", value, flags=re.I | re.S)
        value = re.sub(r"<[^>]+>", " ", value)
        return re.sub(r"\s+", " ", html.unescape(value).replace("\xa0", " ")).strip()

    def _blocked(self, text):
        return any(word in str(text or "") for word in self._BLOCK_WORDS)

    def _abs(self, url, host=None):
        url = html.unescape(str(url or "").strip())
        if not url:
            return ""
        if url.startswith("//"):
            return "https:" + url
        return urljoin((host or self.host) + "/", url)

    def _valid_page(self, text):
        return bool(text) and any(marker in text for marker in self._VALID_MARKERS)

    def _cache_get(self, url):
        item = self._cache.get(url)
        if not item or time.time() > item[0]:
            self._cache.pop(url, None)
            return ""
        self._cache.move_to_end(url)
        return item[1]

    def _cache_put(self, url, text):
        self._cache[url] = (time.time() + 600, text)
        self._cache.move_to_end(url)
        while len(self._cache) > 128:
            self._cache.popitem(last=False)

    def _fetch_once(self, url, referer=None):
        headers = dict(self.headers)
        if referer:
            headers["Referer"] = referer
        if self._session is not None:
            resp = self._session.get(url, headers=headers, timeout=12)
            resp.raise_for_status()
            return resp.content[: 2 * 1024 * 1024].decode(resp.encoding or "utf-8", "replace"), resp.url
        req = Request(url, headers=headers)
        with urlopen(req, timeout=12) as resp:
            return resp.read(2 * 1024 * 1024).decode("utf-8", "replace"), resp.geturl()

    def _fetch(self, path, use_cache=True, referer=None):
        deadline = time.time() + 25
        now = time.time()
        candidates = [h for h in self.hosts if self._cooldown.get(h, 0) <= now] or list(self.hosts)
        candidates.sort(key=lambda h: 0 if h == self.host else 1)
        candidates = candidates + candidates
        for attempt, host in enumerate(candidates):
            if time.time() > deadline:
                break
            if attempt == len(candidates) // 2 and len(candidates) > 1:
                time.sleep(1.5)
            url = self._abs(path, host)
            if use_cache:
                cached = self._cache_get(url)
                if cached:
                    return cached
            wait = 0.35 - (time.time() - self._last_request_at)
            if wait > 0:
                time.sleep(wait)
            try:
                raw, final_url = self._fetch_once(url, referer)
            except Exception:
                self._cooldown[host] = time.time() + 120
                self._last_request_at = time.time()
                continue
            self._last_request_at = time.time()
            if not self._valid_page(raw):
                self._cooldown[host] = time.time() + 120
                continue
            final_host = "{}://{}".format(urlparse(final_url).scheme, urlparse(final_url).netloc)
            if final_host != host and self._valid_page(raw):
                if final_host not in self.hosts:
                    self.hosts.insert(0, final_host)
                self.host = final_host
                self.headers["Referer"] = self.host + "/"
            else:
                self.host = host
            if use_cache:
                self._cache_put(url, raw)
            return raw
        return ""

    def _classes(self):
        if self._classes_cache and time.time() - self._classes_at < 3600:
            return self._classes_cache
        classes = [{"type_id": tid, "type_name": name} for tid, name in self._CLASSES]
        page_html = self._fetch("/categories")
        found, seen = [], set()
        for sid, name in re.findall(r'href="/video-series/(\d+)"[^>]*>(.*?)</a>', page_html, re.S):
            name = self._clean(name)
            name = re.sub(r"\s*\d[\d,]*\s*$", "", name).strip()
            if not name or sid in seen or self._blocked(name) or len(name) > 20:
                continue
            seen.add(sid)
            found.append({"type_id": "series-" + sid, "type_name": name})
        if len(found) >= 5:
            classes = classes + found
        self._classes_cache = classes
        self._classes_at = time.time()
        return classes

    def _remember_meta(self, item):
        self._meta_cache[item["vod_id"]] = dict(item)
        self._meta_cache.move_to_end(item["vod_id"])
        while len(self._meta_cache) > 512:
            self._meta_cache.popitem(last=False)

    def _parse_cards(self, page_html):
        items, seen = [], set()
        for m in re.finditer(r'<a[^>]+href="/video/([0-9a-f]{13})"[^>]*>(.*?)</a>', page_html, re.S):
            vod_id, inner = m.group(1), m.group(2)
            if vod_id in seen:
                continue
            title = ""
            alt_m = re.search(r'<img[^>]+alt="([^"]+)"', inner)
            if alt_m:
                title = html.unescape(alt_m.group(1)).strip()
            if not title:
                title = self._clean(inner)
            title = re.sub(r"\s*\d{1,3}:\d{2}(?::\d{2})?\s*$", "", title).strip()
            if not title or self._blocked(title):
                continue
            pic = ""
            pic_m = re.search(r'<img[^>]+src="([^"]+)"', inner)
            if pic_m:
                pic = self._abs(pic_m.group(1))
            tail = self._clean(page_html[m.end():m.end() + 500])
            remarks = ""
            dur_m = re.search(r"(\d{1,3}:\d{2}(?::\d{2})?(?:\s*/\s*\d+段)?)", self._clean(inner) + " " + tail)
            date_m = re.search(r"(\d{4}-\d{2}-\d{2})", tail)
            if dur_m:
                remarks = dur_m.group(1)
            elif date_m:
                remarks = date_m.group(1)
            if not pic and not remarks:
                continue
            seen.add(vod_id)
            item = {"vod_id": vod_id, "vod_name": title, "vod_pic": pic, "vod_remarks": remarks}
            items.append(item)
            self._remember_meta(item)
        return items

    @staticmethod
    def _pagination(page_html, page, item_count):
        total_m = re.search(r"共\s*([\d,]+)\s*部", page_html)
        pages_m = re.search(r"共\s*([\d,]+)\s*页", page_html)
        total = int(total_m.group(1).replace(",", "")) if total_m else item_count
        pagecount = int(pages_m.group(1).replace(",", "")) if pages_m else page
        return pagecount, total

    @staticmethod
    def _page_result(items, page, pagecount, total, size):
        return {"list": items, "page": page, "pagecount": max(page, pagecount),
                "limit": size, "total": max(len(items), total)}

    def homeContent(self, filter=False):
        page_html = self._fetch("/videos/new") or self._fetch("/")
        return {"class": self._classes(), "list": self._parse_cards(page_html)}

    def homeVideoContent(self):
        return {"list": self._parse_cards(self._fetch("/videos/new"))}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        tid = str(tid or "").strip()
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        if tid.startswith("series-") and tid[7:].isdigit():
            path = "/video-series/{}".format(tid[7:])
        elif re.fullmatch(r"[a-z]+", tid):
            path = "/video-category/{}".format(tid)
        else:
            return self._page_result([], pg, pg, 0, 23)
        if pg > 1:
            path += "/{}".format(pg)
        page_html = self._fetch(path)
        items = self._parse_cards(page_html)
        pagecount, total = self._pagination(page_html, pg, len(items))
        return self._page_result(items, pg, pagecount, total, 23)

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vod_id = str(ids[0]) if ids else ""
        else:
            vod_id = str(ids or "").split(",")[0].strip()
        if not re.fullmatch(r"[0-9a-f]{13}", vod_id):
            return {"list": []}
        meta = self._meta_cache.get(vod_id, {})
        skeleton = {
            "vod_id": vod_id, "vod_name": meta.get("vod_name") or vod_id,
            "vod_pic": meta.get("vod_pic") or "https://r2.xchina.download/cover/{}.webp".format(vod_id),
            "vod_remarks": meta.get("vod_remarks", ""),
            "vod_year": "", "vod_area": "", "vod_director": "", "vod_actor": "",
            "type_name": "", "vod_content": "",
            "vod_play_from": "在线播放",
            "vod_play_url": "在线播放${}-1".format(vod_id),
        }
        page_html = self._fetch("/video/" + vod_id)
        if not page_html:
            return {"list": [skeleton]}
        title_m = re.search(r"<h1[^>]*>(.*?)</h1>", page_html, re.S)
        title = self._clean(title_m.group(1)) if title_m else ""
        if title and self._blocked(title):
            return {"list": []}
        actors = []
        for name in re.findall(r'href="/model/[^"]+"[^>]*>(.*?)</a>', page_html, re.S):
            name = self._clean(name)
            if name and name not in actors:
                actors.append(name)
        parts = sorted({int(n) for n in re.findall(r"第\s*(\d+)\s*部分", page_html)})
        if len(parts) > 1:
            skeleton["vod_play_url"] = "#".join(
                "第{}部分${}-{}".format(n, vod_id, n) for n in parts)
        skeleton["vod_name"] = title or skeleton["vod_name"]
        skeleton["vod_actor"] = " ".join(actors[:10])
        return {"list": [skeleton]}

    def _probe_media(self, url, headers):
        try:
            probe_headers = dict(headers)
            probe_headers["Range"] = "bytes=0-1023"
            if self._session is not None:
                resp = self._session.get(url, headers=probe_headers, timeout=10)
                status, data = resp.status_code, resp.content[:1024]
                ctype = resp.headers.get("Content-Type", "")
            else:
                req = Request(url, headers=probe_headers)
                with urlopen(req, timeout=10) as resp:
                    status, data = resp.status, resp.read(1024)
                    ctype = resp.headers.get("Content-Type", "")
        except Exception as exc:
            return getattr(exc, "code", None) not in (403, 404, 410)
        if status in (403, 404, 410):
            return False
        if data.lstrip().startswith(b"#EXTM3U"):
            return True
        return "video" in ctype or b"ftyp" in data[:16]

    def playerContent(self, flag, id, vipFlags=None):
        m = re.search(r"([0-9a-f]{13})(?:-(\d+))?", str(id or ""))
        if not m:
            return {"parse": 1, "url": self.host + "/", "header": dict(self.headers)}
        vod_id = m.group(1)
        key = "{}-{}".format(vod_id, m.group(2) or "1")
        cached = self._play_cache.get(key)
        if cached and time.time() < cached[0]:
            return dict(cached[1])
        headers = dict(self.headers)
        headers["Referer"] = self._abs("/video/" + vod_id)
        page_html = self._fetch("/video/" + vod_id, use_cache=False)
        result = {"parse": 1, "url": self._abs("/video/" + vod_id), "header": headers}
        direct = re.search(r'https?://[^\s"\'<>]+\.(?:m3u8|mp4)(?:\?[^\s"\'<>]*)?', page_html, re.I)
        if direct and self.isVideoFormat(direct.group(0)):
            media = html.unescape(direct.group(0))
            if self._probe_media(media, headers):
                result = {"parse": 0, "url": media, "header": headers}
        self._play_cache[key] = (time.time() + 600, dict(result))
        while len(self._play_cache) > 128:
            self._play_cache.popitem(last=False)
        return result

    def searchContent(self, key, quick=False, pg=1):
        key = str(key or "").strip()
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        if not key or self._blocked(key):
            return self._page_result([], pg, pg, 0, 23)
        path = "/search?type=&q=" + quote(key, safe="")
        if pg > 1:
            path += "&page={}".format(pg)
        page_html = self._fetch(path)
        items = self._parse_cards(page_html)
        pagecount, total = self._pagination(page_html, pg, len(items))
        if not total:
            total = len(items)
        return self._page_result(items, pg, pagecount, total, 23)

    def searchContentPage(self, key, quick=False, pg=1):
        return self.searchContent(key, quick, pg)

    def localProxy(self, param):
        return [404, "text/plain; charset=utf-8", b"not found", {}]
