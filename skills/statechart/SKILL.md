---
name: statechart
description: "TLA+ 모델을 TLC 로 검사하거나 Lean 4 증명을 풀어 Mermaid 로 그린다. TLA+ 는 규칙을 어기는 상태마다 가장 짧은 경로를, Lean 4 는 쉬운 말로 쓴 보조정리 그래프와 증명 나무, 증명되지 않은 틈, 실패하는 단계, 네이티브 계산, 직접 들인 공리를 보고한다. TLA+ 모델을 검사해 상태 차트로 그릴 때, 버그를 상태 사이 경로로 보여 줄 때, Lean 증명이 어떻게 서 있는지 그림으로 볼 때 쓴다. /dev:statechart"
disable-model-invocation: true
---

# 상태 차트

TLA+ 시스템이 상태 사이를 어떻게 오가는지, 또는 Lean 4 증명이 어떻게 서 있는지를 운영자의 말로 그린다. 운영자가 그 동작이나 증명이 맞는지 정한다.

## 돌리기

런처 `scripts/statechart` 는 POSIX 셸 스크립트다. Node 22.18~22.x, Node 23.6 이상, Bun 1.1.5 이상, Deno 2.0 이상 가운데 있는 것으로 `scripts/statechart.ts` 를 돌린다. Windows 에서는 `node --disable-warning=ExperimentalWarning <스킬 폴더>/scripts/statechart.ts` 로 돌린다(Node 22.18~22.x, 또는 23.6 이상). 첫 위치 인자가 TLA+ 와 Lean 4 가운데 어느 쪽인지 정한다. 두 쪽 모두 `--out DIR` 은 새 폴더거나 빈 폴더여야 한다.

### TLA+ 모델

저장소 밖 scratch 폴더에서 TLA+ 명세와 그 설정(config) 파일을 쓰고 돌린다.

```sh
<스킬 폴더>/scripts/statechart SPEC.tla [--config FILE] [--view FILE] [--out DIR]
```

첫 TLA+ 실행은 mise 로 TLC 와 Java 를 설치하므로 네트워크가 필요하다. `--tactics` 는 `.lean` 에만 쓰고, `.tla` 에 주면 종료 코드 2 로 끝난다.

mise 가 없으면 tla2tools.jar v1.7.4 를 `https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar` 에서 저장소 밖에 받고, sha256 이 `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88` 인지 확인한 뒤 `TLA2TOOLS=<jar 경로>` 를 주고 돌린다. `java` 가 PATH 에 없으면 `JAVA=<java 경로>`(Java 11 이상)도 준다.

### Lean 4 증명

Lean `v4.34.1` 에 고정된 `.lean` 파일이나 `lean-toolchain` 이 없는 홀로 선 `.lean` 파일에 돌린다.

```sh
<스킬 폴더>/scripts/statechart FILE.lean THEOREM [--view FILE] [--tactics] [--out DIR]
```

- `THEOREM` 은 선언의 전체 이름이나, `FILE.lean` 안에서 하나로 정해지는 점 붙은 뒷부분이다. unsafe 선언과 정리가 아닌 정의는 종료 코드 2 로 끝난다.
- 차트가 체크아웃에 섞이지 않게 `--out` 을 저장소 밖 scratch 폴더로 준다. `--out` 이 없으면 `FILE.lean` 옆 `<짧은 정리 이름>-proof` 에 쓴다.
- `--view FILE` 은 쉬운 말 view 모듈을 `lemmas.mmd` 와 `proof.mmd` 에 입힌다.
- `--tactics` 는 `proof.mmd` 상자 안에 Lean 전술 줄을 그대로 보인다.
- `--config` 는 TLA+ 명세에만 쓰고, `.lean` 에 주면 종료 코드 2 로 끝난다.
- 툴체인은 `LEAN_SYSROOT`, 패키지 루트에서 PATH 의 `lean` 과 `lake`, 고정된 `mise` 의 `http:lean` 설치(`v4.34.1`) 순으로 찾는다. 먼저 찾은 것으로 정하고, 그것이 `v4.34.1` 이 아니면 다음 후보로 넘어가지 않고 종료 코드 2 로 끝난다. 그때는 `LEAN_SYSROOT` 에 `v4.34.1` 툴체인 폴더를 준다(elan 이면 `~/.elan/toolchains/leanprover--lean4---v4.34.1`). 파일의 `lean-toolchain` 이 다른 판에 고정돼 있어도 종료 코드 2 다.
- Lake 패키지에 돌리면 그 자리에서 `lake setup-file` 을 부른다. 이것이 gitignore 된 `.lake/` 폴더를 쓰고, 패키지에 `lake-manifest.json` 이 없으면 만들 수 있다. `.lake/` 가 체크아웃에 남지 않게 Lake 패키지를 먼저 임시 폴더로 복사한다.

