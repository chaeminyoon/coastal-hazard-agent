# Coastal Hazard Intelligence Agent

> DuckDB의 정형 분석, GeoPackage 공간정보, LLM 보고서 작성을 하나의 대화형 웹 경험으로 연결한 연안재해 의사결정 지원 시스템

![공간분석 위성영상과 Shapefile annotation](docs/assets/spatial-analysis-satellite.png)

## 프로젝트 개요

연안재해 분석은 통계표, 공간 격자, 분석 그래프와 보고서가 서로 다른 도구에 흩어져 있어 결과를 설명하고 재사용하기 어렵다. 이 프로젝트는 사용자가 GPT처럼 질문하면 실제 DuckDB와 GPKG를 조회하고, 같은 대화 안에서 지도 분석과 근거 검증, 보고서 작성까지 이어지도록 설계했다.

핵심 원칙은 세 가지다.

- **Data grounded**: 답변 수치를 LLM 기억이 아니라 실행된 SQL 결과에서 가져온다.
- **Spatially connected**: 질문에 포함된 지역·등급·평가항목을 공간분석 지도에 즉시 반영한다.
- **Traceable report**: 보고서 문장과 통계, SQL, 지도 위치를 다시 추적할 수 있게 한다.

## 주요 기능

| 기능 | 사용자가 하는 일 | 시스템이 수행하는 일 |
|---|---|---|
| 데이터 질의 | “수영구 4·5등급 비율을 알려줘” | 지역 문맥을 해석하고 DuckDB SQL을 실행해 표·수치·SQL을 인라인 표시하며 진행 상태·중단·재시도·복사를 지원 |
| 지역 비교 | 두 지역의 위험 수준 비교 요청 | 동일 지표와 등급 기준으로 두 지역을 조회하고 검증된 비교 카드 생성 |
| 평가항목 공간분석 | 종합 위험, 위해성, 노출성, 취약성 등 30종 중 선택 | 선택한 GPKG 등급 컬럼만 조회해 격자 색상·범례·속성표를 동기화 |
| 사용자 지정 영역 분석 | 지도에서 다각형 영역을 직접 선택 | 교차 GPKG 격자의 ID를 DuckDB 원자료와 결합해 격자 수, 평균 등급, 고위험 중첩과 주요 원인을 분석 |
| 선택 영역 질의 | 영역을 지정한 뒤 그대로 후속 질문 | 선택 격자를 DuckDB `selected_grid` 관계로 등록하고 SQL 범위 검증으로 영역 밖 조회를 차단 |
| 선택 영역 A/B 비교 | 두 개의 사용자 지정 영역을 차례로 선택 | 같은 평가항목과 등급 기준으로 격자 수·평균 등급·고위험 비율을 비교하고 채팅·보고서 자료로 연결 |
| 분석 시나리오 | 선택 영역과 필터를 이름으로 저장하고 재실행 | 사용자별 시나리오를 PostgreSQL에 저장하고 같은 공간·등급·평가항목 조건으로 다시 분석 |
| 대화–지도 연동 | 특정 읍면동이나 위험등급을 질문 | 대화에서 추출한 지역·등급을 지도 필터와 포커스에 즉시 반영 |
| 위성지도·annotation | 위성영상 선택 또는 Shapefile 업로드 | Esri World Imagery 전환, SHP 좌표계 변환, 속성 필드 기반 상시 라벨 표시 |
| MCP 고급분석 | 데이터 카드에서 고급분석 실행 | 조회 결과만 CSV로 전달하고 추천 시각화 후보와 그래프를 인라인 제공 |
| 보고서 자동 작성 | `/보고서작성` 입력 | 자료 순서와 LLM·검증·HWPX 옵션을 확인한 뒤 ingest → analyze → visualize → narrate → verify → compose → convert 파이프라인 실행 |
| 근거 추적 | 보고서 문장 선택 | 연결 통계, SQL, GPKG 필드와 지도 위치를 문장 단위로 표시 |
| 보고서 편집 | 웹에서 Markdown 수정 또는 채팅으로 장 수정 | 수치·지역명을 다시 검증하고 원본을 보존한 새 버전으로 저장 |
| 지도 이미지 활용 | 현재 공간분석 화면을 저장하거나 보고서에 추가 | 위성·종합지도·투명 배경과 지역 전체·현재 화면·선택 격자 범위로 PNG를 생성하고 보고서 자료로 연결 |
| 로컬 파일 다운로드 | PNG, Markdown 또는 HWPX 다운로드 선택 | 서버에서 생성한 산출물을 접속 중인 사용자 PC의 브라우저 다운로드로 전달 |
| 설명 기준 격자 시각화 | 보고서에서 주요 위험 요인의 공간 분포 확인 | 설명에 사용된 상위 기여 요인의 실제 격자 등급 지도를 보고서에 함께 배치 |
| 세션·작업 이력 | 이전 대화를 불러와 후속 질문 | 대화, 분석 문맥, 보고서와 MCP 작업 이력을 저장·복원·삭제 |
| 다중 사용자 인증 | 승인된 계정으로 로그인 | 서명 쿠키와 CSRF 검증을 적용하고 사용자별 대화·분석 이력을 분리 |
| 계정 보안 | 비밀번호 변경과 로그인 세션 확인·종료 | 현재 세션을 제외한 세션 폐기, 개별 세션 종료와 만료 세션 정리를 지원 |
| 관리자 기능 | 사용자 생성·비활성화·비밀번호 초기화와 접속·보고서 작업 확인 | 관리자 권한을 검증하고 감사로그와 전체 보고서 큐를 PostgreSQL에서 조회 |
| 비동기 보고서 작업 | 보고서 작성 상태 확인, 취소 또는 재시도 | Redis/RQ 워커에서 장시간 작업을 실행하고 API와 독립적으로 상태·산출물을 보존 |

