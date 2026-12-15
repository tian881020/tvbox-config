import base64
import zlib
# -*- coding: utf-8 -*-
# RedTube 源（2026-12-15 实测新写，OK影视/Py影视/碎光 type=3）
# 站点形态：官方开放 JSON API + embed 页播放定义，游客免费。
#   分类 api.redtube.com/?data=redtube.Categories.getCategoriesList&output=json
#        （实测 111 个，含测试垃圾分类，源里过滤）
#   列表/搜索 ...redtube.Videos.searchVideos&output=json
#        参数 search/category/page/ordering(newest|mostviewed|rating)
#        实测：ordering 只对 search 生效，category 恒最新；
#        故分类页排序筛选走 category+search=<分类名>+ordering 组合。
#        每页 20 条，count 为总数真值。
#   详情 ...redtube.Videos.getVideoById&output=json&video_id=<id>
#        （含 tags/duration/views/rating/publish_date，无分类字段）
#   播放 embed.redtube.com/?id=<id> 页内 mediaDefinitions 两项
#        /media/hls?s=... 与 /media/mp4?s=... 再请求一次返回各清晰度直链 JSON。
#        签名约 2 小时有效，详情顺手取并缓存 10 分钟，点播放免二次请求。
#   相关推荐：按详情首个标签 searchVideos 取 20 条做第二条线路。
# 手机优化：移动 UA（Redmi Turbo 3）、单请求 5 秒、12 秒总时限、失败显示
#   「加载失败: 原因」不空白、只缓存成功失败不缓存、base.spider 三级导入兜底、
#   无 requests 降级 urllib、强制 gzip 防 brotli、extend 可注入镜像域名、域名自动切换。
# 未成年相关分类/标题一律过滤；Teens/Step Fantasy 不进壳。
import gzip
import html as _html
import json
import re
import ssl
import time
import urllib.parse
import urllib.request

try:
    import requests
except Exception:
    requests = None

try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        import sys
        sys.path.append("..")
        from base.spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            def getProxyUrl(self):
                return ""

BAD = re.compile(
    r"萝莉|幼女|未成年|少女|学生|女子高生|スク水|义姐|义妹|继母|继父|继姐|继妹"
    r"|loli|lolita|teen|preteen|underage|jailbait|schoolgirl|school girl"
    r"|young girl|child|student"
    r"|stepmom|stepsister|stepbrother|stepdad|stepmother|stepfather"
    r"|stepdaughter|stepson|step sister|step mom|step brother|\bstep\b",
    re.I)
# 分类黑名单：未成年营销/乱伦 + API 里的测试垃圾分类
BAD_CATS = {"teens", "step fantasy", "test category", "all new categiry",
            "all category new12345", "yes", "sfw", "test prod",
            "animals and pets", "creative content", "culture & society",
            "educational content", "entertainment/comedy",
            "family and parenting", "food and cooking", "gaming",
            "live gaming", "music", "news and commentary",
            "personal branding", "product reviews and unboxings",
            "short vertical content", "storytelling", "vlogs",
            "celebrity", "popular with women", "young and old"}


