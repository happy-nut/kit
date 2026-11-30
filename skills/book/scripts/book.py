#!/usr/bin/env python3
"""책 원고(Markdown)를 검사하고 고정 템플릿 HTML 로 렌더한다.

사용:
  book.py check <원고.md> [대조표.json]
  book.py render <원고.md> <대조표.json> <책.html>
  book.py --self-test
"""
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CHAPTERS = [
    '머리말',
    '용어',
    '1장. 생겨난 이유',
    '2장. 비슷한 것들과의 차이',
    '3장. 가장 작은 사례',
    '4장. 구성 요소와 관계',
    '5장. 원인과 결과',
    '6장. 조건이 바뀔 때',
    '7장. 실무에서의 무게',
    '8장. 옮겨 쓸 수 있는 원리',
    '9장. 아직 모르는 것',
    '출처',
]
FIXED = ('머리말', '용어', '출처')
PROSE_CHAPTERS = [c for c in CHAPTERS if c not in ('용어', '출처')]
NUMBERED = re.compile(r'^(\d+)장\. (.+)$')
TEMPLATE_TITLE = ['생겨난 이유', '비슷한 것', '차이', '가장 작은 사례', '사례', '구성 요소', '관계', '원인과 결과',
                  '조건이 바뀔', '실무에서의 무게', '옮겨 쓸', '원리', '아직 모르는 것']
TITLE_WORDS = ['여정', '한눈에', '들여다', '속으로', '이야기', '모든 것', '비밀', '의 세계', '해부']
ROAD = re.compile(r'길(\s|$|을|로|에|과|이다|이\s)')
BANNED = ['—', '결론적으로', '요약하면', '핵심은', '라고 할 수 있다', '중요한 점은', '다양한', '혁신적인',
          '떠올려 보자', '따라가 보자', '살펴보자', '알아보자', '눈여겨볼', '하나만 남긴다면', '<details', '여러분', '익숙한', '아시다시피',
          '라고 할 수 있습니다', '살펴보겠습니다', '알아보겠습니다', '따라가 보겠습니다', '떠올려 보겠습니다', '살펴봅시다', '알아봅시다',
          '검수 의견', '실무자 검수', '독립 조사자', '대조표']
METAPHORS = ['판이 ', '판을 ', '판도', '판에서', '틈에', '틈을', '무대', '지형', '길목', '열쇠', '그림자', '민낯',
             '속살', '쥔다', '쥡니다', '쥐고', '쥐는', '선다.', '섭니다.', '게임 체인저', '양날의 검']
VAGUE = ['잡힌다', '잡힙니다', '잡히고', '잡히는', '집계된다', '집계됩니다', '집계되고', '반영된다', '반영됩니다', '반영되고']
PLAIN_END = re.compile(r'(?<!니)다\)?(\s*(\[\d+\])+)?(\.|\s*\||$)')
POLITE_END = re.compile(r'[가-힣]요\)?(\s*(\[\d+\])+)?(\.|\s*\||$)')
MIN_ITEMS = 12
MAX_SENTENCES = 4
INFOGRAPHIC_CHAPTERS = ['용어', '3장. 가장 작은 사례', '4장. 구성 요소와 관계']
TERM = re.compile(r'- \*\*([^*]+)\*\*: (.+?) \((\d장(?:, \d장)*)\)$')
GROUP_AFTER = 10
FLOW = re.compile(r'^(.+?) -> (.+?)(?: : (.+))?$')
SPLIT = re.compile(r'^(.+?) \| ([\d,.]+)$')


def fence(b):
    return b[0][3:].strip(), [l.strip() for l in b[1:-1] if l.strip()]


def figure_title(rows):
    if rows and rows[0].startswith('제목: '):
        return rows[0][4:].strip(), rows[1:]
    return '', rows


def parse_flow(rows):
    title, rows = figure_title(rows)
    edges = [FLOW.match(r) for r in rows]
    if not edges or not all(edges):
        raise ValueError('flow 의 줄은 「A -> B : 넘기는 것」 꼴이어야 한다')
    edges = [(m.group(1).strip(), m.group(2).strip(), (m.group(3) or '').strip()) for m in edges]
    for (_, b, _), (c, _, _) in zip(edges, edges[1:]):
        if b != c:
            raise ValueError(f'flow 는 이어져야 한다. 「{b}」 다음 줄이 「{c}」 에서 시작한다')
    return title, edges


