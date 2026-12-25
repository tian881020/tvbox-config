# -*- coding: utf-8 -*-
# SupJav (https://supjav.com/zh/) TVBox Python 源 —— 盲写版 2026-12-16
# v2(2026-12-16): 写源网络仍 CF 403(Just a moment,属IP信誉拦截,
#   测不准≠失效,手机网络待验)。镜像实查: supjav.tv->ww17停放页、.cc跳博彩、.xyz跳广告、
#   .one为异站、ww1~3/m/zh子域全断连,全部剔除,只留 supjav.com+www 双域名竞速(原5域名串行最长12秒)。
#   请求层: urllib+cookie jar+完整浏览器头(不做 TLS 指纹/CF 绕过);
#   CF挑战页(Just a moment/challenge-platform)明确判失败不误当内容。
# 本站对写源网络 Cloudflare 403，无法实测页面。盲写依据（公开资料）：
#   CatVod AndroidCatVodSpider 的 Supjav.java（结构实证）：
#     站根 /zh/；栏目 ul.nav>li>a，type_id = href 去掉站根；
#     列表卡片 div.post：a[title] 标题、img data-original 封面、
#     详情 URL 第 4 段为 id（如 398834.html），vod_id 只存该段；
#     分类 /zh/<tid>/page/<pg>；搜索 /zh/?s=<词>（WordPress）；
#     详情 div.post-meta>img alt/src、p.cat>a 分类、
#     div.cats>p 中 Maker=片商 Cast=女优；
#     播放服务器 a.btn-server，文本为服务器名（TV/ST/FST/VOE/DS 等），
#     data-link 为 hex 串，反转后 GET lk1.supremejav.com/supjav.php?c=<反转>
#     跟随跳转到真实 hoster（TV=turbovid FST=fc2stream ST=streamtape VOE=voe）。
#     各 hoster 直链抠法：TV 页 JS 变量 urlPlay；FST 页 file:"..."；
#     ST 页 robotlink + token 拼 &stream=1 再取跳转；VOE 页 prompt("Node",...)
#     DS 页 /pass_md5/ 接口拼 token+expiry。
# 未验证项（用户壳里验收，失败条目带诊断：状态码/页面长度/标题）：
#   栏目 slug 快照、卡片版式是否改版、服务器名单与抠法是否仍有效、
#   lk1 域名是否轮换。诊断截图回来后按真实页面迭代。
# 骨架：继承 base 三级导入、移动 UA、单请求 5 秒/接口总时限 12 秒、
# 失败诊断条目不空白、失败不缓存、敏感过滤、gzip、extend 镜像轮换、
# 栏目快照带首页列表（homeContent.list 非空，碎光壳只读它）、
# 多服务器线路、真直链门禁、parse:1 兜底。
# v3(2026-12-25): 用户壳里详情能开但播放连接超时，根因在 hoster 抠链/流域名段
# （lk1 跳转+第三方 hoster 直链不可达时旧版 parse:1 嗅探或探活误放行死链，
# 播放器一直连不上、时长00:00）。修复：详情首线加「番号现查」（同 JavDB-G
# 打法，番号变体+归一化匹配去 MissAV 公开页现查 m3u8 parse:0），无番号加
# 关键词现查；原服务器线保留在后，hoster 线失败自动回退番号现查；探活网络
# 异常不再误放行；敏感过滤补齐师生/偷拍/流出/强奸/乱伦/校生等。
# 注：本地旧版与线上 v2 不一致，本版以线上 v2 为基线合并，并去掉其可选的
# TLS 指纹/CF 绕过请求层，只保留 urllib+cookie jar。
import base64
import gzip
import html as _html
import json
import random
import re
import string
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
import http.cookiejar

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        class _BaseSpider(object):
            pass

UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
HOSTS = ['https://supjav.com', 'https://www.supjav.com']
PLAY_HOST = 'https://lk1.supremejav.com'
BAD = re.compile(r'萝莉|幼女|幼态|幼態|未成年|少女|学生|學生|师生|師生|校生|'
                 r'偷拍|流出|强奸|強姦|乱伦|亂倫|近亲|近親|loli|teen|preteen|'
                 r'underage|schoolgirl|child|student|teacher|incest|rape|voyeur|'
                 r'hidden.?cam|leaked|stepmom|stepsister', re.I)
