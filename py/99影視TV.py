# -*- coding: utf-8 -*-
# 99影視TV (99itv.cc) v2.0 — 直連優先 + 挑戰頁識別 + /index.php 免挑戰路徑 + 7槽位片庫 + 真分頁
# ★写源必加清单（v1.1）
# ①大圖片：列表 item 四件套 style={'type':'rect','ratio':1.78} + land=1 + ratio=1.78 + type_name（CARD_ON 開關）
# ②二級分類/篩選器：homeContent 返 filters（key=一級 type_id，值=站方完整 7 槽位 slug）+ categoryContent 消費 extend（參數名 filter）
# ③搜索：searchContent(key,quick,pg) 關鍵詞 quote()，走 /index.php/search 免挑戰路徑
# ★写源必检查清单（v1.1）
# ①翻頁：page/pagecount/limit/total 四件齊全，pagecount 由 /show/ 7 槽位第 4 段真解析（禁 999 偽分頁）
# ②多線路：vod_play_from 以 $$$ 分隔，逐線解析 detail 頁 7 個 module-play-list-content
# ③播放全通：playerContent 只回 {'parse':0,'url','header'(dict)}；player_aaaa encrypt=1 → unquote 出 m3u8
# ④分類：4 大主分類 + 站方 /show/ 子分類 + 地區/年份/排序/字母篩選行
# ⑤圖片：og:image 優先，過濾 loading.svg/placeholder；cdn.94580.in 直連無防盜鏈
# 必加/必检查清单结束
# ★写源前必调·三底座：記憶庫『知識庫/影視源開發』→ 技能包 SKILL_INDEX v2（L0 tvbox-py-v73 母版）→ 母版 71模板.py
import os
import re
import json
import gzip
import zlib
import ssl
import time
import urllib.parse
import urllib.request

try:
    import sys
    sys.path.append('..')
except Exception:
    pass

try:
    from base.spider import Spider as _BaseSpider
except Exception:
    class _BaseSpider(object):
        pass

try:
    ssl._create_default_https_context = ssl._create_unverified_context
except Exception:
    pass

_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
_CACHE_DIR = '/sdcard/破解/.itv_cache'
CARD_ON = True
CARD_TYPE = 'rect'
CARD_LAND = 1
CARD_RATIO = 1.78
PROBE_ON = True
PLAY_PROXY = 'auto'  # 'auto'=先探直连，不通才走 localProxy；True=强制代理；False=强制直连
LOCAL_PROXY = 'http://127.0.0.1:9978/proxy?do=py&url='
_BAD_PIC = ('loading.svg', 'placeholder', 'nopic', 'noimg', 'grey.gif', 'blank.gif', '/mxtheme/images/', 'default.jpg', 'data:image')
_CHALLENGE = ('Just a moment', 'cf-browser-verification', 'Sorry, you have been blocked', 'Checking your browser')
_ROWNAME = {0: '類型', 1: '地區', 2: '語言', 4: '排序', 5: '字母', 6: '年份'}