def parse_split(rows):
    title, rows = figure_title(rows)
    unit = ''
    if rows and rows[0].startswith('단위: '):
        unit, rows = rows[0][4:].strip(), rows[1:]
    items = [SPLIT.match(r) for r in rows]
    if len(items) < 2 or not all(items):
        raise ValueError('split 의 줄은 「항목 | 숫자」 꼴로 둘 이상이어야 한다')
    return title, unit, [(m.group(1).strip(), float(m.group(2).replace(',', ''))) for m in items]


FIGURE_BANNED = [(r'<script', '스크립트'), (r'<style', '<style>'), (r'\son\w+\s*=', '이벤트 속성'), (r'https?://', '외부 주소'),
                 (r'#[0-9a-fA-F]{3,8}\b', '직접 적은 색값'), (r'rgba?\(|hsla?\(', '직접 적은 색값')]


def check_custom(rows):
    body = '\n'.join(rows)
    for pattern, name in FIGURE_BANNED:
        if re.search(pattern, body):
            raise ValueError(f'figure 에 {name}을 쓰지 않는다. 색은 템플릿 클래스나 var(--…) 로 쓴다')
    if '<svg' in body and not re.search(r'<svg[^>]*viewBox=', body):
        raise ValueError('figure 의 svg 에는 viewBox 가 있어야 휴대폰 폭에 맞춰 줄어든다')
    if not re.search(r'<(svg|div|ol|ul|table)', body):
        raise ValueError('figure 는 svg 나 html 요소로 그린다')


def check_figures(title, bs):
    errors, count = [], 0
    for k, b in bs:
        if k != 'code':
            continue
        lang, rows = fence(b)
        if lang == 'mermaid':
            errors.append(f'{title}: mermaid 대신 flow, split, figure 인포그래픽을 쓴다')
        try:
            if lang == 'flow':
                for _, _, label in parse_flow(rows)[1]:
                    if PLAIN_END.search(label) or POLITE_END.search(label):
                        errors.append(f'{title}: 그림의 화살표 글은 「~합니다」나 명사로 끝낸다: {label}')
                count += 1
            elif lang == 'split':
                parse_split(rows)
                count += 1
            elif lang == 'figure':
                check_custom(figure_title(rows)[1])
                count += 1
        except ValueError as e:
            errors.append(f'{title}: {e}')
    if title in INFOGRAPHIC_CHAPTERS and not count:
        errors.append(f'{title}: flow, split, figure 인포그래픽이 하나 이상 있어야 한다')
    return errors
SHORT = 12
MAX_CHARS = 80
MAX_CLAUSES = 4
MAX_TITLE = 30
CLAUSE = re.compile(r'[가-힣](고|며|는데|지만|어서|아서|해서|므로|면서|거나|으면|려면|면|어도|아도|해도|더라도)(\s|,)')
ORDINALS = ['첫', '둘', '셋', '넷', '다섯', '여섯', '일곱']


def split_sections(text):
    parts = re.split(r'^## (.+)$', text, flags=re.M)
    return parts[0], [(t.strip(), c) for t, c in zip(parts[1::2], parts[2::2])]


def blocks(content):
    out, cur, fence = [], [], False
    for line in content.splitlines():
        if line.startswith('```'):
            fence = not fence
            cur.append(line)
            continue
        if not fence and not line.strip():
            if cur:
                out.append(cur)
                cur = []
        else:
            cur.append(line)
    if cur:
        out.append(cur)
    return [(kind(b), b) for b in out]


def kind(lines):
    first = lines[0].lstrip()
    if first.startswith('```'):
        return 'code'
    if first.startswith('>'):
        return 'quote'
    if first.startswith('|'):
        return 'table'
    if re.match(r'([-*]|\d+\.) ', first):
        return 'list'
    if first.startswith('###'):
        return 'heading'
    return 'prose'


def plain(text):
    return re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)


def sentence_list(text):
    return [s.strip() for s in re.split(r'(?<=[.!])\s+', plain(text).strip()) if s.strip()]


