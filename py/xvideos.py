import base64
import zlib
# -*- coding: utf-8 -*-
# XVideos 源升级版（2026-12-15 按截图规格重写，OK影视/Py影视/碎光 type=3）
# 与旧版（109行）差异，均为实测确认：
#   分类：旧版 8 个写死、6 个是关键词搜索冒充；新版首页导航动态取 38 个真分类
#         /c/<Name>-<id>（中文名），取不到用内置兜底表；Teen-13、家庭乱搞剔除不进壳。
#   热门：旧版 /best/<pg> 实测 0 条（重定向月份页 + picture 卡片解析不到）；
#         新版走 /best/<YYYY-MM>（默认上一个完整月份），翻页偏移 0 起，
#         卡片兼容 picture/data-srcset 写法。
#   vod_id 只存 eid（/video.<eid>/video 打开，站方自动跳 canonical），
#         换域名收藏/历史不失效；旧版相对路径 vod_id 仍兼容解析。
#   搜索 /?k=<词>&p=<n>（n 0 起）；分类翻页 0 起（第1页无后缀）；最新 /new/<pg> 1 起。
#   详情三档直链做三条线路（HLS/高清/标清），playerContent 按 flag 优先、逐个回退。
# 手机优化：移动 UA（Redmi Turbo 3）、单请求 5 秒、12 秒总时限、失败显示
#   「加载失败: 原因」不空白、只缓存成功结果失败不缓存、base.spider 三级导入兜底、
#   无 requests 降级 urllib、强制 gzip 防 brotli 解码问题、extend 可注入镜像域名。
# 未成年相关分类与标题一律过滤（含 step/student 系列）。
import datetime
import gzip
import html as _html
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

# 未成年相关噱头一律过滤（分类名/标题/slug 都查）
BAD = re.compile(
    r"萝莉|幼女|未成年|少女|学生|女子高生|スク水|义姐|义妹|继母|继父|继姐|继妹"
    r"|loli|lolita|teen|preteen|underage|jailbait|schoolgirl|school girl"
    r"|young girl|child|student"
    r"|stepmom|stepsister|stepbrother|stepdad|stepmother|stepfather"
    r"|stepdaughter|stepson|step sister|step mom|step brother|\bstep\b",
    re.I)
# 分类黑名单（slug 小写）：Teen 未成年营销、家庭乱搞乱伦类不进壳
BAD_CATS = {"teen", "fucked_up_family"}


