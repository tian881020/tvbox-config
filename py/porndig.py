# -*- coding: utf-8 -*-
"""
PornDig TVBox Python 源 v1 (2026-12-17 实测)
www.porndig.com SSR; 首页43卡; 分类 /channels/<id>/<slug> 翻页 /page/N (36卡/页),
最新 /video/ 翻页 /video/page/N; 搜索 /videos/s=<词> 翻页 /page/N (精确分类词会
重定向到分类页); 详情 /videos/<id>/ 自动跳 slug 页, 页内 iframe
videos.porndig.com/player/index/... 播放页 player_args.src 含 DASH mpd 与
AV1/H264 多清晰度 mp4 (360-1080, 签名 expires 现取勿缓存), 优先 H264 最高档;
卡片 data-post_id/data-post_duration + h2标题 + image-cdn thumbs 封面。
未成年/偷拍/乱伦/强奸/泄露分类不设+标题BAD过滤+搜索词过滤;
首页快照秒开+后台刷新; 移动UA/5s单请求/12s总时限/失败显示原因/失败不缓存;
vod_id 只存稳定数字id; 详情第二线路相关推荐。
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

HOST = "https://www.porndig.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|young|youth|underage|preteen|loli|shota|school|student|babysitter|"
                 r"daughter|sister|brother|\bsons?\b|\bsis\b|\bbro\b|step|incest|family|\bmoms?\b|mother|taboo|"
                 r"\bdad\b|daddy|uncle|aunt|cousin|voyeur|hidden|spy cam|spying|upskirt|rape|forced|violent|"
                 r"sleeping|passed out|drunk|unconscious|barely legal|leaked|virgin|"
                 r"\b1[0-7]\s*(yo|years? old)\b|萝莉|少女|学生|乱伦|偷拍|偷窥|未成年|强奸", re.I)
CATS = [('latest', '最新'), ('33/anal', '肛交'), ('91/arab', '阿拉伯'), ('38/asian', '亚洲'), ('46/bbw', '丰满'), ('55/bondage-bdsm', '捆绑BDSM'), ('1240/beach-porn', '海滩'), ('1198/big-ass', '美臀'), ('43/big-boobs', '巨乳'), ('802/big-dick', '大屌'), ('45/black', '黑人'), ('878/black-booty', '黑臀'), ('36/blonde', '金发'), ('52/blowjob', '口交'), ('63/brunette', '褐发'), ('59/bukkake', '颜射'), ('1226/cfnm', 'CFNM'), ('87/casting-porno', '试镜'), ('1127/compilation', '合集'), ('1233/cosplay', '角色扮演'), ('47/creampie', '内射'), ('1236/cuckold', '绿帽'), ('35/cum-swallowing', '吞精'), ('799/cumshot', '射精'), ('1173/cunnilingus', '舔阴'), ('80/deep-throat', '深喉'), ('73/domination', '支配'), ('64/double-penetration', '双插'), ('83/emo-gothic', '哥特'), ('1243/erotic', '情色'), ('1117/european', '欧洲'), ('803/exhibitionist', '暴露'), ('807/extreme', '极端'), ('50/facial-ejaculation', '颜射2'), ('65/female-friendly', '女性向'), ('1225/femdom', '女支配'), ('57/fetish', '恋物'), ('66/fist-fucking', '拳交'), ('875/foot-fetish', '足交'), ('882/full-hd', '全高清'), ('82/gangbang', '群交'), ('1199/gloryhole', '隔墙'), ('85/golden-shower', '尿'), ('814/grandma', '老年'), ('855/hairy-pussy', '毛'), ('1235/hardcore', '硬核'), ('51/hentai', '动漫'), ('1230/hentai-3d', '3D动漫'), ('1231/hentai-uncensored', '无码动漫'), ('53/interracial', '跨种族'), ('54/latina', '拉丁'), ('40/lesbian', '女同'), ('39/milf', '熟女'), ('74/massage', '按摩'), ('48/masturbation', '自慰'), ('41/mature', '成熟'), ('877/midgets', '侏儒'), ('93/natural-big-tits', '天然巨乳'), ('1234/nurse', '护士'), ('1175/oil', '油'), ('42/orgy', '派对'), ('884/outdoor', '户外'), ('58/pov', '第一视角'), ('879/pornstar', '明星'), ('860/pregnant', '孕妇'), ('60/redhead', '红发'), ('1125/rimming', '舔肛'), ('815/secretary', '秘书'), ('856/sextoys', '玩具'), ('75/sexy-lingerie', '内衣'), ('67/small-tits', '贫乳'), ('822/smoking', '吸烟'), ('805/soft', '软色'), ('1178/solo', '独演'), ('68/squirters', '潮吹'), ('816/stockings', '丝袜'), ('819/strapon', '穿戴'), ('1043/threesome', '三人'), ('86/tit-wank', '乳交'), ('1172/uhd-4k', '4K'), ('850/vintage', '复古'), ('70/webcam', '直播秀'), ('90/xxx-scenario', '剧情'), ('84/uniforms', '制服'), ('71/bisexual', '双性')]
SNAP_B64 = "eJytWcty2zgW/RWMN9k4Ed+ktHMeM5kkTqfiVHoxNTUFkpCIFkmoANKyemr+fc4FJVvFRzkWe2NZkkvG8T2vC//rv1f3Kv+PzK9W7MqLHDdaXl0z+1rNK0Gv3qSilJyZNtsaxuucmUwLXuF7wwqh2U6LpjngmWEb0Ri2U22di/z0MTuZ0acUTbMzq8VCVnwjXmd5/WandJ3LzZtMVYumaKvULDzHixauuwhjPwm9he85D27iLNw3f+w2p8/TouJ6a+gzg2gVeFf/u2Y9EI4X9kF85BoHFw9sL5uCZW3FZM2aQrBKtXjhNbvlWvKa02MjHyzOTy2v2Zc2K9Q8LIETxc9jcVdePMASxkkc97HcipLXUrBbVWsljoP5zNMDu6vV/pVhqdywtOTZlmUKX/AGId0pVV4MxEkAxHWW4SOQrJQ7MwknWTnO2GRid0CvUjxIw35wwZq2Udqwj/xPUQKd0oKmVKiG7cAuqWreCFYKk2JSjE56+WCcaBFGSeLHfTzJBCDXG0MUBL7r9BHdCS1qwe4kHiyR3hUl5nTXauimZKkiBqpKMFCPRHREdCGWcOGAZP7S9YI+luVLhhPGjj+QzVfe8BJUe6uV2h71DSsoVFvmkL5uUwuwkeQARES21qpin0RdyzV+4PdCNmLmkNykT7rwhaQLoz6uf0hQrAQuKClTbNcCl6oJWqP57rXq5ra2yrrJc2nwyk+Vb/lcwoXuTAFFfh/LO15JdtdoAOL22N9FdWDfW1Awh3PfYwzciojeU7I8sK+tbmEJWggDGs6FFEQzITkD2t3BrnIlTP2qYQW/F0zUqt0UMOtawMwwMN552hHggW3awzUzCtQ8GuLllu1Q/DjLJzV5U5aQrPyhZZPJDWb0tlTIRHa3PZRcg0kPgNWlJzyt1XAFSAjGjejMZL1h+0KCnZBbQ8+IhzMC9eR1A++eGtS414VJHAUD995pWbJvXJoSk4GPcyAVnXqEKGFucouJiNq0vAT1Km6AN+WEa2YYucmyB2hyUP5YTwiTMBkYw4eKBPKjwG/uUNCM1loKfNsaYaM1l2WujKVhKbhpEVPgYmVEeS8u510HKjpL2KnxeNHKCcbg+IPu9oVrzn6rj4Xmm1YPBxrWRowdvetGeC71EeNsMM+LyHdX/giYOA6HXKvRz96VHLmKB9Xmht3LXKjXGagFNbUpmk6nHFIMKeeTukdV+KR0fnG+nsD4QV8/8cviNQ4H4/lRaNViEuwDefd3+LG4RnjuRfknoqntWig3laxtVCFe4YaE61SC0GjnwvKTX1TROKwEtaEP69tvP+HMYoeIUbx5pBVLBW8buW5LdmPo9J9lhaSir/NAwHD7GTRVEdxwFYZDFNFymQxyVaEZfFH3okSJvmYfqgojUkZ2vnBeUun5e1oefgqzU6V8HI/Sm8NM2/YG0F7W6hLHH1TurzJTIN17ZQrJ9rxujlEk5KZIlSZnM40ktsHQ7QpB07RdHD/WTXUmrDgZtAb/JbgC6g19XJ/xdy+2iuWayxppam3Bso/ObbYSlS8/bnxr4ExLtf9DpZfaHJq3vwixAZx79tT+EK285UhX8Ibrw4+9Il2j00hNAYrmbUsADQZv0TzMaXtFXRWioYGhK8ztCd3i7S+fJuM6UxHkrXx/SDbi66D66DYTtu4QrXZYgXK7ZBf8Fa0+G8xJZJyy1V4mtMbYHmEqTO9yknkgmb+MzwYzJZvAX7nDFheAoINa+gF/crvC/Z23tYWExYH2BjsKrLHCNCg89UagMBBcGgjBQr6uLycZLC6MQs9/thjEK3/EAUJ3uDPc1IqwsBw9OuNNVhDDOos2tChsoCSm1uwOb3B9EDPC004i8s9uc6Ipb16OXoEgYQYaQRXAX5jqJhol1p99oaxQTKecXAtjIHUy5ppDE3YnsMFJdbSBr81OnCdAwRQe9LSR2hk6wyLwz+Z4fHs+Wp8PWdt0jVrgRPpMPDQ3q5s9yg9TO1G/mTkdzzubzlSr8YOVmwzRLP0RySuVYiFtN6ARXRbskS9qz/a0A2mKf9kQsJNAYAVNJ/zLccTAsQzCM71PLjfRyo+GOLxlOGDZe76v2e9IDRxe0gUBeVRZkjBoo9b1obsPJcqlGgt304i/XYghsPaLkpm4z+rcjVfOSIkBsQYl5oxK2/o0COLS40aWcRLLyaUYRlHMuhQ4Msp/nlHQe+iO+dVQH48+RMFH9fKkZ9tO7BVUgTf/qoX56FnJL3hWsAqHbAriyBuogi462VvkNXJvL9KMV5ZULfZLfq+0bITN+P3JjkWtNLqKmbeLnfIjcZ94NVWOfX/lD0tK6MfLwZ58t6feccvp3s/eCmKrr+GzCMNuAyPZZ9wQEDKsVOWXqju0ygiXS9/pVcaprjXeGJNweJX+0Yo47W5nbuWWH7CHraVpjnd/T5UEYU93S3te9tvXzHtb3+3DmpS9s3JHSlcSL4f5XqljoNMRzTWWrNre0HRurNbrx6kcLczagWxmWHC3Tkb9dXLyFiMYrZDIk4H63x69FXzLeSmwaN3gYxR8rM0K8eRdxwVlLTUGaFQ5498DNk+isH/DNO0DkM6IJWPPGVn6zzfhe76BtZUwXYgGwfIFTlCTMdhrzVxkSvMGwurWGA5ocycU/ur/cJCU4SjfkkHMdKf+Tue066RNmJyKf3u2gdHxD0c9pX/pXaAf/uoltNstYv/+P7r9Hm8="


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/",
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._snap = None
        self._detail = {}

    def getName(self):
        return "PornDig"

    def init(self, extend=""):
        if extend and "." in str(extend) and "=" not in str(extend):
            h = str(extend).strip()
            self.host = (h if h.startswith("http") else "https://" + h).rstrip("/")
            self.headers["Referer"] = self.host + "/"
        return None

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|mpd)(\?|$)", url or "", re.I))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def localProxy(self, param):
        return [404, "text/plain", b"", {}]

    def action(self, action=""):
        return ""

    def destroy(self):
        pass

    def _get(self, path, deadline=None, referer=None):
        url = path if path.startswith("http") else self.host + path
        hit = self._cache.get(url)
        if hit and time.time() - hit[0] < 300:
            return hit[1]
        headers = dict(self.headers)
        if referer:
            headers["Referer"] = referer
        last = None
        for _ in range(2):
            if deadline and time.time() > deadline:
                break
            try:
                if requests is not None:
                    r = requests.get(url, headers=headers, timeout=5)
                    if r.status_code != 200:
                        raise IOError("HTTP %s" % r.status_code)
                    text = r.text
                else:
                    req = urllib.request.Request(url, headers=headers)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        if resp.status != 200:
                            raise IOError("HTTP %s" % resp.status)
                        text = resp.read().decode("utf-8", "ignore")
                if not text.strip():
                    raise IOError("空响应")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("请求超时(12s总时限)")

    def _cards(self, text):
        out, seen = [], set()
        for chunk in re.split(r'(?=data-post_id=")', text):
            m = re.match(r'data-post_id="(\d+)"\s+data-post_duration="(\d+)"', chunk)
            if not m:
                continue
            vid, dur = m.groups()
            tm = (re.search(r'<h2[^>]*><a href="/videos/\d+/[^"]+">([^<]+)</a>', chunk)
                  or re.search(r'href="/videos/\d+/[^"]+" alt="([^"]+)"', chunk))
            pm = re.search(r'(https://image-cdn\.porndig\.com/thumbs/[^"\s]+?\.jpg)', chunk)
            if not tm or vid in seen:
                continue
            name = html.unescape(tm.group(1)).strip()
            if not name or BAD.search(name):
                continue
            seen.add(vid)
            sec = int(dur)
            ds = ("%d:%02d:%02d" % (sec // 3600, sec % 3600 // 60, sec % 60)
                  if sec >= 3600 else "%d:%02d" % (sec // 60, sec % 60))
            out.append({"vod_id": vid, "vod_name": name,
                        "vod_pic": pm.group(1) if pm else "", "vod_remarks": ds})
        return out

    def _fail(self, pg, e):
        msg = "加载失败: %s" % (str(e)[:80] or e.__class__.__name__)
        return {"page": pg, "pagecount": pg, "limit": 1, "total": 1,
                "list": [{"vod_id": "no_data", "vod_name": msg,
                          "vod_pic": "", "vod_remarks": "点返回重试"}]}

    def _page(self, cards, pg):
        return {"page": pg, "pagecount": pg + 1 if cards else pg,
                "limit": len(cards) or 1, "total": 9999, "list": cards}

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(
                    base64.b64decode(SNAP_B64)).decode("utf-8"))
            except Exception:
                self._snap = []
        return self._snap

    def _refresh_home(self):
        try:
            cards = self._cards(self._get("/", deadline=time.time() + 12))
            if cards:
                self._snap = cards[:36]
        except Exception:
            pass

    def homeContent(self, filter=None):
        threading.Thread(target=self._refresh_home, daemon=True).start()
        return {"class": [{"type_id": k, "type_name": v} for k, v in CATS],
                "filters": {}, "list": self._snapshot()}

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        tid = str(tid or "latest")
        deadline = time.time() + 12
        try:
            if BAD.search(tid):
                raise IOError("该分类已过滤")
            if tid == "latest":
                path = "/video/" if pg == 1 else "/video/page/%d" % pg
            elif re.match(r"^\d+/[a-z0-9\-]+$", tid):
                path = "/channels/" + tid
                if pg > 1:
                    path += "/page/%d" % pg
            else:
                raise IOError("未知分类")
            cards = self._cards(self._get(path, deadline))
            if not cards:
                raise IOError("列表为空(可能被站点拦截)")
            return self._page(cards, pg)
        except Exception as e:
            return self._fail(pg, e)

    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        deadline = time.time() + 12
        try:
            if not str(key or "").strip():
                raise IOError("搜索词为空")
            if BAD.search(str(key)):
                raise IOError("该搜索词已过滤")
            path = "/videos/s=" + urllib.parse.quote_plus(str(key).strip())
            if pg > 1:
                path += "/page/%d" % pg
            cards = self._cards(self._get(path, deadline))
            if not cards:
                raise IOError("无搜索结果")
            return self._page(cards, pg)
        except Exception as e:
            return self._fail(pg, e)

    def _detail_data(self, vid, deadline):
        hit = self._detail.get(vid)
        if hit and time.time() - hit[0] < 90:
            return hit[1]
        text = self._get("/videos/%s/" % vid, deadline)
        title = ""
        m = re.search(r"<title>([^<]+)</title>", text)
        if m:
            title = re.sub(r"\s*-\s*PornDig\.com\s*$", "", html.unescape(m.group(1))).strip()
        pic = ""
        m = re.search(r'"thumbnailUrl":"([^"]+)"', text)
        if m:
            pic = m.group(1).replace("\\/", "/")
        dur = ""
        m = re.search(r'"duration":"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?"', text)
        if m:
            sec = int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)
            dur = ("%d:%02d:%02d" % (sec // 3600, sec % 3600 // 60, sec % 60)
                   if sec >= 3600 else "%d:%02d" % (sec // 60, sec % 60))
        player = ""
        m = re.search(r'<iframe[^>]+src="(https://videos\.porndig\.com/player/index/[^"]+)"', text)
        if m:
            player = html.unescape(m.group(1))
        related = [c for c in self._cards(text) if c["vod_id"] != vid][:20]
        data = {"title": title or vid, "pic": pic, "dur": dur,
                "player": player, "related": related}
        if player:
            self._detail[vid] = (time.time(), data)
        return data

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = re.sub(r"\D", "", vid)
        deadline = time.time() + 12
        try:
            if not vid:
                raise IOError("id为空")
            d = self._detail_data(vid, deadline)
            if BAD.search(d["title"]):
                raise IOError("该内容已过滤")
            if not d["player"]:
                raise IOError("详情无播放数据(可能地区不可用)")
            play_from, play_url = "PornDig", "播放$" + vid
            if d["related"]:
                rel = "#".join("%s$%s" % (re.sub(r"[$#]", " ", c["vod_name"])[:60],
                                           c["vod_id"]) for c in d["related"])
                play_from += "$$$相关推荐"
                play_url += "$$$" + rel
            vod = {"vod_id": vid, "vod_name": d["title"], "vod_pic": d["pic"],
                   "vod_remarks": d["dur"], "vod_content": "",
                   "vod_play_from": play_from, "vod_play_url": play_url}
            return {"list": [vod]}
        except Exception as e:
            msg = "加载失败: %s" % (str(e)[:80] or e.__class__.__name__)
            return {"list": [{"vod_id": vid or "no_data", "vod_name": msg,
                              "vod_pic": "", "vod_remarks": "",
                              "vod_play_from": "PornDig",
                              "vod_play_url": "播放$" + (vid or "no_data")}]}

    def playerContent(self, flag, ids, vipFlags=None):
        if isinstance(ids, (list, tuple)):
            vid = str(ids[0]) if ids else ""
        else:
            vid = str(ids or "")
        vid = re.sub(r"\D", "", vid)
        deadline = time.time() + 12
        try:
            if not vid:
                raise IOError("id为空")
            d = self._detail_data(vid, deadline)
            if not d["player"]:
                raise IOError("无播放器地址")
            text = self._get(d["player"], deadline,
                             referer=self.host + "/videos/%s/" % vid)
            # player_args.src: H264/AV1 多清晰度 mp4 + DASH mpd; 优先 H264 最高档
            opts = []
            for src, label in re.findall(
                    r'"src":"(https:[^"]+?\.mp4[^"]*)"[^}]*?"label":"(\d+)p"', text):
                url = src.replace("\\/", "/")
                opts.append((0 if "_h264_" in url else 1, -int(label), url))
            if not opts:
                m = re.search(r'"src":"(https:[^"]+?\.mpd[^"]*)"', text)
                if m:
                    opts.append((2, 0, m.group(1).replace("\\/", "/")))
            if not opts:
                raise IOError("播放页无直链")
            opts.sort()
            return {"parse": 0, "jx": 0, "playUrl": "", "url": opts[0][2],
                    "header": {"User-Agent": UA, "Referer": self.host + "/"}}
        except Exception as e:
            return {"parse": 1, "jx": 0, "playUrl": "",
                    "url": self.host + "/videos/%s/" % (vid or ""),
                    "header": {"User-Agent": UA, "Referer": self.host + "/"},
                    "msg": "加载失败: %s" % (str(e)[:80] or e.__class__.__name__)}
