# -*- coding: utf-8 -*-
# 完美人妻 (wmrq) - self-contained single-file spider
# Site: https://zkx.wmrq3.wiki/wmrq/ -> redirects to https://jkc.ilarenmei.skin/wmrq/
# Structure (verified 2026-12-25): MacCMS-like SSR.
#   category: /vodtype/{tid}.html , page: /vodtype/{tid}-{pg}.html
#   detail/play page: /{id}.html , m3u8 in <textarea id="__v3_u">, poster in __v3_p
#   search: /s/{keyword}.html
# Filtered out categories: 网曝黑料/清纯少女/伦理三级/侵犯乱伦/明星换脸
# (leaked / minor-coded / incest / deepfake). Titles matching BAD_WORDS are dropped.
import re, html, time, threading
from urllib.parse import quote, urljoin

try:
    from base.spider import Spider as _Base
except Exception:
    try:
        import sys, os
        for _p in (os.getcwd(), os.path.join(os.getcwd(), "base")):
            if _p not in sys.path:
                sys.path.append(_p)
        from spider import Spider as _Base
    except Exception:
        try:
            from base import spider as _sp
            _Base = _sp.Spider
        except Exception:
            class _Base(object):
                pass

try:
    import requests
except Exception:
    requests = None
import urllib.request, ssl

UA = ("Mozilla/5.0 (Linux; Android 13; Redmi Note 12) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")
HOSTS = ["https://jkc.ilarenmei.skin", "https://zkx.wmrq3.wiki"]
HOME_PATH = "/cn/home/web/"

# Snapshot categories (instant home, refreshed in background). Banned ids excluded.
SNAPSHOT_CLASSES = [
    ("27", "日韩精品"), ("26", "高清无码"), ("20", "精品国产"),
    ("28", "制服丝袜"), ("38", "成人AI短剧"), ("24", "热舞直播"),
    ("29", "邻家人妻"), ("21", "华语传媒"), ("25", "名优中字"),
    ("23", "寻花实录"), ("35", "成人动漫"), ("33", "捆绑调教"),
    ("32", "口交颜射"), ("34", "欧美精品"),
]
BANNED_TIDS = {"22", "30", "36", "31", "37"}
BAD_WORDS = [
    "未成年", "幼女", "幼童", "萝莉", "loli", "少女", "学生妹", "初中", "高中生",
    "小学生", "偷拍", "偷窥", "厕拍", "更衣室", "针孔", "乱伦", "母子", "父女",
    "兄妹", "姐弟", "强奸", "迷奸", "侵犯", "换脸", "deepfake", "黑料", "曝光",
    "流出", "厕所偷", "underage", "teen", "schoolgirl",
]
_BAD_RE = re.compile("|".join(re.escape(w) for w in BAD_WORDS), re.I)


def _bad(text):
    return bool(text and _BAD_RE.search(str(text)))


def _clean(text):
    return html.unescape(re.sub(r"<[^>]+>", "", str(text or ""))).strip()


