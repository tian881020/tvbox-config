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
# 剧照 pics 线。敏感过滤：幼态/师生/学生/萝莉/偷拍/流出/强奸/乱伦等类与标题不进壳；
# 动漫栏目不收。骨架：继承 base.spider 三级导入、移动UA、单请求5秒/总时限12秒、
# 失败条目带原因、失败不缓存、vod_id只存站内id、gzip、extend镜像、快照栏目+
# 首页list（403时为诊断条目，非空）、header dict、localProxy四项。只GET公开内容。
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
    HOSTS = ['https://javdb.com', 'https://javdb582.com', 'https://javdb581.com',
             'https://javdb580.com', 'https://javdb575.com', 'https://javdb570.com']
    CLASSES = [
        {'type_id': 'censored', 'type_name': '有码'},
        {'type_id': 'uncensored', 'type_name': '无码'},
        {'type_id': 'western', 'type_name': '欧美'},
        {'type_id': 'fc2', 'type_name': 'FC2'},
        {'type_id': 'rankings', 'type_name': '排行榜'},
        {'type_id': 'censored:download', 'type_name': '有码·可下载'},
        {'type_id': 'censored:cnsub', 'type_name': '有码·中字'},
        {'type_id': 'uncensored:download', 'type_name': '无码·可下载'},
        {'type_id': 'fc2:download', 'type_name': 'FC2·可下载'},
        {'type_id': 'western:download', 'type_name': '欧美·可下载'},
    ]
    ROUTES = {'censored': '/', 'uncensored': '/uncensored', 'western': '/western',
              'fc2': '/fc2', 'rankings': '/rankings/movies'}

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
                    'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': host + '/'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read(2 * 1024 * 1024)
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    txt = raw.decode('utf-8', 'ignore')
                    if 'Just a moment' in txt or 'cf_chl' in txt:
                        raise IOError('CF挑战页')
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

    def _path(self, tid, pg):
        base, _, filt = str(tid or 'censored').partition(':')
        route = self.ROUTES.get(base, '/')
        q = {}
        if filt == 'download': q['f'] = 'download'
        elif filt == 'cnsub': q['f'] = 'cnsub'
        if pg > 1: q['page'] = pg
        return route + (('?' + urllib.parse.urlencode(q)) if q else '')

    def homeContent(self, filter=None):
        try:
            page = self._get(self._path('censored', 1))
            lst = self._parse_list(page) if page else []
            if not lst:
                lst = [self._fail()]
            return {'class': self.CLASSES, 'filters': {}, 'list': lst}
        except Exception as e:
            return {'class': self.CLASSES, 'filters': {}, 'list': [self._fail(str(e))]}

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
            page = self._get(self._path(tid, pg))
            if not page:
                return {'list': [self._fail()], 'page': pg, 'pagecount': pg, 'limit': 24, 'total': 0}
            if '/login' in page[:5000] and 'movie-list' not in page:
                return {'list': [self._fail('该栏目要求登录（无码/演员页限制），有码栏目可看')],
                        'page': pg, 'pagecount': pg, 'limit': 24, 'total': 0}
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

    def _field(self, page, names):
        for name in names:
            m = re.search(re.escape(name) + r'\s*[:：]?\s*</strong>\s*<span[^>]*>(.*?)</span>', page, re.S)
            if not m:
                m = re.search(re.escape(name) + r'[^<]*</[^>]+>\s*(?:<[^>]+>)*([^<]+)', page)
            if m:
                v = self._clean(m.group(1))
                if v: return v
        return ''

    def detailContent(self, ids):
        try:
            if isinstance(ids, (list, tuple)):
                vid = str(ids[0]) if ids else ''
            else:
                vid = str(ids or '')
            vid = vid.strip().split('/')[-1]
            meta = self._meta.get(vid, {})
            if vid == 'fail' or not vid:
                return {'list': [dict(self._fail(), vod_play_from='JavDB',
                                      vod_play_url='重试$' + self.host + '/')]}
            page = self._get('/v/' + urllib.parse.quote(vid))
            if not page:
                vod = dict(meta)
                vod.setdefault('vod_id', vid)
                vod.setdefault('vod_name', vid)
                vod.setdefault('vod_pic', '')
                vod['vod_content'] = '详情加载失败: ' + self._last_err
                vod['vod_play_from'] = 'JavDB'
                vod['vod_play_url'] = '打开详情页$' + self.host + '/v/' + vid
                return {'list': [vod]}
            title = ''
            tm = re.search(r'class="current-title"[^>]*>(.*?)</', page, re.S)
            if tm: title = self._clean(tm.group(1))
            if not title:
                tm = re.search(r'<title>(.*?)</title>', page, re.S)
                title = self._clean(tm.group(1)).split('|')[0].strip() if tm else vid
            code = self._field(page, ['番號', '番号'])
            if code and code not in title:
                title = code + ' ' + title
            pic = ''
            pm = re.search(r'class="video-cover"[^>]*>.*?<img[^>]+(?:data-src|src)="([^"]+)"', page, re.S)
            if not pm:
                pm = re.search(r'property="og:image"[^>]+content="([^"]+)"', page)
            if pm: pic = self._abs(pm.group(1))
            actors = []
            for am in re.finditer(r'href="/actors/[^"]+"[^>]*>([^<]+)</a>', page):
                a = self._clean(am.group(1))
                if a and a not in actors: actors.append(a)
            tags = []
            for gm in re.finditer(r'href="/tags\?[^"]+"[^>]*>([^<]+)</a>', page):
                g = self._clean(gm.group(1))
                if g and g not in tags and not BAD.search(g): tags.append(g)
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
            if not lines:
                lines.append('JavDB')
                urls.append('打开详情页$' + self.host + '/v/' + vid)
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
                                  vod_play_url='重试$' + self.host + '/')]}

    def playerContent(self, flag, id, vipFlags=None):
        try:
            eid = str(id or '')
            header = {'User-Agent': UA, 'Referer': self.host + '/'}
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
                return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': self.host + '/v/' + vid,
                        'header': header, 'format': ''}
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
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': eid or self.host + '/',
                    'header': header, 'format': ''}
        except Exception:
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': self.host + '/',
                    'header': {'User-Agent': UA, 'Referer': self.host + '/'}, 'format': ''}

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|mkv|avi|mov|flv|ts)(\?|$)', str(url or ''), re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, 'text/plain', b'not found', {}]
