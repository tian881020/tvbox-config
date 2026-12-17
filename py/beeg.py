# -*- coding: utf-8 -*-
"""
Beeg TVBox Python 源 v1 (在线源写法, 2026-12-17 实测)
实测: beeg.com 是 CSR 空壳, 数据走 JSON API store.externulls.com:
 列表 GET /tag/videos/<slug小写>?limit>=10&offset=N (index=首页推荐, slug=分类/演员/工作室);
 栏目 GET /tag/recommends?slug=index (100个推荐标签, 过滤后+通用分类共134栏);
 详情 GET /facts/file/<file_id>; 播放 GET /video/play_url/<file_id> 返回模板串,
 拼 https://video.beeg.com/<模板串原样(含_TPL_)> 即 master m3u8(多清晰度, 签名时效现取);
 封面 https://thumbs.externulls.com/videos/<file_id>/<秒偏移>.webp?size=640x360;
 搜索: 官网走 wss://search.externulls.com, 本源用关键词转 slug 查 /tag/videos/<slug>
  (分类/演员/题材词有效, 长尾词可能无结果, 如实返回空/失败原因)。
 标题在 file.data[cd_column=sf_name].cd_value; 时长 file.fl_duration; 封面偏移 fc_facts[0].fc_thumbs。
未成年/偷拍/乱伦等分类与标题过滤; 首页快照秒开+后台刷新; 手机规格移动UA/5s单请求/12s总时限/失败显示原因。
vod_id 只存稳定 file_id。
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
    try:
        from base.spider import Spider as BaseSpider
    except Exception:
        class BaseSpider(object):
            pass

HOST = "https://beeg.com"
STORE = "https://store.externulls.com"
VIDEO = "https://video.beeg.com"
THUMBS = "https://thumbs.externulls.com"
UA = ("Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36")
BAD = re.compile(r"teen|young|youth|underage|preteen|loli|shota|school|student|babysitter|"
                 r"daughter|sister|brother|\bsis\b|\bbro\b|step|incest|family|moms?|mother|taboo|"
                 r"\bdad\b|daddy|uncle|aunt|cousin|nubile|voyeur|hidden|spy cam|rape|forced|"
                 r"sleeping|passed out|drunk|unconscious|barely legal|anime|hentai|\btiny\b|"
                 r"\b1[0-7]\s*(yo|years? old)\b|\b(18|19)\s*(yo|years? old)\b|"
                 r"萝莉|少女|学生|乱伦|偷拍|偷窥|未成年|姐姐|妹妹|妈妈|爸爸", re.I)
CATS = [('index', '首页推荐'), ('anal', 'Anal'), ('blonde', 'Blonde'), ('milf', 'MILF'), ('asian', 'Asian'), ('lesbian', 'Lesbian'), ('massage', 'Massage'), ('hardcore', 'Hardcore'), ('pov', 'POV'), ('creampie', 'Creampie'), ('amateur', 'Amateur'), ('bigtits', 'Big Tits'), ('brunette', 'Brunette'), ('ebony', 'Ebony'), ('latina', 'Latina'), ('japanese', 'Japanese'), ('chinese', 'Chinese'), ('korean', 'Korean'), ('indian', 'Indian'), ('russian', 'Russian'), ('mature', 'Mature'), ('bbw', 'BBW'), ('threesome', 'Threesome'), ('orgy', 'Orgy'), ('blowjob', 'Blowjob'), ('handjob', 'Handjob'), ('cumshot', 'Cumshot'), ('facial', 'Facial'), ('squirting', 'Squirting'), ('fetish', 'Fetish'), ('bdsm', 'BDSM'), ('cosplay', 'Cosplay'), ('public', 'Public'), ('outdoor', 'Outdoor'), ('office', 'Office'), ('wife', 'Wife'), ('girlfriend', 'Girlfriend'), ('solo', 'Solo'), ('masturbation', 'Masturbation'), ('toys', 'Toys'), ('lingerie', 'Lingerie'), ('stockings', 'Stockings'), ('redhead', 'Redhead'), ('hairy', 'Hairy'), ('pregnant', 'Pregnant'), ('interracial', 'Interracial'), ('dp', 'DP'), ('gangbang', 'Gangbang'), ('compilation', 'Compilation'), ('vr', 'VR'), ('aigenerated', 'AI-Generated'), ('comatozze', 'Comatozze'), ('sweetiefox', 'Sweetie Fox'), ('dianarider', 'Diana Rider'), ('candylove', 'Candy Love'), ('evaelfie', 'Eva Elfie'), ('juliejess', 'Julie Jess'), ('anastangel', 'Anastangel'), ('annywalker', 'Anny Walker'), ('lanarhoades', 'Lana Rhoades'), ('ruthlee', 'Ruth Lee'), ('wowgirls', 'Wow Girls'), ('shinaryen', 'Shinaryen'), ('jennykitty', 'Jenny Kitty'), ('fantasybabe', 'Fantasy Babe'), ('miu', 'Miu'), ('adulttime', 'Adult Time'), ('syndicete', 'Syndicete'), ('angelx', 'Angel X'), ('emiliabunny', 'Emilia Bunny'), ('gattouz0', 'Gattouz0'), ('404hotfound', '404HotFound'), ('pinkloving', 'PinkLoving'), ('hottiestwo', 'Hotties Two'), ('sybil', 'Sybil'), ('abelladanger', 'Abella Danger'), ('rileyreid', 'Riley Reid'), ('martinpaola', 'Martin & Paola'), ('lilkarina', 'Lil Karina'), ('ultrafilms', 'Ultra Films'), ('reislin', 'Reislin'), ('emilywillis', 'Emily Willis'), ('allinika', 'Allinika'), ('blacked', 'Blacked'), ('linamigurtt', 'Lina Migurtt'), ('angelawhite', 'Angela White'), ('letsdoeit', 'LetsDoeIt!'), ('bonnieblaze', 'Bonnie Blaze'), ('lexilore', 'Lexi Lore'), ('vixenplus', 'Vixen Plus'), ('kerabear', 'Kera Bear'), ('corychase', 'Cory Chase'), ('elsajean', 'Elsa Jean'), ('miamalkova', 'Mia Malkova'), ('yummymira', 'Yummy Mira'), ('lenapaul', 'Lena Paul'), ('katekuray', 'Kate Kuray'), ('dickforlily', 'Dick For Lily'), ('newsensations', 'New Sensations'), ('blakeblossom', 'Blake Blossom'), ('gabbiecarter', 'Gabbie Carter'), ('leahmeow', 'Leah Meow'), ('melodymarks', 'Melody Marks'), ('nikkydandeli', 'Nikky Dandeli'), ('solazola', 'SolaZola'), ('yuiwoo', 'Yuiwoo'), ('carolinajackson', 'Carolina Jackson'), ('naughtyamerica', 'Naughty America'), ('adrianachechik', 'Adriana Chechik'), ('nicoleaniston', 'Nicole Aniston'), ('carlacute', 'Carla Cute'), ('myanny', 'My Anny'), ('telarilove', 'Telari Love'), ('hotwifexxx', 'Hot Wife XXX'), ('mollylittle', 'Molly Little'), ('kenziereeves', 'Kenzie Reeves'), ('amateurtwo', 'AmateurTwo'), ('sugarykitty', 'Sugary Kitty'), ('bunnyrabbits', 'Bunny Rabbits'), ('purplebitch', 'Purple Bitch'), ('valentinanappi', 'Valentina Nappi'), ('lexiluna', 'Lexi Luna'), ('vixencom', 'Vixen'), ('annacherry', 'Anna Cherry'), ('cutiekim', 'Cutie Kim'), ('pornforce', 'Porn Force'), ('lizzywild', 'Lizzy Wild'), ('trukait', 'Tru Kait'), ('carrylight', 'Carry Light'), ('mysaaat', 'Mysaaat'), ('ginavalentina', 'Gina Valentina'), ('mollyredwolf', 'Molly Red Wolf'), ('laurenphillips', 'Lauren Phillips'), ('danidaniels', 'Dani Daniels')]
SNAP_B64 = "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"
PAGE = 36


class Spider(BaseSpider):
    def __init__(self):
        try: super(Spider, self).__init__()
        except Exception: pass
        self.host = HOST
        self.headers = {"User-Agent": UA, "Referer": HOST + "/", "Origin": HOST,
                        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8"}
        self._cache = {}
        self._snap = None

    def getName(self): return "Beeg"
    def init(self, extend=""): pass
    def isVideoFormat(self, url): return bool(re.search(r"\.(m3u8|mp4)(\?|$)", url or "", re.I))
    def manualVideoCheck(self): return False
    def getDependence(self): return []
    def localProxy(self, param): return [404, "text/plain", b"", {}]
    def action(self, action): return None
    def destroy(self): pass

    def _get(self, url, deadline=None):
        hit = self._cache.get(url)
        if hit and time.time() - hit[0] < 300:
            return hit[1]
        last = None
        for _ in range(2):
            if deadline and time.time() > deadline:
                break
            try:
                if requests is not None:
                    r = requests.get(url, headers=self.headers, timeout=5)
                    if r.status_code != 200:
                        raise IOError("HTTP %s" % r.status_code)
                    text = r.text
                else:
                    req = urllib.request.Request(url, headers=self.headers)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        text = resp.read().decode("utf-8", "ignore")
                if not text.strip():
                    raise IOError("空响应")
                self._cache[url] = (time.time(), text)
                return text
            except Exception as e:
                last = e
        raise last or IOError("超时")

    def _videos(self, slug, pg, deadline):
        slug = urllib.parse.quote(str(slug).strip().lower(), safe=",")
        url = "%s/tag/videos/%s?limit=%d&offset=%d" % (STORE, slug, PAGE, (pg - 1) * PAGE)
        data = json.loads(self._get(url, deadline))
        if not isinstance(data, list):
            raise IOError("接口格式异常")
        out, seen = [], set()
        for x in data:
            c = self._card(x)
            if c and c["vod_id"] not in seen:
                seen.add(c["vod_id"]); out.append(c)
        return out, len(data)

    def _card(self, x):
        try:
            f = x.get("file") or {}
            fid = f.get("id")
            title = ""
            for d in f.get("data") or []:
                if d.get("cd_column") == "sf_name":
                    title = (d.get("cd_value") or "").strip()
            if not fid or not title or BAD.search(title):
                return None
            tags = [t.get("tg_name") or "" for t in x.get("tags") or []]
            if any(BAD.search(t) for t in tags):
                return None
            thumbs = ((x.get("fc_facts") or [{}])[0].get("fc_thumbs") or [0])
            off = thumbs[len(thumbs) // 3] if thumbs else 0
            dur = int(f.get("fl_duration") or 0)
            rem = "%d:%02d" % (dur // 60, dur % 60)
            if f.get("fl_height"):
                rem = "%dp %s" % (f["fl_height"], rem)
            return {"vod_id": str(fid), "vod_name": html.unescape(title),
                    "vod_pic": "%s/videos/%s/%s.webp?size=640x360" % (THUMBS, fid, off),
                    "vod_remarks": rem}
        except Exception:
            return None

    def _classes(self):
        return [{"type_id": k, "type_name": v} for k, v in CATS]

    def _snapshot(self):
        if self._snap is None:
            try:
                self._snap = json.loads(zlib.decompress(base64.b64decode(SNAP_B64)).decode())
            except Exception:
                self._snap = {"class": self._classes(), "list": []}
        return self._snap

    def homeContent(self, filter=None):
        snap = self._snapshot()
        def refresh():
            try: self._videos("index", 1, time.time() + 12)
            except Exception: pass
        threading.Thread(target=refresh, daemon=True).start()
        return {"class": snap.get("class") or self._classes(), "filters": {},
                "list": snap.get("list") or []}

    def homeVideoContent(self):
        try:
            lst, _ = self._videos("index", 1, time.time() + 12)
            return {"list": lst[:24]} if lst else {"list": self._snapshot().get("list") or []}
        except Exception:
            return {"list": self._snapshot().get("list") or []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1))
        slug = str(tid or "index")
        if BAD.search(slug):
            return {"list": [{"vod_id": "err", "vod_name": "该分类已过滤", "vod_pic": "",
                              "vod_remarks": ""}], "page": pg, "pagecount": pg, "limit": 1, "total": 1}
        try:
            lst, raw = self._videos(slug, pg, time.time() + 12)
            if not lst:
                raise IOError("无内容(过滤后为空或已到尾页)")
            return {"list": lst, "page": pg,
                    "pagecount": pg + 1 if raw >= PAGE else pg,
                    "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "加载失败: %s" % e,
                              "vod_pic": "", "vod_remarks": "重试"}],
                    "page": pg, "pagecount": pg, "limit": 1, "total": 1}

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        vid = str(vid or "").strip()
        deadline = time.time() + 12
        try:
            if not vid.isdigit():
                raise IOError("无效ID")
            x = json.loads(self._get("%s/facts/file/%s" % (STORE, vid), deadline))
            card = self._card(x)
            if not card:
                raise IOError("内容已过滤或不存在")
            tags = [t for t in (t.get("tg_name") or "" for t in x.get("tags") or [])
                    if t and not BAD.search(t)]
            vod = {"vod_id": vid, "vod_name": card["vod_name"], "vod_pic": card["vod_pic"],
                   "vod_remarks": card["vod_remarks"], "vod_actor": " ".join(tags[:6]),
                   "vod_content": card["vod_name"],
                   "vod_play_from": "Beeg", "vod_play_url": "播放$" + vid}
            slug = ""
            for t in x.get("tags") or []:
                s = (t.get("tg_slug") or "").strip().lower()
                if s and not BAD.search(s):
                    slug = s; break
            if slug and time.time() < deadline - 2:
                try:
                    rel, _ = self._videos(slug, 1, deadline)
                    rel = [c for c in rel if c["vod_id"] != vid][:12]
                    if rel:
                        vod["vod_play_from"] += "$$$相关推荐"
                        vod["vod_play_url"] += "$$$" + "#".join(
                            "%s$%s" % (c["vod_name"][:24].replace("$", "").replace("#", ""),
                                       c["vod_id"]) for c in rel)
                except Exception:
                    pass
            return {"list": [vod]}
        except Exception as e:
            return {"list": [{"vod_id": vid, "vod_name": "加载失败: %s" % e, "vod_pic": "",
                              "vod_play_from": "Beeg", "vod_play_url": "重试$" + vid}]}

    def searchContent(self, key, quick=False, pg="1"):
        pg = max(1, int(pg or 1))
        key = str(key or "").strip()
        if not key or BAD.search(key):
            return {"list": [{"vod_id": "err", "vod_name": "搜索词已过滤或为空", "vod_pic": ""}],
                    "page": pg, "pagecount": pg}
        slug = re.sub(r"[^a-z0-9]+", "", key.lower())
        deadline = time.time() + 12
        try:
            lst, raw = self._videos(slug, pg, deadline)
            if not lst and " " in key:
                for word in key.lower().split():
                    w = re.sub(r"[^a-z0-9]+", "", word)
                    if len(w) < 3 or BAD.search(w):
                        continue
                    lst, raw = self._videos(w, pg, deadline)
                    if lst:
                        break
            if not lst:
                return {"list": [{"vod_id": "err",
                                  "vod_name": "无结果: Beeg按分类/演员/题材词搜索, 换个英文词试试",
                                  "vod_pic": ""}], "page": pg, "pagecount": pg}
            return {"list": lst, "page": pg,
                    "pagecount": pg + 1 if raw >= PAGE else pg,
                    "limit": len(lst), "total": 99999}
        except Exception as e:
            return {"list": [{"vod_id": "err", "vod_name": "搜索失败: %s" % e, "vod_pic": ""}],
                    "page": pg, "pagecount": pg}

    def playerContent(self, flag, ids, vipFlags=None):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        vid = str(vid or "").strip()
        try:
            if not vid.isdigit():
                raise IOError("无效ID")
            tpl = self._get("%s/video/play_url/%s" % (STORE, vid), time.time() + 12).strip()
            if ".m3u8" not in tpl:
                raise IOError("无播放地址")
            url = VIDEO + "/" + tpl.lstrip("/")
            return {"parse": 0, "jx": 0, "playUrl": "", "url": url,
                    "header": {"User-Agent": UA, "Referer": HOST + "/"},
                    "format": "application/x-mpegURL"}
        except Exception as e:
            return {"parse": 1, "jx": 0, "playUrl": "", "url": HOST + "/" + vid,
                    "header": {"User-Agent": UA}, "msg": "解析失败: %s" % e}
