# -*- coding: utf-8 -*-
# SupJav (https://supjav.com/zh/) TVBox Python 源 —— 盲写版 2026-12-16
# v2(2026-12-16): 写源网络仍 CF 403(Just a moment, curl_cffi chrome131 实测亦403,属IP信誉拦截,
#   测不准≠失效,手机网络待验)。镜像实查: supjav.tv->ww17停放页、.cc跳博彩、.xyz跳广告、
#   .one为异站、ww1~3/m/zh子域全断连,全部剔除,只留 supjav.com+www 双域名竞速(原5域名串行最长12秒)。
#   请求层降级: curl_cffi/cloudscraper 壳里有则用(可选导入),无则 urllib+cookie jar+完整浏览器头;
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
    from curl_cffi import requests as _curl_requests
except Exception:
    _curl_requests = None
try:
    import cloudscraper as _cloudscraper
except Exception:
    _cloudscraper = None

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
BAD = re.compile(r'萝莉|幼女|未成年|少女|学生|loli|teen|preteen|underage|'
                 r'schoolgirl|child|student|stepmom|stepsister', re.I)
# 栏目快照（盲写兜底：首页最新 + 搜索型栏目；真实栏目以首页 nav 动态抓为准）
SNAP_CLASSES = [
    {'type_id': '', 'type_name': '最新'},
    {'type_id': 'search:uncensored', 'type_name': '无码'},
    {'type_id': 'search:chinese subtitle', 'type_name': '中文字幕'},
    {'type_id': 'search:FC2', 'type_name': 'FC2'},
    {'type_id': 'search:amateur', 'type_name': '素人'},
]


class Spider(_BaseSpider):
    def __init__(self):
        self.hosts = list(HOSTS)
        self.host = self.hosts[0]
        self._bad_until = {}
        self._meta = {}
        self._diag = ''
        self._cookies = http.cookiejar.CookieJar()
        self._scraper = None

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
        降级链: curl_cffi(TLS指纹) -> cloudscraper -> urllib+cookie,壳里有什么用什么。"""
        left = 5.0
        if deadline:
            left = min(5.0, deadline - time.time())
            if left <= 0.3:
                self._diag = '总时限耗尽'
                return '', ''
        headers = self._headers(referer)
        # 1) curl_cffi
        if _curl_requests is not None:
            try:
                r = _curl_requests.get(url, headers=headers, timeout=left,
                                       impersonate='chrome131',
                                       allow_redirects=not no_redirect)
                if no_redirect and r.status_code in (301, 302, 303, 307, 308):
                    loc = r.headers.get('Location') or ''
                    if loc:
                        return urllib.parse.urljoin(url, loc), ''
                if r.status_code == 200 and 'Just a moment' not in r.text:
                    return str(r.url), r.text
                self._diag = 'HTTP %s(curl_cffi)%s' % (
                    r.status_code, ' CF挑战' if 'Just a moment' in r.text else '')
                if r.status_code != 403:
                    return '', ''
            except Exception as e:
                self._diag = 'curl_cffi %s' % str(e)[:50]
        # 2) cloudscraper
        if _cloudscraper is not None:
            try:
                if self._scraper is None:
                    self._scraper = _cloudscraper.create_scraper()
                r = self._scraper.get(url, headers=headers, timeout=left,
                                      allow_redirects=not no_redirect)
                if no_redirect and r.status_code in (301, 302, 303, 307, 308):
                    loc = r.headers.get('Location') or ''
                    if loc:
                        return urllib.parse.urljoin(url, loc), ''
                if r.status_code == 200 and 'Just a moment' not in r.text:
                    return r.url, r.text
                self._diag = 'HTTP %s(cloudscraper)' % r.status_code
                if r.status_code != 403:
                    return '', ''
            except Exception as e:
                self._diag = 'cloudscraper %s' % str(e)[:50]
        # 3) urllib + cookie jar(会话保持,CF放行后cookie可复用)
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
            return {'list': [{'vod_id': vid,
                              'vod_name': meta.get('name') or ('加载失败: ' + self._diag),
                              'vod_pic': meta.get('pic', ''), 'vod_remarks': '截图发我定位',
                              'vod_play_from': '诊断', 'vod_play_url': '重试$fail'}]}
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
        play_from = '$$$'.join(s[0] for s in servers)
        play_url = '$$$'.join('播放$%s' % s[1] for s in servers)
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
            return True  # 网络异常不误杀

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
        deadline = time.time() + 12
        header = {'User-Agent': UA, 'Referer': self.host + '/'}
        data_link = str(id or '').strip()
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