def check(text):
    errors = []
    head, sections = split_sections(text)
    titles = [t for t, _ in sections]
    if len(re.findall(r'^# \S', head, flags=re.M)) != 1:
        errors.append('맨 위에 # 제목이 하나 있어야 한다')
    if not re.search(r'^> \S', head, flags=re.M):
        errors.append('제목 아래에 > 로 시작하는 한 문장 정의가 있어야 한다')
    roles = chapter_roles(titles)
    if roles is None:
        return errors + [f'차례가 다르다. 자리: {CHAPTERS} 실제: {titles}']
    errors += check_titles(text, sections, roles)
    reading = re.sub(r'```.*?```', '', text.split('\n## 출처')[0], flags=re.S)
    for i, line in enumerate(reading.splitlines(), 1):
        if '?' in line or '？' in line or re.search(r'[가-힣]까(\.|$|\s|\))', line):
            errors.append(f'질문을 쓰지 않는다(물음표): {line.strip()[:50]}')
        for word in BANNED:
            if word in line:
                errors.append(f'금지 표현 「{word.strip()}」: {line.strip()[:50]}')
        for word in VAGUE:
            if word in line:
                errors.append(f'「{word}」 대신 누가 어떤 자료로 확인하는지 쓴다: {line.strip()[:50]}')
        for word in METAPHORS:
            if word in line:
                errors.append(f'비유 낱말 「{word.strip()}」 대신 실제 이름이나 동사로 쓴다: {line.strip()[:50]}')
        if not line.lstrip().startswith('#') and (PLAIN_END.search(line) or POLITE_END.search(line)):
            errors.append(f'문장은 「~습니다, ~합니다, ~입니다」로 끝낸다(한다체, 해요체 금지): {line.strip()[:50]}')
        if re.search(r', [가-힣]{1,4}다(\.|\s*\||$)', line):
            errors.append(f'쉼표로 끊은 압축 단정을 완결된 문장으로 쓴다: {line.strip()[:50]}')
    for (_, content), title in zip(sections, roles):
        bs = blocks(content)
        if title == '용어':
            errors += check_terms(bs, sections)
        if title == '출처' and not bs:
            errors.append('출처: 비어 있다. 바깥 자료가 없으면 「바깥 자료 없음」이라고 쓴다')
        errors += check_figures(title, bs)
        if title in PROSE_CHAPTERS or title == '용어':
            for s in readable_units(title, bs):
                errors += sentence_errors(title, s)
        if title not in PROSE_CHAPTERS:
            continue
        if not bs or bs[0][0] != 'prose':
            errors.append(f'{title}: 첫 블록이 문단이어야 한다')
        prose = [' '.join(b) for k, b in bs if k == 'prose']
        lists = [b for k, b in bs if k in ('list', 'table')]
        if len(prose) <= len(lists):
            errors.append(f'{title}: 문단({len(prose)})이 목록·표({len(lists)})보다 많아야 한다')
        for p in prose:
            ss = sentence_list(p)
            if len(ss) > MAX_SENTENCES:
                errors.append(f'{title}: 문단이 {len(ss)}문장이다. {MAX_SENTENCES}문장 안으로: {p[:40]}')
            lens = [len(re.sub(r'\s', '', s)) < SHORT for s in ss]
            if any(a and b for a, b in zip(lens, lens[1:])):
                errors.append(f'{title}: 짧은 단문을 연달아 끊었다. 이어서 쓴다: {p[:40]}')
    return errors


def chapter_roles(titles):
    if len(titles) != len(CHAPTERS):
        return None
    for t, role in zip(titles, CHAPTERS):
        if role in FIXED:
            if t != role:
                return None
        elif not (NUMBERED.match(t) and NUMBERED.match(t).group(1) == NUMBERED.match(role).group(1)):
            return None
    return CHAPTERS


def heading_errors(where, name):
    out = [f'{where} 「{name}」: 「{w.strip()}」 대신 실제 이름이나 동사로 쓴다' for w in METAPHORS + TITLE_WORDS if w in name]
    if ROAD.search(name):
        out.append(f'{where} 「{name}」: 「길」 대신 실제로 오가는 것과 순서를 쓴다')
    return out


def size(s):
    return len(re.sub(r'\s|\[\d+\]', '', s))


def outside_parens(s):
    out, depth = [], 0
    for ch in s:
        depth += ch == '('
        if not depth:
            out.append(ch)
        depth = max(0, depth - (ch == ')'))
    return ''.join(out)


def sentence_errors(where, s):
    errors = []
    if size(s) > MAX_CHARS:
        errors.append(f'{where}: 문장이 {size(s)}자다. {MAX_CHARS}자 안으로 나눈다. 생각이 둘이면 둘로, 괄호 풀이가 길면 풀이를 다음 문장으로: {s[:40]}')
    joins = len(CLAUSE.findall(outside_parens(s)))
    if joins >= MAX_CLAUSES:
        errors.append(f'{where}: 절을 {joins}번 이었다. 한 문장에 잇는 말은 둘까지, 나머지는 문장을 나눈다: {s[:40]}')
    return errors


def readable_units(title, bs):
    for k, b in bs:
        if k == 'prose':
            yield from sentence_list(' '.join(b))
        elif k == 'list':
            for line in b:
                item = re.sub(r'^\s*([-*]|\d+\.)\s+(\*\*[^*]+\*\*: )?', '', line)
                item = re.sub(r'\s*\((\d장(, \d장)*)\)$', '', item)
                yield from sentence_list(item)


