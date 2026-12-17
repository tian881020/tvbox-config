# -*- coding: utf-8 -*-
"""
TXXX HD源 txxx.py (在线源写法, 2026-12-17 recon侦查+实测)
实测: txxx.com 为 Vue CSR 空壳, 数据走 JSON API:
 列表 /api/json/videos2/14400/str/<sort>/30/<section>.<object>.<page>.<type>...json
   sort=latest-updates/most-viewed/top-rated; 分类 section=categories,object=<dir>;
   type=hd 全站只出HD(720p+, 实测file_dimensions 1280x720/1920x1080);
 搜索 /api/videos2.php?params=14400/str/relevance/30/search..<page>.hd..&s=<词>;
 详情 /api/json/video/0/<id向下取整百万>/<十万>/<id>.jsond (thumb封面真图);
 相关 /api/json/videos_related2/432000/20/<同上>/<id>.all.1.json;
 播放 /api/videofile.php?video_id=<id>&lifetime=864000 返回[{format,video_url}],
   video_url 为 base164 编码(字母表含西里尔АВСЕМ), 解码得 /get_file/..._hq.mp4/?d=&br=&ti=
   签名直链, Range探活206 video/mp4(81MB样本), 播放时现取不缓存地址。
封面 tn.txxx.tube 真图jpeg 200。冷分类首请求可达8-11s, 服务端缓存后约2s,
 故5s单请求失败在12s总时限内重试(第二次多命中缓存)。
未成年/偷拍/乱伦/强奸分类不设栏(teens/step-fantasy/voyeur/hidden-cams/upskirts/
 babysitters/teacher/cheerleaders/changing-room/cartoon/vr-porn/slave/hanging),
 含这些分类的视频与违规标题一并过滤, 搜索违规词返回空。
首页快照秒开+后台刷新; Redmi Turbo 3移动UA; 5s单请求/12s总时限; 失败不缓存。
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

HOST = "https://txxx.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|school|student|college|incest|"
                 r"step\s?-?\s?(mom|dad|sis|bro|mother|father|sister|brother|daughter|son|family|fantasy)|"
                 r"daughter|sister|brother|babysitter|cheerleader|teacher|hidden|spy ?cam|voyeur|"
                 r"upskirt|rape|forced|non-?consensual|sleeping|passed out|"
                 r"萝莉|少女|学生|乱伦|偷拍|未成年|强奸", re.I)
# 不设栏的分类见CATS生成时排除; 其中偷拍/乱伦/动画类再按成员过滤整片,
# teens/teacher等标签遍布全站(实测搜索30条中23条带teens标签), 只靠标题过滤, 否则列表被砍空
DROP_CATS = {'step-fantasy', 'voyeur', 'hidden-cams', 'upskirts', 'babysitters',
             'changing-room', 'cartoon'}
# (tid, 栏目名) tid: latest/popular/rated/cat:<dir>; 均 type=hd, dir来自官方分类API实测
CATS = [('latest', '最新HD'), ('popular', '热门HD'), ('rated', '最高评分HD'), ('cat:hd', 'HD'), ('cat:big-tits', 'Big Tits'), ('cat:milf', 'MILF'), ('cat:brunette', 'Brunette'), ('cat:big-butt', 'Big Ass'), ('cat:amateur', 'Amateur'), ('cat:cumshots', 'Cumshot'), ('cat:blowjob', 'Blowjob'), ('cat:big-dick', 'Big Cock'), ('cat:blonde', 'Blonde'), ('cat:anal', 'Anal'), ('cat:doggy-style', 'Doggystyle'), ('cat:deep-throat', 'Deepthroat'), ('cat:hardcore', 'Hardcore'), ('cat:creampie', 'Creampie'), ('cat:mature', 'Mature'), ('cat:pov', 'POV'), ('cat:american', 'American'), ('cat:fetish', 'Fetish'), ('cat:cowgirl', 'Cowgirl'), ('cat:facial', 'Facial'), ('cat:interracial', 'Interracial'), ('cat:threesomes', 'Threesome'), ('cat:tattoos', 'Tattoo'), ('cat:cuckold', 'Cuckold'), ('cat:jav-censored', 'JAV Censored'), ('cat:handjob', 'Handjob'), ('cat:asian', 'Asian'), ('cat:small-tits', 'Small Tits'), ('cat:japanese', 'Japanese'), ('cat:pantyhose', 'Stockings'), ('cat:cunnilingus', 'Cunnilingus'), ('cat:dildos-toys', 'Toys'), ('cat:hairy', 'Hairy'), ('cat:bbw', 'BBW'), ('cat:lingerie', 'Lingerie'), ('cat:lesbian', 'Lesbian'), ('cat:babes', 'Babe'), ('cat:ebony', 'Ebony'), ('cat:wife', 'Wife'), ('cat:pornstars', 'Pornstar'), ('cat:french', 'French'), ('cat:masturbate', 'Masturbation'), ('cat:female-orgasm', 'Female Orgasm'), ('cat:group-sex', 'Group Sex'), ('cat:latina', 'Latina'), ('cat:solo-girl', 'Solo Female'), ('cat:redhead', 'Red Head'), ('cat:outdoor', 'Outdoor'), ('cat:bdsm', 'BDSM'), ('cat:gangbang', 'Gangbang'), ('cat:dp', 'Double Penetration'), ('cat:vintage', 'Vintage'), ('cat:arab', 'Arab'), ('cat:compilation', 'Compilation'), ('cat:foot-fetish', 'Foot Fetish'), ('cat:fingering', 'Fingering'), ('cat:german', 'German'), ('cat:couple', 'Couple'), ('cat:casting', 'Casting'), ('cat:public', 'Public'), ('cat:grannies', 'Granny'), ('cat:russian', 'Russian'), ('cat:massage', 'Massage'), ('cat:shaved', 'Shaved'), ('cat:british', 'British'), ('cat:skinny', 'Skinny'), ('cat:face-sitting', 'Face Sitting'), ('cat:european', 'European'), ('cat:beach', 'Beach'), ('cat:cougar', 'Cougar'), ('cat:squirting', 'Squirt'), ('cat:femdom', 'Femdom'), ('cat:big-nipples', 'Big Nipples'), ('cat:high-heels', 'High Heels'), ('cat:czech', 'Czech'), ('cat:rimming', 'Rimming'), ('cat:webcam', 'Webcam'), ('cat:celebrities', 'Celebrity'), ('cat:jav-uncensored', 'JAV Uncensored'), ('cat:swallow', 'Swallow Cum'), ('cat:pissing', 'Pissing'), ('cat:fisting', 'Fisting'), ('cat:gaping', 'Gaping'), ('cat:strapon', 'Strapon'), ('cat:showers', 'Shower'), ('cat:party', 'Party'), ('cat:close-up', 'Close-up'), ('cat:striptease', 'Striptease'), ('cat:brazilian', 'Brazilian'), ('cat:latex', 'Latex'), ('cat:bukkake', 'Bukkake'), ('cat:italian', 'Italian'), ('cat:car', 'Car'), ('cat:cosplay', 'Cosplay'), ('cat:swingers', 'Swingers'), ('cat:nudists', 'Nudist'), ('cat:spanking', 'Spanking'), ('cat:bisexual', 'Bisexual Male'), ('cat:nipples', 'Nipples'), ('cat:indian', 'Indian'), ('cat:bondage', 'Bondage'), ('cat:office', 'Office'), ('cat:foot-job', 'Footjob'), ('cat:piercing', 'Piercing'), ('cat:retro', 'Retro'), ('cat:thai', 'Thai'), ('cat:pregnant', 'Pregnant'), ('cat:chinese', 'Chinese'), ('cat:fishnet', 'Fishnet'), ('cat:jamaican', 'Jamaican'), ('cat:nurse', 'Nurse'), ('cat:smoking', 'Smoking'), ('cat:maid', 'Maid'), ('cat:glory-hole', 'Glory Hole'), ('cat:cfnm', 'CFNM')]
ALPHA = 'АВСDЕFGHIJKLМNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,~'
SNAP_B64 = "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"
COUNT = 60  # 多抓, 过滤后截36条补足列表

class Spider(BaseSpider):
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._snap = None
    def getName(self): return "TXXX"
    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$|/)", url or "", re.I))
    def manualVideoCheck(self): return False
    def getDependence(self): return []
    def localProxy(self, param): return None
    def action(self, action): return None
    def destroy(self): pass

    def _get_json(self, path, deadline=None, cache=True):
        url = path if path.startswith("http") else self.host + path
        if cache:
            hit = self._cache.get(url)
            if hit and time.time() - hit[0] < 300: return hit[1]
        last = None
        for _ in range(3):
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
                data = json.loads(text)
                if isinstance(data, dict) and data.get("error"):
                    raise IOError(str(data.get("code") or "接口错误"))
                if cache: self._cache[url] = (time.time(), data)
                return data
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, videos):
        out, seen = [], set()
        for v in videos or []:
            vid = str(v.get("video_id") or "")
            name = html.unescape(v.get("title") or "").strip()
            if not vid or vid in seen or not name: continue
            seen.add(vid)
            if BAD.search(name): continue
            dirs = [p.split("|")[0] for p in (v.get("categories_data") or "").split(",") if "|" in p]
            if DROP_CATS.intersection(dirs): continue
            remarks = (v.get("duration") or "")
            if v.get("file_dimensions"): remarks = (remarks + " " + v["file_dimensions"]).strip()
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": v.get("scr") or v.get("thumb") or "",
                        "vod_remarks": remarks})
        return out

    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CATS]

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(base64.b64decode(SNAP_B64)).decode())
            except Exception:
                self._snap = {"class": self._classes(), "list": []}
        return self._snap

    def _list_path(self, tid, pg):
        tid = str(tid or "latest")
        if tid.startswith("cat:"):
            return ("/api/json/videos2/14400/str/latest-updates/%d/categories.%s.%d.hd...json"
                    % (COUNT, tid[4:], pg))
        sort = {"popular": "most-viewed", "rated": "top-rated"}.get(tid, "latest-updates")
        return ("/api/json/videos2/14400/str/%s/%d/..%d.hd...json" % (sort, COUNT, pg))

    def homeContent(self, filter):
        snap = self._snapshot()
        def refresh():
            try: self._get_json(self._list_path("latest", 1))
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            data = self._get_json(self._list_path("latest", 1), time.time() + 12)
            return {"list": self._cards(data.get("videos"))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        try:
            data = self._get_json(self._list_path(tid, pg), time.time() + 12)
            lst = self._cards(data.get("videos"))[:36]
            if not lst: raise IOError("无内容")
            return {"list": lst, "page": pg, "pagecount": pg + 1, "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _buckets(self, vid):
        n = int(vid)
        return "%d/%d" % (n // 1000000 * 1000000, n // 1000 * 1000)

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids)
        try:
            deadline = time.time() + 12
            data = self._get_json("/api/json/video/0/%s/%s.jsond" % (self._buckets(vid), vid), deadline)
            v = data.get("video") or {}
            name = html.unescape(v.get("title") or "").strip() or vid
            if BAD.search(name): raise IOError("已过滤")
            cat_dirs = [c.get("dir") for c in (v.get("categories") or {}).values()
                        if isinstance(c, dict)]
            if DROP_CATS.intersection(cat_dirs): raise IOError("已过滤")
            rel = []
            try:
                rdata = self._get_json(
                    "/api/json/videos_related2/432000/20/%s/%s.all.1.json"
                    % (self._buckets(vid), vid), deadline)
                rel = [c for c in self._cards(rdata.get("videos")) if c["vod_id"] != vid][:12]
            except Exception:
                rel = []
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": v.get("thumb") or "",
                   "vod_remarks": v.get("duration") or "HD",
                   "vod_play_from": "TXXX",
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
                              "vod_play_from": "TXXX", "vod_play_url": "重试$" + vid}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(key or ""):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            p = ("/api/videos2.php?params=14400/str/relevance/%d/search..%d.hd..&s=%s"
                 % (COUNT, pg, urllib.parse.quote(key)))
            data = self._get_json(p, time.time() + 12)
            lst = self._cards(data.get("videos"))[:36]
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}]}

    def _decode164(self, t):
        t = re.sub(r"[^АВСЕМA-Za-z0-9\.\,\~]", "", t or "")
        out, s = "", 0
        while s + 4 <= len(t):
            o, n, i, r = (ALPHA.index(t[s]), ALPHA.index(t[s + 1]),
                          ALPHA.index(t[s + 2]), ALPHA.index(t[s + 3]))
            s += 4
            out += chr((o << 2) | (n >> 4))
            if i != 64: out += chr(((15 & n) << 4) | (i >> 2))
            if r != 64: out += chr(((3 & i) << 6) | r)
        return urllib.parse.unquote(out)

    def playerContent(self, flag, id, vipFlags):
        vid = str(id)
        try:
            deadline = time.time() + 12
            data = self._get_json(
                "/api/videofile.php?video_id=%s&lifetime=864000" % vid,
                deadline, cache=False)
            items = [x for x in (data or []) if isinstance(x, dict) and x.get("video_url")]
            if not items: raise IOError("无播放地址")
            def rank(x):
                f = str(x.get("format") or "").lower()
                for key, val in (("2160", 2160), ("4k", 2160), ("1080", 1080),
                                 ("hq", 720), ("720", 720), ("480", 480), ("360", 360)):
                    if key in f: return val
                return 0
            url = self._decode164(max(items, key=rank)["video_url"])
            if url.startswith("/"): url = self.host + url
            if not url.startswith("http"): raise IOError("播放地址异常")
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + "/videos/" + vid + "/",
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
