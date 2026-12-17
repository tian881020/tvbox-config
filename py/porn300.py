# -*- coding: utf-8 -*-
"""
Porn300 TVBox Python 源 v1 (在线源写法, 2026-12-17 实测)
换站说明: HQporner 全站 Cloudflare 403(Your request was blocked, 本机/移动站均然),
 PornGO get_file 直链本机 410/超时探活不过, 故换 Porn300。
实测: www.porn300.com 服务端渲染; 首页 /?page=N(30条/页); 分类 /category/<slug>/?page=N;
 频道 /channel/<slug>/?page=N; 搜索 /search/?q=词&page=N; 卡片 a[href=/video/<slug>/]+img封面+span.duration-video;
 详情 /video/<slug>/ 内 <source src="cdn*.porn300.com/...mp4?secure=签名"> 直链(206探活通, 签名时效现取)。
 未成年/偷拍/乱伦/强奸等分类不设+标题过滤; 首页快照秒开+后台刷新; 手机规格5s/12s, 失败显示原因不缓存。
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

HOST = "https://www.porn300.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|school girl|student|college|incest|"
                 r"stepmom|stepdad|stepsis|stepbro|stepmother|stepfather|stepsister|stepbrother|"
                 r"daughter|sister|brother|mother|father|\bmom\b|\bdad\b|family|aunt|uncle|"
                 r"babysitter|hidden cam|spy cam|voyeur|rape|forced|sleeping|asleep|"
                 r"passed out|drunk|seventeen|jailbait|young girl|little girl|"
                 r"萝莉|少女|学生|乱伦|偷拍|未成年", re.I)
CATS = [('anal', 'Anal'), ('amateur', 'Amateur'), ('asian', 'Asian'), ('mature', 'Mature'), ('milf', 'MILF'), ('big-cock', 'Big Cock'), ('big-ass', 'Big Ass'), ('lesbian', 'Lesbian'), ('interracial', 'Interracial'), ('cheating', 'Cheating'), ('reality', 'Reality'), ('pov', 'POV'), ('threesome', 'Threesome'), ('female-friendly', 'Female Friendly'), ('hard-sex', 'Hard Sex'), ('celebrity', 'Celebrity'), ('orgasm', 'Orgasm'), ('granny', 'Granny'), ('gay', 'Gay'), ('bbw', 'BBW'), ('homemade', 'Homemade'), ('cumlouder', 'CumLouder'), ('egyptian-porn', 'Egyptian'), ('peruvian-porn', 'Peruvian'), ('norwegian-porn', 'Norwegian'), ('german-porn', 'German')]
CHANS = [('bangbros', 'BangBros'), ('brazzers', 'Brazzers'), ('evil-angel', 'Evil Angel'), ('cumlouder', 'CumLouder频道'), ('elegant-angel', 'Elegant Angel'), ('teamskeet', 'TeamSkeet'), ('yanks', 'Yanks'), ('21sextury', '21Sextury'), ('affect3d', 'Affect3D'), ('hustler', 'Hustler'), ('dagfs', 'DaGFs'), ('porndoe-premium', 'Porndoe Premium'), ('reality-kings', 'Reality Kings'), ('badoinkvr', 'BaDoinkVR'), ('wicked', 'Wicked'), ('nuru-massage', 'Nuru Massage'), ('mofos', 'MOFOS'), ('rocco-siffredi', 'Rocco Siffredi'), ('ddfnetwork', 'DDFNetwork'), ('burning-angel', 'Burning Angel'), ('nubilefilms', 'NubileFilms'), ('devil-s-film', "Devil's Film"), ('danejones', 'DaneJones'), ('primecups', 'PrimeCups'), ('babes', 'Babes')]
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
    def getName(self): return "Porn300"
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

    def _get(self, path, deadline=None):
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
                    text = r.text
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        text = resp.read().decode("utf-8", "ignore")
                if "/video/" not in text:
                    raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)  # 只缓存成功, 失败不缓存
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        for m in re.finditer(r'<a href="(/video/[^"]+/)"[^>]*>(.*?)</a>', page, re.S):
            vid, b = m.group(1), m.group(2)
            if vid in seen: continue
            img = re.search(r'<img[^>]+src="([^"]+)"[^>]*alt="([^"]*)"', b)
            if not img: continue
            seen.add(vid)
            name = html.unescape(img.group(2)).strip()
            if not name or BAD.search(name): continue
            dur = re.search(r'class="duration-video">\s*([^<]+)<', b)
            out.append({"vod_id": vid, "vod_name": name, "vod_pic": img.group(1),
                        "vod_remarks": dur.group(1).strip() if dur else ""})
        return out

    def _classes(self):
        return ([{"type_id": "home", "type_name": "最新"}] +
                [{"type_id": "cat:" + k, "type_name": v} for k, v in CATS] +
                [{"type_id": "chan:" + k, "type_name": v} for k, v in CHANS])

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
            try: self._get("/?page=1")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/?page=1", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        if tid == "home": path = "/?page=%d" % pg
        elif str(tid).startswith("cat:"):
            path = "/category/%s/?page=%d" % (urllib.parse.quote(str(tid)[4:]), pg)
        elif str(tid).startswith("chan:"):
            path = "/channel/%s/?page=%d" % (urllib.parse.quote(str(tid)[5:]), pg)
        else: path = "/?page=%d" % pg
        try:
            lst = self._cards(self._get(path, time.time() + 12))
            if not lst: raise IOError("无内容")
            return {"list": lst, "page": pg, "pagecount": pg + 1, "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _detail_page(self, vid):
        return self._get(vid, time.time() + 12)

    def _play_url(self, page):
        for src in re.findall(r'<source[^>]+src="([^"]+)"', page):
            u = html.unescape(src)
            if ".mp4" in u or ".m3u8" in u:
                return u
        m = re.search(r'https?://[^\s"\'\\]+\.(?:mp4|m3u8)[^\s"\'\\]*', page)
        return html.unescape(m.group(0)) if m else ""

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            page = self._detail_page(vid)
            title = re.search(r'<meta property="og:title" content="([^"]*)"', page)
            name = html.unescape(title.group(1)).strip() if title else vid
            name = re.sub(r"\s*-\s*Porn300\.com\s*$", "", name, flags=re.I)
            pic = re.search(r'<meta property="og:image" content="([^"]*)"', page)
            play = self._play_url(page)
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": pic.group(1) if pic else "",
                   "vod_remarks": "HD" if play else "",
                   "vod_play_from": "Porn300",
                   "vod_play_url": "播放$" + vid,
                   "vod_content": name}
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""), c["vod_id"])
                    for c in rel)
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                              "vod_play_from": "Porn300", "vod_play_url": "重试$" + str(vid)}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(key or ""):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            path = "/search/?q=%s&page=%d" % (urllib.parse.quote(key), pg)
            lst = self._cards(self._get(path, time.time() + 12))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}]}

    def playerContent(self, flag, id, vipFlags):
        try:
            page = self._detail_page(id)
            url = self._play_url(page)
            if not url: raise IOError("无播放地址")
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + str(id)}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + str(id),
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