## TLA+ 작업

### 명세 쓰기

- 운영자가 동의한 규칙은 모두 `INVARIANT` 로 쓴다. 규칙은 화면, 결과, 저장된 값, 메시지를 검사할 수 있다. 규칙에 필요한 변수는 더하고, 규칙이 성립하게 하려고 규칙을 약하게 만들지 않는다.
- `Next` 는 동작들의 논리합으로 쓴다(`YouPressPlay \/ YouPressStop`). 그렇지 않으면 TLC 가 모든 단계를 `Next` 라고 부른다.
- 나가는 단계가 없는 상태는 올바른 끝 상태여도 `NoDeadlock` 을 어긴다. `INVARIANT` 나 `PROPERTY` 가 이미 `NoDeadlock` 이라는 이름을 쓰면 그 규칙은 `CHECK_DEADLOCK` 이다. 끝 상태에서만 참이고 아무것도 바꾸지 않는 동작을 `Next` 에 더하고(`Done == phase \in {"paid", "failed"} /\ UNCHANGED vars`), `step()` 에서 이름표를 준다.

### TLA+ 차트 고르기

운영자의 상태 이름표, 화살표 이름표, 단계(phase), 색, 제목은 `--view FILE` 모듈에 담는다. 그 모듈이 내보내는 `state(vars)` 의 값이 차트의 모양을 정한다.

- 문자열이면 평평한 차트: `export const state = (v) => (v.paid ? "Paid" : "Paying");`
- 배열이면 부모 상태가 있는 차트: `export const state = (v) => v.main.split(".");`
- 객체면 키마다 병렬 영역(region) 하나: `export const state = (v) => ({ Playback: v.playback, Volume: v.volume });`

상태에는 운영자가 보거나 신경 쓰는 것으로 이름표를 단다(「Paying」, 「Lease held, write pending」). 변수 이름은 넣지 않는다. `vars` 안에서 TLA+ 시퀀스는 키가 1부터 시작하는 객체라 `v.pc[1]` 이 `pc[1]` 이다. 집합은 배열이다.

`step(action, from, to)` 를 내보내면 TLC 의 동작 이름과 단계 전후의 `vars` 로 화살표 이름표를 단다. 운영자가 그 일이 일어나는 것을 보는 대로 쓴다(「you press play」, 「the connect fails」). 코드나 TLA+ 동작의 이름을 쓰지 않는다. 차트에서 같은 전이를 만드는 두 동작은 같은 이름표를 줘 화살표 하나를 함께 쓰게 한다.

조건이 있어야 일어나는 단계면 이름표 끝에 그 조건을 운영자의 말로 대괄호 안에 쓴다(`you press play [while the file loads]`). 영역 차트에서는 다른 영역에 걸린 조건을 대괄호로 쓰지 않는다. 명령이 그 조건을 그 영역 이름표의 말로 알아서 붙이고(`[when Offline]`), 직접 쓴 대괄호가 그것을 덮어 한 상태에서 나가는 두 화살표가 같아 보일 수 있다. 어떤 이름표에도 보이지 않는 값이 단계의 도착지를 정하면 이름표에 그 결과를 쓴다(「the roster read fails」).

view 는 다음 셋도 내보낼 수 있다.

- `group(vars)` 는 단계(phase) 이름을 돌려준다. 차트 상태 하나 뒤의 모델 상태들이 서로 다른 group 이면 그 상태는 색이 없다.
- `colors` 는 group 이름마다 `blue`, `orange`, `purple`, `yellow`, `teal`, `tan`, `pink` 가운데 하나를 준다.
- `title` 은 차트 맨 위 제목이다.