각 기능의 요청부터 데이터 처리, 화면 반영까지의 상세 흐름은 [기능 구현 상세](docs/FEATURES.md)에서 확인할 수 있다.

## 실제 동작 데모

아래 자료는 로컬 앱을 실제 브라우저로 조작해 캡처했다. 단순 화면 목업이 아니라 입력, 서버 처리, 결과 반영과 후속 동작이 순서대로 이어진다.

### 1. DuckDB 기반 데이터 질의와 SQL 근거

자연어 질문을 입력하면 DuckDB가 읍면동별 고위험 비율을 조회한다. 답변과 인라인 차트, 원본 결과표를 표시한 뒤 실행 SQL까지 펼쳐볼 수 있다.

![DuckDB 데이터 질의와 SQL 근거](docs/assets/demos/01-data-query.gif)

### 2. 동일 지표 지역 비교와 지도 연결

두 지역을 같은 지표로 비교해 격자 수, 평균 등급과 고위험 비율을 카드로 보여준다. 비교 카드에서 선택한 지역을 공간분석 지도로 바로 열 수 있다.

![지역 비교와 지도 연결](docs/assets/demos/02-region-comparison.gif)

### 3. 평가항목·등급별 공간분석

종합 위험에서 인구 평가항목으로 기준을 바꾸고 5등급만 필터링한다. 같은 상태에서 위성영상으로 전환하고 속성 테이블까지 확인한다.

![평가항목과 등급별 공간분석](docs/assets/demos/03-spatial-analysis.gif)

### 4. Shapefile annotation

SHP 구성 파일을 업로드하면 EPSG:4326 GeoJSON으로 변환해 지도에 중첩한다. 표시 필드를 `ADM_NM`에서 `ZONE`으로 바꾸거나 레이어를 켜고 끌 수 있다.

![Shapefile annotation 업로드와 라벨 전환](docs/assets/demos/04-shapefile-annotation.gif)

### 5. MCP 추천 시각화

검증된 DuckDB 결과표를 Data-Analyze-MCP로 전달한다. 추천 차트를 생성하고 여러 후보가 있으면 탭을 눌러 그래프를 비교한다.

![MCP 추천 시각화](docs/assets/demos/05-mcp-analysis.gif)

### 6. 보고서 파이프라인

