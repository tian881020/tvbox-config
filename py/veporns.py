# -*- coding: utf-8 -*-
"""
Veporns TVBox Python 源 v1 (在线源写法, 2026-12-17 实测)
注: veporns.com 本机连接超时, 实际站为 veporn.com (Next.js SSR + JSON API)。
实测: /api/categories 61分类(剔teen/old-and-young后59栏+最新/热门/高分/最长=63栏);
 /api/videos?sort=newest|most_viewed|top_rated|longest&category=<slug>&cursor=<游标>&limit=N
 游标分页(data/nextCursor/hasMore), 列表直接带 cdnUrl mp4直链+thumbnailUrl封面;
 搜索 /api/videos?q=<词> 同样游标分页; 详情 /api/videos/<slug> 返回 cdnUrl 直链现取。
 未成年/偷拍/乱伦/强奸等分类不设+标题/标签过滤; 首页快照秒开+后台刷新; 手机规格5s/12s, 失败显示原因不缓存。
"""
import re, json, time, zlib, base64, html, threading
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

HOST = "https://veporn.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|schoolboy|student|incest|"
                 r"stepmom|stepdad|stepfather|stepmother|stepsis|stepsister|stepbro|stepbrother|"
                 r"daughter|sister|brother|babysitter|hidden cam|spy cam|voyeur|rape|forced|"
                 r"blackmail|sleeping|passed out|drunk|unconscious|\bmom\b|mommy|mother|father|"
                 r"\bdad\b|\bson\b|family|young girl|"
                 r"萝莉|少女|学生|乱伦|偷拍|未成年|强奸|继母|继父", re.I)
CATS = [('amateur', 'amateur'), ('anal', 'anal'), ('asian', 'asian'), ('babe', 'babe'), ('bdsm', 'bdsm'), ('beach', 'beach'), ('big-ass', 'big ass'), ('big-dick', 'big dick'), ('big-tits', 'big tits'), ('bisexual', 'bisexual'), ('blonde', 'blonde'), ('blowjob', 'blowjob'), ('bondage', 'bondage'), ('brunette', 'brunette'), ('cartoon', 'cartoon'), ('casting', 'casting'), ('creampie', 'creampie'), ('cumshot', 'cumshot'), ('deepthroat', 'deepthroat'), ('ebony', 'ebony'), ('fetish', 'fetish'), ('fingering', 'fingering'), ('fisting', 'fisting'), ('gangbang', 'gangbang'), ('group-sex', 'group sex'), ('hairy', 'hairy'), ('handjob', 'handjob'), ('interracial', 'interracial'), ('japanese', 'japanese'), ('latina', 'latina'), ('lesbians', 'lesbians'), ('long-hair', 'long hair'), ('massage', 'massage'), ('masturbation', 'masturbation'), ('mature', 'mature'), ('milf', 'milf'), ('moaning', 'moaning'), ('orgasm', 'orgasm'), ('orgy', 'orgy'), ('outdoor', 'outdoor'), ('pickup', 'pickup'), ('pov', 'pov'), ('public', 'public'), ('pussy-licking', 'pussy licking'), ('redhead', 'redhead'), ('russian', 'russian'), ('sex-party', 'sex party'), ('shaved-pussy', 'shaved pussy'), ('shemales', 'shemales'), ('small-tits', 'small tits'), ('squeezing-tits', 'squeezing tits'), ('squirt', 'squirt'), ('stockings', 'stockings'), ('tattooed', 'tattooed'), ('threesome', 'threesome'), ('undressing', 'undressing'), ('uniforms', 'uniforms'), ('vibrator', 'vibrator'), ('vintage', 'vintage')]
SNAP_B64 = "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"


