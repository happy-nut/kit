#!/usr/bin/env python3
"""책 Markdown 이 고정 차례를 따르는지 본다. 사용: check_book.py <책.md> | --self-test"""
import os
import re
import sys

CHAPTERS = [
    '머리말',
    '1장. 왜 있어야 하나',
    '2장. 아는 것과 무엇이 다른가',
    '3장. 가장 작은 모델',
    '4장. 뼈대',
    '5장. 왜 그렇게 움직이나',
    '6장. 조건을 바꾸면',
    '7장. 실무에서 중요한가',
    '8장. 남는 원리',
    '확인 문제',
    '출처',
]
NUMBERED = [c for c in CHAPTERS if '장.' in c]
BANNED = ['—', '결론적으로', '요약하면', '핵심은', '살펴보자', '알아보자', '라고 할 수 있다', '중요한 점은', '다양한', '혁신적인']
MAX_SENTENCES = 4


def blocks(content):
    out, cur, fence = [], [], False
    for line in content.splitlines():
        if line.startswith('```'):
            fence = not fence
        if not fence and not line.strip() and cur:
            out.append(cur)
            cur = []
        elif line.strip() or fence:
            cur.append(line)
    if cur:
        out.append(cur)
    return [(kind(b), '\n'.join(b)) for b in out]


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
    if first.startswith('<'):
        return 'html'
    if first.startswith('#'):
        return 'heading'
    return 'prose'


def sentences(text):
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)
    return len(re.findall(r'[.?!](?=\s|$)', text))


def sections(text):
    parts = re.split(r'^## (.+)$', text, flags=re.M)
    return parts[0], list(zip(parts[1::2], parts[2::2]))


def check(text):
    errors = []
    head, body = sections(text)
    titles = [t.strip() for t, _ in body]
    if len(re.findall(r'^# \S', head, flags=re.M)) != 1:
        errors.append('맨 위에 # 제목이 하나 있어야 한다')
    if not re.search(r'^> \S', head, flags=re.M):
        errors.append('제목 아래에 > 로 시작하는 한 문장 정의가 있어야 한다')
    if titles != CHAPTERS:
        errors.append(f'차례가 다르다. 기대: {CHAPTERS} 실제: {titles}')
        return errors
    for title, content in body:
        lines = [l for l in content.strip().splitlines() if l.strip()]
        if title in NUMBERED and (not lines or not lines[0].startswith('> 질문: ')):
            errors.append(f'{title}: 첫 줄이 「> 질문: 」이어야 한다')
        if title in NUMBERED and len(lines) < 2:
            errors.append(f'{title}: 질문 뒤에 본문이 없다')
        if title in NUMBERED or title == '머리말':
            bs = blocks(content)
            body_blocks = bs[1:] if title in NUMBERED else bs
            if not body_blocks or body_blocks[0][0] != 'prose':
                errors.append(f'{title}: 질문 다음 첫 블록이 문단이어야 한다(목록·표·그림으로 열지 않는다)')
            prose = [t for k, t in body_blocks if k == 'prose']
            lists = [t for k, t in body_blocks if k in ('list', 'table')]
            if len(prose) <= len(lists):
                errors.append(f'{title}: 문단({len(prose)})이 목록·표({len(lists)})보다 많아야 한다')
            for t in prose:
                if sentences(t) > MAX_SENTENCES:
                    errors.append(f'{title}: 문단이 {sentences(t)}문장이다. {MAX_SENTENCES}문장 안으로 나눈다: {t[:40]}')
        if title == '확인 문제' and '<details>' not in content:
            errors.append('확인 문제: 답을 <details> 로 접은 문제가 하나 이상 있어야 한다')
        if title == '출처' and not lines:
            errors.append('출처: 비어 있다. 바깥 자료가 없으면 「바깥 자료 없음」이라고 쓴다')
    reading = text.split('\n## 출처')[0]
    for word in BANNED:
        if word in reading:
            errors.append(f'금지 표현 「{word}」')
    return errors


def self_test():
    good = '# X\n\n> X 는 Y 다.\n\n' + ''.join(
        f'## {c}\n\n' + ('> 질문: 왜?\n\n본문이다. 둘째 문장이다.\n\n- 항목\n\n이어지는 문단이다.\n\n' if c in NUMBERED else '<details><summary>Q</summary>A</details>\n\n' if c == '확인 문제' else '본문.\n\n')
        for c in CHAPTERS)
    assert check(good) == [], check(good)
    assert check(good.replace('## 4장. 뼈대', '## 4장. 구조'))
    assert check(good.replace('> 질문: 왜?\n\n본문이다.', '본문이다.', 1))
    assert check(good.replace('본문이다. 둘째 문장이다.', '하나. 둘. 셋. 넷. 다섯.', 1))
    assert check(good.replace('> 질문: 왜?\n\n본문이다.', '> 질문: 왜?\n\n- 목록으로 연다\n\n본문이다.', 1))
    assert check(good.replace('이어지는 문단이다.', '결론적으로 이어진다.', 1))
    assert check(good.replace('이어지는 문단이다.\n\n', '', 1))
    assert check(good.replace('<details>', ''))
    assert check(good.replace('> X 는 Y 다.\n', ''))
    skill = open(os.path.join(os.path.dirname(__file__), '..', 'SKILL.md')).read()
    listed = re.findall(r'^\| `## (.+?)` \|', skill, flags=re.M)
    assert listed == CHAPTERS, f'SKILL.md 의 차례 표가 CHAPTERS 와 다르다: {listed}'
    print('ok')


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        self_test()
        sys.exit(0)
    errs = check(open(sys.argv[1]).read())
    print('\n'.join(errs) if errs else 'OK 고정 차례를 따른다')
    sys.exit(1 if errs else 0)
