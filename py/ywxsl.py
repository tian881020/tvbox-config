# -*- coding: utf-8 -*-
"""
ywxsl TVBox/Py影视 Python 源 (2026-12-25 修复版)
入口 https://www.ywxsl5.ink/ywxsl/ 曾 301 跳转 https://www.ywxsl7.ink/ywxsl/;
2026-12-25 本机复测: ywxsl7 两路径均 Cloudflare 403(Attention Required,按 IP 拦),
ywxsl5 根路径同样 403、/ywxsl/ SSL 握手超时。原站结构仍未能在本机实测,
按同族 MacCMS 站通用结构写,手机实测前不可宣称能播。

修复要点(针对手机加载不出来):
1. 纯标准库 urllib,不依赖 requests(原版 requests 优先且 trust_env=False,
   手机壳子 requests 异常/代理环境差异会直接拖死;且失败后同 URL 再用
   urllib 重试一遍,双域名*双通道把 12 秒预算吃光,备用域名轮不到)。
2. 域名顺序改 ywxsl7(已知跳转终点,响应快)在前、ywxsl5 在后;
   每域名只试一次,单请求 <=5 秒,总预算 9 秒,首域名超时也给备用域名留时间。
3. 首页快照秒开且非空:立即返回栏目+状态条目,后台线程刷新真实栏目/列表;
   homeVideoContent 同步返回快照列表(原版两处都返回空列表,壳子显空白)。
4. 失败一律返回可见错误条目写明原因(Cloudflare拦截/超时/HTTP码/解析不到),
   不返回空列表。
5. 移动 UA;gzip 解压;utf-8/gb18030 双解码;CookieJar 保持会话。
6. 强过滤未成年/偷拍/乱伦(及非自愿)栏目、标题、搜索词、详情标题。
7. base.spider 导入失败兜底 object;各接口签名容忍壳子多传参数。
"""
import re, json, time, html, threading, ssl, sys, base64, gzip
import urllib.parse, urllib.request, urllib.error
import http.cookiejar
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

# 已知跳转终点在前:ywxsl5 的 /ywxsl/ 握手会挂满超时,不能让它排第一吃光预算
HOSTS = ["https://www.ywxsl7.ink", "https://www.ywxsl5.ink"]
ENTRY = "/ywxsl/"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(
    r"未成年|未满|幼女|幼齿|萝莉|少女|童颜|小学生|初中生|高中生|中学生|学生妹|"
    r"偷拍|窃拍|偷窥|针孔|乱伦|母子|父女|兄妹|姐弟|继母|继父|继女|继子|亲妈|亲爸|"
    r"强奸|迷奸|下药|捡尸|1[0-7]岁|"
    r"teen|loli|lolita|underage|preteen|child|schoolgirl|incest|voyeur|"
    r"hidden ?cam|spy ?cam|rape", re.I)
SNAP_CATS = [("home", "最新")]
MEDIA_RE = re.compile(r"https?://[^\s\"'<>\\]+?\.(?:m3u8|mp4)(?:\?[^\s\"'<>\\]*)?", re.I)
TOTAL_BUDGET = 9.0      # 单次接口总预算(秒),壳子耐心内
REQ_TIMEOUT = 5.0       # 单请求上限(秒)


