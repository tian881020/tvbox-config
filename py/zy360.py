# -*- coding: utf-8 -*-
"""360资源 zy360.py 自己实现: 360zy.com MacCMS provide/vod采集API(ac=detail带封面/播放, wd搜索); 伦理片分类不设栏, 违规标题过滤。首页快照秒开+后台刷新; Redmi Turbo 3 UA; 5s/12s; 失败显示原因不缓存。"""
import re, json, time, zlib, base64, html, threading
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        from spider import Spider as _Base
    except Exception:
        class _Base(object):
            pass

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"未成年|偷拍|乱伦|萝莉|少女|幼女|强奸|迷奸|incest|voyeur|"
                 r"upskirt|hidden.?cam|underage|loli|preteen|rape", re.I)
SNAP_B64 = "eNqtV2tPFFcY/iuGzy2cy5ybP6Df+62JMc2cm6UVJYolaky4lKtWIAEUWQIRBMpFVrZVLi7+F7PnzO6/6BmttnXmQOmyHzaZYR7mfZ7zvM/77v0OdT29fbvj8qUr9zv67vaa77t1uOi4Yfo7vrr08c6NtMfk9664+qvmxuhVXxnw89WOB19d+heERgFucrNRr2QTYwUMi2PmK25iowzDo5hs/JUfHinDiDhmY8YdHpdhIIgrMDjtB+ZLQTDOaGIjUh065U3Dk37oWSkoiYOGdrL5mVIQiQsxuZfVt0pB8VPKjrZcfa5UCBwXYrHeONoIchRB8fJay78FXCkobjy/s5GdPC4D4bjkbqrqD09KQfHD9U9e+MpOKSguhK9VI5xw/HDd2kZrYTQ7ftucOCri4gL6g73ALIajpzEL2sdwZc04uenfbn865Q8XBVwCoriP74vhSqyYLe8GCa9mj6uN49XWcN0dDBVwBERxbmqtuTrSOF5onKwUcSiOe1FrPZ/xgw9D6nQ8uBoeu959u+9jkP58U38OEcHAh6Lze5/+R3Ng0C+9y5790qrst7Y23dS8m5759FBvt8qf+aGvr/f25a6u/v7+zu6ea/fuYgo61c2ey4xx3nWn9/rNVHeF57sQQBSGz9ewS0vFFUcEc51aKG1CUUoBhARhzIRlnf1G9n56zy3Tk976KY/+DjeyCVFrcfQj/39WTxKEv6zeP1/3wzU/e9gaWHEvX2c7O+7XwcbBhNtdbYcDEB84KAwx48hCjqHWmgFsEFVJAEhKiNCdvTeulVDwi7+HodQcq32QA0HmK8tFOiK8pEBndy2bXW6uD7rHx+FIIACNgy1Xqfr5w0CtcfSoTV4QAhR4YUoTAjUACRWAGAIs1pCpVEopcJrKzh97/yuv5siJG93P5rbc2ny2N1akyTkTX9J8P1BxM7X3A0uN+kpz4JFfenEx7AAGufMMlcFlKSdMYpNwKQAjgloskE4VZ+dgV0IHJ/xLOm581E88DB2fTY+2Vz/KTwchjWHoG4YNtQpZyQFLEhAsiK0g2JzWOaCscyACrGi1oZXW3Ds3OJbTbKdoBGkoOgiMINEoTY1E1iIWGgcqqkDe7dTSs0QHOFI5oAW5X752lU1/Ums92WyzchIqF5xRC4TkBIW2xlpqqKHQwLIktWmKYnL/XTotjSvOUUF0d/LSrS+4kVpWO27TKSLvY2UTERxpERUhsxQnRBObMqQ0t5jZM0UXpaIDWvS4ryw1Dpf8wjM3stteAqFcdChA0BtzokTKCDNc4xRggbUhmITvs0Xn5X6BSWHCuTfb7mA8xKl7N+WHZtu0DAvVp0mKpKLWplBgA43Kg0VQzSDjWikQ03139fN6+kXRBZM3/6i6d8PZ7JsLKBczRDiTPMxgboRgKbJKJ9ZYSLFChJ6/XFKwx86+ryz6/Qm/v34BFUutCQwJaEIfcoASwzBgSmhCKAEQ6TONDWPuKGwQzb3wQ23Gj8/kBhmtZtPDbnLfzz26ABZQpyFLJAiRKEnCTRpMHv5CNWYmNVgFFuacwqOCuRfrvjrz7Z3uexdQsGG5P5QI0S0FR1hjaSm0knGrEwpjRgmDJ9qNhQhsjT12I3V/cODHp/Kp3/au9lftiVUEGoIoVTq8VhugYFg8tTGWU4FoVOzTJxCgHBTC8Jvv/PhTt7rdOBzJ5hbCz7r2shzkuyY10CrBNVRWSEUUQ5QgoRVSadg0NTr3vpzPzqLbd9f90718qVzbaNR3gnuae7sXMETTEIlaAWYpT8PCLBTTYWcmkkuiw3DlZ+d5EuOAzuCQ7a9dDIckZCGTRhoIqaKJhPnGxSEI10SEtvi/HCAtbl9u/Cgb3Guz6HzZhZbhIHwCmQEaUAZkSM0QkmFRtHkzn5mUSaxzk0LNk8tubfsiWhWL4ApouCFSQsh56FVBGE8TRGTCyRnz6OqDPwGyw2aq"

