# -*- coding: utf-8 -*-
# TSMM (tsmm) - self-contained single-file spider for Py影视/TVBox (type=3)
# Entry: https://www.tsmm3.boats/tsmm/  -> 301 https://www.meiniwtan.surf/tsmm/
# NOTE (2026-12-25): from the build network the redirect target answers
# Cloudflare 403 "Sorry, you have been blocked", so the real category names
# and playback chain could NOT be verified locally. This spider therefore
# discovers the site structure dynamically at runtime (on the phone) and
# supports both template variants used by this site family:
#   A) /vodtype/{tid}[-{pg}].html , detail=play /{id}.html
#      (m3u8 in hidden textarea#__v3_u, poster in #__v3_p), search /s/{kw}.html
#   B) MacCMS v10: [/cn/home/web]/index.php/vod/type/id/{tid}/page/{pg}.html,
#      detail /index.php/vod/detail/id/{id}.html,
#      play   /index.php/vod/play/id/{id}/sid/1/nid/1.html (player_data JSON),
#      search /index.php/vod/search/wd/{kw}/page/{pg}.html
# Home returns a snapshot instantly and refreshes classes/cards in a
# background thread; once discovery succeeds the real (filtered) categories
# replace the snapshot. Mobile UA, single request 5s, per-call budget 12s,
# failures return a visible error item instead of a blank list.
# Categories/titles matching BAD (minor / voyeur / incest / non-consent)
# are dropped everywhere: nav, lists, search, detail.
import base64
import html as _html
import json
import re
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request

# ---- triple import fallback: base.spider -> path retry -> empty base ----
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

try:
    import requests
except Exception:
    requests = None
try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
# Redirect target first, entry domain second (entry 301s to the target).
HOSTS = ["https://www.meiniwtan.surf", "https://www.tsmm3.boats"]
ENTRY_PATH = "/tsmm/"
REQ_TIMEOUT = 5
TOTAL_BUDGET = 12

BAD = re.compile(
    r"未成年|幼女|幼童|儿童|萝莉|少女|嫩妹|童颜|学生妹|小学生|初中生|高中生|"
    r"初中|高中|校服|女子高生|1[0-7]\s*岁|"
    r"偷拍|偷录|窃拍|偷窥|针孔|厕拍|更衣室|"
    r"乱伦|强奸|迷奸|侵犯|母子|父女|兄妹|姐弟|继母|继父|继女|继子|"
    r"换脸|deepfake|"
    r"loli|lolita|teen|preteen|underage|jailbait|schoolgirl|"
    r"incest|voyeur|hidden ?cam|spy ?cam|rape",
    re.I)

