# PR 열기

다른 모든 플레이북의 끝에서 부른다.

trunk 에서 딴 git 워크트리에서 일하고, 관계없는 작업을 섞지 않는다. 홀로 착지할 수 있는 작은 커밋으로 rebase 한다. 커밋 전에 diff 에 `/dev:deslop` 을 돌린다.

제목은 `type(scope): subject` 다. 변경을 실어 나르는 실제 심볼이 있으면 그 이름을 쓴다. 본문은 40줄 안의 1분 브리핑이다. 아래 `##` 제목을 이 순서로 쓰고 빈 것은 뺀다. `## Why`, `## What changed`, `## Scope`, `## Tradeoffs`(리뷰어가 안 적으면 물어볼 버린 대안만), `## Blast Radius`, `## Verification`.

`## Verification` 에는 실제 사용자 환경에서 변경을 돌려 찍은 As is / To be 를 반드시 단다. 같은 화면, 같은 조작, 같은 입력으로 base 에서 한 번(As is), head 에서 한 번(To be) 찍고, 짝마다 무엇을 했고 무엇이 달라졌는지 한 줄을 붙인다. 화면이 바뀌면 `/dev:control-ui` 로 스크린샷을, 흐름이나 타이밍이 바뀌면 영상이나 GIF 를 찍는다. 화면이 없는 CLI, 라이브러리, 스킬이면 사용자가 실제로 치는 명령이나 부르는 호출과 그 출력을 `/dev:control-cli` 로 찍는다. 문서만 바꾸면 사용자가 읽는 렌더된 문서를, 설정이나 에이전트 지침을 바꾸면 그것이 바꾸는 동작(같은 일을 시킨 결과)을 찍는다. 테스트 러너, CI, lint, 타입 검사의 통과 화면은 증거가 아니다. 사용자가 보는 것이 아니기 때문이다. 사용자에게 보이는 것이 바뀌지 않는 리팩터링도 같은 조작의 As is 와 To be 가 같다는 것을 찍는다. 파일은 `../scripts/pr-evidence.sh <as-is> <to-be> ...` 로 올리고 찍힌 표를 그대로 붙인다. 찍지 못했으면 PR 을 열지 않고, 무엇이 막았는지 보고한다.

후속은 base 브랜치로 쌓는다. PR 은 ready 로 연다. `gh pr create` 를 `--draft` 없이 쓰거나, Origin CLI 가 저장소를 풀면 `origin pr create --status open` 을 쓴다. PR 을 열었다고 babysit 을 시작하지 않는다.