HOST="https://360zy.com"
NAME="360资源"
API_PATH="/api.php/provide/vod/"
DROP_TYPES={"5"}
CATS=[("new","[影视]最新"),("6","[影视]动作片"),("7","[影视]喜剧片"),("8","[影视]爱情片"),("9","[影视]科幻片"),("10","[影视]恐怖片"),("11","[影视]剧情片"),("20","[影视]惊悚片"),("24","[影视]悬疑片"),("25","[影视]犯罪片"),("27","[影视]纪录片"),("13","[影视]国产剧"),("15","[影视]韩国剧"),("16","[影视]欧美剧"),("30","[影视]台湾剧"),("31","[影视]日本剧"),("33","[影视]泰国剧"),("34","[影视]大陆综艺"),("35","[影视]港台综艺"),("36","[影视]日韩综艺"),("38","[动漫]国产动漫"),("40","[动漫]日韩动漫"),("47","[短剧]现代都市"),("50","[短剧]古装仙侠"),("52","[短剧]女频恋爱")]


class Spider(_Base):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}
        self._cache = {}
        self._snap = None
        self._live_home = None

    def getName(self):
        return NAME

    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|mp3|m4a|flv)(\?|$|/)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def localProxy(self, param):
        return None

    def action(self, action):
        return None

    def destroy(self):
        pass

    # ---------- http: single 5s, caller deadline 12s, success-only cache ----------
    def _req(self, url, method="GET", data=None, headers=None, deadline=None):
        if url.startswith("/"):
            url = self.host + url
        if deadline and time.time() > deadline:
            raise IOError("超时")
        hd = dict(self.headers)
        if headers:
            hd.update(headers)
        if requests is not None:
            r = requests.request(method, url, data=data, headers=hd,
                                 timeout=5, verify=False)
            if r.status_code != 200:
                raise IOError("HTTP %s" % r.status_code)
            return r.text
        body = None
        if data is not None:
            body = urllib.parse.urlencode(data).encode()
            hd["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(url, data=body, headers=hd, method=method)
        with urllib.request.urlopen(req, timeout=5) as resp:
            if resp.status != 200:
                raise IOError("HTTP %s" % resp.status)
            return resp.read().decode("utf-8", "ignore")

    def _text(self, url, deadline=None, cache=True):
        if cache:
            hit = self._cache.get(url)
            if hit and time.time() - hit[0] < 300:
                return hit[1]
        last = None
        for _ in range(2):
            try:
                t = self._req(url, deadline=deadline)
                if cache:
                    self._cache[url] = (time.time(), t)
                return t
            except Exception as e:
                last = e
                if deadline and time.time() > deadline:
                    break
        raise last or IOError("请求失败")

    def _json(self, url, deadline=None, method="GET", data=None):
        t = self._req(url, method=method, data=data, deadline=deadline) \
            if method != "GET" else self._text(url, deadline=deadline)
        return json.loads(t)

    def _err(self, e):
        msg = str(e)[:80] or e.__class__.__name__
        return {"list": [{"vod_id": "err", "vod_name": "加载失败:" + msg,
                          "vod_pic": "", "vod_remarks": "点开重试"}],
                "page": 1, "pagecount": 1, "limit": 1, "total": 1}

    def _clean(self, s):
        return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()

    def _ok(self, name):
        return bool(name) and not BAD.search(name)

    # ---------- home: snapshot instant + background refresh ----------
    def _snapshot(self):
        if self._snap is None and SNAP_B64 and not SNAP_B64.startswith("__"):
            try:
                self._snap = json.loads(zlib.decompress(
                    base64.b64decode(SNAP_B64)).decode("utf-8"))
            except Exception:
                self._snap = {}
        return self._snap or {}

    def _fetch_home(self):
        deadline = time.time() + 12
        return {"class": self._classes(),
                "list": self._home_list(deadline)}

    def homeContent(self, filter=False):
        if self._live_home:
            return self._live_home
        snap = self._snapshot()
        if snap.get("list"):
            def refresh():
                try:
                    h = self._fetch_home()
                    if h.get("list"):
                        self._live_home = h
                except Exception:
                    pass
            threading.Thread(target=refresh, daemon=True).start()
            return snap
        try:
            h = self._fetch_home()
            if not h.get("list"):
                raise IOError("首页为空")
            self._live_home = h
            return h
        except Exception as e:
            r = self._err(e)
            r["class"] = self._classes()
            return r

    def homeVideoContent(self):
        return {"list": self.homeContent(False).get("list", [])}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        try:
            lst, pagecount = self._category(str(tid), int(pg or 1),
                                            time.time() + 12)
            if not lst:
                raise IOError("分类为空")
            return {"list": lst, "page": int(pg or 1),
                    "pagecount": pagecount or int(pg or 1),
                    "limit": len(lst), "total": len(lst) * (pagecount or 1)}
        except Exception as e:
            return self._err(e)

    def searchContent(self, key, quick=False, pg="1"):
        if BAD.search(key or ""):
            return {"list": [], "page": 1, "pagecount": 1, "limit": 0, "total": 0}
        try:
            lst = self._search(key, int(pg or 1), time.time() + 12)
            return {"list": lst, "page": int(pg or 1), "pagecount": 1,
                    "limit": len(lst), "total": len(lst)}
        except Exception as e:
            return self._err(e)

    def detailContent(self, ids):
        try:
            lst = self._detail([str(i) for i in (ids or [])], time.time() + 12)
            if not lst:
                raise IOError("详情为空")
            return {"list": lst}
        except Exception as e:
            return self._err(e)

    def playerContent(self, flag, id, vipFlags=None):
        try:
            url, headers = self._player(flag or "", str(id), time.time() + 12)
            if not url:
                raise IOError("未解析出播放地址")
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": headers or {"User-Agent": UA,
                                           "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 0, "playUrl": "", "url": "",
                    "msg": "加载失败:" + str(e)[:80]}
    # ---------- MacCMS provide API ----------
    def _api(self, params, deadline):
        q = urllib.parse.urlencode(params)
        d = self._json(self.host + API_PATH + "?" + q, deadline=deadline)
        if not isinstance(d, dict) or not d.get("list"):
            return d if isinstance(d, dict) else {}
        return d

    def _cards(self, items):
        out, seen = [], set()
        for v in items or []:
            vid = str(v.get("vod_id") or "")
            name = self._clean(v.get("vod_name") or "")
            if not vid or vid in seen or not self._ok(name):
                continue
            if str(v.get("type_id")) in DROP_TYPES:
                continue
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": v.get("vod_pic") or "",
                        "vod_remarks": v.get("vod_remarks") or ""})
        return out

    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CATS]

    def _home_list(self, deadline):
        d = self._api({"ac": "detail", "pg": 1}, deadline)
        return self._cards(d.get("list"))[:36]

    def _category(self, tid, pg, deadline):
        p = {"ac": "detail", "pg": pg}
        if tid not in ("new", "0", ""):
            p["t"] = tid
        d = self._api(p, deadline)
        return self._cards(d.get("list")), int(d.get("pagecount") or 1)

    def _search(self, key, pg, deadline):
        d = self._api({"ac": "detail", "wd": key, "pg": pg}, deadline)
        return self._cards(d.get("list"))

    def _detail(self, ids, deadline):
        d = self._api({"ac": "detail", "ids": ",".join(ids)}, deadline)
        out = []
        for v in d.get("list") or []:
            name = self._clean(v.get("vod_name") or "")
            if not self._ok(name) or not v.get("vod_play_url"):
                continue
            out.append({
                "vod_id": str(v.get("vod_id")), "vod_name": name,
                "vod_pic": v.get("vod_pic") or "",
                "vod_remarks": v.get("vod_remarks") or "",
                "vod_year": str(v.get("vod_year") or ""),
                "vod_area": v.get("vod_area") or "",
                "vod_actor": v.get("vod_actor") or "",
                "vod_director": v.get("vod_director") or "",
                "vod_content": self._clean(v.get("vod_content") or ""),
                "vod_play_from": v.get("vod_play_from") or "播放",
                "vod_play_url": v.get("vod_play_url") or ""})
        return out

    def _player(self, flag, id, deadline):
        if id.startswith("http"):
            return id, None
        raise IOError("播放地址无效")
