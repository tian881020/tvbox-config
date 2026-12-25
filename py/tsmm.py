# -*- coding: utf-8 -*-
# TSMM (tsmm) - single-file spider for Py影视/TVBox (type=3), FIXED 2026-12-25
# Entry: https://www.tsmm3.boats/tsmm/
# Fix notes vs previous version:
#  - PURE stdlib urllib only (requests/urllib3 removed: on-phone Chaquopy
#    requests could hang/SSL-fail and was tried first, so urllib never ran).
#  - Entry domain first (previous put the Cloudflare-blocked redirect target
#    meiniwtan.surf first, wasting the first 5s on every call); the host
#    that actually answers is remembered and preferred afterwards.
#  - Accept-Encoding: identity + gzip fallback (urllib does not auto-decode).
#  - Home is an instant snapshot, network only in a background thread;
#    category/search/detail/player bounded by a 10s total budget,
#    single request 5s, mobile UA. Failures return a visible error item.
#  - Strong filter (minor / voyeur / incest / non-consent) on categories,
#    titles, search keywords and detail. If most discovered categories
#    hit the filter, the site is treated as selling that content and the
#    spider refuses to list anything.
# Local check 2026-12-25: tsmm3.boats SSL handshake timeout and
# meiniwtan.surf Cloudflare 403 from the build network, so the real
# template is discovered at runtime on the phone. Two variants supported:
#   A) /vodtype/{tid}[-{pg}].html, detail=play /{id}.html
#      (m3u8 in hidden textarea#__v3_u), search /s/{kw}.html
#   B) MacCMS v10 /index.php/vod/{type,detail,play,search}/...
import base64
import gzip
import html as _html
import http.cookiejar
import json
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

# ---- base.spider compatibility: direct -> path retry -> empty base ----
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        for _p in ("..", ".", "/storage/emulated/0/tvbox"):
            if _p not in sys.path:
                sys.path.append(_p)
        from base.spider import Spider as BaseSpider
    except Exception:
        try:
            from base import spider as _sp
            BaseSpider = _sp.Spider
        except Exception:
            class BaseSpider(object):
                def init(self, extend=""):
                    pass

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
# Entry domain first; redirect target only as fallback.
HOSTS = ["https://www.tsmm3.boats", "https://www.meiniwtan.surf"]
ENTRY_PATH = "/tsmm/"
REQ_TIMEOUT = 5
TOTAL_BUDGET = 10

BAD = re.compile(
    r"未成年|未满\s*18|18\s*岁以下|幼女|幼童|幼儿|儿童|小孩|萝莉|少女|嫩妹|"
    r"童颜|学生妹|学生|小学生|初中生|高中生|初中|高中|校园|校服|水手服|"
    r"女子高生|青春期|1[0-7]\s*岁|\bjk\b|"
    r"偷拍|偷录|窃拍|偷窥|针孔|厕拍|厕所|更衣室|更衣|流出|泄露|曝光门|"
    r"监控偷|摄像头偷|洗澡偷|"
    r"乱伦|强奸|迷奸|侵犯|母子|父女|兄妹|姐弟|继母|继父|继女|继子|"
    r"换脸|deepfake|"
    r"loli|lolita|teen|preteen|underage|jailbait|schoolgirl|school\s*girl|"
    r"incest|voyeur|hidden\s?cam|spy\s?cam|rape|non[-\s]?consent",
    re.I)

SNAP_CLASSES = [("home", "首页推荐")]
SNAP_LIST = [{
    "vod_id": "error",
    "vod_name": "正在加载栏目…点「首页推荐」重试",
    "vod_pic": "",
    "vod_remarks": "后台刷新中",
}]


def _bad(text):
    return bool(text and BAD.search(str(text)))


def _clean(text):
    return _html.unescape(re.sub(r"<[^>]+>", "", str(text or ""))).strip()


def _attr(tag, name):
    m = re.search(r'%s\s*=\s*"([^"]*)"' % name, tag or "", re.I)
    if not m:
        m = re.search(r"%s\s*=\s*'([^']*)'" % name, tag or "", re.I)
    return _html.unescape(m.group(1)).strip() if m else ""


