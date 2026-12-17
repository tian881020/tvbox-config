# -*- coding: utf-8 -*-
"""
Upornia源 upornia.py (在线源写法, 2026-12-17 recon侦查+实测; bravotube正片仅15秒宣传片故换此站)
实测: upornia.com SPA+JSON API; 列表 /api/json/videos2/86400/str/<sort>/60/<section>.<dir>.<pg>.all...json
 (sort=latest-updates/most-popular/top-rated, section=categories时dir为分类slug, 首页section/dir为空);
 搜索 /api/videos2.php?params=86400/str/relevance/60/search..<pg>.all...&s=<词>;
 详情 /api/json/video/86400/<百万桶>/<千桶>/<id>.json, 相关 /api/json/videos_related2/432000/60/<桶>/<id>.all.1.json;
 播放 /api/videofile.php?video_id=<id>&lifetime=864000 返回video_url(西里尔字母混淆的自定义base64,
 解码得 /get_file/.../<id>.mp4 签名链, 现取; Range206实测正片百MB级); 封面 tn.upornia.com真图。
未成年/偷拍/乱伦/强奸分类不设栏(college/oldy/step-fantasy/voyeur/hidden-cams/babysitters/
 cheerleaders/upskirt/caught等)+标题与所属分类双过滤; 首页快照秒开+后台刷新; 5s/12s规格, 失败显示原因不缓存。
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

HOST = "https://upornia.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|loli|underage|preteen|schoolgirl|student|incest|step|daughter|sister|brother|"
                 r"babysitter|hidden|spy ?cam|voyeur|rape|forced|sleeping|passed out|cheerleader|coed|"
                 r"college|dorm|upskirt|萝莉|少女|学生|乱伦|偷拍|未成年|强奸", re.I)
BADC = {"step-fantasy", "college", "voyeur", "hidden-cams", "babysitters", "cheerleaders",
        "upskirt", "caught", "oldy", "changing-room", "sharking", "selfshot", "cartoon",
        "3d-toons", "diaper", "teacher"}
CATS = [('latest', '最新'), ('popular', '热门'), ('top', '高分'), ('cat:hd', 'HD高清'), ('cat:big-tits', 'Big Tits'), ('cat:brunette', 'Brunette'), ('cat:milf', '熟女'), ('cat:big-dick', 'Big Cock'), ('cat:blonde', 'Blonde'), ('cat:big-butt', 'Big Ass'), ('cat:anal', 'Anal'), ('cat:amateur', '素人'), ('cat:double-penetration', 'Double Penetration'), ('cat:tattoos', 'Tattoo'), ('cat:pov', 'POV'), ('cat:stockings', 'Stockings'), ('cat:cumshot', 'Cumshot'), ('cat:interracial', 'Interracial'), ('cat:fetish', 'Fetish'), ('cat:facial', 'Facial'), ('cat:threesomes', 'Threesome'), ('cat:deep-throat', 'Deepthroat'), ('cat:handjob', 'Handjob'), ('cat:hairy', 'Hairy'), ('cat:dildos-toys', 'Toys'), ('cat:lesbian', 'Lesbian'), ('cat:mature', '成熟'), ('cat:group-sex', 'Group Sex'), ('cat:bdsm', 'BDSM'), ('cat:redhead', 'Red Head'), ('cat:creampie', 'Creampie'), ('cat:cunnilingus', 'Cunnilingus'), ('cat:small-tits', 'Small Tits'), ('cat:asian', '亚洲'), ('cat:outdoor', 'Outdoor'), ('cat:lingerie', 'Lingerie'), ('cat:bbw', 'BBW'), ('cat:latina', 'Latina'), ('cat:solo-girl', 'Solo Female'), ('cat:chubby', 'Chubby'), ('cat:blowjob', 'Blowjob'), ('cat:hardcore', 'Hardcore'), ('cat:castings', 'Casting'), ('cat:bondage', 'Bondage'), ('cat:ebony', 'Ebony'), ('cat:gangbang', 'Gangbang'), ('cat:foot-fetish', 'Foot Fetish'), ('cat:black', 'Black'), ('cat:japanese', '日本'), ('cat:femdom', 'Femdom'), ('cat:natural-tits', 'Natural Tits'), ('cat:compilation', 'Compilation'), ('cat:french', 'French'), ('cat:fingering', 'Fingering'), ('cat:homemade', '自拍素人'), ('cat:skinny', 'Skinny'), ('cat:webcam', 'Webcam'), ('cat:european', 'European'), ('cat:vintage', 'Vintage'), ('cat:grannies', 'Grannies'), ('cat:female-orgasm', 'Female Orgasm'), ('cat:doggy-style', 'Doggystyle'), ('cat:cuckold', 'Cuckold'), ('cat:strapon', 'Strapon'), ('cat:jav-censored', 'JAV有码'), ('cat:pornstars', '女优'), ('cat:reality', 'Reality'), ('cat:public', 'Public'), ('cat:rimming', 'Rimming'), ('cat:wife', 'Wife'), ('cat:strip', 'Striptease'), ('cat:czech', 'Czech'), ('cat:shaved', 'Shaved'), ('cat:masturbation', 'Masturbation'), ('cat:cougars', 'Cougar'), ('cat:german', 'German'), ('cat:jav-uncensored', 'JAV无码'), ('cat:chinese', '中国'), ('cat:korean', '韩国'), ('cat:thai', '泰国'), ('cat:indian', '印度')]
SNAP_B64 = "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"
_AL = "АВСDЕFGHIJKLМNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,~"
_STD = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="

class Spider(BaseSpider):
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._snap = None
    def getName(self): return "Upornia"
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
                if len(text) < 100 or '"error"' in text[:60]:
                    raise IOError("页面无内容")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _cards(self, videos):
        out, seen = [], set()
        for v in videos or []:
            vid, name = str(v.get("video_id") or ""), (v.get("title") or "").strip()
            if not vid or vid in seen: continue
            seen.add(vid)
            cdirs = {x.split("|")[0] for x in (v.get("categories_data") or "").split(",") if "|" in x}
            if BAD.search(name) or (cdirs & BADC): continue
            rem = ((v.get("duration") or "") +
                   (" HD" if (v.get("props") or {}).get("hd") == "1" else "")).strip()
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": v.get("scr") or v.get("thumb") or "", "vod_remarks": rem})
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
            return ("/api/json/videos2/86400/str/latest-updates/60/categories.%s.%d.all...json"
                    % (tid[4:], pg))
        sort = {"popular": "most-popular", "top": "top-rated"}.get(tid, "latest-updates")
        return "/api/json/videos2/86400/str/%s/60/..%d.all...json" % (sort, pg)

    def homeContent(self, filter):
        snap = self._snapshot()
        def refresh():
            try: self._get(self._list_path("latest", 1))
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            data = json.loads(self._get(self._list_path("latest", 1), time.time() + 12))
            return {"list": self._cards(data.get("videos"))[:24]}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg, filter, extend):
        pg = max(1, int(pg or 1))
        try:
            data = json.loads(self._get(self._list_path(tid, pg), time.time() + 12))
            lst = self._cards(data.get("videos"))
            if not lst: raise IOError("无内容")
            return {"list": lst, "page": pg, "pagecount": pg + 1, "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def _bucket(self, vid):
        n = int(vid)
        return "%d/%d" % (1000000 * (n // 1000000), 1000 * (n // 1000))

    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids)
        try:
            deadline = time.time() + 12
            box = {}
            def fetch(key, path):
                try: box[key] = json.loads(self._get(path, deadline))
                except Exception as e: box[key] = e
            ts = [threading.Thread(target=fetch, args=("v",
                    "/api/json/video/86400/%s/%s.json" % (self._bucket(vid), vid))),
                  threading.Thread(target=fetch, args=("r",
                    "/api/json/videos_related2/432000/60/%s/%s.all.1.json"
                    % (self._bucket(vid), vid)))]
            for t in ts: t.start()
            for t in ts: t.join(max(0, deadline - time.time()))
            if not isinstance(box.get("v"), dict):
                raise box.get("v") or IOError("超时")
            v = box["v"].get("video") or {}
            name = (v.get("title") or vid).strip()
            cdirs = {c.get("dir") for c in (v.get("categories") or {}).values()}
            if BAD.search(name) or (cdirs & BADC): raise IOError("已过滤")
            rel = []
            if isinstance(box.get("r"), dict):
                rel = [c for c in self._cards(box["r"].get("videos")) if c["vod_id"] != vid][:12]
            vod = {"vod_id": vid, "vod_name": name,
                   "vod_pic": v.get("thumbsrc") or v.get("thumb") or "",
                   "vod_remarks": v.get("duration") or "",
                   "vod_play_from": "Upornia", "vod_play_url": "播放$" + vid,
                   "vod_content": name}
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""), c["vod_id"])
                    for c in rel)
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                              "vod_play_from": "Upornia", "vod_play_url": "重试$" + vid}]}

    def searchContent(self, key, quick, pg="1"):
        pg = max(1, int(pg or 1))
        if BAD.search(key or ""):
            return {"list": [], "page": pg, "pagecount": pg}
        try:
            p = ("/api/videos2.php?params=86400/str/relevance/60/search..%d.all...&s=%s"
                 % (pg, urllib.parse.quote(key)))
            data = json.loads(self._get(p, time.time() + 12))
            lst = self._cards(data.get("videos"))
            return {"list": lst, "page": pg, "pagecount": pg + (1 if lst else 0)}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}]}

    def _decode(self, s):
        tr = {c: _STD[i] for i, c in enumerate(_AL)}
        return base64.b64decode("".join(tr.get(c, c) for c in s)).decode()

    def playerContent(self, flag, id, vipFlags):
        try:
            # 签名链现取, 不走缓存
            self._cache.pop(self.host + "/api/videofile.php?video_id=%s&lifetime=864000" % id, None)
            text = self._get("/api/videofile.php?video_id=%s&lifetime=864000" % id,
                             time.time() + 12)
            lst = json.loads(text)
            if not lst or not lst[0].get("video_url"): raise IOError("无播放地址")
            url = self._decode(lst[0]["video_url"])
            if url.startswith("/"): url = self.host + url
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 1, "playUrl": "", "url": self.host + "/videos/%s/" % id,
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
