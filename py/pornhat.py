# -*- coding: utf-8 -*-
"""
PornHat TVBox Python 源 v1 (在线源写法, 2026-12-18 实测)
实测: www.pornhat.com 服务端渲染(KVS); 首页 / 与 /<pg>/ (59卡/页, ?page= 无效);
 排序 /popular/ /trending/ /top-rated/; 标签 /tags/<slug>/<pg>/; 频道站 /sites/<slug>/<pg>/;
 模特 /models/<slug>/<pg>/; 搜索 /search/<词+连>/<pg>/ (%20 会403, 用 quote_plus);
 卡片 a[href=/video/<slug>/ title]+img[data-original 封面]+fa-clock-o 时长;
 详情 <source label="360p/480p/720p/1080p" src="get_file/...mp4/">; get_file 实测302到CDN主HLS清单
 (各清晰度同一清单), player 现取清单选最高 RESOLUTION 变体 .m3u8 直链 parse=0。
 未成年/偷拍/乱伦/强奸等分类不设+标题/slug过滤+搜索违规词返回空;
 首页快照秒开+后台刷新; 手机规格5s/12s, 失败显示原因不缓存。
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
    try:
        from spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            pass

HOST = "https://www.pornhat.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|school girl|school|student|college|"
                 r"freshman|barely|jailbait|young girl|little girl|incest|stepmom|stepdad|"
                 r"stepsis|stepbro|stepmother|stepfather|stepsister|stepbrother|step-?|"
                 r"daughter|sister|brother|mother|father|\bmom\b|\bdad\b|family|aunt|uncle|"
                 r"babysitter|hidden|spy cam|voyeur|peeping|upskirt|rape|forced|"
                 r"non-?consensual|sleeping|asleep|passed out|drunk|seventeen|taboo|"
                 r"萝莉|少女|学生|乱伦|偷拍|未成年|强奸", re.I)
SORTS = [('home', '最新'), ('popular', '热门'), ('trending', '趋势'), ('top-rated', '高分')]
CATS = [('hd', 'HD'), ('1080p', '1080P'), ('60fps', '60FPS'), ('milf', 'MILF'), ('mature', 'Mature'), ('amateur', 'Amateur'), ('homemade', 'Homemade'), ('reality', 'Reality'), ('casting', 'Casting'), ('pov', 'POV'), ('anal', 'Anal'), ('lesbian', 'Lesbian'), ('threesome', 'Threesome'), ('interracial', 'Interracial'), ('bbw', 'BBW'), ('curvy', 'Curvy'), ('asian', 'Asian'), ('japanese', 'Japanese'), ('uncensored-jav', 'Uncensored JAV'), ('ebony', 'Ebony'), ('latino', 'Latina'), ('blonde', 'Blonde'), ('brunette', 'Brunette'), ('redhead', 'Redhead'), ('big-tits', 'Big Tits'), ('big-ass', 'Big Ass'), ('big-cock', 'Big Cock'), ('hardcore', 'Hardcore'), ('rough', 'Rough'), ('creampie', 'Creampie'), ('cumshot', 'Cumshot'), ('facial', 'Facial'), ('deep-throat', 'Deep Throat'), ('blowjob', 'Blowjob'), ('handjob', 'Handjob'), ('masturbation', 'Masturbation'), ('solo-female', 'Solo Female'), ('toys', 'Toys'), ('lingerie', 'Lingerie'), ('stockings', 'Stockings'), ('high-heels', 'High Heels'), ('massage', 'Massage'), ('public', 'Public'), ('outdoor', 'Outdoor'), ('compilation', 'Compilation'), ('orgy', 'Orgy'), ('gangbang', 'Gangbang'), ('double-penetration', 'Double Penetration'), ('role-play', 'Role Play'), ('romantic', 'Romantic'), ('fetish', 'Fetish'), ('kink', 'Kink'), ('cuckold', 'Cuckold'), ('feet', 'Feet'), ('tattooed-women', 'Tattooed'), ('pornstar', 'Pornstar'), ('czech', 'Czech'), ('russian', 'Russian'), ('german', 'German'), ('british', 'British'), ('europe', 'Europe'), ('babe', 'Babe'), ('busty', 'Busty'), ('chubby', 'Chubby'), ('petite', 'Petite'), ('skinny', 'Skinny'), ('natural-tits', 'Natural Tits'), ('small-tits', 'Small Tits'), ('long-legs', 'Long Legs'), ('shaved', 'Shaved'), ('hairy', 'Hairy'), ('close-up', 'Close Up'), ('female-orgasm', 'Female Orgasm'), ('orgasm', 'Orgasm'), ('stripping', 'Stripping'), ('kissing', 'Kissing'), ('vibrator', 'Vibrator')]
SITES = [('brazzers', 'Brazzers'), ('naughty-america', 'Naughty America'), ('realitykings', 'Reality Kings'), ('bangbros', 'Bang Bros'), ('nubiles-porn', 'Nubiles Porn'), ('bang', 'Bang!'), ('blacked-com', 'Blacked.Com'), ('adult-prime', 'Adult Prime'), ('scoreland', 'Scoreland'), ('teamskeet', 'Team Skeet'), ('sexmex', 'SexMex'), ('mylf', 'MYLF'), ('adulttime', 'Adult Time'), ('babes-com', 'Babes.Com'), ('private', 'Private'), ('czech-av', 'Czech AV'), ('public-agent', 'Public Agent'), ('porn-cz', 'Porn CZ'), ('swappz', 'Swappz'), ('dogfart-network', 'Dogfart Network'), ('sexyhub', 'Sexy Hub'), ('evil-angel', 'Evil Angel'), ('dirty-flix', 'Dirty Flix'), ('mofos', 'Mofos'), ('dorcel-club', 'Dorcel Club'), ('backroom-casting-couch', 'Backroom Casting Couch'), ('perfect-gonzo', 'Perfect Gonzo'), ('inka-sex', 'Inka Sex'), ('jav-hd', 'Jav HD'), ('wankz', 'Wankz'), ('bang-bus', 'Bang Bus'), ('tugpass', 'Tug Pass'), ('all-pornsites-pass-xxx', 'All Pornsites Pass XXX'), ('pervz', 'Pervz'), ('cum4k', 'Cum4K'), ('atk-girlfriends', 'ATK Girlfriends'), ('devil-s-film', "Devil's Film"), ('mature-nl', 'Mature NL'), ('ddf-network', 'DDF Network'), ('karups', 'Karups'), ('puba', 'Puba'), ('hot-wife-xxx', 'Hot Wife XXX'), ('av-69', 'AV 69'), ('japan-hdv', 'Japan HDV')]
MODELS = [('angela-white', 'Angela White'), ('abella-danger', 'Abella Danger'), ('emily-willis', 'Emily Willis'), ('dani-daniels', 'Dani Daniels'), ('mia-khalifa', 'Mia Khalifa'), ('valentina-nappi', 'Valentina Nappi'), ('eliza-ibarra', 'Eliza Ibarra'), ('natasha-nice', 'Natasha Nice'), ('brandi-love', 'Brandi Love'), ('alexis-fawx', 'Alexis Fawx'), ('ava-addams', 'Ava Addams'), ('cherie-deville', 'Cherie Deville'), ('blake-blossom', 'Blake Blossom'), ('lena-paul', 'Lena Paul'), ('lana-rhoades', 'Lana Rhoades'), ('reagan-foxx', 'Reagan Foxx'), ('luna-star', 'Luna Star'), ('ariella-ferrera', 'Ariella Ferrera'), ('lauren-phillips', 'Lauren Phillips'), ('bridgette-b', 'Bridgette B'), ('kendra-lust', 'Kendra Lust'), ('gianna-dior', 'Gianna Dior'), ('whitney-wright', 'Whitney Wright'), ('sophia-leone', 'Sophia Leone'), ('violet-myers', 'Violet Myers'), ('lexi-luna', 'Lexi Luna'), ('kenzie-reeves', 'Kenzie Reeves'), ('savannah-bond', 'Savannah Bond'), ('alina-lopez', 'Alina Lopez'), ('romi-rain', 'Romi Rain')]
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
    def getName(self): return "PornHat"
    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(/|\?|$)", url or "", re.I))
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
        for m in re.finditer(r'<a href="(/video/[^"]+/)" title="([^"]*)"', page):
            vid = m.group(1)
            if vid in seen: continue
            seg = page[m.end():m.end() + 3000]
            img = re.search(r'data-original="([^"]+)"', seg[:900])
            name = html.unescape(m.group(2)).strip()
            if not img or not name: continue
            seen.add(vid)
            if BAD.search(name) or BAD.search(vid): continue
            dur = re.search(r'fa-clock-o"></i>\s*<span>([^<]+)</span>', seg)
            out.append({"vod_id": vid, "vod_name": name, "vod_pic": img.group(1),
                        "vod_remarks": dur.group(1).strip() if dur else ""})
        return out

    def _classes(self):
        return ([{"type_id": k, "type_name": v} for k, v in SORTS] +
                [{"type_id": "tag:" + k, "type_name": v} for k, v in CATS] +
                [{"type_id": "site:" + k, "type_name": v} for k, v in SITES] +
                [{"type_id": "model:" + k, "type_name": v} for k, v in MODELS])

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
            try: self._get("/")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        tid = str(tid)
        if tid == "home": base = "/"
        elif tid in ("popular", "trending", "top-rated"): base = "/%s/" % tid
        elif tid.startswith("tag:"): base = "/tags/%s/" % urllib.parse.quote(tid[4:])
        elif tid.startswith("site:"): base = "/sites/%s/" % urllib.parse.quote(tid[5:])
        elif tid.startswith("model:"): base = "/models/%s/" % urllib.parse.quote(tid[6:])
        else: base = "/"
        path = base if pg == 1 else base + "%d/" % pg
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
        best, best_q = "", -1
        for tag in re.findall(r"<source[^>]+>", page):
            src = re.search(r'src="([^"]+)"', tag)
            if not src: continue
            u = html.unescape(src.group(1))
            if "preview" in u or (".mp4" not in u and ".m3u8" not in u): continue
            lab = re.search(r'label="(\d+)p"', tag)
            q = int(lab.group(1)) if lab else 0
            if q > best_q: best, best_q = u, q
        if best: return best, best_q
        m = re.search(r'https?://[^\s"\'\\]+get_file[^\s"\'\\]*\.mp4/?', page)
        return (html.unescape(m.group(0)), 0) if m and "preview" not in m.group(0) else ("", 0)

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            page = self._detail_page(vid)
            title = re.search(r'<meta property="og:title" content="([^"]*)"', page)
            name = html.unescape(title.group(1)).strip() if title else vid
            pic = re.search(r'<meta property="og:image" content="([^"]*)"', page)
            play, q = self._play_url(page)
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": pic.group(1) if pic else "",
                   "vod_remarks": ("%dp" % q) if q else ("HD" if play else ""),
                   "vod_play_from": "PornHat",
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
                              "vod_play_from": "PornHat", "vod_play_url": "重试$" + str(vid)}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(key or ""):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            base = "/search/%s/" % urllib.parse.quote_plus(str(key).strip())
            path = base if pg == 1 else base + "%d/" % pg
            lst = self._cards(self._get(path, time.time() + 12))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}]}

    def _resolve_hls(self, url, vid):
        # get_file 的 .mp4/ 实为302到主HLS清单; 解析出最高清变体.m3u8, 失败回退原链
        try:
            headers = dict(self.headers); headers["Referer"] = self.host + str(vid)
            if requests is not None:
                r = requests.get(url, headers=headers, timeout=5)
                if r.status_code != 200: return url
                text = r.text
            else:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=5) as resp:
                    text = resp.read().decode("utf-8", "ignore")
            if "#EXTM3U" not in text: return url
            best, best_h = "", -1
            lines = [l.strip() for l in text.splitlines() if l.strip()]
            for i, line in enumerate(lines):
                if line.startswith("#EXT-X-STREAM-INF") and i + 1 < len(lines):
                    res = re.search(r"RESOLUTION=\d+x(\d+)", line)
                    h = int(res.group(1)) if res else 0
                    if h > best_h:
                        best, best_h = urllib.parse.urljoin(url, lines[i + 1]), h
            return best or url
        except Exception:
            return url

    def playerContent(self, flag, id, vipFlags):
        try:
            page = self._detail_page(id)
            url, q = self._play_url(page)
            if not url: raise IOError("无播放地址")
            url = self._resolve_hls(url, id)
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + str(id)}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + str(id),
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
