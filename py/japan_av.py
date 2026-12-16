# -*- coding: utf-8 -*-
# 日本无码 (avporn.co) OK壳 py 源 — 按女优分栏，游客免费播放，同源 JSON API
# 实测2026-12-16: MissAV 403/Jable,JavDB超时; avporn游客API通。女优栏走/actress/{id}作品分页,无ID走search/multi。最新/热门走无码分类id=3。
import re, json, time, gzip, zlib, base64
import urllib.parse, urllib.request, urllib.error
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        from base.spider import Spider as BaseSpider  # noqa
    except Exception:
        class BaseSpider(object):
            pass

HOST = "https://avporn.co"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
PAGE = 20
BAD = re.compile(r"萝莉|少女|学生|女子高生|女高|JK|teen|loli|step|スク水|未成年|幼|乱伦|偷拍", re.I)
SKIP_CAT = {14, 41, 59}  # 家庭乱伦/偷拍/AI换脸 不进壳
SORT_V = [{"n": "最新", "v": "latest"}, {"n": "最热", "v": "popular"}, {"n": "月榜", "v": "monthly_popular"}]
# 分类快照兜底 (2026-12-15 实测), tree 接口抖动时秒出
SNAP = [
    (1, "日本AV", [(3, "无码影片"), (4, "中文字幕"), (5, "素人"), (6, "剧情"), (7, "人妻熟女"),
                   (8, "制服"), (9, "职场OL"), (10, "角色扮演"), (11, "调教SM"), (12, "成人综艺"),
                   (13, "魔镜号"), (31, "NTR"), (42, "多人运动")]),
    (2, "国产精选", [(38, "素人原创"), (35, "国产自拍"), (40, "探花系列"), (46, "麻豆传媒"),
                     (48, "糖心vlog"), (36, "情侣自拍"), (37, "网红主播"), (60, "三级片"),
                     (39, "剧情"), (49, "蜜桃传媒"), (50, "星空传媒"), (51, "天美传媒"),
                     (52, "香蕉视频"), (53, "果冻传媒"), (54, "杏吧原版"), (55, "精东影业")]),
]

ACTRESSES = [("石川澪",111),("河北彩花",52),("濑户环奈",None),("七泽米亚",122),("新有菜",15),("逢泽美优",49),("宫下玲奈",46),("美谷朱音",187),("伊藤舞雪",133),("尾崎惠里香",None),("皆月光",65),("沙月惠奈",59),("森日向子",57),("美园和花",53),("弥生美月",63),("松本一香",125),("桃乃木香奈",110),("相泽南",19),("深田咏美",75),("Julia",23),("波多野结衣",55),("明里䌷",None),("楪可怜",459),("本庄铃",300),("本乡爱",None)]
HOME_SNAP_B64 = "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"


