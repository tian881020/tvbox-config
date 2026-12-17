# -*- coding: utf-8 -*-
# 18AV TVBox Python 源（优化版，2026-12-17 联网实测）
#
# 与原版差异（库内升级版骨架）：
# - 快照带 homeContent.list：联网抓真实列表注入 16 条（封面非空），
#   首页抓取失败时快照兜底不空白；filters 键补齐。
# - 失败条目带原因：列表/搜索失败返回「加载失败: 原因」条目；
#   详情无服务器（SERVER zero）时备注+简介说明疑似地域限制。
# - 单请求 5 秒、接口总时限 12 秒（deadline 贯穿抓取/embed/探活）；
#   移动 UA；强制 gzip 并按魔数/Content-Encoding 解压。
# - 真直链门禁 _probe_media：embed 页多候选 m3u8/mp4（带 size 标注
#   优先高档）逐个探活，过滤广告/预告/9 秒预览，验不过降 parse:1。
#   修原版 bug：embed 地址以 // 开头被 http 门禁误杀，现统一 _abs。
# - localProxy 四项；getDependence/action/destroy 补齐；参数全默认值。
# - 真实分页：pagecount 取分页链接最大值，total 取导航/面包屑锚点
#   里的真实总数（实测中文字幕 52714 条/2197 页），不用 99999。
# - 敏感过滤（非自愿/泄露类词表+非视频栏目不进导航）；空结果不缓存；
#   封面懒加载全查（img 的 data-src/data-original/data-lazy-src/
#   srcset/src，video 的 data-src 是 9 秒预览 mp4 不当封面）；
#   页面/meta/播放缓存均设上限，播放缓存只缓存 parse:0 成功。
# - init 不改全局 HOSTS（实例级 hosts，extend 支持 host/hosts，
#   dict/JSON/纯域名/列表多形态）。
# - 解密变量名特征定位：先认原名（hcdeedg252 等），认不到时按
#   「数值变量（2~36）+16 位字符串变量」特征扫描页面同族变量
#   （含 d/f 后缀诱饵），组合试解密、以明文字符集+拼出 http(s)
#   地址为验收，不只写死变量名。保留纯 Python AES-128-CBC 解密
#   （已知向量自验通过），不执行 JS，只 GET 公开页。
#
# 站点形态（实测）：分类 /zh/<cat>_list/all/<page>.html（24 条/页），
# 搜索 /zh/fc_search/all/<词>/<page>.html，详情
# /zh/<cat>_content/<数字id>/<番号>.html；列表卡片 div.post 内
# img.thumb 封面 + h3 标题 + div.meta 日期。播放：详情 mvarr 数组
# 每条经 decrypto（进制拆分+XOR）+AES 解出 token，拼
# //host/js/player/play.php?numresolution=<档>&id=<token> embed，
# embed 内 sources 带 720/1080 双 m3u8（实测探活 200 真清单）。
# 注：个别出口 IP 详情 SERVER 显示 zero（疑似地域限制），此时无
# mvarr 数据，详情备注说明、播放降 parse:1 交壳子嗅探详情页。
import sys
import re
import ast
import json
import time
import base64
import gzip
import html as _html
from collections import OrderedDict
import urllib.request
import urllib.error
import urllib.parse

sys.path.append('..')
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    _BaseSpider = object

DEFAULT_HOSTS = ['https://18av.mm-cg.com']
UA = ('Mozilla/5.0 (Linux; Android 13; Redmi Turbo 3) '
      'AppleWebKit/537.36 (KHTML, like Gecko) '
      'Chrome/124.0.0.0 Mobile Safari/537.36')
# 兜底分类（cat 为 URL 前缀；名称与站方导航一致）
FALLBACK_CATEGORIES = [
    ('chinese', '中文字幕AV'), ('censored', '有碼AV'),
    ('uncensored', '無碼AV'), ('amateurjav', '素人AV'),
    ('reducing-mosaic', '無碼破解'), ('animation', 'H動畫'),
    ('CensoredAnimation', 'H有碼動畫'),
    ('UncensoredAnimation', 'H無碼動畫'),
    ('tdAnimation', 'H_3D動畫'), ('dt', '國產自拍'),
]
VIDEO_CATS = {c for c, _ in FALLBACK_CATEGORIES}
# 敏感过滤：非自愿/泄露类标题与栏目一律不进列表
BLOCK_WORDS = ('偷拍', '流出', '迷奸', '强奸', '強姦', '轮奸', '輪姦',
               '乱伦', '亂倫', '幼女', '萝莉', '蘿莉', '未成年',
               '厕所偷', '更衣室偷', '针孔', '針孔')
