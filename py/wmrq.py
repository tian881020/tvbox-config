# -*- coding: utf-8 -*-
# 完美人妻 (wmrq) - self-contained single-file spider, pure stdlib (urllib only)
# Site entry: https://zkx.wmrq3.wiki/wmrq/ -> redirects to https://jkc.ilarenmei.skin/wmrq/
# Structure (verified 2026-12-25): MacCMS-like SSR.
#   home: /cn/home/web/ ; category: /vodtype/{tid}.html , page: /vodtype/{tid}-{pg}.html
#   detail/play page: /{id}.html , m3u8 in <textarea id="__v3_u">, poster in __v3_p
#   search: /s/{keyword}.html
# Fix 2026-12-25 (phone blank): no requests/bs4 at all (shell may lack/break them),
# urllib + gzip, mobile UA, 5s per request with retry, entry-host rediscovery,
# embedded home snapshot (classes + videos) so home shows instantly even if the
# background thread never runs, every interface returns a visible error item
# instead of blank/raising. Filtered: banned categories + BAD_WORDS titles
# (minor-coded / voyeur / incest / leak / deepfake).
import re, html, time, gzip, ssl, threading
import urllib.request, urllib.error
from urllib.parse import quote, urljoin, urlparse

try:
    from base.spider import Spider as _Base
except Exception:
    try:
        import sys, os
        for _p in (os.getcwd(), os.path.join(os.getcwd(), "base")):
            if _p not in sys.path:
                sys.path.append(_p)
        from spider import Spider as _Base
    except Exception:
        class _Base(object):
            pass

UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36")
ENTRY = "https://zkx.wmrq3.wiki/wmrq/"
HOSTS = ["https://jkc.ilarenmei.skin"]
HOME_PATH = "/cn/home/web/"