def _clean(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


def _decode(raw, charset=""):
    if charset:
        try:
            return raw.decode(charset, "ignore")
        except Exception:
            pass
    try:
        return raw.decode("utf-8")
    except Exception:
        return raw.decode("gb18030", "ignore")


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOSTS[0]
        self.headers = {"User-Agent": UA, "Referer": HOSTS[0] + ENTRY,
                        "Accept-Language": "zh-CN,zh;q=0.9",
                        "Accept": "text/html,application/xhtml+xml",
                        "Accept-Encoding": "gzip"}
        self._jar = http.cookiejar.CookieJar()
        self._ctx = ssl._create_unverified_context()
        self._cats = None
        self._home_list = []
        self._home_err = ""
        self._refreshing = False
        self._last_refresh = 0

    # ---------- 基础 ----------
    def getName(self):
        return "ywxsl"

    def getDependence(self):
        return []

    def init(self, extend="", *args, **kwargs):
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
            text, _final, err = self._fetch(url, time.time() + TOTAL_BUDGET)
            if err:
                return [502, "text/plain", err.encode("utf-8", "ignore"), {}]
            mime = "application/vnd.apple.mpegurl" if ".m3u8" in url else "text/html"
            return [200, mime, text.encode("utf-8", "ignore"), {}]
        except Exception as e:
            return [500, "text/plain", str(e).encode("utf-8", "ignore"), {}]

    # ---------- 网络:纯 urllib,每域名只试一次 ----------
    def _fetch(self, url, deadline):
        """返回 (text, final_url, err)。单请求<=5秒,不超 deadline;
        本站域名失败换备用域名同路径,每域名仅一次,不做同 URL 重试。"""
        urls = [url]
        for h in HOSTS:
            if url.startswith(h):
                for h2 in HOSTS:
                    u2 = h2 + url[len(h):]
                    if u2 not in urls:
                        urls.append(u2)
                break
        last_err = "未知错误"
        for i, u in enumerate(urls):
            remain = deadline - time.time()
            if remain <= 0.4:
                last_err = last_err if last_err != "未知错误" else "请求超时(总预算用完)"
                break
            # 还有备用域名时给它预留至少 3 秒,首域名不许挂满
            cap = REQ_TIMEOUT
            if i < len(urls) - 1:
                cap = min(cap, max(1.5, remain - 3.0))
            timeout = max(0.5, min(cap, remain))
            try:
                req = urllib.request.Request(u, headers=self.headers)
                opener = urllib.request.build_opener(
                    urllib.request.HTTPSHandler(context=self._ctx),
                    urllib.request.HTTPCookieProcessor(self._jar))
                with opener.open(req, timeout=timeout) as resp:
                    code, final = resp.status, resp.geturl()
                    raw = resp.read()
                    if (resp.headers.get("Content-Encoding") or "").lower() == "gzip":
                        try:
                            raw = gzip.decompress(raw)
                        except Exception:
                            pass
                    charset = ""
                    m = re.search(r"charset=([\w-]+)",
                                  resp.headers.get("Content-Type") or "", re.I)
                    if m:
                        charset = m.group(1)
                    text = _decode(raw, charset)
            except urllib.error.HTTPError as he:
                try:
                    text = _decode(he.read())
                except Exception:
                    text = ""
                if he.code == 403:
                    # 本站 403 即 Cloudflare 按 IP 拦(有时响应体为空)
                    last_err = "Cloudflare拦截(HTTP403),当前网络IP被站方封锁"
                else:
                    last_err = "HTTP %s" % he.code
                continue
            except Exception as e:
                s = str(e)
                if "timed out" in s or "Timeout" in type(e).__name__:
                    last_err = "连接超时(域名无响应或被网络拦截)"
                elif "SSL" in type(e).__name__ or "SSL" in s or "handshake" in s:
                    last_err = "SSL握手失败(网络拦截或域名已轮换)"
                elif "RemoteDisconnected" in type(e).__name__ or "Connection reset" in s or "closed connection" in s:
                    last_err = "连接被站方断开(疑似Cloudflare按IP拦截)"
                elif "Name or service" in s or "getaddrinfo" in s:
                    last_err = "域名解析失败(域名可能已轮换)"
                else:
                    last_err = "%s: %s" % (type(e).__name__, s.split("\n")[0][:80])
                continue
            if "Attention Required" in text or "Sorry, you have been blocked" in text:
                last_err = "Cloudflare拦截(HTTP%s),当前网络IP被站方封锁" % code
                continue
            if code >= 400:
                last_err = "HTTP %s" % code
                continue
            if len(text) < 200:
                last_err = "页面内容过短(%d字节)" % len(text)
                continue
            m = re.match(r"(https?://[^/]+)", final or "")
            if m:
                self.host = m.group(1)
                self.headers["Referer"] = self.host + ENTRY
            return text, final, ""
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
                "vod_pic": "", "vod_remarks": "点开看说明/换网络重试"}

    def _err_page(self, pg, reason):
        return {"page": pg, "pagecount": pg, "limit": 1, "total": 1,
                "list": [self._err_item(reason)]}

    # ---------- 解析 ----------
    def _parse_cats(self, text):
        cats, seen = [], set()
        for href, inner in re.findall(r'href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
                                      text, re.S | re.I):
            m = (re.search(r"/vod(?:type|show)/(\d+)", href) or
                 re.search(r"/vod/(?:type|show)/(?:id/)?(\d+)", href))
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
        for tag, href, inner in re.findall(
                r'(<a[^>]+href=["\']([^"\']+)["\'][^>]*>)(.*?)</a>',
                text, re.S | re.I):
            if not re.search(r"voddetail|vodplay|vod/detail|vod/play|/\d+\.html|/video/|/play/",
                             href):
                continue
            if re.search(r"vodtype|vodshow|vodsearch|vod/type|vod/show|vod/search|/s/", href):
                continue
            img = re.search(r'<img[^>]+(?:data-original|data-src|data-lazy|src)=["\']([^"\']+)["\']',
                            inner, re.I)
            alt = re.search(r'alt=["\']([^"\']+)["\']', inner, re.I)
            tattr = re.search(r'title=["\']([^"\']+)["\']', tag, re.I)
            title = ""
            for cand in (alt, tattr):
                if cand and len(_clean(cand.group(1))) >= 2:
                    title = _clean(cand.group(1))
                    break
            if not title:
                title = _clean(inner)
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
        """按优先级抠播放直链,返回去重列表。"""
        out = []

        def add(u):
            u = self._abs((u or "").replace("\\/", "/"), base)
            if u and MEDIA_RE.match(u) and u not in out \
                    and not re.search(r"/ad[sx]?[/._]|sample|preview", u, re.I):
                out.append(u)

        def add_maybe_b64(u):
            add(u)
            if u and not u.startswith("http"):
                try:
                    add(base64.b64decode(u).decode("utf-8", "ignore"))
                except Exception:
                    pass

        m = re.search(r'<textarea[^>]+id=["\']__v3_u["\'][^>]*>(.*?)</textarea>',
                      text, re.S | re.I)
        if m:
            add_maybe_b64(_clean(m.group(1)))
        for var in ("player_aaaa", "player_data"):
            m = re.search(var + r"\s*=\s*(\{.*?\})\s*</script>", text, re.S)
            if not m:
                m = re.search(var + r"\s*=\s*(\{[^\n]*\})", text)
            if m:
                try:
                    obj = json.loads(m.group(1))
                    u = obj.get("url", "") or ""
                    enc = str(obj.get("encrypt", "0"))
                    if enc == "1" and u:
                        try:
                            u = urllib.parse.unquote(
                                base64.b64decode(u).decode("utf-8", "ignore"))
                        except Exception:
                            pass
                    elif enc == "2" and u:
                        try:
                            u = base64.b64decode(
                                urllib.parse.unquote(u)).decode("utf-8", "ignore")
                        except Exception:
                            pass
                    add(urllib.parse.unquote(u))
                    add(urllib.parse.unquote(obj.get("url_next", "") or ""))
                except Exception:
                    um = re.search(r'"url"\s*:\s*"([^"]+)"', m.group(1))
                    if um:
                        add(urllib.parse.unquote(um.group(1)))
        for u in MEDIA_RE.findall(text.replace("\\/", "/")):
            add(u)
        return out

    # ---------- 首页:快照秒开,后台刷新 ----------
    def _refresh_home(self):
        if self._refreshing:
            return
        if self._home_list and time.time() - self._last_refresh < 600:
            return
        if self._home_err and time.time() - self._last_refresh < 60:
            return
        self._refreshing = True

        def work():
            try:
                text, final, err = self._fetch(
                    self.host + ENTRY, time.time() + TOTAL_BUDGET)
                if err:
                    self._home_err = err
                else:
                    cats = self._parse_cats(text)
                    if cats:
                        self._cats = [("home", "最新")] + \
                            [c for c in cats if c[0] != "home"]
                    cards = self._parse_cards(text, final)
                    if cards:
                        self._home_list = cards
                        self._home_err = ""
                    else:
                        self._home_err = "首页未解析到内容(站点结构可能已变)"
                self._last_refresh = time.time()
            except Exception as e:
                self._home_err = "%s: %s" % (type(e).__name__, str(e)[:80])
                self._last_refresh = time.time()
            finally:
                self._refreshing = False

        threading.Thread(target=work, daemon=True).start()

    def _snapshot_list(self):
        if self._home_list:
            return self._home_list
        if self._home_err:
            return [self._err_item(self._home_err)]
        return [{"vod_id": "error", "vod_name": "正在加载,请稍候后下拉刷新",
                 "vod_pic": "", "vod_remarks": "首次打开后台拉取中"}]

    def homeContent(self, filter=None, *args, **kwargs):
        self._refresh_home()
        cats = self._cats or SNAP_CATS
        return {"class": [{"type_id": t, "type_name": n} for t, n in cats],
                "filters": {}, "list": self._snapshot_list()}

    def homeVideoContent(self, *args, **kwargs):
        self._refresh_home()
        return {"list": self._snapshot_list()}

    # ---------- 分类/搜索 ----------
    def categoryContent(self, tid, pg=1, filter=None, extend=None, *args, **kwargs):
        deadline = time.time() + TOTAL_BUDGET
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        tid = str(tid or "home")
        if tid == "home":
            urls = [self.host + ENTRY]
        elif pg == 1:
            urls = ["%s/vodtype/%s.html" % (self.host, tid),
                    "%s/index.php/vod/show/id/%s/page/1.html" % (self.host, tid),
                    "%s/index.php/vod/type/id/%s.html" % (self.host, tid)]
        else:
            urls = ["%s/vodtype/%s-%d.html" % (self.host, tid, pg),
                    "%s/index.php/vod/show/id/%s/page/%d.html" % (self.host, tid, pg)]
        text = final = ""
        err = "未知错误"
        for url in urls:
            if time.time() > deadline - 0.5:
                break
            text, final, err = self._fetch(url, deadline)
            if not err:
                break
            # 被 Cloudflare 按 IP 拦时换路径没用,直接报原因不耗预算
            if "Cloudflare" in err or "超时" in err or "握手" in err or "断开" in err:
                break
        if err:
            return self._err_page(pg, err)
        if not self._cats:
            cats = self._parse_cats(text)
            if cats:
                self._cats = [("home", "最新")] + cats
        items = self._parse_cards(text, final)
        if not items:
            return self._err_page(pg, "本页未解析到内容(站点结构可能已变)")
        pages = [int(p) for p in re.findall(
            r"/vodtype/%s-(\d+)\.html" % re.escape(tid), text)]
        pagecount = max(pages) if pages else (pg + 1 if len(items) >= 20 else pg)
        return {"page": pg, "pagecount": pagecount, "limit": len(items),
                "total": pagecount * len(items), "list": items}

    def searchContent(self, key, quick=False, pg="1", *args, **kwargs):
        deadline = time.time() + TOTAL_BUDGET
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        if key and BAD.search(str(key)):
            return self._err_page(pg, "该关键词已被过滤")
        wd = urllib.parse.quote(str(key or ""))
        urls = ["%s/vodsearch/%s----------%d---.html" % (self.host, wd, pg),
                "%s/index.php/vod/search.html?wd=%s&page=%d" % (self.host, wd, pg),
                "%s/s/index.html?wd=%s&page=%d" % (self.host, wd, pg)]
        last_err = "搜索无结果"
        for url in urls:
            if time.time() > deadline - 0.5:
                break
            text, final, err = self._fetch(url, deadline)
            if err:
                last_err = err
                if "Cloudflare" in err or "超时" in err or "握手" in err or "断开" in err:
                    break
                continue
            items = self._parse_cards(text, final)
            if items:
                return {"page": pg, "pagecount": pg + 1 if len(items) >= 20 else pg,
                        "limit": len(items), "total": len(items), "list": items}
            last_err = "搜索未解析到结果"
        return self._err_page(pg, last_err)

    # ---------- 详情/播放 ----------
    def detailContent(self, ids, *args, **kwargs):
        deadline = time.time() + TOTAL_BUDGET
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ""
        vid = str(ids or "")
        if vid == "error" or not vid:
            reason = self._home_err or "原站可能拦截当前网络IP(Cloudflare)或结构已变"
            return {"list": [{"vod_id": "error", "vod_name": "加载失败说明",
                              "vod_pic": "", "vod_remarks": "",
                              "vod_content": reason + ";换网络/稍后重试。"
                                             "若手机浏览器也打不开原站,"
                                             "说明站点域名已轮换或当前IP被封。",
                              "vod_play_from": "提示",
                              "vod_play_url": "原站$" + self.host + ENTRY}]}
        url = self._abs(vid)
        text, final, err = self._fetch(url, deadline)
        if err and not any(k in err for k in ("Cloudflare", "超时", "握手", "断开", "解析失败")):
            # /voddetail/{id}.html 与 /{id}.html 互为兼容
            m = re.search(r"(\d+)\.html", vid)
            if m and time.time() < deadline - 0.5:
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
            return {"list": [{"vod_id": vid, "vod_name": "已过滤",
                              "vod_pic": "", "vod_remarks": "",
                              "vod_content": "该内容已被过滤规则拦截",
                              "vod_play_from": "提示",
                              "vod_play_url": "返回$"}]}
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
                    r'<a[^>]+href=["\']([^"\']*(?:vodplay|vod/play)[^"\']*)["\'][^>]*>(.*?)</a>',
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

    def playerContent(self, flag, ids, vipFlags=None, *args, **kwargs):
        deadline = time.time() + TOTAL_BUDGET
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ""
        pid = str(ids or "")
        header = {"User-Agent": UA, "Referer": self.host + ENTRY}
        if MEDIA_RE.match(pid):
            return {"parse": 0, "jx": 0, "playUrl": "", "url": pid,
                    "header": header, "format": "application/x-mpegURL"}
        if not pid:
            return {"parse": 0, "jx": 0, "playUrl": "", "url": "",
                    "header": header, "format": "", "message": "播放地址为空"}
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
        # 交壳子嗅探兜底,不假装直链;message 带失败原因
        return {"parse": 1, "jx": 0, "playUrl": "", "url": url,
                "header": header, "format": "", "message": err}
