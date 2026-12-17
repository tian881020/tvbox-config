# -*- coding: utf-8 -*-
"""
YouPorn TVBox Python 源 v1 (在线源写法, 2026-12-17 实测)
原定 SpankBang 本机 TLS 握手超时/HTTPS 空回复打不开, DrTuber 签名 mp4 本机探活 403,
 按候选顺序换 YouPorn: www.youporn.com 服务端渲染。
实测结构: 推荐 /recommended/ 热门 /most_viewed/ 高分 /top_rated/ 分类 /category/<slug>/
 (78 分类, 已剔 teens/college/stepfantasy/youngandold), 全部 ?page=N 翻页;
 搜索 /search/?query=词&page=N; 卡片 article[data-video-id], 标题 a.video-title-text>span,
 封面 img data-src, 时长 .video-duration; vod_id 只存数字 id, 详情 /watch/<id>/。
播放: 详情页 mediaDefinitions 给 /media/hls/?s= 与 /media/mp4/?s= 两个 JSON 接口,
 返回各清晰度直链列表 (HLS master.m3u8 / MP4, 带 hash+validto 时效, 播放时现取);
 实测 HLS 清单 200、分片 206、MP4 Range 206。首页 / 间歇出 age-wall 空壳, 故不用首页作栏目。
未成年/偷拍/乱伦分类与标题过滤; 首页快照秒开+后台刷新; 手机规格: 移动UA/单请求5s/12s总时限/
 失败显示原因不回空/失败不缓存。请求走 urllib+gzip (requests 默认 br 编码在同类站实测易卡)。
"""
import re, json, time, zlib, base64, html, threading, gzip
import urllib.parse, urllib.request
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from base.spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            pass

HOST = "https://www.youporn.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|student|college|incest|step[\s-]?(mom|dad|sis|bro|mother|father|sister|brother|son|daughter|family)|"
                 r"stepmom|stepdad|stepsis|stepbro|stepmother|stepfather|stepsister|stepbrother|"
                 r"daughter|sister|brother|babysitter|hidden cam|spy cam|voyeur|upskirt|"
                 r"rape|forced|sleeping|passed out|drunk|萝莉|少女|学生|乱伦|偷拍|未成年", re.I)
CATS = [('lesbian', 'Lesbian'), ('amateur', 'Amateur'), ('mature', 'Mature'), ('anal', 'Anal'), ('milf', 'MILF'), ('verifiedamateurs', 'Verified Amateurs'), ('blowjob', 'Blowjob'), ('bigtits', 'Big Tits'), ('bigass', 'Big Ass'), ('cumshot', 'Cumshot'), ('brunette', 'Brunette'), ('arab', 'Arab'), ('asian', 'Asian'), ('bbw', 'BBW'), ('bigdick', 'Big Dick'), ('bisexual', 'Bisexual'), ('blonde', 'Blonde'), ('bondage', 'Bondage'), ('brazilian', 'Brazilian'), ('bts', 'BTS'), ('bukkake', 'Bukkake'), ('cartoon', 'Cartoon'), ('casting', 'Casting'), ('celebrity', 'Celebrity'), ('compilation', 'Compilation'), ('cosplay', 'Cosplay'), ('creampie', 'Creampie'), ('cuckold', 'Cuckold'), ('doublepenetration', 'Double Penetration'), ('ebony', 'Ebony'), ('european', 'European'), ('facials', 'Facials'), ('feet', 'Feet'), ('femaleorgasm', 'Female Orgasm'), ('fetish', 'Fetish'), ('fingering', 'Fingering'), ('fisting', 'Fisting'), ('french', 'French'), ('funny', 'Funny'), ('gangbang', 'Gangbang'), ('german', 'German'), ('group', 'Group'), ('handjob', 'Handjob'), ('hardcore', 'Hardcore'), ('hd', 'HD'), ('hentai', 'Hentai'), ('indian', 'Indian'), ('interracial', 'Interracial'), ('japanese', 'Japanese'), ('latina', 'Latina'), ('lingerie', 'Lingerie'), ('massage', 'Massage'), ('masturbation', 'Masturbation'), ('muscle', 'Muscle'), ('orgy', 'Orgy'), ('parody', 'Parody'), ('party', 'Party'), ('pissing', 'Pissing'), ('popular-with-women', 'Popular With Women'), ('pov', 'POV'), ('public', 'Public'), ('pussy-licking', 'Pussy Licking'), ('reality', 'Reality'), ('redhead', 'Redhead'), ('romantic', 'Romantic'), ('rough', 'Rough'), ('small-tits', 'Small Tits'), ('solo-girl', 'Solo girl'), ('solomale', 'Solo Male'), ('squirting', 'Squirting'), ('striptease', 'Striptease'), ('tattoos', 'Tattoos'), ('threesome', 'Threesome'), ('toys', 'Toys'), ('transgender', 'Transgender'), ('vintage', 'Vintage'), ('virtualreality', 'Virtual Reality'), ('webcam', 'Webcam')]
SNAP_B64 = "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"


