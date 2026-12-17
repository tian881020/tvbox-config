# -*- coding: utf-8 -*-
"""
PornGO TVBox Python 源 v1 (在线源写法, 2026-12-17 实测)
换站说明: 候选 SunPorno 已在在线配置 (SunPorno-G/sunporno.py) 避重换本站;
 DaftSex 跳 RedTube、KeezMovies 跳 YouPorn、PornDoe 年龄墙、Fapster 详情跳外站, 均弃。
实测: www.porngo.com KVS 服务端渲染; 列表 /latest-updates/{pg}/ /most-popular/{pg}/
 /top-rated/{pg}/ /categories/{slug}/{pg}/ (60条/页), 搜索 /search/{词}/{pg}/ (10条/页);
 卡片 div.thumb.item, 封面 img src (img*.porngo.com .../medium@2x/1.jpg), 角标 480p/720p;
 详情 /videos/{id}/x/ (slug 可省) 内 <source src=".../get_file/...mp4/?cparam=签名"> 直链现取,
 相关推荐为详情页内卡片; get_file 绑 PHPSESSID cookie (不带 410),
 player 现取详情并在 header 带 Cookie。HD 专栏 /categories/hd/ 与 /categories/60-fps/。
分类页 2.3MB 太大不运行时抓, 过滤后嵌为 CATS。未成年/偷拍/乱伦/强奸类分类与标题过滤;
首页快照秒开+后台刷新; 手机规格: 移动UA/单请求5s/总时限12s/失败显示原因不缓存失败。
卡点: 站点偶发慢 (详情曾超12s), get_file 签名链可能绑 IP/时效, 待手机实测。
"""
import re, sys, json, time, zlib, base64, html, threading, gzip
import urllib.parse, urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        for _p in (".", "..", "/sdcard/Download", "/storage/emulated/0/Download"):
            if _p not in sys.path:
                sys.path.append(_p)
        from base.spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            pass

HOST = "https://www.porngo.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(
    r"\b(teens?|loli\w*|underage|preteen|school\w*|students?|college|young\w*|incest|"
    r"stepmom|stepdad|stepsis\w*|stepbro\w*|stepmother|stepfather|stepdaughter|stepson|"
    r"step[ -](mom|dad|sis\w*|bro\w*|mother|father|daughter|son)|daughter|sister|brother|"
    r"mother|father|family|babysitter|voyeur\w*|hidden[ -]?cam|spy[ -]?cam|upskirt|"
    r"rape|raped|forced|non[ -]?consensual|sleeping|passed out)\b|"
    r"萝莉|少女|学生|乱伦|偷拍|未成年|强奸|继母|继父", re.I)
SORTS = [("sort:latest-updates", "最新"), ("sort:most-popular", "热门"),
         ("sort:top-rated", "高分"), ("cat:hd", "HD专栏"), ("cat:60-fps", "60FPS")]
