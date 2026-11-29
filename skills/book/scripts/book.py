#!/usr/bin/env python3
"""책 원고(Markdown)를 검사하고 고정 템플릿 HTML 로 렌더한다.

사용: book.py check <원고.md> | book.py render <원고.md> <책.html> | book.py --self-test
"""
import html
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CHAPTERS = [
    '머리말',
    '용어',
    '1장. 생겨난 이유',
    '2장. 이미 아는 것과의 차이',
    '3장. 가장 작은 사례',
    '4장. 구성 요소와 관계',
    '5장. 원인과 결과',
    '6장. 조건이 바뀔 때',
    '7장. 실무에서의 무게',
    '8장. 옮겨 쓸 수 있는 원리',
    '9장. 아직 모르는 것',
    '출처',
]
PROSE_CHAPTERS = [c for c in CHAPTERS if c not in ('용어', '출처')]
BANNED = ['—', '결론적으로', '요약하면', '핵심은', '라고 할 수 있다', '중요한 점은', '다양한', '혁신적인',
          '떠올려 보자', '따라가 보자', '살펴보자', '알아보자', '눈여겨볼', '하나만 남긴다면', '<details']
METAPHORS = ['판이 ', '판을 ', '판도', '판에서', '틈에', '틈을', '무대', '지형', '길목', '열쇠', '그림자', '민낯',
             '속살', '쥔다', '쥐고', '쥐는', '선다.', '게임 체인저', '양날의 검']
MAX_SENTENCES = 4
SHORT = 12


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
    if titles != CHAPTERS:
        return errors + [f'차례가 다르다. 기대: {CHAPTERS} 실제: {titles}']
    reading = re.sub(r'```.*?```', '', text.split('\n## 출처')[0], flags=re.S)
    for i, line in enumerate(reading.splitlines(), 1):
        if '?' in line or '？' in line or re.search(r'[가-힣]까(\.|$|\s|\))', line):
            errors.append(f'질문을 쓰지 않는다(물음표): {line.strip()[:50]}')
        for word in BANNED:
            if word in line:
                errors.append(f'금지 표현 「{word.strip()}」: {line.strip()[:50]}')
        for word in METAPHORS:
            if word in line:
                errors.append(f'비유 낱말 「{word.strip()}」 대신 실제 이름이나 동사로 쓴다: {line.strip()[:50]}')
        if re.search(r', [가-힣]{1,4}다(\.|\s*\||$)', line):
            errors.append(f'쉼표로 끊은 압축 단정을 완결된 문장으로 쓴다: {line.strip()[:50]}')
    for title, content in sections:
        bs = blocks(content)
        if title == '용어':
            items = [l for k, b in bs for l in b]
            if not items or any(not re.match(r'- \*\*[^*]+\*\*: \S', l) for l in items):
                errors.append('용어: 모든 줄이 「- **낱말**: 정의」 꼴이어야 한다')
        if title == '출처' and not bs:
            errors.append('출처: 비어 있다. 바깥 자료가 없으면 「바깥 자료 없음」이라고 쓴다')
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


def inline(text):
    t = html.escape(text, quote=False)
    t = re.sub(r'`([^`]+)`', r'<code>\1</code>', t)
    t = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', t)
    t = re.sub(r'\[([^\]]+)\]\((https?://[^)\s]+)\)', r'<a href="\2" target="_blank" rel="noopener">\1</a>', t)
    t = re.sub(r'\[(\d+)\]', r'<sup><a href="#src-\1">[\1]</a></sup>', t)
    return t


