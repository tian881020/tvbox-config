# -*- coding: utf-8 -*-
# JavDB (javdb.com) 番号数据库 TVBox Python 源（2026-12-25 新写）
# 探站实测（我方网络）：javdb.com/www 及镜像 javdb575/580/581/582/583/570.com
# 全 CF 403 Forbidden，javdb560 超时、javdb550 断连。不绕 CF、不带登录态：
# 壳里网络能过 CF 时自动可用，过不了显示诊断条目（状态码/域名），不空白。
# 结构（公开页面规律）：Rails/Bulma SSR。列表 .movie-list .item，卡片 a[href=/v/<id>]，
# 封面 jdbstatic.com 图床（data-src/src），.video-title 内 strong 番号+标题，
# .meta 日期/时长，.score 评分；详情 /v/<id>，h2.title .current-title，
# .video-cover 封面，.panel-block 元数据（番號/日期/時長/導演/片商/系列/類別/演員），
# #magnets-content .item .magnet-name a[href=magnet:] 磁力列表，.tile-images 剧照。
# 路由：有码 /、无码 /uncensored、欧美 /western、FC2 /fc2，翻页 ?page=N；
# 排行榜 /rankings/movies，搜索 /search?q=<词>&f=all&page=N（无码/演员页可能要求登录，
# 整页登录页时给诊断条目）。播放：磁力线（壳 magnet 处理）+ 预览 mp4 线（如有）+
# 剧照 pics 线。CF403/无磁力时详情带番号线，播放用番号去 MissAV 公开页现查直链。敏感过滤：幼态/师生/学生/萝莉/偷拍/流出/强奸/乱伦等类与标题不进壳；
# 动漫栏目不收。骨架：继承 base.spider 三级导入、移动UA、单请求5秒/总时限12秒、
# 失败条目带原因、失败不缓存、vod_id只存站内id、gzip、extend镜像、快照栏目+
# 首页list（403时为诊断条目，非空）、header dict、localProxy四项。只GET公开内容。
# 2026-12-25 抗超时：现查探活验首分片、主线优先720备线优先480（code2:/kw2:，
# 备线反序 MissAV 域名）；详情字段按 panel-block strong 标签解析防串位。
# 2026-12-25 合并外来版长处：域名池更新 javdb586~580+javdb.com（我方探活
# 586/585/584 及旧域名均超时，非403；壳里网络为准）、栏目/筛选扩充（热门榜/
# 演员/片商/系列/标签 folder 栏目，AI 与无码破解不收）、folder 详情作品列表
# 直达番号现查、相关推荐线、over18/locale cookie。外来版无 list/无现查/
# localProxy 三项/total 假数/无敏感过滤等倒退项不吸收。
import sys, re, json, time, gzip, zlib, html as _html
import urllib.request, urllib.parse, urllib.error
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    try:
        sys.path.append('..')
        from base.spider import Spider as _BaseSpider
    except Exception:
        _BaseSpider = object
UA = ('Mozilla/5.0 (Linux; Android 14; Redmi Turbo 3) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/134.0.0.0 Mobile Safari/537.36')
BAD = re.compile(r'loli|preteen|underage|schoolgirl|student|teacher|incest|rape|'
                 r'voyeur|hidden.?cam|leaked|萝莉|幼女|幼態|幼态|未成年|师生|師生|'
                 r'学生|學生|偷拍|流出|强奸|強姦|乱伦|亂倫|近親|近亲', re.I)

