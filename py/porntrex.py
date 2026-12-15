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
            return {"list": snap.get("list", [])}

    def homeContent(self, filter=None):
        lst = []
        try: lst = self._cards(self._get("/latest-updates/"))[:30]
        except Exception: pass
        return {"class": [{"type_id": k, "type_name": v} for k, v in self.CATS], "filters": {}, "list": lst}
    def homeVideoContent(self): return {"list": snap.get("list", [])}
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
_SNAP_B64 = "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"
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
            return {"list": snap.get("list", [])}

    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            return {"class": snap.get("class", []), "filters": snap.get("filters", {}), "list": snap.get("list", [])}
        except Exception:
            return super().homeContent(filter)