def render_block(k, b):
    if k == 'code':
        lang = b[0][3:].strip()
        body = html.escape('\n'.join(b[1:-1]))
        return f'<pre class="mermaid">{body}</pre>' if lang == 'mermaid' else f'<pre><code>{body}</code></pre>'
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
        body = ''.join('<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in r) + '</tr>' for r in rows[1:])
        return f'<div class="table"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
    return f'<p>{inline(" ".join(l.strip() for l in b))}</p>'


def render(text):
    head, sections = split_sections(text)
    title = re.search(r'^# (.+)$', head, flags=re.M).group(1).strip()
    definition = ' '.join(l[2:].strip() for l in head.splitlines() if l.startswith('> '))
    toc, body = [], []
    for i, (t, content) in enumerate(sections):
        sid = 'src' if t == '출처' else f'ch-{i}'
        m = re.match(r'(\d+장)\. (.+)', t)
        label = f'<span class="no">{m.group(1)}</span>{html.escape(m.group(2))}' if m else html.escape(t)
        toc.append(f'<li><a href="#{sid}">{html.escape(t)}</a></li>')
        bs = blocks(content)
        if t == '용어':
            inner = '<dl class="terms">' + ''.join(
                f'<dt>{inline(m2.group(1))}</dt><dd>{inline(m2.group(2))}</dd>'
                for k, b in bs for l in b for m2 in [re.match(r'- \*\*([^*]+)\*\*: (.+)', l)] if m2) + '</dl>'
        elif t == '출처':
            items = [re.sub(r'^\d+\. ', '', l.strip()) for k, b in bs for l in b]
            inner = '<ol>' + ''.join(f'<li id="src-{n}">{inline(it)}</li>' for n, it in enumerate(items, 1)) + '</ol>'
        else:
            inner = '\n'.join(render_block(k, b) for k, b in bs)
        body.append(f'<section id="{sid}"><h2>{label}</h2>\n{inner}\n</section>')
    page = open(os.path.join(HERE, '..', 'assets', 'template.html')).read()
    return (page.replace('{{TITLE}}', html.escape(title)).replace('{{DEFINITION}}', inline(definition))
            .replace('{{TOC}}', ''.join(toc)).replace('{{BODY}}', '\n'.join(body)))


def sample():
    def chapter(c):
        if c == '용어':
            return '- **낱말**: 뜻을 한 문장으로 적는다.\n\n'
        if c == '출처':
            return '1. [자료](https://example.com)\n\n'
        return '이 장은 실제 사례를 들어 원리를 설명하는 첫 문단이다. 두 번째 문장은 앞 문장과 이어서 이유를 덧붙인다.\n\n- 항목 하나\n\n이어지는 문단은 조건이 달라질 때 결과가 어떻게 바뀌는지 설명한다 [1].\n\n'
    return '# 개념\n\n> 개념은 무엇인지 한 문장으로 정의한다.\n\n' + ''.join(f'## {c}\n\n{chapter(c)}' for c in CHAPTERS)


def self_test():
    good = sample()
    assert check(good) == [], check(good)
    bad = {
        '차례': good.replace('## 4장. 구성 요소와 관계', '## 4장. 구조'),
        '질문': good.replace('첫 문단이다.', '첫 문단일까?', 1),
        '물음표 없는 질문': good.replace('첫 문단이다.', '왜 이렇게 될까.', 1),
        '비유': good.replace('첫 문단이다.', '첫 문단이 이 틈에 선다.', 1),
        '압축': good.replace('- 항목 하나', '- 계약으로만, 약하다', 1),
        '단문': good.replace('이 장은 실제 사례를 들어 원리를 설명하는 첫 문단이다.', '판단은 쉽다. 값은 0 원이다.', 1),
        '긴 문단': good.replace('이유를 덧붙인다.', '이유를 덧붙인다. 셋째 문장이 이어진다. 넷째 문장이 이어진다. 다섯째 문장이 이어진다.', 1),
        '목록으로 열기': good.replace('## 1장. 생겨난 이유\n\n', '## 1장. 생겨난 이유\n\n- 목록\n\n', 1),
        '연출': good.replace('첫 문단이다.', '첫 문단을 따라가 보자.', 1),
        '용어 꼴': good.replace('- **낱말**: 뜻', '낱말은 뜻', 1),
    }
    for name, text in bad.items():
        assert check(text), f'{name} 을 거절하지 않았다'
    page = render(good)
    assert page.count('<section') == len(CHAPTERS) and '{{' not in page and 'id="src-1"' in page
    assert '<dl class="terms">' in page and '<sup><a href="#src-1">' in page
    skill = open(os.path.join(HERE, '..', 'SKILL.md')).read()
    listed = re.findall(r'^\| `## (.+?)` \|', skill, flags=re.M)
    assert listed == CHAPTERS, f'SKILL.md 의 차례 표가 CHAPTERS 와 다르다: {listed}'
    print('ok')


def main(argv):
    if argv == ['--self-test']:
        return self_test()
    if len(argv) < 2 or argv[0] not in ('check', 'render'):
        sys.exit(__doc__)
    text = open(argv[1]).read()
    errors = check(text)
    if errors:
        print('\n'.join(errors))
        sys.exit(1)
    if argv[0] == 'check':
        print('OK')
        return
    os.makedirs(os.path.dirname(os.path.abspath(argv[2])), exist_ok=True)
    open(argv[2], 'w').write(render(text))
    print(f'OK {argv[2]}')


if __name__ == '__main__':
    main(sys.argv[1:])