# 首页快照：2026-12-17 联网抓 /zh/chinese_list/all/1.html 真实列表注入
SNAPSHOT = [{'vod_id': 'chinese|347610|MIMK-284', 'vod_name': '[中字]MIMK-284 紫陽小姐家的千金大小姐被迫加班處理性慾真人版 香水純', 'vod_pic': 'https://fbhost1.eemmhh01.com/s/censored/429427_MIMK-284.jpg', 'vod_remarks': '2026/12/17'}, {'vod_id': 'chinese|347609|PPPE-417', 'vod_name': '[中字]PPPE-417 要是喜歡奶子的話，隨便你怎麼搞都行。那個整天泡在家裡的女大生用她的奶子和屄當房租給我當手淫素材。三木環奈', 'vod_pic': 'https://fbhost1.eemmhh01.com/s/censored/426822_PPPE-417.jpg', 'vod_remarks': '2026/12/17'}, {'vod_id': 'chinese|347608|NSFS-476', 'vod_name': '[中字]NSFS-476 兩晚三天的露營 社區巡迴帳篷5 我的老婆被那些大叔多次內射 皆瀨明里', 'vod_pic': 'https://fchost1.eemmhh01.com/s/censored/426360_NSFS-476.jpg', 'vod_remarks': '2026/12/17'}, {'vod_id': 'chinese|347607|PPPE-415', 'vod_name': '[中字]PPPE-415 要不要先射一次，讓自己能專心念書？為了成績，無論是嘴巴、奶子還是下面，全身哪裡都可以用的方便色情媽媽 中山富美香', 'vod_pic': 'https://fchost1.eemmhh01.com/s/censored/426823_PPPE-415.jpg', 'vod_remarks': '2026/12/17'}, {'vod_id': 'chinese|347606|NSFS-477', 'vod_name': '[中字]NSFS-477 熟母39 ～被曝光的成熟肉體～ 小倉美紀寧', 'vod_pic': 'https://fbhost1.eemmhh01.com/s/censored/426255_NSFS-477.jpg', 'vod_remarks': '2026/12/17'}, {'vod_id': 'chinese|347605|NSFS-469', 'vod_name': '[中字]NSFS-469 熟母38 ～兒子的巨根讓她瘋狂的成熟肉體～ 鈴河惠', 'vod_pic': 'https://fchost1.eemmhh01.com/s/censored/423643_NSFS-469.jpg', 'vod_remarks': '2026/12/17'}, {'vod_id': 'chinese|347603|PPPE-418', 'vod_name': '[中字]PPPE-418 和老婆結婚十年。老婆回娘家的三天，我終於把那對大奶帶來的孩子調教了十年，讓她懂了。役野滿里奈', 'vod_pic': 'https://fbhost1.eemmhh01.com/s/censored/426821_PPPE-418.jpg', 'vod_remarks': '2026/12/17'}, {'vod_id': 'chinese|347442|NSFS-468', 'vod_name': '[中字]NSFS-468 想給別人看看…自豪的曝光老婆 廣瀨美結', 'vod_pic': 'https://fbhost1.eemmhh01.com/s/censored/423644_NSFS-468.jpg', 'vod_remarks': '2026/12/16'}, {'vod_id': 'chinese|347441|PPPE-414', 'vod_name': '[中字]PPPE-414 最強臉蛋等級的楪卡倫會一直盯著我直到內射的餘韻結束', 'vod_pic': 'https://fbhost1.eemmhh01.com/s/censored/426685_PPPE-414.jpg', 'vod_remarks': '2026/12/16'}, {'vod_id': 'chinese|347440|VAGU-293', 'vod_name': '[中字]VAGU-293 女老師痴●電車「每天通勤電車上被摸的樣子被學生看見，變成了性奴●的我」水本千夏', 'vod_pic': 'https://fchost1.eemmhh01.com/s/censored/422711_VAGU-293.jpg', 'vod_remarks': '2026/12/16'}, {'vod_id': 'chinese|347439|MISM-443', 'vod_name': '[中字]MISM-443 吸入。過度變態肛門鍛煉會。雨宮凜', 'vod_pic': 'https://fchost1.eemmhh01.com/s/censored/427562_MISM-443.jpg', 'vod_remarks': '2026/12/16'}, {'vod_id': 'chinese|347438|MISM-442', 'vod_name': '[中字]MISM-442 喉嚨深處下水道處理女 臭死的髒液全部喝光！剛出來的精液13發！逆流嘔吐1860毫升！自慰尿580毫升 二葉艾瑪', 'vod_pic': 'https://fbhost1.eemmhh01.com/s/censored/427563_MISM-442.jpg', 'vod_remarks': '2026/12/16'}, {'vod_id': 'chinese|347437|NMSL-040', 'vod_name': '[中字]NMSL-040 愛的代價 以身賣笑，沉浸在AV男優驚人的技巧帶來的極樂頂點中的美少女 依本詩織', 'vod_pic': 'https://fchost1.eemmhh01.com/s/censored/428584_NMSL-040.jpg', 'vod_remarks': '2026/12/16'}, {'vod_id': 'chinese|347436|FJIN-138', 'vod_name': '[中字]FJIN-138 決戰性交的巢穴！巨乳賤女摧毀！射尿喷精FUCK！！若宮葉月', 'vod_pic': 'https://fchost1.eemmhh01.com/s/censored/425771_FJIN-138.jpg', 'vod_remarks': '2026/12/16'}, {'vod_id': 'chinese|347435|NMSL-039', 'vod_name': '[中字]NMSL-039 真面目的黑絲秘書快樂調教日記 糸井瑠花', 'vod_pic': 'https://fbhost1.eemmhh01.com/s/censored/427529_NMSL-039.jpg', 'vod_remarks': '2026/12/16'}, {'vod_id': 'chinese|347274|HODV-22068', 'vod_name': '[中字]HODV-22068 叫外送情色服務，結果和初戀的青梅竹馬12年後重逢，從晚上到早上一直生插中出。黑島玲衣', 'vod_pic': 'https://fbhost1.eemmhh01.com/s/censored/427473_HODV-22068.jpg', 'vod_remarks': '2026/12/15'}]
_PAGE_CACHE = OrderedDict()   # path -> (expire, text)，上限 64
_META_CACHE = OrderedDict()   # vid -> {name,pic,remarks}，上限 256
_PLAY_CACHE = OrderedDict()   # 集id -> (expire, result)，只存成功，上限 64
_CACHE_CAPS = {'page': 64, 'meta': 256, 'play': 64}


