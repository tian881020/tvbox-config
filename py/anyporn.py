# -*- coding: utf-8 -*-
"""
AnyPorn TVBox Python 源 (在线源写法, 2026-12-17 recon+实测)
原定 YouPorn: 首页/分类可开, 但详情播放区 geo 封锁("This content is not available
 in your area", 无播放链), 按任务换候选站 AnyPorn (anyporn.com, KVS 引擎 SSR)。
实测: 最新 /newest[/N], 热门 /popular[/N], 分类 /categories/<slug>[/N] (站内212栏,
 精选48栏), 搜索 /search/<词连字符>/?page=N (空格须转连字符, %20 会403);
 卡片 a[href='/<id>/']>img(data-original 真jpg封面, alt标题) + durationid 脚本时长;
 详情 /<id>/ 内 const sources={360:'get_file/..._360p.mp4/?v-acctoken=签名',
 720:'get_file/...mp4/?v-acctoken=签名'} 两档, 签名时效播放时现取, 优先720p。
 偶发403(限流), 重试一次; 站速1.7-5s, Session复用。
 未成年/偷拍/乱伦分类不设栏(teens/voyeur/spy-cams/upskirt/exgfs/babysitter/
 old-and-young/coeds/college/cheerleaders/anime等)+标题过滤; 首页快照秒开+后台刷新;
 手机规格: 移动UA/单请求5s/总时限12s/失败显示原因/失败不缓存。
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

HOST = "https://anyporn.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|school|student|incest|step|"
                 r"daughter|sister|brother|babysitter|hidden|spy|voyeur|upskirt|leaked|"
                 r"rape|forced|sleeping|passed out|drunk|\b1[0-9]\s*(yo|years?\s*old)\b|"
                 r"萝莉|少女|学生|乱伦|偷拍|未成年", re.I)
CATS = [('amateur', 'Amateur'), ('anal', 'Anal'), ('asian', 'Asian'),
        ('japanese', 'Japanese'), ('korean', 'Korean'), ('milf', 'MILF'),
        ('mature', 'Mature'), ('lesbian', 'Lesbian'), ('big-tits', 'Big Tits'),
        ('blondes', 'Blondes'), ('brunettes', 'Brunettes'), ('ebony', 'Ebony'),
        ('latina', 'Latina'), ('indian', 'Indian'), ('arabian', 'Arabian'),
        ('bbw', 'BBW'), ('hardcore', 'Hardcore'), ('creampie', 'Creampie'),
        ('cumshot', 'Cumshot'), ('cum-in-mouth', 'Cum In Mouth'),
        ('deepthroat', 'Deepthroat'), ('doggystyle', 'Doggystyle'),
        ('gangbang', 'Gangbang'), ('threesome', 'Threesome'), ('orgy', 'Orgy'),
        ('pov', 'POV'), ('homemade', 'Homemade'), ('public', 'Public'),
        ('pornstars', 'Pornstars'), ('hd', 'HD'), ('squirting', 'Squirting'),
        ('masturbation', 'Masturbation'), ('solo-models', 'Solo Models'),
        ('fetish', 'Fetish'), ('bdsm', 'BDSM'), ('interracial', 'Interracial'),
        ('housewife', 'Housewife'), ('cougars', 'Cougars'), ('granny', 'Granny'),
        ('hairy', 'Hairy'), ('tattoo', 'Tattoo'), ('uniform', 'Uniform'),
        ('nurses', 'Nurses'), ('webcam', 'Webcam'), ('shemale', 'Shemale'),
        ('gay', 'Gay')]
SNAP_B64 = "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"


class Spider(BaseSpider):
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._snap = None
        self._sess = None
        if requests is not None:
            try:
                self._sess = requests.Session()
                self._sess.headers.update(self.headers)
            except Exception:
                self._sess = None
    def getName(self): return "[瑟]AnyPorn"
    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
            if self._sess is not None:
                self._sess.headers.update(self.headers)
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))
    def manualVideoCheck(self): return False
    def getDependence(self): return []
    def localProxy(self, param): return None
    def action(self, action): return None
    def destroy(self): pass

    def _get(self, path, deadline=None, force=False):
        url = path if path.startswith("http") else self.host + path
        hit = self._cache.get(url)
        if hit and not force and time.time() - hit[0] < 300: return hit[1]
        last = None
        for _ in range(2):
            if deadline and time.time() > deadline - 1: break
            try:
                # 实测 urllib 成功率高于 requests(后者易403/超时), 故 urllib 优先
                req = urllib.request.Request(url, headers=self.headers)
                with urllib.request.urlopen(req, timeout=5) as resp:
                    if resp.status != 200: raise IOError("HTTP %s" % resp.status)
                    text = resp.read().decode("utf-8", "ignore")
                if "href='/" not in text and 'href="/' not in text:
                    raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
                time.sleep(1.5)
        raise last or IOError("超时")

    def _cards(self, page):
        durs = dict(re.findall(
            r'durationid_(\d+)"><script>[^<]*innerHTML = "([^"]+)"', page))
        out, seen = [], set()
        for m in re.finditer(
                r"<a href='/(\d+)/'[^>]*><img[^>]*data-original=\"([^\"]+)\""
                r"alt=\"([^\"]*)\"", page):
            vid, pic, name = m.group(1), m.group(2), html.unescape(m.group(3)).strip()
            if vid in seen or not name or BAD.search(name): continue
            seen.add(vid)
            if pic.startswith("//"): pic = "https:" + pic
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": html.unescape(pic),
                        "vod_remarks": durs.get(vid, "")})
        return out

    def _classes(self):
        return ([{"type_id": "newest", "type_name": "最新"},
                 {"type_id": "popular", "type_name": "热门"}] +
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
            try: self._get("/newest/")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/newest/", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        tid = str(tid)
        if tid in ("newest", "popular"):
            path = "/%s/" % tid if pg <= 1 else "/%s/%d/" % (tid, pg)
        elif tid.startswith("cat:"):
            slug = urllib.parse.quote(tid[4:])
            path = ("/categories/%s/" % slug if pg <= 1
                    else "/categories/%s/%d/" % (slug, pg))
        else:
            path = "/newest/" if pg <= 1 else "/newest/%d/" % pg
        try:
            lst = self._cards(self._get(path, time.time() + 12))
            if not lst: raise IOError("无内容(过滤后为空)")
            return {"list": lst, "page": pg, "pagecount": pg + 1,
                    "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _sources(self, page):
        out = []
        m = re.search(r"const sources\s*=\s*\{(.*?)\};", page, re.S)
        if m:
            for q, u in re.findall(r"(\d+)\s*:\s*'([^']+\.mp4[^']*)'", m.group(1)):
                if "_preview" not in u:
                    out.append((int(q), html.unescape(u)))
        if not out:
            m = re.search(r'"contentUrl":\s*"([^"]+\.mp4[^"]*)"', page)
            if m and "_preview" not in m.group(1):
                out.append((360, html.unescape(m.group(1).replace("\\/", "/"))))
        return sorted(out, reverse=True)

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids)
        try:
            page = self._get("/%s/" % vid, time.time() + 12)
            pic = re.search(r'<meta property="og:image" content="([^"]*)"', page)
            tit = re.search(r'<meta property="og:title" content="([^"]*)"', page)
            name = html.unescape(tit.group(1)).strip() if tit else vid
            name = re.sub(r"\s*\|\s*Any Porn\s*$", "", name)
            if BAD.search(name): raise IOError("该内容已过滤")
            srcs = self._sources(page)
            quals = "/".join("%dp" % q for q, _ in srcs if q)
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": html.unescape(pic.group(1)) if pic else "",
                   "vod_remarks": quals,
                   "vod_play_from": "AnyPorn",
                   "vod_play_url": "播放$" + vid,
                   "vod_content": name}
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""),
                               c["vod_id"]) for c in rel)
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_play_from": "AnyPorn",
                              "vod_play_url": "重试$" + vid}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(key or ""):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            q = re.sub(r"[^A-Za-z0-9]+", "-", (key or "").strip()).strip("-").lower()
            if not q: raise IOError("搜索词为空")
            path = "/search/%s/" % q if pg <= 1 else "/search/%s/?page=%d" % (q, pg)
            lst = self._cards(self._get(path, time.time() + 12))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e,
                              "vod_pic": ""}]}

    def playerContent(self, flag, id, vipFlags):
        vid = str(id)
        try:
            page = self._get("/%s/" % vid, time.time() + 12, force=True)  # 签名现取不吃缓存
            srcs = self._sources(page)
            if not srcs: raise IOError("无播放地址")
            url = next((u for q, u in srcs if q == 720), srcs[0][1])
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + "/" + vid + "/",
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
