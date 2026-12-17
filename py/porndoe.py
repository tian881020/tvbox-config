# -*- coding: utf-8 -*-
"""
PornDoe TVBox Python 源 v1 (在线源写法, 2026-12-18 本机实测)
实测: porndoe.com 服务端渲染; 最新 /videos?page=N(31条/页); 分类 /category/<id>/<slug>?page=N(30条/页,
 共96类, 剔除 teen/animation/cartoon/hentai/voyeur/old-young/step系/college 共13类后83类);
 频道 /channel-profile/<slug>?page=N(30条/页); 搜索 /search?keywords=词&page=N;
 卡片 div.video-item(data-duration/data-hd)+svg.video-item-svg[data-src封面jpg]+a[href=/watch/<id>][aria-label标题];
 详情 /watch/<id> 相关推荐20条; 播放走 /service/index.json?device=desktop&height=1080&width=1920
 &page=video&id=<id>(Referer=详情页, 必须无cookie直连: 带详情页cookie时该接口本机挂起>60s,
 无cookie约1.4s返回), payload.player.sources.mp4/hls 中 type=video 最高720p HD直链
 (1080p为/signup引流链 type=link 不取), 签名链IP绑定现取 parse=0。
 注意: 本机出口IP轮换且部分落在美国州年龄法封锁区(返回7-9KB封锁页), 故多域名轮换重试
 (porndoe/www优先英文, es/de/fr/it/br兜底标题为外文); 搜索页本机被Cloudflare挑战403,
 播放直链本机因IP绑定探活403, 均需手机单IP实测确认, 本机通≠手机通。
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

HOSTS = ["https://porndoe.com", "https://www.porndoe.com", "https://es.porndoe.com",
         "https://de.porndoe.com", "https://fr.porndoe.com", "https://it.porndoe.com",
         "https://br.porndoe.com"]
HOST = HOSTS[0]
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|school girl|student|college|incest|"
                 r"stepmom|stepdad|stepsis|stepbro|stepmother|stepfather|stepsister|stepbrother|"
                 r"daughter|sister|brother|mother|father|\bmom\b|\bdad\b|family|aunt|uncle|"
                 r"babysitter|hidden cam|spy cam|voyeur|rape|forced|sleeping|asleep|"
                 r"passed out|drunk|seventeen|jailbait|young girl|little girl|"
                 r"萝莉|少女|学生|乱伦|偷拍|未成年", re.I)
CATS = [('/category/74/premium-hd', 'Premium HD'), ('/category/32/hd-videos', 'HD Videos'), ('/category/65/hardcore', 'Hardcore'), ('/category/15/brunette-1', 'Brunette'), ('/category/14/blowjob-1', 'Blowjob'), ('/category/10/big-tits', 'Big Tits'), ('/category/9/big-dick', 'Big Dick'), ('/category/17/cumshot-1', 'Cumshot'), ('/category/5/babe', 'Babes'), ('/category/13/blonde', 'Blonde'), ('/category/2/amateur-1', 'Amateur'), ('/category/77/vr', 'VR'), ('/category/61/celebrity-sex-1', 'Celebrity Sex'), ('/category/45/pov-1', 'POV'), ('/category/59/webcam', 'Webcam'), ('/category/150/interactive', 'Interactive'), ('/category/156/4k-porn', '4K Porn'), ('/category/189/360', '360'), ('/category/192/180', '180'), ('/category/70/free-full-scenes', 'Free Full Scenes'), ('/category/3/anal-1', 'Anal'), ('/category/24/creampie-1', 'Creampie'), ('/category/18/double-penetration', 'Double Penetration'), ('/category/64/squirting', 'Squirting'), ('/category/22/fisting', 'Fisting'), ('/category/31/handjob-1', 'Handjob'), ('/category/16/cuckolding', 'Cuckolding'), ('/category/38/massage-1', 'Massage'), ('/category/39/masturbation-1', 'Masturbation'), ('/category/52/strapon-1', 'Strap-on'), ('/category/56/sex-toys-1', 'Sex Toys'), ('/category/108/pissing', 'Pissing'), ('/category/152/ejaculation', 'Ejaculation'), ('/category/204/bukkake', 'Bukkake'), ('/category/207/orgasm', 'Orgasm'), ('/category/210/striptease', 'Striptease'), ('/category/216/smoking', 'Smoking'), ('/category/219/bondage', 'Bondage'), ('/category/231/cum-swapping', 'Cum Swapping'), ('/category/29/group-sex-1', 'Group Sex'), ('/category/26/gang-bang-1', 'Gang Bang'), ('/category/51/solo-1', 'Solo'), ('/category/55/threesome', 'Threesome'), ('/category/183/ffm', 'FFM'), ('/category/186/mmf', 'MMF'), ('/category/198/scissoring', 'Scissoring'), ('/category/201/couple-sex', 'Couple sex'), ('/category/124/international', 'International'), ('/category/19/european-1', 'European'), ('/category/12/black', 'Ebony'), ('/category/4/asian', 'Asian'), ('/category/36/latina', 'Latina'), ('/category/34/interracial-1', 'Interracial'), ('/category/135/arabic', 'Arabic'), ('/category/46/pregnant', 'Pregnant'), ('/category/8/big-ass-1', 'Big Ass'), ('/category/6/bbw', 'BBW'), ('/category/1/alternative', 'Alternative'), ('/category/30/hairy-1', 'Hairy'), ('/category/48/redheads', 'Redheads'), ('/category/147/other', 'Other'), ('/category/180/feet', 'Feet'), ('/category/41/milf', 'MILF'), ('/category/40/mature', 'Mature'), ('/category/7/bdsm', 'BDSM'), ('/category/20/femdom-1', 'Femdom'), ('/category/21/fetish-1', 'Fetish'), ('/category/23/female-friendly', 'Female Friendly'), ('/category/62/uniform', 'Uniform'), ('/category/57/vintage-porn', 'Vintage Porn'), ('/category/104/parody', 'Parody'), ('/category/113/rough-sex', 'Rough Sex'), ('/category/121/reality', 'Reality'), ('/category/127/softcore', 'Softcore'), ('/category/213/compilation', 'Compilation'), ('/category/225/cosplay', 'Cosplay'), ('/category/37/lesbian-1', 'Lesbian'), ('/category/60/outdoor-sex-1', 'Outdoor Sex'), ('/category/47/public-sex', 'Public Sex'), ('/category/93/casting', 'Casting'), ('/category/100/party', 'Party'), ('/category/177/roleplay', 'Roleplay'), ('/category/195/romance', 'Romance')]
CHANS = [('/channel-profile/blacked', 'Blacked'), ('/channel-profile/porndoe', 'PornDoe'), ('/channel-profile/porndoe-premium', 'LETSDOEIT'), ('/channel-profile/deeper', 'Deeper'), ('/channel-profile/kamini-bhabhi', 'Kamini Bhabhi'), ('/channel-profile/brazzers-1', 'Brazzers'), ('/channel-profile/czech-massage', 'Czech Massage'), ('/channel-profile/the-white-boxxx', 'The White Boxxx'), ('/channel-profile/blacked-raw', 'BLACKED RAW'), ('/channel-profile/her-limit', 'Her Limit'), ('/channel-profile/erika-lust', 'Erika Lust'), ('/channel-profile/wow-porn', 'WOW Porn'), ('/channel-profile/johntronx', 'JohnTronX'), ('/channel-profile/horny-hostel', 'Horny Hostel'), ('/channel-profile/porndoe-pedia', 'PornDoe Pedia'), ('/channel-profile/indian-babe-shanaya', 'Indian Babe Shanaya'), ('/channel-profile/backroom-casting-couch', 'Backroom Casting Couch'), ('/channel-profile/she-s-so-wild', "She's So Wild"), ('/channel-profile/tushy', 'Tushy'), ('/channel-profile/hot-wife-xxx', 'Hot Wife XXX'), ('/channel-profile/mamacitaz', 'Mamacitaz'), ('/channel-profile/carne-del-mercado', 'Carne del Mercado'), ('/channel-profile/czech-streets', 'Czech Streets'), ('/channel-profile/illico-porno', 'Illico Porno'), ('/channel-profile/parasited', 'Parasited'), ('/channel-profile/ripherup', 'RipHerUp'), ('/channel-profile/puta-locura', 'Puta Locura'), ('/channel-profile/vip-4k', 'VIP 4K'), ('/channel-profile/hunt-4k', 'HUNT 4K'), ('/channel-profile/bellesa-films', 'Bellesa Films'), ('/channel-profile/latina-mylf', 'Latina Milf'), ('/channel-profile/true-anal', 'True Anal'), ('/channel-profile/tonights-girlfriend', 'Tonights Girlfriend'), ('/channel-profile/bangbros', 'BangBros'), ('/channel-profile/badoink-vr', 'Badoink VR'), ('/channel-profile/reife-swinger', 'Reife Swinger'), ('/channel-profile/casting-francais', 'Casting Francais'), ('/channel-profile/a-girl-knows', 'A Girl Knows'), ('/channel-profile/cherry-pimps', 'Cherry Pimps'), ('/channel-profile/pornstar-spa', 'Pornstar Spa'), ('/channel-profile/ass-parade', 'Ass Parade'), ('/channel-profile/sex-from-russia', 'Sex From Russia'), ('/channel-profile/badoink', 'BaDoink'), ('/channel-profile/daddy-4k', 'DADDY 4K'), ('/channel-profile/amateureuro', 'Amateur Euro'), ('/channel-profile/magma-film', 'Magma Film'), ('/channel-profile/her-big-ass', 'Her Big Ass'), ('/channel-profile/mofos-1', 'Mofos'), ('/channel-profile/chicas-loca', 'Chicas Loca'), ('/channel-profile/adult-time', 'Adult Time'), ('/channel-profile/pirouvr', 'PirouVR'), ('/channel-profile/girlsway', 'Girlsway'), ('/channel-profile/sinful-xxx', 'Sinful XXX'), ('/channel-profile/club-sweethearts', 'Club Sweethearts'), ('/channel-profile/pervcity', 'PervCity'), ('/channel-profile/scoreland', 'Scoreland'), ('/channel-profile/nubiles', 'Nubiles')]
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
    def getName(self): return "PornDoe"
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

    def _fetch(self, url, headers, timeout):
        # 无状态请求不带cookie: 带cookie时 /service/index.json 会挂起
        if requests is not None:
            r = requests.get(url, headers=headers, timeout=timeout)
            if r.status_code != 200: raise IOError("HTTP %s" % r.status_code)
            return r.text
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", "ignore")

    def _get(self, path, deadline=None):
        hit = self._cache.get(path)
        if hit and time.time() - hit[0] < 300: return hit[1]
        last = None
        for i in range(7):
            remain = (deadline - time.time()) if deadline else 12
            if remain <= 0.5: break
            host = HOSTS[i % len(HOSTS)] if self.host == HOST else self.host
            headers = dict(self.headers); headers["Referer"] = host + "/"
            try:
                text = self._fetch(host + path, headers, min(5, remain))
                if "/watch/" not in text:
                    if "law requiring porn" in text[:800]:
                        raise IOError("地区封锁页")
                    if "Just a moment" in text[:800]:
                        raise IOError("Cloudflare验证")
                    raise IOError("页面无内容")
                self._cache[path] = (time.time(), text)  # 只缓存成功, 失败不缓存
                return text
            except Exception as e:
                last = e
                if self.host != HOST: break
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        for b in re.split(r'<div class="video-item"', page)[1:]:
            m = re.search(r'href="(/watch/[^"]+)"[^>]*aria-label="([^"]*)"', b)
            if not m or m.group(1) in seen: continue
            name = html.unescape(m.group(2)).strip()
            if not name or BAD.search(name): continue
            seen.add(m.group(1))
            pic = re.search(r'class="video-item-svg"[^>]*data-src="([^"]+)"', b)
            dur = re.search(r'data-duration="([^"]*)"', b)
            hd = 'data-hd="true"' in b[:300]
            out.append({"vod_id": m.group(1), "vod_name": name,
                        "vod_pic": pic.group(1) if pic else "",
                        "vod_remarks": (("HD " if hd else "") +
                                        (dur.group(1) if dur else "")).strip()})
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
            try: self._get("/videos?page=1", time.time() + 12)
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/videos?page=1", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        if tid == "home": path = "/videos?page=%d" % pg
        elif str(tid).startswith("cat:"):
            path = "%s?page=%d" % (str(tid)[4:], pg)
        elif str(tid).startswith("chan:"):
            path = "%s?page=%d" % (str(tid)[5:], pg)
        else: path = "/videos?page=%d" % pg
        try:
            lst = self._cards(self._get(path, time.time() + 12))
            if not lst: raise IOError("无内容")
            return {"list": lst, "page": pg, "pagecount": pg + 1, "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            page = self._get(str(vid), time.time() + 12)
            name = ""
            m = re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
            if m:
                try:
                    graph = json.loads(m.group(1)).get("@graph", [])
                    for node in graph:
                        if node.get("@type") == "VideoObject":
                            name = html.unescape(node.get("name") or "").strip()
                            pic = node.get("thumbnailUrl") or ""
                            break
                except Exception:
                    pass
            if not name:
                t = re.search(r'<meta property="og:title" content="([^"]*)"', page)
                name = html.unescape(t.group(1)).strip() if t else str(vid)
                name = re.sub(r"\s*(en|on|auf|su)\s+PornDoe\.com\s*$", "", name, flags=re.I)
                pic = ""
            if not pic:
                pm = re.search(r'player-poster-svg\{background-image:url\("([^"]+)"\)', page)
                pic = pm.group(1).replace(".webp", ".jpg") if pm else ""
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            vod = {"vod_id": vid, "vod_name": name, "vod_pic": pic,
                   "vod_remarks": "HD", "vod_play_from": "PornDoe",
                   "vod_play_url": "播放$" + str(vid), "vod_content": name}
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""), c["vod_id"])
                    for c in rel)
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                              "vod_play_from": "PornDoe", "vod_play_url": "重试$" + str(vid)}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(key or ""):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            path = "/search?keywords=%s&page=%d" % (urllib.parse.quote(key), pg)
            lst = self._cards(self._get(path, time.time() + 12))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}]}

    def playerContent(self, flag, id, vipFlags):
        vid = str(id).rstrip("/").rsplit("/", 1)[-1]
        deadline = time.time() + 12
        last = None
        for i in range(7):
            remain = deadline - time.time()
            if remain <= 0.5: break
            host = HOSTS[i % len(HOSTS)] if self.host == HOST else self.host
            url = (host + "/service/index.json?device=desktop&height=1080&width=1920"
                   "&page=video&id=" + urllib.parse.quote(vid))
            headers = {"User-Agent": UA, "Referer": host + "/watch/" + vid,
                       "X-Requested-With": "XMLHttpRequest",
                       "Accept-Language": "en-US,en;q=0.9"}
            try:
                data = json.loads(self._fetch(url, headers, min(5, remain)))
                sources = data["payload"]["player"]["sources"]
                best = None
                for kind in ("mp4", "hls"):
                    cands = [s for s in sources.get(kind, [])
                             if s.get("type") == "video" and s.get("link")]
                    if cands:
                        best = max(cands, key=lambda s: int(s.get("height") or 0))
                        break
                if not best: raise IOError("无播放地址")
                return {"parse": 0, "playUrl": "", "url": best["link"],
                        "header": {"User-Agent": UA, "Referer": host + "/watch/" + vid}}
            except Exception as e:
                last = e
                if self.host != HOST: break
        return {"parse": 1, "playUrl": "", "url": HOST + "/watch/" + vid,
                "header": {"User-Agent": UA}, "msg": "解析失败: %s" % last}