대화에서 선택한 분석 자료를 포함해 보고서 작업을 시작한다. 분석, 시각화, 서술, 검증, 조립과 변환 단계의 진행 상태를 채팅 안에서 확인한다.

![보고서 파이프라인 진행](docs/assets/demos/06-report-pipeline.gif)

### 7. 보고서 편집과 문장별 근거

완성 보고서의 Markdown 원문을 직접 편집할 수 있다. 본문의 근거 문장을 선택하면 일치 통계, GPKG 필드와 실행 SQL을 오른쪽 패널에서 확인한다.

![보고서 편집과 문장 근거](docs/assets/demos/07-report-evidence.gif)

### 8. 대화 세션 저장과 복원

분석 작업 이력에서 이전 대화의 제목, 지역, 메시지 수를 확인한다. `이어서 대화`를 누르면 저장된 분석 문맥과 대화를 다시 불러온다.

![대화 세션 이력과 복원](docs/assets/demos/08-session-history.gif)

### 9. 사용자 지정 영역과 선택 격자 분석

공간분석에서 꼭짓점을 3개 이상 찍어 다각형을 그리면 실제 GPKG와 교차하는 격자만 골라 통계를 낸다. 아래는 광안리 해변 일대를 지정해 격자 433개를 선택하고, 평균 등급 3.12와 항목별 고위험 중첩까지 산출하는 과정이다.

![사용자 지정 영역과 선택 격자 분석](docs/assets/demos/09-selection-analysis.gif)

### 10. 선택 영역 원인 요인 진단

선택된 `FTR_IDN`을 DuckDB 원자료와 결합해 “왜 이 구역이 위험한가”를 짚는다. 채팅 카드에는 요인별 선택 평균, 지역 전체 평균, 원자료 단위, 4·5등급 비율 격차와 고위험 원자료 범위가 함께 표시된다.

![선택 영역 원인 요인 진단](docs/assets/demos/10-selection-drivers.gif)

선택 결과를 채팅으로 공유하면 이후 질의는 모두 그 격자 집합 안에서만 답한다. 서버는 GPKG에서 확인한 격자 ID로 DuckDB의 `selected_grid` 관계를 만들고, 실행 SQL이 이 관계를 실제로 사용했는지 검사한다. 내부 선택 영역 ID는 LLM에 데이터 값으로 노출하지 않으므로, 사용자가 범위를 매번 다시 말할 필요가 없다.

### 11. 분석 시나리오 저장과 재실행

자주 검토하는 구역은 이름을 붙여 저장한다. 영역 좌표, 평가항목과 등급 조건이 사용자별로 PostgreSQL에 남고, 목록에서 한 번 눌러 같은 조건으로 다시 분석한다.

![분석 시나리오 저장과 재실행](docs/assets/demos/11-scenario-save.gif)

### 12. 지도 저장 옵션과 로컬 다운로드

지도 이미지는 배경을 `위성영상 / 종합지도 / 투명`, 범위를 `지역 전체 / 현재 화면 / 선택 격자` 중에서 조합해 생성한다. 생성된 PNG는 보고서 재사용을 위해 서버 산출물 영역에 보존하면서 동시에 사용자의 브라우저 다운로드 폴더로 내려받는다. 완성 보고서의 Markdown과 HWPX도 같은 브라우저 다운로드 흐름을 사용한다.

![지도 저장 옵션과 로컬 다운로드](docs/assets/demos/12-map-export.gif)

> 캡처 재현 시간을 줄이기 위해 보고서 데모는 LLM 서술과 HWPX 옵션을 끄고 실행했다. DuckDB 분석, GPKG 공간조회, MCP 호출, 보고서 단계 실행과 근거 추적은 실제 백엔드를 사용했다.

## 실제 생성 보고서

아래는 에이전트가 생성한 부산광역시 수영구 연안재해 위험평가 HWPX 결과물을 PDF로 저장한 실제 24쪽 보고서다. [전체 PDF 보기](docs/assets/report-sample/coastal-hazard-report-sample.pdf)에서 모든 페이지를 확인할 수 있다.

각 미리보기를 누르면 원본 크기로 확인할 수 있다.

