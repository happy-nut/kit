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
        if title == '확인 문제' and '<details>' not in content:
            errors.append('확인 문제: 답을 <details> 로 접은 문제가 하나 이상 있어야 한다')
        if title == '출처' and not lines:
            errors.append('출처: 비어 있다. 바깥 자료가 없으면 「바깥 자료 없음」이라고 쓴다')
    return errors


def self_test():
    good = '# X\n\n> X 는 Y 다.\n\n' + ''.join(
        f'## {c}\n\n' + ('> 질문: 왜?\n\n본문.\n\n' if c in NUMBERED else '<details><summary>Q</summary>A</details>\n\n' if c == '확인 문제' else '본문.\n\n')
        for c in CHAPTERS)
    assert check(good) == [], check(good)
    assert check(good.replace('## 4장. 뼈대', '## 4장. 구조'))
    assert check(good.replace('> 질문: 왜?\n\n본문.\n\n## 2장', '본문.\n\n## 2장', 1))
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