SNAPSHOT_CLASSES = [
    ("27", "日韩精品"), ("26", "高清无码"), ("20", "精品国产"),
    ("28", "制服丝袜"), ("38", "成人AI短剧"), ("24", "热舞直播"),
    ("29", "邻家人妻"), ("21", "华语传媒"), ("25", "名优中字"),
    ("23", "寻花实录"), ("35", "成人动漫"), ("33", "捆绑调教"),
    ("32", "口交颜射"), ("34", "欧美精品"),
]
# (vod_id, vod_name, vod_pic, vod_remarks) captured 2026-12-25, filtered
SNAPSHOT_LIST = [
    ('1205676', 'AVJ 638 爽够了没有 你就会两个动作 不能情调一点 没有进去 累死我了', 'https://jp1009.vip/m2/20261223/2uvN2r7I/1.jpg', '4069 人观看'),
    ('1205674', '独家 抖音网红小姜姜 榜一大哥定制全裸调教 淫荡视频全网疯传', 'https://ki.dadi260522.top/upload/vod/20261224-1/a465b3a1eca723c416b3553922e52cd5.jpg', '8115 人观看'),
    ('1205672', '390JNT 048 【体験人数106人の処女！！？？？】イ●スタにエロい自撮りを載せる、顔面偏差値MAXのラウ', 'https://ybmaokljhq.com/20261223/yHXAw6xQ/1.jpg', '9560 人观看'),
    ('1205670', '圆润的骚奶子，自己揉捏浪叫呻吟表情好骚', 'https://img.omutf.com/upload/vod/20261224-1/67da659c0d35d4e9b0d81952d8f4c665.jpg', '3426 人观看'),
    ('1205668', 'ACZD 211 极品人妻纸尿裤湿透 巨乳爆操内射颜射', 'https://fb.lj261214.top/upload/vod/20261223-1/aa96383ca18e3135151838622232d28d.jpg', '3203 人观看'),
    ('1205666', '精品探花170黑丝大长腿外围女前戏做的太足黑森一扒开全是水', 'https://1028.slp261028.top/upload/vod/20261223-1/e779c36b0b2dddede9e20eb2093801e1.jpg', '8646 人观看'),
    ('1205662', '大晚上和帅哥男友到野外车震用湿巾擦拭尿道口然后打飞机撸硬卖力深喉女上', 'https://www.jkuntubrwjbe.com/upload/vod/20261224-8/9a5fc706291539038a5036648ca77314.jpg', '6401 人观看'),
    ('1205660', '驱魔司主理人', 'https://ybmaokljhq.com/20261222/e2ac8aee228ababe/1.jpg', '8398 人观看'),
    ('1205658', 'REXD 533 三田サクラ 巨乳人妻被睡服爆操内射', 'https://1111.fhp261111.top/20261223/WhpLAtPK/1.jpg', '8365 人观看'),
    ('1205656', '探访按摩店这个新店美女好多极品吊钟美乳 好大温柔体贴激情一炮精彩', 'https://sbzytpimg12.com/upload/vod/20261224-1/4ec7b7982f358cdb193503dfec6d6ee6.jpg', '5248 人观看'),
    ('1205648', '지명 가능한 고급술집녀', 'https://www.jkuntubrwjbe.com/upload/vod/20261223-8/3a608296bdd15a301e0041e68a93d6be.jpg', '4689 人观看'),
    ('1205646', '偷偷让顾客射精的便利店兼职女', 'https://ckzyjpg.vip/upload/vod/20261224-1/56d6881669c6ea69bfad12db82ff9feb.jpg', '2918 人观看'),
    ('1205644', 'ALIF 330 新人 こう見えて、性欲は強い！無限にイっちゃう地味巨乳バスガイドさん中出しAVDebut 夏目彩葉', 'https://jp1009.vip/m2/20261224/83cekTtk/1.jpg', '8301 人观看'),
    ('1205642', '390JAC 161 【待望のッ！黒ギャル！！絶倫·日焼けHカップGAL】お待たせしました！正真正銘、エロ過ぎ爆', 'https://ybmaokljhq.com/20261223/PR4Mqpnc/1.jpg', '5302 人观看'),
    ('1205640', '推拿店老板娘出轨姐夫，和姐夫大白天在店里做爱', 'https://ybmaokljhq.com/20261223/Mt8IE7MK/1.jpg', '9001 人观看'),
    ('1205638', 'ZMAR 155 东条夏爆乳沦陷！巨乳人妻被狂干到内射', 'https://1111.lbp261111.top/upload/vod/20261224-1/c7c29b8752150025cc69c604c604aacb.jpg', '3329 人观看'),
    ('1205634', '【Candylove】极品身材骚货被内射中出', 'https://lfwyxiwxwx.com/20261223/OZ3VljwK/1.jpg', '8422 人观看'),
    ('1205630', '小骚逼露脸伺候大哥啪啪让大哥绑起双腿玩浪叫', 'https://guzwiayz.com/20261223/ZkbCwEIA/1.jpg', '3099 人观看'),
]
BANNED_TIDS = {"22", "30", "36", "31", "37"}
BAD_WORDS = [
    "未成年", "幼女", "幼童", "萝莉", "loli", "少女", "学生妹", "初中", "高中生",
    "小学生", "偷拍", "偷窥", "厕拍", "更衣室", "针孔", "乱伦", "母子", "父女",
    "兄妹", "姐弟", "强奸", "迷奸", "侵犯", "换脸", "deepfake", "黑料", "曝光",
    "流出", "泄密", "厕所偷", "underage", "teen", "schoolgirl",
]
_BAD_RE = re.compile("|".join(re.escape(w) for w in BAD_WORDS), re.I)
_SSL_CTX = None


def _bad(text):
    return bool(text and _BAD_RE.search(str(text)))


def _clean(text):
    return html.unescape(re.sub(r"<[^>]+>", "", str(text or ""))).strip()


def _ctx():
    global _SSL_CTX
    if _SSL_CTX is None:
        try:
            _SSL_CTX = ssl._create_unverified_context()
        except Exception:
            _SSL_CTX = ssl.create_default_context()
    return _SSL_CTX


