# -*- coding: utf-8 -*-
"""51吃瓜 TVBox / Py影视 Py 源（自包含单文件，仅标准库）。

站点结构（2027-01-01 实测）：
- Typecho + Mirages 主题，卡片列表 post-card，详情 /archives/<id>/
- 分类 /category/<slug>/，分页 /category/<slug>/<page>/
- 搜索 /search/<关键词>/，分页 /search/<关键词>/<page>/
- 详情页 DPlayer 配置内含 HLS m3u8 直链（带 auth_key，时效链接，
  每次进详情现抓现用，不缓存播放地址）
只访问公开页面，不登录、不绕付费墙。
"""
import html
import re
import ssl
import urllib.parse
import urllib.request


class Spider:
    # 已实测可用的入口（顺序即轮换顺序，成功的主机会被提到最前）
    HOSTS = ["https://51cg1.com", "https://chigua.com"]
    UA = ("Mozilla/5.0 (Linux; Android 13; Mobile) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36")
    # 标题命中即跳过（未成年相关一律不进列表）
    BLOCK_WORDS = ("未成年", "幼女", "萝莉", "小学生", "初中生", "高中生",
                   "未满18", "未满十八", "儿童色情")
    # 分类：取自站内导航；已排除「学生校园」「软萌甜妹」等易涉未成年联想的分类
    CLASSES = [
        ("wpcz", "今日吃瓜"), ("cbdj", "AI成人短剧"), ("mrds", "每日大赛"),
        ("whhj", "网黄合集"), ("mrdg", "吃瓜榜单"), ("qghj", "瓜友点播"),
        ("rdsj", "热门大瓜"), ("bkdg", "必看大瓜"), ("ysyl", "成人视频"),
        ("lldd", "伦理道德"), ("jpdm", "精品动漫"), ("thjx", "探花精选"),
        ("whhl", "网红黑料"), ("snsn", "骚男骚女"), ("whmx", "明星爆料"),
        ("hwcg", "海外吃瓜"), ("rrcg", "人人吃瓜"), ("ldcg", "领导干部"),
        ("sjb", "竞技吃瓜"), ("qubk", "吃瓜看戏"), ("dcbq", "擦边撩骚"),
        ("zzs", "性爱技巧"), ("cgxw", "吃瓜新闻"), ("51djc", "51原创短剧"),
        ("yczq", "原创博主"),
    ]

    def __init__(self):
        self.hosts = list(self.HOSTS)
        self._ctx = ssl.create_default_context()
        self._ctx.check_hostname = False
        self._ctx.verify_mode = ssl.CERT_NONE

    # ---------- 基础 ----------
    def getName(self):
        return "51吃瓜"

    def init(self, extend=""):
        return None

    def getDependence(self):
        return []

    def isVideoFormat(self, url=""):
        return bool(url) and (".m3u8" in url or ".mp4" in url)

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return None

    def localProxy(self, param=None):
        return [404, "text/plain", b""]

    def _headers(self, host):
        return {"User-Agent": self.UA, "Referer": host + "/",
                "Accept": "text/html,application/xhtml+xml,*/*"}

    def _fetch(self, path, timeout=8):
        """域名轮换快切：逐个主机试，任一成功即返回 (html, host)；全失败返回 ('', 首选主机)。"""
        last_host = self.hosts[0]
        for host in list(self.hosts):
            last_host = host
            try:
                req = urllib.request.Request(host + path, headers=self._headers(host))
                with urllib.request.urlopen(req, timeout=timeout, context=self._ctx) as resp:
                    if resp.status != 200:
                        continue
                    text = resp.read().decode("utf-8", "ignore")
                if len(text) > 1000:
                    # 成功主机提到最前，下次先走它
                    self.hosts.remove(host)
                    self.hosts.insert(0, host)
                    return text, host
            except Exception:
                continue
        return "", last_host

    @staticmethod
    def _clean(text):
        text = re.sub(r"<[^>]+>", "", text or "")
        return html.unescape(text).strip()

    def _blocked(self, title):
        return any(w in (title or "") for w in self.BLOCK_WORDS)

    # ---------- 列表解析 ----------
    def _parse_cards(self, text):
        videos, seen = [], set()
        for chunk in text.split("<article")[1:]:
            m = re.search(r'href=["\']/archives/(\d+)/?["\']', chunk)
            t = re.search(r'post-card-title[^>]*>(.*?)</h2>', chunk, re.S)
            if not m or not t:
                continue
            vid, title = m.group(1), self._clean(t.group(1))
            if not title or vid in seen or self._blocked(title):
                continue
            seen.add(vid)
            pic = re.search(r'[xz]-bg-loader-url=["\']([^"\']+)["\']', chunk)
            if not pic:
                pic = re.search(r'(?:z-image-loader-url|data-src|src)=["\'](https?://[^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', chunk, re.I)
            date = re.search(r'datetime=["\']([^"\']+)["\']', chunk)
            videos.append({
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": html.unescape(pic.group(1)) if pic else "",
                "vod_remarks": (date.group(1)[:10] if date else ""),
            })
        return videos

    @staticmethod
    def _pagecount(text, prefix, page):
        nums = [int(n) for n in re.findall(re.escape(prefix) + r"(\d+)/", text)]
        if nums:
            return max(nums)
        return page + 1 if "下一页" in text else page

    def _list_result(self, text, prefix, page):
        videos = self._parse_cards(text) if text else []
        pc = self._pagecount(text, prefix, page) if text else page
        return {"list": videos, "page": page, "pagecount": max(pc, page),
                "limit": len(videos) or 25, "total": max(pc, page) * (len(videos) or 25)}

    # ---------- 接口 ----------
    def homeContent(self, filter=False):
        text, _ = self._fetch("/")
        return {
            "class": [{"type_id": tid, "type_name": name} for tid, name in self.CLASSES],
            "list": self._parse_cards(text) if text else [],
        }

    def homeVideoContent(self):
        text, _ = self._fetch("/")
        return {"list": self._parse_cards(text) if text else []}

    def categoryContent(self, tid, pg=1, filter=False, extend=None):
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        tid = str(tid or "wpcz").strip("/")
        path = "/category/%s/" % tid if page == 1 else "/category/%s/%d/" % (tid, page)
        text, _ = self._fetch(path)
        return self._list_result(text, "/category/%s/" % tid, page)

    def searchContent(self, key, quick=False, pg=1):
        try:
            page = max(1, int(pg))
        except Exception:
            page = 1
        kw = urllib.parse.quote(str(key or "").strip())
        if not kw:
            return {"list": [], "page": page, "pagecount": page, "limit": 25, "total": 0}
        path = "/search/%s/" % kw if page == 1 else "/search/%s/%d/" % (kw, page)
        text, _ = self._fetch(path)
        return self._list_result(text, "/search/%s/" % kw, page)

    def _extract_media(self, text):
        """从 DPlayer 配置里提取 m3u8 直链，去重；普通 HLS 在前，H265 备用在后。"""
        raw = text.replace("\\/", "/").replace("&amp;", "&")
        urls = re.findall(r'https?://[^\s"\'<>\\]+?\.m3u8[^\s"\'<>\\]*', raw)
        normal, h265, seen = [], [], set()
        for u in urls:
            u = html.unescape(u).rstrip("\\")
            if u in seen:
                continue
            seen.add(u)
            (h265 if ("h265" in u or "/m3m/" in u or u.split("?")[0].endswith("-h.m3u8")) else normal).append(u)
        return normal + h265

    def detailContent(self, ids=None):
        ids = ids or []
        if isinstance(ids, (str, int)):
            ids = [ids]
        result = []
        for vid in ids:
            vid = str(vid).strip()
            m = re.search(r"(\d+)", vid)
            if not m:
                continue
            aid = m.group(1)
            text, host = self._fetch("/archives/%s/" % aid)
            if not text:
                continue
            title = ""
            tm = re.search(r'property=["\']og:title["\']\s+content=["\']([^"\']+)["\']', text)
            if tm:
                title = self._clean(tm.group(1)).split("|")[0].strip()
            if not title:
                tm = re.search(r"<title>(.*?)</title>", text, re.S)
                title = self._clean(tm.group(1)).split("|")[0].strip() if tm else aid
            if self._blocked(title):
                continue
            pic = ""
            pm = re.search(r'(?:z-image-loader-url|[xz]-bg-loader-url)=["\'](https?://[^"\']+)["\']', text)
            if pm:
                pic = html.unescape(pm.group(1))
            media = self._extract_media(text)
            if media:
                episodes = "#".join("播放%d$%s" % (i + 1, u) for i, u in enumerate(media))
                play_from, play_url = "51吃瓜", episodes
            else:
                # 无直链时不空白：把详情页交给壳子嗅探
                play_from, play_url = "网页嗅探", "播放$%s/archives/%s/" % (host, aid)
            date = re.search(r'datePublished["\']?\s+content=["\']([^"\']+)["\']', text)
            result.append({
                "vod_id": aid,
                "vod_name": title,
                "vod_pic": pic,
                "vod_year": date.group(1)[:4] if date else "",
                "vod_remarks": "",
                "vod_content": title,
                "vod_play_from": play_from,
                "vod_play_url": play_url,
            })
        return {"list": result}

    def playerContent(self, flag="", id="", vipFlags=None):
        url = str(id or "").strip()
        host = self.hosts[0]
        if url.startswith("http") and (".m3u8" in url or ".mp4" in url):
            return {"parse": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": self.UA, "Referer": host + "/"}}
        # id 是文章 id 时现抓详情取直链（auth_key 时效，不能缓存）
        detail = self.detailContent([url]).get("list") or []
        if detail:
            first = detail[0]["vod_play_url"].split("#")[0]
            media = first.split("$", 1)[1] if "$" in first else ""
            if ".m3u8" in media or ".mp4" in media:
                return {"parse": 0, "playUrl": "", "url": media,
                        "header": {"User-Agent": self.UA, "Referer": host + "/"}}
            if media.startswith("http"):
                return {"parse": 1, "playUrl": "", "url": media,
                        "header": {"User-Agent": self.UA, "Referer": host + "/"}}
        return {"parse": 1, "playUrl": "", "url": url,
                "header": {"User-Agent": self.UA, "Referer": host + "/"}}
