# MCP Contract Review

[English](README.md) · 한국어

MCP(Model Context Protocol) 서버를 업데이트할 때 기존 클라이언트가 계속 같은 요청을 보내고 같은 형식으로 응답을 읽을 수 있는지 검사합니다. 두 버전의 도구 목록을 비교해 변경된 JSON 경로와 판정 근거를 출력합니다. 저장해 둔 `tools/list` 응답을 읽거나 신뢰하는 로컬 stdio 서버에서 목록을 가져올 수 있습니다.

## 소스 받기와 설치

아래 예제를 따라 하려면 저장소를 복제하고 해당 폴더로 이동하세요.

```sh
git clone https://github.com/Xixn2/mcp-contract-review.git
cd mcp-contract-review
```

다른 프로젝트에서 쓰려면 [Releases](https://github.com/Xixn2/mcp-contract-review/releases)에서 `mcp_contract_review-0.2.0-py3-none-any.whl` 파일을 받은 뒤 내려받은 폴더에서 다음 명령을 실행하세요. Python 3.10 이상의 가상 환경에서 실행하세요.

```sh
python -m pip install mcp_contract_review-0.2.0-py3-none-any.whl
```

## 예제로 두 가지 호환성 문제 찾기

소스 폴더에서 실행하세요. Windows PowerShell로 가상 환경을 활성화하려면 `.\.venv\Scripts\Activate.ps1`을 사용하세요. 저장된 파일만 비교할 때는 `python -m pip install .`로 충분합니다.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install '.[live]'
mcp-contract-review diff examples/baseline.json examples/candidate.json
```

[기존 명세](examples/baseline.json)에서 `lookup`은 `term`만 받아도 되고 `id`를 문자열로 돌려줍니다. [후보 명세](examples/candidate.json)에서는 `locale`이 필수가 되고 `id`가 `null`일 수 있습니다. 기존 호출과 기존 응답 처리 코드가 각각 깨질 수 있어 아래 두 줄과 종료 코드 1이 나옵니다.

```text
BREAKING /tools/lookup/inputSchema/required — missing presence guarantee: locale
BREAKING /tools/lookup/outputSchema/properties/id/type — allowed types narrowed in the compatibility direction
```

## 실제 서버에서 캡처하고 비교하기

```sh
mcp-contract-review capture -o baseline.json -- python examples/server.py
mcp-contract-review snapshot examples/candidate.json -o candidate.json
mcp-contract-review diff baseline.json candidate.json --json --fail-on review
```

`capture`는 지정한 실행 파일로 로컬 stdio 서버를 시작하고 공식 Python MCP 클라이언트로 `tools/list`의 모든 페이지를 읽습니다. 광고된 도구는 호출하지 않습니다. 서버 프로세스에는 현재 셸의 권한이 적용되므로 신뢰하는 실행 파일을 선택하세요. `--` 앞의 `--timeout SECONDS`로 대기 시간을 지정합니다. 다른 전송 방식의 서버는 사용 중인 클라이언트로 전체 목록을 내보낸 뒤 `snapshot`에 전달하세요.

`snapshot`은 완전한 JSON-RPC 결과, `tools` 배열을 담은 객체, 버전 1 스냅샷을 받습니다. 입력 경로에 `-`를 쓰면 표준 입력을 읽습니다. 목록이 일부 페이지만 담고 있거나 이름이 중복된 경우에는 오류를 냅니다. 정규화에 성공하면 키와 도구를 정렬한 뒤 출력 파일을 교체합니다.

## 판정과 CI 종료 코드

| 결과 | 예 |
| --- | --- |
| `breaking` | 도구 삭제, 입력 타입 축소, 필수 입력 추가, 출력 필드 보장 제거, 출력 타입 확대 |
| `review` | 설명·메타데이터 변경, 출력 스키마 신규 도입, 지원하지 않는 키워드의 변화 |
| `compatible` | 도구 추가, 입력 허용 범위 확대, 지원 규칙 안에서 출력 보장 강화 |

새 서버는 예전 입력을 계속 받아야 하고 새 출력은 예전 출력 범위 안에 있어야 합니다. 검사기는 두 방향을 구분해 속성의 존재와 타입, 추가 속성, 배열 원소, 단순 경계값, `const`·`enum`, 단독 로컬 `$defs` 참조를 비교합니다. 순환·외부 참조, 복합 스키마·패턴 등은 검토 대상으로 표시합니다. 의미가 같은 스키마라도 표현 차이 때문에 표시될 수 있습니다. 도구 실행 중의 동작은 별도 통합 테스트로 확인하세요.

기본 차단 기준은 `breaking`입니다. `--fail-on review`는 검토 대상도 차단하고 `--fail-on never`는 정보만 출력합니다. 종료 코드 0은 기준 미만, 1은 기준에 걸린 변경, 2는 잘못된 입력 또는 캡처 실패입니다.

## 브라우저에서 비교하기

```sh
mcp-contract-review web
mcp-contract-review web --baseline baseline.json --candidate candidate.json
mcp-contract-review web --baseline baseline.json --server python examples/server.py
```

세 명령 중 하나를 실행하고 표시된 주소를 여세요. 기본 포트는 8766입니다. 두 JSON을 붙여 넣거나 로컬 파일을 선택하고 **Compare contracts**를 누르면 CLI와 같은 비교 결과를 볼 수 있습니다. JavaScript가 꺼져 있어도 붙여넣기로 검사할 수 있습니다. stdio 명령은 서버를 시작한 사람이 지정하며 시작할 때 한 번 실행됩니다.

같은 신뢰 네트워크의 휴대폰에서는 `mcp-contract-review web --bind 0.0.0.0`으로 서버를 시작하고 컴퓨터의 LAN IP와 포트로 접속하세요. 접근 가능한 사람은 미리 불러온 명세도 볼 수 있습니다. 공유 서버에서는 프록시에 TLS와 접근 제어를 설정하세요. Ctrl+C로 종료합니다.

## 개발과 제보

```sh
python -m pip install -e '.[dev,live]'
ruff check .
ruff format --check .
mypy src
python -m unittest discover -s tests -v
python -m build
```

규칙 변경을 제안할 때는 변경 전후의 도구 명세와 입력·출력 방향 각각의 기대 결과를 포함하세요. 통합 테스트는 예제 stdio 서버를 시작해 실제로 제공하는 도구를 읽습니다.

[MIT 라이선스 원문](LICENSE) · [한국어 참고 번역](LICENSE.ko.md)
