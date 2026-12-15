import base64
import zlib
import json
# -*- coding: utf-8 -*-
# PornTrex 成人站源，OK影视/Py影视 type=3（2026-12-14 实测）
# 域名轮换时改 HOST，或在配置 extend 里传新域名
import html as _html
import re
import urllib.parse
import urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as _Base
except Exception:
    class _Base(object):
        pass

class Spider(_Base):
    HOST = "https://www.porntrex.com"
    NAME = "PornTrex"
    UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    HOSTS = ["https://www.porntrex.com", "https://porntrex.com"]
    # 未成年相关噱头一律过滤（分类和标题）
    BAD = ("萝莉","幼女","未成年","loli","lolita","teen","underage","schoolgirl","school girl","young girl","child","preteen","jailbait")
    CATS = [('milf', '熟女'), ('japanese', '日本'), ('chinese', '国产'), ('amateur', '素人'), ('lesbian', '女同'), ('anal', '肛交'), ('big-tits', '巨乳'), ('creampie', '内射'), ('wife', '人妻'), ('massage', '按摩')]
    def __init__(self):
        try: super().__init__()
        except Exception: pass
        self.host = self.HOST
        self._sess = requests.Session() if requests else None
    def init(self, extend=""):
        if extend and isinstance(extend, str) and extend.startswith("http"):
            self.host = extend.rstrip("/")
        return None
    def getName(self): return self.NAME
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or ""))
    def manualVideoCheck(self): return False
    def destroy(self): pass
    def getDependence(self): return []
    def localProxy(self, param): return [404, "text/plain", b"", {}]
    def action(self, action=""): return ""
    def _bad(self, s):
        s = (s or "").lower()
        return any(b in s for b in self.BAD)
    def _get(self, path):
        # 手机端修复：超时8秒、失败立刻换域名、非200/短响应视为失败，避免一直转圈
        if path.startswith("http"):
            urls = [path]
        else:
            hosts = [self.host] + [h for h in self.HOSTS if h != self.host]
            urls = [h + path for h in hosts]
        headers = {"User-Agent": self.UA, "Accept-Language": "zh-CN,zh;q=0.9",
                   "Accept-Encoding": "gzip, deflate", "Referer": self.host + "/"}
        last = None
        for url in urls:
            try:
                if self._sess is not None:
                    r = self._sess.get(url, headers=headers, timeout=(4, 8), verify=False)
                    if r.status_code != 200 or len(r.text) < 5000:
                        last = Exception("HTTP %s len %s" % (r.status_code, len(r.text)))
                        continue
                    return _html.unescape(r.text)
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=8) as resp:
                    text = resp.read().decode("utf-8", "ignore")
                    if len(text) < 5000:
                        last = Exception("short response")
                        continue
                    return _html.unescape(text)
            except Exception as e:
                last = e
        raise last
    def _play(self, play):
        return {"parse": 0 if play else 1, "jx": 0, "url": play,
                "header": {"User-Agent": self.UA, "Referer": self.host + "/"},
                "format": "video/mp4"}

    def _cards(self, text):
        out, seen = [], set()
        for path, pic, name in re.findall(r'href="(https://www\.porntrex\.com/video/\d+/[^"]+)"[^>]*>.*?<img[^>]+data-src="([^"]+)"[^>]+alt="([^"]*)"', text, re.S):
            if path in seen or self._bad(name) or self._bad(path): continue
            seen.add(path)
            if pic.startswith("//"): pic = "https:" + pic
            out.append({"vod_id": path, "vod_name": name.strip(), "vod_pic": pic, "vod_remarks": ""})
        return out
    def homeVideoContent(self):
        try:
            r = super().homeVideoContent()
            if r and r.get("list"):
                return r
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            tid = snap["class"][0]["type_id"]
            c = self.categoryContent(tid, 1, False, {})
            return {"list": c.get("list", [])}
        except Exception:
            return {"list": []}

    def homeContent(self, filter=None):
        lst = []
        try: lst = self._cards(self._get("/latest-updates/"))[:30]
        except Exception: pass
        return {"class": [{"type_id": k, "type_name": v} for k, v in self.CATS], "filters": {}, "list": lst}
    def homeVideoContent(self): return {"list": []}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = int(pg or 1)
        try:
            lst = self._cards(self._get("/categories/%s/%d/" % (str(tid), pg)))[:36]
        except Exception:
            lst = []
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg, "limit": len(lst), "total": 999999}
    def detailContent(self, ids):
        url = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        text = self._get(url)
        title = re.search(r"<title>(.*?)</title>", text, re.S)
        name = title.group(1).strip() if title else url
        mp4s = re.findall(r"https?://[^/\s]+/get_file/[^\s<>]+\.mp4/?", text.replace("\\/", "/"))
        play = ""
        for res in ("_720p", "_1080p", ".mp4"):
            hit = [u for u in mp4s if res in u]
            if hit: play = hit[0]; break
        pic = re.search(r'property="og:image" content="([^"]+)"', text)
        cookie = ""
        if self._sess is not None:
            cookie = "; ".join("%s=%s" % (c.name, c.value) for c in self._sess.cookies)
        vod = {"vod_id": url, "vod_name": name, "vod_pic": pic.group(1) if pic else "",
               "vod_play_from": "在线播放", "vod_play_url": ("第1集$" + play + "|" + url + "|" + cookie) if play else "",
               "vod_content": "", "vod_remarks": ""}
        return {"list": [vod]}
    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        try: lst = self._cards(self._get("/search/%s/%d/" % (urllib.parse.quote(str(key)), pg)))[:36]
        except Exception: lst = []
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg, "limit": len(lst), "total": 999999}
    def playerContent(self, flag, ids, vipFlags=None):
        url = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        ref = self.host + "/"
        cookie = ""
        if "|" in url:
            parts = url.split("|", 2)
            url, ref = parts[0], parts[1]
            if len(parts) > 2: cookie = parts[2]
        out = self._play(url)
        out["header"]["Referer"] = ref
        if cookie: out["header"]["Cookie"] = cookie
        return out


# ---- 首屏快照：栏目秒出，后台预热首页列表 ----
_SNAP_B64 = "eNpt0UsKwjAQBuCrlKz1Al5FRKY11ZGklCYiUroRFQQXunKhoAvrA1wIFcSKt2mqx7DiSqbLTD5+5hEyR4BSrGbVQ6YHPm9iq3gwicJlFetX8kDyb/E12Zg4YVHF+rNd8MHjihOfL+N8fSbe6WApN6tnlh4IBwma9wLazXWbpSnhgisbwaPpcWLmM5rugSD2PVxl6Y5YG9tVjVrR7Nsxu9PFOAEH6WPJpJOxuYyI76NLbTGj2T+IlcXVoF2y89k0X5xY1Cg+XBSaB9/jhlH0AYpbstE="
_OrigSpider = Spider


class Spider(_OrigSpider):
    def homeVideoContent(self):
        try:
            r = super().homeVideoContent()
            if r and r.get("list"):
                return r
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            tid = snap["class"][0]["type_id"]
            c = self.categoryContent(tid, 1, False, {})
            return {"list": c.get("list", [])}
        except Exception:
            return {"list": []}

    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            return {"class": snap.get("class", []), "filters": snap.get("filters", {}), "list": []}
        except Exception:
            return super().homeContent(filter)
