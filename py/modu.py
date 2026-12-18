# -*- coding: utf-8 -*-
# [动漫]魔都动漫 (caiji.moduapi.cc MacCMS采集) OK壳 py 源 — 动漫/电影/剧集/综艺/短剧
# 实测 2026-12-18: 采集API首页/分类/搜索/详情通,播放为m3u8直链parse=0
import re, json, time, gzip, zlib, base64, html, threading
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            pass

HOST = "https://caiji.moduapi.cc"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
CATS = [('1', '[动漫]国产动漫'), ('2', '[动漫]日韩动漫'), ('3', '[动漫]欧美动漫'), ('4', '[动漫]港台动漫'), ('5', '[动漫]动漫电影'), ('6', '[动漫]里番动漫'), ('42', '[动漫]AI漫剧'), ('10', '[影视]动作片'), ('11', '[影视]喜剧片'), ('12', '[影视]爱情片'), ('13', '[影视]科幻片'), ('14', '[影视]恐怖片'), ('15', '[影视]剧情片'), ('16', '[影视]战争片'), ('17', '[影视]惊悚片'), ('18', '[影视]家庭片'), ('19', '[影视]古装片'), ('20', '[影视]历史片'), ('21', '[影视]悬疑片'), ('22', '[影视]犯罪片'), ('23', '[影视]灾难片'), ('24', '[影视]记录片'), ('25', '[影视]短片'), ('26', '[影视]国产剧'), ('27', '[影视]香港剧'), ('28', '[影视]韩国剧'), ('29', '[影视]欧美剧'), ('30', '[影视]台湾剧'), ('31', '[影视]日本剧'), ('32', '[影视]海外剧'), ('33', '[影视]泰国剧'), ('34', '[影视]大陆综艺'), ('35', '[影视]港台综艺'), ('36', '[影视]日韩综艺'), ('37', '[影视]欧美综艺'), ('38', '[短剧]短剧'), ('39', '[影视]伦理片'), ('41', '[影视]足球')]
HOME_SNAP_B64 = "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"