def _hms(sec):
    try:
        sec = int(sec or 0)
    except Exception:
        return ""
    if sec <= 0:
        return ""
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return "%d:%02d:%02d" % (h, m, s) if h else "%02d:%02d" % (m, s)


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept": "application/json, text/plain, */*",
                        "Accept-Encoding": "gzip, deflate",
                        "Accept-Language": "zh-CN,zh;q=0.9"}
        self.sess = None
        self._cache = {}
        self._tree = None
        self._tree_t = 0

    def getName(self):
        return "日本无码"

    def init(self, extend=""):
        ext = {}
        if isinstance(extend, dict):
            ext = extend
        elif extend:
            s = str(extend).strip()
            if s.startswith("{"):
                try:
                    ext = json.loads(s)
                except Exception:
                    ext = {}
            elif "." in s and "=" not in s:
                ext = {"host": s}
        h = str(ext.get("host") or HOST).strip()
        if not h.startswith("http"):
            h = "https://" + h
        self.host = h.rstrip("/")
        self.headers["Referer"] = self.host + "/"
        if requests is not None:
            try:
                self.sess = requests.Session()
                self.sess.headers.update(self.headers)
                self.sess.trust_env = False
            except Exception:
                self.sess = None
        return True

    def destroy(self):
        self._cache = {}
        return True

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|#|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    # ---------- 网络: 单请求5s, 总时限由调用方 deadline 控制 ----------
    def _get(self, path, params=None, deadline=None):
        url = self.host + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        while True:
            left = 5.0
            if deadline:
                left = min(5.0, deadline - time.time())
                if left <= 0.3:
                    return None
            try:
                if self.sess is not None:
                    try:
                        r = self.sess.get(url, timeout=left, verify=False)
                        if r.status_code == 200:
                            return r.text
                    except Exception:
                        pass  # requests 挂了降级 urllib 再试
                if True:
                    req = urllib.request.Request(url, headers=self.headers)
                    import ssl
                    ctx = ssl._create_unverified_context()
                    with urllib.request.urlopen(req, timeout=left, context=ctx) as resp:
                        raw = resp.read()
                        enc = (resp.headers.get("Content-Encoding") or "").lower()
                        if "gzip" in enc:
                            raw = gzip.decompress(raw)
                        elif "deflate" in enc:
                            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                        return raw.decode("utf-8", "ignore")
            except Exception:
                pass
            if not deadline or time.time() + 0.4 >= deadline:
                return None
            time.sleep(0.3)

    def _api(self, path, params=None, deadline=None):
        txt = self._get("/api/v1" + path, params, deadline)
        if not txt:
            return None
        try:
            j = json.loads(txt)
        except Exception:
            return None
        if not isinstance(j, dict) or not j.get("success"):
            return None
        return j.get("data")

    def _cached(self, key, ttl, fn):
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        val = fn()
        if val:  # 失败不缓存
            if len(self._cache) > 300:
                self._cache = {}
            self._cache[key] = (time.time(), val)
        return val

    def _fix(self, u):
        u = str(u or "").strip()
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.host + u
        return u

    def _bad(self, *texts):
        return bool(BAD.search(" ".join(str(t or "") for t in texts)))

    def _fail(self, why="网络超时"):
        return {"vod_id": "fail", "vod_name": "加载失败: " + why, "vod_pic": "", "vod_remarks": "下拉刷新重试"}

    # ---------- 分类 ----------
    def _tree_data(self):
        if self._tree and time.time() - self._tree_t < 1800:
            return self._tree
        if not self._tree:
            # 首屏先出快照, 后台拉真树覆盖, 不干等抖动的 tree 接口
            self._tree, self._tree_t = SNAP, time.time() - 1500
            try:
                import threading
                threading.Thread(target=self._tree_refresh, daemon=True).start()
            except Exception:
                pass
            return self._tree
        return self._tree_refresh()

    def _tree_refresh(self):
        data = self._api("/category/tree", deadline=time.time() + 10)
        roots = []
        if isinstance(data, list):
            for r in data:
                if not isinstance(r, dict) or r.get("id") in SKIP_CAT:
                    continue
                kids = [(c["id"], c.get("categoryName") or "") for c in (r.get("children") or [])
                        if isinstance(c, dict) and c.get("id") not in SKIP_CAT
                        and not self._bad(c.get("categoryName"))]
                roots.append((r["id"], r.get("categoryName") or "", kids))
        if not roots:
            roots = SNAP
        self._tree, self._tree_t = roots, time.time()
        return roots

    def homeContent(self, filter=False):
        classes = [{"type_id": "unc:latest", "type_name": "最新无码"},
                   {"type_id": "unc:popular", "type_name": "热门无码"}]
        for name, aid in ACTRESSES:
            tid = "act:%s" % aid if aid else "asearch:%s" % name
            classes.append({"type_id": tid, "type_name": name})
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(HOME_SNAP_B64)).decode())
            lst = snap.get("list") or []
        except Exception:
            lst = []
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        return {"class": classes, "filters": {}, "list": lst}

    def homeVideoContent(self):
        dl = time.time() + 12
        data = self._api("/video/list", {"categoryIds": 3, "sort": "latest", "page": 1, "size": PAGE}, dl)
        box = (data or {}).get("videos") or {}
        items = [i for i in (self._vod(v) for v in box.get("items") or []) if i]
        return {"list": items or [self._fail()]}

    # ---------- 条目 ----------
    def _actors(self, v):
        names = []
        for a in v.get("actresses") or []:
            n = (a.get("nameZh") or a.get("name") or "") if isinstance(a, dict) else str(a)
            if str(n).strip():
                names.append(str(n).strip())
        return " / ".join(names)

    def _vod(self, v):
        if not isinstance(v, dict) or v.get("id") in (None, ""):
            return {}
        title = str(v.get("title") or v.get("code") or v.get("id")).strip()
        tags = [str(t.get("name") if isinstance(t, dict) else t)
                for t in (v.get("tags") or v.get("tagNames") or [])]
        if self._bad(title, " ".join(tags), v.get("categoryName")):
            return {}
        attrs = [str(a.get("attrName")) for a in (v.get("attributes") or [])
                 if isinstance(a, dict) and a.get("attrName")]
        extra = []
        if v.get("code"):
            extra.append("番号: %s" % v["code"])
        if self._actors(v):
            extra.append("女优: %s" % self._actors(v))
        if v.get("studio"):
            extra.append("片商: %s" % v["studio"])
        if v.get("releaseDate"):
            extra.append("发行: %s" % v["releaseDate"])
        if tags:
            extra.append("标签: %s" % "、".join(tags[:20]))
        return {"vod_id": str(v["id"]), "vod_name": title,
                "vod_pic": self._fix(v.get("coverUrl")),
                "vod_remarks": " ".join(attrs[:3]) or _hms(v.get("durationSeconds")) or "HD",
                "vod_actor": self._actors(v), "vod_director": str(v.get("studio") or ""),
                "vod_year": str(v.get("releaseYear") or ""),
                "vod_content": ((str(v.get("description") or "") + "\n\n" + "\n".join(extra)).strip())[:3000]}

    def _vod_short(self, v):
        if not isinstance(v, dict) or v.get("id") in (None, "") or self._bad(v.get("title")):
            return {}
        return {"vod_id": "sv:%s" % v["id"], "vod_name": str(v.get("title") or ""),
                "vod_pic": self._fix(v.get("coverUrl")),
                "vod_remarks": _hms(v.get("durationSeconds")) or "短视频"}

    def _vod_actress(self, a):
        if not isinstance(a, dict) or a.get("id") in (None, ""):
            return {}
        wc = a.get("workCount")
        return {"vod_id": "ac:%s" % a["id"],
                "vod_name": str(a.get("nameZh") or a.get("name") or ""),
                "vod_pic": self._fix(a.get("coverUrl") or a.get("avatarUrl") or a.get("sourceImageUrl")),
                "vod_remarks": ("%s部" % wc) if wc not in (None, "") else "",
                "vod_actor": str(a.get("nameZh") or "")}

    def _vod_drama(self, d):
        if not isinstance(d, dict) or d.get("id") in (None, "") or self._bad(d.get("title")):
            return {}
        total, upd = d.get("totalEpisodes") or 0, d.get("updatedEpisodes") or d.get("totalEpisodes") or 0
        return {"vod_id": "dr:%s" % d["id"], "vod_name": str(d.get("title") or ""),
                "vod_pic": self._fix(d.get("coverUrl")),
                "vod_remarks": ("%s/%s集" % (upd, total)) if total else "短剧"}

    def _page(self, items, pg, total):
        items = [i for i in items if i]
        try:
            total = int(total or 0)
        except Exception:
            total = 0
        return {"list": items or [self._fail()], "page": pg,
                "pagecount": max(1, -(-total // PAGE)) if total else 1,
                "limit": PAGE, "total": total}

    # ---------- 分类列表 ----------
    def categoryContent(self, tid, pg, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        tid = str(tid or "").strip()
        ext = extend if isinstance(extend, dict) else {}
        dl = time.time() + 12
        try:
            if tid.startswith("unc:"):
                sort = "popular" if tid == "unc:popular" else "latest"
                data = self._api("/video/list", {"categoryIds": 3, "sort": sort, "page": pg, "size": PAGE}, dl)
                box = (data or {}).get("videos") or {}
                return self._page([self._vod(v) for v in box.get("items") or []], pg, box.get("total"))
            if tid.startswith("act:"):
                data = self._api("/actress/%s" % tid[4:], {"page": pg, "size": PAGE}, dl)
                det = (data or {}).get("detail") or {}
                box = det.get("videos") or {}
                return self._page([self._vod(v) for v in box.get("items") or []], pg, box.get("total"))
            if tid.startswith("asearch:"):
                data = self._api("/search/multi", {"q": tid[8:], "page": pg, "size": PAGE, "types": "video"}, dl)
                items, total = [], 0
                for tb in (data or {}).get("tabs") or []:
                    if tb.get("type") == "video":
                        items = [self._vod(v) for v in tb.get("items") or []]
                        total = tb.get("total") or 0
                return self._page(items, pg, total)
            if tid.startswith("cat:"):
                cid = tid[4:]
                sub = str(ext.get("cat") or "").strip()
                if sub.isdigit():
                    cid = sub
                sort = ext.get("sort") if ext.get("sort") in ("latest", "popular", "monthly_popular") else "latest"
                data = self._api("/video/list", {"categoryIds": cid, "sort": sort, "page": pg, "size": PAGE}, dl)
                box = (data or {}).get("videos") or {}
                return self._page([self._vod(v) for v in box.get("items") or []], pg, box.get("total"))
            if tid in ("short", "pmv"):
                sort = ext.get("sort") if ext.get("sort") in ("latest", "popular", "monthly_popular") else "latest"
                data = self._api("/short-video/list",
                                 {"categoryIds": 58 if tid == "pmv" else 43, "sort": sort,
                                  "page": pg, "size": PAGE}, dl)
                box = (data or {}).get("shortVideos") or {}
                return self._page([self._vod_short(v) for v in box.get("items") or []], pg, box.get("total"))
            if tid == "drama":
                sort = ext.get("sort") if ext.get("sort") in ("latest", "popular", "favorite", "score") else "latest"
                data = self._api("/drama/list", {"page": pg, "size": PAGE, "sort": sort}, dl)
                box = (data or {}).get("dramas") or {}
                return self._page([self._vod_drama(d) for d in box.get("items") or []], pg, box.get("total"))
            if tid == "actress":
                sort = ext.get("sort") if ext.get("sort") in ("popularity", "workCount", "newest") else "popularity"
                data = self._api("/actress/library", {"page": pg, "size": PAGE, "sort": sort}, dl)
                box = (data or {}).get("items") or {}
                return self._page([self._vod_actress(a) for a in box.get("items") or []], pg, box.get("total"))
            if tid == "rank":
                path = "/actress/ranking/newcomer" if ext.get("rank") == "newcomer" else "/actress/ranking/hot"
                data = self._api(path, {"page": pg, "size": PAGE}, dl)
                box = (data or {}).get("items") or {}
                return self._page([self._vod_actress(a) for a in box.get("items") or []], pg, box.get("total"))
        except Exception:
            pass
        return self._page([], pg, 0)

    # ---------- 详情 ----------
    def detailContent(self, array):
        ids = array if isinstance(array, (list, tuple)) else [array]
        out = []
        for raw in ids:
            for one in str(raw).split("$$$"):
                one = one.strip()
                if not one or one == "fail":
                    continue
                try:
                    v = self._detail(one)
                except Exception:
                    v = None
                out.append(v or {"vod_id": one, "vod_name": "加载失败: 详情取不到",
                                  "vod_pic": "", "vod_remarks": "返回重试"})
        return {"list": out}

    def _ep(self, title, vid):
        name = re.sub(r"[$#\n]", " ", str(title or "").strip())[:70] or ("视频%s" % vid)
        return "%s$%s" % (name, vid)

    def _detail(self, one):
        dl = time.time() + 12
        if one.startswith("ac:"):
            return self._detail_actress(one[3:], dl)
        if one.startswith("dr:"):
            data = self._api("/drama/%s" % urllib.parse.quote(one[3:], safe=""), deadline=dl)
            if not isinstance(data, dict) or data.get("id") in (None, ""):
                return None
            eps = ["第%s集$dr:%s:%s" % (e["episodeNo"], data["id"], e["episodeNo"])
                   for e in (data.get("episodes") or [])
                   if isinstance(e, dict) and e.get("episodeNo") not in (None, "")]
            out = self._vod_drama(data)
            out["vod_content"] = str(data.get("blurb") or "")[:3000]
            if eps:
                out["vod_play_from"], out["vod_play_url"] = "短剧", "#".join(eps)
            return out
        if one.startswith("sv:"):
            data = self._api("/short-video/%s" % urllib.parse.quote(one[3:], safe=""), deadline=dl)
            det = (data or {}).get("detail") if isinstance(data, dict) else None
            if not isinstance(det, dict):
                return None
            out = self._vod_short(det)
            out["vod_play_from"] = "短视频"
            out["vod_play_url"] = "正片$sv:%s" % det["id"]
            return out
        vid = one[2:] if one.startswith("v:") else one
        data = self._cached(("dv", vid), 120,
                             lambda: self._api("/video/%s" % urllib.parse.quote(vid, safe=""), deadline=dl))
        det = (data or {}).get("detail") if isinstance(data, dict) else None
        if not isinstance(det, dict):
            return None
        out = self._vod(det)
        if not out:
            return None
        out["type_name"] = str(det.get("categoryName") or "")
        out["vod_play_from"] = "日本无码"
        out["vod_play_url"] = "正片$%s" % det["id"]
        return out

    def _detail_actress(self, aid, dl):
        qid = urllib.parse.quote(str(aid), safe="")
        data = self._api("/actress/%s" % qid, {"page": 1, "size": 30}, dl)
        det = (data or {}).get("detail") if isinstance(data, dict) else None
        if not isinstance(det, dict):
            return None
        box = det.get("videos") or {}
        vids, page = list(box.get("items") or []), 1
        while box.get("hasMore") and page < 4 and len(vids) < 120 and time.time() < dl:
            page += 1
            more = self._api("/actress/%s" % qid, {"page": page, "size": 30}, dl)
            mdet = (more or {}).get("detail") if isinstance(more, dict) else None
            if not isinstance(mdet, dict):
                break
            box = mdet.get("videos") or {}
            if not box.get("items"):
                break
            vids.extend(box["items"])
        eps = [self._ep(v.get("title") or v.get("code"), v["id"]) for v in vids
               if isinstance(v, dict) and v.get("id") not in (None, "")
               and not self._bad(v.get("title"))]
        info = ["%s: %s" % (lb, det[k]) for lb, k in
                (("生日", "birthday"), ("身高", "height"), ("罩杯", "cupSize"),
                 ("出道", "debutYear"), ("作品数", "workCount"))
                if det.get(k) not in (None, "", 0)]
        out = {"vod_id": "ac:%s" % det["id"],
               "vod_name": str(det.get("nameZh") or det.get("nameJa") or ""),
               "vod_pic": self._fix(det.get("coverUrl") or det.get("avatarUrl") or det.get("sourceImageUrl")),
               "vod_actor": str(det.get("nameZh") or ""),
               "vod_content": ((str(det.get("bio") or "") + "\n\n" + "\n".join(info)).strip())[:3000],
               "vod_remarks": ("%s部作品" % det["workCount"]) if det.get("workCount") else "女优"}
        if eps:
            out["vod_play_from"], out["vod_play_url"] = "女优作品", "#".join(eps)
        return out

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        key = str(key or "").strip()
        if not key:
            return self._page([], pg, 0)
        data = self._api("/search/multi",
                         {"q": key, "page": pg, "size": PAGE, "recommendSize": 8,
                          "types": "video,short_video,drama,actress"},
                         deadline=time.time() + 12)
        conv = {"video": self._vod, "short_video": self._vod_short,
                "drama": self._vod_drama, "actress": self._vod_actress}
        items, total = [], 0
        for t in (data or {}).get("tabs") or []:
            if not isinstance(t, dict) or t.get("type") not in conv:
                continue
            items += [conv[t["type"]](v) for v in t.get("items") or []]
            if t["type"] == "video":
                total = t.get("total") or 0
        return self._page(items, pg, total or len(items))

    # ---------- 播放 ----------
    def playerContent(self, flag, id, vipFlags=None):
        raw = str(id or "").strip()
        header = {"User-Agent": UA, "Referer": self.host + "/", "Accept": "*/*"}
        url = ""
        for _ in range(2):
            try:
                url = self._resolve(raw)
            except Exception:
                url = ""
            if url:
                break
            time.sleep(0.3)
        if url:
            return {"parse": 0, "url": url, "header": header}
        if raw and raw != "fail":
            return {"parse": 1, "url": self.host + "/video/" + urllib.parse.quote(raw.split(":")[-1], safe=""),
                    "header": header}
        return {"parse": 0, "url": "", "header": {}}

    def _resolve(self, raw):
        dl = time.time() + 10
        if raw.startswith("http"):
            return raw
        if raw.startswith("sv:"):
            data = self._api("/short-video/%s" % urllib.parse.quote(raw[3:], safe=""), deadline=dl)
            det = (data or {}).get("detail") if isinstance(data, dict) else None
            return self._fix(det.get("sourceUrl")) if isinstance(det, dict) else ""
        if raw.startswith("dr:"):
            p = raw.split(":")
            if len(p) >= 3:
                data = self._api("/drama/%s/episodes/%s/play" % (p[1], p[2]), deadline=dl)
                if isinstance(data, dict):
                    return self._fix(data.get("playUrl") or data.get("sourceUrl"))
            return ""
        vid = raw[2:] if raw.startswith("v:") else raw
        data = self._cached(("dv", vid), 120,
                             lambda: self._api("/video/%s" % urllib.parse.quote(vid, safe=""), deadline=dl))
        det = (data or {}).get("detail") if isinstance(data, dict) else None
        return self._fix(det.get("sourceUrl")) if isinstance(det, dict) else ""

    def localProxy(self, param):
        if isinstance(param, str):
            try:
                param = json.loads(param)
            except Exception:
                param = {"url": param}
        if not isinstance(param, dict):
            return [400, "text/plain", "bad param"]
        url = str(param.get("url") or param.get("u") or "").strip()
        if url and not url.startswith("http"):
            try:
                url = base64.urlsafe_b64decode(url + "=" * (-len(url) % 4)).decode("utf-8", "ignore")
            except Exception:
                url = ""
        if not url.startswith("http"):
            return [400, "text/plain", "no url"]
        txt = self._get(url.replace(self.host, "", 1) if url.startswith(self.host) else url,
                        deadline=time.time() + 10) if url.startswith(self.host) else None
        if txt is None:
            return [502, "text/plain", "upstream error"]
        return [200, "application/vnd.apple.mpegurl", txt]

    def getDependence(self):
        return []

    def action(self, action):
        return ""
