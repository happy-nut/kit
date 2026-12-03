#!/usr/bin/env python3
"""개념 설명 영상 대본(JSON)을 검사하고 Remotion 으로 mp4 를 렌더한다.

사용:
  motion.py check <대본.json> <대조표.json>
  motion.py render <대본.json> <대조표.json> <영상.mp4>
  motion.py --self-test
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, '..', 'assets', 'remotion')
SAMPLE = os.path.join(HERE, '..', 'assets', 'sample.json')
SAMPLE_CHECKLIST = os.path.join(HERE, '..', 'assets', 'sample.checklist.json')
sys.path.insert(0, os.path.join(HERE, '..', '..', 'book', 'scripts'))
import book  # noqa: E402  말투 금지어와 어미 규칙을 /dev:book 과 함께 쓴다

FPS = 30

# 장면의 자리와 순서는 고정이다. (자리, 쓰는 사람이 넣을 것, 쓸 수 있는 그림)
SLOTS = [
    ('intro', '개념 이름과 한 문장 정의', {'title'}),
    ('why', '이것이 없을 때 누가 어떤 비용을 치렀는지', {'flow', 'split', 'bars', 'steps'}),
    ('example', '가장 단순한 사례 하나를 실제 숫자로', {'steps', 'split', 'flow', 'bars'}),
    ('structure', '구성 요소와 그 사이에 오가는 것', {'flow'}),
    ('cause', '조건 하나를 빼면 결과가 어떻게 바뀌는지', {'remove'}),
    ('compare', '자주 헷갈리는 것과 같은 기준으로 견주기', {'compare'}),
    ('principle', '세부를 걷어도 남는 원리', {'points'}),
    ('unknown', '아직 확인하지 못한 것과 확인할 방법', {'points'}),
    ('sources', '출처', {'sources'}),
]
SLOT_NAMES = ['생겨난 이유', '가장 작은 사례', '사례', '구성 요소', '관계', '원인과 결과', '비슷한 것', '차이',
              '원리', '아직 모르는 것', '모르는 것', '출처']

# 그림마다 자막 한 줄이 그림 한 걸음을 드러낸다. 걸음 수를 세는 법.
BEATS = {
    'flow': lambda v: len(v['edges']),
    'split': lambda v: len(v['parts']),
    'bars': lambda v: len(v['items']),
    'steps': lambda v: len(v['items']),
    'compare': lambda v: len(v['rows']),
    'points': lambda v: len(v['items']),
    'remove': lambda v: 3,
}
LIMITS = {'nodes': 5, 'steps': 4, 'bars': 5, 'parts': 5, 'columns': 3, 'rows': 4, 'points': 3}

MAX_CAPTION = 42      # 공백과 출처 번호를 뺀 글자 수. 48px 두 줄 안에 든다
MAX_HEADING = 24
MIN_CHECKLIST = 8
WORDS_PER_SEC = 3     # 세 어절마다 1초
MIN_CAPTION_SEC = 2.5
ENTER_SEC = 0.6
SOURCE = re.compile(r'\[(\d+)\]')


def em(s):
    """글자 폭을 em 단위로 어림한다. 한글과 넓은 글자는 1, 나머지는 0.6."""
    return sum(1.0 if ord(ch) > 0x2E7F else 0.6 for ch in s)


def label_errors(where, s, max_em):
    if em(s) > max_em:
        return [f'{where}: 「{s}」 가 너무 길다 ({em(s):.1f}em, {max_em}em 까지). 더 짧은 낱말로 쓴다']
    return []


def caption_errors(where, text):
    errors = []
    if book.size(text) > MAX_CAPTION:
        errors.append(f'{where}: 자막이 {book.size(text)}자다. {MAX_CAPTION}자 안으로 줄이거나 두 자막으로 나눈다')
    if not re.search(r'니다\.?(\s*(\[\d+\]|\(가정\))+)?\.?$', text.strip()):
        errors.append(f'{where}: 자막은 「~습니다/~입니다」로 끝낸다: 「{text}」')
    if '?' in text:
        errors.append(f'{where}: 자막에 질문을 쓰지 않는다')
    for w in book.BANNED + book.METAPHORS + book.VAGUE:
        if w in text:
            errors.append(f'{where}: 「{w.strip()}」 를 쓰지 않는다')
    return errors


def visual_errors(where, v):
    k = v.get('kind')
    e = []
    if k in ('flow', 'remove'):
        nodes, edges = v.get('nodes', []), v.get('edges', [])
        if not 2 <= len(nodes) <= LIMITS['nodes']:
            e.append(f'{where}: 노드는 2~{LIMITS["nodes"]}개다')
        for n in nodes:
            e += label_errors(where, n, 6)
        for ed in edges:
            if ed.get('from') not in nodes or ed.get('to') not in nodes:
                e.append(f'{where}: 선 {ed} 의 끝이 nodes 에 없다')
            if ed.get('label'):
                # 라벨은 상자 위에 놓여 이웃 노드 사이 간격(1340px / (n-1))까지 쓴다. 글자는 34px
                e += label_errors(where, ed['label'], round(1340 / max(1, len(nodes) - 1) / 34 - 0.5, 1))
        if k == 'remove':
            if v.get('remove') not in nodes:
                e.append(f'{where}: remove 는 nodes 가운데 하나다')
            for key in ('before', 'after'):
                if not v.get(key):
                    e.append(f'{where}: remove 에는 {key} 결과 문장이 있어야 한다')
                else:
                    e += label_errors(where, v[key], 26)
    if k in ('split', 'bars') and v.get('digits') not in (None, 0, 1, 2, 3):
        e.append(f'{where}: digits 는 0~3 이다')
    if k == 'split':
        if not 2 <= len(v.get('parts', [])) <= LIMITS['parts']:
            e.append(f'{where}: parts 는 2~{LIMITS["parts"]}개다')
        for p in v.get('parts', []):
            e += label_errors(where, p['label'], 8)
    elif k == 'bars':
        if not 2 <= len(v.get('items', [])) <= LIMITS['bars']:
            e.append(f'{where}: items 는 2~{LIMITS["bars"]}개다')
        for p in v.get('items', []):
            e += label_errors(where, p['label'], 8)
    elif k == 'steps':
        items = v.get('items', [])
        if not 2 <= len(items) <= LIMITS['steps']:
            e.append(f'{where}: items 는 2~{LIMITS["steps"]}개다')
        per_line = {2: 19, 3: 12, 4: 8.5}.get(len(items), 8.5)
        for it in items:
            e += label_errors(where, it['label'], per_line * 3)
            if it.get('value'):
                e += label_errors(where, it['value'], per_line * 1.2)
    elif k == 'compare':
        cols, rows = v.get('columns', []), v.get('rows', [])
        if not 2 <= len(cols) <= LIMITS['columns']:
            e.append(f'{where}: columns 는 2~{LIMITS["columns"]}개다')
        if not 2 <= len(rows) <= LIMITS['rows']:
            e.append(f'{where}: rows 는 2~{LIMITS["rows"]}개다')
        for c in cols:
            e += label_errors(where, c, 12)
        for r in rows:
            e += label_errors(where, r['criterion'], 8)
            if len(r.get('cells', [])) != len(cols):
                e.append(f'{where}: 「{r["criterion"]}」 의 칸 수가 columns 와 다르다')
            for c in r.get('cells', []):
                e += label_errors(where, c, {2: 24, 3: 16}.get(len(cols), 16))
    elif k == 'points':
        items = v.get('items', [])
        if not 1 <= len(items) <= LIMITS['points']:
            e.append(f'{where}: items 는 1~{LIMITS["points"]}개다')
        per_line = {1: 44, 2: 21, 3: 13}.get(len(items), 13)
        for it in items:
            e += label_errors(where, it['title'], per_line * 1.4 * 34 / 44)
            e += label_errors(where, it['detail'], per_line * 4)
    return e


def visual_text(v):
    out = []
    for key in ('nodes', 'columns'):
        out += v.get(key, [])
    for ed in v.get('edges', []):
        out.append(ed.get('label', ''))
    for key in ('before', 'after', 'total', 'text'):
        out.append(v.get(key, ''))
    for it in v.get('items', []) + v.get('parts', []):
        out += [str(x) for x in it.values()]
    for r in v.get('rows', []):
        out += [r['criterion']] + r['cells']
    return ' '.join(out)


def has_number(v):
    if v.get('kind') in ('split', 'bars'):
        return True
    return any(re.search(r'\d', str(it.get('value', ''))) for it in v.get('items', []))


def check(script, checklist):
    errors = []
    scenes = script.get('scenes', [])
    for key in ('title', 'definition', 'reader'):
        if not script.get(key):
            errors.append(f'대본: {key} 가 있어야 한다')
    slots = [s.get('slot') for s in scenes]
    if slots != [s for s, _, _ in SLOTS]:
        errors.append(f'장면 순서는 {[s for s, _, _ in SLOTS]} 로 고정이다. 지금: {slots}')
        return errors
    ids = {s['id'] for s in script.get('sources', [])}
    if not ids:
        errors.append('출처: 확인한 바깥 자료가 하나 이상 있어야 한다')
    for s in script.get('sources', []):
        if not re.match(r'https?://', s.get('url', '')):
            errors.append(f'출처 [{s.get("id")}]: 확인한 URL 이 있어야 한다')
    for i, (scene, (slot, _, kinds)) in enumerate(zip(scenes, SLOTS), 1):
        where = f'{i:02d} {slot}'
        v = scene.get('visual') or {'kind': {'sources': 'sources', 'intro': 'title'}.get(slot)}
        kind = v.get('kind')
        caps = scene.get('captions', [])
        if kind not in kinds:
            errors.append(f'{where}: 그림은 {sorted(kinds)} 가운데 하나다. 지금: {kind}')
            continue
        if slot not in ('intro', 'sources'):
            h = scene.get('heading', '')
            if not h:
                errors.append(f'{where}: heading 이 있어야 한다')
            if len(h) > MAX_HEADING:
                errors.append(f'{where}: 제목이 {len(h)}자다. {MAX_HEADING}자 안')
            for w in SLOT_NAMES + book.TITLE_WORDS:
                if w in h:
                    errors.append(f'{where}: 제목에 자리 이름이나 비유 「{w}」 를 쓰지 않는다. 그 개념의 낱말로 쓴다')
        if not caps:
            errors.append(f'{where}: 자막이 하나 이상 있어야 한다')
        if kind in BEATS and len(caps) != BEATS[kind](v):
            errors.append(f'{where}: 자막 {len(caps)}줄, 그림 걸음 {BEATS[kind](v)}개. 자막 한 줄이 그림 한 걸음을 드러내도록 수를 맞춘다')
        for j, c in enumerate(caps, 1):
            errors += caption_errors(f'{where} 자막 {j}', c)
            for n in SOURCE.findall(c):
                if int(n) not in ids:
                    errors.append(f'{where} 자막 {j}: 출처 [{n}] 이 sources 에 없다')
        errors += visual_errors(where, v)
        cited = any(SOURCE.search(c) or '(가정)' in c for c in caps)
        if has_number(v) and not cited:
            errors.append(f'{where}: 그림에 숫자가 있다. 그 숫자의 출처 번호나 「(가정)」 을 자막에 단다')
    text = ' '.join([script.get('title', ''), script.get('definition', '')] +
                    [c for s in scenes for c in s.get('captions', [])] +
                    [visual_text(s.get('visual', {})) for s in scenes]).lower()
    items = checklist.get('items', [])
    if len(items) < MIN_CHECKLIST:
        errors.append(f'대조표: 항목이 {len(items)}개다. {MIN_CHECKLIST}개 이상')
    for item in items:
        names = [item.get('term', '')] + item.get('aliases', [])
        if not any(book.mentions(text, n) for n in names if n.strip()):
            errors.append(f'빠진 실무 핵심: 「{item.get("term")}」 ({item.get("why", "")}). 자막이나 그림에 넣거나, 범위 밖이면 unknown 장면에서 그 이유를 쓴다')
    return errors


def caption_seconds(text):
    words = len(SOURCE.sub('', text).split())
    return max(MIN_CAPTION_SEC, words / WORDS_PER_SEC + 1.0)


def timeline(script):
    """자막마다 머물 시간을 정하고 Remotion 에 넘길 props 를 만든다."""
    scenes, t = [], 0
    sources = script['sources']
    for i, s in enumerate(script['scenes'], 1):
        v = dict(s.get('visual') or {})
        if s['slot'] == 'sources':
            v = {'kind': 'sources', 'items': sources}
        if s['slot'] == 'intro':
            v = {'kind': 'title', 'text': script['definition']}
        caps, local = [], round(ENTER_SEC * FPS)
        for j, c in enumerate(s['captions']):
            sec = caption_seconds(c)
            if s['slot'] == 'intro' and j == 0:
                sec = max(sec, (20 + len(script['definition']) * 1.6) / FPS + 1.5)
            if s['slot'] == 'sources':
                sec = max(sec, 1.5 + len(sources) * 0.4)
            dur = round(sec * FPS)
            caps.append({'text': c, 'from': local if j else 0, 'dur': dur + (local if not j else 0)})
            local += dur
        dur = local + round(0.5 * FPS)
        heading = script['title'] if s['slot'] in ('intro', 'sources') else s['heading']
        if s['slot'] == 'sources':
            heading = '출처'
        scenes.append({'index': i, 'heading': heading, 'from': t, 'dur': dur, 'captions': caps, 'visual': v})
        t += dur
    return {'title': script['title'], 'definition': script['definition'], 'fps': FPS, 'total': t, 'scenes': scenes}


def workspace():
    """템플릿을 캐시 폴더에 복사하고 node_modules 를 한 번만 설치한다."""
    h = hashlib.sha256()
    for root, _, files in sorted(os.walk(TEMPLATE)):
        if 'node_modules' in root:
            continue
        for f in sorted(files):
            h.update(f.encode())
            h.update(open(os.path.join(root, f), 'rb').read())
    ws = os.path.join(os.path.expanduser('~/.cache/kit-motion'), h.hexdigest()[:12])
    if not os.path.exists(os.path.join(ws, 'node_modules', '.bin', 'remotion')):
        shutil.copytree(TEMPLATE, ws, dirs_exist_ok=True, ignore=shutil.ignore_patterns('node_modules'))
        subprocess.run(['npm', 'install', '--no-audit', '--no-fund', '--loglevel=error'], cwd=ws, check=True)
    return ws


def frames(out, props):
    """장면마다 마지막 자막이 다 드러난 프레임 하나를 뽑아 확인용으로 남긴다."""
    check_dir = os.path.splitext(out)[0] + '-check'
    os.makedirs(check_dir, exist_ok=True)
    shots = []
    for s in props['scenes']:
        last = s['captions'][-1]
        frame = s['from'] + last['from'] + last['dur'] - 4
        png = os.path.join(check_dir, f'{s["index"]:02d}.png')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{frame / FPS:.3f}', '-i', out, '-frames:v', '1',
                        '-vf', 'scale=960:-1', png], check=True)
        shots.append(png)
    return check_dir, shots


def render(script, checklist, out):
    errors = check(script, checklist)
    if errors:
        print('\n'.join(errors))
        return 1
    props = timeline(script)
    ws = workspace()
    pfile = os.path.join(ws, 'props.json')
    json.dump(props, open(pfile, 'w'), ensure_ascii=False)
    out = os.path.abspath(out)
    subprocess.run(['npx', 'remotion', 'render', 'src/index.ts', 'Explainer', out, f'--props={pfile}',
                    '--log=error'], cwd=ws, check=True)
    probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,width,height:format=duration',
                            '-of', 'json', out], capture_output=True, text=True, check=True)
    info = json.loads(probe.stdout)
    dur = float(info['format']['duration'])
    want = props['total'] / FPS
    print(f'영상: {out}  {dur:.1f}초 (대본 {want:.1f}초), 장면 {len(props["scenes"])}개')
    if abs(dur - want) > 0.5:
        print('길이가 대본과 다르다')
        return 1
    check_dir, _ = frames(out, props)
    print(f'확인 프레임: {check_dir}')
    return 0


def self_test():
    sample = json.load(open(SAMPLE))
    checklist = json.load(open(SAMPLE_CHECKLIST))
    errors = check(sample, checklist)
    assert not errors, errors
    props = timeline(sample)
    assert props['total'] > 0 and len(props['scenes']) == len(SLOTS)

    def broken(fn):
        s = json.loads(json.dumps(sample))
        fn(s)
        return check(s, checklist)

    def has(errs, word):
        assert any(word in e for e in errs), (word, errs)

    has(broken(lambda s: s['scenes'].reverse()), '고정')
    has(broken(lambda s: s['scenes'][3]['captions'].pop()), '자막')
    has(broken(lambda s: s['scenes'][2]['captions'].__setitem__(0, '이것은 아주아주 길게 늘어진 자막이라서 휴대폰으로 보는 사람이 두 줄 안에서 한 번에 읽기가 도저히 어려운 문장입니다 [2].')), '자 안으로')
    has(broken(lambda s: s['scenes'][2]['captions'].__setitem__(0, '반말로 끝난다.')), '끝낸다')
    has(broken(lambda s: s['scenes'][3]['visual']['nodes'].__setitem__(0, '아주아주긴노드이름')), '너무 길다')
    has(broken(lambda s: s['scenes'][3]['visual']['edges'][2].__setitem__('label', 'cache_control_breakpoint_here')), '너무 길다')
    has(broken(lambda s: s['scenes'][3].__setitem__('heading', '구성 요소와 관계')), '자리 이름')
    has(broken(lambda s: s['scenes'][4]['visual'].__setitem__('kind', 'flow')), '그림은')
    has(broken(lambda s: [s['scenes'][2].__setitem__('captions', [SOURCE.sub('', c) for c in s['scenes'][2]['captions']])]), '숫자')
    has(broken(lambda s: s['scenes'][2]['captions'].__setitem__(0, '핵심은 하나입니다.')), '핵심은')
    has(check(sample, {'items': checklist['items'] + [{'term': '없는낱말', 'why': '시험'}]}), '빠진 실무 핵심')
    print('self-test ok')


def main(argv):
    if argv == ['--self-test']:
        self_test()
        return 0
    if len(argv) == 3 and argv[0] == 'check':
        errors = check(json.load(open(argv[1])), json.load(open(argv[2])))
        print('\n'.join(errors) or 'ok')
        return 1 if errors else 0
    if len(argv) == 4 and argv[0] == 'render':
        return render(json.load(open(argv[1])), json.load(open(argv[2])), argv[3])
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
