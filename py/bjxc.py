# -*- coding: utf-8 -*-
"""
八戒修车 TVBox/Py影视 Python 源 (2026-12-25 实测)
入口 https://exm.bjxc7.motorcycles/bjxc/ 302 跳转到轮换域名(实测 lde.bjxc3.autos),
站内路径在根下: 分类 /vodtype/{tid}.html 分页 /vodtype/{tid}-{pg}.html (尾页链接给总页数),
详情/播放合一 /{id}.html, 播放直链在隐藏 textarea#__v3_u (m3u8 master, 无防盗链实测200),
封面 textarea#__v3_p; 搜索 /s/index.html?wd=词; 卡片 div.item.mac-ux-vc。
原站18栏, 过滤侵犯乱伦(31)/童颜巨乳(30)两栏, 余16栏; 标题再过滤未成年/偷拍/乱伦词。
首页快照秒开+后台刷新; 移动UA; 单请求5秒/总12秒; 失败显示原因不空白; requests缺失走urllib。
"""
import re, json, time, zlib, base64, html, threading, ssl, sys
import urllib.parse, urllib.request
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

HOST = "https://exm.bjxc7.motorcycles"
MIRROR = "http://lde.bjxc3.autos"  # 2026-12-25入口跳转到的当前域名,http直连快;入口跳转后自动更新
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(
    r"未成年|幼女|萝莉|少女|童颜|小学生|初中生|高中生|学生妹|偷拍|窃拍|偷窥|乱伦|"
    r"母子|父女|兄妹|姐弟|公公|儿媳|岳母|女婿|嫂子|弟妹|小姨子|大姨子|继母|继父|继女|继子|亲妈|亲爸|1[0-7]岁|"
    r"teen|loli|underage|preteen|incest|voyeur|hidden ?cam|spy ?cam", re.I)
BANNED_TID = {"30", "31"}
CATS = [("21", "国产大片"), ("25", "中文剧情"), ("20", "国产原创"), ("22", "网曝黑料"),
        ("32", "激情口爆"), ("34", "欧美风情"), ("37", "热门AI短剧"), ("26", "日韩无码"),
        ("27", "高清有码"), ("23", "约炮实拍"), ("35", "卡通动漫"), ("33", "暗黑调教"),
        ("29", "气质人妻"), ("36", "经典伦理"), ("28", "黑丝美腿"), ("24", "热舞直播")]