def check_order(title, content):
    errors = []
    for o in ORDINALS:
        intro = re.search(rf'^{o}째로,', content, flags=re.M)
        if intro and re.search(rf'{o}째(나|\s*조건)', content[:intro.start()]):
            errors.append(f'{title}: 「{o}째」 조건을 「{o}째로,」 문단보다 먼저 가리킨다. 번호 대신 내용을 몇 낱말로 쓰거나 소개한 뒤에 가리킨다')
    return errors


def check_titles(text, sections, roles):
    head = split_sections(text)[0]
    concept = re.search(r'^# (.+)$', head, flags=re.M)
    terms = [m.group(1).strip() for m in re.finditer(r'^- \*\*([^*]+)\*\*:', text, flags=re.M)]
    words = terms + ([w for w in re.split(r'\s+', concept.group(1)) if len(w) >= 2] if concept else [])
    errors = []
    for (t, content), role in zip(sections, roles):
        if role in FIXED:
            continue
        name = NUMBERED.match(t).group(2).strip()
        generic = [w for w in TEMPLATE_TITLE if w in name]
        if generic:
            errors.append(f'{t}: 장 제목에 차례의 자리 이름 「{generic[0]}」을 쓰지 않는다. 이 장이 다루는 사실을 그 분야 낱말로 쓴다')
        if not any(w in name for w in words):
            errors.append(f'{t}: 장 제목에 책 제목이나 용어 절의 낱말이 하나도 없다. 무엇에 관한 장인지 이름으로 쓴다')
        errors += heading_errors(t, name)
        if size(name) > MAX_TITLE:
            errors.append(f'{t}: 장 제목이 {size(name)}자다. {MAX_TITLE}자 안으로 줄인다. 휴대폰에서 세 줄이 넘으면 훑어 읽을 수 없다')
        errors += check_order(t, content)
        for k, b in blocks(content):
            if k == 'code':
                cap = figure_title(fence(b)[1])[0]
                if cap:
                    errors += heading_errors(f'{t} 그림 제목', cap)
    return errors


def check_terms(bs, sections):
    errors, terms = [], []
    for k, b in bs:
        if k == 'list':
            for l in b:
                m = TERM.match(l.strip())
                if not m:
                    errors.append(f'용어: 「- **낱말**: 정의. (N장)」 꼴이어야 한다. 괄호에는 이 낱말이 왜 있고 어떻게 동작하는지 푸는 장을 쓴다: {l.strip()[:50]}')
                else:
                    terms.append(m)
        elif k not in ('heading', 'code', 'prose'):
            errors.append('용어: 낱말은 목록, 묶음은 ### 소제목, 관계는 그림으로 쓴다')
    if not terms:
        return errors + ['용어: 낱말이 하나도 없다']
    if len(terms) > GROUP_AFTER and sum(k == 'heading' for k, _ in bs) < 2:
        errors.append(f'용어: 낱말이 {GROUP_AFTER}개를 넘으면 서로 관계있는 낱말끼리 ### 소제목으로 묶는다')
    chapters = {NUMBERED.match(t).group(1): (t + '\n' + re.sub(r'```.*?```', '', c, flags=re.S)).lower()
                for t, c in sections if NUMBERED.match(t)}
    for m in terms:
        for ref in re.findall(r'(\d)장', m.group(3)):
            if not mentions(chapters.get(ref, ''), m.group(1).strip()):
                errors.append(f'용어 「{m.group(1)}」: {ref}장에 이 낱말이 나오지 않는다. 이 낱말을 푸는 장을 가리킨다')
    return errors


def render_terms(bs):
    out, items, group = [], [], None
    def flush():
        if items:
            out.append('<dl class="terms">' + ''.join(items) + '</dl>')
            items.clear()
    def close():
        nonlocal group
        flush()
        if group:
            name, start = group
            n = sum(p.count('<dt>') for p in out[start:])
            out.insert(start, f'<details class="tg" open><summary><span>{name}</span><small>{n}개</small></summary>')
            out.append('</details>')
            group = None
    for k, b in bs:
        if k == 'heading':
            close()
            group = (inline(b[0].lstrip('#').strip()), len(out))
        elif k == 'list':
            for l in b:
                m = TERM.match(l.strip())
                refs = ' '.join(f'<a href="#ch{n}">{n}장</a>' for n in re.findall(r'(\d)장', m.group(3)))
                items.append(f'<dt>{inline(m.group(1))}</dt><dd>{inline(m.group(2))} <span class="see">{refs}</span></dd>')
        else:
            flush()
            out.append(render_block(k, b))
    close()
    return '\n'.join(out)


