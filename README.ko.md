<div align="center">

<p align="center">
  <a href="README.md">English</a> | <a href="README.ko.md">한국어</a>
</p>

# Coastal Hazard Intelligence Agent

**지도에서 그린 영역이 SQL 제약이 되고, 보고서의 모든 문장이 원자료까지 되짚어지는 연안재해 분석 서비스**

<p align="center">
  <a href="https://coastal-hazard-demo.onrender.com/"><img src="https://img.shields.io/badge/Live_Demo-Render_(EN)-0EA5E9?logo=render&logoColor=white" alt="Live Demo"></a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/FastAPI-service-009688?logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=111" alt="React 19">
  <a href="https://github.com/chaeminyoon/coastal-hazard-agent/actions/workflows/ci.yml"><img src="https://github.com/chaeminyoon/coastal-hazard-agent/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/output-Markdown_%2B_HWPX-2563EB" alt="Markdown + HWPX">
</p>

**[Live Demo 바로 체험하기 (English · Render Free)](https://coastal-hazard-demo.onrender.com/)** *(무료 티어 15분 미방문 시 절전 — 첫 접속 시 약 30~60초 기동)*

> **데모 버전 안내:** 아래 스크린샷·GIF·PDF는 부산 수영구(443개 격자) **한국어 운영 서버**의 실제 실행 캡처이며, 상단 [Render Live Demo](https://coastal-hazard-demo.onrender.com/)는 비공개 국가 데이터와 LLM API 키 없이도 누구나 기능을 체험할 수 있도록 `Bayview` 72셀 합성 데이터를 생성해 **100% 영문으로 구동되는 공개 데모 버전**([demo_mode.py](backend/coastal_web/demo_mode.py))입니다.

[라이브 데모](https://coastal-hazard-demo.onrender.com/) · [핵심](#1-답변의-모든-수치는-실행된-sql에서-나온다) · [범위 강제](#2-지도에서-그린-영역이-sql-테이블이-된다) · [역추적](#3-보고서-문장에서-원자료까지-104개-연결) · [구조](#시스템-구조) · [시작](#빠른-시작) · [검증](#검증)

<img src="docs/assets/spatial-analysis-satellite.jpg" width="92%" alt="위성영상 위에 표시된 부산 수영구 연안재해 위험 격자 443개">

</div>

연안재해 분석은 통계표, 공간 격자, 차트, 보고서가 서로 다른 도구에 흩어져 있습니다. 지도에서 위험 구역을 찾아도 그 구역만 따로 집계하려면 GIS에서 격자를 추출해 다시 통계 도구로 옮겨야 하고, 보고서에 숫자를 옮겨 적는 순간 그 숫자가 어느 조회에서 나왔는지 추적이 끊깁니다.

이 시스템은 그 단절을 없앱니다. 자연어로 질문하면 읽기 전용 DuckDB와 GeoPackage를 직접 조회하고, 지도에서 그린 영역은 후속 질의의 SQL 대상 테이블 자체를 바꾸며, 생성된 보고서는 문장마다 근거 통계·실행 SQL·GPKG 필드·지도 위치로 역추적됩니다.

**LLM은 문장을 서술하고, 모든 수치는 실행된 SQL에서 가져옵니다.** 생성된 초안 문장은 조립 전에 원자료와 결정적으로 대조되며, 검증을 통과하지 못한 문장은 보고서에 실리지 않습니다.

## 한눈에 보기

|  |  |  |
|---|---|---|
| **55**개 API 엔드포인트 | **30**개 평가항목 (복합지수 5 + 개별요인 25) | **7**단계 보고서 파이프라인 |
| **7,917** LOC 백엔드 · **6,258** LOC 프런트 | DuckDB + GeoPackage 읽기 전용 | **107** 프런트 테스트 + **187** 백엔드 단위 테스트 |
| API 2대 · 워커 8대 · Nginx 단일 진입점 | 서버 강제 `selected_grid` SQL 범위 제한 | Markdown · HWPX · 지도 PNG 출력 |

아래 화면과 수치는 모두 **2026-08-25 운영 서버에서 실제로 실행해 얻은 결과**입니다. 대상 지역은 부산광역시 수영구(격자 443개)로 통일했고, 저장소에 포함된 [샘플 보고서 PDF](docs/assets/report-sample/coastal-hazard-report-sample.pdf)와 같은 지역이라 서로 교차검증됩니다.

---

## 1. 답변의 모든 수치는 실행된 SQL에서 나온다

"수영구에서 고위험 비율이 가장 높은 읍면동 5곳"을 물으면, 에이전트는 바로 답하지 않고 **먼저 지표 정의를 확인합니다.**

![DuckDB 데이터 질의와 SQL 근거](docs/assets/demos/01-data-query.gif)

<div align="center"><sub>실제 실행: 질문 → 지표 확인 → 답변 → 원본 결과표 → 실행 SQL</sub></div>

"고위험 비율"은 분모가 두 가지입니다. 읍면동 자체 격자 대비인지, 상위 지역 전체 고위험 격자 대비인지에 따라 순위가 뒤집힙니다. 그래서 서버는 분자·분모·단위를 명시한 두 산식을 제시하고 사용자가 선택할 때까지 SQL을 실행하지 않습니다.

선택 후 실행된 결과(`high_risk_ratio`)는 다음과 같습니다.

| region | high_risk_count | total_count | high_risk_pct |
|---|---:|---:|---:|
| 남천2동 | 12 | 56 | **21.4** |
| 민락동 | 28 | 172 | 16.3 |
| 광안2동 | 10 | 66 | 15.2 |
| 남천1동 | 6 | 70 | 8.6 |
| 광안1동 | 0 | 22 | 0 |

답변 카드에는 요약 문장, 인라인 차트, 원본 결과표, 그리고 이 표를 만든 SQL이 함께 남습니다.

## 2. 지도에서 그린 영역이 SQL 테이블이 된다

지도에서 영역을 그리면 화면 레이어만 필터링되는 것이 아니라, **후속 질의의 조회 대상 SQL 테이블 자체가 바뀝니다.**

![지도에서 영역 선택](docs/assets/demos/09-selection-analysis.gif)

<div align="center"><sub>실제 실행: 드래그로 지정한 영역이 GPKG 격자 342개와 교차, 평균 3.16등급, 4·5등급 55개(16.1%)</sub></div>

선택한 격자 ID는 서버에 `selected_grid`로 등록됩니다. 이후 대화에서 나온 질의는 `grid`가 아니라 `selected_grid`를 조회합니다.

![선택 영역으로 범위가 강제된 SQL](docs/assets/demos/13-scoped-sql.gif)

```sql
SELECT "ADM_NM", COUNT(*) AS 고위험_격자수
FROM selected_grid                     -- grid 가 아니라 서버가 강제한 selected_grid
WHERE "SD_NM" = '부산광역시'
  AND "SGG_NM" = '수영구'
  AND CAST("위험성지수_등급" AS INT) BETWEEN 4 AND 5
GROUP BY "ADM_NM"
ORDER BY 고위험_격자수 DESC
LIMIT 1
```

<div align="center"><sub>실제 실행: "선택한 영역에서 고위험 격자가 가장 많은 읍면동은?"에 대해 생성·실행된 SQL</sub></div>

프롬프트로 "선택한 영역만 봐"라고 지시하는 방식 대신, 사용자가 영역을 지정한 상태에서는 서버가 실행 SQL을 검사해 범위 밖 테이블 조회를 차단합니다.

### 선택 영역이 왜 위험한지까지 진단한다

교차 격자를 세는 데서 그치지 않고, 선택 영역의 요인별 값을 지역 전체 기준선과 대조해 **무엇이 이 구역의 위험을 끌어올렸는지** 보여 줍니다.

<img src="docs/assets/selection-drivers.jpg" width="92%" alt="선택 영역의 원인 요인 진단 카드">

| 주요 원인 | 선택 평균 | 지역 평균 | 고위험(4·5등급) 비율 격차 (선택 − 지역) |
|---|---:|---:|---:|
| 파랑 (위해성) | 3.9m | 3.9m | **+2.3%p** |
| 침수면적 (취약성·민감도) | 697.7m² | 538.63m² | **+1.5%p** |
| 양식장 (노출성) | 924.51m² | 911.84m² | +0.3%p |

*참고: 앞 두 열은 원자료 물리량 평균(`m`, `m²`)이고, 마지막 열은 해당 요인의 4·5등급 고위험 격자 비율 차이(`선택 영역 % − 지역 전체 %`)입니다. 전체 평균이 비슷해 보여도 고위험 꼬리 구간 집중도를 분리해 확인할 수 있습니다.*

같은 카드에서 지수별 고위험 비율도 분해됩니다(종합 위험 16.1%, 위해성 10.2%, 노출성 87.1%, 취약성(민감도) 90.9%, 취약성(저감능력) 0%). 이 구역은 외력이 특별히 센 곳이 아니라 노출 자산과 민감도가 몰린 곳이라는 해석이 수치로 바로 드러납니다.

## 3. 보고서 문장에서 원자료까지, 104개 연결

`/보고서작성` 한 줄이면 Redis/RQ를 통해 비동기 7단계 LangGraph 파이프라인이 실행됩니다.

```text
데이터 → 분석 → 시각화 → 서술 → 검증 → 조립 → 변환
```

![보고서 생성 파이프라인](docs/assets/demos/06-report-pipeline.gif)

<div align="center"><sub>실제 실행: 수영구 보고서 1건이 <b>2분 6초</b>에 완료(05:42:13 → 05:44:19). DuckDB 조회 20회, GPKG 공간 레이어 반영, HWPX 변환 포함</sub></div>

완성된 보고서의 밑줄 친 문장을 누르면 그 문장의 근거가 열립니다.

<img src="docs/assets/sentence-evidence-map.jpg" width="96%" alt="보고서 문장을 클릭하면 통계값·GPKG 필드·지도가 함께 연결되는 화면">

<div align="center"><sub>실제 실행: 문장 → 통계값 → GPKG 필드 → 지도 필터가 한 화면에서 연결</sub></div>

위 화면에서 일어난 추적 과정은 다음과 같습니다.

1. **보고서 문장**: *"3등급 격자가 375개로 전체의 84.7%를 차지"*
2. **일치한 통계값**: `위험성등급분포.3.count = 375`, `위험성등급분포.3.pct = 84.7`
3. **GPKG 원천 필드**: `FTR_IDN`, `SD_NM`, `SGG_NM`, `위험성지수_등급`
4. **지도에서 보기**를 누르면 지도가 3등급만 남긴 상태로 전환(`375개 대상 · 375개 표시`)

이 375라는 숫자는 위 문장-근거 추적 화면(`sentence-evidence-map.jpg`)과 공간분석 등급 필터(`03-spatial-analysis.gif`)에 표시되는 `3등급 375`와 정확히 일치합니다. 지도 범례, 보고서 문장, 실행 SQL이 서로를 교차검증합니다.

이 보고서에서 이런 연결이 **104개** 만들어졌고, 최종 수치 검증은 `통과`로 끝났습니다.

![보고서 편집과 문장별 근거](docs/assets/demos/07-report-evidence.gif)

Markdown으로 직접 고치거나 "정책 제언을 더 짧게"처럼 대화로 수정 요청할 수 있으며, 수정본은 원자료 대조 검증을 거쳐 새 버전(`_v2`, `_v3`)으로 저장됩니다. 결과물은 Markdown과 HWPX로 내려받습니다.

## 4. 대화와 지도가 같은 상태를 공유한다

평가항목을 바꾸면 격자 색, 범례, 등급별 개수, 속성 테이블 컬럼이 한 번에 동기화됩니다.

![평가항목과 등급별 공간분석](docs/assets/demos/03-spatial-analysis.gif)

<div align="center"><sub>실제 실행: 종합 위험 → 취약성(민감도) → 해수면 상승. 해수면 상승은 443개 중 <b>73개만 평가 대상</b>이라 나머지는 "미평가"로 구분 표시</sub></div>

평가되지 않은 격자를 0등급이나 최저등급으로 대체하지 않고 `미평가`로 따로 표시합니다.

이 밖에 지역 비교, 위성영상 전환, Shapefile annotation 업로드, MCP 추천 차트, 분석 시나리오 저장·재실행, 지도 PNG 내보내기, 대화 세션 복원은 [기능 구현 상세](docs/FEATURES.ko.md)에 화면과 함께 정리했습니다.

## 실제 생성 보고서

에이전트가 생성한 부산광역시 수영구 연안재해 위험평가 보고서입니다. Markdown 분석 결과를 HWPX로 변환하고 PDF로 저장한 24쪽 결과물 전체는 [샘플 PDF](docs/assets/report-sample/coastal-hazard-report-sample.pdf)에서 볼 수 있습니다.

| 표지 | 종합 위험지도 | 읍면동별 위험순위 |
|:---:|:---:|:---:|
| [![보고서 표지](docs/assets/report-sample/report-cover.png)](docs/assets/report-sample/report-cover.png) | [![종합 위험지도](docs/assets/report-sample/report-risk-map.png)](docs/assets/report-sample/report-risk-map.png) | [![지역별 위험순위](docs/assets/report-sample/report-region-analysis.png)](docs/assets/report-sample/report-region-analysis.png) |

## 시스템 구조

```mermaid
flowchart LR
    U[사용자] --> N[Nginx Gateway]
    N --> API[FastAPI 복제본 x2]
    API --> Q[질의 서비스]
    API --> S[공간 서비스]
    Q --> D[(DuckDB)]
    S --> G[(GeoPackage)]
    S --> SG[selected_grid]
    SG --> Q
    API --> P[(PostgreSQL)]
    API --> R[(Redis / RQ)]
    R --> W[보고서 워커 x8]
    W --> L[LangGraph 파이프라인]
    API --> M[Data-Analyze-MCP]
    D --> UI[React UI]
    G --> UI
    L --> O[Markdown / HWPX]
    M --> C[추천 차트]
    O --> UI
    C --> UI
```

동일한 stateless FastAPI 복제본 2대가 Nginx 뒤에서 질의·공간·보고서 서비스를 함께 처리합니다. 원본 DuckDB와 GeoPackage는 읽기 전용으로만 조회하며, 계정·세션·대화·분석 이력은 PostgreSQL에, 보고서 작업 상태는 Redis에, 산출물은 API와 워커가 공유하는 볼륨에 둡니다.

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

### 1분 로컬 체험 (합성 데이터 데모 모드)

원본 `Coastal-Assessment-Agent` 데이터셋이 공개 저장소에서 제외되어 있으므로, 프런트엔드를 빌드한 뒤 결정론적 72셀 합성 GeoPackage + Parquet 격자로 전체 UI + API를 오프라인 실행할 수 있습니다(`COASTAL_DEMO_MODE=1`).

```bash
cd frontend && npm ci && npm run build && cd ..
pip install -r requirements.demo.txt
python scripts/run_demo.py
```

Uvicorn 직접 실행 또는 단일 컨테이너 Docker 데모 실행:

```bash
COASTAL_DEMO_MODE=1 uvicorn coastal_web.main:app --app-dir backend --reload

# 단일 컨테이너 Docker 데모 (UI + API)
docker build -f deploy/Dockerfile.demo -t coastal-hazard-demo .
docker run --rm -p 10000:10000 coastal-hazard-demo
```

#### Render 무료 티어 배포 ($0, 신용카드 등록 불필요)

실제 라이브 데모([coastal-hazard-demo.onrender.com](https://coastal-hazard-demo.onrender.com/))는 저장소 루트의 [render.yaml](render.yaml)과 경량 데모 의존성([requirements.demo.txt](requirements.demo.txt)) 기반 [deploy/Dockerfile.demo](deploy/Dockerfile.demo)로 배포되어 있습니다(최대 RSS ~335 MB / Render 무료 상한 512 MB).

1. Render에서 **New + → Blueprint**(또는 **Web Service**)를 선택하고 이 GitHub 저장소를 연결합니다.
2. **Free** 플랜($0, 카드 불필요)으로 자동 빌드·배포됩니다(15분 미방문 시 절전, 재접속 시 약 30~60초 후 자동 기동).

**Hugging Face PRO** 계정에서 Docker Space(`2 vCPU / 16 GB RAM`, 48시간 절전; 신규 Docker Space 생성은 PRO 구독 필요)로 배포하려면 아래 스크립트를 사용합니다.

```bash
HF_TOKEN=<your_write_token> ./scripts/deploy_hf_space.sh <hf_username>/<space_name>
```

합성 지역(`Bayview Harbor District`, `Bayview Lighthouse District`)에서 100% 영문 UI로 검증할 수 있는 기능은 다음과 같습니다.
- `sea_level_rise` 지표의 미평가(`null`) 격자를 포함한 공간 GeoJSON 레이어 서빙, 핫스팟·반경 분석, 지도 PNG 내보내기
- Polygon 선택 영역(`selected_grid`)과 시군구 기준 집단(`grid`)을 대조하는 DuckDB 범위 한정 SQL 질의 및 인프로세스 MCP 통계·시각화
- 7단계 비동기 보고서 파이프라인, matplotlib 지도 생성, 직접 편집/섹션 수정, 문장 단위 SQL 계보(Provenance) 검증

#### 공개 데모 버전 vs 운영 환경 차이

| 구분 | 공개 라이브 데모 (`COASTAL_DEMO_MODE=1`) | 운영 배포 환경 (`compose.service.yml`) |
|---|---|---|
| **데이터셋** | 결정론적 72셀 합성 격자 (`Bayview`, [demo_mode.py](backend/coastal_web/demo_mode.py)가 `COASTAL_ARTIFACT_ROOT/demo_data`에 생성) | 비공개 국가 연안재해 GeoPackage 및 DuckDB/Parquet 캐시 (`Coastal-Assessment-Agent`) |
| **SQL 질의 · 수정** | 오프라인 `DemoQueryEngine` + 결정론적 `demo_ask` / `demo_revise_section` (API 키 불필요) | 실 LLM Text-to-SQL 및 LangGraph 검증·섹션 재작성 |
| **MCP 시각화** | `DemoMcpAnalysisService` (`matplotlib` + `pandas` 자동/10종 차트) | 독립 `Data-Analyze-MCP` FastMCP 서브프로세스 (`.venv-mcp`) |
| **지도 내보내기** | 실제 GPKG 단계구분도 PNG + 타일 차단 시 벡터 격자 배경 폴백 | `contextily` 위성영상·OSM 타일 배경 합성 |
| **출력 · 런타임** | Markdown + `risk_map.png` + 문장 계보 / 단일 컨테이너 Render Free (512 MB RAM) | Markdown + 한글(HWPX) 변환 / PostgreSQL + Redis/RQ + 워커 8대 |

### 운영 환경 실행 (원본 분석 패키지 연동)

#### 준비 사항

- Docker Engine과 Docker Compose
- 별도의 `Coastal-Assessment-Agent` 원본 분석 폴더 (DuckDB/Parquet 캐시, GeoPackage, 보고서 엔진 포함 — 보안·용량 문제로 공개 저장소에서 제외)

```bash
git clone https://github.com/chaeminyoon/coastal-hazard-agent.git
cd coastal-hazard-agent
cp .env.service.example .env.service
# .env.service에 COASTAL_AGENT_ROOT, Postgres/Redis 비밀번호, 32자 이상 COASTAL_SESSION_SECRET 입력

docker compose --env-file .env.service -f deploy/compose.service.yml up -d --build --scale worker=8

# 최초 관리자 생성
docker compose --env-file .env.service -f deploy/compose.service.yml run --rm api-1 \
  python -m coastal_web.admin_cli admin

curl http://127.0.0.1:8080/health/ready
```

### 로컬 개발

프런트엔드는 **Node.js 24**(`>=24.14.0`)를 사용합니다.

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cd frontend && npm ci && npm run build && cd ..
```

## 검증

| 항목 | 결과 | 비고 |
|---|---|---|
| GitHub Actions 프런트엔드 CI (Node 24) | **7개 파일 · 107 passed** | 영·국문 데모 모드 테스트, `tsc --noEmit` 및 Vite 프로덕션 빌드 포함 |
| GitHub Actions 백엔드 CI (Python 3.12) | **187 passed, 7 skipped** | `test_demo_mode.py` 포함, 비공개 `coastal_agent` 엔진 및 PostgreSQL 통합 테스트는 미존재 시 skip |
| 운영 컨테이너 실측 (2026-08-25) | **184 passed, 1 skipped** · 보고서 2분 6초 | 전체 엔진·데이터가 연결된 실서버 기준 |

```bash
python -m pytest -q tests     # 백엔드 단위·API 회귀 테스트
cd frontend && npm test      # 프런트엔드 Vitest (Node 24)
```

## 운영과 보안

- `.env*`, API 키, 원본 `.xlsx`·`.gpkg`, 사용자 대화와 생성 산출물은 Git에서 제외됩니다.
- PostgreSQL과 Redis는 Compose 내부 네트워크에만 두며 외부 포트를 열지 않습니다.
- 서비스 컨테이너는 `read_only`, `cap_drop: ALL`, `no-new-privileges`로 실행합니다.
- Shapefile annotation 업로드는 기하/좌표계 검증과 함께 50MB·5,000개 피처 상한을 적용합니다.
- 백업/복구 스크립트는 DB와 산출물 교체를 막기 위해 `--confirm-restore` 확인 플래그를 요구합니다.

## 프로젝트 구조

```text
backend/coastal_web/
  demo_mode.py         72셀 합성 GPKG/Parquet 생성, 오프라인 SQL·보고서·MCP 차트 엔진
  api.py / services.py FastAPI 라우터, 공간 엔진, SQL 범위 강제, 계보 추적 및 영·국문 로케일
frontend/src/          React 대화 UI, 영·국문 i18n, Leaflet 공간분석 및 보고서 편집기
tests/                 백엔드 API·서비스 및 test_demo_mode.py 회귀 테스트
docs/                  기능 문서, 데모 GIF 및 샘플 보고서 PDF
deploy/                Docker 이미지, Dockerfile.demo, Compose와 Nginx 설정
render.yaml            Render Free ($0) Docker 블루프린트
requirements.demo.txt  512 MB 데모 런타임용 경량 Python 의존성
migrations/            PostgreSQL Alembic 마이그레이션
scripts/               run_demo.py 실행기, deploy_hf_space.sh, MCP·백업 스크립트
```

## 관련 프로젝트 및 문서

- `Analyze-Report-Agent` *(비공개 보고서 생성 엔진)*: 원자료 분석, 수치 검증과 Markdown/HWPX 보고서 생성 파이프라인
- [Data-Analyze-MCP](https://github.com/chaeminyoon/Data-Analyze-MCP): 자연어 기반 데이터 분석·전처리·시각화 MCP 서버
- [Feature Details (English)](docs/FEATURES.md) · [기능 구현 상세 (한국어)](docs/FEATURES.ko.md)
- [실제 생성 보고서 PDF](docs/assets/report-sample/coastal-hazard-report-sample.pdf)

## 라이선스

포트폴리오 검토용으로 공개되었습니다([LICENSE](LICENSE) 참고). 이 문서의 모든 화면과 수치는 목업이 아닌 운영 서버 실행 결과입니다.