SNAP_B64 = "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" "VqAFWTYEPsALimC0PYC///K/oAQmBw=="


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self.mirror = MIRROR
        self.headers = {"User-Agent": UA, "Referer": HOST + "/bjxc/",
                        "Accept-Language": "zh-CN,zh;q=0.9"}
        self._cache = {}
        self._snap = None

    def getName(self):
        return "八戒修车"

    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def localProxy(self, param):
        return [404, "text/plain", b"", {}]

    def action(self, action):
        return None

    def destroy(self):
        pass

    # ---------- 网络: 单请求5秒, 总12秒内重试 ----------
    def _get(self, path):
        if path.startswith("http"):
            urls = [path]
        else:
            bases = []
            for b in (self.mirror, self.host,
                      self.mirror.replace("http://", "https://", 1)):
                if b and b not in bases:
                    bases.append(b)
            urls = [b + path for b in bases]
        for url in urls:
            hit = self._cache.get(url)
            if hit and time.time() - hit[0] < 300:
                return hit[1]
        deadline = time.time() + 12
        last = None
        for url in urls * 2:  # 首轮常被限速,12秒内第二轮重试
            if time.time() >= deadline:
                break
            remain = deadline - time.time()
            try:
                if requests is not None:
                    # connect+read 合计不超过单请求5秒
                    r = requests.get(url, headers=self.headers,
                                     timeout=(min(2.0, remain), min(3.0, remain)))
                    if r.status_code != 200:
                        raise IOError("HTTP %s" % r.status_code)
                    r.encoding = "utf-8"
                    text = r.text
                    final = r.url
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    ctx = ssl._create_unverified_context()
                    with urllib.request.urlopen(
                            req, timeout=min(5.0, remain), context=ctx) as resp:
                        text = resp.read().decode("utf-8", "ignore")
                        final = resp.geturl()
                if len(text) < 2000:
                    raise IOError("页面过短(%d字节)" % len(text))
                # 入口跳转到轮换域名时记住新域名,后续直连
                m = re.match(r"(https?://[^/]+)", final or "")
                if m and "bjxc" in m.group(1):
                    self.mirror = "http://" + m.group(1).split("://", 1)[1]
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise IOError("请求失败: %s" % (str(last)[:120] if last else "超时"))

    # ---------- 解析 ----------
    def _cards(self, page):
        out, seen = [], set()
        for m in re.finditer(
                r'class="item mac-ux-vc"><a href="/(\d+)\.html" title="([^"]*)"'
                r'.*?<img[^>]+(?:src|data-original|data-src)="([^"]+)"', page, re.S):
            vid = m.group(1)
            name = html.unescape(m.group(2)).strip()
            if vid in seen or not name or BAD.search(name):
                continue
            seen.add(vid)
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": html.unescape(m.group(3)), "vod_remarks": ""})
        return out

    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CATS]

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(
                    zlib.decompress(base64.b64decode(SNAP_B64)).decode("utf-8"))
            except Exception:
                self._snap = {"class": self._classes(), "list": []}
        return self._snap

    @staticmethod
    def _err(msg, pg=1):
        return {"list": [{"vod_id": "err", "vod_name": msg, "vod_pic": "",
                          "vod_remarks": "点分类重试"}],
                "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    # ---------- 接口 ----------
    def homeContent(self, filter=None):
        snap = self._snapshot()

        def refresh():
            try:
                page = self._get("/")
                lst = self._cards(page)[:36]
                if lst:
                    self._snap = {"class": self._classes(), "list": lst}
            except Exception:
                pass

        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        tid = str(tid or "21")
        if tid in BANNED_TID:
            return self._err("该栏目已过滤", pg)
        if tid not in dict(CATS):
            tid = "21"
        path = "/vodtype/%s.html" % tid if pg == 1 else "/vodtype/%s-%d.html" % (tid, pg)
        try:
            page = self._get(path)
            lst = self._cards(page)
            if not lst:
                raise IOError("分类无内容(可能被过滤或站点改版)")
            tail = re.search(r'href="/vodtype/%s-(\d+)\.html"[^>]*>尾页' % tid, page)
            pagecount = int(tail.group(1)) if tail else pg + 1
            return {"list": lst, "page": pg, "pagecount": pagecount,
                    "limit": len(lst), "total": pagecount * len(lst)}
        except Exception as e:
            return self._err("加载失败: %s" % e, pg)

    def _detail(self, vid):
        page = self._get("/%s.html" % vid)
        h1 = re.search(r"<h1>(.*?)</h1>", page, re.S)
        name = html.unescape(re.sub(r"<[^>]+>", "", h1.group(1))).strip() if h1 else ""
        if not name:
            t = re.search(r"<title>(.*?)</title>", page, re.S)
            name = html.unescape(t.group(1)).strip() if t else vid
        pic_m = re.search(r'id="__v3_p"[^>]*>([^<]+)</textarea>', page)
        pic = pic_m.group(1).strip() if pic_m else ""
        if not pic:
            og = re.search(r'property="og:image" content="([^"]*)"', page)
            pic = og.group(1) if og else ""
        url_m = re.search(r'id="__v3_u"[^>]*>([^<]+)</textarea>', page)
        play = html.unescape(url_m.group(1)).strip() if url_m else ""
        if not play:
            m3 = re.search(r'https?://[^\s"\'$#]+\.m3u8(?:\?[^\s"\'$#]*)?', page)
            play = m3.group(0) if m3 else ""
        return name, pic, play, page

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        vid = re.sub(r"\D", "", str(vid or ""))
        if not vid:
            return {"list": [{"vod_id": "err", "vod_name": "详情失败: 无效ID",
                              "vod_pic": "", "vod_play_from": "八戒修车",
                              "vod_play_url": "重试$err"}]}
        try:
            name, pic, play, page = self._detail(vid)
            if BAD.search(name):
                return {"list": [{"vod_id": vid, "vod_name": "该内容已过滤",
                                  "vod_pic": "", "vod_play_from": "八戒修车",
                                  "vod_play_url": "已过滤$err"}]}
            if not play:
                raise IOError("详情页无播放地址")
            vod = {"vod_id": vid, "vod_name": name, "vod_pic": pic,
                   "vod_remarks": "", "vod_content": name,
                   "vod_play_from": "八戒修车",
                   "vod_play_url": "播放$%s" % vid}
            rel = [c for c in self._cards(page) if c["vod_id"] != vid][:12]
            if rel:
                vod["vod_play_from"] += "$$$相关推荐"
                vod["vod_play_url"] += "$$$" + "#".join(
                    "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""),
                               c["vod_id"]) for c in rel)
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_play_from": "八戒修车",
                              "vod_play_url": "重试$%s" % vid}]}

    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        if BAD.search(str(key or "")):
            return self._err("该关键词已过滤", pg)
        try:
            path = "/s/index.html?wd=%s" % urllib.parse.quote(str(key or ""))
            lst = self._cards(self._get(path))
            if not lst:
                return self._err("搜索无结果: %s" % key, pg)
            return {"list": lst, "page": pg, "pagecount": pg,
                    "limit": len(lst), "total": len(lst)}
        except Exception as e:
            return self._err("搜索失败: %s" % e, pg)

    def playerContent(self, flag, ids, vipFlags=None):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        vid = str(vid or "")
        header = {"User-Agent": UA, "Referer": self.host + "/"}
        try:
            if vid.startswith("http") and self.isVideoFormat(vid):
                url = vid
            else:
                num = re.sub(r"\D", "", vid)
                if not num:
                    raise IOError("无效播放ID")
                name, pic, url, _ = self._detail(num)
                if BAD.search(name):
                    raise IOError("该内容已过滤")
                if not url:
                    raise IOError("无播放地址")
            return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                    "header": header, "format": "application/x-mpegURL"}
        except Exception as e:
            return {"parse": 1, "jx": 0, "playUrl": "",
                    "url": self.host + "/" + re.sub(r"\D", "", vid) + ".html",
                    "header": header, "msg": "解析失败: %s" % e}
