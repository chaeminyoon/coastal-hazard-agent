<div align="center">

<p align="center">
  <a href="README.md">English</a> | <a href="README.ko.md">한국어</a>
</p>

# Coastal Hazard Intelligence Agent

**지도에서 그린 영역이 SQL 제약이 되고, 보고서의 모든 문장이 원자료까지 되짚어지는 연안재해 분석 서비스**

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-service-009688?logo=fastapi&logoColor=white)
![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=111)
[![CI](https://github.com/chaeminyoon/coastal-hazard-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/chaeminyoon/coastal-hazard-agent/actions/workflows/ci.yml)
![Output](https://img.shields.io/badge/output-Markdown_%2B_HWPX-2563EB)

[핵심](#1-답변의-모든-수치는-실행된-sql에서-나온다) · [범위 강제](#2-지도에서-그린-영역이-sql-테이블이-된다) · [역추적](#3-보고서-문장에서-원자료까지-104개-연결) · [구조](#시스템-구조) · [시작](#빠른-시작) · [검증](#검증)

<img src="docs/assets/spatial-analysis-satellite.jpg" width="92%" alt="위성영상 위에 표시된 부산 수영구 연안재해 위험 격자 443개">

</div>

연안재해 분석은 통계표, 공간 격자, 차트, 보고서가 서로 다른 도구에 흩어진다. 지도에서 위험 구역을 찾아도 그 구역만 따로 집계하려면 GIS에서 격자를 추출해 다시 통계 도구로 옮겨야 하고, 보고서에 숫자를 옮겨 적는 순간 그 숫자가 어느 조회에서 나왔는지는 사람의 기억에만 남는다.

이 프로젝트는 그 이동을 없앤다. 대화로 질문하면 실제 DuckDB와 GeoPackage를 조회하고, 지도에서 그린 영역은 후속 질의의 SQL 대상 테이블 자체를 바꾸며, 생성된 보고서는 문장마다 근거 통계·실행 SQL·GPKG 필드·지도 위치로 되짚어진다.

**LLM은 문장을 쓰지만 수치를 정하지 않는다.** 답변과 보고서의 모든 숫자는 실행된 SQL 결과에서 오고, 생성된 문장은 조립 전에 원자료와 다시 대조된다. 대조에 실패한 문장은 보고서에 실리지 않는다.

## 한눈에 보기

|  |  |  |
|---|---|---|
| **55**개 API 엔드포인트 | **30**개 평가항목 (복합지수 5 + 개별요인 25) | **184** 백엔드 테스트 통과 |
| **7,917** LOC 백엔드 · **6,258** LOC 프런트 | **7**단계 보고서 파이프라인 | **100** 프런트 테스트 통과 |
| API 2대 · 워커 8대 · Nginx 단일 진입점 | DuckDB + GeoPackage 읽기 전용 | Markdown · HWPX · 지도 PNG 출력 |

아래 화면과 수치는 모두 **2026-08-25 운영 서버에서 실제로 조작해 얻은 결과**다. 대상 지역은 부산광역시 수영구(격자 443개)로 통일했고, 저장소에 포함된 [샘플 보고서 PDF](docs/assets/report-sample/coastal-hazard-report-sample.pdf)와 같은 지역이라 서로 교차검증된다.

---

## 1. 답변의 모든 수치는 실행된 SQL에서 나온다

"수영구에서 고위험 비율이 가장 높은 읍면동 5곳"을 물으면, 에이전트는 바로 답하지 않고 **먼저 지표 정의를 확인한다.**

![DuckDB 데이터 질의와 SQL 근거](docs/assets/demos/01-data-query.gif)

<div align="center"><sub>실제 실행 — 질문 → 지표 확인 → 답변 → 원본 결과표 → 실행 SQL</sub></div>

"고위험 비율"은 분모가 두 가지다. 읍면동 자체 격자 대비인지, 상위 지역 전체 고위험 격자 대비인지에 따라 순위가 뒤집힌다. 그래서 서버는 **분자·분모·단위를 명시한 두 산식을 제시하고 사용자가 고를 때까지 질의를 실행하지 않는다.** 모호한 지표를 조용히 하나로 골라 그럴듯한 숫자를 내놓는 것이 이 도메인에서 가장 위험한 실패이기 때문이다.

선택 후 실행된 결과는 이렇다.

| region | high_risk_count | total_count | high_risk_pct |
|---|---|---|---|
| 남천2동 | 12 | 56 | **21.4** |
| 민락동 | 28 | 172 | 16.3 |
| 광안2동 | 10 | 66 | 15.2 |
| 남천1동 | 6 | 70 | 8.6 |
| 광안1동 | 0 | 22 | 0 |

답변 카드에는 요약 문장, 인라인 차트, 원본 결과표, 그리고 이 표를 만든 SQL이 함께 남는다. 숫자를 의심할 때 확인해야 할 것이 전부 같은 카드 안에 있다.

## 2. 지도에서 그린 영역이 SQL 테이블이 된다

이 프로젝트에서 다른 곳에 없는 부분이다. 지도에서 영역을 그리면 화면만 필터링되는 것이 아니라, **후속 질의의 조회 대상 테이블 자체가 바뀐다.**

![지도에서 영역 선택](docs/assets/demos/09-selection-analysis.gif)

<div align="center"><sub>실제 실행 — 드래그로 지정한 영역이 GPKG 격자 342개와 교차, 평균 3.16등급, 4·5등급 55개(16.1%)</sub></div>

선택한 격자 ID는 서버에 `selected_grid`로 등록된다. 이후 대화에서 나온 질의는 `grid`가 아니라 `selected_grid`를 조회한다.

![선택 영역으로 범위가 강제된 SQL](docs/assets/demos/13-scoped-sql.gif)

```sql
SELECT "ADM_NM", COUNT(*) AS 고위험_격자수
FROM selected_grid                     -- ← grid 가 아니라 selected_grid
WHERE "SD_NM" = '부산광역시'
  AND "SGG_NM" = '수영구'
  AND CAST("위험성지수_등급" AS INT) BETWEEN 4 AND 5
GROUP BY "ADM_NM"
ORDER BY 고위험_격자수 DESC
LIMIT 1
```

<div align="center"><sub>실제 실행 — "선택한 영역에서 고위험 격자가 가장 많은 읍면동은?" 에 대해 생성·실행된 SQL</sub></div>

프롬프트로 "선택한 영역만 봐"라고 부탁하는 방식이 아니다. 사용자가 영역을 지정한 상태에서는 서버가 실행 SQL을 검사해 범위 밖 조회를 차단한다. LLM이 지시를 잊거나 무시해도 선택 밖 데이터는 답변에 섞이지 않는다.

### 선택 영역이 왜 위험한지까지 진단한다

교차 격자를 세는 데서 그치지 않고, 선택 영역의 요인별 평균을 지역 전체 평균과 대조해 **무엇이 이 구역의 위험을 끌어올렸는지** 보여 준다.

<img src="docs/assets/selection-drivers.jpg" width="92%" alt="선택 영역의 원인 요인 진단 카드">

| 주요 원인 | 선택 평균 | 지역 평균 | 격차 |
|---|---|---|---|
| 파랑 (위해성) | 3.9m | 3.9m | **+2.3%p** |
| 침수면적 (취약성·민감도) | 697.7m² | 538.63m² | **+1.5%p** |
| 양식장 (노출성) | 924.51m² | 911.84m² | +0.3%p |

같은 카드에서 지수별 고위험 비율도 분해된다 — 종합 위험 16.1%, 위해성 10.2%, 노출성 87.1%, 취약성(민감도) 90.9%, 취약성(저감능력) 0%. 이 구역은 외력이 특별히 센 곳이 아니라 **노출 자산과 민감도가 몰린 곳**이라는 해석이 수치로 바로 나온다.

## 3. 보고서 문장에서 원자료까지, 104개 연결

`/보고서작성` 한 줄이면 7단계 파이프라인이 돌아간다.

```text
데이터 → 분석 → 시각화 → 서술 → 검증 → 조립 → 변환
```

![보고서 생성 파이프라인](docs/assets/demos/06-report-pipeline.gif)

<div align="center"><sub>실제 실행 — 수영구 보고서 1건이 <b>2분 6초</b>에 완료(05:42:13 → 05:44:19). DuckDB 조회 20회, GPKG 공간 레이어 반영, HWPX 변환 포함</sub></div>

완성된 보고서의 밑줄 친 문장을 누르면 그 문장의 근거가 열린다.

<img src="docs/assets/sentence-evidence-map.jpg" width="96%" alt="보고서 문장을 클릭하면 통계값·GPKG 필드·지도가 함께 연결되는 화면">

<div align="center"><sub>실제 실행 — 문장 → 통계값 → GPKG 필드 → 지도 필터가 한 화면에서 닫힌다</sub></div>

위 화면에서 일어난 일을 풀어 쓰면 이렇다.

1. 보고서 문장: *"3등급 격자가 375개로 전체의 84.7%를 차지"*
2. **일치한 통계값**: `위험성등급분포.3.count = 375`, `위험성등급분포.3.pct = 84.7`
3. **GPKG 원천 필드**: `FTR_IDN`, `SD_NM`, `SGG_NM`, `위험성지수_등급`
4. **지도에서 보기**를 누르면 지도가 3등급만 남긴 상태로 전환 — `375개 대상 · 375개 표시`

이 375라는 숫자는 [2절의 공간분석 화면 등급 필터](#2-지도에서-그린-영역이-sql-테이블이-된다)에 표시된 `3등급 375`와 같은 값이다. 지도 범례, 보고서 문장, 실행 SQL이 서로를 교차검증한다.

이 보고서에서 이런 연결이 **104개** 만들어졌고, 최종 수치 검증은 `통과`로 끝났다.

![보고서 편집과 문장별 근거](docs/assets/demos/07-report-evidence.gif)

Markdown으로 직접 고치거나 "정책 제언을 더 짧게"처럼 대화로 요청할 수 있고, 수정본은 새 버전으로 보존된다. 결과물은 Markdown과 HWPX로 내려받는다.

## 대화와 지도가 같은 상태를 공유한다

평가항목을 바꾸면 격자 색, 범례, 등급별 개수, 속성 테이블 컬럼이 한 번에 따라온다.

![평가항목과 등급별 공간분석](docs/assets/demos/03-spatial-analysis.gif)

<div align="center"><sub>실제 실행 — 종합 위험 → 취약성(민감도) → 해수면 상승. 해수면 상승은 443개 중 <b>73개만 평가 대상</b>이라 나머지는 "미평가"로 구분 표시된다</sub></div>

평가되지 않은 격자를 0등급이나 최저등급으로 뭉개지 않고 `미평가`로 따로 표시한다. 결측을 조용히 숫자로 바꾸면 그 순간부터 모든 하위 집계가 조용히 틀린다.

이 밖에 지역 비교, 위성영상 전환, Shapefile annotation 업로드, MCP 추천 차트, 분석 시나리오 저장·재실행, 지도 PNG 내보내기, 대화 세션 복원은 [기능 구현 상세](docs/FEATURES.ko.md)에 화면과 함께 정리했다.

## 실제 생성 보고서

에이전트가 생성한 부산광역시 수영구 연안재해 위험평가 보고서다. Markdown 분석 결과를 HWPX로 변환하고 PDF로 저장한 24쪽 결과물 전체는 [샘플 PDF](docs/assets/report-sample/coastal-hazard-report-sample.pdf)에서 볼 수 있다.

| 표지 | 종합 위험지도 | 읍면동별 위험순위 |
|:---:|:---:|:---:|
| [![보고서 표지](docs/assets/report-sample/report-cover.png)](docs/assets/report-sample/report-cover.png) | [![종합 위험지도](docs/assets/report-sample/report-risk-map.png)](docs/assets/report-sample/report-risk-map.png) | [![지역별 위험순위](docs/assets/report-sample/report-region-analysis.png)](docs/assets/report-sample/report-region-analysis.png) |

## 시스템 구조

```mermaid
flowchart LR
    U[사용자] --> N[Nginx Gateway]
    N --> A1[FastAPI 1]
    N --> A2[FastAPI 2]
    A1 --> Q[질의 서비스]
    A2 --> S[공간 서비스]
    Q --> D[(DuckDB)]
    S --> G[(GeoPackage)]
    S --> SG[selected_grid]
    SG --> Q
    A1 --> P[(PostgreSQL)]
    A2 --> P
    A1 --> R[(Redis / RQ)]
    A2 --> R
    R --> W[보고서 워커 x8]
    W --> L[LangGraph 파이프라인]
    A1 --> M[Data-Analyze-MCP]
    A2 --> M
    D --> UI[React UI]
    G --> UI
    L --> O[Markdown / HWPX]
    M --> C[추천 차트]
    O --> UI
    C --> UI
```

원본 DuckDB와 GeoPackage는 읽기 전용으로만 조회한다. 계정·세션·대화·분석 이력은 PostgreSQL에, 보고서 작업 상태는 Redis에, 산출물은 API와 워커가 공유하는 볼륨에 둔다.

| 구성요소 | 역할 |
|---|---|
| React 19 · TypeScript · Vite | 대화, 공간분석, 보고서 편집 UI |
| FastAPI · Python 3.12 | 인증, 질의, 공간, 이력, 관리자와 보고서 API (엔드포인트 55개) |
| DuckDB · GeoPackage | 정형 통계와 격자 기반 공간 조회 |
| PostgreSQL · Redis/RQ | 사용자 데이터 영속화와 비동기 작업 큐 |
| LangGraph | 보고서 분석·서술·검증·변환 파이프라인 |
| Data-Analyze-MCP | 조회 결과 기반 고급분석과 추천 시각화 |
| Nginx · Docker Compose | 단일 진입점, API 분산과 서비스 배포 |

## 빠른 시작

### 준비 사항

- Docker Engine과 Docker Compose
- 별도의 `Coastal-Assessment-Agent` 원본 분석 폴더 (DuckDB/Parquet 캐시, GeoPackage, 보고서 엔진 포함)

평가 원자료와 생성 산출물은 보안·용량 문제로 저장소에 포함하지 않는다. **저장소만 복제해서는 실제 기관 데이터를 재현할 수 없다.**

```bash
git clone https://github.com/chaeminyoon/coastal-hazard-agent.git
cd coastal-hazard-agent
cp .env.service.example .env.service
```

`.env.service`에서 다음 값을 실제 환경에 맞게 바꾼다.

```dotenv
COASTAL_AGENT_ROOT=/absolute/path/to/Coastal-Assessment-Agent
COASTAL_POSTGRES_PASSWORD=replace-me
COASTAL_DATABASE_URL=postgresql+psycopg://coastal:replace-me@postgres:5432/coastal
COASTAL_REDIS_PASSWORD=replace-me
COASTAL_REDIS_URL=redis://:replace-me@redis:6379/0
COASTAL_SESSION_SECRET=replace-with-at-least-32-random-characters
```

```bash
docker compose --env-file .env.service -f deploy/compose.service.yml up -d --build --scale worker=8

# 최초 관리자 생성
docker compose --env-file .env.service -f deploy/compose.service.yml run --rm api-1 \
  python -m coastal_web.admin_cli admin

# 상태 확인
curl http://127.0.0.1:8080/health/ready
```

기본 접속 주소는 `http://127.0.0.1:8080`이다. 사내망이나 외부 프록시로 제공할 때는 `COASTAL_HTTP_BIND`, `COASTAL_HTTP_PORT`, `COASTAL_ALLOWED_ORIGINS`를 함께 바꾼다. 외부 공개 환경은 TLS 프록시 뒤에서 `COASTAL_ENV=production`으로 실행해야 한다.

### 로컬 개발

프런트엔드는 **Node.js 24**를 사용한다. Node 26에서는 네이티브 `localStorage`가 jsdom을 가려 테스트가 깨진다.

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cd frontend && npm ci && npm run build && cd ..
```

MCP 고급분석 환경은 Linux에서 `./scripts/setup_mcp.sh`, Windows에서 `.\scripts\setup_mcp.ps1`로 별도 설치한다.

## 검증

2026-08-25, 운영 서버에서 실제로 돌린 결과다.

| 항목 | 결과 |
|---|---|
| 백엔드 Pytest (운영 컨테이너 이미지) | **184 passed, 1 skipped** (공개 저장소 CI에서는 `coastal_agent` 미포함으로 관련 통합 테스트 6건 skip) |
| 프런트엔드 Vitest (Node 24) | **101 passed** (`tsc --noEmit` + Vite 빌드 포함 CI 통과) |
| TypeScript `tsc --noEmit` + Vite 빌드 | 통과 (`index-5sv9OuZH.js` 439.14 kB / gzip 135.24 kB) |
| 실행 중인 FastAPI 컨테이너 2대 | Docker health check `healthy` |
| 보고서 1건 생성 (수영구) | 7단계 전 구간 **2분 6초**, DuckDB 조회 20회 |

```bash
python -m pytest -q          # 백엔드
cd frontend && npm test      # 프런트엔드 (Node 24)
```

백엔드 테스트는 `.env.service`의 운영 환경변수가 주입되지 않은 상태에서 실행해야 한다. 운영 값이 섞이면 인증·게이트웨이 관련 테스트가 실제 설정을 읽어 실패한다.

## 운영과 보안

- `.env`, API 키, 원본 `.xlsx`·`.gpkg`, 사용자 대화와 생성 산출물은 Git에 포함하지 않는다.
- PostgreSQL과 Redis는 Compose 내부 네트워크에만 두며 외부 포트를 열지 않는다.
- 컨테이너는 `read_only`, `cap_drop: ALL`, `no-new-privileges`로 실행한다.
- annotation 업로드는 ZIP 또는 `.shp·.shx·.dbf·.prj·.cpg` 묶음을 지원하며 최대 50MB·5,000개 피처로 제한한다.
- 만료 세션은 로그인 시 지연 정리하며 `scripts/purge_sessions.sh`를 정기 작업으로 실행할 수 있다.
- 위성 배경지도는 Esri World Imagery와 제공자 attribution을 사용한다.

```bash
./scripts/backup_service.sh --env-file .env.service --destination ./backups

./scripts/restore_service.sh --env-file .env.service \
  --backup-path ./backups/20260720-120000 --confirm-restore
```

복구는 현재 DB와 산출물을 교체하므로 `--confirm-restore`를 명시해야 한다.

## 데이터 지원 범위

- 현재 원자료는 **단일 평가 시점**이므로 시계열·버전 변화와 정기 알림은 계산하지 않는다. 시계열 비교에는 동일 스키마의 최소 두 평가 시점과 기준일 컬럼이 필요하다.
- 평가되지 않은 격자는 최저등급으로 대체하지 않고 `미평가`로 구분한다. 위 3절의 해수면 상승 사례처럼 443개 중 73개만 평가된 항목이 실제로 존재한다.
- 공간 영향권 분석은 GPKG 교차 격자와 DuckDB 원자료를 `FTR_IDN`으로 결합한다.
- 인구·고령인구는 명, 건물은 ㎡, 대피소는 원자료 단위로 집계한다.

## 프로젝트 구조

```text
backend/coastal_web/   FastAPI API와 질의·공간·보고서 서비스
frontend/src/          React 대화 UI와 공간분석 화면
tests/                 백엔드 API·서비스 회귀 테스트
docs/                  기능 문서, 데모와 샘플 보고서
deploy/                Docker 이미지, Compose와 Nginx 설정
migrations/            PostgreSQL Alembic 마이그레이션
scripts/               MCP 설치, 세션 정리, 백업·복구 스크립트
```

## 관련 프로젝트

- `Analyze-Report-Agent` *(비공개 보고서 생성 엔진)* — 원자료 분석, 수치 검증과 Markdown/HWPX 보고서 생성 파이프라인
- [Data-Analyze-MCP](https://github.com/chaeminyoon/Data-Analyze-MCP) — 자연어 기반 데이터 분석·전처리·시각화 MCP 서버

## 문서

- [기능 구현 상세 (한국어)](docs/FEATURES.ko.md) · [Feature Details (English)](docs/FEATURES.md)
- [실제 생성 보고서 PDF](docs/assets/report-sample/coastal-hazard-report-sample.pdf)

<sub>실제 업무 데이터를 공개하지 않고도 연안재해 분석 서비스의 구조와 구현 방식을 검토할 수 있도록 구성한 포트폴리오 프로젝트다. 이 문서의 모든 화면과 수치는 목업이 아니라 운영 서버 실행 결과다.</sub>
