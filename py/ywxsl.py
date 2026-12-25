# -*- coding: utf-8 -*-
"""
ywxsl TVBox/Py影视 Python 源 (2026-12-25)
入口 https://www.ywxsl5.ink/ywxsl/ 实测 301 跳转 https://www.ywxsl7.ink/ywxsl/;
该域名 Cloudflare 按 IP 拦截 Muse 本机网络(HTTP 403 Attention Required,
curl_cffi 指纹/换子域名均无效), 原站结构未能在本机实测。按同族 MacCMS 站
通用结构写: 栏目从首页导航 /vodtype/{tid}.html 动态抓取(过滤未成年/偷拍/
乱伦栏目与标题), 详情兼容 /voddetail/{id}.html 与 /{id}.html, 播放直链
兼容 textarea#__v3_u / player_aaaa / player_data / 页面 m3u8/mp4 / iframe。
首页快照秒开+后台刷新; 移动UA; 单请求5秒/总12秒; 失败显示原因不空白;
requests 缺失走 urllib。手机实测前不可宣称能播。
"""
import re, json, time, html, threading, ssl, sys, base64
import urllib.parse, urllib.request, urllib.error
try:
    import requests
except Exception:
    requests = None
try:
    from base.spider import Spider as BaseSpider
except Exception:
    try:
        sys.path.append("..")
        from base.spider import Spider as BaseSpider
    except Exception:
        try:
            sys.path.append(".")
            from base.spider import Spider as BaseSpider
        except Exception:
            class BaseSpider(object):
                pass

HOSTS = ["https://www.ywxsl5.ink", "https://www.ywxsl7.ink"]
ENTRY = "/ywxsl/"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(
    r"未成年|幼女|萝莉|少女|童颜|小学生|初中生|高中生|学生妹|偷拍|窃拍|偷窥|乱伦|"
    r"母子|父女|兄妹|姐弟|继母|继父|继女|继子|亲妈|亲爸|1[0-7]岁|"
    r"teen|loli|underage|preteen|incest|voyeur|hidden ?cam|spy ?cam", re.I)
# 快照栏目: 原站栏目未知, 先给「最新」秒开, 后台刷新抓到真实导航后替换
SNAP_CATS = [("home", "最新")]
MEDIA_RE = re.compile(r"https?://[^\s\"'<>\\]+?\.(?:m3u8|mp4)(?:\?[^\s\"'<>\\]*)?", re.I)


