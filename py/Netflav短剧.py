# -*- coding: utf-8 -*-
# Netflav短剧 MacCMS/同类站源，OK影视/Py影视 type=3（2026-12-14 实测）
# 域名轮换时改 HOST，或在配置 extend 里传新域名（http 开头即可）
import html as _html
import json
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
    HOST = "https://hdnetflav.com"
    UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36")
    def __init__(self):
        try: super().__init__()
        except Exception: pass
        self.host = self.HOST
        self._sess = requests.Session() if requests else None
    def init(self, extend=""):
        if extend and isinstance(extend, str) and extend.startswith("http"):
            self.host = extend.rstrip("/")
        return None
    def getName(self): return "Netflav短剧"
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or ""))
    def manualVideoCheck(self): return False
    def destroy(self): pass
    def getDependence(self): return []
    def localProxy(self, param): return [404, "text/plain", b"", {}]
    def action(self, action=""): return ""
    def _get(self, path):
        url = path if path.startswith("http") else self.host + path
        headers = {"User-Agent": self.UA, "Accept-Language": "zh-CN,zh;q=0.9", "Referer": self.host + "/"}
        last = None
        for _ in range(2):
            try:
                if self._sess is not None:
                    r = self._sess.get(url, headers=headers, timeout=15, verify=False)
                    if r.url:
                        u = urllib.parse.urlparse(r.url)
                        if u.netloc and u.netloc == urllib.parse.urlparse(self.host).netloc:
                            pass
                        elif u.netloc and "play.php" not in r.url:
                            self.host = u.scheme + "://" + u.netloc
                    return _html.unescape(r.text)
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=15) as resp:
                    return _html.unescape(resp.read().decode("utf-8", "ignore"))
            except Exception as e:
                last = e
        raise last
    def _play(self, play):
        return {"parse": 0 if play else 1, "jx": 0, "url": play,
                "header": {"User-Agent": self.UA, "Referer": self.host + "/"},
                "format": "application/x-mpegURL"}
    def _m3u8(self, text):
        text = text.replace("\\/", "/").replace("\\u0026", "&")
        m = re.search(r"player_aaaa\s*=\s*(\{.*?\})\s*</script>", text, re.S)
        if m:
            try:
                data = json.loads(m.group(1)); play = data.get("url") or ""
                enc = data.get("encrypt", 0)
                if play and enc in (1, 2):
                    import base64
                    play = base64.b64decode(play).decode("utf-8", "ignore")
                    if enc == 2: play = urllib.parse.unquote(play)
                if play: return play
            except Exception: pass
        mm = re.search(r'https?://[^\s"\'<>\\]+\.(?:m3u8|mp4)[^\s"\'<>\\]*', text)
        return mm.group(0) if mm else ""

    def _cards(self, text):
        out, seen = [], set()
        for vid, pic, name in re.findall(r'href="/vod/detail/id/(\d+)\.html"[^>]*>\s*<img[^>]+(?:data-original|data-src|src)="([^"]*)"[^>]*alt="([^"]*)"', text):
            if vid in seen: continue
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name.strip(), "vod_pic": (self.host + pic) if pic.startswith("/") else pic, "vod_remarks": ""})
        if not out:
            for vid, name in re.findall(r'href="/vod/detail/id/(\d+)\.html"[^>]*title="([^"]+)"', text):
                if vid not in seen:
                    seen.add(vid)
                    out.append({"vod_id": vid, "vod_name": name.strip(), "vod_pic": "", "vod_remarks": ""})
        if not out:
            for vid in re.findall(r'href="/vod/detail/id/(\d+)\.html"', text):
                if vid not in seen:
                    seen.add(vid)
                    out.append({"vod_id": vid, "vod_name": vid, "vod_pic": "", "vod_remarks": ""})
        return out
    def homeContent(self, filter=None):
        try: lst = self._cards(self._get("/"))
        except Exception: lst = []
        return {"class": [{"type_id": "1", "type_name": "全部短剧"}], "filters": {}, "list": lst}
    def homeVideoContent(self): return {"list": []}
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = int(pg or 1)
        lst = self._cards(self._get("/vod/show/id/1/page/%d.html" % pg))
        return {"list": lst, "page": pg, "pagecount": pg + 1 if lst else pg, "limit": len(lst), "total": 999999}
    def detailContent(self, ids):
        vid = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        vid = re.search(r"\d+", vid).group(0)
        text = self._get("/vod/detail/id/%s.html" % vid)
        title = re.search(r"<title>(.*?)</title>", text, re.S)
        name = title.group(1).split("-")[0].strip() if title else vid
        pic = re.search(r'(?:data-original|data-src|src)="(https?://[^"]+\.(?:jpg|png|webp)[^"]*)"', text)
        lines = {}
        for sid, nid in re.findall(r'href="/vod/play/id/%s/sid/(\d+)/nid/(\d+)\.html"' % vid, text):
            lines.setdefault(sid, {})[int(nid)] = "第%s集$/vod/play/id/%s/sid/%s/nid/%s.html" % (nid, vid, sid, nid)
        play_from, play_url = [], []
        for sid in sorted(lines, key=int):
            play_from.append("线路%s" % sid)
            play_url.append("#".join(lines[sid][k] for k in sorted(lines[sid])))
        vod = {"vod_id": vid, "vod_name": name, "vod_pic": ((self.host + pic.group(1)) if pic and pic.group(1).startswith("/") else (pic.group(1) if pic else "")),
               "vod_play_from": "$$$".join(play_from) or "在线播放", "vod_play_url": "$$$".join(play_url),
               "vod_content": "", "vod_remarks": ""}
        return {"list": [vod]}
    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        try: lst = self._cards(self._get("/vod/search/wd/%s.html" % urllib.parse.quote(str(key))))
        except Exception: lst = []
        return {"list": lst, "page": pg, "pagecount": pg, "limit": len(lst), "total": len(lst)}
    def playerContent(self, flag, ids, vipFlags=None):
        url = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
        if re.search(r"\.(m3u8|mp4)(\?|$)", url): return self._play(url)
        return self._play(self._m3u8(self._get(url if url.startswith("/") else "/" + url.lstrip("/"))))
