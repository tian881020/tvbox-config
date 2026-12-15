import base64
import zlib
# -*- coding: utf-8 -*-
# Eporner 成人站源，OK影视/Py影视 type=3（2026-12-15 实测）
# 36 分类中文名白名单（teens/step/students 等未成年相关分类不进壳）
# 筛选三件套：排序 + 画质 + 时长；列表 59 条/页；播放 HLS 自适应 + 各清晰度 mp4
# 域名轮换时改 HOST，或在配置 extend 里传新域名
import html as _html
import json
import re
import urllib.parse
import urllib.request
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as _Base
except Exception:
    class _Base(object):
        pass


class Spider(_Base):
    HOST = "https://www.eporner.com"
    NAME = "Eporner"
    UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    TIMEOUT = 8
    # 未成年相关噱头一律过滤（分类白名单之外，标题/链接再滤一遍）
    BAD = ("萝莉", "幼女", "未成年", "loli", "lolita", "teen", "underage",
           "schoolgirl", "school girl", "young girl", "child", "preteen",
           "jailbait", "stepmom", "stepsister", "step mom", "step sister",
           "stepdad", "stepbrother", "stepson", "stepdaughter")
    CATS = [
        ("all", "全部"), ("4k-porn", "4K"), ("hd-1080p", "1080p高清"),
        ("amateur", "素人"), ("japanese", "日本"), ("asian", "亚洲"),
        ("milf", "熟女"), ("massage", "按摩"), ("mature", "成熟"),
        ("lesbians", "女同"), ("anal", "肛交"), ("big-tits", "巨乳"),
        ("big-ass", "美臀"), ("creampie", "内射"), ("blowjob", "口交"),
        ("hardcore", "硬核"), ("homemade", "自拍"), ("cosplay", "角色扮演"),
        ("hentai", "动漫"), ("ebony", "黑人"), ("latina", "拉丁"),
        ("indian", "印度"), ("blonde", "金发"), ("brunette", "褐发"),
        ("redhead", "红发"), ("bbw", "丰满"), ("threesome", "三人"),
        ("group-sex", "群交"), ("orgy", "派对"), ("pov-porn", "第一视角"),
        ("interracial", "跨种族"), ("lingerie", "内衣"), ("uniform", "制服"),
        ("nurse", "护士"), ("office", "办公室"), ("webcam", "直播秀"),
    ]
    SORTS = [("", "最新"), ("top-weekly", "周榜"), ("top-monthly", "月榜"),
             ("top-rated", "最高评分"), ("most-viewed", "最多观看"),
             ("longest", "最长")]
    QUALITY = [("", "全部画质"), ("720", "720p+"), ("1080", "1080p+"),
               ("2160", "4K")]
    # (值, 名) 值 = 最小分钟-最大分钟，61 = 1h+ 不设上限
    DURATIONS = [("", "全部时长"), ("0-10", "10分钟内"), ("10-20", "10-20分钟"),
                 ("20-30", "20-30分钟"), ("30-61", "30分钟以上")]

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.host = self.HOST
        self._sess = requests.Session() if requests else None

    def init(self, extend=""):
        if extend and isinstance(extend, str) and extend.startswith("http"):
            self.host = extend.rstrip("/")
        return None

    def getName(self):
        return self.NAME

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or ""))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def getDependence(self):
        return []

    def localProxy(self, param):
        return [404, "text/plain", b"", {}]

    def action(self, action=""):
        return ""

    def _bad(self, s):
        s = (s or "").lower()
        return any(b in s for b in self.BAD)

    def _headers(self, referer=None):
        return {"User-Agent": self.UA,
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": referer or (self.host + "/")}

    def _get(self, path, referer=None):
        url = path if path.startswith("http") else self.host + path
        last = None
        # 年龄验证墙按出口 IP 国家触发，遇墙换新连接重试几次
        for _ in range(4):
            try:
                if requests is not None:
                    r = requests.get(url, headers=self._headers(referer),
                                     timeout=self.TIMEOUT, verify=False)
                    text = _html.unescape(r.text)
                else:
                    req = urllib.request.Request(
                        url, headers=self._headers(referer))
                    with urllib.request.urlopen(
                            req, timeout=self.TIMEOUT) as resp:
                        text = _html.unescape(
                            resp.read().decode("utf-8", "ignore"))
                if "agegate" not in text:
                    return text
                last = text
            except Exception as e:
                last = e
        if isinstance(last, str):
            return last
        raise last

    def _filters(self):
        def grp(key, name, opts):
            return {"key": key, "name": name,
                    "value": [{"n": n, "v": v} for v, n in opts]}
        one = [grp("sort", "排序", self.SORTS),
               grp("quality", "画质", self.QUALITY),
               grp("duration", "时长", self.DURATIONS)]
        return {tid: one for tid, _ in self.CATS}

    def _cards(self, text):
        out, seen = [], set()
        pat = re.compile(
            r'href="/video-([A-Za-z0-9]+)/([^"]*)"[^>]*>\s*<img[^>]+src="([^"]+)"'
            r'[^>]+alt="([^"]*)"', re.S)
        # 时长/评分/观看数在卡片 mbstats 里，按 vid 顺序另行抓取对齐
        stats = re.findall(
            r'class="mbtim" title="Duration">([^<]*)</span>'
            r'(?:<span class="mbrate" title="Rating">([^<]*)</span>)?'
            r'(?:<span class="mbvie" title="Views">([^<]*)</span>)?', text)
        quals = re.findall(r'mvhdico" title="Quality"><span>([^<]*)</span>', text)
        for i, (vid, slug, pic, name) in enumerate(pat.findall(text)):
            if vid in seen or self._bad(name) or self._bad(slug):
                continue
            seen.add(vid)
            if pic.startswith("//"):
                pic = "https:" + pic
            pic = pic.replace("_240.jpg", "_360.jpg")
            remarks = ""
            if i < len(stats):
                dur, rate, views = stats[i]
                bits = [b for b in (dur, rate, views) if b]
                remarks = " · ".join(bits)
            if i < len(quals) and quals[i]:
                remarks = (quals[i] + " " + remarks).strip()
            out.append({"vod_id": vid, "vod_name": name.strip(),
                        "vod_pic": pic, "vod_remarks": remarks})
        return out

    def homeVideoContent(self):
        try:
            r = super().homeVideoContent()
            if r and r.get("list"):
                return r
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            tid = snap["class"][0]["type_id"]
            c = self.categoryContent(tid, 1, False, {})
            return {"list": c.get("list", [])}
        except Exception:
            return {"list": snap.get("list", [])}

    def homeContent(self, filter=None):
        lst = []
        try:
            lst = self._cards(self._get("/cat/all/SORT-top-weekly/"))
        except Exception:
            pass
        return {"class": [{"type_id": k, "type_name": v} for k, v in self.CATS],
                "filters": self._filters(), "list": lst}

    def homeVideoContent(self):
        return {"list": snap.get("list", [])}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        ext = extend if isinstance(extend, dict) else {}
        if isinstance(extend, str) and extend.startswith("{"):
            try:
                ext = json.loads(extend)
            except Exception:
                ext = {}
        sort = str(ext.get("sort") or "")
        path = "/cat/%s/" % (tid or "all")
        if sort:
            path += "SORT-%s/" % sort
        if pg > 1:
            path += "%d/" % pg
        params = {}
        if ext.get("quality"):
            params["quality"] = str(ext["quality"])
        dur = str(ext.get("duration") or "")
        if "-" in dur:
            lo, hi = dur.split("-", 1)
            params["duration_min_minutes"] = lo
            params["duration_max_minutes"] = hi
        if params:
            path += "?" + urllib.parse.urlencode(params)
        lst = []
        try:
            lst = self._cards(self._get(path))
        except Exception:
            pass
        return {"page": pg, "pagecount": pg + 1 if lst else pg,
                "limit": 59, "total": 999999, "list": lst}

    # 站内标签是英文，常用中文词映射后搜
    ZH2EN = {"熟女": "milf", "日本": "japanese", "亚洲": "asian",
             "国产": "chinese", "素人": "amateur", "按摩": "massage",
             "巨乳": "big tits", "美臀": "big ass", "女同": "lesbian",
             "肛交": "anal", "内射": "creampie", "口交": "blowjob",
             "自拍": "homemade", "动漫": "hentai", "黑人": "ebony",
             "拉丁": "latina", "金发": "blonde", "制服": "uniform",
             "护士": "nurse", "内衣": "lingerie", "三人": "threesome",
             "人妻": "wife", "成熟": "mature", "丰满": "bbw"}

    def searchContent(self, key, quick=False, pg="1"):
        for zh, en in self.ZH2EN.items():
            key = (key or "").replace(zh, en)
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        lst, total, pages = [], 0, pg
        try:
            q = urllib.parse.urlencode({
                "query": key or "all", "per_page": 59, "page": pg,
                "thumbsize": "big", "order": "latest", "gay": 0, "lq": 0,
                "format": "json"})
            data = json.loads(self._get("/api/v2/video/search/?" + q))
            total = int(data.get("total_count") or 0)
            pages = int(data.get("total_pages") or pg)
            for v in data.get("videos") or []:
                name = v.get("title") or ""
                if self._bad(name) or self._bad(v.get("keywords")):
                    continue
                pic = ((v.get("default_thumb") or {}).get("src") or "")
                remarks = " · ".join(str(x) for x in (
                    v.get("length_min"), v.get("rate"), v.get("views")) if x)
                lst.append({"vod_id": v.get("id") or "",
                            "vod_name": name.strip(), "vod_pic": pic,
                            "vod_remarks": remarks})
        except Exception:
            pass
        return {"page": pg, "pagecount": pages, "limit": 59,
                "total": total, "list": lst}

    @staticmethod
    def _hash36(h):
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"

        def b36(n):
            s = ""
            while n:
                s = digits[n % 36] + s
                n //= 36
            return s or "0"
        return "".join(b36(int(h[i:i + 8], 16)) for i in range(0, 32, 8))

    def _sources(self, vid):
        """embed 页取 hash -> /xhr/video/ 取 HLS + 各清晰度 mp4。"""
        page = self._get("/embed/%s/" % vid)
        m = re.search(r"player\.hash = '([0-9a-f]{32})'", page)
        if not m:
            return page, [], []
        q = urllib.parse.urlencode({
            "hash": self._hash36(m.group(1)), "domain": "www.eporner.com",
            "pixelRatio": 2, "playerWidth": 800, "playerHeight": 450,
            "embed": "true", "supportedFormats": "hls,mp4"})
        data = json.loads(self._get(
            "/xhr/video/%s?%s" % (vid, q),
            referer=self.host + "/embed/%s/" % vid))
        sources = data.get("sources") or {}
        hls = []
        for item in (sources.get("hls") or {}).values():
            if item.get("src"):
                hls.append(("自适应", item["src"]))
        mp4 = []
        for label, item in (sources.get("mp4") or {}).items():
            if item.get("src"):
                mp4.append((item.get("labelShort") or label, item["src"]))
        mp4.sort(key=lambda x: -int(re.sub(r"\D", "", x[0]) or 0))
        return page, hls, mp4

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = vid.strip()
        name, pic, content = vid, "", ""
        play_from, play_url = [], []
        try:
            page, hls, mp4 = self._sources(vid)
            m = re.search(r'property="og:title" content="([^"]+)"', page)
            if m:
                name = m.group(1)
            m = re.search(r'player\.poster = \'([^\']+)\'', page)
            if m:
                pic = m.group(1)
            m = re.search(r'"description":\s*"([^"]*)"', page)
            if m:
                content = m.group(1)
            if hls:
                play_from.append("HLS")
                play_url.append("#".join("%s$%s" % e for e in hls))
            if mp4:
                play_from.append("MP4")
                play_url.append("#".join("%s$%s" % e for e in mp4))
        except Exception:
            pass
        vod = {"vod_id": vid, "vod_name": name, "vod_pic": pic,
               "vod_content": content,
               "vod_play_from": "$$$".join(play_from),
               "vod_play_url": "$$$".join(play_url)}
        return {"list": [vod]}

    def playerContent(self, flag, ids, vipFlags=None):
        if isinstance(ids, (list, tuple)):
            url = str(ids[0]) if ids else ""
        else:
            url = str(ids or "")
        fmt = "application/x-mpegURL" if ".m3u8" in url else ""
        return {"parse": 0 if url.startswith("http") else 1, "jx": 0,
                "url": url, "format": fmt,
                "header": {"User-Agent": self.UA,
                           "Referer": self.host + "/"}}


# ---- 首屏快照：栏目秒出，后台预热首页列表 ----
_SNAP_B64 = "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"
_OrigSpider = Spider


class Spider(_OrigSpider):
    def homeVideoContent(self):
        try:
            r = super().homeVideoContent()
            if r and r.get("list"):
                return r
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            tid = snap["class"][0]["type_id"]
            c = self.categoryContent(tid, 1, False, {})
            return {"list": c.get("list", [])}
        except Exception:
            return {"list": snap.get("list", [])}

    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            return {"class": snap.get("class", []), "filters": snap.get("filters", {}), "list": snap.get("list", [])}
        except Exception:
            return super().homeContent(filter)