`state()`, `group()`, `step()` 은 인자에만 의존하게 한다. 명령은 모델 상태마다 `state()` 와 `group()` 을 많아야 한 번, 단계마다 `step()` 을 많아야 한 번 부르고, 그 답을 차트와 `report.md` 에 함께 쓴다.

차트는 같은 이름표 안에 머무는 단계를 그리지 않는다. 운영자가 그런 단계를 봐야 하면 이름표를 나눈다.

화살표는 20개 이하를 목표로 한다. 먼저 `state()` 이름표를 거칠게 한다. 같게 동작하는 값은 합치고, 운영자에게 필요 없는 세부(돌아와도 아무것도 바꾸지 않는 진행 중인 호출 같은 것)는 뺀다. 버그 경로의 상태와 표시(mark)는 모두 남긴다. `breaks` 상태를 `mayBreak` 로 바꾸거나 서로 다른 규칙을 어기는 상태를 합치지 않는다. 그래도 붐비면 필요 없는 단계(모든 상태에 있는 초기화, 다른 화살표를 되풀이하는 화살표)는 `step()` 에서 `null` 을 돌려준다. 단계를 숨길 때 네 가지를 지킨다.

- 차트의 모든 상태가 시작 상태에서 화살표로 닿을 수 있게 둔다.
- 모델에서 나가는 단계가 있는 차트 상태마다 나가는 화살표를 하나 이상 남긴다.
- 화살표 하나 뒤의 단계는 전부 숨기거나 하나도 숨기지 않는다. 일부만 숨기면 그 조건이 좁아진다.
- 숨긴 단계를 넘길 때 적는다.

### TLA+ 보고서 읽기

- 상태 뒤의 모델 상태가 모두 규칙을 어기면 `breaks`, 일부만 어기면 `mayBreak` 를 받는다. Legend 는 표시마다 깨진 규칙을 대고, 규칙 여럿을 한 표시에 함께 댄다. 그러니 넘길 때 어느 상태가 어느 규칙을 어기는지 말한다. 영역 차트에서는 한 상태를 포함하는 영역 상태 조합이 모두 규칙을 어길 수 있을 때 그 상태가 표시를 받는다. 어떤 조합이 규칙을 어길 수 있는데 그 조합의 어느 상태에도 표시가 없으면 그 조합의 상태마다 표시를 받는다.
- TLC 는 깨진 상태를 지나서도 탐색한다. 그래서 차트에 버그 뒤의 상태가 나오고, 상태 수에 한계가 없는 모델은 끝없이 돌 수 있다. 상수를 작게 두거나 `CONSTRAINT` 를 더한다.
- `VIEW` 나 `SYMMETRY` 가 있으면 TLC 는 같다고 보는 상태들을 대표 상태 하나로 접는다. 화살표가 단계가 실제로 닿은 상태가 아니라 그 대표로 갈 수 있고, 그럴 때 `report.md` 가 그렇다고 적는다.
- TLC 는 `CONSTRAINT` 나 `ACTION_CONSTRAINT` 를 넘은 상태에서 규칙을 검사하지만, 그 상태를 탐색하지도 교착(deadlock)을 검사하지도 않는다. 차트는 가장 짧은 버그 경로가 그런 상태에서 끝날 때만 그 상태를 그리고, `report.md` 가 그 경로를 준다. TLC 는 `ACTION_CONSTRAINT` 가 빼는 단계 뒤에서도 규칙을 검사한다. 다른 길로 다음 상태에 닿을 때도 그렇다. 차트는 가장 짧은 버그 경로가 그런 단계로 끝날 때만 그 단계를 그린다.
- 명령은 적힌 그대로의 설정으로 워커 하나로 TLC 를 돌린다. 규칙이 깨지면 그 규칙을 빼고 깨지는 규칙이 없을 때까지 다시 돌린다. 첫 깨짐 뒤의 실행은 서로 다른 상태 100,000개에서 멈춘다. 다시 돌린 실행이 그 한계에 닿거나 오류로 멈추면 `report.md` 가 검사하지 못한 규칙을 「Rules not checked」 아래에 늘어놓고 차트는 그 규칙을 표시하지 않는다. 그 규칙은 성립할 수도 깨질 수도 있다. 검사하려면 깨지는 규칙을 설정에서 빼거나 모델을 줄인다. 한계를 거는 모듈이 TLC 의 변수 순서를 바꾸므로, `PROPERTY` 를 다시 돌리면 다른 반례가 나올 수 있다.
- `tlc.out` 은 적힌 그대로의 설정으로 TLC 가 찍은 것이다. 차트가 깨진 규칙의 버그 경로를 보이지 않으면 `tlc-RULE.out` 이 그 규칙을 찾은 실행의 출력이다. Java 가 `-XX:+UseParallelGC` 로 돌고 TLC 가 첫 경고를 되풀이하면, TLC 가 `-tool` 출력에서 두 번째 사본을 빼므로 `tlc.out` 에는 그 경고가 한 번만 나온다.