class Spider(_Base):
    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self._classes = list(SNAPSHOT_CLASSES)
        self._home_list = [self._snap_item(x) for x in SNAPSHOT_LIST]
        self._last_refresh = 0
        self._refreshing = False
        self._lock = threading.Lock()

    @staticmethod
    def _snap_item(x):
        return {"vod_id": x[0], "vod_name": x[1], "vod_pic": x[2],
                "vod_remarks": x[3] or "HD"}

    # ---------- base contract ----------
    def getName(self):
        return "完美人妻"

    def init(self, extend=""):
        try:
            if extend and isinstance(extend, str) and extend.startswith("http"):
                host = extend.rstrip("/")
                if host not in HOSTS:
                    HOSTS.insert(0, host)
        except Exception:
            pass
        self._bg_refresh()
        return None

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|flv|mkv)(\?|$)", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def action(self, action=""):
        return ""

    def destroy(self):
        return None

    def localProxy(self, param=None):
        return [404, "text/plain", b"", {}]

    # ---------- network: urllib only, 5s per request, retry + host rediscovery ----------
    def _get_once(self, url, referer):
        req = urllib.request.Request(url, headers={
            "User-Agent": UA, "Referer": referer,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Accept-Encoding": "gzip", "Connection": "close"})
        with urllib.request.urlopen(req, timeout=5, context=_ctx()) as resp:
            data = resp.read(3000000)
            final = resp.geturl()
            enc = (resp.headers.get("Content-Encoding") or "").lower()
        if enc == "gzip" or data[:2] == b"\x1f\x8b":
            try:
                data = gzip.decompress(data)
            except Exception:
                pass
        return data.decode("utf-8", "ignore"), final

    def _fetch(self, path):
        last_err = "未知错误"
        for host in list(HOSTS) + list(HOSTS):  # each known host twice (TLS is flaky)
            try:
                text, _ = self._get_once(host + path, host + "/")
                if len(text) > 500:
                    return text, ""
                last_err = "响应过短(%d字节)" % len(text)
            except Exception as e:
                last_err = "%s: %s" % (type(e).__name__, str(e)[:100])
        # Known hosts all failed: follow the permanent entry to rediscover host.
        try:
            text, final = self._get_once(ENTRY, ENTRY)
            p = urlparse(final)
            if p.scheme and p.netloc:
                new_host = "%s://%s" % (p.scheme, p.netloc)
                if new_host not in HOSTS:
                    HOSTS.insert(0, new_host)
                    text2, _ = self._get_once(new_host + path, new_host + "/")
                    if len(text2) > 500:
                        return text2, ""
                elif len(text) > 500 and path == HOME_PATH:
                    return text, ""
            last_err = "入口跳转后仍失败(%s)" % last_err
        except Exception as e:
            last_err = "%s；入口也失败 %s: %s" % (last_err, type(e).__name__, str(e)[:80])
        return "", last_err

    # ---------- parsing ----------
    def _parse_cards(self, text):
        items, seen = [], set()
        pat = re.compile(
            r'<a href="/(\d+)\.html" title="([^"]*)">.*?<img[^>]+(?:data-original|src)="([^"]*)"'
            r'(?:.*?<em>([^<]*)</em>)?', re.S)
        for vid, title, pic, remarks in pat.findall(text or ""):
            if vid in seen:
                continue
            seen.add(vid)
            title = _clean(title)
            if not title or _bad(title):
                continue
            items.append({
                "vod_id": vid, "vod_name": title,
                "vod_pic": urljoin(HOSTS[0] + "/", html.unescape(pic)),
                "vod_remarks": _clean(remarks) or "HD",
            })
        return items

    def _parse_nav(self, text):
        classes, seen = [], set()
        nav = re.search(r'id="nav".*?</ul>', text or "", re.S)
        scope = nav.group(0) if nav else (text or "")
        for tid, name in re.findall(r'href="/vodtype/(\d+)\.html"[^>]*>([^<]+)</a>', scope):
            name = _clean(name)
            if tid in seen or tid in BANNED_TIDS or _bad(name):
                continue
            seen.add(tid)
            classes.append((tid, name))
        return classes

    def _err_item(self, reason):
        return {"vod_id": "error", "vod_name": "⚠ 加载失败：%s" % reason,
                "vod_pic": "", "vod_remarks": "返回重试"}

    def _err_page(self, pg, reason):
        return {"page": pg, "pagecount": pg, "limit": 60, "total": 1,
                "list": [self._err_item(reason)]}

    # ---------- background refresh of home snapshot ----------
    def _bg_refresh(self):
        try:
            now = time.time()
            with self._lock:
                if self._refreshing or now - self._last_refresh < 600:
                    return
                self._refreshing = True

            def work():
                try:
                    text, _ = self._fetch(HOME_PATH)
                    if text:
                        classes = self._parse_nav(text)
                        cards = self._parse_cards(text)
                        with self._lock:
                            if len(classes) >= 5:
                                self._classes = classes
                            if cards:
                                self._home_list = cards[:60]
                            self._last_refresh = time.time()
                except Exception:
                    pass
                finally:
                    with self._lock:
                        self._refreshing = False

            threading.Thread(target=work, daemon=True).start()
        except Exception:
            with self._lock:
                self._refreshing = False

    # ---------- TVBox interfaces (never raise, never blank) ----------
    def homeContent(self, filter=None):
        try:
            self._bg_refresh()
            return {"class": [{"type_id": t, "type_name": n} for t, n in self._classes],
                    "filters": {}, "list": list(self._home_list)}
        except Exception as e:
            return {"class": [{"type_id": t, "type_name": n} for t, n in SNAPSHOT_CLASSES],
                    "filters": {}, "list": [self._err_item(str(e)[:80])]}

    def homeVideoContent(self):
        try:
            self._bg_refresh()
            return {"list": list(self._home_list)}
        except Exception as e:
            return {"list": [self._err_item(str(e)[:80])]}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            tid = str(tid or "").strip()
            try:
                pg = max(1, int(pg))
            except Exception:
                pg = 1
            if tid in BANNED_TIDS:
                return self._err_page(pg, "该分类已过滤")
            path = "/vodtype/%s.html" % tid if pg == 1 else "/vodtype/%s-%d.html" % (tid, pg)
            text, err = self._fetch(path)
            if not text:
                return self._err_page(pg, err)
            items = self._parse_cards(text)[:60]
            if not items:
                return self._err_page(pg, "分类页无可显示内容（已过滤或站方改版）")
            return {"page": pg, "pagecount": pg + 1 if len(items) >= 60 else pg,
                    "limit": len(items), "total": len(items) * (pg + 1), "list": items}
        except Exception as e:
            return self._err_page(1, "%s: %s" % (type(e).__name__, str(e)[:80]))

    def detailContent(self, ids):
        try:
            vid = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
            vid = vid.strip()
            if vid == "error" or not vid.isdigit():
                return {"list": [{"vod_id": "error", "vod_name": "⚠ 加载失败",
                                  "vod_pic": "", "vod_remarks": "",
                                  "vod_content": "上一步请求失败（超时/被拦截/已过滤），返回重试即可。",
                                  "vod_play_from": "提示", "vod_play_url": "重试$error"}]}
            text, err = self._fetch("/%s.html" % vid)
            if not text:
                return {"list": [{"vod_id": vid, "vod_name": "⚠ 加载失败：%s" % err,
                                  "vod_pic": "", "vod_remarks": "",
                                  "vod_content": "详情请求失败：%s" % err,
                                  "vod_play_from": "提示", "vod_play_url": "重试$error"}]}
            m = re.search(r"<title>(.*?)</title>", text, re.S)
            title = _clean(m.group(1)) if m else vid
            title = re.sub(r"^正在播放[:：]", "", title)
            title = re.sub(r"-[^-]+-完美人妻$", "", title).strip() or vid
            if _bad(title):
                return {"list": [{"vod_id": vid, "vod_name": "⚠ 该内容已过滤", "vod_pic": "",
                                  "vod_remarks": "", "vod_content": "命中过滤规则，不显示。",
                                  "vod_play_from": "提示", "vod_play_url": "返回$error"}]}
            pic_m = re.search(r'id="__v3_p"[^>]*>([^<]+)<', text)
            pic = html.unescape(pic_m.group(1).strip()) if pic_m else ""
            play_id = vid
            u_m = re.search(r'id="__v3_u"[^>]*>([^<]+)<', text)
            raw = html.unescape(u_m.group(1).strip()) if u_m else text
            mm = re.search(r"https?://[^\s\"\'<>$#]+\.(?:m3u8|mp4)(?:\?[^\s\"\'<>$#]*)?", raw, re.I)
            if mm:
                play_id = mm.group(0)
            return {"list": [{"vod_id": vid, "vod_name": title, "vod_pic": pic,
                              "vod_remarks": "HD", "vod_content": title,
                              "vod_year": "", "vod_area": "", "vod_actor": "",
                              "vod_director": "", "type_name": "",
                              "vod_play_from": "线路1",
                              "vod_play_url": "播放$%s" % play_id}]}
        except Exception as e:
            return {"list": [{"vod_id": "error", "vod_name": "⚠ 加载失败：%s" % str(e)[:80],
                              "vod_pic": "", "vod_remarks": "", "vod_content": str(e)[:200],
                              "vod_play_from": "提示", "vod_play_url": "重试$error"}]}

    def searchContent(self, key, quick=False, pg="1"):
        try:
            key = str(key or "").strip()
            try:
                pg = max(1, int(pg))
            except Exception:
                pg = 1
            if not key or _bad(key):
                return self._err_page(pg, "关键词为空或已过滤")
            path = "/s/%s.html" % quote(key) if pg == 1 else "/s/%s-%d.html" % (quote(key), pg)
            text, err = self._fetch(path)
            if not text:
                return self._err_page(pg, err)
            items = self._parse_cards(text)[:60]
            if not items:
                return self._err_page(pg, "没搜到可显示内容")
            return {"page": pg, "pagecount": pg + 1 if len(items) >= 60 else pg,
                    "limit": len(items), "total": len(items) * (pg + 1), "list": items}
        except Exception as e:
            return self._err_page(1, "%s: %s" % (type(e).__name__, str(e)[:80]))

    def playerContent(self, flag, ids, vipFlags=None):
        header = {"User-Agent": UA, "Referer": HOSTS[0] + "/"}
        try:
            pid = str(ids[0]) if isinstance(ids, (list, tuple)) and ids else str(ids or "")
            pid = pid.strip()
            if pid.startswith("http"):
                return {"parse": 0, "jx": 0, "playUrl": "", "url": pid, "header": header,
                        "format": "application/x-mpegURL" if ".m3u8" in pid else ""}
            if pid.isdigit():
                text, err = self._fetch("/%s.html" % pid)
                if text:
                    u_m = re.search(r'id="__v3_u"[^>]*>([^<]+)<', text)
                    raw = html.unescape(u_m.group(1).strip()) if u_m else text
                    mm = re.search(r"https?://[^\s\"\'<>$#]+\.(?:m3u8|mp4)(?:\?[^\s\"\'<>$#]*)?", raw, re.I)
                    if mm:
                        url = mm.group(0)
                        return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                                "header": header,
                                "format": "application/x-mpegURL" if ".m3u8" in url else ""}
                    err = "播放页未找到直链"
                return {"parse": 1, "jx": 0, "playUrl": "",
                        "url": HOSTS[0] + "/%s.html" % pid, "header": header,
                        "msg": "直链提取失败(%s)，交壳嗅探" % err}
            return {"parse": 0, "jx": 0, "playUrl": "", "url": "", "header": header,
                    "msg": "无可播放地址，请返回重试"}
        except Exception as e:
            return {"parse": 0, "jx": 0, "playUrl": "", "url": "", "header": header,
                    "msg": "播放失败：%s" % str(e)[:80]}
