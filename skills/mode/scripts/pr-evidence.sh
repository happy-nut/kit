#!/usr/bin/env bash
# PR 의 As is / To be 스크린샷·영상을 저장소의 고아 브랜치 pr-evidence 에 올리고
# PR 본문에 붙일 마크다운 표를 찍는다. 작업 트리와 지금 브랜치는 건드리지 않는다.
# 파일은 pr-evidence 브랜치의 <지금 브랜치 이름>/ 아래에 놓이고, 링크는 커밋 SHA 로
# 고정돼 나중에 덮어써도 PR 의 그림이 바뀌지 않는다.
#
# 사용법: pr-evidence.sh <as-is 파일> <to-be 파일> [<as-is 파일> <to-be 파일> ...]
#   두 개씩 짝으로 받아 짝마다 표의 한 줄로 찍는다.
#   png, jpg, gif, webp 는 본문에 그림으로 보이고, mp4·mov 는 링크로 보인다.
set -euo pipefail

if [ $# -lt 2 ] || [ $(($# % 2)) -ne 0 ]; then
	sed -n '2,/^set -euo/p' "$0" | sed '$d; s/^# \{0,1\}//' >&2
	exit 2
fi
for f in "$@"; do
	[ -s "$f" ] || { echo "error: 비었거나 없는 파일: $f" >&2; exit 2; }
done

repo=$(gh repo view --json nameWithOwner -q .nameWithOwner)
dir=$(git rev-parse --abbrev-ref HEAD)
ref=refs/heads/pr-evidence
git fetch -q origin "+pr-evidence:$ref" 2>/dev/null || true

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export GIT_INDEX_FILE="$tmp/index"
parent=$(git rev-parse -q --verify "$ref" || true)
if [ -n "$parent" ]; then git read-tree "$ref"; else git read-tree --empty; fi

names=()
n=0
for f in "$@"; do
	side=as-is; [ $((n % 2)) -eq 1 ] && side=to-be
	name="$((n / 2 + 1))-$side.${f##*.}"
	n=$((n + 1))
	blob=$(git hash-object -w "$f")
	git update-index --add --cacheinfo "100644,$blob,$dir/$name"
	names+=("$name")
done
tree=$(git write-tree)
commit=$(git commit-tree "$tree" ${parent:+-p "$parent"} -m "evidence: $dir")
git push -q origin "$commit:$ref"
git update-ref "$ref" "$commit"

cell() {
	local url="https://github.com/$repo/blob/$commit/$dir/$1?raw=true"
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