class Spider(BaseSpider):
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Encoding": "gzip",
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._snap = None

    def getName(self): return "YouPorn"
    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))
    def manualVideoCheck(self): return False
    def getDependence(self): return []
    def localProxy(self, param): return [404, "text/plain", b"", {}]
    def action(self, action): return None
    def destroy(self): pass

    def _get(self, path, deadline=None, force=False):
        url = path if path.startswith("http") else self.host + path
        hit = None if force else self._cache.get(url)
        if hit and time.time() - hit[0] < 300:
            return hit[1]
        last = None
        for _ in range(2):
            if deadline and time.time() > deadline:
                break
            try:
                req = urllib.request.Request(url, headers=self.headers)
                with urllib.request.urlopen(req, timeout=5) as resp:
                    if resp.status != 200:
                        raise IOError("HTTP %s" % resp.status)
                    body = resp.read()
                    if resp.headers.get("Content-Encoding") == "gzip":
                        body = gzip.decompress(body)
                    text = body.decode("utf-8", "ignore")
                if "age-wall" in text and "video-box" not in text:
                    raise IOError("年龄墙空壳")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, page):
        out, seen = [], set()
        parts = re.split(r'<article[^>]*data-video-id="(\d+)"', page)
        for i in range(1, len(parts) - 1, 2):
            vid, body = parts[i], parts[i + 1]
            if vid in seen:
                continue
            seen.add(vid)
            tm = re.search(r'class="video-title-text[^"]*"[^>]*>\s*<span>(.*?)</span>', body, re.S)
            name = html.unescape(re.sub(r"\s+", " ", tm.group(1))).strip() if tm else ""
            if not name or BAD.search(name):
                continue
            pic = re.search(r'data-src="(https://[^"]+)"', body)
            dur = re.search(r"video-duration[^>]*>\s*<span>\s*([\d:]+)", body)
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": html.unescape(pic.group(1)) if pic else "",
                        "vod_remarks": dur.group(1) if dur else ""})
        return out

    def _classes(self):
        return ([{"type_id": "recommended", "type_name": "推荐"},
                 {"type_id": "most_viewed", "type_name": "热门"},
                 {"type_id": "top_rated", "type_name": "高分"}] +
                [{"type_id": "cat:" + k, "type_name": v} for k, v in CATS])

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(base64.b64decode(SNAP_B64)).decode())
            except Exception:
                self._snap = {"class": self._classes(), "list": []}
        return self._snap

    def homeContent(self, filter=None):
        snap = self._snapshot()
        def refresh():
            try: self._get("/recommended/")
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get("/recommended/", time.time() + 12))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try: pg = max(1, int(pg or 1))
        except Exception: pg = 1
        tid = str(tid or "recommended")
        if tid.startswith("cat:"):
            path = "/category/%s/?page=%d" % (urllib.parse.quote(tid[4:]), pg)
        elif tid in ("recommended", "most_viewed", "top_rated"):
            path = "/%s/?page=%d" % (tid, pg)
        else:
            path = "/recommended/?page=%d" % pg
        try:
            lst = self._cards(self._get(path, time.time() + 12))
            if not lst:
                lst = self._cards(self._get(path, time.time() + 12, force=True))
            if not lst:
                raise IOError("无内容")
            return {"list": lst, "page": pg, "pagecount": pg + 1,
                    "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _detail_page(self, vid):
        vid = re.sub(r"\D", "", str(vid or ""))
        if not vid:
            raise IOError("无视频id")
        return vid, self._get("/watch/%s/" % vid, time.time() + 12)

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        try:
            vid, page = self._detail_page(vid)
            title = re.search(r"<title>(.*?)</title>", page, re.S)
            name = html.unescape(re.sub(r"\s+", " ", title.group(1))).strip() if title else vid
            name = re.sub(r"\s*[-|].*YouPorn.*$", "", name, flags=re.I).strip() or vid
            pic = re.search(r'<meta property="og:image" content="([^"]*)"', page)
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": html.unescape(pic.group(1)) if pic else "",
                   "vod_remarks": "", "vod_play_from": "HLS$$$MP4",
                   "vod_play_url": "播放$hls:%s$$$播放$mp4:%s" % (vid, vid),
                   "vod_content": name}
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$hls:%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""),
                                   c["vod_id"]) for c in rel)
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": str(vid), "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_play_from": "YouPorn",
                              "vod_play_url": "重试$hls:%s" % re.sub(r"\D", "", re.sub(r"^(hls|mp4):", "", str(vid)))}]}

    def searchContent(self, key, quick=False, pg="1"):
        try: pg = max(1, int(pg or 1))
        except Exception: pg = 1
        if BAD.search(str(key or "")):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            path = "/search/?query=%s&page=%d" % (urllib.parse.quote(str(key)), pg)
            lst = self._cards(self._get(path, time.time() + 12))
            if not lst:
                lst = self._cards(self._get(path, time.time() + 12, force=True))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0),
                    "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}],
                    "page": pg, "pagecount": pg}

    def playerContent(self, flag, id, vipFlags=None):
        raw = id[0] if isinstance(id, (list, tuple)) else id
        raw = str(raw or "")
        fmt = "mp4" if raw.startswith("mp4:") or str(flag).upper() == "MP4" else "hls"
        vid = re.sub(r"\D", "", re.sub(r"^(hls|mp4):", "", raw))
        try:
            vid, page = self._detail_page(vid)
            m = re.search(r'"format":"%s","videoUrl":"([^"]+)"' % fmt, page)
            if not m:
                m = re.search(r'"format":"(?:hls|mp4)","videoUrl":"([^"]+)"', page)
            if not m:
                raise IOError("无播放接口")
            api = html.unescape(m.group(1).replace("\\/", "/"))
            lst = json.loads(self._get(api, time.time() + 12))
            if not lst:
                raise IOError("播放接口空")
            # 优先 defaultQuality, 否则最高清晰度
            pick = next((x for x in lst if x.get("defaultQuality")), None)
            if not pick:
                pick = max(lst, key=lambda x: int(re.sub(r"\D", "", str(x.get("quality"))) or 0))
            url = pick.get("videoUrl") or ""
            if not url.startswith("http"):
                raise IOError("无直链")
            return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"},
                    "format": "application/x-mpegURL" if ".m3u8" in url else "video/mp4"}
        except Exception as e:
            return {"parse": 1, "jx": 0, "playUrl": "",
                    "url": self.host + "/watch/%s/" % vid,
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
