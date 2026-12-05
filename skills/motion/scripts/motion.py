#!/usr/bin/env python3
"""팟캐스트 대본(JSON)을 검사하고, 음성으로 읽힌 뒤 그 음성에 맞춰 Remotion 으로 mp4 를 렌더한다.

사용:
  motion.py check <대본.json> <대조표.json>
  motion.py listen <대본.json>                  대본을 사람이 읽는 글로 찍는다 (처음 듣는 사람 검토용)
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
import tempfile
import wave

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

MAX_LINE = 48         # 공백과 출처 번호를 뺀 글자 수. 44px 자막 두 줄 안에 든다
MAX_HEADING = 24
MIN_CHECKLIST = 8
WORDS_PER_SEC = 2.6   # 음성을 만들 수 없을 때 어절로 어림한다
GAP_SEC = 0.35        # 말과 말 사이
ENTER_SEC = 0.6
SOURCE = re.compile(r'\[(\d+)\]')
CITE = re.compile(r'\s*(\[\d+\]|\(가정\))')
SPEAKERS = {'host': '진행', 'guest': '해설'}
# 맥의 한국어 음성 가운데 제대로 읽는 것은 Yuna 하나다. 진행자는 같은 목소리를 낮춰 둘을 가른다
VOICES = {'host': ('Yuna', 0.86), 'guest': ('Yuna', 1.0)}
RATE = 2.4e4


def em(s):
    """글자 폭을 em 단위로 어림한다. 한글과 넓은 글자는 1, 나머지는 0.6."""
    return sum(1.0 if ord(ch) > 0x2E7F else 0.6 for ch in s)


def label_errors(where, s, max_em):
    if em(s) > max_em:
        return [f'{where}: 「{s}」 가 너무 길다 ({em(s):.1f}em, {max_em}em 까지). 더 짧은 낱말로 쓴다']
    return []


def line_errors(where, line):
    errors = []
    text = line.get('say', '')
    if line.get('who') not in SPEAKERS:
        errors.append(f'{where}: who 는 {sorted(SPEAKERS)} 가운데 하나다')
    if book.size(text) > MAX_LINE:
        errors.append(f'{where}: 한 번에 하는 말이 {book.size(text)}자다. {MAX_LINE}자 안으로 줄이거나 두 말로 나눈다')
    if not re.search(r'(요|죠)[.?!]?$', CITE.sub('', text).strip()):
        errors.append(f'{where}: 말은 「~요」로 끝내는 해요체다: 「{text}」')
    for w in book.BANNED + book.METAPHORS + book.VAGUE:
        if w in text:
            errors.append(f'{where}: 「{w.strip()}」 를 쓰지 않는다')
    if re.search(r'[A-Za-z_]{3,}', CITE.sub('', text)) and not line.get('speak'):
        errors.append(f'{where}: 영어 낱말이 있다. 음성이 읽을 한글 발음을 speak 에 쓴다')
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
        lines = scene.get('lines', [])
        caps = [l.get('say', '') for l in lines]
        shows = sum(1 for l in lines if l.get('show'))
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
        if not lines:
            errors.append(f'{where}: 말이 하나 이상 있어야 한다')
        if kind in BEATS and shows != BEATS[kind](v):
            errors.append(f'{where}: show 가 붙은 말 {shows}개, 그림 걸음 {BEATS[kind](v)}개. 그림의 걸음마다 그것을 말하는 줄에 show 를 단다')
        if kind not in BEATS and shows:
            errors.append(f'{where}: 이 장면의 그림은 걸음이 없다. show 를 빼다')
        if slot != 'sources' and not any(l.get('who') == 'host' and '?' in l.get('say', '') for l in lines):
            errors.append(f'{where}: 진행자가 처음 듣는 사람의 질문을 하나 이상 던져야 한다')
        for j, l in enumerate(lines, 1):
            errors += line_errors(f'{where} 말 {j}', l)
            c = l.get('say', '')
            for n in SOURCE.findall(c):
                if int(n) not in ids:
                    errors.append(f'{where} 말 {j}: 출처 [{n}] 이 sources 에 없다')
        errors += visual_errors(where, v)
        cited = any(SOURCE.search(c) or '(가정)' in c for c in caps)
        if has_number(v) and not cited:
            errors.append(f'{where}: 그림에 숫자가 있다. 그 숫자의 출처 번호나 「(가정)」 을 말에 단다')
    text = ' '.join([script.get('title', ''), script.get('definition', '')] +
                    [l.get('say', '') for s in scenes for l in s.get('lines', [])] +
                    [visual_text(s.get('visual', {})) for s in scenes]).lower()
    items = checklist.get('items', [])
    if len(items) < MIN_CHECKLIST:
        errors.append(f'대조표: 항목이 {len(items)}개다. {MIN_CHECKLIST}개 이상')
    for item in items:
        names = [item.get('term', '')] + item.get('aliases', [])
        if not any(book.mentions(text, n) for n in names if n.strip()):
            errors.append(f'빠진 실무 핵심: 「{item.get("term")}」 ({item.get("why", "")}). 말이나 그림에 넣거나, 범위 밖이면 unknown 장면에서 그 이유를 쓴다')
    return errors


def spoken(line):
    return line.get('speak') or CITE.sub('', line['say']).strip()


def all_lines(script):
    return [l for sc in script['scenes'] for l in sc['lines']]


def voice(lines, folder):
    """말마다 음성 파일을 만들고 길이(초)를 돌려준다. 맥의 say 가 없으면 None."""
    if not shutil.which('say'):
        return None
    cache = os.path.expanduser('~/.cache/kit-motion/voice')
    os.makedirs(cache, exist_ok=True)
    out = []
    for l in lines:
        name, pitch = VOICES[l['who']]
        text = spoken(l)
        key = hashlib.sha256(f'{name}|{pitch}|{text}'.encode()).hexdigest()[:16]
        wav = os.path.join(cache, key + '.wav')
        if not os.path.exists(wav):
            raw = os.path.join(folder, key + '.raw.wav')
            subprocess.run(['say', '-v', name, '--file-format=WAVE', '--data-format=LEI16@24000', '-o', raw, text], check=True)
            if pitch == 1.0:
                shutil.move(raw, wav)
            else:
                subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', raw, '-af',
                                f'asetrate={RATE * pitch:.0f},aresample={RATE:.0f},atempo={1 / pitch:.4f}', '-ac', '1', wav], check=True)
        with wave.open(wav) as w:
            out.append((wav, w.getnframes() / w.getframerate()))
    return out


def guess_seconds(line):
    return max(1.5, len(CITE.sub('', line['say']).split()) / WORDS_PER_SEC)


def timeline(script, seconds):
    """말마다 그 음성 길이만큼 머물게 하고 Remotion 에 넘길 props 를 만든다. 그림의 걸음은 show 가 붙은 말이 시작할 때 드러난다."""
    scenes, t, k = [], 0, 0
    sources = script['sources']
    for i, s in enumerate(script['scenes'], 1):
        v = dict(s.get('visual') or {})
        if s['slot'] == 'sources':
            v = {'kind': 'sources', 'items': sources}
        if s['slot'] == 'intro':
            v = {'kind': 'title', 'text': script['definition']}
        caps, beats, local = [], [], round(ENTER_SEC * FPS)
        for l in s['lines']:
            dur = round((seconds[k] + GAP_SEC) * FPS)
            k += 1
            caps.append({'text': l['say'], 'who': l['who'], 'from': local, 'dur': dur})
            if l.get('show'):
                beats.append(local)
            local += dur
        dur = local + round(0.6 * FPS)
        heading = {'intro': script['title'], 'sources': '출처'}.get(s['slot']) or s['heading']
        scenes.append({'index': i, 'heading': heading, 'from': t, 'dur': dur, 'captions': caps,
                       'beats': beats or [caps[0]['from']], 'visual': v})
        t += dur
    return {'title': script['title'], 'definition': script['definition'], 'fps': FPS, 'total': t,
            'speakers': SPEAKERS, 'audio': None, 'scenes': scenes}


def mix(props, clips, out):
    """말 음성을 제 시작 프레임에 놓아 한 파일로 잇는다."""
    starts = [(sc['from'] + c['from']) / FPS for sc in props['scenes'] for c in sc['captions']]
    total = int(props['total'] / FPS * RATE)
    pcm = bytearray(total * 2)
    for (wav, _), start in zip(clips, starts):
        with wave.open(wav) as w:
            data = w.readframes(w.getnframes())
        at = int(start * RATE) * 2
        pcm[at:at + len(data)] = data[:max(0, len(pcm) - at)]
    with wave.open(out, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(RATE))
        w.writeframes(bytes(pcm))


def listen(script):
    """대본을 팟캐스트 원고처럼 찍는다. 처음 듣는 사람 검토와 함께 보내는 원고에 쓴다."""
    out = [f'# {script["title"]}', '', f'듣는 사람: {script["reader"]}', '']
    for sc in script['scenes']:
        out.append(f'## {sc.get("heading") or {"intro": "시작", "sources": "마무리"}[sc["slot"]]}')
        out.append('')
        for l in sc['lines']:
            out.append(f'**{SPEAKERS[l["who"]]}** {l["say"]}')
            out.append('')
    out.append('## 출처')
    out.append('')
    out += [f'{s["id"]}. {s["label"]}: {s["url"]}' for s in script['sources']]
    return '\n'.join(out) + '\n'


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
    """장면마다 모든 걸음이 드러나고 마지막 말이 떠 있는 프레임 하나를 뽑아 확인용으로 남긴다."""
    check_dir = os.path.splitext(out)[0] + '-check'
    os.makedirs(check_dir, exist_ok=True)
    for s in props['scenes']:
        last = s['captions'][-1]
        frame = s['from'] + last['from'] + last['dur'] - 4
        png = os.path.join(check_dir, f'{s["index"]:02d}.png')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{frame / FPS:.3f}', '-i', out, '-frames:v', '1',
                        '-vf', 'scale=960:-1', png], check=True)
    return check_dir


def render(script, checklist, out):
    errors = check(script, checklist)
    if errors:
        print('\n'.join(errors))
        return 1
    out = os.path.abspath(out)
    ws = workspace()
    lines = all_lines(script)
    with tempfile.TemporaryDirectory() as tmp:
        clips = voice(lines, tmp)
    if clips is None:
        print('say 가 없어 소리 없이 어절 수로 시간을 어림한다')
        props = timeline(script, [guess_seconds(l) for l in lines])
    else:
        props = timeline(script, [d for _, d in clips])
        name = hashlib.sha256(json.dumps(props, sort_keys=True).encode()).hexdigest()[:12] + '.wav'
        os.makedirs(os.path.join(ws, 'public'), exist_ok=True)
        mix(props, clips, os.path.join(ws, 'public', name))
        props['audio'] = name
    pfile = os.path.join(ws, 'props.json')
    json.dump(props, open(pfile, 'w'), ensure_ascii=False)
    subprocess.run(['npx', 'remotion', 'render', 'src/index.ts', 'Explainer', out, f'--props={pfile}',
                    '--log=error'], cwd=ws, check=True)
    probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type:format=duration',
                            '-of', 'json', out], capture_output=True, text=True, check=True)
    info = json.loads(probe.stdout)
    dur = float(info['format']['duration'])
    want = props['total'] / FPS
    has_audio = any(st['codec_type'] == 'audio' for st in info['streams'])
    print(f'영상: {out}  {dur:.1f}초 (대본 {want:.1f}초), 장면 {len(props["scenes"])}개, 말 {len(lines)}개, 소리 {"있음" if has_audio else "없음"}')
    if abs(dur - want) > 0.5 or has_audio != bool(props['audio']):
        print('길이나 소리가 대본과 다르다')
        return 1
    md = os.path.splitext(out)[0] + '.md'
    open(md, 'w').write(listen(script))
    print(f'원고: {md}')
    print(f'확인 프레임: {frames(out, props)}')
    return 0


def self_test():
    sample = json.load(open(SAMPLE))
    checklist = json.load(open(SAMPLE_CHECKLIST))
    errors = check(sample, checklist)
    assert not errors, errors
    lines = all_lines(sample)
    props = timeline(sample, [guess_seconds(l) for l in lines])
    assert props['total'] > 0 and len(props['scenes']) == len(SLOTS)
    for sc, src in zip(props['scenes'], sample['scenes']):
        assert len(sc['captions']) == len(src['lines'])
        assert sc['beats'] == sorted(sc['beats'])
    assert '**진행**' in listen(sample)

    def broken(fn):
        s = json.loads(json.dumps(sample))
        fn(s)
        return check(s, checklist)

    def has(errs, word):
        assert any(word in e for e in errs), (word, errs)

    def line(i, j, **kw):
        return lambda s: s['scenes'][i]['lines'][j].update(kw)

    has(broken(lambda s: s['scenes'].reverse()), '고정')
    has(broken(line(3, 2, show=False)), 'show')
    has(broken(line(2, 1, say='이것은 아주아주 길게 늘어진 말이라서 휴대폰으로 보는 사람이 두 줄 안에서 한 번에 읽기가 도저히 어려운 문장이에요 [2].')), '자 안으로')
    has(broken(line(2, 1, say='반말로 끝난다 [2].')), '해요체')
    has(broken(line(2, 1, say='Sonnet 에 보내면 0.20달러예요 [2].', speak=None)), 'speak')
    has(broken(lambda s: [l.update(who='guest') for l in s['scenes'][4]['lines']]), '질문')
    has(broken(lambda s: s['scenes'][3]['visual']['nodes'].__setitem__(0, '아주아주긴노드이름')), '너무 길다')
    has(broken(lambda s: s['scenes'][3]['visual']['edges'][2].__setitem__('label', 'cache_control_breakpoint_here')), '너무 길다')
    has(broken(lambda s: s['scenes'][3].__setitem__('heading', '구성 요소와 관계')), '자리 이름')
    has(broken(lambda s: s['scenes'][4]['visual'].__setitem__('kind', 'flow')), '그림은')
    has(broken(lambda s: [l.update(say=SOURCE.sub('', l['say'])) for l in s['scenes'][2]['lines']]), '숫자')
    has(broken(line(2, 1, say='핵심은 하나예요 [2].')), '핵심은')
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
    if len(argv) == 2 and argv[0] == 'listen':
        print(listen(json.load(open(argv[1]))), end='')
        return 0
    if len(argv) == 4 and argv[0] == 'render':
        return render(json.load(open(argv[1])), json.load(open(argv[2])), argv[3])
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