class Spider(_BaseSpider):
    HOSTS = ['https://javdb586.com', 'https://javdb585.com', 'https://javdb584.com',
             'https://javdb583.com', 'https://javdb582.com', 'https://javdb581.com',
             'https://javdb580.com', 'https://javdb.com']
    CLASSES = [
        {'type_id': 'censored', 'type_name': '有码'},
        {'type_id': 'uncensored', 'type_name': '无码'},
        {'type_id': 'western', 'type_name': '欧美'},
        {'type_id': 'fc2', 'type_name': 'FC2'},
        {'type_id': 'cnsub', 'type_name': '中文字幕'},
        {'type_id': 'rankings', 'type_name': '排行榜'},
        {'type_id': 'rank:daily', 'type_name': '今日热门'},
        {'type_id': 'rank:weekly', 'type_name': '本周热门'},
        {'type_id': 'rank:monthly', 'type_name': '本月热门'},
        {'type_id': 'rank:playback', 'type_name': '热播榜'},
        {'type_id': 'rank:top', 'type_name': 'TOP250'},
        {'type_id': 'censored:download', 'type_name': '有码·可下载'},
        {'type_id': 'uncensored:download', 'type_name': '无码·可下载'},
        {'type_id': 'fc2:download', 'type_name': 'FC2·可下载'},
        {'type_id': 'western:download', 'type_name': '欧美·可下载'},
        {'type_id': 'dir:/rankings/actors?t=censored', 'type_name': '演员榜(有码)'},
        {'type_id': 'dir:/rankings/actors?t=uncensored', 'type_name': '演员榜(无码)'},
        {'type_id': 'dir:/actors/censored', 'type_name': '有码演员'},
        {'type_id': 'dir:/actors/uncensored', 'type_name': '无码演员'},
        {'type_id': 'dir:/actors/western', 'type_name': '欧美演员'},
        {'type_id': 'dir:/makers', 'type_name': '有码片商'},
        {'type_id': 'dir:/makers/uncensored', 'type_name': '无码片商'},
        {'type_id': 'dir:/makers/western', 'type_name': '欧美片商'},
        {'type_id': 'dir:/series', 'type_name': '有码系列'},
        {'type_id': 'dir:/series/uncensored', 'type_name': '无码系列'},
        {'type_id': 'dir:/series/western', 'type_name': '欧美系列'},
        {'type_id': 'dir:/tags?c2=1', 'type_name': '标签(有码)'},
        {'type_id': 'dir:/tags?c5=1', 'type_name': '标签(无码)'},
        {'type_id': 'dir:/tags?c2=1&c10=1', 'type_name': '标签(欧美)'},
    ]
    ROUTES = {'censored': '/', 'uncensored': '/uncensored', 'western': '/western',
              'fc2': '/fc2', 'rankings': '/rankings/movies',
              'cnsub': '/?vft=1&vst=2'}
    _COMMON_FILTERS = [
        {'key': 'vft', 'name': '类型', 'value': [
            {'n': '全部', 'v': ''}, {'n': '有码', 'v': '1'}, {'n': '无码', 'v': '2'},
            {'n': '欧美', 'v': '3'}, {'n': 'FC2', 'v': '4'}]},
        {'key': 'vst', 'name': '状态', 'value': [
            {'n': '全部', 'v': ''}, {'n': '可下载', 'v': '1'}, {'n': '含字幕', 'v': '2'},
            {'n': '含短評', 'v': '3'}]},
        {'key': 'sort', 'name': '排序', 'value': [
            {'n': '默认', 'v': ''}, {'n': '发布日期', 'v': 'release_date'},
            {'n': '评分', 'v': 'score'}]},
    ]
    _RANK_FILTERS = [
        {'key': 'p', 'name': '周期', 'value': [
            {'n': '日榜', 'v': 'daily'}, {'n': '周榜', 'v': 'weekly'},
            {'n': '月榜', 'v': 'monthly'}]},
        {'key': 't', 'name': '类型', 'value': [
            {'n': '有码', 'v': 'censored'}, {'n': '无码', 'v': 'uncensored'},
            {'n': '欧美', 'v': 'western'}, {'n': 'FC2', 'v': 'fc2'}]},
    ]

    @classmethod
    def _filters(cls):
        f = {}
        for c in cls.CLASSES:
            tid = c['type_id']
            if tid.startswith('rank:') or tid == 'rankings':
                f[tid] = cls._RANK_FILTERS
            elif not tid.startswith('dir:'):
                f[tid] = cls._COMMON_FILTERS
        return f
    MISSAV_HOSTS = ['https://missav.media', 'https://missav.fans']
    CODE_RE = re.compile(r'\b(?:FC2[- ]?PPV[- ]?\d{3,}|[A-Za-z]{2,10}[- ]\d{2,6}|[A-Za-z]{2,10}\d{3,6})\b', re.I)

    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._last_err = ''
        self._magnets = {}

    def getDependence(self): return []
    def getName(self): return 'JavDB'
    def destroy(self): return None
    def action(self, action): return {}

    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict): extend = json.dumps(extend)
            if isinstance(extend, (list, tuple)): extend = json.dumps({'hosts': list(extend)})
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if cfg.get('host'): extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'):
                    extra += [h.strip() for h in re.split(r'[,#]', ext) if h.strip().startswith('http')]
            norm = []
            for h in extra:
                p = urllib.parse.urlparse(h)
                if p.scheme in ('http', 'https') and p.netloc:
                    norm.append('%s://%s' % (p.scheme, p.netloc))
            if norm:
                self.hosts = norm + [h for h in self.hosts if h not in norm]
                self.host = self.hosts[0]
        except Exception:
            pass

    def _clean(self, s):
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', str(s or '')))).strip()

    def _ep(self, s):
        return self._clean(s).replace('$', ' ').replace('#', ' ')[:30] or '播放'

    def _abs(self, u):
        u = _html.unescape(str(u or '')).strip()
        if u.startswith('//'): return 'https:' + u
        if u.startswith('http'): return u
        return urllib.parse.urljoin(self.host + '/', u)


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

    def _play_by_keyword(self, kw, alt=False):
        kw = self._clean(kw)
        if not kw or BAD.search(kw):
            return {'parse':0,'jx':0,'playUrl':'','url':'','header':{'User-Agent':UA},'format':'','msg':'无番号且无可用关键词，无法现查'}
        deadline = time.time() + 12; errs = []
        variants = self._kw_variants(kw)
        hosts = list(reversed(self.MISSAV_HOSTS)) if alt else self.MISSAV_HOSTS
        pref = self._Q_ALT if alt else self._Q_MAIN
        for host in hosts:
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
                    for u in self._expand_sources(self._missav_sources(page), deadline,
                                                   host + '/cn/' + slug, pref):
                        if time.time() < deadline and self._probe(u, deadline, host + '/cn/' + slug):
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
        found.sort(key=lambda u: self._quality_rank(u, self._Q_MAIN))
        return found

    _Q_MAIN = ('720p', '480p', '360p', '240p', '1080p')
    _Q_ALT = ('480p', '360p', '240p', '720p', '1080p')

    def _quality_rank(self, url, pref):
        # 清晰度写法两种：/720p/ 与 /1280x720/，统一抽高度比对
        u = str(url or '').lower()
        m = re.search(r'(?:x|/)(\d{3,4})p?(?:/|$)', u)
        height = int(m.group(1)) if m else 0
        for i, q in enumerate(pref):
            if height == int(q[:-1]):
                return i
        return len(pref)  # master playlist / 未知清晰度排最后

    def _fetch_text(self, url, deadline, referer=None, limit=262144):
        left = 4.0
        if deadline:
            left = min(4.0, deadline - time.time())
            if left <= 0.3:
                return '', ''
        headers = {'User-Agent': UA}
        if referer:
            headers['Referer'] = referer
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers),
                                        timeout=left) as r:
                return r.geturl(), r.read(limit).decode('utf-8', 'ignore')
        except Exception:
            return '', ''

    def _expand_sources(self, sources, deadline, referer, pref):
        # master playlist 展开各清晰度 variant，与直达清晰度 playlist 合并去重后按偏好排序
        out = []
        have_pref = any(self._quality_rank(u, pref) == 0 for u in sources)
        for u in sources:
            if self._quality_rank(u, pref) < len(pref):
                if u not in out:
                    out.append(u)
                continue
            if have_pref:
                if u not in out:
                    out.append(u)
                continue  # 已有首选清晰度直达，不必展开 master 省时限
            final, txt = self._fetch_text(u, deadline, referer)
            if '#EXTM3U' in txt:
                for line in txt.splitlines():
                    line = line.strip()
                    if line and not line.startswith('#'):
                        v = urllib.parse.urljoin(final or u, line)
                        if '.m3u8' in v and v not in out:
                            out.append(v)
            if u not in out:
                out.append(u)  # master 本身保留兜底（播放器自适应码率）
        out.sort(key=lambda u: self._quality_rank(u, pref))
        return out

    def _probe(self, url, deadline=None, referer=None):
        # 验 playlist 是真 m3u8 且首分片可达（只验 playlist 会放行流域名超时）
        final, txt = self._fetch_text(url, deadline, referer)
        if '#EXTM3U' not in txt:
            return False
        entries = [l.strip() for l in txt.splitlines()
                   if l.strip() and not l.startswith('#')]
        if not entries:
            return False
        first = urllib.parse.urljoin(final or url, entries[0])
        if '.m3u8' in first:
            # master：取偏好清晰度 variant 再验其首分片
            pref = self._Q_MAIN
            variants = sorted((urllib.parse.urljoin(final or url, e) for e in entries),
                              key=lambda u: self._quality_rank(u, pref))
            return self._probe(variants[0], deadline, referer)
        left = 4.0
        if deadline:
            left = min(4.0, deadline - time.time())
            if left <= 0.3:
                return False
        headers = {'User-Agent': UA, 'Range': 'bytes=0-1023'}
        if referer:
            headers['Referer'] = referer
        try:
            with urllib.request.urlopen(urllib.request.Request(first, headers=headers),
                                        timeout=left) as r:
                body = r.read(1024)
                return r.status in (200, 206) and len(body) > 0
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

    def _play_by_code(self, code, alt=False):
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
            pref = self._Q_ALT if alt else self._Q_MAIN
            for u in self._expand_sources(self._missav_sources(page), deadline,
                                           host + '/cn/' + slug, pref):
                if time.time() < deadline and self._probe(u, deadline, host + '/cn/' + slug):
                    return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': u,
                            'header': {'User-Agent': UA, 'Referer': host + '/cn/' + slug},
                            'format': 'application/x-mpegURL'}
            return False  # 对版但无可播直链

        hosts = list(reversed(self.MISSAV_HOSTS)) if alt else self.MISSAV_HOSTS
        for host in hosts:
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

    def _fail(self, why=''):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + (why or self._last_err or '网络超时'),
                'vod_pic': '', 'vod_remarks': '下拉刷新重试，或在 extend 填可用镜像域名'}

    def _get(self, path, deadline=None):
        deadline = deadline or time.time() + 12
        hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
        errs = []
        for host in hosts:
            if time.time() >= deadline: break
            url = host + path
            try:
                req = urllib.request.Request(url, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip',
                    'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': host + '/',
                    'Cookie': 'over18=1; locale=zh; list_mode=h'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read(2 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    txt = raw.decode('utf-8', 'ignore')
                    if 'Just a moment' in txt or 'cf_chl' in txt:
                        raise IOError('CF挑战页')
                    if 'over18-modal' in txt and 'movie-list' not in txt \
                            and 'video-meta-panel' not in txt and 'panel-block' not in txt:
                        raise IOError('over18提示页')
                    if len(txt) < 2000:
                        raise IOError('页面过小 %d' % len(txt))
                    self.host = host
                    return txt
            except urllib.error.HTTPError as e:
                errs.append('%s HTTP %s' % (urllib.parse.urlparse(host).netloc, e.code))
                self._bad_until[host] = time.time() + 600
            except Exception as e:
                errs.append('%s %s' % (urllib.parse.urlparse(host).netloc, type(e).__name__))
                self._bad_until[host] = time.time() + 600
        self._last_err = '；'.join(errs[:3]) or '全部域名不可达'
        if any('403' in e for e in errs):
            self._last_err += '（CF拦截当前网络，换网络/VPN节点或 extend 填镜像）'
        return ''

    def _parse_list(self, page):
        out, seen = [], set()
        blocks = re.split(r'class="item"', page)[1:]
        for b in blocks:
            try:
                m = re.search(r'href="/v/([A-Za-z0-9]+)"', b)
                if not m: continue
                vid = m.group(1)
                if vid in seen: continue
                title = ''
                tm = re.search(r'class="video-title"[^>]*>(.*?)</div>', b, re.S)
                if tm: title = self._clean(tm.group(1))
                if not title:
                    tm = re.search(r'title="([^"]+)"', b)
                    title = self._clean(tm.group(1)) if tm else vid
                if BAD.search(title): continue
                pic = ''
                pm = re.search(r'<img[^>]+(?:data-src|data-original|src)="([^"]+)"', b)
                if pm: pic = self._abs(pm.group(1))
                remarks = ''
                mm = re.search(r'class="meta"[^>]*>(.*?)</div>', b, re.S)
                if mm: remarks = self._clean(mm.group(1))
                sm = re.search(r'class="score"[^>]*>(.*?)</', b, re.S)
                if sm:
                    score = self._clean(sm.group(1))
                    if score: remarks = (remarks + ' ' + score).strip()
                if re.search(r'tag[^>]*>\s*(?:含磁|磁)', b) and '磁' not in remarks:
                    remarks = (remarks + ' 含磁力').strip()
                seen.add(vid)
                vod = {'vod_id': vid, 'vod_name': title, 'vod_pic': pic,
                       'vod_remarks': remarks, 'type_name': 'JavDB'}
                out.append(vod)
                if len(self._meta) > 500: self._meta.clear()
                self._meta[vid] = vod
            except Exception:
                continue
        return out

    def _pagecount(self, page, pg):
        nums = [int(n) for n in re.findall(r'[?&]page=(\d+)', page)]
        return max(nums) if nums else pg

    def _path(self, tid, pg, extend=None):
        tid = str(tid or 'censored')
        ext = extend if isinstance(extend, dict) else {}
        if tid.startswith('dir:'):
            route = tid[4:]
        elif tid.startswith('rank:'):
            kind = tid[5:]
            route = {'playback': '/rankings/playback', 'top': '/rankings/top'}.get(
                kind, '/rankings/movies?p=' + kind)
        else:
            base, _, filt = tid.partition(':')
            route = self.ROUTES.get(base, '/')
            if filt == 'download':
                route += ('&' if '?' in route else '?') + 'f=download'
            elif filt == 'cnsub':
                route += ('&' if '?' in route else '?') + 'f=cnsub'
        path, _, qs = route.partition('?')
        q = dict(urllib.parse.parse_qsl(qs, keep_blank_values=True))
        for k in ('vft', 'vst', 'sort', 'p', 't'):
            v = ext.get(k)
            if v is not None and str(v) != '':
                q[k] = str(v)
        if pg > 1: q['page'] = pg
        return path + (('?' + urllib.parse.urlencode(q)) if q else '')

    def _parse_folder_list(self, page, tid):
        # 演员/片商/系列/标签目录页 → folder 条目，点进 folder 详情看作品列表
        out, seen = [], set()
        pats = [r'href="(/actors/[A-Za-z0-9]+)"[^>]*>(.*?)</a>',
                r'href="(/(?:makers|series|video_codes)/[^"?]+)"[^>]*>(.*?)</a>',
                r'href="(/tags\?[^"]+)"[^>]*>(.*?)</a>']
        for pat in pats:
            for href, block in re.findall(pat, page or '', re.S):
                href = _html.unescape(href)
                if href in seen or href.rstrip('/') in ('/makers', '/series', '/actors'):
                    continue
                name = ''
                nm = re.search(r'<strong[^>]*>(.*?)</strong>', block, re.S)
                if nm: name = self._clean(nm.group(1))
                if not name:
                    tm = re.search(r'title="([^"]+)"', block)
                    if tm: name = self._clean(tm.group(1))
                if not name:
                    name = self._clean(re.sub(r'<img[^>]*>', ' ', block))
                if not name or len(name) > 60 or name in self._NAV_WORDS \
                        or BAD.search(name):
                    continue
                pic = ''
                pm = re.search(r'<img[^>]+(?:data-src|data-original|src)="([^"]+)"', block)
                if pm: pic = self._abs(pm.group(1))
                seen.add(href)
                out.append({'vod_id': 'folder:' + href, 'vod_name': name,
                            'vod_pic': pic, 'vod_remarks': '作品列表',
                            'type_name': 'JavDB', 'vod_tag': 'folder'})
                if len(out) >= 120:
                    return out
            if out:
                break
        return out

    def homeContent(self, filter=None):
        try:
            page = self._get(self._path('censored', 1))
            lst = self._parse_list(page) if page else []
            if not lst:
                lst = [self._fail()]
            return {'class': self.CLASSES, 'filters': self._filters(), 'list': lst}
        except Exception as e:
            return {'class': self.CLASSES, 'filters': self._filters(),
                    'list': [self._fail(str(e))]}

    def homeVideoContent(self):
        try:
            page = self._get(self._path('censored', 1))
            lst = self._parse_list(page) if page else []
            return {'list': lst or [self._fail()]}
        except Exception as e:
            return {'list': [self._fail(str(e))]}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        try:
            page = self._get(self._path(tid, pg, extend))
            if not page:
                return {'list': [self._fail()], 'page': pg, 'pagecount': pg, 'limit': 24, 'total': 0}
            if '/login' in page[:5000] and 'movie-list' not in page:
                return {'list': [self._fail('该栏目要求登录（无码/演员页限制），有码栏目可看')],
                        'page': pg, 'pagecount': pg, 'limit': 24, 'total': 0}
            if str(tid).startswith('dir:'):
                lst = self._parse_folder_list(page, tid) or self._parse_list(page)
            else:
                lst = self._parse_list(page)
            if not lst:
                return {'list': [self._fail('列表为空，页面结构可能已改版')],
                        'page': pg, 'pagecount': pg, 'limit': 24, 'total': 0}
            pc = self._pagecount(page, pg)
            return {'list': lst, 'page': pg, 'pagecount': pc, 'limit': len(lst),
                    'total': pc * len(lst)}
        except Exception as e:
            return {'list': [self._fail(str(e))], 'page': pg, 'pagecount': pg, 'limit': 24, 'total': 0}

    def searchContent(self, key, quick=False, pg='1'):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        try:
            q = urllib.parse.urlencode({'q': str(key or ''), 'f': 'all', 'page': pg})
            page = self._get('/search?' + q)
            if not page:
                return {'list': [self._fail()], 'page': pg, 'pagecount': pg, 'limit': 24, 'total': 0}
            if '/login' in page[:5000] and 'movie-list' not in page:
                return {'list': [self._fail('搜索被限次/要求登录，稍后再试')],
                        'page': pg, 'pagecount': pg, 'limit': 24, 'total': 0}
            lst = self._parse_list(page)
            pc = self._pagecount(page, pg)
            return {'list': lst or [self._fail('无结果')], 'page': pg, 'pagecount': pc,
                    'limit': len(lst) or 24, 'total': pc * (len(lst) or 0)}
        except Exception as e:
            return {'list': [self._fail(str(e))], 'page': pg, 'pagecount': pg, 'limit': 24, 'total': 0}

    _NAV_WORDS = {'有碼', '有码', '無碼', '无码', '歐美', '欧美', 'FC2', '排行榜',
                  '番號', '番号', '日期', '時長', '时长', '導演', '导演', '片商',
                  '系列', '類別', '类别', '演員', '演员', '發行', '发行'}

    def _panel_fields(self, page):
        # JavDB 详情 panel-block: <div class="panel-block"><strong>標籤:</strong> value/链接</div>
        # 只认 panel-block 内的 strong 标签，避免导航词与相邻字段串位
        fields = {}
        for block in re.split(r'class="panel-block"', page or '')[1:]:
            seg = block[:3000]
            lm = re.search(r'<strong[^>]*>(.*?)</strong>', seg, re.S)
            if not lm:
                continue
            label = self._clean(lm.group(1)).rstrip(':：').strip()
            if not label or label in fields:
                continue
            rest = seg[lm.end():]
            # value 区到本 panel-block 结束（下一个 panel-block 已被 split 切开）
            rest = re.split(r'</div>\s*<div', rest)[0]
            vm = re.search(r'class="value"[^>]*>(.*)', rest, re.S)
            if vm:
                rest = vm.group(1)  # 只取 value 区
            rest = re.sub(r'<a[^>]*copy-to-clipboard[^>]*>.*?</a>', ' ', rest, flags=re.S)
            links = [(_html.unescape(h), self._clean(t))
                     for h, t in re.findall(r'href="([^"]+)"[^>]*>(.*?)</a>', rest, re.S)]
            links = [(h, t) for h, t in links if t and t not in self._NAV_WORDS]
            text = self._clean(re.sub(r'[♀♂]', ' ', rest))
            fields[label] = (text, links)
        return fields

    def _field(self, page, names, fields=None):
        fields = fields if fields is not None else self._panel_fields(page)
        for name in names:
            item = fields.get(name)
            if not item:
                continue
            text, links = item
            if links:
                return ' '.join(t for _, t in links)
            if text and text not in self._NAV_WORDS:
                return text
        return ''

    def _detail_folder(self, path):
        # 演员/片商/系列/标签/清单作品列表：集直接走番号/关键词现查双线
        page = self._get(path)
        if not page:
            return {'list': [dict(self._fail(), vod_play_from='JavDB',
                                  vod_play_url='重试$diag:fail')]}
        name = ''
        nm = re.search(r'class="actor-section-name[^"]*"[^>]*>(.*?)</', page, re.S)
        if nm: name = self._clean(nm.group(1))
        if not name:
            tm = re.search(r'class="current-title"[^>]*>(.*?)</', page, re.S)
            if tm: name = self._clean(tm.group(1))
        if not name:
            tm = re.search(r'<title>(.*?)</title>', page, re.S)
            name = self._clean(tm.group(1)).split('|')[0].strip() if tm else path
        pic = ''
        pm = re.search(r'property="og:image"[^>]+content="([^"]+)"', page)
        if pm: pic = self._abs(pm.group(1))
        videos = [v for v in self._parse_list(page) if not BAD.search(v['vod_name'])]
        eps, eps2 = [], []
        for v in videos[:60]:
            label = self._ep(v['vod_name'])
            code = self._code_of(v['vod_name'])
            if code:
                eps.append(label + '$code:' + code)
                eps2.append(label + '$code2:' + code)
            else:
                kw = self._keywords(v['vod_name'])
                if kw:
                    eps.append(label + '$kw:' + urllib.parse.quote(kw))
                    eps2.append(label + '$kw2:' + urllib.parse.quote(kw))
        if not eps:
            eps = ['暂无可播作品$diag:fail']; eps2 = eps
        vod = {'vod_id': 'folder:' + path, 'vod_name': name or path,
               'vod_pic': pic, 'vod_remarks': '作品列表 %d' % len(videos),
               'vod_content': name or path, 'type_name': 'JavDB',
               'vod_play_from': '番号现查$$$番号备线',
               'vod_play_url': '#'.join(eps) + '$$$' + '#'.join(eps2)}
        return {'list': [vod]}

    def detailContent(self, ids):
        try:
            if isinstance(ids, (list, tuple)):
                vid = str(ids[0]) if ids else ''
            else:
                vid = str(ids or '')
            vid = vid.strip()
            if vid.startswith('folder:'):
                return self._detail_folder(vid[7:])
            if re.match(r'^/(actors|makers|series|video_codes|lists)/', vid) \
                    or vid.startswith('/tags'):
                return self._detail_folder(vid)
            vid = vid.split('/')[-1]
            meta = self._meta.get(vid, {})
            if vid == 'fail' or not vid:
                return {'list': [dict(self._fail(), vod_play_from='JavDB',
                                      vod_play_url='重试$diag:fail')]}
            page = self._get('/v/' + urllib.parse.quote(vid))
            if not page:
                vod = dict(meta)
                vod.setdefault('vod_id', vid)
                vod.setdefault('vod_name', vid)
                vod.setdefault('vod_pic', '')
                code = self._code_of(meta.get('vod_name', ''))
                vod['vod_content'] = '详情加载失败: ' + self._last_err + ('；已带番号线现查' if code else '；列表标题无番号')
                if code:
                    vod['vod_play_from'] = '番号现查$$$番号备线'
                    vod['vod_play_url'] = (code + '$code:' + code + '$$$' +
                                           code + '备线$code2:' + code)
                else:
                    kw = self._keywords(meta.get('vod_name', ''))
                    if kw:
                        vod['vod_play_from'] = '关键词现查$$$关键词备线'
                        vod['vod_play_url'] = (kw + '$kw:' + urllib.parse.quote(kw) + '$$$' +
                                               kw + '备线$kw2:' + urllib.parse.quote(kw))
                    else:
                        vod['vod_play_from'] = '诊断'
                        vod['vod_play_url'] = '无番号无法现查$diag:' + vid
                return {'list': [vod]}
            title = ''
            tm = re.search(r'class="current-title"[^>]*>(.*?)</', page, re.S)
            if tm: title = self._clean(tm.group(1))
            if not title:
                tm = re.search(r'<title>(.*?)</title>', page, re.S)
                title = self._clean(tm.group(1)).split('|')[0].strip() if tm else vid
            code = self._code_of(self._field(page, ['番號', '番号']))
            if code and code not in title:
                title = code + ' ' + title
            pic = ''
            pm = re.search(r'class="video-cover"[^>]*>.*?<img[^>]+(?:data-src|src)="([^"]+)"', page, re.S)
            if not pm:
                pm = re.search(r'property="og:image"[^>]+content="([^"]+)"', page)
            if pm: pic = self._abs(pm.group(1))
            fields = self._panel_fields(page)
            actors = []
            for label in ('演員', '演员'):
                for href, t in fields.get(label, ('', []))[1]:
                    if '/actors/' in href and t not in actors and not BAD.search(t):
                        actors.append(t)
            if not actors:
                for am in re.finditer(r'href="/actors/[^"]+"[^>]*>([^<]+)</a>', page):
                    a = self._clean(am.group(1))
                    if a and a not in actors and a not in self._NAV_WORDS \
                            and not BAD.search(a):
                        actors.append(a)
            tags = []
            for label in ('類別', '类别'):
                for href, t in fields.get(label, ('', []))[1]:
                    if '/tags' in href and t not in tags and not BAD.search(t):
                        tags.append(t)
            if not tags:
                for gm in re.finditer(r'href="/tags\?[^"]+"[^>]*>([^<]+)</a>', page):
                    g = self._clean(gm.group(1))
                    if g and g not in tags and g not in self._NAV_WORDS \
                            and not BAD.search(g):
                        tags.append(g)
            magnets = []
            mm = re.search(r'id="magnets-content"(.*?)(?:</div>\s*</div>|$)', page, re.S)
            seg = mm.group(1) if mm else page
            for mb in re.split(r'class="item"', seg)[1:]:
                lm = re.search(r'href="(magnet:\?[^"]+)"', mb)
                if not lm: continue
                link = _html.unescape(lm.group(1))
                name = ''
                nm = re.search(r'class="magnet-name"[^>]*>.*?<a[^>]*>(.*?)</a>', mb, re.S)
                if nm: name = self._clean(nm.group(1))
                meta_m = re.search(r'class="meta"[^>]*>(.*?)</div>', mb, re.S)
                size = self._clean(meta_m.group(1)) if meta_m else ''
                label = self._ep((name or code or vid) + (' ' + size if size else ''))
                magnets.append((label, link))
            self._magnets[vid] = magnets
            lines, urls = [], []
            if magnets:
                lines.append('磁力')
                urls.append('#'.join('%s$mag:%s:%d' % (n, vid, i)
                                     for i, (n, _) in enumerate(magnets[:30])))
            previews = []
            for vm in re.finditer(r'(?:src|data-src)="(https?://[^"]+\.(?:mp4|m3u8)[^"]*)"', page):
                u = _html.unescape(vm.group(1))
                if u not in previews and not re.search(r'ad|banner', u, re.I):
                    previews.append(u)
            if previews:
                lines.append('预告片')
                urls.append('#'.join('预告%d$%s' % (i + 1, u) for i, u in enumerate(previews[:5])))
            pics = []
            for im in re.finditer(r'class="tile-images".*?(?=<div class="|$)', page, re.S):
                for pm2 in re.finditer(r'<img[^>]+(?:data-src|src)="([^"]+)"', im.group(0)):
                    u = self._abs(pm2.group(1))
                    if u not in pics: pics.append(u)
            if pics:
                lines.append('剧照')
                urls.append('图集$pics://' + '&&'.join(pics[:60]))
            code = code or self._code_of(title) or self._code_of(meta.get('vod_name', ''))
            if code:
                lines.append('番号现查')
                urls.append(code + '$code:' + code)
                lines.append('番号备线')
                urls.append(code + '备线$code2:' + code)
            else:
                kw = self._keywords(title, actors)
                if kw:
                    lines.append('关键词现查')
                    urls.append(kw + '$kw:' + urllib.parse.quote(kw))
                    lines.append('关键词备线')
                    urls.append(kw + '备线$kw2:' + urllib.parse.quote(kw))
            # 相关推荐（你可能也喜歡）：集走番号/关键词现查，敏感标题过滤
            ridx = page.find('你可能也喜歡')
            if ridx < 0: ridx = page.find('你可能也喜欢')
            if ridx >= 0:
                rel_eps, seen_r = [], set()
                for rv in self._parse_list(page[ridx:ridx + 30000]):
                    if rv['vod_id'] == vid or rv['vod_id'] in seen_r:
                        continue
                    seen_r.add(rv['vod_id'])
                    rcode = self._code_of(rv['vod_name'])
                    if rcode:
                        rel_eps.append(self._ep(rv['vod_name']) + '$code:' + rcode)
                    else:
                        rkw = self._keywords(rv['vod_name'])
                        if rkw:
                            rel_eps.append(self._ep(rv['vod_name']) + '$kw:' +
                                           urllib.parse.quote(rkw))
                    if len(rel_eps) >= 12:
                        break
                if rel_eps:
                    lines.append('相关推荐')
                    urls.append('#'.join(rel_eps))
            if not lines:
                lines.append('诊断')
                urls.append('无磁力且无番号$diag:' + vid)
            vod = {
                'vod_id': vid, 'vod_name': title, 'vod_pic': pic or meta.get('vod_pic', ''),
                'vod_remarks': self._field(page, ['日期', '發行日期', '发行日期']),
                'vod_content': ' '.join(x for x in [
                    ('番号 ' + code) if code else '',
                    ('时长 ' + self._field(page, ['時長', '时长'])) if self._field(page, ['時長', '时长']) else '',
                    ('片商 ' + self._field(page, ['片商'])) if self._field(page, ['片商']) else '',
                    ('系列 ' + self._field(page, ['系列'])) if self._field(page, ['系列']) else '',
                ] if x),
                'type_name': ' '.join(tags[:5]) or 'JavDB',
                'vod_year': (re.search(r'(19|20)\d{2}', self._field(page, ['日期'])) or [''])[0]
                            if self._field(page, ['日期']) else '',
                'vod_area': '日本',
                'vod_actor': ' '.join(actors[:8]),
                'vod_director': self._field(page, ['導演', '导演']),
                'vod_play_from': '$$$'.join(lines),
                'vod_play_url': '$$$'.join(urls),
            }
            return {'list': [vod]}
        except Exception as e:
            return {'list': [dict(self._fail(str(e)), vod_play_from='JavDB',
                                  vod_play_url='重试$diag:fail')]}

    def playerContent(self, flag, id, vipFlags=None):
        try:
            eid = str(id or '')
            header = {'User-Agent': UA, 'Referer': self.host + '/'}
            if eid.startswith('code2:'):
                return self._play_by_code(eid[6:], alt=True)
            if eid.startswith('code:'):
                return self._play_by_code(eid[5:])
            if eid.startswith('kw2:'):
                return self._play_by_keyword(urllib.parse.unquote(eid[4:]), alt=True)
            if eid.startswith('kw:'):
                return self._play_by_keyword(urllib.parse.unquote(eid[3:]))
            if eid.startswith('diag:'):
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '', 'header': header,
                        'format': '', 'msg': 'JavDB 被 CF 拦截且无番号，无法现查直链'}
            if eid.startswith('mag:'):
                _, vid, idx = eid.split(':', 2)
                magnets = self._magnets.get(vid) or []
                if not magnets:
                    self.detailContent(vid)
                    magnets = self._magnets.get(vid) or []
                i = int(idx or 0)
                if 0 <= i < len(magnets):
                    return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': magnets[i][1],
                            'header': header, 'format': ''}
                code = self._code_of((self._meta.get(vid) or {}).get('vod_name', ''))
                if code:
                    return self._play_by_code(code)
                kw = self._keywords((self._meta.get(vid) or {}).get('vod_name', ''))
                if kw:
                    return self._play_by_keyword(kw)
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '', 'header': header,
                        'format': '', 'msg': '磁力已失效且无番号，无法现查直链'}
            if eid.startswith('pics://'):
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': eid,
                        'header': header, 'format': ''}
            if eid.startswith('magnet:'):
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': eid,
                        'header': header, 'format': ''}
            if '.m3u8' in eid:
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': eid,
                        'header': header, 'format': 'application/x-mpegURL'}
            if '.mp4' in eid:
                return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': eid,
                        'header': header, 'format': 'video/mp4'}
            code = self._code_of(eid)
            if code:
                return self._play_by_code(code)
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '', 'header': header,
                    'format': '', 'msg': '播放地址无法解析: ' + eid[:60]}
        except Exception as e:
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': '',
                    'header': {'User-Agent': UA}, 'format': '', 'msg': '播放现查失败: ' + type(e).__name__}

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|mkv|avi|mov|flv|ts)(\?|$)', str(url or ''), re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, 'text/plain', b'not found', {}]