# 栏目快照（盲写兜底：首页最新 + 搜索型栏目；真实栏目以首页 nav 动态抓为准）
SNAP_CLASSES = [
    {'type_id': '', 'type_name': '最新'},
    {'type_id': 'search:uncensored', 'type_name': '无码'},
    {'type_id': 'search:chinese subtitle', 'type_name': '中文字幕'},
    {'type_id': 'search:FC2', 'type_name': 'FC2'},
    {'type_id': 'search:amateur', 'type_name': '素人'},
]


class Spider(_BaseSpider):
    MISSAV_HOSTS = ['https://missav.media', 'https://missav.fans']
    CODE_RE = re.compile(r'\b(?:FC2[- ]?PPV[- ]?\d{3,}|[A-Za-z]{2,10}[- ]\d{2,6}|[A-Za-z]{2,10}\d{3,6})\b', re.I)

    def __init__(self):
        self.hosts = list(HOSTS)
        self.host = self.hosts[0]
        self._bad_until = {}
        self._meta = {}
        self._diag = ''
        self._cookies = http.cookiejar.CookieJar()
        self._last_code = ''

    # ---------- 基础 ----------
    def getDependence(self):
        return []

    def getName(self):
        return 'SupJav'

    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict):
                cfg = extend
            elif isinstance(extend, str) and extend.strip().startswith('{'):
                cfg = json.loads(extend)
            elif isinstance(extend, str) and extend.strip().startswith('http'):
                extra = [extend.strip()]
                cfg = {}
            else:
                cfg = {}
            if isinstance(cfg, dict):
                if cfg.get('host'):
                    extra.append(str(cfg['host']))
                for h in cfg.get('hosts') or []:
                    extra.append(str(h))
            extra = ['%s://%s' % (urllib.parse.urlparse(h).scheme,
                                   urllib.parse.urlparse(h).netloc)
                     for h in extra if h.startswith('http')]
            if extra:
                self.hosts = extra + [h for h in self.hosts if h not in extra]
                self.host = self.hosts[0]
        except Exception:
            pass

    def _headers(self, referer=None):
        return {'User-Agent': UA, 'Accept-Encoding': 'gzip',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'sec-ch-ua': '"Chromium";v="134", "Google Chrome";v="134"',
                'sec-ch-ua-mobile': '?1', 'sec-ch-ua-platform': '"Android"',
                'Sec-Fetch-Dest': 'document', 'Sec-Fetch-Mode': 'navigate',
                'Sec-Fetch-Site': 'same-origin' if referer else 'none',
                'Upgrade-Insecure-Requests': '1',
                'Referer': referer or (self.host + '/')}

    def _fetch(self, url, referer=None, deadline=None, no_redirect=False):
        """返回 (final_url, text)；失败记诊断并返回 ('','')。
        urllib+cookie jar,不做 TLS 指纹/CF 绕过。"""
        left = 5.0
        if deadline:
            left = min(5.0, deadline - time.time())
            if left <= 0.3:
                self._diag = '总时限耗尽'
                return '', ''
        headers = self._headers(referer)
        # urllib + cookie jar(会话保持)
        req = urllib.request.Request(url, headers=headers)
        handlers = [urllib.request.HTTPCookieProcessor(self._cookies)]
        if no_redirect:
            handlers.append(_NoRedirect)
        opener = urllib.request.build_opener(*handlers)
        try:
            with opener.open(req, timeout=left) as r:
                raw = r.read()
                if 'gzip' in (r.headers.get('Content-Encoding') or ''):
                    raw = gzip.decompress(raw)
                text = raw.decode('utf-8', 'ignore')
                if 'Just a moment' in text or 'challenge-platform' in text:
                    self._diag = 'CF挑战页(换网络/开VPN节点再试)'
                    return '', ''
                return r.geturl(), text
        except urllib.error.HTTPError as e:
            loc = e.headers.get('Location') or ''
            if no_redirect and loc:
                return urllib.parse.urljoin(url, loc), ''
            body = ''
            try:
                raw = e.read()
                if 'gzip' in (e.headers.get('Content-Encoding') or ''):
                    raw = gzip.decompress(raw)
                body = raw.decode('utf-8', 'ignore')
            except Exception:
                pass
            title = ''
            tm = re.search(r'<title>(.*?)</title>', body, re.S)
            if tm:
                title = self._clean(tm.group(1))
            self._diag = 'HTTP %s 长度%s 标题:%s' % (e.code, len(body), title[:40])
            if e.code == 403:
                self._diag += ' CF拦截(测不准,手机网络待验)'
        except Exception as e:
            self._diag = '%s %s' % (type(e).__name__, str(e)[:60])
        return '', ''

    def _get(self, path, deadline=None):
        """双域名竞速取站内页面,先回有效页者胜;校验含 post 卡片或 btn-server。"""
        hosts = sorted(self.hosts,
                       key=lambda h: self._bad_until.get(h, 0) > time.time())
        if len(hosts) == 1:
            final, page = self._fetch(hosts[0] + path, hosts[0] + '/', deadline)
            if page and len(page) > 2000 and ('post' in page or 'btn-server' in page):
                self.host = hosts[0]
                return page
            self._bad_until[hosts[0]] = time.time() + 300
            return ''
        from concurrent.futures import ThreadPoolExecutor, as_completed
        ex = ThreadPoolExecutor(max_workers=len(hosts))
        try:
            futs = {ex.submit(self._fetch, h + path, h + '/', deadline): h
                    for h in hosts}
            wait = max(1, deadline - time.time()) if deadline else 6
            for fut in as_completed(futs, timeout=wait):
                final, page = fut.result()
                if page and len(page) > 2000 and ('post' in page or 'btn-server' in page):
                    self.host = futs[fut]
                    return page
                self._bad_until[futs[fut]] = time.time() + 300
        except Exception:
            pass
        finally:
            ex.shutdown(wait=False)
        return ''

    @staticmethod
    def _clean(s):
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()

    def _abs(self, u):
        u = (u or '').strip()
        if u.startswith('//'):
            return 'https:' + u
        return urllib.parse.urljoin(self.host + '/', u)

    def _fail(self):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (self._diag or '无内容'),
                'vod_pic': '', 'vod_remarks': '截图发我定位'}

    # ---------- 番号/关键词现查（同 JavDB-G 已验证打法） ----------
    def _code_of(self, text):
        m = self.CODE_RE.search(str(text or ''))
        if not m: return ''
        code = re.sub(r'\s+', '-', m.group(0).strip()).upper()
        code = re.sub(r'^(FC2)-?(PPV)-?(\d+)$', r'\1-\2-\3', code)
        if '-' not in code:
            code = re.sub(r'^([A-Z]+)(\d+)$', r'\1-\2', code)
        return code

    def _keywords(self, title, actors=None):
        text = str(title or '')
        text = re.sub(r'^(?:清單|清单|列表|合集|精選|精选)\s*', '', text)
        words = re.findall(r'[A-Za-z][A-Za-z\'\-]{1,}', text)
        stop = {'the','and','with','for','from','part','vol','hd','fuck','fucking','sex','porn','video','uncensored','censored'}
        picked = []
        for w in words:
            if w.lower() in stop: continue
            if w not in picked: picked.append(w)
            if len(picked) >= 3: break
        if len(picked) < 2 and actors:
            for a in actors:
                aw = re.findall(r'[A-Za-z][A-Za-z\'\-]{1,}', str(a))
                if len(aw) >= 2:
                    picked = aw[:3]; break
        return ' '.join(picked[:3])

    # MissAV 导航/分类/功能页 slug，搜索兜底扫描时排除
    _MISSAV_NAV = {'vip','chinese-subtitle','new','release','uncensored-leak','actresses',
                   'genres','makers','today-hot','weekly-hot','monthly-hot','saved',
                   'playlists','history','contact','ads','terms','upload','articles',
                   'search','login','register','fc2','heyzo','tokyohot','1pondo',
                   'caribbeancom','caribbeancompr','10musume','pacopacomama','gachinco',
                   'xxxav','marriedslash','madou','twav','furuke','klive','clive'}

    def _kw_variants(self, kw):
        words = kw.split()
        cands = [kw]
        if len(words) >= 3:
            cands.append(' '.join(words[1:]))    # 去掉首词（如厂牌名）
            cands.append(' '.join(words[-2:]))   # 末两词（通常是演员名）
            cands.append(' '.join(words[:2]))    # 首两词
            for i in range(len(words)):
                for j in range(i + 1, len(words)):
                    cands.append(words[i] + ' ' + words[j])
        elif len(words) == 2:
            cands.append(words[1]); cands.append(words[0])
        out = []
        for c in cands:
            if c and c not in out and not BAD.search(c): out.append(c)
        return out[:5]

    def _missav_slugs(self, sp):
        # 结果卡片锚点形如 <a href=".../cn/<slug>" alt="<slug>">，含欧美非番号 slug
        slugs = []
        for x, alt in re.findall(r'href="[^"]*/cn/([a-z0-9][a-z0-9-]*)"\s+alt="([^"]*)"', sp):
            if x == alt and x not in slugs and x not in self._MISSAV_NAV \
                    and not BAD.search(x):
                slugs.append(x)
        if not slugs:
            # 兜底全页扫描：只收带连字符的疑似视频 slug，排除导航/分类/演员等路径
            for x in re.findall(r'href="[^"]*/cn/([a-z0-9][a-z0-9-]*)"', sp):
                if '-' not in x or x in slugs or x in self._MISSAV_NAV \
                        or BAD.search(x):
                    continue
                slugs.append(x)
        # 番号式 slug 优先，其余保持原顺序
        slugs.sort(key=lambda x: 0 if re.match(r'^[a-z]{2,}-\d{2,}', x) else 1)
        return slugs

    def _play_by_keyword(self, kw):
        kw = self._clean(kw)
        if not kw or BAD.search(kw):
            return {'parse':0,'jx':0,'playUrl':'','url':'','header':{'User-Agent':UA},'format':'','msg':'无番号且无可用关键词，无法现查'}
        deadline = time.time() + 12; errs = []
        variants = self._kw_variants(kw)
        for host in self.MISSAV_HOSTS:
            if time.time() >= deadline: break
            host_ok = False
            for var in variants:
                if time.time() >= deadline: break
                try:
                    sp = self._missav_get(host, '/cn/search/' + urllib.parse.quote(var), deadline)
                except Exception as e:
                    errs.append('%s %s' % (urllib.parse.urlparse(host).netloc, type(e).__name__))
                    break  # 该域名不可达，换下一个域名
                host_ok = True
                slugs = self._missav_slugs(sp)
                if not slugs:
                    errs.append('%s「%s」无结果' % (urllib.parse.urlparse(host).netloc, var))
                    continue  # 渐进回退到下一组关键词
                for slug in slugs[:3]:
                    if time.time() >= deadline: break
                    try:
                        page = self._missav_get(host, '/cn/' + slug, deadline)
                    except Exception:
                        continue
                    for u in self._missav_sources(page):
                        if time.time() < deadline and self._probe(u):
                            return {'parse':0,'jx':0,'playUrl':'','url':u,
                                    'header':{'User-Agent':UA,'Referer':host+'/cn/'+slug},
                                    'format':'application/x-mpegURL'}
                errs.append('%s「%s」结果无可播直链' % (urllib.parse.urlparse(host).netloc, var))
            if host_ok:
                break  # 首选域名可达且已试完全部变体，不再重复第二域名耗时间
        return {'parse':0,'jx':0,'playUrl':'','url':'','header':{'User-Agent':UA},'format':'',
                'msg':'关键词 %s 现查失败: %s' % (kw, '；'.join(errs[:3]) or '超时')}

    def _missav_get(self, host, path, deadline):
        req = urllib.request.Request(host + path, headers={
            'User-Agent': UA, 'Accept-Encoding': 'gzip',
            'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': host + '/cn'})
        with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
            raw = r.read(2 * 1024 * 1024)
            enc = (r.headers.get('Content-Encoding') or '').lower()
            if 'gzip' in enc: raw = gzip.decompress(raw)
            elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
            return raw.decode('utf-8', 'ignore')

    @staticmethod
    def _unpack(payload, radix, count, words):
        digs = '0123456789abcdefghijklmnopqrstuvwxyz'
        def tb(n):
            if n == 0: return '0'
            out = ''
            while n:
                out = digs[n % radix] + out; n //= radix
            return out
        table = {tb(i): (words[i] if i < len(words) and words[i] else tb(i)) for i in range(count)}
        return re.sub(r'\b\w+\b', lambda m: table.get(m.group(0), m.group(0)), payload)

    def _missav_sources(self, page):
        found = []
        m = re.search(r"""eval\(function\(p,a,c,k,e,d\).*?\}\s*\(\s*(['"])((?:\\.|(?!\1).)*)\1\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(['"])((?:\\.|(?!\5).)*)\5\s*\.split\(\s*(['"])\|\7\s*\)""", page or '', re.S)
        texts = []
        if m:
            try:
                texts.append(self._unpack(m.group(2).replace("\\'", "'"), int(m.group(3)), int(m.group(4)), m.group(6).replace("\\'", "'").split('|')))
            except Exception:
                pass
        texts.append(page or '')
        for src in texts:
            src = src.replace('\\/', '/')
            for mm in re.finditer(r"https?://[^\s\"'<>]+?\.m3u8(?:\?[^\s\"'<>]*)?", src):
                u = _html.unescape(mm.group(0))
                if u not in found and not re.search(r'preview|trailer|/ads?/', u, re.I):
                    found.append(u)
            if found: break
        if not found:
            mm = re.search(r'surrit[^\s\"\']*?/([0-9a-f-]{36})/', page or '')
            if mm: found.append('https://surrit.mrstcdn.store/%s/playlist.m3u8' % mm.group(1))
        found.sort(key=lambda u: (0 if '/1080p/' in u else 1 if '/720p/' in u else 2))
        return found

    def _probe(self, url):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Range': 'bytes=0-1023'})
            with urllib.request.urlopen(req, timeout=5) as r:
                return b'#EXTM3U' in r.read(1024)
        except Exception:
            return False

    def _norm_code(self, s):
        # 番号归一化：去连字符/空格，数字段去前导零（DVRT-08201 与 dvrt-8201 同归一）
        t = re.sub(r'[^A-Za-z0-9]', '', str(s or '')).upper()
        m = re.match(r'^([A-Z]+)0*(\d+)$', t)
        return (m.group(1) + m.group(2)) if m else t

    def _code_variants(self, code):
        # 番号变体：原样 → 数字段去前导零 → 补零到 5 位/3 位，去重上限 4 组
        cands = [code]
        m = re.match(r'^(.*?)-(\d+)$', code)
        if m:
            pre, num = m.group(1), m.group(2)
            cands.append(pre + '-' + (num.lstrip('0') or '0'))
            cands.append(pre + '-' + num.zfill(5))
            cands.append(pre + '-' + num.zfill(3))
        out = []
        for c in cands:
            if c and c not in out: out.append(c)
        return out[:4]

    def _slug_matches_code(self, slug, norm):
        if self._norm_code(slug) == norm:
            return True
        # 带后缀的 slug（如 dvrt-8201-uncensored-leak）取前两段比较
        parts = str(slug or '').split('-')
        return len(parts) > 2 and self._norm_code('-'.join(parts[:2])) == norm

    def _play_by_code(self, code):
        code = self._code_of(code) or str(code or '').strip().upper()
        deadline = time.time() + 12
        errs = []
        if not code or BAD.search(code):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '', 'header': {'User-Agent': UA},
                    'format': '', 'msg': '无番号，无法现查播放直链'}
        norm = self._norm_code(code)
        variants = self._code_variants(code)

        def _try_page(host, slug, page):
            # 页面归一化文本含目标番号才认（带零番号直达会落到去零页，不能按原样比对）
            if norm not in re.sub(r'[^A-Za-z0-9]', '', page[:200000]).upper():
                # 归一化番号也可能以带零形式出现，逐个变体再核一遍
                flat = re.sub(r'[^A-Za-z0-9]', '', page[:200000]).upper()
                if not any(self._norm_code(v) == norm and
                           re.sub(r'[^A-Za-z0-9]', '', v).upper() in flat
                           for v in variants):
                    return None
            for u in self._missav_sources(page):
                if time.time() < deadline and self._probe(u):
                    return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': u,
                            'header': {'User-Agent': UA, 'Referer': host + '/cn/' + slug},
                            'format': 'application/x-mpegURL'}
            return False  # 对版但无可播直链

        for host in self.MISSAV_HOSTS:
            if time.time() >= deadline: break
            netloc = urllib.parse.urlparse(host).netloc
            host_ok = False
            # 1) 变体逐个直达
            for var in variants:
                if time.time() >= deadline: break
                slug = var.lower()
                try:
                    page = self._missav_get(host, '/cn/' + urllib.parse.quote(slug), deadline)
                except urllib.error.HTTPError as e:
                    host_ok = True  # 有 HTTP 响应即域名可达（404=该变体未收录）
                    if e.code != 404:
                        errs.append('%s HTTP %s' % (netloc, e.code))
                    continue
                except Exception as e:
                    errs.append('%s %s' % (netloc, type(e).__name__))
                    break  # 域名不可达，换下一个域名
                host_ok = True
                r = _try_page(host, slug, page)
                if r: return r
                if r is False:
                    errs.append('%s %s 未抽到可播直链' % (netloc, var))
            # 2) 直达全落空时搜索变体，slug 归一化匹配（不拿同厂牌不同号的第一条凑数）
            if host_ok and time.time() < deadline:
                for var in variants:
                    if time.time() >= deadline: break
                    try:
                        sp = self._missav_get(host, '/cn/search/' + urllib.parse.quote(var), deadline)
                    except Exception as e:
                        errs.append('%s %s' % (netloc, type(e).__name__))
                        break
                    cand = [x for x in self._missav_slugs(sp)
                            if self._slug_matches_code(x, norm)]
                    if not cand:
                        continue
                    try:
                        page = self._missav_get(host, '/cn/' + cand[0], deadline)
                    except Exception:
                        continue
                    r = _try_page(host, cand[0], page)
                    if r: return r
                    if r is False:
                        errs.append('%s %s 未抽到可播直链' % (netloc, cand[0]))
                    break  # 已找到匹配 slug，不再搜其他变体
                else:
                    errs.append('%s 搜索无番号匹配' % netloc)
            if host_ok:
                break  # 首选域名可达且变体试完，不再等第二域名
        return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '', 'header': {'User-Agent': UA},
                'format': '', 'msg': '番号 %s 现查失败: %s' % (code, '；'.join(errs[:3]) or '超时')}

    # ---------- 列表 ----------
    def _cards(self, page):
        items, seen = [], set()
        for block in re.split(r'class="[^"]*\bpost\b[^"]*"', page or '')[1:]:
            try:
                m = re.search(r'href="([^"]*/zh/([^"/]+))"[^>]*title="([^"]*)"', block) or \
                    re.search(r'href="([^"]*/zh/([^"/]+))"', block)
                if not m:
                    continue
                vid = m.group(2)
                if vid in seen or vid in ('page', 'category', 'tag'):
                    continue
                title = self._clean(m.group(3)) if m.lastindex and m.lastindex >= 3 else ''
                if not title:
                    tm = re.search(r'title="([^"]+)"', block)
                    title = self._clean(tm.group(1)) if tm else vid
                if BAD.search(title):
                    continue
                pic = ''
                for attr in ('data-original', 'data-src', 'src'):
                    pm = re.search(r'<img[^>]*%s="([^"]+)"' % attr, block)
                    if pm and 'blank' not in pm.group(1):
                        pic = self._abs(pm.group(1))
                        break
                seen.add(vid)
                self._meta[vid] = {'name': title, 'pic': pic}
                items.append({'vod_id': vid, 'vod_name': title,
                              'vod_pic': pic, 'vod_remarks': ''})
            except Exception:
                continue
        return items

    def _classes(self, page):
        classes, seen = [], set()
        for href, name in re.findall(r'<ul class="nav"[^>]*>(.*?)</ul>', page or '', re.S):
            pass
        nav = re.search(r'<ul class="nav"[^>]*>(.*?)</ul>', page or '', re.S)
        scope = nav.group(1) if nav else (page or '')
        for href, name in re.findall(r'href="([^"]*/zh/([^"/]+)/?)"[^>]*>([^<]+)</a>', scope):
            tid, tname = href[1], self._clean(name)
            if tid in seen or not tname or BAD.search(tname):
                continue
            seen.add(tid)
            classes.append({'type_id': tid, 'type_name': tname})
        return classes

    def homeContent(self, filter=None):
        deadline = time.time() + 12
        page = self._get('/zh/', deadline)
        classes = self._classes(page) if page else []
        items = self._cards(page) if page else []
        if len(classes) < 3:
            classes = SNAP_CLASSES
        if not items:
            items = [self._fail()]
        return {'class': classes, 'filters': {}, 'list': items[:30]}

    def homeVideoContent(self):
        page = self._get('/zh/', time.time() + 12)
        items = self._cards(page) if page else []
        return {'list': items or [self._fail()]}

    def _page(self, items, pg):
        return {'list': items or [self._fail()], 'page': pg,
                'pagecount': 999 if items else 1, 'limit': 30,
                'total': 999 * 30 if items else 0}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        tid = str(tid or '').strip()
        deadline = time.time() + 12
        if tid.startswith('search:'):
            return self.searchContent(tid[7:], False, str(pg))
        if not tid:
            path = '/zh/' if pg == 1 else '/zh/page/%d/' % pg
        else:
            path = '/zh/%s/page/%d/' % (tid.strip('/'), pg)
        page = self._get(path, deadline)
        return self._page(self._cards(page) if page else [], pg)

    def searchContent(self, key, quick=False, pg='1'):
        try:
            pg = max(1, int(pg or 1))
        except Exception:
            pg = 1
        q = urllib.parse.quote(str(key or '').strip())
        path = '/zh/?s=%s' % q if pg == 1 else '/zh/page/%d/?s=%s' % (pg, q)
        page = self._get(path, time.time() + 12)
        return self._page(self._cards(page) if page else [], pg)

    # ---------- 详情 ----------
    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            ids = ids[0] if ids else ''
        vid = str(ids or '').strip().split('/')[-1]
        page = self._get('/zh/' + vid, time.time() + 12)
        meta = self._meta.get(vid, {})
        if not page:
            code = self._code_of(meta.get('name', ''))
            self._last_code = code
            if code:
                play_from, play_url = '番号现查', code + '$code:' + code
            else:
                kw = self._keywords(meta.get('name', ''))
                if kw:
                    play_from = '关键词现查'
                    play_url = kw + '$kw:' + urllib.parse.quote(kw)
                else:
                    play_from, play_url = '诊断', '重试$fail'
            return {'list': [{'vod_id': vid,
                              'vod_name': meta.get('name') or ('加载失败: ' + self._diag),
                              'vod_pic': meta.get('pic', ''), 'vod_remarks': '截图发我定位',
                              'vod_play_from': play_from, 'vod_play_url': play_url}]}
        name = meta.get('name', '')
        pic = meta.get('pic', '')
        m = re.search(r'class="[^"]*post-meta[^"]*"[^>]*>\s*<img[^>]*alt="([^"]*)"[^>]*src="([^"]*)"', page) or \
            re.search(r'property="og:title" content="([^"]*)"', page)
        if m:
            name = self._clean(m.group(1)) or name
            if m.lastindex and m.lastindex >= 2:
                pic = self._abs(m.group(2))
        if not pic:
            pm = re.search(r'property="og:image" content="([^"]*)"', page)
            pic = self._abs(pm.group(1)) if pm else ''
        type_name = ''
        tm = re.search(r'class="cat"[^>]*>.*?<a[^>]*>([^<]+)</a>', page, re.S)
        if tm:
            type_name = self._clean(tm.group(1))
        actor = director = ''
        for label, val in re.findall(
                r'<p[^>]*>\s*<span[^>]*>([^<]+)</span>(.*?)</p>', page, re.S):
            names = [self._clean(x) for x in re.findall(r'<a[^>]*>([^<]+)</a>', val)]
            if 'Cast' in label or '女优' in label or '演員' in label:
                actor = ' / '.join(names)
            elif 'Maker' in label or '片商' in label:
                director = ' / '.join(names)
        servers = []
        for name_s, link in re.findall(
                r'class="[^"]*btn-server[^"]*"[^>]*data-link="([^"]+)"[^>]*>([^<]*)</a>', page):
            servers.append((self._clean(link) or '播放', name_s))
        if not servers:  # 属性顺序互换兜底
            for link, name_s in re.findall(
                    r'data-link="([^"]+)"[^>]*class="[^"]*btn-server[^"]*"[^>]*>([^<]*)</a>', page):
                servers.append((self._clean(name_s) or '播放', link))
        if not servers:
            servers = [('播放', vid)]
        code = self._code_of(name) or self._code_of(meta.get('name', ''))
        self._last_code = code
        lines, urls = [], []
        if code:
            lines.append('番号现查')
            urls.append(code + '$code:' + code)
        else:
            kw = self._keywords(name, [actor] if actor else None)
            if kw:
                lines.append('关键词现查')
                urls.append(kw + '$kw:' + urllib.parse.quote(kw))
        lines += [s[0] for s in servers]
        urls += ['播放$%s' % s[1] for s in servers]
        play_from = '$$$'.join(lines)
        play_url = '$$$'.join(urls)
        return {'list': [{'vod_id': vid, 'vod_name': name or vid, 'vod_pic': pic,
                          'vod_remarks': '', 'type_name': type_name,
                          'vod_actor': actor, 'vod_director': director,
                          'vod_content': '', 'vod_play_from': play_from,
                          'vod_play_url': play_url}]}

    # ---------- 播放 ----------
    def _probe_media(self, url, header):
        try:
            req = urllib.request.Request(url, headers=dict(
                header, Range='bytes=0-1023'))
            with urllib.request.urlopen(req, timeout=5) as r:
                head = r.read(1024)
                ctype = (r.headers.get('Content-Type') or '').lower()
            if b'#EXTM3U' in head or b'ftyp' in head or 'video' in ctype \
                    or 'mpegurl' in ctype:
                return True
            return False
        except Exception:
            return False  # 网络异常不误杀  # 连不上就是死链，放行只会连接超时

    def _resolve_hoster(self, data_link, deadline):
        rev = data_link[::-1]
        final, _ = self._fetch(
            PLAY_HOST + '/supjav.php?c=' + urllib.parse.quote(rev),
            PLAY_HOST + '/supjav.php?l=' + data_link + '&bg=undefined',
            deadline, no_redirect=True)
        return final

    def _extract(self, flag, redirect, deadline):
        if not redirect:
            return ''
        final, page = self._fetch(redirect, PLAY_HOST + '/', deadline)
        page = page or ''
        flag = (flag or '').upper()
        if flag == 'TV':
            m = re.search(r'urlPlay\s*=\s*["\']([^"\']+)', page)
            return m.group(1) if m else ''
        if flag == 'FST':
            m = re.search(r'file:"([^"]+)"', page) or \
                re.search(r'file:\s*["\']([^"\']+)', page)
            return m.group(1) if m else ''
        if flag == 'VOE':
            m = re.search(r"window\.location\.href\s*=\s*'([^']+)'", page)
            if m:
                _, page = self._fetch(m.group(1), PLAY_HOST + '/', deadline)
            m = re.search(r'prompt\("Node",\s*"?([^")]+)"?\)', page or '')
            return m.group(1).strip().strip('"') if m else ''
        if flag == 'ST':
            m = re.search(r'id="robotlink"[^>]*>([^<]+)<', page)
            if not m:
                return ''
            robot = m.group(1).strip()
            idx = robot.find('&token=')
            if idx < 0:
                return ''
            robot = robot[:idx + 7]
            for part in page.split('&token=')[1:]:
                if "').substring(" in part:
                    url = 'https:/' + robot + part.split("'")[0] + '&stream=1'
                    final, _ = self._fetch(url, redirect, deadline, no_redirect=True)
                    return final
            return ''
        if flag == 'DS':
            host = 'https://' + urllib.parse.urlparse(final or redirect).netloc
            for part in page.split("'"):
                if part.startswith('/pass_md5/'):
                    token = part.split('/')[3] if len(part.split('/')) > 3 else ''
                    _, body = self._fetch(host + part, redirect, deadline)
                    if body:
                        rnd = ''.join(random.choice(
                            string.ascii_letters + string.digits) for _ in range(10))
                        return '%s%s?token=%s&expiry=%d' % (
                            body.strip(), rnd, token, int(time.time() * 1000))
            return ''
        # 通用兜底：页面里找 m3u8/mp4
        m = re.search(r'https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*', page) or \
            re.search(r'https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*', page)
        return m.group(0) if m else ''

    def playerContent(self, flag, id, vipFlags=None):
        eid = str(id or '').strip()
        if eid.startswith('code:'):
            return self._play_by_code(eid[5:])
        if eid.startswith('kw:'):
            return self._play_by_keyword(urllib.parse.unquote(eid[3:]))
        if eid == 'fail':
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '',
                    'header': {'User-Agent': UA}, 'format': '',
                    'msg': '详情加载失败: ' + (self._diag or '站点不可达')}
        deadline = time.time() + 7  # hoster 线限时，留时间给番号现查回退
        header = {'User-Agent': UA, 'Referer': self.host + '/'}
        data_link = eid
        url = ''
        try:
            redirect = self._resolve_hoster(data_link, deadline)
            url = self._extract(flag, redirect, deadline)
            if url:
                header['Referer'] = redirect or header['Referer']
        except Exception:
            url = ''
        if url and self._probe_media(url, header):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url,
                    'header': header,
                    'format': 'application/x-mpegURL' if '.m3u8' in url else 'video/mp4'}
        # hoster 线抠不到/流不可达：有番号先现查直链，再考虑嗅探兜底
        if self._last_code:
            r = self._play_by_code(self._last_code)
            if r.get('url'):
                return r
        # 兜底：hoster 页交壳嗅探
        fallback = ''
        try:
            fallback = self._resolve_hoster(data_link, time.time() + 5)
        except Exception:
            pass
        return {'parse': 1, 'jx': 0, 'playUrl': '',
                'url': fallback or (self.host + '/zh/'),
                'header': header, 'format': 'video/mp4'}

    def isVideoFormat(self, url):
        u = (url or '').lower().split('?')[0]
        return u.endswith(('.mp4', '.m3u8', '.mov', '.mkv'))

    def manualVideoCheck(self):
        return True

    def localProxy(self, param):
        return [404, 'text/plain', b'Not Found', {}]

    def action(self, action):
        return {}

    def destroy(self):
        return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None