class Spider(BaseSpider):
    HOSTS = ["https://www.xvideos.com", "https://xvideos.com"]
    UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
    # 兜底分类表（2026-12-15 首页导航实测 38 个，剔 Teen/家庭乱搞剩 36）
    FALLBACK_CATS = [
        ("Arab-159", "阿拉伯"), ("Mature-38", "成熟"),
        ("Cuckold-237", "出轨背叛"), ("Femdom-235", "调教"),
        ("Anal-12", "肛交"), ("Brunette-25", "褐发"),
        ("Black_Woman-30", "黑人"), ("Redhead-31", "红发"),
        ("Blonde-20", "金发"), ("Big_Cock-34", "巨屌"),
        ("Big_Tits-23", "巨乳"), ("Big_Ass-24", "巨臀"),
        ("Blowjob-15", "口交"), ("Latina-16", "拉丁裔"),
        ("Milf-19", "辣妈"), ("Gapes-167", "裂开"),
        ("Ass-14", "美臀"), ("Lesbian-26", "女同"),
        ("bbw-51", "胖女"), ("Squirting-56", "喷出"),
        ("Fisting-165", "拳交"), ("Gangbang-69", "群交"),
        ("Cumshot-18", "射颜"), ("Cam_Porn-58", "摄像头"),
        ("Bi_Sexual-62", "双性恋"), ("Stockings-28", "丝袜"),
        ("Oiled-22", "涂油"), ("Lingerie-83", "性感内衣"),
        ("Asian_Woman-32", "亚洲"), ("Amateur-65", "业余"),
        ("Interracial-27", "异族"), ("Indian-89", "印度"),
        ("Creampie-40", "中出"), ("Solo_and_Masturbation-33", "自慰"),
        ("AI-239", "AI"), ("ASMR-229", "ASMR"),
    ]
    # 旧版 tid 兼容（老收藏/历史）
    LEGACY = {"milf": "c:Milf-19", "amateur": "c:Amateur-65",
              "lesbian": "c:Lesbian-26", "anal": "c:Anal-12",
              "japanese": "search:japanese", "chinese": "search:chinese"}

    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.hosts = list(self.HOSTS)
        self.host = self.hosts[0]
        self._sess = None
        if requests is not None:
            try:
                self._sess = requests.Session()
            except Exception:
                self._sess = None
        self._cache = {}       # path -> (时间戳, 正文)，只存成功结果
        self._play_cache = {}  # eid -> (时间戳, {线路: 直链})
        self._cats = None      # 动态分类缓存
        self._best_month = ""  # 热门月份缓存
        self._deadline = 0

    def init(self, extend=""):
        # extend 宽容解析：裸域名/裸 URL/JSON 字符串/dict 都认
        host = ""
        if isinstance(extend, dict):
            host = str(extend.get("host") or "")
        elif isinstance(extend, str) and extend.strip():
            s = extend.strip()
            if s.startswith("{"):
                try:
                    import json
                    host = str(json.loads(s).get("host") or "")
                except Exception:
                    host = ""
            else:
                host = s
        if host:
            if not host.startswith("http"):
                host = "https://" + host
            host = host.rstrip("/")
            if host not in self.hosts:
                self.hosts.insert(0, host)
            self.host = host
        return None

    def getName(self):
        return "XVideos"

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

    # ---- 请求层: 单请求5秒, 总时限12秒, 域名切换, 失败不缓存 ----
    def _begin(self):
        self._deadline = time.time() + 12

    def _get(self, path):
        if path.startswith("http"):
            u = urllib.parse.urlparse(path)
            path = u.path + (("?" + u.query) if u.query else "")
        if not path.startswith("/"):
            path = "/" + path
        hit = self._cache.get(path)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        headers = {"User-Agent": self.UA,
                   "Accept": "text/html,application/xhtml+xml",
                   "Accept-Language": "zh-CN,zh;q=0.9",
                   "Accept-Encoding": "gzip, deflate",
                   "Referer": self.host + "/"}
        last_err = "未知错误"
        for host in self.hosts:
            for _ in range(2):
                remain = self._deadline - time.time()
                if remain <= 0:
                    raise TimeoutError("超过12秒总时限: " + last_err)
                url = host + path
                try:
                    if self._sess is not None:
                        r = self._sess.get(url, headers=headers,
                                           timeout=min(5, remain),
                                           verify=False)
                        status, body = r.status_code, r.content
                    else:
                        req = urllib.request.Request(url, headers=headers)
                        ctx = ssl._create_unverified_context()
                        with urllib.request.urlopen(
                                req, timeout=min(5, remain),
                                context=ctx) as resp:
                            status, body = resp.status, resp.read()
                            if resp.headers.get("Content-Encoding") == "gzip":
                                body = gzip.decompress(body)
                    text = _html.unescape(body.decode("utf-8", "ignore"))
                    # 正文校验防挑战页/错误页冒充成功
                    if status == 200 and len(text) > 2000 and (
                            "/video." in text or "og:title" in text
                            or "xvideos" in text.lower()):
                        self.host = host
                        if len(self._cache) >= 30:
                            self._cache.pop(next(iter(self._cache)), None)
                        self._cache[path] = (time.time(), text)
                        return text
                    last_err = "HTTP %s" % status
                    break  # 状态码问题重试无用，换下一个域名
                except Exception as e:
                    last_err = "%s: %s" % (type(e).__name__, e)
        raise RuntimeError(last_err)

    def _err_list(self, err):
        return [{"vod_id": "error",
                 "vod_name": "加载失败: " + str(err)[:80],
                 "vod_pic": "", "vod_remarks": "点返回重试"}]

    # ---- 分类: 动态取 + 兜底 ----
    def _parse_cats(self, text):
        out, seen = [], set()
        for m in re.finditer(r'<a[^>]+href="/c/([^"/]+)"[^>]*>(.*?)</a>',
                             text, re.S):
            slug = m.group(1)
            name = re.sub(r"<[^>]+>", "", m.group(2)).strip()
            base = re.sub(r"-\d+$", "", slug).lower()
            if slug in seen or base in BAD_CATS:
                continue
            if not name or len(name) > 20 or BAD.search(name) \
                    or BAD.search(slug):
                continue
            seen.add(slug)
            out.append((slug, name))
        return out

    def _classes(self, home_text=None):
        cats = self._cats
        if cats is None and home_text:
            dyn = self._parse_cats(home_text)
            # 动态取到足够多才采信，否则兜底表
            cats = dyn if len(dyn) >= 20 else list(self.FALLBACK_CATS)
            self._cats = cats
        if cats is None:
            cats = list(self.FALLBACK_CATS)
        cls = [{"type_id": "new", "type_name": "最新"},
               {"type_id": "best", "type_name": "热门"}]
        cls += [{"type_id": "c:" + slug, "type_name": name}
                for slug, name in cats]
        return cls

    # ---- 列表卡片: 兼容普通 img/data-src 与热门 picture/data-srcset ----
    def _cards(self, text, limit=0):
        out, seen = [], set()
        anchors = list(re.finditer(
            r'href="(?:https?://[^"/]+)?/video\.([A-Za-z0-9]+)/[^"]*"', text))
        for i, m in enumerate(anchors):
            eid = m.group(1)
            if eid in seen:
                continue
            # 块边界取下一个不同 eid 的锚点：同片标题锚点与封面锚点同 eid，
            # 按下一个锚点截断会把标题切掉（普通卡片只出 1 条的坑）
            end = m.start() + 2500
            for nxt in anchors[i + 1:]:
                if nxt.group(1) != eid:
                    end = nxt.start()
                    break
            block = text[m.start():min(end, m.start() + 2500)]
            name = ""
            for pat in (r'<p class="title"><a[^>]*title="([^"]*)"',
                        r'<div class="title" title="([^"]*)"',
                        r'<a[^>]*title="([^"]*)"',
                        r'<img[^>]*alt="([^"]*)"'):
                mm = re.search(pat, block, re.S)
                if mm and mm.group(1).strip():
                    name = re.sub(r"<[^>]+>", "", mm.group(1)).strip()
                    break
            if not name:
                continue
            # 时长常缀在标题尾巴里（<span class=duration> 已被去标签粘连时不处理）
            if BAD.search(name):
                continue
            pic = ""
            for pat in (r'data-src="(https?://[^"]+\.(?:jpg|jpeg|png)[^"]*)"',
                        r'data-srcset="(https?://[^"\s]+\.(?:jpg|jpeg|png)[^"\s]*)"',
                        r'<img[^>]*src="(https?://[^"]+\.(?:jpg|jpeg|png)[^"]*)"'):
                mm = re.search(pat, block)
                if mm and "blank.gif" not in mm.group(1) \
                        and "lightbox-blank" not in mm.group(1):
                    pic = mm.group(1)
                    break
            dur = re.search(r'class="duration">\s*([^<]+)<', block)
            hd = re.search(r'video-hd-mark">\s*([^<]+)<', block)
            remarks = " ".join(x.group(1).strip()
                               for x in (dur, hd) if x)
            seen.add(eid)
            out.append({"vod_id": eid, "vod_name": name,
                        "vod_pic": pic, "vod_remarks": remarks})
            if limit and len(out) >= limit:
                break
        return out

    def homeContent(self, filter=None):
        # 首页带列表（list 为空时碎光首页看着就是没内容）
        self._begin()
        try:
            text = self._get("/")
            lst = self._cards(text, limit=30)
            if not lst:
                lst = self._err_list("首页无视频（站点可能改版）")
            return {"class": self._classes(text), "filters": {},
                    "list": lst}
        except Exception as e:
            return {"class": self._classes(), "filters": {},
                    "list": self._err_list(e)}

    def homeVideoContent(self):
        # 与 homeContent 共用缓存，不重复抓站
        self._begin()
        try:
            lst = self._cards(self._get("/"), limit=30)
            return {"list": lst or self._err_list("首页无视频")}
        except Exception as e:
            return {"list": self._err_list(e)}

    def _best_path(self, pg):
        # 热门月份页，翻页 0 起；月份默认上一个完整月份，实测不对再探 /best
        month = self._best_month
        if not month:
            today = datetime.date.today()
            prev = today.replace(day=1) - datetime.timedelta(days=1)
            month = prev.strftime("%Y-%m")
        suffix = "" if pg <= 1 else "/%d" % (pg - 1)
        return "/best/%s%s" % (month, suffix), month

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        self._begin()
        tid = str(tid)
        tid = self.LEGACY.get(tid, tid)
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        try:
            if tid == "new":
                path = "/new/%d" % pg  # 最新翻页 1 起
                lst = self._cards(self._get(path))
            elif tid == "best":
                path, month = self._best_path(pg)
                lst = self._cards(self._get(path))
                if not lst and not self._best_month:
                    # 计算月份不对：探 /best 拿站方月份再试
                    probe = self._get("/best")
                    mm = re.search(r"/best/(\d{4}-\d{2})", probe)
                    if mm and mm.group(1) != month:
                        self._best_month = mm.group(1)
                        path, _ = self._best_path(pg)
                        lst = self._cards(self._get(path))
                    elif mm:
                        self._best_month = month
                        lst = self._cards(probe) if pg <= 1 else lst
                elif lst:
                    self._best_month = month
            elif tid.startswith("c:"):
                slug = tid[2:]
                if re.sub(r"-\d+$", "", slug).lower() in BAD_CATS \
                        or BAD.search(slug):
                    raise RuntimeError("该分类已过滤")
                # 分类翻页 0 起：第1页无后缀，第2页 /1
                path = "/c/" + slug + ("" if pg <= 1 else "/%d" % (pg - 1))
                lst = self._cards(self._get(path))
            elif tid.startswith("search:"):
                path = "/?k=%s&p=%d" % (
                    urllib.parse.quote(tid[7:]), pg - 1)
                lst = self._cards(self._get(path))
            else:
                raise RuntimeError("未知分类: " + tid)
            if not lst:
                raise RuntimeError("分类无视频（站点可能改版）")
            return {"list": lst, "page": pg, "pagecount": pg + 1,
                    "limit": len(lst), "total": 999999}
        except Exception as e:
            return {"list": self._err_list(e), "page": pg,
                    "pagecount": pg, "limit": 1, "total": 1}

    def _eid(self, ids):
        # vod_id 只存 eid；兼容旧版相对路径 / 完整 URL
        if isinstance(ids, (list, tuple)):
            s = str(ids[0]) if ids else ""
        else:
            s = str(ids or "")
        s = s.strip()
        m = re.search(r"/video\.([A-Za-z0-9]+)/", s)
        if m:
            return m.group(1)
        return s.strip("/")

    def _detail_urls(self, text):
        urls = {}
        for flag, pat in (
                ("HLS", r"setVideoHLS\(['\"]([^'\"]+)"),
                ("高清", r"setVideoUrlHigh\(['\"]([^'\"]+)"),
                ("标清", r"setVideoUrlLow\(['\"]([^'\"]+)")):
            m = re.search(pat, text)
            if m and m.group(1).startswith("http"):
                urls[flag] = m.group(1).replace("\\/", "/")
        return urls

    def detailContent(self, ids):
        self._begin()
        eid = self._eid(ids)
        if not eid or eid == "error":
            return {"list": [{"vod_id": "error",
                              "vod_name": "加载失败: 无效视频 id",
                              "vod_pic": "", "vod_play_from": "HLS",
                              "vod_play_url": "", "vod_content": "",
                              "vod_remarks": ""}]}
        try:
            text = self._get("/video.%s/video" % eid)
            m = re.search(r'property="og:title" content="([^"]*)"', text) \
                or re.search(r"<title>(.*?)</title>", text, re.S)
            name = m.group(1).strip() if m else eid
            name = re.sub(r"\s*-\s*XVIDEOS\.COM\s*$", "", name)
            p = re.search(r'property="og:image" content="([^"]*)"', text)
            urls = self._detail_urls(text)
            if urls:
                self._play_cache[eid] = (time.time(), urls)
            flags = [f for f in ("HLS", "高清", "标清") if f in urls] \
                or ["HLS"]
            vod = {"vod_id": eid, "vod_name": name,
                   "vod_pic": p.group(1) if p else "",
                   "vod_play_from": "$$$".join(flags),
                   "vod_play_url": "$$$".join("播放$" + eid for _ in flags),
                   "vod_content": "",
                   "vod_remarks": "" if urls else "未解出直链，点播放交壳嗅探"}
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": eid,
                              "vod_name": "加载失败: " + str(e)[:80],
                              "vod_pic": "", "vod_play_from": "HLS",
                              "vod_play_url": "重试$" + eid,
                              "vod_content": "",
                              "vod_remarks": "点播放重试"}]}

    def searchContent(self, key, quick=False, pg="1"):
        self._begin()
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        try:
            # 搜索翻页 0 起
            path = "/?k=%s&p=%d" % (urllib.parse.quote(str(key)), pg - 1)
            lst = self._cards(self._get(path))
            if not lst:
                return {"list": [{"vod_id": "error",
                                  "vod_name": "无搜索结果: " + str(key),
                                  "vod_pic": "", "vod_remarks": ""}],
                        "page": pg, "pagecount": pg, "limit": 1,
                        "total": 1}
            return {"list": lst, "page": pg, "pagecount": pg + 1,
                    "limit": len(lst), "total": 999999}
        except Exception as e:
            return {"list": self._err_list(e), "page": pg,
                    "pagecount": pg, "limit": 1, "total": 1}

    def playerContent(self, flag, ids, vipFlags=None):
        self._begin()
        header = {"User-Agent": self.UA, "Referer": self.host + "/"}
        raw = str(ids[0]) if isinstance(ids, (list, tuple)) and ids \
            else str(ids or "")
        if re.search(r"\.(m3u8|mp4)(\?|$)", raw):
            return {"parse": 0, "jx": 0, "url": raw, "header": header,
                    "format": "application/x-mpegURL"}
        eid = self._eid(ids)
        urls = {}
        hit = self._play_cache.get(eid)
        if hit and time.time() - hit[0] < 600:
            urls = hit[1]
        else:
            try:
                urls = self._detail_urls(
                    self._get("/video.%s/video" % eid))
                if urls:
                    self._play_cache[eid] = (time.time(), urls)
            except Exception as e:
                return {"parse": 0, "jx": 0, "url": "", "header": header,
                        "msg": "加载失败: " + str(e)[:80]}
        # 按 flag 线路优先，逐个回退
        order = [flag] + [f for f in ("HLS", "高清", "标清") if f != flag]
        for f in order:
            if urls.get(f):
                return {"parse": 0, "jx": 0, "url": urls[f],
                        "header": header,
                        "format": "application/x-mpegURL"}
        # 页面拿到但解不出直链：交壳嗅探详情页，不空白
        return {"parse": 1, "jx": 0,
                "url": "%s/video.%s/video" % (self.host, eid),
                "header": header, "msg": "未解出直链，交壳嗅探"}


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
            return {"class": snap.get("class", []), "filters": snap.get("filters", {}), "list": snap.get("list", [])}
        except Exception:
            return super().homeContent(filter)