<table>
  <tr>
    <th>표지</th>
    <th>종합 위험지도</th>
    <th>읍면동별 위험순위</th>
  </tr>
  <tr>
    <td><a href="docs/assets/report-sample/report-cover.png"><img src="docs/assets/report-sample/report-cover.png" width="260" alt="부산광역시 수영구 연안재해 위험평가 보고서 표지"></a></td>
    <td><a href="docs/assets/report-sample/report-risk-map.png"><img src="docs/assets/report-sample/report-risk-map.png" width="260" alt="부산광역시 수영구 연안재해 종합 위험지도"></a></td>
    <td><a href="docs/assets/report-sample/report-region-analysis.png"><img src="docs/assets/report-sample/report-region-analysis.png" width="260" alt="부산광역시 수영구 읍면동별 위험순위와 고위험 비율"></a></td>
  </tr>
</table>

## 시스템 구조

```mermaid
flowchart LR
    U[사용자 대화] --> N[Nginx Gateway]
    N --> A1[FastAPI 1]
    N --> A2[FastAPI 2]
    A1 --> UI[React 대화형 UI]
    A2 --> UI
    A1 --> API[API 서비스]
    A2 --> API
    API --> Q[Query Service]
    API --> S[Spatial Service]
    API --> RQ[(Redis 보고서 큐)]
    RQ --> W[RQ Worker]
    W --> R[Report Service]
    API --> M[MCP Bridge]
    API --> P[(PostgreSQL)]
    Q --> D[(DuckDB)]
    S --> G[(GeoPackage)]
    S --> SC[(공간 분석 시나리오)]
    G --> J[FTR_IDN 공간 교차]
    J --> D
    J --> SQ[선택 격자 질의 범위 강제]
    SQ --> Q
    S --> A[Shapefile annotation]
    R --> L[LangGraph 보고서 파이프라인]
    M --> C[Data-Analyze-MCP]
    D --> V[수치·표·SQL]
    G --> V
    A --> V
    L --> O[Markdown·HWPX]
    C --> O2[추천 차트]
    V --> UI
    O --> UI
    O2 --> UI
```

프런트엔드는 분석 상태를 대화 세션 단위로 유지한다. 백엔드는 원본 DuckDB와 GPKG를 읽기 전용으로 조회한다. 다중 사용자 서비스에서는 계정·대화·분석 이력을 PostgreSQL에, 보고서 작업 상태를 Redis에, 생성된 보고서·차트·지도는 API와 워커가 함께 사용하는 산출물 볼륨에 저장한다.

### 다중 사용자 서비스 구성

| 구성요소 | 수량 | 역할 |
|---|---:|---|
| Nginx Gateway | 1 | 단일 접속 주소 제공, 로그인 요청 제한, 두 API에 최소 연결 방식으로 트래픽 분산 |
| FastAPI | 2 | 인증, 데이터 질의, 공간분석, 대화·관리자·보고서 API 처리 |
| RQ Worker | 1 | 보고서 생성·재시도·취소 요청을 API 프로세스와 분리해 실행 |
| PostgreSQL | 1 | 사용자, 세션, 대화, 분석 이력, 보고서 작업과 감사로그 영구 저장 |
| Redis | 1 | 보고서 작업 큐와 실행 상태 전달 |
| Alembic | 1회 실행 | 서비스 시작 전에 PostgreSQL 스키마를 최신 버전으로 마이그레이션 |

사용자는 Nginx의 단일 주소로 접속하며 어떤 API 인스턴스가 요청을 처리해도 동일한 사용자 데이터와 보고서 상태를 확인할 수 있다. 관리자 계정은 CLI로 최초 생성하고, 이후 웹 관리자 화면에서 일반 사용자와 추가 관리자를 생성하거나 비활성화할 수 있다.

## 기술 스택

- **Frontend**: React 19, TypeScript, Vite, React Leaflet, Lucide
- **Backend**: Python 3.12, FastAPI, Pydantic, SSE, signed session, CSRF
- **Data**: DuckDB, PostgreSQL, Redis, pandas, GeoPandas, Pyogrio, GeoPackage
- **Agent**: LangGraph, OpenAI/Anthropic 호환 서술 단계
- **Documents**: Markdown, HWPX 변환
- **Advanced analysis**: Model Context Protocol, Data-Analyze-MCP
- **Service**: Nginx, Docker Compose, RQ Worker, Alembic
- **Quality**: Pytest, Vitest, Testing Library, TypeScript, Ruff, Playwright