def _clean(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOSTS[0]
        self.headers = {"User-Agent": UA, "Referer": HOSTS[0] + ENTRY,
                        "Accept-Language": "zh-CN,zh;q=0.9",
                        "Accept": "text/html,application/xhtml+xml"}
        self._sess = None
        if requests is not None:
            try:
                self._sess = requests.Session()
                self._sess.trust_env = False
            except Exception:
                self._sess = None
        self.s = self.session = self.sess = self._sess
        self._cats = None
        self._home_list = []
        self._refreshing = False
        self._last_refresh = 0

    # ---------- 基础 ----------
    def getName(self):
        return "ywxsl"

    def getDependence(self):
        return []

    def init(self, extend=""):
        try:
            if extend and isinstance(extend, str) and extend.startswith("http"):
                self.host = extend.rstrip("/")
        except Exception:
            pass
        return None

    def destroy(self):
        pass

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        return bool(url and re.search(r"\.(m3u8|mp4|flv|mkv)(\?|$)", str(url), re.I))

    def action(self, action):
        return ""

    def localProxy(self, param):
        try:
            if isinstance(param, str):
                param = json.loads(param)
            url = (param or {}).get("url", "")
            if not url:
                return [400, "text/plain", b"missing url", {}]
            text, _final, err = self._fetch(url, time.time() + 12)
            if err:
                return [502, "text/plain", err.encode("utf-8", "ignore"), {}]
            mime = "application/vnd.apple.mpegurl" if ".m3u8" in url else "text/html"
            return [200, mime, text.encode("utf-8", "ignore"), {}]
        except Exception as e:
            return [500, "text/plain", str(e).encode("utf-8", "ignore"), {}]

    def _fetch(self, url, deadline):
        """返回 (text, final_url, err); 单请求<=5秒, 不超总 deadline。"""
        last_err = "未知错误"
        urls = [url]
        # 入口域名被拦/失效时换备用域名同路径再试
        for h in HOSTS:
            if url.startswith(h):
                for h2 in HOSTS:
                    u2 = h2 + url[len(h):]
                    if u2 not in urls:
                        urls.append(u2)
                break
        for u in urls:
            remain = deadline - time.time()
            if remain <= 0.3:
                break
            timeout = max(0.5, min(5.0, remain))
            try:
                if self._sess is not None:
                    r = self._sess.get(u, headers=self.headers, timeout=timeout,
                                       verify=False, allow_redirects=True)
                    code, final, text = r.status_code, r.url, r.text or ""
                    if not text and r.content:
                        text = r.content.decode("utf-8", "ignore")
                else:
                    req = urllib.request.Request(u, headers=self.headers)
                    ctx = ssl._create_unverified_context()
                    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                        code, final = resp.status, resp.geturl()
                        text = resp.read().decode("utf-8", "ignore")
                if "Attention Required" in text or "Sorry, you have been blocked" in text:
                    last_err = "Cloudflare拦截(HTTP%s),当前网络IP被站方封锁" % code
                    continue
                if code >= 400:
                    last_err = "HTTP %s" % code
                    continue
                if len(text) < 200:
                    last_err = "页面内容过短(%d字节)" % len(text)
                    continue
                # 记住跳转后的真实域名
                m = re.match(r"(https?://[^/]+)", final or "")
                if m:
                    self.host = m.group(1)
                    self.headers["Referer"] = self.host + ENTRY
                return text, final, ""
            except Exception as e:
                last_err = ("SSL连接失败(网络拦截或域名已轮换)"
                            if "SSL" in type(e).__name__ or "SSL" in str(e)
                            else "%s: %s" % (type(e).__name__,
                                              str(e).split("\n")[0][:80]))
                # requests 直连失败时用 urllib 再试一次(走系统代理环境)
                remain = deadline - time.time()
                if remain <= 0.3:
                    break
                try:
                    req = urllib.request.Request(u, headers=self.headers)
                    ctx = ssl._create_unverified_context()
                    with urllib.request.urlopen(
                            req, timeout=max(0.5, min(5.0, remain)),
                            context=ctx) as resp:
                        text = resp.read().decode("utf-8", "ignore")
                        if "Attention Required" in text or \
                                "Sorry, you have been blocked" in text:
                            last_err = "Cloudflare拦截,当前网络IP被站方封锁"
                            continue
                        if len(text) >= 200:
                            m = re.match(r"(https?://[^/]+)", resp.geturl() or "")
                            if m:
                                self.host = m.group(1)
                                self.headers["Referer"] = self.host + ENTRY
                            return text, resp.geturl(), ""
                except urllib.error.HTTPError as he:
                    last_err = ("Cloudflare拦截(HTTP403),当前网络IP被站方封锁"
                                if he.code == 403 else "HTTP %s" % he.code)
                except Exception:
                    pass
        return "", url, last_err

    def _abs(self, url, base=None):
        if not url:
            return ""
        url = html.unescape(url.strip()).replace("\\/", "/")
        if url.startswith("//"):
            return "https:" + url
        return urllib.parse.urljoin(base or (self.host + ENTRY), url)

    def _err_item(self, reason):
        return {"vod_id": "error", "vod_name": "加载失败：" + reason,
                "vod_pic": "", "vod_remarks": "点开看说明/稍后重试"}

    # ---------- 解析 ----------
    def _parse_cats(self, text):
        cats, seen = [], set()
        for href, inner in re.findall(r'href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
                                      text, re.S | re.I):
            m = re.search(r"/vod(?:type|show)/(\d+)", href)
            if not m:
                continue
            name = _clean(inner)
            tid = m.group(1)
            if not name or len(name) > 12 or tid in seen or BAD.search(name):
                continue
            seen.add(tid)
            cats.append((tid, name))
        return cats

    def _parse_cards(self, text, base):
        items, seen = [], set()
        for href, inner in re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
                                      text, re.S | re.I):
            if not re.search(r"voddetail|vodplay|/\d+\.html|/video/|/play/", href):
                continue
            if re.search(r"vodtype|vodshow|vodsearch|/s/", href):
                continue
            img = re.search(r'<img[^>]+(?:data-original|data-src|src)=["\']([^"\']+)["\']',
                            inner, re.I)
            alt = re.search(r'alt=["\']([^"\']+)["\']', inner, re.I)
            title = _clean(alt.group(1)) if alt else _clean(inner)
            if not title or len(title) < 2 or BAD.search(title):
                continue
            path = urllib.parse.urlparse(self._abs(href, base)).path
            if path in seen:
                continue
            seen.add(path)
            remark = ""
            rm = re.search(r'(?:pic-text|remarks?|duration|time)[^>]*>([^<]{1,30})<',
                           inner, re.I)
            if rm:
                remark = _clean(rm.group(1))
            items.append({"vod_id": path, "vod_name": title,
                          "vod_pic": self._abs(img.group(1), base) if img else "",
                          "vod_remarks": remark})
            if len(items) >= 60:
                break
        return items

    def _extract_media(self, text, base):
        """按优先级抠播放直链, 返回去重列表。"""
        out = []

        def add(u):
            u = self._abs((u or "").replace("\\/", "/"), base)
            if u and MEDIA_RE.match(u) and u not in out \
                    and not re.search(r"/ad[sx]?[/._]|sample|preview", u, re.I):
                out.append(u)

        m = re.search(r'<textarea[^>]+id=["\']__v3_u["\'][^>]*>(.*?)</textarea>',
                      text, re.S | re.I)
        if m:
            add(_clean(m.group(1)))
        for var in ("player_aaaa", "player_data"):
            m = re.search(var + r"\s*=\s*(\{.*?\})\s*</script>", text, re.S)
            if not m:
                m = re.search(var + r"\s*=\s*(\{[^\n]*\})", text)
            if m:
                try:
                    obj = json.loads(m.group(1))
                    u = obj.get("url", "")
                    if str(obj.get("encrypt", "0")) == "1" and u:
                        try:
                            u = base64.b64decode(u).decode("utf-8", "ignore")
                        except Exception:
                            pass
                    add(urllib.parse.unquote(u))
                    add(urllib.parse.unquote(obj.get("url_next", "")))
                except Exception:
                    um = re.search(r'"url"\s*:\s*"([^"]+)"', m.group(1))
                    if um:
                        add(urllib.parse.unquote(um.group(1)))
        for u in MEDIA_RE.findall(text.replace("\\/", "/")):
            add(u)
        return out

    # ---------- 首页 ----------
    def _refresh_home(self):
        if self._refreshing or time.time() - self._last_refresh < 600:
            return
        self._refreshing = True

        def work():
            try:
                text, final, err = self._fetch(self.host + ENTRY, time.time() + 12)
                if not err:
                    cats = self._parse_cats(text)
                    if cats:
                        self._cats = cats
                    cards = self._parse_cards(text, final)
                    if cards:
                        self._home_list = cards
                    self._last_refresh = time.time()
            except Exception:
                pass
            finally:
                self._refreshing = False

        threading.Thread(target=work, daemon=True).start()

    def homeContent(self, filter=None):
        self._refresh_home()
        cats = self._cats or SNAP_CATS
        return {"class": [{"type_id": t, "type_name": n} for t, n in cats],
                "filters": {}, "list": self._home_list}

    def homeVideoContent(self):
        return {"list": []}

    # ---------- 分类/搜索 ----------
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        deadline = time.time() + 12
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        tid = str(tid or "home")
        if tid == "home":
            url = self.host + ENTRY
        elif pg == 1:
            url = "%s/vodtype/%s.html" % (self.host, tid)
        else:
            url = "%s/vodtype/%s-%d.html" % (self.host, tid, pg)
        text, final, err = self._fetch(url, deadline)
        if err and tid != "home" and pg == 1:
            # 兼容路径式分类
            text, final, err = self._fetch(
                "%s/index.php/vod/show/id/%s/page/1.html" % (self.host, tid), deadline)
        if err:
            return {"page": pg, "pagecount": pg, "limit": 1, "total": 1,
                    "list": [self._err_item(err)]}
        if not self._cats:
            cats = self._parse_cats(text)
            if cats:
                self._cats = cats
        items = self._parse_cards(text, final)
        if not items:
            return {"page": pg, "pagecount": pg, "limit": 1, "total": 1,
                    "list": [self._err_item("本页未解析到内容(站点结构可能已变)")]}
        pages = [int(p) for p in re.findall(
            r"/vodtype/%s-(\d+)\.html" % re.escape(tid), text)]
        pagecount = max(pages) if pages else (pg + 1 if len(items) >= 20 else pg)
        return {"page": pg, "pagecount": pagecount, "limit": len(items),
                "total": pagecount * len(items), "list": items}

    def searchContent(self, key, quick=False, pg="1"):
        deadline = time.time() + 12
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        if key and BAD.search(str(key)):
            return {"page": pg, "pagecount": pg, "limit": 1, "total": 1,
                    "list": [self._err_item("该关键词已被过滤")]}
        wd = urllib.parse.quote(str(key or ""))
        urls = ["%s/vodsearch/%s----------%d---.html" % (self.host, wd, pg),
                "%s/s/index.html?wd=%s&page=%d" % (self.host, wd, pg),
                "%s/index.php/vod/search.html?wd=%s&page=%d" % (self.host, wd, pg)]
        last_err = "搜索无结果"
        for url in urls:
            if time.time() > deadline - 0.5:
                break
            text, final, err = self._fetch(url, deadline)
            if err:
                last_err = err
                continue
            items = self._parse_cards(text, final)
            if items:
                return {"page": pg, "pagecount": pg + 1 if len(items) >= 20 else pg,
                        "limit": len(items), "total": len(items), "list": items}
            last_err = "搜索未解析到结果"
        return {"page": pg, "pagecount": pg, "limit": 1, "total": 1,
                "list": [self._err_item(last_err)]}

    # ---------- 详情/播放 ----------
    def detailContent(self, ids):
        deadline = time.time() + 12
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ""
        vid = str(ids or "")
        if vid == "error" or not vid:
            return {"list": [{"vod_id": "error", "vod_name": "加载失败说明",
                              "vod_pic": "", "vod_remarks": "",
                              "vod_content": "原站可能拦截当前网络IP(Cloudflare)或结构已变,"
                                             "换网络/稍后重试; 若手机浏览器也打不开原站,"
                                             "说明站点域名已轮换。",
                              "vod_play_from": "提示",
                              "vod_play_url": "说明$" + self.host + ENTRY}]}
        url = self._abs(vid)
        text, final, err = self._fetch(url, deadline)
        if err:
            # /voddetail/{id}.html 与 /{id}.html 互为兼容
            m = re.search(r"(\d+)\.html", vid)
            if m:
                alt = ("/%s.html" % m.group(1)) if "voddetail" in vid \
                    else ("/voddetail/%s.html" % m.group(1))
                text, final, err = self._fetch(self.host + alt, deadline)
        if err:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败：" + err,
                              "vod_pic": "", "vod_remarks": "", "vod_content": err,
                              "vod_play_from": "提示",
                              "vod_play_url": "重试$" + url}]}
        title = ""
        m = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
        if m:
            title = re.split(r"[-_|]", _clean(m.group(1)))[0].strip()
        if title and BAD.search(title):
            title = "已过滤"
        pic = ""
        m = re.search(r'(?:og:image|__v3_p)[^>]*?(?:content=["\']|>)'
                      r'(https?://[^\s"\'<>]+)', text, re.I)
        if not m:
            m = re.search(r'<img[^>]+(?:data-original|data-src|src)=["\']'
                          r'([^"\']+)["\']', text, re.I)
        if m:
            pic = self._abs(m.group(1), final)
        media = self._extract_media(text, final)
        episodes = []
        if media:
            episodes = ["播放$%s" % media[0]]
        else:
            seen = set()
            for href, inner in re.findall(
                    r'<a[^>]+href=["\']([^"\']*vodplay[^"\']*)["\'][^>]*>(.*?)</a>',
                    text, re.S | re.I):
                p = urllib.parse.urlparse(self._abs(href, final)).path
                if p in seen:
                    continue
                seen.add(p)
                name = _clean(inner) or ("第%d集" % (len(episodes) + 1))
                if BAD.search(name):
                    continue
                episodes.append("%s$%s" % (name.replace("$", "").replace("#", ""), p))
                if len(episodes) >= 200:
                    break
        if not episodes:
            episodes = ["播放$%s" % urllib.parse.urlparse(final).path]
        return {"list": [{"vod_id": vid, "vod_name": title or "未知标题",
                          "vod_pic": pic, "vod_remarks": "",
                          "vod_content": "", "vod_play_from": "在线播放",
                          "vod_play_url": "#".join(episodes)}]}

    def playerContent(self, flag, ids, vipFlags=None):
        deadline = time.time() + 12
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ""
        pid = str(ids or "")
        header = {"User-Agent": UA, "Referer": self.host + ENTRY}
        if MEDIA_RE.match(pid):
            return {"parse": 0, "jx": 0, "playUrl": "", "url": pid,
                    "header": header, "format": "application/x-mpegURL"}
        url = self._abs(pid)
        text, final, err = self._fetch(url, deadline)
        if not err:
            media = self._extract_media(text, final)
            if not media:
                for src in re.findall(r'<iframe[^>]+src=["\']([^"\']+)["\']',
                                      text, re.I):
                    if time.time() > deadline - 0.5:
                        break
                    t2, f2, e2 = self._fetch(self._abs(src, final), deadline)
                    if not e2:
                        media = self._extract_media(t2, f2)
                        if media:
                            break
            if media:
                return {"parse": 0, "jx": 0, "playUrl": "", "url": media[0],
                        "header": header, "format": "application/x-mpegURL"}
            err = "播放页未解析到直链"
        # 交壳子嗅探兜底, 不假装直链
        return {"parse": 1, "jx": 0, "playUrl": "", "url": url,
                "header": header, "format": "", "message": err}