class Spider(_BaseSpider):
    def __init__(self):
        self.host = 'https://99itv.cc'
        self.ua = _UA
        self.relay = 'https://r.jina.ai/'
        self.direct_first = True
        self.timeout = 15
        self.last = 0
        self.cats = [
            {'type_id': 'movie', 'type_name': '電影'},
            {'type_id': 'drama', 'type_name': '電視劇'},
            {'type_id': 'variety', 'type_name': '綜藝'},
            {'type_id': 'anime', 'type_name': '動漫'},
        ]
        self.classes = list(self.cats)
        self.filters = {}
        self._meta_loaded = False
        self._h = ''
        self._ps = {}
        self._pl = {}
        self._pxd = {}

    def getName(self):
        return '99影視TV'

    def init(self, extend=''):
        pass

    def getDependence(self):
        return []

    def destroy(self):
        pass

    def _log(self, msg):
        return None

    def _chan(self, text):
        if not text:
            return True
        head = text[:3000]
        for x in _CHALLENGE:
            if x in head:
                return True
        return False

    def _clean(self, s):
        if not s:
            return ''
        s = re.sub(r'<script[\s\S]*?</script>|<style[\s\S]*?</style>', '', str(s), flags=re.I)
        s = re.sub(r'<[^>]+>', ' ', s)
        try:
            import html
            s = html.unescape(s)
        except Exception:
            pass
        return re.sub(r'\s+', ' ', s).strip()

    def _fix(self, url):
        if not url:
            return ''
        url = str(url).strip().replace('&amp;', '&')
        if url.startswith('//'):
            return 'https:' + url
        if url.startswith('/'):
            return self.host + url
        if not re.match(r'https?://', url, re.I):
            return self.host + '/' + url.lstrip('/')
        return url

    def _pic_fix(self, u):
        # ★必检⑤(方法级) 图片占位清洗：过滤 loading.svg/placeholder/灰图，空串交给上层兜底
        if not u:
            return ''
        u = str(u).strip().replace('&amp;', '&')
        if any(x in u for x in _BAD_PIC):
            return ''
        return self._fix(u)

    def _probe(self, firsts):
        # ★必检②(方法级) 多线路并发探活 + 直接取站点接口名 player_aaaa.from，死线排最后保留
        if not firsts:
            return []
        ref = self.host + '/'

        def one(x):
            try:
                html = self._get(x, ref)
                if not html:
                    return (0, '', '')
                m = re.search(r'var\s+player_aaaa\s*=\s*(\{[\s\S]*?\})\s*</script>', html)
                if not m:
                    return (1 if 'player_' in html else 0, '', '')
                d = json.loads(m.group(1))
                u = urllib.parse.unquote(str(d.get('url') or ''))
                if str(d.get('encrypt', '0')) == '2':
                    import base64
                    u = base64.b64decode(u).decode('utf-8', 'ignore')
                if u:
                    if len(self._pl) > 200:
                        self._pl.clear()
                    self._pl[x] = u
                return (1 if u else 0, str(d.get('from') or '').strip(), u)
            except Exception:
                return (0, '', '')
        try:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=4) as ex:
                return list(ex.map(one, firsts))
        except Exception:
            return [(1, '') for _ in firsts]

    def _cache_get(self, key, ttl=43200):
        try:
            p = os.path.join(_CACHE_DIR, key + '.json')
            if time.time() - os.path.getmtime(p) > ttl:
                return None
            with open(p, encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return None

    def _cache_put(self, key, obj):
        try:
            if not os.path.isdir(_CACHE_DIR):
                os.makedirs(_CACHE_DIR)
            with open(os.path.join(_CACHE_DIR, key + '.json'), 'w', encoding='utf-8') as f:
                json.dump(obj, f, ensure_ascii=False)
        except Exception:
            pass

    def _fetch(self, target, referer=None):
        # ★必检②(方法级) 单次 HTTP 请求层：gzip/deflate 解压 + 编码容错
        h = {
            'User-Agent': self.ua,
            'Referer': referer or (self.host + '/'),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'zh-TW,zh;q=0.9,zh-CN;q=0.8,en;q=0.7',
            'Accept-Encoding': 'gzip, deflate',
        }
        if target.startswith(self.relay):
            h['x-respond-with'] = 'html'
        req = urllib.request.Request(target, headers=h)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with urllib.request.urlopen(req, timeout=self.timeout, context=ctx) as r:
            raw = r.read()
            enc = (r.info().get('Content-Encoding') or '').lower()
            if enc == 'gzip':
                raw = gzip.decompress(raw)
            elif enc == 'deflate':
                try:
                    raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                except Exception:
                    raw = zlib.decompress(raw)
            return raw.decode('utf-8', errors='ignore')

    def _get(self, url, referer=None, retry=2, raw=False):
        # ★必检③(方法级) 通道层：直连优先 → 中继兜底，挑战页/403 自动跳下一条
        url = self._fix(url)
        targets = [self.relay + url, url] if not self.direct_first else [url, self.relay + url]
        for i in range(retry):
            for t in targets:
                wait = 0.25 - (time.time() - self.last)
                if wait > 0:
                    time.sleep(wait)
                try:
                    text = self._fetch(t, referer)
                    self.last = time.time()
                    if not text:
                        continue
                    if not raw and self._chan(text):
                        self._log('挑戰頁: ' + t[:60])
                        continue
                    return text
                except Exception as e:
                    self._log('請求失敗: %s %s' % (t[:60], e))
            time.sleep(0.4 + i * 0.6)
        return ''

    def _home_html(self):
        if not self._h:
            self._h = self._get('/')
        return self._h

    def _parse_items(self, html):
        # ★必检⑤(方法级) 列表卡片层：module-card/poster-item 双结构通吃，占位图强制过滤
        arr, seen = [], set()
        if not html:
            return arr
        pos = [m.start() for m in re.finditer(r'class="[^"]*\bmodule-(?:card|poster)-item(?![\w-])', html)]
        blocks = []
        if pos:
            for i, p in enumerate(pos):
                e = pos[i + 1] if i + 1 < len(pos) else min(len(html), p + 2500)
                blocks.append(html[p:e])
        else:
            for m in re.finditer(r'/detail/[A-Za-z0-9]+\.html', html):
                blocks.append(html[max(0, m.start() - 400):m.start() + 900])
        for b in blocks:
            hm = re.search(r'href="[^"]*?/detail/([A-Za-z0-9]+)\.html"', b)
            if not hm:
                continue
            vid = hm.group(1)
            if vid in seen:
                continue
            pic = ''
            for pm in re.finditer(r'(?:data-original|data-src|src)="([^"]+)"', b, re.I):
                u = pm.group(1)
                if u and not any(x in u for x in _BAD_PIC):
                    pic = self._pic_fix(u)
                    break
            name = ''
            for p in (r'alt="([^"]+)"', r'<strong[^>]*>([\s\S]{1,60}?)</strong>', r'title="([^"]+)"'):
                m = re.search(p, b, re.I)
                if m:
                    name = self._clean(m.group(1))
                    if name:
                        break
            if not name:
                continue
            seen.add(vid)
            it = {'vod_id': vid, 'vod_name': name, 'vod_pic': pic}
            rm = re.search(r'module-item-note"[^>]*>([\s\S]{0,40}?)<', b)
            remark = self._clean(rm.group(1)) if rm else ''
            if remark:
                it['vod_remarks'] = remark
            cm = re.search(r'module-card-item-class"[^>]*>([\s\S]{0,30}?)<', b)
            tname = self._clean(cm.group(1)) if cm else ''
            if CARD_ON:
                it['style'] = {'type': CARD_TYPE, 'ratio': CARD_RATIO}
                it['land'] = CARD_LAND
                it['ratio'] = CARD_RATIO
                it['type_name'] = tname or remark or ''
            elif tname:
                it['type_name'] = tname
            arr.append(it)
        return arr

    def _parse_pagecount(self, html, cur, n):
        # ★必检①(方法级) 真分頁層：从 /show/ 7 槽位第 4 段取最大页码，禁 999 伪分页
        mx = cur
        if html:
            for m in re.finditer(r'/show/([^/"\'?#]+?)\.html', html):
                parts = m.group(1).split('-')
                if len(parts) == 7 and parts[3].isdigit():
                    p = int(parts[3])
                    if p > mx:
                        mx = p
        if mx <= cur and n >= 12:
            return cur + 1
        return mx

    def _parse_meta(self, html, tid):
        subs, rows = [], {}
        if not html:
            return subs, []
        for m in re.finditer(r'<a[^>]+href="(/show/([^"/?]+?)\.html)"[^>]*>([\s\S]{0,90}?)</a>', html):
            slug = m.group(2)
            name = self._clean(m.group(3))
            if not name or len(name) > 20:
                continue
            parts = slug.split('-')
            if len(parts) != 7:
                continue
            slot, val = -1, ''
            if parts[0] != tid and not any(parts[k] for k in (1, 2, 4, 5, 6)):
                slot, val = 0, parts[0]
            else:
                for k in (1, 2, 4, 5, 6):
                    if parts[k]:
                        slot, val = k, parts[k]
                        break
            if slot < 0 or not val:
                continue
            if slot == 0:
                if '全部' in name or val == tid:
                    continue
                if val not in [s['type_id'] for s in subs]:
                    subs.append({'type_id': val, 'type_name': name})
                opt = {'n': name, 'v': slug}
            else:
                opt = {'n': name, 'v': slug}
            lst = rows.setdefault(slot, [{'n': '全部', 'v': ''}])
            if opt['v'] not in [o['v'] for o in lst]:
                lst.append(opt)
        fl = []
        for slot in sorted(rows):
            if len(rows[slot]) > 1:
                fl.append({'key': 'slot_%d' % slot, 'name': _ROWNAME.get(slot, '篩選'), 'value': rows[slot]})
        return subs, fl

    def _load_meta(self):
        if self._meta_loaded:
            return
        self._meta_loaded = True
        c = self._cache_get('meta')
        if c and c.get('classes') and c.get('filters'):
            self.classes = c['classes']
            self.filters = c['filters']
            return
        allc = list(self.cats)
        seen = set(x['type_id'] for x in allc)
        for cat in self.cats:
            tid = cat['type_id']
            html = self._get('/show/%s------.html' % tid)
            subs, fl = self._parse_meta(html, tid)
            if fl:
                self.filters[tid] = fl
            for s in subs:
                sid = s['type_id']
                if sid not in seen:
                    seen.add(sid)
                    allc.append(s)
                if sid not in self.filters:
                    sub = [f for f in fl if f['key'] != 'slot_0']
                    if sub:
                        self.filters[sid] = sub
        self.classes = allc
        if self.filters:
            self._cache_put('meta', {'classes': self.classes, 'filters': self.filters})

    def _api(self, tid='', page=1, limit=20):
        u = '/index.php/ajax/data?mid=1&page=%d&limit=%d' % (int(page), int(limit))
        if str(tid).isdigit():
            u += '&tid=' + str(tid)
        txt = self._get(u, self.host + '/', raw=True)
        if not txt:
            return [], 0
        m = re.search(r'<pre[^>]*>([\s\S]*?)</pre>', txt)
        if m:
            txt = m.group(1)
        try:
            j = json.loads(txt.strip())
        except Exception:
            return [], 0
        arr = []
        for it in (j.get('list') or []):
            link = str(it.get('detail_link') or '')
            vm = re.search(r'/detail/([A-Za-z0-9]+)\.html', link)
            if not vm:
                continue
            pic = str(it.get('vod_pic') or '')
            if pic and any(x in pic for x in _BAD_PIC):
                pic = ''
            o = {
                'vod_id': vm.group(1),
                'vod_name': str(it.get('vod_name') or ''),
                'vod_pic': self._pic_fix(pic),
                'vod_remarks': str(it.get('vod_remarks') or ''),
            }
            if CARD_ON:
                o['style'] = {'type': CARD_TYPE, 'ratio': CARD_RATIO}
                o['land'] = CARD_LAND
                o['ratio'] = CARD_RATIO
                o['type_name'] = str(it.get('vod_class') or '')
            arr.append(o)
        return arr, int(j.get('pagecount') or 0)

    def homeContent(self, filter=False):
        # ★必加①(方法级) 大图卡片四件套 + filters 下发
        self._load_meta()
        res = {'class': self.classes}
        items = self._parse_items(self._home_html())[:30]
        if not items:
            items, _ = self._api(page=1, limit=20)
        res['list'] = items
        if filter and self.filters:
            res['filters'] = self.filters
        return res

    def homeVideoContent(self):
        items = self._parse_items(self._home_html())[:20]
        if not items:
            items, _ = self._api(page=1, limit=20)
        return {'list': items}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        # ★必加②(方法级) 消费 extend 的 7 槽位 slug，与 page 合并成片庫 URL
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1
        if isinstance(extend, str):
            try:
                extend = json.loads(extend)
            except Exception:
                extend = {}
        extend = extend or {}
        slots = ['', '', '', '', '', '', '']
        for k in sorted(extend.keys()):
            v = extend.get(k)
            if not v or not isinstance(v, str):
                continue
            parts = v.split('-')
            if len(parts) != 7:
                continue
            for i in range(7):
                if parts[i] and i != 3:
                    slots[i] = parts[i]
        if not slots[0]:
            slots[0] = str(tid)
        if page > 1:
            slots[3] = str(page)
        url = '/show/' + '-'.join(slots) + '.html'
        html = self._get(url)
        items = self._parse_items(html)
        if not items:
            it2, pc2 = self._api(page=page, limit=20)
            if it2:
                return {'list': it2, 'page': page, 'pagecount': pc2 or page, 'limit': 20, 'total': (pc2 or page) * 20}
        pc = self._parse_pagecount(html, page, len(items))
        limit = len(items) if items else 20
        return {'list': items, 'page': page, 'pagecount': pc, 'limit': limit, 'total': pc * limit}

    def searchContent(self, key, quick=False, pg=None):
        # ★必加③(方法级) 关键词 quote() + /index.php/search 免挑戰分頁
        try:
            page = max(1, int(pg or 1))
        except Exception:
            page = 1
        kw = urllib.parse.quote(str(key or '').strip())
        if not kw:
            return {'list': []}
        if page <= 1:
            urls = ['/index.php/search.html?wd=%s' % kw, '/index.php/search/page/1/wd/%s.html' % kw]
        else:
            urls = ['/index.php/search/page/%d/wd/%s.html' % (page, kw)]
        items, html = [], ''
        for u in urls:
            html = self._get(u)
            items = self._parse_items(html)
            if items:
                break
        total = 0
        m = re.search(r"mac_total'\)\.html\('(\d+)'\)", html or '')
        if not m:
            m = re.search(r'找到<strong[^>]*>\s*(\d+)\s*<', html or '')
        if m:
            total = int(m.group(1))
        if total:
            pc = max(1, (total + 19) // 20)
        else:
            pc = page + 1 if items else page
        return {'list': items, 'page': page, 'pagecount': pc, 'limit': 20, 'total': total or len(items)}

    def detailContent(self, ids):
        # ★必检②(方法级) 7 線路逐塊解析 + 並發探活，死線排後保留
        res = {'list': []}
        if not ids:
            return res
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids).strip()
        vid = re.sub(r'^.*?/detail/', '', vid).replace('.html', '').split('$')[-1]
        if not vid:
            return res
        html = self._get('/detail/%s.html' % vid)
        if not html:
            return res
        vod = {'vod_id': vid, 'vod_name': '', 'vod_pic': '', 'vod_content': '',
               'vod_director': '', 'vod_actor': '', 'vod_remarks': '',
               'vod_play_from': '', 'vod_play_url': ''}
        m = re.search(r'<h1[^>]*>([\s\S]{0,80}?)</h1>', html, re.I)
        if m:
            vod['vod_name'] = self._clean(m.group(1))
        pic = ''
        pm = re.search(r'property="og:image"[^>]*content="([^"]+)"', html, re.I)
        if pm:
            pic = self._pic_fix(pm.group(1))
        if not pic or any(x in pic for x in _BAD_PIC):
            pic = ''
            for pm in re.finditer(r'(?:data-original|data-src|src)="([^"]+)"', html, re.I):
                u = pm.group(1)
                if u and not any(x in u for x in _BAD_PIC):
                    pic = self._fix(u)
                    break
        vod['vod_pic'] = pic
        dm = re.search(r'class="[^"]*module-info-introduction-content[^"]*"[^>]*>([\s\S]*?)</div>', html, re.I)
        if dm:
            vod['vod_content'] = self._clean(dm.group(1))
        for tag, field in [('導演', 'vod_director'), ('主演', 'vod_actor')]:
            mm = re.search(tag + r'[\s\S]{0,90}?class="[^"]*module-info-item-content[^"]*"[^>]*>([\s\S]*?)</div>', html, re.I)
            if mm:
                vod[field] = self._clean(mm.group(1)).replace(' / ', ',')
        nm = re.search(r'class="[^"]*module-item-note[^"]*"[^>]*>([\s\S]{0,40}?)<', html, re.I)
        if nm:
            vod['vod_remarks'] = self._clean(nm.group(1))
        tabs = re.findall(r'data-dropdown-value="([^"]+)"[\s\S]{0,200}?<span[^>]*>([\s\S]{0,30}?)</span>', html, re.I)
        names = [self._clean(b) or self._clean(a) for a, b in tabs]
        idxs = [m.start() for m in re.finditer(r'class="[^"]*module-play-list-content[^"]*"', html)]
        blocks = [html[idxs[i]:(idxs[i + 1] if i + 1 < len(idxs) else len(html))] for i in range(len(idxs))]
        play_from, play_url = [], []
        for i, block in enumerate(blocks):
            eps, seen = [], set()
            for href, name in re.findall(r'<a[^>]+href="([^"]*?/userpy/[^"]+?\.html)"[\s\S]{0,220}?<span[^>]*>([\s\S]{0,30}?)</span>', block, re.I):
                purl = self._fix(href)
                if purl in seen:
                    continue
                seen.add(purl)
                eps.append('%s$%s' % (self._clean(name) or ('第%d集' % (len(eps) + 1)), purl))
            if eps:
                play_from.append(names[i] if i < len(names) and names[i] else '線路%d' % (i + 1))
                play_url.append('#'.join(eps))
        if not play_url:
            eps, seen = [], set()
            for href in re.findall(r'href="([^"]*?/userpy/[^"]+?\.html)"', html, re.I):
                purl = self._fix(href)
                if purl in seen:
                    continue
                seen.add(purl)
                eps.append('第%d集$%s' % (len(eps) + 1, purl))
            if eps:
                play_from = ['默認']
                play_url = ['#'.join(eps)]
        if PROBE_ON and play_url:
            firsts = [u.split('#')[0].split('$')[-1] for u in play_url]
            meta = self._probe(firsts)
            if meta and len(meta) == len(play_url):
                live, dead = [], []
                for i, ki in enumerate(meta):
                    ok = ki[0] if len(ki) > 0 else 0
                    fm = ki[1] if len(ki) > 1 else ''
                    row = (fm or play_from[i], play_url[i])
                    (live if ok else dead).append(row)
                order = live + dead
                play_from = [x[0] for x in order]
                play_url = [x[1] for x in order]
        vod['vod_play_from'] = '$$$'.join(play_from)
        vod['vod_play_url'] = '$$$'.join(play_url)
        if not vod['vod_name']:
            vod['vod_name'] = vid
        res['list'].append(vod)
        return res

    def playerContent(self, flag, id, vipFlags=None):
        # ★必检③(方法级) 播放契約：只回 parse/url/header(dict)，禁 format/jx
        pid = str(id or '').strip()
        if not pid:
            return {'parse': 0, 'url': '', 'header': {'User-Agent': _UA}}
        full = self._fix(pid)
        if self._pl.get(full):
            return {'parse': 0, 'url': self._out(self._pl[full]), 'header': {'User-Agent': _UA, 'Referer': full}}
        if re.search(r'\.(m3u8|mp4|flv|m4a|mp3)(\?|$)', full, re.I):
            return {'parse': 0, 'url': self._out(full), 'header': {'User-Agent': _UA, 'Referer': self.host + '/'}}
        html = self._get(full, self.host + '/')
        purl = ''
        if html:
            m = re.search(r'var\s+player_aaaa\s*=\s*(\{[\s\S]*?\})\s*</script>', html, re.I)
            if not m:
                m = re.search(r'var\s+player_\w+\s*=\s*(\{[\s\S]*?\})\s*;', html, re.I)
            if m:
                try:
                    data = json.loads(m.group(1))
                    purl = urllib.parse.unquote(str(data.get('url') or ''))
                    if str(data.get('encrypt', '0')) == '2':
                        import base64
                        purl = base64.b64decode(purl).decode('utf-8', 'ignore')
                except Exception:
                    purl = ''
        if not purl:
            m2 = re.search(r'(https?://[^\s"\'\\]+?\.(?:m3u8|mp4)[^\s"\'\\]*)', html or '', re.I)
            purl = m2.group(1) if m2 else ''
        if not purl:
            return {'parse': 0, 'url': full, 'header': {'User-Agent': _UA, 'Referer': self.host + '/'}}
        self._ps = {'url': purl, 'ref': full}
        return {'parse': 0, 'url': self._out(purl), 'header': {'User-Agent': _UA, 'Referer': full}}

    def _out(self, u):
        # ★必检③(方法级) 播放输出三档：auto 先探直连（按域名缓存）/ True 强制代理 / False 强制直连
        u = str(u or '')
        if not u or u.startswith(LOCAL_PROXY):
            return u
        if PLAY_PROXY is False:
            return u
        if PLAY_PROXY is True:
            return self._px(u)
        return u if self._probe_direct(u) else self._px(u)

    def _raw(self, u, referer=None):
        # ★必检③(方法级) 二进制取流：gzip/deflate 解压，返回 (bytes, content-type)
        h = {'User-Agent': self.ua, 'Accept': '*/*', 'Accept-Encoding': 'gzip, deflate',
             'Referer': referer or (self.host + '/'), 'Origin': self.host}
        req = urllib.request.Request(u, headers=h)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with urllib.request.urlopen(req, timeout=self.timeout, context=ctx) as r:
            b = r.read()
            enc = (r.info().get('Content-Encoding') or '').lower()
            ct = r.info().get('Content-Type') or ''
            if enc == 'gzip':
                b = gzip.decompress(b)
            elif enc == 'deflate':
                try:
                    b = zlib.decompress(b, -zlib.MAX_WBITS)
                except Exception:
                    b = zlib.decompress(b)
            return b, ct

    def _px(self, u, kind='m3u8'):
        u = str(u or '')
        if not u or u.startswith(LOCAL_PROXY):
            return u
        return LOCAL_PROXY + urllib.parse.quote(u, safe='') + '&type=' + kind

    def _short(self, u, n=65536, t=4):
        h = {'User-Agent': self.ua, 'Accept': '*/*', 'Referer': self.host + '/'}
        req = urllib.request.Request(u, headers=h)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with urllib.request.urlopen(req, timeout=t, context=ctx) as r:
            return r.read(n).decode('utf-8', 'ignore')

    def _head_ok(self, u, t=4):
        h = {'User-Agent': self.ua, 'Accept': '*/*', 'Range': 'bytes=0-1023', 'Referer': self.host + '/'}
        req = urllib.request.Request(u, headers=h)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with urllib.request.urlopen(req, timeout=t, context=ctx) as r:
            return r.status < 400 and len(r.read(16)) > 0

    def _probe_direct(self, u):
        # ★必检③(方法级) 直连可行性探测：master→子清单→首分片，任一环节不通即判需代理（按域名缓存）
        if not u:
            return False
        try:
            host = urllib.parse.urlsplit(u).netloc
        except Exception:
            host = u[:30]
        if host in self._pxd:
            return self._pxd[host] == 1
        ok = False
        try:
            txt = self._short(u)
            if txt and '#EXTM3U' in txt:
                base = u
                if '#EXT-X-STREAM-INF' in txt:
                    sub = ''
                    for line in txt.splitlines():
                        s = line.strip()
                        if s and not s.startswith('#'):
                            sub = urllib.parse.urljoin(base, s)
                            break
                    txt = self._short(sub) if sub else ''
                    base = sub or base
                seg = ''
                for line in (txt or '').splitlines():
                    s = line.strip()
                    if s and not s.startswith('#'):
                        seg = urllib.parse.urljoin(base, s)
                        break
                if seg:
                    ok = self._head_ok(seg)
                else:
                    ok = ('#EXTM3U' in (txt or '')) and ('.mp4' in base or '.m3u8' in base)
            elif txt and ('.mp4' in u or '.flv' in u):
                ok = self._head_ok(u)
        except Exception:
            ok = False
        self._pxd[host] = 1 if ok else 0
        return ok

    def _rewrite_m3u8(self, txt, base):
        # ★必检③(方法级) m3u8 重写：分片/子清单/KEY-MAP 全部改走 localProxy
        out = []
        for line in txt.splitlines():
            s = line.strip()
            if not s:
                out.append(line)
                continue
            if s.startswith('#'):
                out.append(re.sub(r'URI="([^"]+)"', lambda m: 'URI="%s"' % self._px(urllib.parse.urljoin(base, m.group(1))), line))
                continue
            nu = urllib.parse.urljoin(base, s)
            out.append(self._px(nu))
        return '\n'.join(out) + '\n'

    def localProxy(self, params=None):
        # ★必检③(方法级) 本地代理：拆包 → 取流 → m3u8 分片重写，ts 原样回
        u, kind = '', ''
        try:
            if isinstance(params, dict):
                u = params.get('url') or params.get('u') or ''
                kind = str(params.get('type') or '')
            elif isinstance(params, (list, tuple)):
                u = params[0] if params else ''
            else:
                u = str(params or '')
        except Exception:
            u = ''
        u = str(u or '')
        if 'do=py&url=' in u:
            tail = u.split('do=py&url=', 1)[1]
            if '&type=' in tail:
                tail, k2 = tail.split('&type=', 1)
                kind = kind or k2
            u = tail
        if '%3A%2F%2F' in u.upper() or not u.startswith('http'):
            u = urllib.parse.unquote(u)
        if not u.startswith('http'):
            return [404, 'text/plain', b'no url']
        try:
            raw, ct = self._raw(u)
        except Exception:
            return [502, 'text/plain', b'upstream fail']
        if not raw:
            return [502, 'text/plain', b'upstream empty']
        if kind.lower() in ('m3u8', 'm3u') or raw[:16].lstrip().startswith(b'#EXTM3U'):
            try:
                body = self._rewrite_m3u8(raw.decode('utf-8', 'ignore'), u).encode('utf-8')
            except Exception:
                body = raw
            return [200, 'application/vnd.apple.mpegurl', body]
        return [200, ct or 'video/mp2t', raw]