def mentions(body, name):
    pattern = re.escape(name.strip().lower())
    if re.match(r'[a-z0-9]', name.strip().lower()):
        pattern = r'(?<![a-z0-9])' + pattern
    if re.search(r'[a-z0-9]$', name.strip().lower()):
        pattern += r'(?![a-z0-9])'
    return re.search(pattern, body) is not None


def audit(text, checklist):
    errors = []
    items = checklist.get('items', [])
    if len(items) < MIN_ITEMS:
        errors.append(f'대조표: 항목이 {len(items)}개다. 독립 검수자가 {MIN_ITEMS}개 이상 만들어야 한다')
    body = text.split('\n## 출처')[0].lower()
    for item in items:
        term = str(item.get('term', '')).strip()
        if not term or not item.get('why') or not re.match(r'https?://', str(item.get('source', ''))):
            errors.append(f'대조표: 「{term or "?"}」 에 term, why, 확인한 source URL 이 모두 있어야 한다')
            continue
        names = [term] + [str(a) for a in item.get('aliases', [])]
        if not any(mentions(body, n) for n in names if n.strip()):
            errors.append(f'빠진 실무 핵심: 「{term}」 ({item["why"]})')
    return errors


def inline(text):
    t = html.escape(text, quote=False)
    t = re.sub(r'`([^`]+)`', r'<code>\1</code>', t)
    t = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', t)
    t = re.sub(r'\[([^\]]+)\]\((https?://[^)\s]+)\)', r'<a href="\2" target="_blank" rel="noopener">\1</a>', t)
    t = re.sub(r'\[(\d+)\]', r'<sup><a href="#src-\1">[\1]</a></sup>', t)
    return t


def render_block(k, b):
    if k == 'code':
        lang, rows = fence(b)
        if lang == 'flow':
            return render_flow(*parse_flow(rows))
        if lang == 'split':
            return render_split(*parse_split(rows))
        if lang == 'figure':
            t, body = figure_title([l for l in b[1:-1]])
            return f'<figure class="ig custom">{caption(t.strip())}{chr(10).join(body)}</figure>'
        return f'<pre><code>{html.escape(chr(10).join(b[1:-1]))}</code></pre>'
    if k == 'heading':
        return f'<h3>{inline(b[0].lstrip("#").strip())}</h3>'
    if k == 'quote':
        return f'<blockquote>{inline(" ".join(l.lstrip("> ").strip() for l in b))}</blockquote>'
    if k == 'list':
        ordered = re.match(r'\d+\. ', b[0])
        items = ''.join(f'<li>{inline(re.sub(r"^([-*]|\d+\.) ", "", l.strip()))}</li>' for l in b)
        return f'<ol class="list">{items}</ol>' if ordered else f'<ul>{items}</ul>'
    if k == 'table':
        rows = [[c.strip() for c in l.strip().strip('|').split('|')] for l in b if not re.match(r'^\|[\s|:-]+\|$', l.strip())]
        head = ''.join(f'<th>{inline(c)}</th>' for c in rows[0])
        labels = [html.escape(re.sub(r'[`*]', '', c)) for c in rows[0]]
        body = ''.join('<tr>' + ''.join(f'<td data-label="{h}">{inline(c)}</td>' for h, c in zip(labels, r)) + '</tr>' for r in rows[1:])
        return f'<div class="table"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
    return f'<p>{inline(" ".join(l.strip() for l in b))}</p>'


def caption(title):
    return f'<figcaption>{inline(title)}</figcaption>' if title else ''


def render_flow(title, edges):
    nodes = [edges[0][0]] + [b for _, b, _ in edges]
    labels = [l for _, _, l in edges]
    parts = [f'<li class="node">{inline(nodes[0])}</li>']
    for label, node in zip(labels, nodes[1:]):
        parts.append(f'<li class="edge"><span>{inline(label)}</span></li>')
        parts.append(f'<li class="node">{inline(node)}</li>')
    return f'<figure class="ig flow">{caption(title)}<ol>{"".join(parts)}</ol></figure>'


def number(v):
    return f'{v:,.0f}' if v == int(v) else f'{v:,}'


def render_split(title, unit, items):
    total = sum(v for _, v in items)
    bar = ''.join(f'<span class="seg c{i % 4}" style="flex-basis:{v / total * 100:.2f}%"></span>' for i, (_, v) in enumerate(items))
    legend = ''.join(
        f'<li><i class="c{i % 4}"></i><b>{inline(name)}</b><span>{number(v)}{html.escape(unit)} · {v / total * 100:.0f}%</span></li>'
        for i, (name, v) in enumerate(items))
    total_row = f'<p class="total">합계 {number(total)}{html.escape(unit)}</p>'
    return f'<figure class="ig split">{caption(title)}<div class="bar">{bar}</div><ul>{legend}</ul>{total_row}</figure>'