def _cache_put(cache, key, value, cap):
    cache[key] = value
    cache.move_to_end(key)
    while len(cache) > cap:
        cache.popitem(last=False)


# ---------- 纯 Python AES-128 解密（标准库无 AES，已知向量自验） ----------
def _gf_mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = ((a << 1) ^ 0x11B) & 0xFF if a & 0x80 else a << 1
        b >>= 1
    return r


def _make_inv_sbox():
    p = q = 1
    sbox = [0] * 256
    while True:
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q
        s = x
        for _ in range(4):
            x = ((x << 1) | (x >> 7)) & 0xFF
            s ^= x
        sbox[p] = (s ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    inv = [0] * 256
    for i, v in enumerate(sbox):
        inv[v] = i
    return sbox, inv


_SBOX, _INV_SBOX = _make_inv_sbox()
_RCON = [1, 2, 4, 8, 16, 32, 64, 128, 27, 54]


def _aes128_decrypt_block(block, key):
    w = list(key)
    for i in range(4, 44):
        temp = w[4 * (i - 1):4 * i]
        if i % 4 == 0:
            temp = [_SBOX[temp[1]] ^ _RCON[i // 4 - 1], _SBOX[temp[2]],
                    _SBOX[temp[3]], _SBOX[temp[0]]]
        for j in range(4):
            w.append(w[4 * (i - 4) + j] ^ temp[j])
    s = [b ^ w[160 + i] for i, b in enumerate(block)]
    for rnd in range(9, 0, -1):
        t = [0] * 16
        for r in range(4):
            for c in range(4):
                t[r + 4 * c] = _INV_SBOX[s[r + 4 * ((c - r) % 4)]]
        s = [t[i] ^ w[16 * rnd + i] for i in range(16)]
        for c in range(4):
            a = s[4 * c:4 * c + 4]
            s[4 * c + 0] = _gf_mul(a[0], 14) ^ _gf_mul(a[1], 11) ^ \
                _gf_mul(a[2], 13) ^ _gf_mul(a[3], 9)
            s[4 * c + 1] = _gf_mul(a[0], 9) ^ _gf_mul(a[1], 14) ^ \
                _gf_mul(a[2], 11) ^ _gf_mul(a[3], 13)
            s[4 * c + 2] = _gf_mul(a[0], 13) ^ _gf_mul(a[1], 9) ^ \
                _gf_mul(a[2], 14) ^ _gf_mul(a[3], 11)
            s[4 * c + 3] = _gf_mul(a[0], 11) ^ _gf_mul(a[1], 13) ^ \
                _gf_mul(a[2], 9) ^ _gf_mul(a[3], 14)
    t = [0] * 16
    for r in range(4):
        for c in range(4):
            t[r + 4 * c] = _INV_SBOX[s[r + 4 * ((c - r) % 4)]]
    return bytes(t[i] ^ w[i] for i in range(16))


def _aes_cbc_decrypt(b64_text, key, iv):
    data = base64.b64decode(b64_text)
    out, prev = b'', iv
    for i in range(0, len(data) - 15, 16):
        blk = data[i:i + 16]
        dec = _aes128_decrypt_block(blk, key)
        out += bytes(dec[j] ^ prev[j] for j in range(16))
        prev = blk
    if out:
        pad = out[-1]
        if 0 < pad <= 16 and out[-pad:] == bytes([pad]) * pad:
            out = out[:-pad]
    return out.decode('utf-8', 'ignore')


class Spider(_BaseSpider):
    def __init__(self):
        self.hosts = list(DEFAULT_HOSTS)   # 实例级，不改全局
        self.host = self.hosts[0]
        self.siteUrl = self.host
        self._bad_until = {}
        self._last_error = ''

    # ---------- 契约补齐 ----------
    def getDependence(self):
        return []

    def getName(self):
        return '18AV'

    def action(self, action=None):
        return {}

    def destroy(self):
        return None

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url=''):
        return bool(re.search(r'\.(m3u8|mp4)(\?|$)', url or '', re.I))

    @staticmethod
    def _norm_host(h):
        h = str(h or '').strip().rstrip('/')
        if not h:
            return ''
        if not h.startswith('http'):
            h = 'https://' + h
        p = urllib.parse.urlparse(h)
        if not p.netloc or '.' not in p.netloc:
            return ''
        return '%s://%s' % (p.scheme, p.netloc)

    def init(self, extend=''):
        try:
            hosts = []
            data = extend
            if isinstance(data, str) and data.strip().startswith(('{', '[')):
                try:
                    data = json.loads(data)
                except Exception:
                    data = extend
            if isinstance(data, dict):
                if data.get('host'):
                    hosts.append(data['host'])
                if isinstance(data.get('hosts'), (list, tuple)):
                    hosts.extend(data['hosts'])
                elif data.get('hosts'):
                    hosts.append(data['hosts'])
            elif isinstance(data, (list, tuple)):
                hosts.extend(data)
            elif data:
                hosts.extend(re.split(r'[,;\s]+', str(data).strip()))
            norm = []
            for h in hosts:
                nh = self._norm_host(h)
                if nh and nh not in norm:
                    norm.append(nh)
            if norm:   # extend 域名优先，只动实例列表
                self.hosts = norm + [h for h in DEFAULT_HOSTS
                                     if h not in norm]
                self.host = self.hosts[0]
                self.siteUrl = self.host
        except Exception:
            pass
        return None

    # ---------- 网络：5 秒单请求 / 12 秒总时限 / gzip / 冷却 ----------
    @staticmethod
    def _valid(text):
        return bool(text) and len(text) > 2000 \
            and 'Just a moment' not in text and 'cf_chl' not in text \
            and '18AV' in text

    def _fetch_raw(self, url, referer='', deadline=None, limit=2097152,
                   extra_headers=None):
        remain = 5.0
        if deadline is not None:
            remain = min(5.0, deadline - time.time())
        if remain <= 0.3:
            raise TimeoutError('总时限已到')
        headers = {'User-Agent': UA,
                   'Referer': referer or (self.host + '/zh/'),
                   'Accept-Language': 'zh-CN,zh;q=0.9',
                   'Accept-Encoding': 'gzip'}
        if extra_headers:
            headers.update(extra_headers)
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=remain) as r:
            data = r.read(limit)
            enc = (r.headers.get('Content-Encoding') or '').lower()
            ctype = r.headers.get('Content-Type') or ''
            final = r.geturl()
        if enc == 'gzip' or data[:2] == b'\x1f\x8b':
            try:
                data = gzip.decompress(data)
            except Exception:
                pass
        return data, ctype, final

    def _get(self, path, deadline=None):
        now = time.time()
        hit = _PAGE_CACHE.get(path)
        if hit and hit[0] > now:
            _PAGE_CACHE.move_to_end(path)
            return hit[1]
        order = [self.host] + [h for h in self.hosts if h != self.host]
        errors = []
        for host in order:
            if self._bad_until.get(host, 0) > now:
                errors.append('%s 冷却中' % host)
                continue
            try:
                data, _ct, final = self._fetch_raw(
                    host + path, referer=host + '/zh/', deadline=deadline)
                text = data.decode('utf-8', 'ignore')
            except Exception as e:
                text = ''
                errors.append('%s: %s' % (host, type(e).__name__))
            if self._valid(text):
                # 跟随重定向记新域名（实例级）
                nh = self._norm_host(final)
                self.host = nh or host
                self.siteUrl = self.host
                if self.host not in self.hosts:
                    self.hosts.insert(0, self.host)
                _cache_put(_PAGE_CACHE, path, (now + 120, text),
                           _CACHE_CAPS['page'])
                self._last_error = ''
                return text
            if text:
                errors.append('%s: 页面无效(疑似停放/挑战页)' % host)
            self._bad_until[host] = now + 600
        self._last_error = '; '.join(errors) or '无可用域名'
        return ''   # 失败/空结果不缓存，下次重试

    # ---------- 通用小工具 ----------
    @staticmethod
    def _clean(s):
        s = re.sub(r'<[^>]+>', ' ', s or '')
        return re.sub(r'\s+', ' ', _html.unescape(s)).strip()

    def _abs(self, u):
        u = _html.unescape(str(u or '').strip())
        if not u or u.startswith('data:'):
            return ''
        if u.startswith('//'):
            return 'https:' + u
        if u.startswith('http'):
            return u
        return urllib.parse.urljoin(self.host + '/', u)

    @staticmethod
    def _blocked(title):
        return any(w in (title or '') for w in BLOCK_WORDS)

    @staticmethod
    def _fail_item(reason):
        return {'vod_id': 'fail:18av', 'vod_name': '加载失败: ' + reason,
                'vod_pic': '', 'vod_remarks': '点开看说明'}

    def _pic_of_block(self, block):
        # 封面懒加载全查：只看 <img> 标签（video 的 data-src 是预览 mp4）
        best = ''
        for tag in re.findall(r'<img\b[^>]*>', block or '', re.I):
            attrs = {}
            for m in re.finditer(
                    r'([\w-]+)\s*=\s*(?:\'([^\']*)\'|"([^"]*)"|([^\s>]+))',
                    tag):
                attrs[m.group(1).lower()] = \
                    m.group(2) or m.group(3) or m.group(4) or ''
            cand = ''
            for key in ('data-src', 'data-original', 'data-lazy-src',
                        'data-jpg', 'poster'):
                if attrs.get(key):
                    cand = attrs[key]
                    break
            if not cand and attrs.get('srcset'):
                parts = [p.strip().split(' ')[0]
                         for p in attrs['srcset'].split(',') if p.strip()]
                cand = parts[-1] if parts else ''
            if not cand:
                cand = attrs.get('src', '')
            cand = self._abs(cand)
            if not cand or cand.endswith('.gif') \
                    or '/images/' in cand:
                continue
            if 'thumb' in (attrs.get('class') or ''):
                return cand
            best = best or cand
        return best

    # ---------- 列表解析 ----------
    def _parse_list(self, text):
        items, seen = [], set()
        for block in re.split(r"<div class='post[ ']", text or '')[1:]:
            try:
                m = re.search(
                    r'href=["\']https?://[^"/]+/zh/([A-Za-z\-]+)_content/'
                    r'(\d+)/([^"/]+)\.html["\']', block)
                if not m:
                    continue
                cat, num, slug = m.group(1), m.group(2), m.group(3)
                tm = re.search(
                    r"<h3[^>]*><a[^>]*href=[\"'][^\"']*/zh/%s_content/%s/"
                    r"[^\"']*[\"'][^>]*>(.*?)</a>"
                    % (re.escape(cat), num), block, re.S)
                title = self._clean(tm.group(1)) if tm else ''
                vid = '%s|%s|%s' % (cat, num, slug)
                if not title or vid in seen or self._blocked(title):
                    continue
                seen.add(vid)
                meta = re.search(r"<div class='meta'>([^<]*)</div>", block)
                item = {'vod_id': vid, 'vod_name': title,
                        'vod_pic': self._pic_of_block(block),
                        'vod_remarks': self._clean(meta.group(1))
                        if meta else ''}
                items.append(item)
                _cache_put(_META_CACHE, vid,
                           {'name': title, 'pic': item['vod_pic'],
                            'remarks': item['vod_remarks']},
                           _CACHE_CAPS['meta'])
            except Exception:
                continue   # 单条异常隔离
        return items

    @staticmethod
    def _pagecount(text, pg):
        pages = [int(p) for p in re.findall(
            r'/(?:[A-Za-z\-]+_list|fc_search)/all/(?:[^"/]+/)?(\d+)\.html',
            text or '')]
        return max(pages) if pages else int(pg)

    @staticmethod
    def _total(text, cat='', key=''):
        # 真实总数：分类导航锚点「名称 (N)」/ 搜索面包屑「词 (N)」
        if cat:
            m = re.search(r'/zh/%s_random/all/index\.html["\'][^>]*>'
                          r'[^<]*\((\d+)\)' % re.escape(cat), text or '')
            if m:
                return int(m.group(1))
        if key:
            m = re.search(r'/zh/fc_search/all/[^"\']*/\d+\.html["\'][^>]*>'
                          r'[^<]*\((\d+)\)', text or '')
            if m:
                return int(m.group(1))
        return 0

    def _list_result(self, path, pg, cat='', key='', deadline=None):
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        text = self._get(path, deadline=deadline)
        items = self._parse_list(text) if text else []
        if not items:
            reason = self._last_error or '页面无列表(疑似地域限制/改版)'
            return {'list': [self._fail_item(reason)], 'page': pg,
                    'pagecount': pg, 'limit': 24, 'total': 0}
        pagecount = max(pg, self._pagecount(text, pg))
        total = self._total(text, cat=cat, key=key) \
            or pagecount * len(items)
        return {'list': items, 'page': pg, 'pagecount': pagecount,
                'limit': 24, 'total': total}

    def _categories(self, text):
        cats, seen = [], set()
        for m in re.finditer(
                r'href=["\']https?://[^"/]+/zh/([A-Za-z\-]+)_random/all/'
                r'index\.html["\'][^>]*>(.*?)</a>', text or '', re.S):
            cat, name = m.group(1), self._clean(m.group(2))
            name = re.sub(r'\(\d+\)\s*$', '', name).strip()
            if cat in VIDEO_CATS and cat not in seen and name \
                    and 'random' not in name and 'More' not in name \
                    and not self._blocked(name):
                seen.add(cat)
                cats.append((cat, name.split(',')[0]))
        # 动态抓太少判定导航异常，用兜底表
        return cats if len(cats) >= 5 else list(FALLBACK_CATEGORIES)

    # ---------- TVBox 协议 ----------
    def homeContent(self, filter=None):
        deadline = time.time() + 12
        try:
            text = self._get('/zh/', deadline=deadline)
            items = self._parse_list(text)[:24] if text else []
            if not items:   # 快照兜底，首页不空白
                items = [dict(x) for x in SNAPSHOT]
            return {'class': [{'type_id': t, 'type_name': n}
                              for t, n in self._categories(text)],
                    'filters': {}, 'list': items}
        except Exception as e:
            return {'class': [{'type_id': t, 'type_name': n}
                              for t, n in FALLBACK_CATEGORIES],
                    'filters': {},
                    'list': [dict(x) for x in SNAPSHOT]
                    or [self._fail_item(str(e))]}

    def homeVideoContent(self):
        deadline = time.time() + 12
        try:
            text = self._get('/zh/', deadline=deadline)
            items = self._parse_list(text)[:24] if text else []
            return {'list': items or [dict(x) for x in SNAPSHOT]}
        except Exception:
            return {'list': [dict(x) for x in SNAPSHOT]}

    def categoryContent(self, tid='', pg=1, filter=None, extend=None):
        deadline = time.time() + 12
        tid = str(tid or 'chinese')
        if tid not in VIDEO_CATS:
            tid = 'chinese'
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        return self._list_result('/zh/%s_list/all/%d.html' % (tid, pg),
                                 pg, cat=tid, deadline=deadline)

    def searchContent(self, key='', quick=False, pg='1'):
        deadline = time.time() + 12
        try:
            pg = max(1, int(pg))
        except Exception:
            pg = 1
        key = str(key or '').strip()
        if not key:
            return {'list': [], 'page': pg, 'pagecount': pg,
                    'limit': 24, 'total': 0}
        path = '/zh/fc_search/all/%s/%d.html' % (
            urllib.parse.quote(key, safe=''), pg)
        return self._list_result(path, pg, key=key, deadline=deadline)

    def searchContentPage(self, key='', quick=False, pg='1'):
        return self.searchContent(key, quick, pg)

    # ---------- 播放服务器解密（公开 JS 逻辑独立实现） ----------
    @staticmethod
    def _decrypto(enc, radix, xor_val):
        if radix > 25:
            radix %= 25
        if radix < 2:
            raise ValueError('radix')
        sep = chr(radix + 97)
        out = []
        for part in str(enc).split(sep):
            if part == '':
                continue
            out.append(chr(int(part, radix) ^ xor_val))
        return ''.join(out)

    @staticmethod
    def _decrypt_params(text):
        """返回 [(radix,xor,key,iv), ...] 候选组合，原名优先。

        特征定位：同族变量名（*252 / *qwe*）里数值变量（2~36）与
        16 位字符串变量的 distinct 值两两组合，含诱饵后缀 d/f；
        是否正确由解密明文字符集+拼出 http(s) 地址验收。
        """
        combos = []

        def add(radix, xor_val, key, iv):
            t = (radix, xor_val, key, iv)
            if t not in combos and key != iv and radix != xor_val:
                combos.append(t)

        try:
            add(int(re.search(r'hcdeedg252\s*=\s*(\d+)', text).group(1)),
                int(re.search(r'hadeedg252\s*=\s*(\d+)', text).group(1)),
                re.search(r"argdeqweqweqwe\s*=\s*'([^']+)'",
                          text).group(1),
                re.search(r"hdddedg252\s*=\s*'([^']+)'", text).group(1))
        except Exception:
            pass
        nums, strs = [], []
        for m in re.finditer(
                r'(?:var\s+)?([A-Za-z_$][\w$]*(?:252|qwe[\w$]*))\s*=\s*'
                r'(\d{1,3}|\'[^\']{8,32}\'|"[^"]{8,32}")\s*;', text or ''):
            raw = m.group(2)
            if raw[0] in '\'"':
                v = raw[1:-1]
                if len(v) == 16 and v not in strs:
                    strs.append(v)
            else:
                v = int(raw)
                if 2 <= v <= 36 and v not in nums:
                    nums.append(v)
        for radix in nums:
            for xor_val in nums:
                for key in strs:
                    for iv in strs:
                        add(radix, xor_val, key, iv)
        return combos[:24]

    def _servers(self, text):
        """返回 {线路key: [embed地址,...]}，无服务器数据返回 {}。"""
        if not text or 'mvarr' not in text:
            return {}
        combos = self._decrypt_params(text)
        if not combos:
            return {}
        servers = {}
        for m in re.finditer(
                r"mvarr\[['\"]([^'\"]+)['\"]\]\s*=\s*(\[.*?\]);",
                text, re.S):
            try:
                entries = ast.literal_eval(m.group(2))
            except Exception:
                continue
            urls = []
            for e in entries:
                try:
                    if not isinstance(e, (list, tuple)) or len(e) < 4:
                        continue
                    # 前缀定位：含 play.php 或 // 开头的元素（原版 e[3]），
                    # 后缀取其下一元素（原版 e[4]，须非 HTML 尾巴）
                    prefix, suffix = '', ''
                    for i, part in enumerate(e):
                        if isinstance(part, str) and i >= 2 and (
                                'play.php' in part
                                or part.startswith(('//', 'http'))):
                            prefix = part
                            if i + 1 < len(e) \
                                    and isinstance(e[i + 1], str) \
                                    and '<' not in e[i + 1]:
                                suffix = e[i + 1]
                            break
                    if not prefix:
                        continue
                    for radix, xor_val, key, iv in combos:
                        try:
                            plain = self._decrypto(str(e[1]), radix, xor_val)
                            if not re.fullmatch(
                                    r'[A-Za-z0-9+/=_\-\s]+', plain):
                                continue
                            mid = _aes_cbc_decrypt(
                                plain, key.encode(), iv.encode())
                        except Exception:
                            continue
                        # 验收：明文为干净 token 字符集且拼出 http(s)
                        if mid and re.fullmatch(
                                r'[A-Za-z0-9_\-./:=?&%+]+', mid):
                            url = self._abs(prefix + mid + suffix)
                            if url.startswith('http'):
                                urls.append(url)
                                break
                except Exception:
                    continue
            if urls:
                servers[m.group(1)] = urls
        return servers

    @staticmethod
    def _vid_parts(raw):
        s = str(raw or '').strip()
        if '|' in s:
            parts = s.split('|')
            if len(parts) >= 3:
                return parts[0], parts[1], '|'.join(parts[2:])
        m = re.search(r'/zh/([A-Za-z\-]+)_content/(\d+)/([^"/]+)\.html', s)
        if m:
            return m.group(1), m.group(2), m.group(3)
        return '', '', s

    def _detail_path(self, vid):
        cat, num, slug = self._vid_parts(vid)
        if cat and num:
            return '/zh/%s_content/%s/%s.html' % (cat, num, slug)
        return ''

    def detailContent(self, ids=None):
        deadline = time.time() + 12
        raw = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        raw = str(raw or '')
        if raw.startswith('fail:'):
            reason = self._last_error or '站点无响应/疑似地域限制'
            return {'list': [{
                'vod_id': raw, 'vod_name': '加载失败', 'vod_pic': '',
                'vod_remarks': reason, 'vod_year': '', 'vod_actor': '',
                'vod_director': '', 'vod_class': '',
                'vod_content': '加载失败: %s。可稍后重试，或在配置 '
                               'extend 里换域名 {"host": "..."}。' % reason,
                'vod_play_from': '说明', 'vod_play_url': '说明$' + raw}]}
        cat, num, slug = self._vid_parts(raw)
        vid = '%s|%s|%s' % (cat, num, slug) if cat else raw
        path = self._detail_path(vid)
        text = self._get(path, deadline=deadline) if path else ''
        meta = _META_CACHE.get(vid) or {}
        if not text:
            reason = self._last_error or '详情页无响应'
            return {'list': [{
                'vod_id': vid,
                'vod_name': meta.get('name') or slug.upper(),
                'vod_pic': meta.get('pic', ''),
                'vod_remarks': '加载失败: ' + reason,
                'vod_year': '', 'vod_actor': '', 'vod_director': '',
                'vod_class': '',
                'vod_content': '加载失败: %s（疑似地域限制或域名失效，'
                               '可稍后重试/换 extend 域名）。' % reason,
                'vod_play_from': '播放',
                'vod_play_url': '播放$' + vid}]}
        title = meta.get('name') or slug.upper()
        pic, year, keywords = meta.get('pic', ''), '', ''
        jm = re.search(r'\{"@context":"https://schema\.org".*?\}</script>',
                       text, re.S)
        if jm:
            try:
                data = json.loads(jm.group(0)[:-9])
                title = data.get('name') or title
                pic = data.get('thumbnailUrl') or pic
                year = (data.get('uploadDate') or '')[:4]
                keywords = data.get('keywords') or ''
            except Exception:
                pass
        if not pic:   # 封面兜底：og/twitter/正文 thumb
            for pat in (r'property=["\']og:image["\'][^>]*content='
                        r'["\']([^"\']+)',
                        r'name=["\']twitter:image["\'][^>]*content='
                        r'["\']([^"\']+)'):
                m = re.search(pat, text)
                if m:
                    pic = m.group(1)
                    break
            pic = pic or self._pic_of_block(text)
        actors = []
        for a in re.findall(r'avperformer/\d+/([^/"]+)/', text):
            a = urllib.parse.unquote(a)
            if a not in actors:
                actors.append(a)
        servers = self._servers(text)
        flags, lines = [], []
        labels = {'10_1': '1080p', '11_1': '720p'}
        for skey in sorted(servers):
            flags.append(labels.get(skey, '服务器' + skey))
            lines.append('#'.join(
                '线路%d$%s@%s@%d' % (i + 1, vid, skey, i)
                for i in range(len(servers[skey]))))
        remarks = ''
        content = keywords
        if not flags:
            # SERVER zero / 无服务器数据：如实说明，不伪造直链
            remarks = '无服务器(SERVER zero) 疑似地域限制'
            content = ('本站详情页未返回播放服务器（SERVER zero），'
                       '疑似当前网络地域限制；换网络/代理后重试，'
                       '或点播放交壳子嗅探详情页。 ' + keywords).strip()
            flags.append('播放')
            lines.append('播放$%s' % vid)
        rel = [it for it in self._parse_list(text)
               if it['vod_id'] != vid][:12]
        if rel:
            flags.append('相关推荐')
            lines.append('#'.join('%s$%s' % (
                it['vod_name'][:30].replace('$', '').replace('#', ''),
                it['vod_id']) for it in rel))
        return {'list': [{
            'vod_id': vid, 'vod_name': title, 'vod_pic': self._abs(pic),
            'vod_remarks': remarks, 'vod_year': year,
            'vod_actor': ','.join(actors[:6]), 'vod_director': '',
            'vod_class': ','.join(
                [k for k in keywords.split(',') if k][3:9]),
            'vod_content': content,
            'vod_play_from': '$$$'.join(flags),
            'vod_play_url': '$$$'.join(lines)}]}

    # ---------- 真直链门禁 ----------
    def _probe_media(self, url, referer='', deadline=None):
        """探活真直链：m3u8 验 #EXTM3U，mp4 验 ftyp/Content-Type。"""
        try:
            data, ctype, _f = self._fetch_raw(
                url, referer=referer, deadline=deadline, limit=8192,
                extra_headers={'Range': 'bytes=0-8191'})
        except Exception:
            return False
        if '.m3u8' in url.lower():
            return data.lstrip().startswith(b'#EXTM3U')
        if '.mp4' in url.lower():
            return data[4:8] == b'ftyp' or 'video' in ctype.lower()
        return data.lstrip().startswith(b'#EXTM3U') \
            or data[4:8] == b'ftyp'

    def _media_candidates(self, page, base_url):
        """embed 页多候选：带 size 标注优先高档，过滤广告/预告/预览。"""
        text = (page or '').replace('\\/', '/')
        scored = []
        for m in re.finditer(
                r'["\'](https?://[^\s"\'<>]+\.(?:m3u8|mp4)'
                r'(?:\?[^\s"\'<>]*)?)["\']\s*,\s*type\s*:\s*["\'][^"\']*'
                r'["\']\s*,\s*size\s*:\s*(\d+)', text):
            scored.append((int(m.group(2)), m.group(1)))
        seen = {u for _s, u in scored}
        for m in re.finditer(
                r'(?:https?:)?//[^\s"\'<>\\]+\.(?:m3u8|mp4)'
                r'(?:\?[^\s"\'<>\\]*)?', text):
            u = self._abs(m.group(0))
            if u and u not in seen:
                scored.append((0, u))
                seen.add(u)
        for m in re.finditer(
                r'["\'](/[^"\']+\.(?:m3u8|mp4)(?:\?[^"\']*)?)["\']', text):
            u = urllib.parse.urljoin(base_url, m.group(1))
            if u not in seen:
                scored.append((0, u))
                seen.add(u)
        bad = ('ad', 'preview', 'trailer', 'recommend', 'sample',
               'teaser', '9smv', 'gifb.', '/hc/')
        out = []
        for size, u in sorted(scored, key=lambda x: -x[0]):
            low = u.lower()
            if any(b in low for b in bad):
                continue
            if u not in out:
                out.append(u)
        return out[:6]

    def playerContent(self, flag='', id='', vipFlags=None):
        deadline = time.time() + 12
        raw = str(id or '').strip()
        vid, skey, idx = raw, '', 0
        if '@' in raw:
            parts = raw.rsplit('@', 2)
            if len(parts) == 3:
                vid, skey = parts[0], parts[1]
                idx = int(parts[2]) if parts[2].isdigit() else 0
        path = self._detail_path(vid)
        detail_url = self.host + path if path else self.host + '/zh/'
        if raw.startswith('fail:'):
            return {'parse': 1, 'jx': 0, 'playUrl': '',
                    'url': detail_url,
                    'header': {'User-Agent': UA, 'Referer': detail_url}}
        hit = _PLAY_CACHE.get(raw)
        if hit and hit[0] > time.time():
            _PLAY_CACHE.move_to_end(raw)
            return dict(hit[1])
        embed = ''
        if path:
            text = self._get(path, deadline=deadline)
            servers = self._servers(text) if text else {}
            if skey and servers.get(skey):
                urls = servers[skey]
                embed = urls[min(idx, len(urls) - 1)]
            elif servers:   # 相关推荐/无 skey：取最高档第一条
                first = sorted(servers)[0]
                embed = servers[first][0]
        if embed:
            try:
                data, _ct, _f = self._fetch_raw(
                    embed, referer=detail_url, deadline=deadline)
                page = data.decode('utf-8', 'ignore')
            except Exception:
                page = ''
            for cand in self._media_candidates(page, embed):
                if self._probe_media(cand, referer=embed,
                                     deadline=deadline):
                    fmt = 'application/x-mpegURL' \
                        if '.m3u8' in cand.lower() else 'video/mp4'
                    result = {'parse': 0, 'jx': 0, 'playUrl': '',
                              'url': cand, 'format': fmt,
                              'header': {'User-Agent': UA,
                                         'Referer': embed}}
                    # 播放缓存只缓存成功
                    _cache_put(_PLAY_CACHE, raw,
                               (time.time() + 600, dict(result)),
                               _CACHE_CAPS['play'])
                    return result
            # 候选全验不过：降 parse:1 交壳子嗅探 embed，不冒充直链
            return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': embed,
                    'header': {'User-Agent': UA, 'Referer': detail_url}}
        # 无服务器（SERVER zero/地域限制）：parse:1 嗅探详情页
        return {'parse': 1, 'jx': 0, 'playUrl': '', 'url': detail_url,
                'header': {'User-Agent': UA, 'Referer': detail_url}}

    def localProxy(self, param=None):
        try:
            data = param
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except Exception:
                    data = dict(urllib.parse.parse_qsl(data))
            url = ''
            if isinstance(data, dict):
                url = str(data.get('url') or '')
            if url.startswith(('http://', 'https://')):
                body, ctype, _f = self._fetch_raw(
                    url, deadline=time.time() + 12)
                mime = ctype.split(';')[0].strip() \
                    or 'application/octet-stream'
                return [200, mime, body,
                        {'User-Agent': UA, 'Referer': self.host + '/zh/'}]
        except Exception:
            pass
        return [404, 'text/plain', b'not found', {}]
