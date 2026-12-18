# -*- coding: utf-8 -*-
import base64, hashlib, html as _html, json, re, threading, time, urllib.parse, urllib.request, zlib
try:
    from base.spider import Spider as _Base
except Exception:
    try:
        from spider import Spider as _Base
    except Exception:
        class _Base(object):
            def fetch(self, url, headers=None, timeout=5, **kw):
                raise RuntimeError("no base fetch")
            def post(self, url, data=None, headers=None, timeout=5, **kw):
                raise RuntimeError("no base post")
UA = "Mozilla/5.0 (Linux; Android 14; 23113RKC6C Build/UKQ1.230804.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/126.0.6478.71 Mobile Safari/537.36"
BAD = ("未成年", "偷拍", "乱伦", "幼女", "萝莉")
def _clean(s):
    return _html.unescape(re.sub(r"<[^>]+>", "", str(s or ""))).strip()
def _bad(s):
    return any(w in str(s or "") for w in BAD)

class Spider(_Base):
    def __init__(self):
        try: super().__init__()
        except Exception: pass
        self._snap = None; self._refreshing = False; self._deadline = 0
    def init(self, extend=""):
        self.extend = extend or ""
    def getName(self): return self.NAME
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4|mp3|m4a)(\?|$)", str(url or ""), re.I))
    def manualVideoCheck(self): return False
    def destroy(self): pass
    def localProxy(self, params): return [404, "text/plain", "not found"]
    # ---- network: single 5s, total 12s, urllib fallback ----
    def _req(self, url, headers=None, data=None, method=None):
        if not self._deadline: self._deadline = time.time() + 12
        left = self._deadline - time.time()
        if left <= 0: raise TimeoutError("总超时12s")
        timeout = max(1, min(5, left))
        h = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
        if headers: h.update(headers)
        body = None
        if data is not None:
            body = data if isinstance(data, (bytes, str)) else json.dumps(data)
            if isinstance(body, str): body = body.encode("utf-8")
            h.setdefault("Content-Type", "application/json")
        try:
            if method == "POST" or body is not None:
                r = self.post(url, data=body, headers=h, timeout=timeout)
            else:
                r = self.fetch(url, headers=h, timeout=timeout)
            text = r.text if hasattr(r, "text") else str(r)
            try:
                if "\\u00" not in text: text = text.encode("latin-1").decode("utf-8")
            except Exception: pass
            code = getattr(r, "status_code", 200)
            if code and code >= 400: raise RuntimeError("HTTP %s" % code)
            return text
        except Exception as e1:
            if "timed out" in str(e1).lower() or "timeout" in type(e1).__name__.lower():
                raise RuntimeError("请求超时5s")
            try:
                req = urllib.request.Request(url, data=body, headers=h, method=method or ("POST" if body else "GET"))
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    return resp.read().decode("utf-8", "ignore")
            except Exception as e2:
                raise RuntimeError(str(e2)[:80] or str(e1)[:80])
    def _json(self, url, headers=None, data=None):
        return json.loads(self._req(url, headers=headers, data=data))
    def _fail(self, reason):
        return [{"vod_id": "fail", "vod_name": "加载失败:" + str(reason)[:60], "vod_pic": "", "vod_remarks": "点返回重试"}]
    def _item(self, vid, name, pic="", remarks=""):
        return {"vod_id": str(vid), "vod_name": _clean(name), "vod_pic": pic or "", "vod_remarks": _clean(remarks)}
    def _cards(self, text, href_pat, base):
        items, seen = [], set()
        for m in re.finditer(r'<a[^>]+href="(' + href_pat + r')"[^>]*>(.*?)</a>', text, re.S):
            href, inner = m.group(1), m.group(2)
            if href in seen: continue
            seg = text[max(0, m.start()-200):m.end()+400]
            title = ""
            tm = re.search(r'title="([^"]{1,80})"', m.group(0)) or re.search(r'alt="([^"]{1,80})"', inner)
            if tm: title = tm.group(1)
            if not title:
                title = _clean(inner)
            title = re.sub(r"^(HD|正片|完结|更新至\d+集|全\d+集|\d+\.\d+分)\s*", "", _clean(title))
            if not title or len(title) < 1 or _bad(title): continue
            pic = ""
            pm = re.search(r'(?:data-original|data-src|src)="(https?://[^"]+?\.(?:jpg|jpeg|png|webp)[^"]*)"', seg, re.I)
            if pm and "placeholder" not in pm.group(1) and "logo" not in pm.group(1): pic = _html.unescape(pm.group(1))
            rm = re.search(r'(?:pic-text|remarks|note)[^>]*>([^<]{1,20})<', seg)
            seen.add(href)
            items.append(self._item(urllib.parse.urljoin(base, href), title, pic, rm.group(1) if rm else ""))
        return items
    # ---- home: snapshot instant + background refresh ----
    def _classes(self):
        return [{"type_id": str(i), "type_name": n} for i, n in self.CLASSES]
    def _snapshot(self):
        if self._snap is None:
            try: self._snap = json.loads(zlib.decompress(base64.b64decode(self.SNAPSHOT)).decode("utf-8"))
            except Exception: self._snap = {"class": self._classes(), "list": []}
        return self._snap
    def _refresh(self):
        if self._refreshing: return
        self._refreshing = True
        def run():
            try:
                self._deadline = time.time() + 12
                data = self._home_data()
                if data.get("list"): self._snap = data
            except Exception: pass
            self._refreshing = False; self._deadline = 0
        threading.Thread(target=run, daemon=True).start()
    def homeContent(self, filter=False):
        snap = self._snapshot()
        if snap.get("list"):
            self._refresh()
            return {"class": snap.get("class") or self._classes(), "list": snap["list"]}
        self._deadline = time.time() + 12
        try:
            data = self._home_data()
            if data.get("list"): self._snap = data; return data
            return {"class": self._classes(), "list": self._fail("首页无数据")}
        except Exception as e:
            return {"class": self._classes(), "list": self._fail(e)}
        finally: self._deadline = 0
    def homeVideoContent(self):
        return {"list": self.homeContent(False).get("list", [])}
    def categoryContent(self, tid, pg, filter=False, extend=None):
        self._deadline = time.time() + 12
        try:
            lst = self._category(str(tid), int(pg or 1))
            if not lst: lst = self._fail("分类无数据")
            return {"list": lst, "page": int(pg or 1), "pagecount": 999, "limit": len(lst), "total": 9999}
        except Exception as e:
            return {"list": self._fail(e), "page": int(pg or 1), "pagecount": 1, "limit": 1, "total": 1}
        finally: self._deadline = 0
    def detailContent(self, ids):
        self._deadline = time.time() + 12
        try:
            vid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
            return {"list": [self._detail(vid)]}
        except Exception as e:
            return {"list": [{"vod_id": "fail", "vod_name": "加载失败:" + str(e)[:60], "vod_pic": "", "vod_play_from": "线路", "vod_play_url": "重试$fail"}]}
        finally: self._deadline = 0
    def searchContent(self, key, quick=False, pg="1"):
        self._deadline = time.time() + 12
        try:
            lst = self._search(str(key), int(pg or 1))
            if not lst: lst = self._fail("搜索无结果")
            return {"list": lst, "page": int(pg or 1), "pagecount": 999, "limit": len(lst), "total": 9999}
        except Exception as e:
            return {"list": self._fail(e), "page": 1, "pagecount": 1, "limit": 1, "total": 1}
        finally: self._deadline = 0
    def playerContent(self, flag, id, vipFlags=None):
        self._deadline = time.time() + 12
        try:
            url, headers = self._play(str(flag or ""), str(id))
            if not url: raise RuntimeError("未解析出播放地址")
            return {"parse": 0, "url": url, "header": headers or {"User-Agent": UA}}
        except Exception as e:
            return {"parse": 0, "url": "", "header": {"User-Agent": UA}, "error": "加载失败:" + str(e)[:60]}
        finally: self._deadline = 0

    NAME = "[影视]iKanPP"
    HOST = "https://www.ikanpp.com"
    CLASSES = [("movie","[影视]电影"),("tv","[影视]电视剧"),("anime","[动漫]动漫"),("variety","[影视]综艺"),("documentary","[影视]纪录片"),("short","[短剧]短剧")]
    SNAPSHOT = "eJytlG1P2lAUx7+K6WsjLaUP+E4QZIqDqSBgiKm00IqltS0UNCZuyRA0yzRxzMxtzm3oom66uAd5cJ+mD/DKr7AyZrLZaWiyV+f23Pu/93f/p+cuA4kFQhSBwb6ZZUAq8NQsQxofAMvlGAro7+vmMgRLdbIz6uXn1mExrm9/NUbASn/fXyIpd5fCCGr50CQiMgz7r5PWP2jN43g3mEQ5QmAoqXD7cY1mq1w3yUgukWWpjEQId0jrR+rlM728ZlKLNCdIZp2+99G4V7wbgJW4sWCBEaWupTmO/K1m0jhodyJgZ4NO9lqvNKpKo6LU60ptQ918cj3NM4nOLC1JvDhos8myPMCkiQzPDyQ41sawKRs5Z+NpTuJs7KxASAw3y3OiRAk23u6EcQjBUAc+MM+nrjcUKJYQ0p1KA92b/YkGQSgGojfRtPNq+9VbA613KBkBQRvuDuepJTGN+/w+tx33Ds95fJ4kjfLjoZ6JcBDGMOQmkVo8a6+tt3ePWq8tOPULamHIzuRdyFgy6HfIdCrgW4QmQqOhglfO9QwF4nYYNUG1Dypac9siDuKOkXk/4+Kj466IzIFCVkCjS7GpcNBhxSMIw0wevTzTN4ut/apSe9M6/WGRq0D7Jng/LRHeyEh0XPQg/iwxkYtFRQyzYBOOoE4T1/m+VrOKI9ORCBrGQqQrcU+YElPk8FTAQy8uykkrvxLkwOGbOHrlVKkXr5oPtdKWWj1Xn25oO6fGQFs9VC4aSq3cWn38f5oRc+IohvTejCACo5jJPq30pX28o9Q2jXdCK+1cNV9o30/0R03t+Tel8c6irUvT2di0d6yQItARL0ykBHo0g4ckcnwy2zOm0+l0QGZbmxXl4ki5KKnvjy1CpTLuCAMJBZTwsI5MIAxH4KjdMxdAJ71Wag07TR2q735S1xpGQfX6gb6111o/sYgGB5LIAwoOSvfnfXkqyBQgccyddQ9xo+itaPGVn923sME="
    def _hdr(self, ref=None):
        return {"Referer": ref or self.HOST + "/", "Accept": "application/json", "X-Requested-With": "XMLHttpRequest", "Sec-Fetch-Site": "same-origin"}
    def _parse_list(self, text):
        items, seen = [], set()
        for m in re.finditer(r'"name":"([^"]+)","url":"https://www\.ikanpp\.com/title/(ik\d+)-[^"]*"(?:,"image":"([^"]+)")?', text):
            if m.group(2) in seen or _bad(m.group(1)): continue
            seen.add(m.group(2)); items.append(self._item(m.group(2), m.group(1), m.group(3) or ""))
        if not items:
            for it in self._cards(text, r"/title/(ik\d+)-[^\"]*", self.HOST):
                vid = re.search(r"(ik\d+)", it["vod_id"]).group(1)
                if vid not in seen: seen.add(vid); it["vod_id"] = vid; items.append(it)
        return items[:60]
    def _home_data(self):
        text = self._req(self.HOST + "/movie")
        return {"class": self._classes(), "list": self._parse_list(text)}
    def _category(self, tid, pg):
        url = self.HOST + "/" + tid + (("?page=%d" % pg) if pg > 1 else "")
        return self._parse_list(self._req(url))
    def _search(self, key, pg):
        d = self._json(self.HOST + "/api/suggest?q=" + urllib.parse.quote(key) + "&limit=30", headers=self._hdr())
        return [self._item(x.get("id"), x.get("title"), x.get("poster"), x.get("status") or x.get("year") or "") for x in d.get("items", []) if not _bad(x.get("title"))]
    def _detail(self, vid):
        vid = re.search(r"(ik\d+)", vid).group(1)
        d = self._json(self.HOST + "/api/lines?title=" + vid, headers=self._hdr(self.HOST + "/title/" + vid))
        froms, urls, name, pic = [], [], vid, ""
        for line in d.get("lines", [])[:8]:
            eps = []
            for ep in line.get("episodes", []):
                u = ep.get("url") or ""
                q = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
                epno = (q.get("ep") or ["1"])[0]; ln = (q.get("line") or [line.get("sourceId") or ""])[0]
                eps.append("%s$%s|%s|%s" % (_clean(ep.get("name") or epno), vid, ln, epno))
            if eps:
                froms.append(_clean(line.get("sourceName") or "线路")); urls.append("#".join(eps))
        if not urls: raise RuntimeError("无播放线路")
        try:
            page = self._req(self.HOST + "/title/" + vid)
            tm = re.search(r"<title>([^<|_]+)", page)
            if tm: name = _clean(tm.group(1))
            pm = re.search(r'"image":"([^"]+)"', page)
            if pm: pic = pm.group(1)
        except Exception: pass
        return {"vod_id": vid, "vod_name": name, "vod_pic": pic, "vod_play_from": "$$$".join(froms), "vod_play_url": "$$$".join(urls)}
    def _play(self, flag, pid):
        vid, ln, epno = (pid.split("|") + ["", "1"])[:3]
        q = "title=%s&play=1" % urllib.parse.quote(vid)
        if ln: q += "&ws=" + urllib.parse.quote(ln)
        if epno: q += "&wep=" + urllib.parse.quote(epno)
        d = self._json(self.HOST + "/api/lines?" + q, headers=self._hdr(self.HOST + "/title/" + vid))
        return (d.get("stream") or {}).get("url") or "", {"User-Agent": UA, "Referer": self.HOST + "/"}