def render(text):
    head, sections = split_sections(text)
    title = re.search(r'^# (.+)$', head, flags=re.M).group(1).strip()
    definition = ' '.join(l[2:].strip() for l in head.splitlines() if l.startswith('> '))
    toc, body = [], []
    for i, (t, content) in enumerate(sections):
        m = re.match(r'(\d+장)\. (.+)', t)
        sid = {'머리말': 'intro', '용어': 'terms', '출처': 'src'}.get(t) or f'ch{m.group(1)[:-1]}'
        label = f'<span class="no">{m.group(1)}</span>{html.escape(m.group(2))}' if m else html.escape(t)
        toc.append(f'<li><a href="#{sid}">{html.escape(t)}</a></li>')
        bs = blocks(content)
        if t == '용어':
            inner = render_terms(bs)
        elif t == '출처':
            items = [re.sub(r'^\d+\. ', '', l.strip()) for k, b in bs for l in b]
            inner = '<ol>' + ''.join(f'<li id="src-{n}">{inline(it)}</li>' for n, it in enumerate(items, 1)) + '</ol>'
        else:
            inner = '\n'.join(render_block(k, b) for k, b in bs)
        body.append(f'<section id="{sid}"><h2>{label}</h2>\n{inner}\n</section>')
    page = open(os.path.join(HERE, '..', 'assets', 'template.html')).read()
    return (page.replace('{{TITLE}}', html.escape(title)).replace('{{DEFINITION}}', inline(definition))
            .replace('{{TOC}}', ''.join(toc)).replace('{{BODY}}', '\n'.join(body)))


TITLES = {
    '1장. 생겨난 이유': '개념이 없던 때 회사가 치른 비용',
    '2장. 비슷한 것들과의 차이': '개념과 다른 방식이 갈리는 지점',
    '3장. 가장 작은 사례': '낱말 하나로 1,000만 원을 나누기까지',
    '4장. 구성 요소와 관계': '개념 안에서 회사와 대행사와 의원이 주고받는 것',
    '5장. 원인과 결과': '개념의 수수료가 오르면 처방이 바뀌는 순서',
    '6장. 조건이 바뀔 때': '규제가 생긴 뒤의 개념',
    '7장. 실무에서의 무게': '개념을 따져야 하는 회사와 무시해도 되는 회사',
    '8장. 옮겨 쓸 수 있는 원리': '다른 업종에도 남는 개념의 규칙',
    '9장. 아직 모르는 것': '개념에서 확인하지 못한 숫자',
}


def heading(role):
    return role if role in FIXED else f'{role.split(".")[0]}. {TITLES[role]}'


def sample():
    def chapter(c):
        if c == '용어':
            return ('- **낱말**: 뜻을 한 문장으로 적습니다. (3장)\n- **수수료**: 대행사가 처방에 따라 받는 돈입니다. (5장)\n\n'
                    '```flow\n제목: 낱말 사이의 관계\n낱말 -> 수수료 : 처방액에 수수료율을 곱함\n```\n\n')
        if c == '출처':
            return '1. [자료](https://example.com)\n\n'
        figure = ''
        if c == '3장. 가장 작은 사례':
            figure = '```split\n제목: 나뉜 돈\n단위: 만 원\n수수료 | 400\n남는 몫 | 600\n```\n\n'
        if c == '4장. 구성 요소와 관계':
            figure = '```flow\n회사 -> 대행사 : 수수료\n대행사 -> 의원 : 방문\n```\n\n'
        return '이 장은 실제 사례를 들어 원리를 설명하는 첫 문단입니다. 두 번째 문장은 앞 문장과 이어서 이유를 덧붙입니다.\n\n- 항목 하나\n\n이어지는 문단은 조건이 달라질 때 결과가 어떻게 바뀌는지 설명합니다 [1].\n\n' + figure
    return '# 개념\n\n> 개념은 무엇인지 한 문장으로 정의합니다.\n\n' + ''.join(f'## {heading(c)}\n\n{chapter(c)}' for c in CHAPTERS)