class Spider(BaseSpider):
    _shared_classes = None
    _shared_cards = None
    _shared_mode = ""        # "v3" | "m10"
    _shared_prefix = ""
    _shared_host = ""        # host that last answered OK
    _shared_name = ""
    _shared_err = ""
    _site_refused = False    # most categories hit BAD -> refuse site
    _last_refresh = 0
    _refreshing = False
    _lock = threading.Lock()
    _ctx = None
    _opener = None

    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass

    # ---------- base contract ----------
    def getName(self):
        return Spider._shared_name or "TSMM"

    def getDependence(self):
        return []

    def init(self, extend=""):
        try:
            ext = str(extend or "").strip()
            if ext.startswith("http"):
                host = ext.rstrip("/")
                if host not in HOSTS:
                    HOSTS.insert(0, host)
        except Exception:
            pass
        self._bg_refresh()
        return None

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv)(\?|$)",
                              str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def action(self, action=""):
        return ""

    def destroy(self):
        return None

    def localProxy(self, param=None):
        return [404, "text/plain", b"not used", {}]

    # ---------- network: pure urllib, single 5s, total budget 10s ----------
    @classmethod
    def _get_opener(cls):
        if cls._opener is None:
            cls._ctx = ssl._create_unverified_context()
            cls._opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                urllib.request.HTTPSHandler(context=cls._ctx))
        return cls._opener

    def _hosts(self):
        hosts = list(HOSTS)
        if Spider._shared_host in hosts:
            hosts.remove(Spider._shared_host)
            hosts.insert(0, Spider._shared_host)
        return hosts

    def _fetch(self, path, deadline):
        """Return (text, error). Each host tried once within the budget."""
        last_err = "未知错误"
        for host in self._hosts():
            remain = deadline - time.time()
            if remain <= 0.5:
                last_err = "连接超时(总预算用完)"
                break
            url = path if path.startswith("http") else host + path
            headers = {
                "User-Agent": UA,
                "Referer": host + ENTRY_PATH,
                "Accept": "text/html,application/xhtml+xml,application/json",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
                "Accept-Encoding": "identity",
                "Connection": "close",
            }
            try:
                req = urllib.request.Request(url, headers=headers)
                try:
                    with self._get_opener().open(
                            req, timeout=min(REQ_TIMEOUT, remain)) as resp:
                        status = resp.getcode() or 200
                        raw = resp.read(2000000)
                        enc = (resp.headers.get("Content-Encoding") or "").lower()
                except urllib.error.HTTPError as e:
                    status = e.code
                    raw = e.read(500000)
                    enc = (e.headers.get("Content-Encoding") or "").lower() \
                        if e.headers else ""
                if "gzip" in enc or raw[:2] == b"\x1f\x8b":
                    try:
                        raw = gzip.decompress(raw)
                    except Exception:
                        pass
                text = raw.decode("utf-8", "ignore")
                if ("Attention Required" in text
                        or "Sorry, you have been blocked" in text
                        or "Just a moment" in text or "cf-chl" in text):
                    last_err = "站点被Cloudflare拦截(HTTP %s)，换网络/VPN节点再试" % status
                    continue
                if status == 200 and len(text) > 500:
                    with Spider._lock:
                        Spider._shared_host = host
                    return text, ""
                if "Cloudflare" not in last_err:
                    last_err = "HTTP %s（页面过短或不存在）" % status
            except Exception as e:
                if "Cloudflare" not in last_err:
                    name = type(e).__name__
                    msg = str(e).lower()
                    if "timed out" in msg or "timeout" in name.lower():
                        last_err = "连接超时(站点无响应，换网络/VPN节点再试)"
                    elif "ssl" in msg or "certificate" in msg:
                        last_err = "连接失败(SSL握手被拦截，换网络/VPN节点再试)"
                    elif "name" in msg or "getaddrinfo" in msg:
                        last_err = "域名解析失败(换网络/DNS再试)"
                    elif "disconnect" in name.lower() or "reset" in msg \
                            or "closed" in msg:
                        last_err = "连接被站点断开(疑似拦截，换网络/VPN节点再试)"
                    elif "connection" in name.lower() or "refused" in msg:
                        last_err = "连接失败(网络不可达)"
                    else:
                        last_err = "%s: %s" % (name, str(e)[:80])
            if path.startswith("http"):
                break
        return "", last_err

    # ---------- parsing ----------
    def _parse_nav(self, text):
        """Return (mode, prefix, classes, bad_count)."""
        classes, seen, bad_count = [], set(), 0
        mode, prefix = "", ""
        for m in re.finditer(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
                             text or "", re.S | re.I):
            href, name = _html.unescape(m.group(1)), _clean(m.group(2))
            tid, this_mode, this_prefix = "", "", ""
            mm = re.search(r"/vodtype/(\d+)(?:-\d+)?\.html", href)
            if mm:
                tid, this_mode = mm.group(1), "v3"
            else:
                mm = re.search(
                    r"^(.*?)/index\.php/vod/(?:type|show)/.*?id/(\d+)", href)
                if mm:
                    this_prefix, tid, this_mode = mm.group(1), mm.group(2), "m10"
                    if this_prefix.startswith("http"):
                        this_prefix = urllib.parse.urlparse(this_prefix).path
            if not tid or not name or len(name) > 12:
                continue
            if name in ("首页", "主页", "更多", "排行榜", "最新", "热门"):
                continue
            if tid in seen:
                continue
            seen.add(tid)
            if _bad(name):
                bad_count += 1
                continue
            classes.append((tid, name))
            if not mode:
                mode, prefix = this_mode, this_prefix
            if len(classes) >= 40:
                break
        return mode, prefix, classes, bad_count

    def _parse_cards(self, text):
        items, seen = [], set()
        base = (Spider._shared_host or HOSTS[0]) + "/"
        for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', text or "", re.S | re.I):
            attrs, inner = m.group(1), m.group(2)
            href = _attr(attrs, "href")
            if not href:
                continue
            vid = ""
            mm = re.search(r"/index\.php/vod/(?:play|detail)/id/(\d+)", href)
            if mm:
                vid = "m:" + mm.group(1)
            else:
                mm = re.search(r"(?:^|/)(\d{3,})\.html(?:\?|$)", href)
                if mm and "/vodtype/" not in href and "/s/" not in href:
                    vid = mm.group(1)
            if not vid or vid in seen:
                continue
            title = _attr(attrs, "title")
            img_m = re.search(r"<img\b([^>]*)>", inner, re.I)
            pic = ""
            if img_m:
                for a in ("data-original", "data-src", "data-echo",
                          "data-background", "src"):
                    pic = _attr(img_m.group(1), a)
                    if pic and "loading" not in pic and "logo" not in pic:
                        break
                    pic = ""
                if not title:
                    title = _attr(img_m.group(1), "alt")
            if not title:
                title = _clean(inner)
            title = _clean(title)
            if not title or len(title) < 2 or _bad(title):
                continue
            seen.add(vid)
            rem_m = re.search(r"<em[^>]*>([^<]{1,20})</em>", inner)
            remarks = _clean(rem_m.group(1)) if rem_m else "HD"
            if _bad(remarks):
                remarks = "HD"
            items.append({
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": urllib.parse.urljoin(base, pic) if pic else "",
                "vod_remarks": remarks,
            })
            if len(items) >= 99:
                break
        return items

    def _absorb_home(self, text):
        mode, prefix, classes, bad_count = self._parse_nav(text)
        # Site selling filtered content: most categories hit BAD -> refuse.
        if bad_count >= 3 and bad_count >= len(classes):
            with Spider._lock:
                Spider._site_refused = True
                Spider._shared_classes = None
                Spider._shared_cards = None
                Spider._shared_err = "站点分类命中过滤规则，已停止加载"
                Spider._last_refresh = time.time()
            return classes, []
        cards = self._parse_cards(text)
        title_m = re.search(r"<title>(.*?)</title>", text or "", re.S | re.I)
        site_name = ""
        if title_m:
            site_name = re.split(r"[-_|]", _clean(title_m.group(1)))[0].strip()
            if _bad(site_name) or len(site_name) > 16:
                site_name = ""
        with Spider._lock:
            if len(classes) >= 3:
                Spider._shared_classes = classes
                Spider._shared_mode = mode
                Spider._shared_prefix = prefix
            if cards:
                Spider._shared_cards = cards[:60]
            if site_name:
                Spider._shared_name = site_name
            Spider._shared_err = ""
            Spider._last_refresh = time.time()
        return classes, cards

    def _bg_refresh(self):
        if Spider._site_refused:
            return
        now = time.time()
        with Spider._lock:
            if Spider._refreshing or now - Spider._last_refresh < 600:
                return
            Spider._refreshing = True

        def work():
            try:
                deadline = time.time() + TOTAL_BUDGET
                text, err = self._fetch(ENTRY_PATH, deadline)
                if not text and "Cloudflare" not in err \
                        and "超时" not in err and time.time() < deadline - 1:
                    text, err = self._fetch("/cn/home/web/", deadline)
                if text:
                    self._absorb_home(text)
                else:
                    with Spider._lock:
                        Spider._shared_err = err
            except Exception:
                pass
            finally:
                with Spider._lock:
                    Spider._refreshing = False

        try:
            threading.Thread(target=work, daemon=True).start()
        except Exception:
            with Spider._lock:
                Spider._refreshing = False

    # ---------- helpers ----------
    @staticmethod
    def _err_item(reason):
        return {"vod_id": "error",
                "vod_name": "⚠ 加载失败：%s" % reason,
                "vod_pic": "", "vod_remarks": "点开看原因/重试"}

    def _fail_list(self, reason, pg=1):
        return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                "list": [self._err_item(reason)]}

    @staticmethod
    def _pagecount(text, pg, count):
        nums = [int(x) for x in re.findall(
            r"(?:vodtype/\d+-|/page/)(\d+)\.html", text or "")]
        if nums:
            return max(max(nums), pg)
        return pg + 1 if count >= 20 else pg

    @staticmethod
    def _norm_id(ids):
        if isinstance(ids, (list, tuple)):
            return str(ids[0]).strip() if ids else ""
        return str(ids or "").strip()

    @staticmethod
    def _pg(pg):
        try:
            return max(1, int(pg))
        except Exception:
            return 1

    # ---------- TVBox interfaces ----------
    def homeContent(self, filter=None):
        # Instant snapshot, never blocks on network.
        self._bg_refresh()
        classes = Spider._shared_classes or SNAP_CLASSES
        cards = Spider._shared_cards or (
            [self._err_item(Spider._shared_err)] if Spider._shared_err
            else SNAP_LIST)
        return {"class": [{"type_id": str(t), "type_name": n}
                          for t, n in classes],
                "filters": {}, "list": list(cards)}

    def homeVideoContent(self):
        self._bg_refresh()
        if Spider._shared_cards:
            return {"list": list(Spider._shared_cards)}
        if Spider._shared_err:
            return {"list": [self._err_item(Spider._shared_err)]}
        return {"list": list(SNAP_LIST)}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        tid = str(tid or "").strip()
        pg = self._pg(pg)
        if Spider._site_refused:
            return self._fail_list("站点分类命中过滤规则，已停止加载", pg)
        deadline = time.time() + TOTAL_BUDGET
        if tid in ("", "home"):
            text, err = self._fetch(ENTRY_PATH, deadline)
            if not text and "404" in err and time.time() < deadline - 1:
                text, err = self._fetch("/cn/home/web/", deadline)
            if not text:
                return self._fail_list(err, pg)
            self._absorb_home(text)
            if Spider._site_refused:
                return self._fail_list(Spider._shared_err, pg)
            items = self._parse_cards(text)
            if not items:
                return self._fail_list("首页无可显示内容（已过滤或站方改版）", pg)
            return {"page": pg, "pagecount": pg, "limit": len(items),
                    "total": len(items), "list": items}
        if not tid.isdigit():
            return self._fail_list("未知栏目 %s" % tid, pg)
        prefix = Spider._shared_prefix or ""
        v3 = "/vodtype/%s.html" % tid if pg == 1 else \
            "/vodtype/%s-%d.html" % (tid, pg)
        m10 = "%s/index.php/vod/type/id/%s/page/%d.html" % (prefix, tid, pg)
        if Spider._shared_mode == "m10":
            paths = [m10, v3]
        elif Spider._shared_mode == "v3":
            paths = [v3, m10]
        else:
            paths = [v3, m10]
        last_err = "未知错误"
        for path in paths:
            if time.time() >= deadline - 0.5:
                break
            text, err = self._fetch(path, deadline)
            if not text:
                last_err = err
                if "Cloudflare" in err or "超时" in err:
                    break  # other template will hit the same wall
                continue
            self._absorb_home(text)
            if Spider._site_refused:
                return self._fail_list(Spider._shared_err, pg)
            items = self._parse_cards(text)
            if items:
                pc = self._pagecount(text, pg, len(items))
                return {"page": pg, "pagecount": pc, "limit": len(items),
                        "total": len(items) * pc, "list": items}
            last_err = "栏目页无可显示内容（已过滤或站方改版）"
        return self._fail_list(last_err, pg)

    def searchContent(self, key, quick=False, pg="1"):
        key = str(key or "").strip()
        pg = self._pg(pg)
        if not key or _bad(key):
            return self._fail_list("关键词为空或已过滤", pg)
        if Spider._site_refused:
            return self._fail_list("站点分类命中过滤规则，已停止加载", pg)
        deadline = time.time() + TOTAL_BUDGET
        prefix = Spider._shared_prefix or ""
        kw = urllib.parse.quote(key)
        m10 = "%s/index.php/vod/search/wd/%s/page/%d.html" % (prefix, kw, pg)
        v3 = "/s/%s.html" % kw if pg == 1 else "/s/%s-%d.html" % (kw, pg)
        paths = [m10, v3] if Spider._shared_mode == "m10" else [v3, m10]
        last_err = "未知错误"
        for path in paths:
            if time.time() >= deadline - 0.5:
                break
            text, err = self._fetch(path, deadline)
            if not text:
                last_err = err
                if "Cloudflare" in err or "超时" in err:
                    break
                continue
            items = self._parse_cards(text)
            if items:
                pc = self._pagecount(text, pg, len(items))
                return {"page": pg, "pagecount": pc, "limit": len(items),
                        "total": len(items) * pc, "list": items}
            last_err = "没搜到可显示内容"
        return self._fail_list(last_err, pg)

    def _extract_play_url(self, text):
        if not text:
            return ""
        m = re.search(r'id="__v3_u"[^>]*>([^<]+)<', text)
        raw = _html.unescape(m.group(1).strip()) if m else ""
        if raw:
            mm = re.search(r"https?://[^\s\"'<>$#]+\.(?:m3u8|mp4)"
                           r"(?:\?[^\s\"'<>$#]*)?", raw, re.I)
            if mm:
                return mm.group(0)
        for var in ("player_data", "player_aaaa"):
            m = re.search(var + r"\s*=\s*(\{.*?\})\s*[;<]", text, re.S)
            if not m:
                continue
            try:
                data = json.loads(m.group(1))
            except Exception:
                continue
            url = str(data.get("url") or "")
            encrypt = str(data.get("encrypt") or "0")
            try:
                if encrypt == "1":
                    url = urllib.parse.unquote(url)
                elif encrypt == "2":
                    url = urllib.parse.unquote(
                        base64.b64decode(url).decode("utf-8", "ignore"))
            except Exception:
                pass
            url = url.replace("\\/", "/")
            if url.startswith("http") and (".m3u8" in url or ".mp4" in url):
                return url
        mm = re.search(r"https?://[^\s\"'<>$#\\]+\.(?:m3u8|mp4)"
                       r"(?:\?[^\s\"'<>$#\\]*)?",
                       text.replace("\\/", "/"), re.I)
        return mm.group(0) if mm else ""

    def _detail_paths(self, vid):
        prefix = Spider._shared_prefix or ""
        if vid.startswith("m:"):
            num = vid[2:]
            return ["%s/index.php/vod/detail/id/%s.html" % (prefix, num),
                    "%s/index.php/vod/play/id/%s/sid/1/nid/1.html"
                    % (prefix, num)]
        return ["/%s.html" % vid]

    def detailContent(self, ids):
        vid = self._norm_id(ids)
        if vid == "error" or not re.fullmatch(r"(m:)?\d+", vid or ""):
            reason = Spider._shared_err or "上一步请求失败（超时/被拦截/已过滤）"
            return {"list": [{
                "vod_id": "error", "vod_name": "⚠ 加载失败", "vod_pic": "",
                "vod_remarks": "",
                "vod_content": "%s。返回重试；若一直如此，换网络或VPN节点。" % reason,
                "vod_play_from": "提示", "vod_play_url": "重试$error"}]}
        deadline = time.time() + TOTAL_BUDGET
        text, err, play_url, pic, title = "", "未知错误", "", "", ""
        for path in self._detail_paths(vid):
            if time.time() >= deadline - 0.5:
                break
            page, err = self._fetch(path, deadline)
            if not page:
                if "Cloudflare" in err or "超时" in err:
                    break
                continue
            text = page
            if not play_url:
                play_url = self._extract_play_url(page)
            if not pic:
                pm = re.search(r'id="__v3_p"[^>]*>([^<]+)<', page)
                if pm:
                    pic = _html.unescape(pm.group(1).strip())
                else:
                    om = re.search(
                        r'property="og:image"[^>]*content="([^"]+)"', page)
                    if om:
                        pic = _html.unescape(om.group(1))
            if not title:
                tm = re.search(r"<title>(.*?)</title>", page, re.S | re.I)
                if tm:
                    title = _clean(tm.group(1))
                    title = re.sub(r"^正在播放[:：]?\s*", "", title)
                    title = re.split(r"\s*[-_|]\s*", title)[0].strip()
            if play_url and title:
                break
        if not text:
            return {"list": [{
                "vod_id": vid, "vod_name": "⚠ 加载失败：%s" % err,
                "vod_pic": "", "vod_remarks": "",
                "vod_content": "详情请求失败：%s" % err,
                "vod_play_from": "提示", "vod_play_url": "重试$error"}]}
        title = title or vid
        if _bad(title):
            return {"list": [{
                "vod_id": vid, "vod_name": "⚠ 该内容已过滤", "vod_pic": "",
                "vod_remarks": "", "vod_content": "命中过滤规则，不显示。",
                "vod_play_from": "提示", "vod_play_url": "返回$error"}]}
        base = (Spider._shared_host or HOSTS[0]) + "/"
        return {"list": [{
            "vod_id": vid, "vod_name": title,
            "vod_pic": urllib.parse.urljoin(base, pic) if pic else "",
            "vod_remarks": "HD", "vod_content": title,
            "vod_play_from": "线路1",
            "vod_play_url": "播放$%s" % (play_url or vid)}]}

    def playerContent(self, flag, ids, vipFlags=None):
        pid = self._norm_id(ids)
        host = Spider._shared_host or HOSTS[0]
        header = {"User-Agent": UA, "Referer": host + ENTRY_PATH}
        if pid.startswith("http"):
            return {"parse": 0, "jx": 0, "playUrl": "", "url": pid,
                    "header": header,
                    "format": "application/x-mpegURL" if ".m3u8" in pid else ""}
        if re.fullmatch(r"(m:)?\d+", pid or ""):
            deadline = time.time() + TOTAL_BUDGET
            err = "未知错误"
            paths = self._detail_paths(pid)
            if pid.startswith("m:"):
                paths = list(reversed(paths))
            for path in paths:
                if time.time() >= deadline - 0.5:
                    break
                text, err = self._fetch(path, deadline)
                if not text:
                    if "Cloudflare" in err or "超时" in err:
                        break
                    continue
                url = self._extract_play_url(text)
                if url:
                    return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                            "header": header,
                            "format": "application/x-mpegURL"
                            if ".m3u8" in url else ""}
                err = "播放页未找到直链"
            return {"parse": 1, "jx": 0, "playUrl": "",
                    "url": host + paths[0], "header": header,
                    "msg": "直链提取失败(%s)，交壳嗅探" % err}
        return {"parse": 0, "jx": 0, "playUrl": "", "url": "",
                "header": header, "msg": "无可播放地址，请返回重试"}