## 설계에서 해결한 문제

### 1. LLM 수치 환각 방지

질문의 답은 SQL 조회 결과를 먼저 만든 뒤 LLM이 이를 설명하도록 제한했다. 응답에는 실행 SQL과 원본 결과표를 함께 남기며, 서술에 나온 수치를 결정적으로 대조한다. 검증 실패 시 재작성하거나 기본 서술로 대체한다.

### 2. 공간 필터의 즉시성

지역, 평가항목, 위험등급을 단일 상태로 관리해 사용자가 5등급을 누르면 직전 상태가 아니라 현재 선택 상태로 GPKG를 다시 조회한다. 대화에서 추출한 읍면동과 등급도 동일한 상태에 반영한다.

### 3. 선택 영역 질의 범위 강제

사용자가 지도에 그린 영역을 대화의 기준으로 삼으면 서버가 GPKG와 다시 교차해 격자 ID를 계산하고, DuckDB에 선택 격자 전용 임시 관계인 `selected_grid`를 등록한다. LLM에는 내부 선택 영역 ID를 데이터 값으로 노출하지 않는다. 선택 영역 통계는 `selected_grid`, 지역 전체 비교값은 행정구역 조건을 적용한 `grid`를 사용해야 하며, 실행 후 서버가 두 범위가 실제 SQL에 포함됐는지 다시 검사한다. 선택 격자가 비어 있거나 범위 검증에 실패하면 답변을 반환하지 않아 전체 조회로 새는 것을 막는다.

### 4. 보고서의 감사 가능성

보고서 생성만으로 끝내지 않고 문장별 근거 레코드를 만든다. 사용자는 문장을 선택해 연결된 통계 경로, SQL, 결과 행, GPKG 필드와 지도 위치를 다시 확인할 수 있다.

### 5. 정형·공간·문서 워크플로 통합

DuckDB 조회 결과는 채팅 카드와 MCP 차트로, GPKG 결과는 인라인 지도와 보고서 이미지로, 검증된 분석 결과는 Markdown·HWPX 보고서로 연결된다. 사용자가 도구 사이에서 데이터를 수동 복사할 필요가 없도록 한 것이 핵심이다.

### 6. 다중 사용자와 장시간 작업 분리

사용자별 대화와 분석 이력을 PostgreSQL에 저장하고 모든 조회에 사용자 범위를 적용했다. 보고서 생성은 Redis/RQ 워커로 분리해 API 요청이 끝난 뒤에도 계속 실행되며, 채팅 화면에서 진행 상태를 확인하고 실패 작업을 다시 실행하거나 실행 중인 작업을 취소할 수 있다. 로그인·로그아웃·계정 변경은 감사로그로 남겨 관리자가 확인한다.

## 검증 현황

현재 버전에서 다음 검증을 통과했다.

- Backend Pytest: **150 passed, 1 skipped**
- Frontend Vitest: **77 passed**
- TypeScript `tsc --noEmit`: 통과
- Docker/Linux Vite production build: 통과
- Docker Nginx 부하 스모크: **100/100 성공, p95 200.4ms**, API 2대에 50건씩 분산
- Playwright 실제 브라우저 확인: 선택 격자 338개 원자료 분석, 선택 영역 PNG 저장, 사용자 PC 로컬 다운로드, 위성 타일 전환과 annotation 라벨 표시

```powershell
.\.venv\Scripts\python.exe -m pytest -q
cd .\frontend
npm test
npm run build
```

## 실행 방법

이 저장소는 웹 데모 계층이다. 평가 원자료와 보고서 엔진은 보안·용량 문제로 포함하지 않으며, 별도의 `Coastal-Assessment-Agent` 작업 폴더가 필요하다.