class Spider(BaseSpider):
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._cursors = {}
        self._snap = None

    def getName(self): return "Veporns"
    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))
    def manualVideoCheck(self): return False
    def getDependence(self): return []
    def localProxy(self, param): return None
    def action(self, action): return None
    def destroy(self): pass

    def _get_json(self, path, deadline=None):
        url = path if path.startswith("http") else self.host + path
        hit = self._cache.get(url)
        if hit and time.time() - hit[0] < 300: return hit[1]
        last = None
        for _ in range(2):
            if deadline and time.time() > deadline: break
            try:
                if requests is not None:
                    r = requests.get(url, headers=self.headers, timeout=5)
                    if r.status_code != 200: raise IOError("HTTP %s" % r.status_code)
                    data = r.json()
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        data = json.loads(resp.read().decode("utf-8", "ignore"))
                self._cache[url] = (time.time(), data)
                return data
            except Exception as e:
                last = e
        raise last or IOError("超时")

    @staticmethod
    def _dur(sec):
        sec = int(sec or 0)
        h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
        return ("%d:%02d:%02d" % (h, m, s)) if h else ("%d:%02d" % (m, s))

    def _card(self, d):
        pic = d.get("thumbnailUrl") or ""
        if pic.startswith("/"): pic = self.host + pic
        return {"vod_id": d.get("slug") or "",
                "vod_name": html.unescape(d.get("title") or ""),
                "vod_pic": pic,
                "vod_remarks": ((d.get("quality") or "") + " " + self._dur(d.get("duration"))).strip()}

    def _cards(self, data):
        out, seen = [], set()
        for d in data or []:
            slug = d.get("slug") or ""
            if not slug or slug in seen: continue
            seen.add(slug)
            text = "%s %s %s" % (d.get("title") or "", slug, " ".join(d.get("tags") or []))
            if BAD.search(text): continue
            out.append(self._card(d))
        return out

    def _classes(self):
        return ([{"type_id": "newest", "type_name": "最新"},
                 {"type_id": "most_viewed", "type_name": "热门"},
                 {"type_id": "top_rated", "type_name": "高分"},
                 {"type_id": "longest", "type_name": "最长"}] +
                [{"type_id": "cat:" + k, "type_name": v} for k, v in CATS])

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(base64.b64decode(SNAP_B64)).decode())
            except Exception:
                self._snap = {"class": self._classes(), "list": []}
        return self._snap

    def homeContent(self, filter):
        snap = self._snapshot()
        def refresh():
            try: self._get_json("/api/videos?sort=newest&limit=36")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            j = self._get_json("/api/videos?sort=newest&limit=36", time.time() + 12)
            lst = self._cards(j.get("data"))[:24]
            if lst: return {"list": lst}
            raise IOError("无内容")
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def _page(self, key, base_path, pg, deadline):
        """游标分页: 缓存每页起始游标, 跳页时从已知处往后走; 过滤后太少则多取一截。"""
        curs = self._cursors.setdefault(key, [None])
        while len(curs) < pg:
            cur = curs[-1]
            if cur is False: return [], False
            path = base_path + ("&cursor=" + urllib.parse.quote(cur) if cur else "")
            j = self._get_json(path, deadline)
            curs.append(j.get("nextCursor") if j.get("hasMore") else False)
        cur = curs[pg - 1]
        if cur is False: return [], False
        lst, has_more = [], True
        for _ in range(3):
            path = base_path + ("&cursor=" + urllib.parse.quote(cur) if cur else "")
            j = self._get_json(path, deadline)
            lst += self._cards(j.get("data"))
            has_more = bool(j.get("hasMore"))
            cur = j.get("nextCursor") if has_more else False
            if len(lst) >= 12 or not has_more or time.time() > deadline: break
        if len(curs) == pg: curs.append(cur)
        else: curs[pg] = cur
        return lst, has_more

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        if str(tid).startswith("cat:"):
            slug = str(tid)[4:]
            if BAD.search(slug):
                return {"list": [], "page": pg, "pagecount": pg, "limit": 0, "total": 0}
            base = "/api/videos?sort=newest&limit=36&category=" + urllib.parse.quote(slug)
        elif tid in ("most_viewed", "top_rated", "longest"):
            base = "/api/videos?limit=36&sort=" + tid
        else:
            base = "/api/videos?sort=newest&limit=36"
        try:
            lst, has_more = self._page("cat:" + str(tid), base, pg, time.time() + 12)
            if not lst: raise IOError("无内容")
            return {"list": lst, "page": pg, "pagecount": pg + (1 if has_more else 0),
                    "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _detail(self, slug, deadline=None):
        slug = str(slug).strip().strip("/")
        d = self._get_json("/api/videos/" + urllib.parse.quote(slug), deadline)
        if not isinstance(d, dict) or not d.get("cdnUrl"):
            raise IOError("无播放地址")
        return d

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        deadline = time.time() + 12
        try:
            d = self._detail(vid, deadline)
            name = html.unescape(d.get("title") or str(vid))
            pic = d.get("thumbnailUrl") or ""
            if pic.startswith("/"): pic = self.host + pic
            vod = {"vod_id": d.get("slug") or vid, "vod_name": name, "vod_pic": pic,
                   "vod_remarks": ((d.get("quality") or "") + " " + self._dur(d.get("duration"))).strip(),
                   "vod_play_from": "Veporns",
                   "vod_play_url": "播放$" + (d.get("slug") or str(vid)),
                   "vod_content": d.get("description") or name}
            rel = []
            try:
                tag = next((t for t in (d.get("tags") or [])
                            if t.lower() not in ("1080p", "hd  video", "hd sex video", "4k", "60fps")
                            and not BAD.search(t)), None)
                if tag:
                    j = self._get_json("/api/videos?sort=newest&limit=24&q=" +
                                       urllib.parse.quote(tag), deadline)
                    rel = [c for c in self._cards(j.get("data"))
                           if c["vod_id"] != vod["vod_id"]][:12]
            except Exception:
                rel = []
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""), c["vod_id"])
                    for c in rel)
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                              "vod_play_from": "Veporns", "vod_play_url": "重试$" + str(vid)}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(str(key)):
            return {"list": [], "page": pg, "pagecount": pg}
        base = "/api/videos?sort=newest&limit=36&q=" + urllib.parse.quote(str(key))
        try:
            lst, has_more = self._page("search:" + str(key), base, pg, time.time() + 12)
            return {"list": lst, "page": pg, "pagecount": pg + (1 if has_more and lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}],
                    "page": pg, "pagecount": pg}

    def playerContent(self, flag, id, vipFlags):
        try:
            d = self._detail(id, time.time() + 12)
            return {"parse": 0, "playUrl": "", "url": d["cdnUrl"],
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + "/" + str(id).strip("/"),
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
