#!/usr/bin/env bash
# GitHub 저장소 PR 의 As is / To be 스크린샷·영상을 origin 의 고아 브랜치 pr-assets 에 올리고
# PR 본문에 붙일 마크다운 표를 찍는다. 작업 트리, 인덱스, 로컬 브랜치는 건드리지 않는다.
# 파일은 pr-assets 의 <폴더>/ 아래에 놓이고, 링크는 커밋 SHA 로 고정돼 나중에
# 덮어써도 PR 의 그림이 바뀌지 않는다. pr-assets 는 앞으로만 자란다.
#
# 사용법: pr-evidence.sh [-d <폴더>] <as-is 파일> <to-be 파일> [<as-is> <to-be> ...]
#   두 개씩 짝으로 받아 짝마다 표의 한 줄로 찍는다.
#   -d 를 안 주면 지금 브랜치 이름을 폴더로 쓴다. detached HEAD 나 검증자
#   워크트리에서는 -d pr-<번호> 를 준다.
#   png, jpg, gif, webp 는 본문에 그림으로, mp4, mov, webm 은 링크로 보인다. 그 밖의
#   파일(테스트 로그 같은 것)은 증거가 아니라서 받지 않는다.
#   폴더는 한 겹이다. 이름의 / 는 - 로 펴고, 영문, 숫자, . _ - 밖의 글자도 링크가
#   깨지지 않게 - 로 바꾼 뒤 원래 이름의 짧은 해시를 붙여 다른 이름과 겹치지 않게 한다.
#   파일 하나는 100MB 미만이어야 한다(GitHub 의 한도).
set -euo pipefail

usage() { sed -n '2,/^set -euo/p' "$0" | sed '$d; s/^# \{0,1\}//' >&2; exit 2; }
die() { echo "error: $*" >&2; exit 2; }

dir=""
if [ "${1:-}" = "-d" ]; then
	[ $# -ge 2 ] || usage
	dir="$2"
	shift 2
fi
[ $# -ge 2 ] && [ $(($# % 2)) -eq 0 ] || usage
for f in "$@"; do
	[ -f "$f" ] && [ -s "$f" ] || die "비었거나 없는 파일: $f"
	case "$(printf '%s' "$f" | tr '[:upper:]' '[:lower:]')" in
	*.png|*.jpg|*.jpeg|*.gif|*.webp|*.mp4|*.mov|*.webm) ;;
	*) die "스크린샷이나 영상이 아니다: $f" ;;
	esac
	[ "$(wc -c < "$f")" -lt 100000000 ] || die "100MB 를 넘는 파일: $f"
done

branch=pr-assets
if [ -z "$dir" ]; then
	dir=$(git symbolic-ref -q --short HEAD) || die "detached HEAD 다. -d pr-<번호> 로 폴더를 준다"
fi
safe=$(printf '%s' "$dir" | tr '/' '-' | tr -c 'A-Za-z0-9._-' '-')
if [ "$safe" != "$dir" ]; then
	dir="$safe-$(printf '%s' "$dir" | git hash-object --stdin | cut -c1-7)"
fi
case "$dir" in
''|.|..) die "폴더 이름으로 쓸 수 없다: $dir" ;;
esac
repo=$(gh repo view "$(git remote get-url origin)" --json url -q .url 2>/dev/null) ||
	die "gh 가 origin($(git remote get-url origin))을 GitHub 저장소로 풀지 못했다. GitHub 이 아니면 그 PR 도구가 첨부하는 방법으로 올린다"
ref=refs/$branch  # 로컬 브랜치가 아닌 숨은 ref 라 지금 브랜치와 겹치지 않는다

# 작성자 정보가 없는 곳(CI, 새 워크트리)에서도 증거 커밋을 만들 수 있게 한다.
if ! git var GIT_COMMITTER_IDENT >/dev/null 2>&1; then
	export GIT_AUTHOR_NAME=pr-evidence GIT_AUTHOR_EMAIL=pr-evidence@localhost
	export GIT_COMMITTER_NAME=pr-evidence GIT_COMMITTER_EMAIL=pr-evidence@localhost
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export GIT_INDEX_FILE="$tmp/index"

names=()
n=0
for f in "$@"; do
	side=as-is; [ $((n % 2)) -eq 1 ] && side=to-be
	ext=$(printf '%s' "${f##*.}" | tr '[:upper:]' '[:lower:]')
	names+=("$((n / 2 + 1))-$side.$ext")
	n=$((n + 1))
done

# 다른 실행이 먼저 밀면 push 가 거절된다. 원격을 다시 받아 그 위에 쌓아 세 번까지 해 본다.
# 로컬 ref 는 이 스크립트가 받거나 민 커밋만 가리키고 원격은 앞으로만 자라서 fetch 에 + 가 필요 없다.
for try in 1 2 3; do
	rc=0
	git ls-remote --exit-code -q origin "refs/heads/$branch" >/dev/null || rc=$?
	[ "$rc" -eq 0 ] || [ "$rc" -eq 2 ] || die "origin 에 닿지 못했다"
	if [ "$rc" -eq 2 ]; then
		git update-ref -d "$ref" 2>/dev/null || true  # 원격에서 지운 브랜치의 옛 기록을 되살리지 않는다
	else
		git fetch -q origin "refs/heads/$branch:$ref" ||
			die "원격 $branch 를 받지 못했다. 네트워크와 인증을 보고, 원격이 되감겼으면 git update-ref -d $ref 뒤 다시 돌린다"
	fi
	parent=$(git rev-parse -q --verify "$ref" || true)
	if [ -n "$parent" ]; then git read-tree "$ref"; else git read-tree --empty; fi
	git rm -r -q --cached --ignore-unmatch -- ":(top)$dir"  # 같은 폴더에 다시 올리면 낡은 파일을 비운다
	i=0
	for f in "$@"; do
		blob=$(git hash-object -w "$f")
		git update-index --add --cacheinfo "100644,$blob,$dir/${names[i]}"
		i=$((i + 1))
	done
	commit=$(git commit-tree "$(git write-tree)" ${parent:+-p "$parent"} -m "evidence: $dir")
	if LC_ALL=C git push -q origin "$commit:refs/heads/$branch" 2>"$tmp/push.err"; then
		git update-ref "$ref" "$commit"
		break
	fi
	# 다른 실행이 먼저 민 경합만 다시 해 본다. 권한 같은 영구 실패는 바로 멈춘다.
	if [ "$try" -eq 3 ] || ! grep -qE 'non-fast-forward|fetch first' "$tmp/push.err"; then
		cat "$tmp/push.err" >&2
		die "pr-assets 에 push 하지 못했다"
	fi
	sleep "$try"
done

cell() {
	local url="$repo/blob/$commit/$dir/$1?raw=true"
	case "$1" in
	*.png|*.jpg|*.jpeg|*.gif|*.webp) printf '<img src="%s" width="400">' "$url" ;;
	*) printf '[%s](%s)' "$1" "$url" ;;
	esac
}
echo '| As is | To be |'
echo '|---|---|'
for ((i = 0; i < ${#names[@]}; i += 2)); do
	echo "| $(cell "${names[i]}") | $(cell "${names[i+1]}") |"
done