CATS = [('amateur', 'Amateur'), ('anal', 'Anal'), ('asian', 'Asian'), ('babe', 'Babe'), ('bbw', 'BBW'), ('big-ass', 'Big Ass'), ('big-cock', 'Big Cock'), ('big-tits2', 'Big Tits'), ('blonde', 'Blonde'), ('blowjob', 'Blowjob'), ('bondage', 'Bondage'), ('brazilian', 'Brazilian'), ('british', 'British'), ('brunette', 'Brunette'), ('bukkake', 'Bukkake'), ('casting', 'Casting'), ('creampie', 'Creampie'), ('cuckold', 'Cuckold'), ('cumshot', 'Cumshot'), ('czech', 'Czech'), ('deep-throat', 'deep throat'), ('double-penetration2', 'Double Penetration'), ('ebony', 'Ebony'), ('european', 'European'), ('feet', 'Feet'), ('female-orgasm', 'Female orgasm'), ('fetish', 'Fetish'), ('fingering', 'Fingering'), ('french', 'French'), ('gangbang', 'Gangbang'), ('german', 'german'), ('group-sex', 'group sex'), ('hairy', 'hairy'), ('hardcore', 'Hardcore'), ('homemade', 'homemade'), ('indian', 'indian'), ('interracial', 'Interracial'), ('italian', 'Italian'), ('japanese', 'Japanese'), ('korean', 'korean'), ('latina', 'Latina'), ('lesbian', 'Lesbian'), ('lingerie', 'lingerie'), ('massage', 'Massage'), ('masturbation', 'Masturbation'), ('mature', 'Mature'), ('milf', 'MILF'), ('missionary', 'missionary'), ('natural-tits', 'natural tits'), ('office', 'office'), ('outdoor', 'outdoor'), ('pantyhose', 'pantyhose'), ('petite', 'petite'), ('polish', 'polish'), ('pornstar', 'Pornstar'), ('pov', 'POV'), ('pregnant', 'pregnant'), ('public', 'public'), ('redhead', 'redhead'), ('rimming', 'rimming'), ('russian', 'Russian'), ('small-tits', 'Small Tits'), ('solo', 'Solo'), ('spanish', 'spanish'), ('squirting', 'squirting'), ('stockings', 'stockings'), ('strapon', 'strapon'), ('striptease', 'Striptease'), ('swallow', 'swallow'), ('tattoo', 'Tattoo'), ('threesome', 'Threesome'), ('toys', 'Toys'), ('uniform', 'uniform'), ('vintage', 'vintage'), ('webcam', 'webcam'), ('wife', 'wife'), ('hd-videos', 'hd videos'), ('in-english', 'In English'), ('bbc', 'bbc'), ('hard', 'Hard')]
SNAP_B64 = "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"


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._meta = {}
        self._cookie = ""
        self._session = requests.Session() if requests is not None else None
        self._snap = None

    def getName(self):
        return "PornGO"

    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def localProxy(self, param):
        return [404, "text/plain", b"", {}]

    def action(self, action):
        return None

    def destroy(self):
        pass

    def _get(self, path, deadline=None, fresh=False):
        url = path if path.startswith("http") else self.host + path
        hit = self._cache.get(url)
        if not fresh and hit and time.time() - hit[0] < 180:
            return hit[1]
        last = None
        for _ in range(2):
            if deadline and time.time() > deadline:
                break
            try:
                if requests is not None:
                    r = self._session.get(url, headers=self.headers, timeout=5)
                    ck = "; ".join("%s=%s" % (c.name, c.value)
                                   for c in self._session.cookies)
                    if ck:
                        self._cookie = ck
                    if r.status_code != 200:
                        raise IOError("HTTP %s" % r.status_code)
                    text = r.text
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        sc = resp.headers.get_all("Set-Cookie") or []
                        if sc:
                            self._cookie = "; ".join(x.split(";")[0] for x in sc)
                        raw = resp.read()
                        if resp.headers.get("Content-Encoding") == "gzip":
                            raw = gzip.decompress(raw)
                        text = raw.decode("utf-8", "ignore")
                if "thumb" not in text and "/videos/" not in path:
                    raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        for m in re.finditer(r'<div class="thumb item[^"]*">(.*?)</a>', page, re.S):
            b = m.group(1)
            a = re.search(r'href="https?://[^"/]+/videos/(\d+)/[^"]*"', b)
            if not a or a.group(1) in seen:
                continue
            seen.add(a.group(1))
            img = re.search(r'<img[^>]+src="([^"]+)"[^>]*alt="([^"]*)"', b)
            name = html.unescape(img.group(2)).strip() if img else a.group(1)
            if BAD.search(name):
                continue
            dur = re.search(r'thumb__duration">([^<]+)<', b)
            badge = re.search(r'thumb__bage">([^<]+)<', b)
            remarks = " ".join(x for x in [(badge.group(1).strip() if badge else ""),
                                           (dur.group(1).strip() if dur else "")] if x)
            item = {"vod_id": a.group(1), "vod_name": name,
                    "vod_pic": img.group(1) if img else "",
                    "vod_remarks": remarks}
            out.append(item)
            self._meta[a.group(1)] = item
        return out

    def _classes(self):
        return ([{"type_id": k, "type_name": v} for k, v in SORTS] +
                [{"type_id": "cat:" + k, "type_name": v} for k, v in CATS])

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(
                    base64.b64decode(SNAP_B64)).decode())
            except Exception:
                self._snap = {"class": self._classes(), "list": []}
        return self._snap

    def homeContent(self, filter=None):
        snap = self._snapshot()

        def refresh():
            try:
                self._get("/latest-updates/")
            except Exception:
                pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            lst = self._cards(self._get("/latest-updates/", time.time() + 12))[:24]
            if lst:
                return {"list": lst}
            raise IOError("无内容")
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1))
        tid = str(tid or "")
        if tid.startswith("cat:"):
            path = "/categories/%s/%d/" % (urllib.parse.quote(tid[4:]), pg)
        elif tid.startswith("sort:"):
            path = "/%s/%d/" % (urllib.parse.quote(tid[5:]), pg)
        else:
            path = "/latest-updates/%d/" % pg
        try:
            lst = self._cards(self._get(path, time.time() + 12))
            if not lst:
                raise IOError("无内容")
            return {"list": lst, "page": pg, "pagecount": pg + 1,
                    "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _detail_page(self, vid, deadline=None, fresh=False):
        return self._get("/videos/%s/x/" % vid, deadline or time.time() + 12, fresh=fresh)

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) and ids else ids or "")
        meta = self._meta.get(vid, {})
        try:
            if not vid.isdigit():
                raise IOError("无效ID")
            page = self._detail_page(vid)
            title = re.search(r'<meta property="og:title" content="([^"]*)"', page)
            name = html.unescape(title.group(1)).strip() if title else meta.get("vod_name", vid)
            if BAD.search(name):
                raise IOError("内容已过滤")
            pic = re.search(r"poster='([^']+)'", page) or \
                re.search(r'<meta property="og:image" content="([^"]*)"', page)
            cats = [html.unescape(re.sub(r"<[^>]+>", "", t)).strip()
                    for _, t in re.findall(
                        r'href="https?://[^"/]+/categories/([^"/]+)/"[^>]*>(.*?)</a>',
                        page, re.S)]
            cats = [c for c in dict.fromkeys(cats) if c and not BAD.search(c)][:12]
            models = [html.unescape(re.sub(r"<[^>]+>", "", t)).strip()
                      for _, t in re.findall(
                          r'href="https?://[^"/]+/models/([^"/]+)/"[^>]*>(.*?)</a>',
                          page, re.S)]
            models = [m for m in dict.fromkeys(models) if m][:6]
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": pic.group(1) if pic else meta.get("vod_pic", ""),
                   "vod_remarks": meta.get("vod_remarks", ""),
                   "vod_actor": ", ".join(models),
                   "vod_content": ", ".join(cats) or name,
                   "vod_play_from": "PornGO", "vod_play_url": "播放$" + vid}
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""),
                               c["vod_id"]) for c in rel)
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid or "err",
                              "vod_name": "加载失败: %s" % e,
                              "vod_pic": meta.get("vod_pic", ""),
                              "vod_play_from": "PornGO",
                              "vod_play_url": "重试$" + (vid or "err")}]}

    def searchContent(self, key, quick=False, pg="1"):
        pg = max(1, int(pg or 1))
        key = str(key or "").strip()
        if not key or BAD.search(key):
            return {"list": [], "page": pg, "pagecount": pg, "limit": 0, "total": 0}
        try:
            path = "/search/%s/%d/" % (urllib.parse.quote(key.replace(" ", "-")), pg)
            lst = self._cards(self._get(path, time.time() + 12))
            return {"list": lst, "page": pg,
                    "pagecount": pg + (1 if len(lst) >= 10 else 0),
                    "limit": len(lst), "total": 9999 if lst else 0}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def playerContent(self, flag, id, vipFlags=None):
        vid = str(id[0] if isinstance(id, (list, tuple)) and id else id or "")
        try:
            if not vid.isdigit():
                raise IOError("无效ID")
            page = self._detail_page(vid, fresh=True)  # 签名链短时效, 现取
            src = re.search(r"<source[^>]+src=['\"]([^'\"]*get_file[^'\"]*)['\"]", page) or \
                re.search(r"(https?://[^'\"\s]*get_file[^'\"\s]*)", page)
            if not src:
                raise IOError("无播放地址")
            url = html.unescape(src.group(1))
            if url.startswith("/"):
                url = self.host + url
            header = {"User-Agent": UA, "Referer": self.host + "/"}
            if self._cookie:  # get_file 绑 PHPSESSID, 不带 cookie 返回 410
                header["Cookie"] = self._cookie
            return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                    "header": header}
        except Exception as e:
            return {"parse": 1, "jx": 0, "playUrl": "",
                    "url": self.host + "/videos/" + vid + "/x/",
                    "header": {"User-Agent": UA}, "msg": "加载失败: %s" % e}