class Spider(BaseSpider):
    API_HOSTS = ["https://api.redtube.com"]
    EMBED_HOSTS = ["https://embed.redtube.com"]
    UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    SORTS = [("newest", "最新"), ("mostviewed", "最热"), ("rating", "最高评分")]
    CAT_CN = {
        "Big Tits": "巨乳", "Lesbian": "女同", "Blowjob": "口交",
        "Anal": "肛交", "Amateur": "素人", "Asian": "亚洲",
        "Public": "公共场所", "Cumshot": "射颜", "Ebony": "黑人",
        "Group": "群交", "Hentai": "动漫", "Mature": "成熟",
        "Fetish": "恋物", "Japanese": "日本", "Facials": "颜射",
        "MILF": "辣妈", "Latina": "拉丁", "Gangbang": "轮交",
        "Squirting": "喷出", "Interracial": "跨种族",
        "Masturbation": "自慰", "Blonde": "金发", "Creampie": "中出",
        "Double Penetration": "双插", "Lingerie": "内衣", "POV": "第一视角",
        "Redhead": "红发", "Vintage": "复古", "Arab": "阿拉伯",
        "Brazilian": "巴西", "HD": "高清", "Virtual Reality": "VR",
        "Compilation": "合集", "Casting": "试镜",
        "Verified Amateurs": "认证素人", "Indian": "印度", "BBW": "胖女",
        "Romantic": "浪漫", "Massage": "按摩", "Cartoon": "卡通",
        "French": "法国", "Bondage": "捆绑", "Pissing": "尿",
        "Feet": "恋足", "Brunette": "褐发", "German": "德国",
        "Rough": "粗暴", "Big Ass": "美臀", "Funny": "搞笑",
        "Threesome": "三人", "European": "欧洲", "Orgy": "群P",
        "Reality": "真人秀", "College": "大学", "Bukkake": "颜射群",
        "Party": "派对", "Cosplay": "角色扮演", "Webcam": "摄像头",
        "Big Dick": "巨屌", "Female Orgasm": "女高潮", "Toys": "玩具",
        "Solo Male": "男自慰", "Bisexual Male": "双性男",
        "Bisexual": "双性恋", "Cuckold": "出轨", "Fingering": "指交",
        "Fisting": "拳交", "Handjob": "手活", "Muscle": "肌肉",
        "Parody": "恶搞", "Pussy Licking": "舔阴", "Small Tits": "小胸",
        "Solo girl": "单女", "Striptease": "脱衣舞", "Tattoos": "纹身",
        "Erotic": "情色", "Hardcore": "硬核", "Strip": "脱衣",
        "Shemale": "人妖", "Transgender": "变性",
    }
    FALLBACK_CATS = ["MILF", "Amateur", "Asian", "Japanese", "Big Tits",
                     "Big Ass", "Blonde", "Brunette", "Lesbian", "Anal",
                     "Blowjob", "Creampie", "Ebony", "Latina", "Mature",
                     "POV", "Hardcore", "Massage", "Public", "Compilation"]

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.api_hosts = list(self.API_HOSTS)
        self.embed_hosts = list(self.EMBED_HOSTS)
        self._sess = None
        if requests is not None:
            try:
                self._sess = requests.Session()
            except Exception:
                self._sess = None
        self._cache = {}
        self._play_cache = {}
        self._cats = None
        self._deadline = 0

    def init(self, extend=""):
        host = ""
        if isinstance(extend, dict):
            host = str(extend.get("host") or "")
        elif isinstance(extend, str) and extend.strip():
            s = extend.strip()
            if s.startswith("{"):
                try:
                    host = str(json.loads(s).get("host") or "")
                except Exception:
                    host = ""
            else:
                host = s
        if host:
            if not host.startswith("http"):
                host = "https://" + host
            host = host.rstrip("/")
            if host not in self.api_hosts:
                self.api_hosts.insert(0, host)
        return None

    def getName(self):
        return "RedTube"

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))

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

    # ---- 请求层 ----
    def _begin(self):
        self._deadline = time.time() + 12

    def _get(self, hosts, path, referer=""):
        key = hosts[0] + path
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        headers = {"User-Agent": self.UA,
                   "Accept": "application/json,text/html",
                   "Accept-Language": "en-US,en;q=0.9",
                   "Accept-Encoding": "gzip, deflate"}
        if referer:
            headers["Referer"] = referer
        last_err = "未知错误"
        for host in hosts:
            for _ in range(2):
                remain = self._deadline - time.time()
                if remain <= 0:
                    raise TimeoutError("超过12秒总时限: " + last_err)
                url = host + path
                try:
                    if requests is not None:
                        # 不复用 Session：实测带 cookie 复用连接第二请求挂死，
                        # 每次 fresh 请求正常（2026-12-15 本机网络）
                        r = requests.get(url, headers=headers,
                                         timeout=min(5, remain),
                                         verify=False)
                        status, body = r.status_code, r.content
                    else:
                        req = urllib.request.Request(url, headers=headers)
                        ctx = ssl._create_unverified_context()
                        with urllib.request.urlopen(
                                req, timeout=min(5, remain),
                                context=ctx) as resp:
                            status = resp.status
                            body = resp.read()
                            if resp.headers.get("Content-Encoding") == "gzip":
                                body = gzip.decompress(body)
                    if status != 200 or len(body) < 20:
                        last_err = "HTTP %s" % status
                        continue
                    text = body.decode("utf-8", "ignore")
                    self._cache[key] = (time.time(), text)
                    return text
                except Exception as e:
                    last_err = "%s: %s" % (type(e).__name__, str(e)[:80])
        raise RuntimeError(last_err)

    def _api(self, data, params=None):
        # thumbsize=small 把列表响应从 238K 降到 64K（实测），手机加载快很多
        q = {"data": data, "output": "json", "thumbsize": "small"}
        if params:
            q.update(params)
        text = self._get(self.api_hosts, "/?" + urllib.parse.urlencode(q))
        return json.loads(text)

    def _fail_list(self, err):
        return {"page": 1, "pagecount": 1, "limit": 1, "total": 1,
                "list": [{"vod_id": "0", "vod_name": "加载失败: " + str(err)[:60],
                          "vod_pic": "", "vod_remarks": "下拉刷新重试"}]}

    # ---- 分类 ----
    def _categories(self):
        if self._cats:
            return self._cats
        cats = []
        try:
            d = self._api("redtube.Categories.getCategoriesList")
            for c in d.get("categories", []):
                name = str(c.get("category") or "")
                if (not name or name.lower() in BAD_CATS
                        or BAD.search(name)):
                    continue
                cats.append(name)
            if len(cats) < 20:
                cats = []
        except Exception:
            cats = []
        if not cats:
            cats = list(self.FALLBACK_CATS)
        self._cats = cats
        return cats

    def homeContent(self, filter=None):
        self._begin()
        classes = [{"type_id": "sort:" + s, "type_name": n}
                   for s, n in self.SORTS]
        classes += [{"type_id": "cat:" + c,
                     "type_name": self.CAT_CN.get(c, c)}
                    for c in self._categories()]
        sort_filter = [{"key": "sort", "name": "排序",
                        "value": [{"n": n, "v": s} for s, n in self.SORTS]}]
        filters = {c["type_id"]: sort_filter for c in classes
                   if c["type_id"].startswith("cat:")}
        result = {"class": classes, "filters": filters}
        try:
            result["list"] = self._search("", "", "mostviewed", 1)[0]
        except Exception as e:
            result["list"] = self._fail_list(e)["list"]
        return result

    def homeVideoContent(self):
        self._begin()
        try:
            return {"list": self._search("", "", "mostviewed", 1)[0]}
        except Exception as e:
            return {"list": self._fail_list(e)["list"]}

    # ---- 列表 ----
    def _item(self, v):
        title = _html.unescape(str(v.get("title") or "")).strip()
        if not title or BAD.search(title):
            return None
        remarks = str(v.get("duration") or "")
        if v.get("views"):
            try:
                remarks += " · %s观看" % format(int(v["views"]), ",")
            except Exception:
                pass
        if v.get("rating"):
            try:
                remarks += " · %.0f%%" % float(v["rating"])
            except Exception:
                pass
        return {"vod_id": str(v.get("video_id") or ""),
                "vod_name": title.replace("$", " ").replace("#", " "),
                "vod_pic": str(v.get("default_thumb") or v.get("thumb") or ""),
                "vod_remarks": remarks}

    def _search(self, category, keyword, ordering, page):
        params = {"page": page}
        if category:
            params["category"] = category
        if keyword:
            params["search"] = keyword
        if ordering and ordering != "newest":
            params["ordering"] = ordering
            if not keyword:
                # ordering 只对 search 生效（实测），无关键词时用分类名/通用词
                params["search"] = category or "sex"
        d = self._api("redtube.Videos.searchVideos", params)
        items, seen = [], set()
        for entry in d.get("videos", []):
            it = self._item(entry.get("video") or {})
            if it and it["vod_id"] not in seen:
                seen.add(it["vod_id"])
                items.append(it)
        total = int(d.get("count") or len(items))
        return items, total, max(1, (total + 19) // 20)

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        ext = extend if isinstance(extend, dict) else {}
        sort = str(ext.get("sort") or "newest")
        tid = str(tid or "")
        try:
            if tid.startswith("cat:"):
                items, total, pages = self._search(tid[4:], "", sort, page)
            elif tid.startswith("sort:"):
                items, total, pages = self._search("", "", tid[5:], page)
            else:
                items, total, pages = self._search(tid, "", sort, page)
        except Exception as e:
            return self._fail_list(e)
        if not items:
            return self._fail_list("该分类暂无内容(或已被过滤)")
        return {"page": page, "pagecount": pages, "limit": 20,
                "total": total, "list": items}

    def searchContent(self, key, quick=False, pg="1"):
        self._begin()
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        key = str(key or "").strip()
        if not key or BAD.search(key):
            return {"page": page, "pagecount": 1, "limit": 20,
                    "total": 0, "list": []}
        try:
            items, total, pages = self._search("", key, "mostviewed", page)
        except Exception as e:
            return self._fail_list(e)
        return {"page": page, "pagecount": pages, "limit": 20,
                "total": total, "list": items}

    # ---- 播放地址 ----
    def _play_lines(self, vid, want_fmt=None):
        # want_fmt=None 取全部；详情只取 hls（少一次请求），MP4 点播时再取
        hit = self._play_cache.get(vid)
        if hit and time.time() - hit[0] < 600:
            if want_fmt is None or any(
                    k.startswith(want_fmt.upper()) for k in hit[1]):
                return hit[1]
        page = self._get(self.embed_hosts, "/?id=" + vid,
                         referer="https://www.redtube.com/")
        m = re.search(r'"mediaDefinitions":(\[.*?\])\s*,\s*"vcServerUrl"',
                      page, re.S)
        lines = dict(hit[1]) if hit else {}
        if m:
            defs = json.loads(m.group(1).replace("\\/", "/"))
            for d in defs:
                fmt = str(d.get("format") or "")
                if want_fmt and fmt != want_fmt:
                    continue
                path = str(d.get("videoUrl") or "")
                if not path.startswith("/media/"):
                    continue
                try:
                    text = self._get(self.embed_hosts, path,
                                     referer=self.embed_hosts[0] + "/?id=" + vid)
                    arr = json.loads(text)
                except Exception:
                    continue
                for item in arr if isinstance(arr, list) else []:
                    url = str(item.get("videoUrl") or "")
                    quality = str(item.get("quality") or "")
                    if not url.startswith("http"):
                        continue
                    name = ("HLS" if fmt == "hls" else "MP4") + (
                        quality + "p" if quality else "")
                    lines[name] = url
        if lines:
            # 高清优先排序
            def rank(name):
                q = re.search(r"(\d+)p", name)
                return (0 if name.startswith("HLS") else 1,
                        -int(q.group(1)) if q else 0)
            lines = dict(sorted(lines.items(), key=lambda kv: rank(kv[0])))
            self._play_cache[vid] = (time.time(), lines)
        return lines

    # ---- 详情 ----
    def detailContent(self, ids):
        self._begin()
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = re.sub(r"\D", "", vid)
        if not vid:
            return {"list": []}
        try:
            d = self._api("redtube.Videos.getVideoById", {"video_id": vid})
            v = d.get("video") or {}
            if not v:
                raise RuntimeError("视频不存在")
        except Exception as e:
            return {"list": [{"vod_id": vid,
                              "vod_name": "加载失败: " + str(e)[:60],
                              "vod_pic": "", "vod_play_from": "播放",
                              "vod_play_url": "重试$" + vid}]}
        title = _html.unescape(str(v.get("title") or vid))
        tags = [t for t in (v.get("tags") or []) if not BAD.search(str(t))]
        content = []
        if tags:
            content.append("标签: " + ", ".join(tags))
        if v.get("views"):
            content.append("观看: %s 评分: %s%%" % (v["views"],
                                                   v.get("rating", "")))
        play_from, play_url = [], []
        try:
            lines = self._play_lines(vid, want_fmt="hls")
        except Exception:
            lines = {}
        for name in lines:
            play_from.append(name)
            play_url.append("播放$" + vid)
        if play_from:
            play_from.append("MP4")
            play_url.append("播放$" + vid)
        if not play_from:
            play_from, play_url = ["播放"], ["播放$" + vid]
        # 相关推荐：按首个标签搜索做第二条线路（剩余时间够才取，不拖详情）
        if tags and self._deadline - time.time() > 4:
            try:
                rel_items, _, _ = self._search("", tags[0], "mostviewed", 1)
                rel = ["%s$%s" % (it["vod_name"][:40], it["vod_id"])
                       for it in rel_items if it["vod_id"] != vid][:20]
                if rel:
                    play_from.append("相关推荐")
                    play_url.append("#".join(rel))
            except Exception:
                pass
        vod = {
            "vod_id": vid, "vod_name": title,
            "vod_pic": str(v.get("default_thumb") or v.get("thumb") or ""),
            "vod_remarks": str(v.get("duration") or ""),
            "vod_year": str(v.get("publish_date") or "")[:4],
            "vod_area": "",
            "vod_actor": ", ".join(tags[:3]),
            "vod_director": "",
            "vod_content": "\n".join(content),
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        return {"list": [vod]}

    def playerContent(self, flag, ids, vipFlags=None):
        self._begin()
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = re.sub(r"\D", "", vid)
        header = {"User-Agent": self.UA,
                  "Referer": "https://embed.redtube.com/?id=" + vid}
        want = "mp4" if str(flag).upper().startswith("MP4") else "hls"
        try:
            lines = self._play_lines(vid, want_fmt=want)
        except Exception:
            lines = {}
        if lines:
            url = lines.get(str(flag)) or next(
                (u for n, u in lines.items()
                 if n.upper().startswith(want.upper())),
                next(iter(lines.values())))
            fmt = "application/x-mpegURL" if ".m3u8" in url else "video/mp4"
            return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                    "header": header, "format": fmt}
        return {"parse": 1, "jx": 0, "playUrl": "",
                "url": "https://embed.redtube.com/?id=" + vid,
                "header": header, "format": ""}


# ---- 首屏快照：栏目秒出，后台预热首页列表 ----
_SNAP_B64 = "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"
_OrigSpider = Spider


class Spider(_OrigSpider):
    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception:
            pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            return {"class": snap.get("class", []), "filters": snap.get("filters", {}), "list": []}
        except Exception:
            return super().homeContent(filter)