def self_test():
    good = sample()
    assert check(good) == [], check(good)
    bad = {
        '차례': good.replace('## 4장.', '## 5장.', 1),
        '틀 이름 제목': good.replace(TITLES['3장. 가장 작은 사례'], '가장 작은 사례', 1),
        '주제 없는 제목': good.replace(TITLES['4장. 구성 요소와 관계'], '누가 무엇을 넘기는가', 1),
        '길 제목': good.replace(TITLES['5장. 원인과 결과'], '수수료가 처방으로 가는 길', 1),
        '길 그림 제목': good.replace('제목: 나뉜 돈', '제목: 낱말이 나가는 길', 1),
        '비유 그림 제목': good.replace('제목: 나뉜 돈', '제목: 개념의 여정', 1),
        '질문': good.replace('첫 문단입니다.', '첫 문단일까?', 1),
        '물음표 없는 질문': good.replace('첫 문단입니다.', '왜 이렇게 될까.', 1),
        '비유': good.replace('첫 문단입니다.', '첫 문단이 이 틈에 섭니다.', 1),
        '압축': good.replace('- 항목 하나', '- 계약으로만, 약합니다', 1),
        '단문': good.replace('이 장은 실제 사례를 들어 원리를 설명하는 첫 문단입니다.', '판단은 쉽습니다. 값은 0원입니다.', 1),
        '긴 문단': good.replace('이유를 덧붙입니다.', '이유를 덧붙입니다. 셋째 문장이 이어집니다. 넷째 문장이 이어집니다. 다섯째 문장이 이어집니다.', 1),
        '목록으로 열기': good.replace(f'## {heading("1장. 생겨난 이유")}\n\n', f'## {heading("1장. 생겨난 이유")}\n\n- 목록\n\n', 1),
        '연출': good.replace('첫 문단입니다.', '첫 문단을 따라가 보자.', 1),
        '용어 꼴': good.replace('- **낱말**: 뜻', '낱말은 뜻', 1),
        'mermaid': good.replace('```flow', '```mermaid', 1),
        '인포그래픽 없음': good.replace('```split', '```text', 1),
        '끊긴 flow': good.replace('대행사 -> 의원', '병원 -> 의원', 1),
        'split 꼴': good.replace('남는 몫 | 600', '남는 몫 육백', 1),
        'figure 색값': good.replace('```split', '```figure\n<svg viewBox="0 0 10 10"><rect style="fill:#ff0000"/></svg>\n```\n\n```split', 1),
        'figure 스크립트': good.replace('```split', '```figure\n<div><script>x()</script></div>\n```\n\n```split', 1),
        '니다체 연출': good.replace('첫 문단입니다.', '첫 문단을 살펴보겠습니다.', 1),
        '작업 과정': good.replace('첫 문단입니다.', '첫 문단이라는 것이 실무자 검수 의견입니다.', 1),
        '한다체': good.replace('첫 문단입니다.', '첫 문단이다.', 1),
        '한다체 출처': good.replace('설명합니다 [1].', '설명한다 [1].', 1),
        '해요체': good.replace('첫 문단입니다.', '첫 문단이에요.', 1),
        '한다체 목록': good.replace('- 항목 하나', '- 항목 하나를 둔다', 1),
        '한다체 그림': good.replace('회사 -> 대행사 : 수수료', '회사 -> 대행사 : 수수료를 준다', 1),
        '장 안내 없는 용어': good.replace('적습니다. (3장)', '적습니다.', 1),
        '엉뚱한 장 안내': good.replace('돈입니다. (5장)', '돈입니다. (5장, 6장)', 1),
        '관계 그림 없는 용어': good.replace('```flow\n제목: 낱말 사이의 관계\n낱말 -> 수수료 : 처방액에 수수료율을 곱함\n```\n\n', '', 1),
        '묶지 않은 용어': good.replace('- **수수료**', ''.join(f'- **낱말{i}**: 뜻입니다. (3장)\n' for i in range(GROUP_AFTER)) + '- **수수료**', 1),
        '긴 문장': good.replace('첫 문단입니다.', '첫 문단이며 제약사가 대행사와 계약을 맺어 병원과 의원을 찾아가 처방을 받는 영업을 맡기고 처방액에 수수료율을 곱한 돈을 매달 정산해 주는 구조를 처음부터 끝까지 설명합니다.', 1),
        '이음 많은 문장': good.replace('첫 문단입니다.', '첫 문단이고 회사가 맡기면 대행사가 찾아가고 의원이 처방해서 돈이 나옵니다.', 1),
        '긴 용어 정의': good.replace('뜻을 한 문장으로 적습니다.', '뜻을 한 문장으로 적되 이 낱말이 실무에서 어떤 자료로 확인되고 누가 그 자료를 만들며 언제 정산에 쓰이는지와 규제 당국이 그 자료를 어떤 법 조항으로 들여다보는지까지 모두 한 문장 안에 몰아서 적습니다.', 1),
        '긴 장 제목': good.replace(TITLES['5장. 원인과 결과'], '처방이 늘어날수록 대행사가 받는 수수료가 늘어나는 개념의 원인과 그 결과로 바뀌는 회사의 영업 구조', 1),
        '소개 전 번호 조건': good.replace(f'## {heading("1장. 생겨난 이유")}\n\n', f'## {heading("1장. 생겨난 이유")}\n\n셋째 조건이 빠지면 결과가 달라지는 이유를 설명합니다.\n\n셋째로, 처방이 늘어야 수수료가 생깁니다.\n\n', 1),
        'figure viewBox': good.replace('```split', '```figure\n<svg width="10"><rect class="box"/></svg>\n```\n\n```split', 1),
    }
    for name, text in bad.items():
        assert check(text), f'{name} 을 거절하지 않았다'
    latin = good.replace('- **수수료**', '- **EDI 자료**: 의원이 뽑은 처방 통계입니다. (5장)\n- **수수료**', 1).replace(
        TITLES['5장. 원인과 결과'], 'EDI 자료와 개념의 수수료', 1)
    assert check(latin) == [], check(latin)
    terms = [{'term': f'낱말{i}', 'why': '실무 핵심', 'source': 'https://example.com'} for i in range(MIN_ITEMS)]
    covered = good.replace('- **낱말**: 뜻을 한 문장으로 적습니다.', '- **낱말**: 뜻을 한 문장으로 적습니다. ' + ' '.join(t['term'] for t in terms))
    assert audit(covered, {'items': terms}) == [], audit(covered, {'items': terms})
    assert audit(good, {'items': terms}), '대조표 낱말이 빠졌는데 통과했다'
    assert audit(covered, {'items': terms[:3]}), '대조표가 너무 작은데 통과했다'
    assert audit(covered, {'items': terms[:-1] + [{'term': '낱말0', 'why': 'x'}]}), '출처 없는 항목이 통과했다'
    alias = [dict(t, term='없는말', aliases=[t['term']]) if i == 0 else t for i, t in enumerate(terms)]
    assert audit(covered, {'items': alias}) == [], '다른 표기로 나온 낱말을 못 찾았다'
    edi = [dict(terms[0], term='EDI')] + terms[1:]
    assert audit(covered.replace('뜻을 한 문장으로', '@media 규칙을 한 문장으로'), {'items': edi}), '다른 낱말 속 EDI 를 EDI 로 셌다'
    assert audit(covered.replace('뜻을 한 문장으로', 'EDI자료를 한 문장으로'), {'items': edi}) == [], '한글 조사가 붙은 EDI 를 못 찾았다'
    assert check(good.replace('첫 문단입니다.', '실적이 A 에게 잡힙니다.', 1)), '모호한 측정 동사가 통과했다'
    custom = good.replace('```split', '```figure\n제목: 직접 그린 그림\n<svg viewBox="0 0 10 10"><rect class="box" width="5" height="5"/></svg>\n```\n\n```split', 1)
    assert check(custom) == [], check(custom)
    assert '<figure class="ig custom"><figcaption>직접 그린 그림</figcaption><svg' in render(custom)
    page = render(good)
    assert page.count('<section') == len(CHAPTERS) and '{{' not in page and 'id="src-1"' in page
    assert 'class="ig flow"' in page and 'flex-basis:40.00%' in page and '합계 1,000만 원' in page and 'mermaid' not in page
    assert '<dl class="terms">' in page and '<sup><a href="#src-1">' in page
    skill = open(os.path.join(HERE, '..', 'SKILL.md')).read()
    listed = re.findall(r'^\| ([^|`]+?) \| `## ', skill, flags=re.M)
    assert listed == CHAPTERS, f'SKILL.md 의 차례 표가 CHAPTERS 와 다르다: {listed}'
    print('ok')


def main(argv):
    if argv == ['--self-test']:
        return self_test()
    if not ((argv[:1] == ['check'] and len(argv) in (2, 3)) or (argv[:1] == ['render'] and len(argv) == 4)):
        sys.exit(__doc__)
    text = open(argv[1]).read()
    errors = check(text)
    if len(argv) >= 3:
        errors += audit(text, json.load(open(argv[2])))
    if errors:
        print('\n'.join(errors))
        sys.exit(1)
    if argv[0] == 'check':
        print('OK')
        return
    out = argv[3]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    open(out, 'w').write(render(text))
    print(f'OK {out}')


if __name__ == '__main__':
    main(sys.argv[1:])