## Lean 4 작업

한 번 실행에 `FILE.lean` 을 한 번 풀고(elaborate) `--out` 에 파일을 많아야 넷 쓴다.

- `lemmas.mmd` 는 정리의 의존 관계 `flowchart TD` 다. 노드는 많아야 60개다. 보조정리마다 docstring 요약(낱말이나 구 경계에서 자른 것)을 짧은 이름 위에 먼저 쓰고, Legend 에 `Arrows mean uses` 를 적는다. 실선은 컴파일러가 만든 보조 선언만 건너는 의존이다. 점선 `via def` 는 사용자 정의, opaque, inductive 를 건너는 의존이다. 굵은 선은 증명되지 않은 가장 짧은 경로다.
- `proof.mmd` 는 정리에 전술 단계가 있을 때 쓰는 증명 나무 `flowchart TD` 다. 블록은 많아야 40개다. 상자는 타입과 바인더 머리말을 빼고, 중첩된 갈래에서 되풀이되는 부모 접두사(`mp.` 같은 것)를 지운다. Lean 의 표준 case 태그 `mp`, `mpr`, `inl`, `inr`, `zero`, `succ`, `nil`, `cons`, `true`, `false` 는 쉬운 말로 옮긴다. `--tactics` 가 없으면 상자는 전술 스크립트를 빼고 주장, 새 지역 가정, 부른 보조정리, 결과를 보인다. 결과는 `Proven`, `Unproven gap (sorry)`, `Failing step`, `Open goal`, `Depends on unproven gap` 가운데 하나다.
- `report.md` 는 감사 판정, 증명되지 않은 가장 짧은 경로, 공리 전체 목록, 블록마다 자르지 않은 가정·목표·전술 스크립트, 보조정리 명제, 대상 정리로 범위를 좁힌 Lean 진단을 적는다.
- `facts.json` 은 `scripts/lean/Extract.lean` 이 쓰는 `format: 1` JSON 이다.

### Lean 4 view 쓰기

쉬운 말 제목, 주장 요약, group 이름, 갈래 설명은 `--view FILE` 모듈에 담는다.

- `title` 은 문자열이거나 `{ lemmas?: string, proof?: string }` 다.
- `lemma(info)` 는 쉬운 말 문자열, `{ label, group?, hide? }`, 깨끗한 보조 보조정리를 숨기는 `null`, `undefined` 가운데 하나를 돌려준다.
- `group(info)` 는 모듈 이름 대신 쓸 쉬운 말 subgraph 제목, `null`, `undefined` 가운데 하나를 돌려준다.
- `branch(info)` 는 증명 나무 노드의 쉬운 말 문자열이나 `{ label, detail? }` 를 돌려준다. `info` 에는 `"root"`, `"root.0"` 같은 고정된 `id` 와 `goal`, `newHyps`, `tactics`, `lemmas`, `status`, `caseTag`, `rawCaseTag`, `depth`, `isRoot`, `isLeaf`, `times` 가 든다. `times > 1` 이 목표가 다른 갈래들을 접으면 `info.goal` 은 `""` 이고 `info.newHyps` 는 비어 있다.
- `caseLabel(tag, info)` 는 갈라지는 갈래의 쉬운 말 화살표 이름표나 `undefined` 를 돌려준다.