class Spider(_Base):
    def __init__(self):
        self._classes = list(SNAPSHOT_CLASSES)
        self._home_list = []
        self._last_refresh = 0
        self._refreshing = False
        self._lock = threading.Lock()
        self._sess = None
        if requests is not None:
            try:
                self._sess = requests.Session()
            except Exception:
                self._sess = None

    # ---------- base contract ----------
    def getName(self):
        return "完美人妻"

    def init(self, extend=""):
        self._bg_refresh()
        return None

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv)(\?|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def action(self, action=""):
        return ""

    def destroy(self):
        return None

    def localProxy(self, param=None):
        return [404, "text/plain", b"not used", {}]

    # ---------- network: single request 5s, total budget 12s ----------
    def _fetch(self, path):
        deadline = time.time() + 12
        last_err = "未知错误"
        for host in (HOSTS[0], HOSTS[0], HOSTS[1]):  # retry primary before redirect host
            remain = deadline - time.time()
            if remain <= 0.5:
                break
            url = host + path
            timeout = min(5, remain)
            try:
                if requests is not None:
                    # fresh connection each time (session reuse stalls on this CDN)
                    r = requests.get(url, headers={"User-Agent": UA, "Referer": host + "/",
                                                   "Accept": "text/html,application/xhtml+xml",
                                                   "Accept-Encoding": "gzip", "Connection": "close"},
                                     timeout=(timeout, timeout), allow_redirects=True, stream=True)
                    chunks = []
                    for chunk in r.iter_content(65536):
                        if time.time() > deadline:
                            r.close()
                            raise TimeoutError("超过总时限12秒")
                        if chunk:
                            chunks.append(chunk)
                    data = b"".join(chunks)
                    if r.status_code == 200 and len(data) > 500:
                        return data.decode("utf-8", "ignore"), ""
                    last_err = "HTTP %s" % r.status_code
                else:
                    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": host + "/"})
                    ctx = ssl._create_unverified_context()
                    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                        data = resp.read()
                    if len(data) > 500:
                        return data.decode("utf-8", "ignore"), ""
                    last_err = "响应过短"
            except Exception as e:
                last_err = "%s: %s" % (type(e).__name__, str(e)[:120])
        return "", last_err

    # ---------- parsing ----------
    def _parse_cards(self, text):
        items, seen = [], set()
        pat = re.compile(
            r'<a href="/(\d+)\.html" title="([^"]*)">.*?<img[^>]+(?:data-original|src)="([^"]*)"'
            r'(?:.*?<em>([^<]*)</em>)?', re.S)
        for vid, title, pic, remarks in pat.findall(text or ""):
            if vid in seen:
                continue
            seen.add(vid)
            title = _clean(title)
            if not title or _bad(title):
                continue
            items.append({
                "vod_id": vid, "vod_name": title,
                "vod_pic": urljoin(HOSTS[0] + "/", html.unescape(pic)),
                "vod_remarks": _clean(remarks) or "HD",
            })
        return items

    def _parse_nav(self, text):
        classes, seen = [], set()
        nav = re.search(r'id="nav".*?</ul>', text or "", re.S)
        scope = nav.group(0) if nav else (text or "")
        for tid, name in re.findall(r'href="/vodtype/(\d+)\.html"[^>]*>([^<]+)</a>', scope):
            name = _clean(name)
            if tid in seen or tid in BANNED_TIDS or _bad(name):
                continue
            seen.add(tid)
            classes.append((tid, name))
        return classes

    def _err_item(self, reason):
        return {"vod_id": "error", "vod_name": "⚠ 加载失败：%s" % reason,
                "vod_pic": "", "vod_remarks": "点开看原因/重试"}

    # ---------- background refresh of home snapshot ----------
    def _bg_refresh(self):
        now = time.time()
        with self._lock:
            if self._refreshing or now - self._last_refresh < 600:
                return
            self._refreshing = True

        def work():
            try:
                text, _ = self._fetch(HOME_PATH)
                if text:
                    classes = self._parse_nav(text)
                    cards = self._parse_cards(text)
                    with self._lock:
                        if len(classes) >= 5:
                            self._classes = classes
                        if cards:
                            self._home_list = cards[:60]
                        self._last_refresh = time.time()
            except Exception:
                pass
            finally:
                with self._lock:
                    self._refreshing = False

        try:
            threading.Thread(target=work, daemon=True).start()
        except Exception:
            with self._lock:
                self._refreshing = False

    # ---------- TVBox interfaces ----------
    def homeContent(self, filter=None):
        self._bg_refresh()  # snapshot returns instantly, refresh in background
        return {"class": [{"type_id": t, "type_name": n} for t, n in self._classes],
                "filters": {}}

    def homeVideoContent(self):
        self._bg_refresh()
        return {"list": list(self._home_list)}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        tid = str(tid or "").strip()
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        if tid in BANNED_TIDS:
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": [self._err_item("该分类已过滤")]}
        path = "/vodtype/%s.html" % tid if pg == 1 else "/vodtype/%s-%d.html" % (tid, pg)
        text, err = self._fetch(path)
        if not text:
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": [self._err_item(err)]}
        items = self._parse_cards(text)
        if not items:
            items = [self._err_item("分类页无可显示内容（已过滤或站方改版）")]
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1, "list": items}
        items = items[:60]
        return {"page": pg, "pagecount": pg + 1, "limit": len(items),
                "total": len(items) * (pg + 1), "list": items}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = vid.strip()
        if vid == "error" or not vid.isdigit():
            return {"list": [{"vod_id": "error", "vod_name": "⚠ 加载失败",
                              "vod_pic": "", "vod_remarks": "",
                              "vod_content": "上一步请求失败（超时/被拦截/已过滤），返回重试即可。",
                              "vod_play_from": "提示", "vod_play_url": "重试$error"}]}
        text, err = self._fetch("/%s.html" % vid)
        if not text:
            return {"list": [{"vod_id": vid, "vod_name": "⚠ 加载失败：%s" % err,
                              "vod_pic": "", "vod_remarks": "",
                              "vod_content": "详情请求失败：%s" % err,
                              "vod_play_from": "提示", "vod_play_url": "重试$error"}]}
        m = re.search(r"<title>(.*?)</title>", text, re.S)
        title = _clean(m.group(1)) if m else vid
        title = re.sub(r"^正在播放[:：]", "", title)
        title = re.sub(r"-[^-]+-完美人妻$", "", title).strip() or vid
        if _bad(title):
            return {"list": [{"vod_id": vid, "vod_name": "⚠ 该内容已过滤", "vod_pic": "",
                              "vod_remarks": "", "vod_content": "命中过滤规则，不显示。",
                              "vod_play_from": "提示", "vod_play_url": "返回$error"}]}
        pic_m = re.search(r'id="__v3_p"[^>]*>([^<]+)<', text)
        pic = html.unescape(pic_m.group(1).strip()) if pic_m else ""
        play_id = vid
        u_m = re.search(r'id="__v3_u"[^>]*>([^<]+)<', text)
        if u_m:
            u = html.unescape(u_m.group(1).strip())
            mm = re.search(r"https?://[^\s$#]+\.(?:m3u8|mp4)(?:\?[^\s$#]*)?", u, re.I)
            if mm:
                play_id = mm.group(0)
        return {"list": [{"vod_id": vid, "vod_name": title, "vod_pic": pic,
                          "vod_remarks": "HD", "vod_content": title,
                          "vod_play_from": "线路1",
                          "vod_play_url": "播放$%s" % play_id}]}

    def searchContent(self, key, quick=False, pg="1"):
        key = str(key or "").strip()
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        if not key or _bad(key):
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": [self._err_item("关键词为空或已过滤")]}
        path = "/s/%s.html" % quote(key) if pg == 1 else "/s/%s-%d.html" % (quote(key), pg)
        text, err = self._fetch(path)
        if not text:
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": [self._err_item(err)]}
        items = self._parse_cards(text)
        if not items:
            return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                    "list": [self._err_item("没搜到可显示内容")]}
        items = items[:60]
        return {"page": pg, "pagecount": pg + 1, "limit": len(items),
                "total": len(items) * (pg + 1), "list": items}

    def playerContent(self, flag, ids, vipFlags=None):
        if isinstance(ids, (list, tuple)):
            pid = str(ids[0]) if ids else ""
        else:
            pid = str(ids or "")
        pid = pid.strip()
        header = {"User-Agent": UA, "Referer": HOSTS[0] + "/"}
        if pid.startswith("http"):
            return {"parse": 0, "jx": 0, "playUrl": "", "url": pid, "header": header,
                    "format": "application/x-mpegURL" if ".m3u8" in pid else ""}
        if pid.isdigit():
            text, err = self._fetch("/%s.html" % pid)
            if text:
                u_m = re.search(r'id="__v3_u"[^>]*>([^<]+)<', text)
                raw = html.unescape(u_m.group(1).strip()) if u_m else text
                mm = re.search(r"https?://[^\s\"'<>$#]+\.(?:m3u8|mp4)(?:\?[^\s\"'<>$#]*)?", raw, re.I)
                if mm:
                    url = mm.group(0)
                    return {"parse": 0, "jx": 0, "playUrl": "", "url": url, "header": header,
                            "format": "application/x-mpegURL" if ".m3u8" in url else ""}
                err = "播放页未找到直链"
            return {"parse": 1, "jx": 0, "playUrl": "", "url": HOSTS[0] + "/%s.html" % pid,
                    "header": header, "msg": "直链提取失败(%s)，交壳嗅探" % err}
        return {"parse": 0, "jx": 0, "playUrl": "", "url": "", "header": header,
                "msg": "无可播放地址，请返回重试"}