```powershell
# 예시 배치
D:\2026-에이전트          # 원본 분석 엔진·DuckDB·GPKG
D:\2026-에이전트(데모)    # 이 웹 프로젝트

cd 'D:\2026-에이전트(데모)'
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

cd .\frontend
npm install
npm run build
cd ..

$env:COASTAL_AGENT_ROOT = 'D:\2026-에이전트'
.\run.ps1
```

브라우저에서 `http://127.0.0.1:8000`을 연다.

### 다중 사용자 서비스 실행

서비스 구성은 Nginx 1대, FastAPI 2대, RQ 보고서 워커, PostgreSQL, Redis로 이루어진다. 두 API와 워커는 동일한 DB와 `report-artifacts` 볼륨을 사용한다.

```powershell
cd 'D:\2026-에이전트(데모)'
Copy-Item .env.service.example .env.service

# .env.service의 DB·Redis 비밀번호, DB/Redis URL, 세션 비밀키를 함께 변경한 뒤 실행
$env:COMPOSE_BAKE = 'false' # 한글 경로에서 Docker Bake 오류가 날 때만 사용
docker compose --env-file .env.service -f deploy/compose.service.yml up -d --build

# 최초 관리자 생성: 비밀번호는 화면에 표시되지 않는 프롬프트에서 입력
docker compose --env-file .env.service -f deploy/compose.service.yml run --rm api-1 `
  python -m coastal_web.admin_cli admin
```

기본 접속 주소는 `http://127.0.0.1:8080`이며, 게이트웨이가 열 주소와 포트는 `.env.service`에서 바꾼다.

| 변수 | 기본값 | 설명 |
|---|---|---|
| `COASTAL_HTTP_BIND` | `127.0.0.1` | 게이트웨이 바인딩 주소. 이 값이면 호스트에서만 접속된다 |
| `COASTAL_HTTP_PORT` | `8080` | 게이트웨이 공개 포트 |
| `COASTAL_ALLOWED_ORIGINS` | `http://localhost:8080` | 허용 Origin 목록. 접속 주소와 반드시 함께 바꾼다 |

사내망의 다른 PC에서 접속하려면 바인딩 주소를 서버의 사내망 IP로 바꾸고 같은 주소를 허용 Origin에 넣는다.

```dotenv
COASTAL_HTTP_BIND=192.168.2.209
COASTAL_HTTP_PORT=18080
COASTAL_ALLOWED_ORIGINS=http://192.168.2.209:18080
```

운영 상태는 다음 명령으로 확인한다.

```powershell
docker compose --env-file .env.service -f deploy/compose.service.yml ps
Invoke-RestMethod http://127.0.0.1:8080/health/ready
```

`/health/ready`는 원본 분석 폴더, 공유 산출물 폴더, PostgreSQL `SELECT 1`, Redis `PING`을 모두 확인한다. 외부 공개 시에는 앞단 TLS 프록시나 기관 로드밸런서에서 HTTPS를 종료하고 `COASTAL_ENV=production`, `COASTAL_ALLOWED_ORIGINS=https://서비스도메인`으로 설정해야 한다. PostgreSQL과 Redis는 Compose 내부 네트워크에만 연결되며 외부 포트를 열지 않는다.

### 로컬 API와 보고서 워커 분리 실행

Docker 없이 기존 가상환경을 쓸 때도 API와 보고서 워커를 별도 터미널에서 실행할 수 있다.

```powershell
# 터미널 1: API
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m uvicorn coastal_web.main:app --host 127.0.0.1 --port 8000

# 터미널 2: Windows RQ 워커
.\.venv\Scripts\rq.exe worker --url $env:COASTAL_REDIS_URL `
  --path backend --worker-class rq.worker.SimpleWorker reports
```

### 백업과 복구

백업은 PostgreSQL custom dump, 보고서 산출물 압축본과 매니페스트를 한 폴더에 생성한다.

Linux 운영 서버:

```bash
./scripts/backup_service.sh --env-file .env.service --destination ./backups

# 복구는 현재 DB와 산출물을 교체하므로 명시적 확인 옵션이 필요하다.
./scripts/restore_service.sh \
  --env-file .env.service \
  --backup-path ./backups/20260720-120000 \
  --confirm-restore
