# -*- coding: utf-8 -*-
# XBabe (https://xbabe.com) TVBox Python 源（2026-12-16 实测新写）
# 结构：KVS 变体：首页 /<页>/ 分类 /categories/videos/<slug>/ 搜索 /search/?q=<词>，详情 /videos/<slug>/ 内 get_file 多清晰度 mp4（trailer 过滤）
# 骨架：继承 base.spider 三级导入、移动 UA、单请求 5 秒总时限 12 秒、
# 失败条目、失败不缓存、敏感过滤、gzip、extend 镜像、栏目快照带首页列表、
# 真直链门禁（parse:0 前验媒体头，验不过降级 parse:1）。
import sys, re, json, time, gzip, zlib, base64, html as _html
import urllib.request, urllib.parse, urllib.error
try:
    import requests
except Exception:
    requests = None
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
BAD = re.compile(r'萝莉|幼女|未成年|少女|学生|loli|teen|preteen|underage|schoolgirl|student|stepmom|stepsister|stepdad', re.I)
_SNAP_B64 = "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"

class Spider(_BaseSpider):
    HOSTS = ['https://xbabe.com','https://www.xbabe.com']
    CLASSES = [('home','最新'),('mom','妈妈'),('milf','熟女'),('mature','成熟'),('japanese','日本'),('anal','肛交'),('big-tits','大胸'),('big-ass','大臀'),('solo-girl','独奏'),('erotic','情色'),('bbw','丰满'),('hd','高清')]
    def __init__(self):
        self.hosts = list(self.HOSTS); self.host = self.hosts[0]
        self._bad_until = {}; self._meta = {}; self._play_cache = {}
    def getDependence(self): return []
    def getName(self): return 'XBabe'
    def destroy(self): return None
    def action(self, action): return {}
    def init(self, extend=''):
        try:
            extra = []
            if isinstance(extend, dict): extend = json.dumps(extend)
            if isinstance(extend, str) and extend.strip():
                ext = extend.strip()
                if ext.startswith('{'):
                    cfg = json.loads(ext)
                    if cfg.get('host'): extra.append(str(cfg['host']))
                    extra += [str(h) for h in cfg.get('hosts') or []]
                elif ext.startswith('http'): extra.append(ext)
            extra = ['%s://%s' % (urllib.parse.urlparse(h).scheme, urllib.parse.urlparse(h).netloc)
                     for h in extra if h.startswith('http')]
            if extra:
                self.hosts = extra + [h for h in self.hosts if h not in extra]
                self.host = self.hosts[0]
        except Exception: pass
    def _clean(self, s):
        return re.sub(r'\s+', ' ', _html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()
    def _fail(self, why='网络超时'):
        return {'vod_id': 'fail', 'vod_name': '加载失败: ' + why, 'vod_pic': '', 'vod_remarks': '下拉刷新重试'}
    def _get(self, path, deadline=None):
        deadline = deadline or time.time() + 12
        hosts = sorted(self.hosts, key=lambda h: self._bad_until.get(h, 0) > time.time())
        for host in hosts + hosts:
            if time.time() >= deadline: break
            try:
                req = urllib.request.Request(host + path, headers={
                    'User-Agent': UA, 'Accept-Encoding': 'gzip',
                    'Accept-Language': 'zh-CN,zh;q=0.9', 'Referer': host + '/'})
                with urllib.request.urlopen(req, timeout=min(5, max(1, deadline - time.time()))) as r:
                    raw = r.read()
                    enc = (r.headers.get('Content-Encoding') or '').lower()
                    if 'gzip' in enc: raw = gzip.decompress(raw)
                    elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                    page = raw.decode('utf-8', 'ignore')
                    if len(page) > 2000 and 'Just a moment' not in page:
                        self.host = host; return page
            except Exception: pass
            self._bad_until[host] = time.time() + 600
        return ''
    def _page(self, items, pg):
        items = [i for i in items if i]
        return {'list': items or [self._fail()], 'page': pg, 'pagecount': 999 if items else 1,
                 'limit': len(items), 'total': 9999 if items else 0}
    def homeContent(self, filter=None):
        try:
            import threading
            threading.Thread(target=self.homeVideoContent, daemon=True).start()
        except Exception: pass
        try:
            snap = json.loads(zlib.decompress(base64.b64decode(_SNAP_B64)).decode())
            if snap.get('class'):
                return {'class': snap['class'], 'filters': {}, 'list': snap.get('list', [])}
        except Exception: pass
        return {'class': [{'type_id': t, 'type_name': n} for t, n in self.CLASSES],
                 'filters': {}, 'list': self.homeVideoContent().get('list', [])}
    def homeVideoContent(self):
        return {'list': self.categoryContent(self.CLASSES[0][0], 1).get('list', [])}
    def _probe_media(self, url, header):
        try:
            req = urllib.request.Request(url, headers=dict(header, Range='bytes=0-2047'))
            with urllib.request.urlopen(req, timeout=5) as r:
                head = r.read(2048)
                ct = (r.headers.get('Content-Type') or '').lower()
                return head.startswith(b'#EXTM3U') or b'ftyp' in head[:16] or 'video' in ct or 'mpegurl' in ct
        except urllib.error.HTTPError as e:
            return e.code in (403, 429) or e.code >= 500
        except Exception:
            return True
    def isVideoFormat(self, url):
        return (url or '').lower().split('?')[0].endswith(('.mp4', '.m3u8', '.mov', '.mkv'))
    def manualVideoCheck(self): return True
    def localProxy(self, param): return [404, 'text/plain', b'Not Found', {}]

    def _items(self, page):
        items, seen = [], set()
        for m in re.finditer(r'href="https://(?:www\.)?xbabe\.com/videos/([a-z0-9-]+)/"', page):
            vid = m.group(1)
            if vid in seen: continue
            seen.add(vid)
            block = page[m.start():m.start()+1500]
            title = self._clean((re.search(r'class="title">([^<]+)<', block) or [None,''])[1]) or vid.replace('-',' ').title()
            pic = (re.search(r'data-original="(https://[^"]+\.jpg)"', block) or [None,''])[1]
            dur = (re.search(r'class="duration">([\d:]+)<', block) or [None,''])[1]
            if BAD.search(title): continue
            it = {'vod_id': vid, 'vod_name': title, 'vod_pic': pic, 'vod_remarks': dur}
            self._meta[vid] = it; items.append(it)
        return items[:60]
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        pg = max(1, int(pg or 1)); tid = str(tid or 'home')
        if tid == 'home':
            path = '/' if pg == 1 else '/%d/' % pg
        else:
            path = '/categories/videos/%s/' % tid
            if pg > 1: path += '%d/' % pg
        return self._page(self._items(self._get(path)), pg)
    def searchContent(self, key, quick=False, pg='1'):
        pg = max(1, int(pg or 1))
        path = '/search/?q=' + urllib.parse.quote(str(key))
        if pg > 1: path += '&page=%d' % pg
        return self._page(self._items(self._get(path)), pg)
    def _srcs(self, page):
        out = []
        for u in re.findall(r'https://(?:www\.)?xbabe\.com/get_file/[^"\' ]+\.mp4/[^"\' ]*', page):
            if 'trailer' in u: continue
            m = re.search(r'_(\d+p)\.mp4', u)
            label = m.group(1) if m else '原画'
            if label not in [l for l, _ in out]: out.append((label, _html.unescape(u)))
        return out
    def detailContent(self, ids):
        ids = ids if isinstance(ids, (list, tuple)) else [ids]
        out = []
        for vid in ids:
            vid = str(vid).strip()
            if not vid or vid == 'fail': continue
            page = self._get('/videos/%s/' % vid.strip('/'))
            title = self._clean((re.search(r'property="og:title" content="([^"]+)"', page) or [None,''])[1])
            pic = (re.search(r'property="og:image" content="([^"]+)"', page) or [None,''])[1]
            meta = self._meta.get(vid, {})
            srcs = self._srcs(page)
            lines = [l for l, _ in srcs] or ['播放']
            urls = ['%s$%s|%s' % (l, vid, l) for l in lines]
            out.append({'vod_id': vid, 'vod_name': title or meta.get('vod_name',''),
                        'vod_pic': pic or meta.get('vod_pic',''), 'vod_remarks': meta.get('vod_remarks',''),
                        'vod_play_from': '$$$'.join(lines), 'vod_play_url': '$$$'.join(urls)})
        return {'list': out}
    def playerContent(self, flag, id, vipFlags=None):
        vid, _, label = str(id).partition('|')
        referer = self.host + '/videos/' + vid.strip('/') + '/'
        header = {'User-Agent': UA, 'Referer': referer}
        srcs = self._srcs(self._get('/videos/%s/' % vid.strip('/')))
        url = ''
        for l, u in srcs:
            if l == (label or flag): url = u; break
        if not url and srcs: url = srcs[0][1]
        if url and self._probe_media(url, header):
            return {'parse': 0, 'jx': 0, 'playUrl': '', 'url': url, 'header': header, 'format': 'video/mp4'}
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': referer, 'header': header, 'format': 'video/mp4'}