# Instant-home snapshot until runtime discovery replaces it with real nav.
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
    # Shared across instances so a re-entered home shows discovered classes.
    _shared_classes = None
    _shared_cards = None
    _shared_mode = ""        # "v3" | "m10"
    _shared_prefix = ""      # e.g. "/cn/home/web" for m10
    _shared_name = ""
    _shared_err = ""
    _last_refresh = 0
    _refreshing = False
    _lock = threading.Lock()

    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self._sess = None
        if requests is not None:
            try:
                self._sess = requests.Session()
                self._sess.trust_env = False
            except Exception:
                self._sess = None

    # ---------- base contract ----------
    def getName(self):
        return Spider._shared_name or "TSMM"

    def getDependence(self):
        return []

    def init(self, extend=""):
        # extend may carry a mirror host (http...) to prepend.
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

    # ---------- network: single 5s, total budget 12s ----------
    def _fetch(self, path, deadline):
        """Return (text, error). Tries each host once within the budget."""
        last_err = "未知错误"
        for host in list(HOSTS):
            remain = deadline - time.time()
            if remain <= 0.5:
                break
            url = path if path.startswith("http") else host + path
            timeout = min(REQ_TIMEOUT, remain)
            headers = {"User-Agent": UA, "Referer": host + ENTRY_PATH,
                       "Accept-Language": "zh-CN,zh;q=0.9",
                       "Accept": "text/html,application/xhtml+xml"}
            try:
                if self._sess is not None:
                    r = self._sess.get(url, headers=headers, timeout=timeout,
                                       allow_redirects=True, verify=False)
                    status, text = r.status_code, r.text or ""
                else:
                    req = urllib.request.Request(url, headers=headers)
                    ctx = ssl._create_unverified_context()
                    try:
                        with urllib.request.urlopen(
                                req, timeout=timeout, context=ctx) as resp:
                            status = resp.getcode()
                            text = resp.read().decode("utf-8", "ignore")
                    except urllib.error.HTTPError as e:
                        status = e.code
                        text = e.read().decode("utf-8", "ignore")
                if "Attention Required" in text or \
                        "Sorry, you have been blocked" in text:
                    last_err = "站点被Cloudflare拦截(HTTP %s)，当前网络无法访问" % status
                    continue
                if status == 200 and len(text) > 500:
                    return text, ""
                if "Cloudflare" not in last_err:
                    last_err = "HTTP %s" % status
            except Exception as e:
                if "Cloudflare" not in last_err:
                    name = type(e).__name__
                    if "SSL" in name or "ssl" in str(e).lower():
                        last_err = "连接失败(SSL握手/网络拦截)"
                    elif "Timeout" in name or "timed out" in str(e).lower():
                        last_err = "连接超时"
                    elif "Connection" in name:
                        last_err = "连接失败(网络不可达)"
                    else:
                        last_err = "%s: %s" % (name, str(e)[:80])
            if path.startswith("http"):
                break
        return "", last_err

    # ---------- parsing ----------
    def _parse_nav(self, text):
        """Discover (mode, prefix, classes) from category links."""
        classes, seen = [], set()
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
            if tid in seen or _bad(name):
                continue
            seen.add(tid)
            classes.append((tid, name))
            if not mode:
                mode, prefix = this_mode, this_prefix
            if len(classes) >= 40:
                break
        return mode, prefix, classes

    def _parse_cards(self, text):
        items, seen = [], set()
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
            items.append({
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": urllib.parse.urljoin(HOSTS[0] + "/", pic) if pic else "",
                "vod_remarks": _clean(rem_m.group(1)) if rem_m else "HD",
            })
            if len(items) >= 99:
                break
        return items

    def _absorb_home(self, text):
        """Update shared classes/cards/mode/name from a home page."""
        mode, prefix, classes = self._parse_nav(text)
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
        now = time.time()
        with Spider._lock:
            if Spider._refreshing or now - Spider._last_refresh < 600:
                return
            Spider._refreshing = True

        def work():
            try:
                deadline = time.time() + TOTAL_BUDGET
                text, err = self._fetch(ENTRY_PATH, deadline)
                if not text and time.time() < deadline - 1:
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

    # ---------- TVBox interfaces ----------
    def homeContent(self, filter=None):
        self._bg_refresh()  # snapshot now, real nav after background refresh
        classes = Spider._shared_classes or SNAP_CLASSES
        return {"class": [{"type_id": t, "type_name": n} for t, n in classes],
                "filters": {}}

    def homeVideoContent(self):
        self._bg_refresh()
        if Spider._shared_cards:
            return {"list": list(Spider._shared_cards)}
        if Spider._shared_err:
            return {"list": [self._err_item(Spider._shared_err)]}
        return {"list": list(SNAP_LIST)}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        tid = str(tid or "").strip()
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        deadline = time.time() + TOTAL_BUDGET
        if tid in ("", "home"):
            text, err = self._fetch(ENTRY_PATH, deadline)
            if not text and time.time() < deadline - 1:
                text, err = self._fetch("/cn/home/web/", deadline)
            if not text:
                return self._fail_list(err, pg)
            self._absorb_home(text)
            items = self._parse_cards(text)
            if not items:
                return self._fail_list("首页无可显示内容（已过滤或站方改版）", pg)
            return {"page": pg, "pagecount": pg, "limit": len(items),
                    "total": len(items), "list": items}
        if not tid.isdigit():
            return self._fail_list("未知栏目 %s" % tid, pg)
        # Try the discovered template first, then the other variant.
        prefix = Spider._shared_prefix or ""
        v3 = "/vodtype/%s.html" % tid if pg == 1 else \
            "/vodtype/%s-%d.html" % (tid, pg)
        m10 = "%s/index.php/vod/type/id/%s/page/%d.html" % (prefix, tid, pg)
        paths = [m10, v3] if Spider._shared_mode == "m10" else [v3, m10]
        last_err = "未知错误"
        for path in paths:
            if time.time() >= deadline - 0.5:
                break
            text, err = self._fetch(path, deadline)
            if not text:
                last_err = err
                continue
            self._absorb_home(text)  # nav on category pages too
            items = self._parse_cards(text)
            if items:
                pc = self._pagecount(text, pg, len(items))
                return {"page": pg, "pagecount": pc, "limit": len(items),
                        "total": len(items) * pc, "list": items}
            last_err = "栏目页无可显示内容（已过滤或站方改版）"
        return self._fail_list(last_err, pg)

    def searchContent(self, key, quick=False, pg="1"):
        key = str(key or "").strip()
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        if not key or _bad(key):
            return self._fail_list("关键词为空或已过滤", pg)
        deadline = time.time() + TOTAL_BUDGET
        prefix = Spider._shared_prefix or ""
        kw = urllib.parse.quote(key)
        paths = [
            "%s/index.php/vod/search/wd/%s/page/%d.html" % (prefix, kw, pg),
            "/s/%s.html" % kw if pg == 1 else "/s/%s-%d.html" % (kw, pg),
            "/s/index.html?wd=%s" % kw,
        ]
        if Spider._shared_mode == "v3":
            paths = [paths[1], paths[2], paths[0]]
        last_err = "未知错误"
        for path in paths:
            if time.time() >= deadline - 0.5:
                break
            text, err = self._fetch(path, deadline)
            if not text:
                last_err = err
                continue
            items = self._parse_cards(text)
            if items:
                pc = self._pagecount(text, pg, len(items))
                return {"page": pg, "pagecount": pc, "limit": len(items),
                        "total": len(items) * pc, "list": items}
            last_err = "没搜到可显示内容"
        return self._fail_list(last_err, pg)

    def _extract_play_url(self, text):
        """Direct m3u8/mp4 from a detail/play page, '' if none."""
        if not text:
            return ""
        # Variant A hidden textarea.
        m = re.search(r'id="__v3_u"[^>]*>([^<]+)<', text)
        raw = _html.unescape(m.group(1).strip()) if m else ""
        if raw:
            mm = re.search(r"https?://[^\s\"'<>$#]+\.(?:m3u8|mp4)"
                           r"(?:\?[^\s\"'<>$#]*)?", raw, re.I)
            if mm:
                return mm.group(0)
        # Variant B player_data / player_aaaa JSON.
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
        # Generic direct link scan (skip obvious ad hosts by extension only).
        mm = re.search(r"https?://[^\s\"'<>$#\\]+\.(?:m3u8|mp4)"
                       r"(?:\?[^\s\"'<>$#\\]*)?", text.replace("\\/", "/"), re.I)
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
            return {"list": [{
                "vod_id": "error", "vod_name": "⚠ 加载失败", "vod_pic": "",
                "vod_remarks": "",
                "vod_content": "上一步请求失败（超时/被拦截/已过滤），返回重试即可。",
                "vod_play_from": "提示", "vod_play_url": "重试$error"}]}
        deadline = time.time() + TOTAL_BUDGET
        text, err, play_url, pic, title = "", "未知错误", "", "", ""
        for path in self._detail_paths(vid):
            if time.time() >= deadline - 0.5:
                break
            page, err = self._fetch(path, deadline)
            if not page:
                continue
            text = page
            if not play_url:
                play_url = self._extract_play_url(page)
            if not pic:
                pm = re.search(r'id="__v3_p"[^>]*>([^<]+)<', page)
                if pm:
                    pic = _html.unescape(pm.group(1).strip())
                else:
                    om = re.search(r'property="og:image"[^>]*content="([^"]+)"',
                                   page)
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
        # Play id: direct URL when extracted, else the vid for playerContent.
        play_id = play_url or vid
        return {"list": [{
            "vod_id": vid, "vod_name": title,
            "vod_pic": urllib.parse.urljoin(HOSTS[0] + "/", pic) if pic else "",
            "vod_remarks": "HD", "vod_content": title,
            "vod_play_from": "线路1",
            "vod_play_url": "播放$%s" % play_id}]}

    def playerContent(self, flag, ids, vipFlags=None):
        pid = self._norm_id(ids)
        header = {"User-Agent": UA, "Referer": HOSTS[0] + ENTRY_PATH}
        if pid.startswith("http"):
            return {"parse": 0, "jx": 0, "playUrl": "", "url": pid,
                    "header": header,
                    "format": "application/x-mpegURL" if ".m3u8" in pid else ""}
        if re.fullmatch(r"(m:)?\d+", pid or ""):
            deadline = time.time() + TOTAL_BUDGET
            err = "未知错误"
            paths = self._detail_paths(pid)
            if pid.startswith("m:"):
                paths = list(reversed(paths))  # play page first
            for path in paths:
                if time.time() >= deadline - 0.5:
                    break
                text, err = self._fetch(path, deadline)
                if not text:
                    continue
                url = self._extract_play_url(text)
                if url:
                    return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                            "header": header,
                            "format": "application/x-mpegURL"
                            if ".m3u8" in url else ""}
                err = "播放页未找到直链"
            # Honest fallback: hand the page to the shell sniffer.
            page = HOSTS[0] + paths[0]
            return {"parse": 1, "jx": 0, "playUrl": "", "url": page,
                    "header": header,
                    "msg": "直链提取失败(%s)，交壳嗅探" % err}
        return {"parse": 0, "jx": 0, "playUrl": "", "url": "",
                "header": header, "msg": "无可播放地址，请返回重试"}