```

Windows 개발 환경:

```powershell
.\scripts\backup_service.ps1 -EnvFile '.env.service' -Destination '.\backups'

# 복구는 현재 DB와 산출물을 교체하므로 명시적 확인 옵션이 필요하다.
.\scripts\restore_service.ps1 `
  -EnvFile '.env.service' `
  -BackupPath '.\backups\20260720-120000' `
  -ConfirmRestore
```

권장 보존 기준은 일일 백업 30일, 월간 백업 12개월, 감사로그 2년이다. 실제 삭제 자동화는 기관 기록물 보존 기준이 확정된 뒤 적용한다.

### MCP 고급분석 설치

Linux 운영 서버:

```bash
./scripts/setup_mcp.sh
```

Windows 개발 환경:

```powershell
New-Item -ItemType Directory -Force .\vendor | Out-Null
git clone https://github.com/chaeminyoon/Data-Analyze-MCP.git .\vendor\Data-Analyze-MCP
git -C .\vendor\Data-Analyze-MCP checkout 546746f0197de7d2e4655c1805a80e354e0e4815
.\scripts\setup_mcp.ps1
```

MCP 서버는 메인 앱과 분리된 `.venv-mcp`를 사용한다.

### 계정과 세션 운영

사용자는 우측 상단 계정 메뉴에서 비밀번호를 바꾸고 현재 로그인 세션을 확인하거나 다른 기기의 세션을 종료할 수 있다. 관리자는 사용자 계정의 임시 비밀번호를 다시 설정하고 실행 중·완료·실패한 보고서 작업을 확인할 수 있다.

만료된 세션은 로그인 시 지연 정리되며, 운영 서버에서는 다음 명령을 정기 작업으로 등록해 일괄 삭제할 수 있다.

```bash
./scripts/purge_sessions.sh .env.service
```

예를 들어 매일 새벽 3시에 정리하려면 서비스 계정의 crontab에 다음과 같이 등록한다.

```cron
0 3 * * * cd /home/cmyoon/services/coastal-hazard-agent && ./scripts/purge_sessions.sh .env.service >> /var/log/coastal-session-purge.log 2>&1
```

로컬 프런트엔드 빌드는 Node.js 24.14 이상을 사용한다. Docker 배포는 `node:24-bookworm-slim` 빌드 단계에서 동일한 검사를 수행한다.

## 데이터 및 보안

- `.env`, API 키, 원본 `.xlsx`, `.gpkg`, 생성 보고서와 사용자 대화 이력은 Git에 포함하지 않는다.
- 저장소만으로는 실제 기관 데이터를 재현할 수 없다.
- 생성 PNG와 보고서 원본은 사용자별 서버 산출물 영역에 보존되며, 다운로드 동작은 접속 중인 PC의 브라우저로 전달된다.
- 업로드 annotation은 ZIP 또는 `.shp·.shx·.dbf·.prj·.cpg` 묶음을 지원하며, 최대 50MB·5,000개 피처로 제한한다.
- 위성 배경지도는 Esri World Imagery 서비스와 제공자 attribution을 사용한다.

## 프로젝트 구조

```text
backend/coastal_web/     FastAPI API, 질의·공간·보고서 서비스
frontend/src/            React 대화 UI와 공간분석 화면
tests/                   백엔드 API·서비스 회귀 테스트
docs/                    기능별 포트폴리오 문서와 공개 이미지
deploy/                  Docker 이미지, Compose, Nginx Gateway 설정
migrations/              PostgreSQL Alembic 스키마 버전
scripts/                 MCP 설치, 서비스 백업·복구 운영 스크립트
outputs/                 로컬 실행 작업 결과·업로드 파일 (Git 제외)
run.ps1                  빌드 확인 후 단일 서버 실행
```

## 구현 범위

본 저장소는 실제 업무 데이터를 공개하지 않고도 시스템 설계와 구현 방식을 검토할 수 있도록 만든 포트폴리오 저장소다. 원자료 스키마와 접근 권한이 제공되면 동일한 서비스 계층을 통해 실제 분석 기능을 실행할 수 있다.