컴파일러가 건전성 규칙 셋을 강제한다.

- view 는 대상 정리, `sorry` 나 실패하는 단계가 있는 노드, 직접 들인 공리, 네이티브 계산 노드, 증명되지 않은 틈이나 공리에 기대는 보조정리를 숨길 수 없다. 숨기려 하면 종료 코드 2 로 끝난다.
- view 는 신뢰 등급을 바꾸거나 증명되지 않은 갈래를 초록으로 만들 수 없다. 상태 클래스, 빨강·주황 모양, 굵은 선, 신뢰 배지는 언제나 Lean 사실에서 온다.
- view 가 깨끗한 보조 보조정리를 숨기면 컴파일러가 그것을 건너는 의존 선을 이어 주고, `checkAxioms` 가 `Lean.collectAxioms` 와 계속 맞게 공리를 모두 지키고, 숨긴 수를 차트 Legend 와 `report.md` 에 적는다.

### 종료 코드와 신뢰 경계

- `0` 은 많아야 `propext`, `Classical.choice`, `Quot.sound` 만 쓰는 닫힌 증명이다.
- `1` 은 감사에 걸린 것이다. `sorry`, 대상 정리의 실패하는 단계, 열린 목표, `native_decide` 나 `Lean.ofReduceBool` 같은 검사되지 않은 네이티브 코드, 직접 들인 공리가 그렇다.
- `2` 는 잘못된 인자, 잘못된 `--view` 내보내기나 건전성 위반, 지원하지 않는 Lean 고정, `module` 머리말 파일, 없거나 모호한 정리, `checkAxioms` 나 `checkTree` 불변식 실패다.
- `130` 이나 `143` 은 `SIGINT` 나 `SIGTERM` 이 실행을 멈추고 워커 프로세스 그룹을 죽였으며 아무것도 쓰지 않았다는 뜻이다.

전술을 뽑으려고 패키지 코드를 풀어 돌리므로, Lean 차트는 증명을 설명할 뿐 따로 도는 빌드나 공리 검증 관문을 대신하지 않는다. 풀 때 그 파일의 `#eval` 같은 코드가 운영자의 권한으로 돈다. 믿지 못하는 `.lean` 파일은 돌리기 전에 읽는다.

## 차트 보이기

TLA+ 는 `chart.mmd` 를, Lean 4 는 `lemmas.mmd` 를 먼저 보이고 `proof.mmd` 는 더 파고들 때 보인다. 모두 `mermaid` 코드 블록으로 보인다.

TLA+ 차트의 예산은 상태 500개다. 적힌 그대로의 설정에서 TLC 가 센 수로 잰다. 그보다 많으면 버그 경로만 그리고, 깨지는 규칙이 없으면 `chart.mmd` 를 쓰지 않는다. 그래도 규칙은 모두 검사하고, `report.md` 가 상태 수와 각 버그 경로를 준다. 그래프 전체를 보려면 모델을 줄인다.

운영자가 그림을 원하거나 차트가 글로 읽기에 너무 크면 `references/render.md` 대로 Pele 로 그린다. 운영자가 원하지 않는 한 다른 렌더러를 쓰지 않는다.

## 넘기기

운영자에게 차트마다 그 Mermaid 글과, 새 `--out` 폴더로 파일을 다시 만드는 명령을 준다.

- TLA+ 는 버그마다 한 줄씩 규칙, 그 규칙에 대한 운영자의 문장, `report.md` 가 번호를 매긴 경로를 쓴다. 모델이 무엇을 빼는지와 `--view` 가 숨긴 단계를 말한다.
- Lean 4 는 쉬운 말 보조정리 차트 `lemmas.mmd` 를 먼저 주고 `proof.mmd` 는 더 파고들 거리로 붙인다. `report.md` 의 증명되지 않은 경로마다와 종료 판정을 적고, `--view` 가 숨긴 보조 보조정리를 말한다.

TLA+ 모델이 코드를 설명하는 것이면 각 버그 경로를 실제 코드에 대고 다시 돌린다. 시험으로든 실제 재현으로든, 동작 하나에 한 걸음씩. 버그가 일어나지 않으면 그렇지 않다는 것을 보일 때까지 모델이 틀렸다고 본다.