def _clean(s):
    return html.unescape(re.sub(r"<[^>]+>", " ", str(s or ""))).replace("\xa0", " ").strip()


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept": "text/html,application/json,*/*",
                        "Accept-Language": "zh-CN,zh;q=0.9", "Connection": "close"}
        self._cache = {}

    def getName(self):
        return "魔都动漫"

    def init(self, extend=""):
        ext = {}
        if isinstance(extend, dict):
            ext = extend
        elif extend and str(extend).strip().startswith("{"):
            try:
                ext = json.loads(str(extend))
            except Exception:
                ext = {}
        elif extend and str(extend).strip().startswith("http"):
            ext = {"host": str(extend).strip()}
        h = str(ext.get("host") or HOST).strip()
        if not h.startswith("http"):
            h = "https://" + h
        self.host = h.rstrip("/")
        self.headers["Referer"] = self.host + "/"
        return True

    def destroy(self):
        self._cache = {}
        return True

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|#|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def action(self, action):
        return ""

    def localProxy(self, param):
        return [400, "text/plain", "no proxy", {}]

    # 网络: 单请求5s, 总时限12s, 失败不缓存
    def _get(self, path, deadline=None, referer=None):
        url = path if str(path).startswith("http") else self.host + path
        last = "网络超时"
        hdrs = dict(self.headers)
        if referer:
            hdrs["Referer"] = referer
        while True:
            left = 5.0
            if deadline:
                left = min(5.0, deadline - time.time())
                if left <= 0.3:
                    return None, last
            try:
                if requests is not None:
                    r = requests.get(url, headers=hdrs, timeout=left, verify=False)
                    if r.status_code == 200 and len(r.text) > 100:
                        return r.text, ""
                    last = "HTTP %s" % r.status_code
                else:
                    req = urllib.request.Request(url, headers=hdrs)
                    import ssl
                    ctx = ssl._create_unverified_context()
                    with urllib.request.urlopen(req, timeout=left, context=ctx) as resp:
                        raw = resp.read()
                        if "gzip" in (resp.headers.get("Content-Encoding") or "").lower():
                            raw = gzip.decompress(raw)
                        txt = raw.decode("utf-8", "ignore")
                        if len(txt) > 100:
                            return txt, ""
                        last = "页面过短"
            except Exception as e:
                last = "请求失败:%s" % type(e).__name__
            if not deadline or time.time() + 0.4 >= deadline:
                return None, last
            time.sleep(0.3)

    def _cached(self, key, ttl, fn):
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        val = fn()
        if val:
            if len(self._cache) > 200:
                self._cache = {}
            self._cache[key] = (time.time(), val)
        return val

    def _fail(self, why="网络超时"):
        return {"vod_id": "fail", "vod_name": "加载失败: " + str(why),
                "vod_pic": "", "vod_remarks": "下拉刷新重试"}

    def _fix(self, u):
        u = html.unescape(str(u or "")).strip().strip("'\"").replace("\\/", "/")
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.host + u
        return u

    def _page(self, items, pg, pagecount, why=""):
        return {"list": items or [self._fail(why or "无数据")], "page": pg,
                "pagecount": max(1, pagecount), "limit": 36,
                "total": max(1, pagecount) * max(1, len(items))}

    @staticmethod
    def _pg(pg):
        try:
            return max(1, int(pg or 1))
        except Exception:
            return 1

    def homeContent(self, filter=False):
        classes = [{"type_id": tid, "type_name": name} for tid, name in CATS]
        try:
            lst = json.loads(zlib.decompress(base64.b64decode(HOME_SNAP_B64)).decode()).get("list") or []
        except Exception:
            lst = []
        try:
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        return {"class": classes, "list": lst or [self._fail("首页快照为空")]}

    def detailContent(self, array):
        ids = array if isinstance(array, (list, tuple)) else [array]
        out = []
        for raw in ids:
            one = str(raw).strip()
            if not one or one == "fail":
                continue
            try:
                v = self._detail(one)
            except Exception:
                v = None
            out.append(v or {"vod_id": one, "vod_name": "加载失败: 详情取不到",
                             "vod_pic": "", "vod_remarks": "返回重试"})
        return {"list": out or [self._fail("详情为空")]}

    def _player_aaaa_url(self, txt):
        m = re.search(r'player_aaaa\s*=\s*(\{.*?\})\s*;?\s*</script>', txt or "", re.S)
        if not m:
            m = re.search(r'"url"\s*:\s*"([^"]+)"', txt or "")
            return html.unescape(m.group(1)).replace("\\/", "/") if m else ""
        try:
            j = json.loads(m.group(1))
            u = str(j.get("url") or "")
            if str(j.get("encrypt")) == "1":
                u = urllib.parse.unquote(u)
            elif str(j.get("encrypt")) == "2":
                try:
                    u = base64.b64decode(u).decode("utf-8", "ignore")
                except Exception:
                    pass
            return u
        except Exception:
            return ""

    def _resolve_play(self, ep_path):
        """取播放页 player_aaaa.url; share页再挖m3u8; 挖不到交壳嗅探(parse=1)"""
        header = {"User-Agent": UA, "Referer": self.host + "/", "Accept": "*/*"}
        raw = str(ep_path or "").strip()
        if raw.startswith("http") and self.isVideoFormat(raw):
            return {"parse": 0, "url": raw, "header": header,
                    "format": "application/x-mpegURL"}
        play_url = raw if raw.startswith("http") else self.host + (raw if raw.startswith("/") else "/" + raw)
        header["Referer"] = play_url
        deadline = time.time() + 12
        txt, _ = self._get(play_url, deadline=deadline)
        url = self._player_aaaa_url(txt) if txt else ""
        if not url and txt:
            mm = re.search(r"https?://[^\s\"'\\]+\.m3u8[^\s\"'\\]*", txt)
            url = mm.group(0) if mm else ""
        url = self._fix(url)
        if url and self.isVideoFormat(url):
            return {"parse": 0, "url": url, "header": header,
                    "format": "application/x-mpegURL"}
        if url.startswith("http"):
            share, _ = self._get(url, deadline=deadline, referer=play_url)
            if share:
                mm = (re.search(r'var\s+main\s*=\s*"([^"]+\.m3u8[^"]*)"', share)
                      or re.search(r"https?://[^\s\"'\\]+\.m3u8[^\s\"'\\]*", share))
                if mm:
                    return {"parse": 0, "url": self._fix(mm.group(1) if mm.lastindex else mm.group(0)),
                            "header": header, "format": "application/x-mpegURL"}
            return {"parse": 1, "url": url, "header": header}
        return {"parse": 1, "url": play_url, "header": header}

    def playerContent(self, flag, id, vipFlags=None):
        return self._resolve_play(str(id or "").strip())


    API = "/api.php/provide/vod/"

    def _api(self, query, deadline=None):
        txt, why = self._get(self.API + query, deadline=deadline or time.time() + 12)
        if not txt:
            return None, why
        try:
            return json.loads(txt), ""
        except Exception:
            return None, "接口返回非JSON"

    def _cards(self, lst):
        items = []
        for x in lst or []:
            if not x.get("vod_id") or not x.get("vod_name"):
                continue
            items.append({"vod_id": str(x["vod_id"]), "vod_name": _clean(x["vod_name"]),
                          "vod_pic": self._fix(x.get("vod_pic") or ""),
                          "vod_remarks": _clean(x.get("vod_remarks") or ""),
                          "vod_year": str(x.get("vod_year") or ""),
                          "vod_actor": _clean(x.get("vod_actor") or "")})
        return items

    def _list_page(self, query, pg, why):
        def fetch():
            data, _ = self._api(query)
            if not data:
                return None
            items = self._cards(data.get("list"))
            if not items:
                return None
            try:
                pc = max(pg, int(data.get("pagecount") or pg))
            except Exception:
                pc = pg
            return items, pc
        got = self._cached(("list", query), 300, fetch)
        if not got:
            return self._page([], pg, pg, why)
        return self._page(got[0], pg, got[1])

    def homeVideoContent(self):
        def fetch():
            data, _ = self._api("?ac=videolist&pg=1")
            return self._cards((data or {}).get("list"))[:24] if data else []
        items = self._cached("home", 600, fetch)
        return {"list": items or [self._fail()]}

    def categoryContent(self, tid, pg, filter=None, extend=None):
        pg = self._pg(pg)
        tid = str(tid or "1").strip()
        if tid not in dict(CATS):
            tid = "1"
        return self._list_page("?ac=videolist&t=%s&pg=%d" % (tid, pg), pg, "分类加载失败/超时")

    def searchContent(self, key, quick=False, pg="1"):
        pg = self._pg(pg)
        key = str(key or "").strip()
        if not key:
            return self._page([], pg, 1, "关键词为空")
        return self._list_page("?ac=videolist&wd=%s&pg=%d" % (urllib.parse.quote(key), pg),
                               pg, "搜索无结果/超时")

    def _detail(self, vid):
        vid = re.sub(r"\D", "", vid)
        if not vid:
            return None
        def fetch():
            data, _ = self._api("?ac=videolist&ids=" + vid)
            lst = (data or {}).get("list") or []
            return lst[0] if lst else None
        x = self._cached(("detail", vid), 600, fetch)
        if not x:
            return None
        return {"vod_id": vid, "vod_name": _clean(x.get("vod_name") or vid),
                "vod_pic": self._fix(x.get("vod_pic") or ""),
                "vod_year": str(x.get("vod_year") or ""),
                "vod_actor": _clean(x.get("vod_actor") or ""),
                "vod_director": _clean(x.get("vod_director") or ""),
                "vod_remarks": _clean(x.get("vod_remarks") or ""),
                "vod_content": _clean(x.get("vod_content") or x.get("vod_blurb") or "")[:2000],
                "vod_play_from": str(x.get("vod_play_from") or "默认线路"),
                "vod_play_url": str(x.get("vod_play_url") or "")}
