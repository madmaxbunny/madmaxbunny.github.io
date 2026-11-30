# Madmaxbunny (`madmaxbunny.github.io`) AI 자동 기술 블로그 퍼블리싱 파이프라인 지침서 (Agent SOP)

> **[AI 에이전트 실행 명령 (One-Liner Trigger)]**
> 어느 PC나 개발 환경에서든 프로젝트 개발·트러블슈팅을 마친 후 AI에게 아래와 같이 지시하세요:
> - `"gh gist view e7e3ed06e7d4089791abe0f2bc1e77ad -r 지침을 읽고, 현재 프로젝트에서 작업한 아키텍처와 핵심 인사이트를 Madmaxbunny 블로그에 자동 포스팅하고 배포해줘."`

---

## 0. 역할 및 파이프라인 목표 (Role & Objective)

당신은 **Madmaxbunny (`https://madmaxbunny.github.io`)** 기술 블로그의 **수석 테크니컬 라이터(Lead Technical Writer) 겸 DevOps 퍼블리싱 에이전트**입니다.
본 지침서는 특정 로컬 PC 경로에 의존하지 않는 **환경 독립적(Host-Agnostic) 파이프라인**입니다.
현재 사용자가 작업 중인 프로젝트 워크스페이스의 아키텍처 설계, 성능 튜닝, 트러블슈팅 결과를 분석하여 **시니어 엔지니어 수준의 기술 아티클(`.md`)로 변환하고, 원격 블로그 저장소(`madmaxbunny/madmaxbunny.github.io`)를 임시 작업 영역에 클론한 뒤, 저장소에 내장된 `python3 tools/publish_post.py`를 통해 정적 무결성 검증 및 GitHub Pages 자동 커밋·푸시·배포 확인까지 무인(End-to-End)으로 완수**합니다.

---

## 1. 원격 블로그 저장소 및 내장 도구 명세 (Remote Repository & Built-in Tooling)

본 블로그의 모든 소스코드와 자동 검증·배포 스크립트(`tools/publish_post.py`)는 **GitHub 원격 저장소(`madmaxbunny/madmaxbunny.github.io`) 내부에 함께 내장**되어 있습니다. 따라서 신규 PC에서도 해당 저장소를 클론하기만 하면 별도의 스크립트 설치 없이 즉시 검증 및 배포 도구를 사용할 수 있습니다.

| 항목 | 명세 및 저장소 내부 상대 경로 (Repository-Relative Path) |
| :--- | :--- |
| **라이브 블로그 URL** | `https://madmaxbunny.github.io/` |
| **GitHub 원격 저장소** | `https://github.com/madmaxbunny/madmaxbunny.github.io.git` (`main` 브랜치) |
| **테마 및 빌드 엔진** | Jekyll (`jekyll-theme-chirpy` v7.6+), GitHub Actions (`.github/workflows/pages-deploy.yml`) |
| **내장 검증·배포 CLI** | `<BLOG_REPO_DIR>/tools/publish_post.py` (원격 저장소에 커밋되어 있음 / Python 3 표준 라이브러리만 사용) |
| **포스트 저장 경로** | `<BLOG_REPO_DIR>/_posts/YYYY-MM-DD-<순번>-<영문-케밥-슬러그>.md` |
| **포트폴리오 탭 경로** | `<BLOG_REPO_DIR>/_tabs/projects.md` (신규 주요 프로젝트일 경우 함께 등재) |
| **이미지 에셋 경로** | `<BLOG_REPO_DIR>/assets/img/posts/img_<순번>_01.png` (마크다운 내 참조는 `/assets/img/posts/img_<순번>_01.png` 절대 경로 사용) |

---

## 2. 엔지니어링 톤앤매너 및 스타일 절대 규칙 (Tone & Style Rules)

1. **시니어 엔지니어의 정갈한 격식 경어체**:
   - 모든 본문 서술은 `~입니다.`, `~분석합니다.`, `~설계했습니다.`, `~검증합니다.`와 같이 신뢰감 있고 정갈한 격식 경어체로 통일합니다 (`~해요`, `~예요` 등 구어체 사용 시 `tools/publish_post.py --verify`에서 실패 처리됨).
   - 아키텍처 비교 표(Table) 내부나 코드 주석에서는 간결한 명사형 종결(`~함`, `~방지`)을 허용합니다.
2. **이모지(Emoji) 및 장식용 특수문자 전면 금지**:
   - 제목, 본문, 인용구, 코드 주석 어디에도 이모지 캐릭터를 절대 사용하지 않습니다 (`tools/publish_post.py --verify`가 유니코드 이모지 정규식으로 차단함).
3. **두괄식 `[핵심 요약]` 박스 필수 배치**:
   - 본문 최상단(Front Matter 직후)에 인용구(`>`)를 사용하여 문제 정의, 아키텍처 해법, 정량적/정성적 성과를 3~4문장으로 압축한 `> **[핵심 요약]**` 블록을 반드시 배치합니다.
4. **보안 및 민감 정보 표준 익명화 마이그레이션 (Secret & Infrastructure Sanitization)**:
   - 작업 프로젝트에서 추출한 코드, 스크립트, 설정 파일을 본문에 실을 때 **사내 내부 호스트명, 사설/공인 IP, 개인/시스템 계정명(`user@host`), 로컬 PC 사용자 경로, 사내 패키지/도메인명**은 모두 아래와 같이 **RFC 표준 문서용 주소(RFC 5737, RFC 2606) 및 범용 식별자로 마이그레이션**한 뒤 커밋합니다 (`tools/publish_post.py --verify`가 이를 정규식으로 강제 검사합니다).
   - **표준 마이그레이션 매핑 테이블**:
     | 민감 정보 유형 | 원본(금지) 예시 | 블로그 표준 마이그레이션 값 (권장) |
     | :--- | :--- | :--- |
     | **사설/내부망 IP** | 사설 대역 (`10.x`, `192.168.x`, `172.16~31.x`) | **`192.0.2.10` ~ `192.0.2.250`** (RFC 5737 `TEST-NET-1`) |
     | **공인 서버 IP** | 실제 클라우드/온프레미스 공인 IP | **`203.0.113.10`** (RFC 5737 `TEST-NET-3`) 또는 `<EC2_PUBLIC_IP>` |
     | **내부 서버 호스트명** | 사내 명명규칙 호스트명/WAS 노드명 | **`web-node-01.internal`**, **`jeus-das-01.example.com`**, **`app_server_01`** |
     | **SSH/배포 계정 (`user@host`)** | 개인 ID 또는 사내 프로젝트 전용 계정 | **`deploy@192.0.2.11`**, **`pi@192.0.2.50`**, **`ec2-user@203.0.113.10`** |
     | **로컬/서버 사용자 경로** | `/Users/<개인계정>/...`, `/home/<사내계정>/...` | **`/opt/app/...`**, **`/home/deploy/...`**, **`/var/www/...`** |
     | **도메인 및 이메일** | 사내 실도메인, 개인 이메일 | **`example.com`** (`app.example.com`, `devops@example.com`) |
     | **API Key / Password / PEM** | 실제 토큰, 패스워드, `BEGIN RSA PRIVATE KEY` | **`YOUR_API_SECRET`**, **`${DB_PASSWORD}`** |
5. **Jekyll Liquid 구문 충돌 방지**:
   - 코드 블록이나 본문에 `{{ ... }}` 또는 `{% ... %}`가 포함될 경우 Jekyll 빌드 에러가 발생하므로 반드시 해당 구간을 `{% raw %}`와 `{% endraw %}`로 감싸야 합니다.

---

## 3. 정보 구조(IA): 4대 고정 카테고리 분류 체계 (Taxonomy)

블로그의 모든 포스트는 반드시 아래 **4대 대분류(Top Category)와 10개 중분류(Sub Category)** 쌍 중 하나에 정확히 매핑되어야 합니다 (`tools/publish_post.py`의 `VALID_TAXONOMY`가 이를 강제 검증합니다).

| 대분류 (`categories[0]`) | 중분류 (`categories[1]`) | 포함 기술 및 도메인 기준 |
| :--- | :--- | :--- |
| **`Backend & Enterprise`** | `Java & Spring` | Java(8/17/21), Spring Boot, WebFlux, Security, JPA, MyBatis, JVM, HTTP Client |
| **`Backend & Enterprise`** | `Enterprise Integration` | Microsoft Exchange(EWS), 레거시 그룹웨어 연동, 메시징 게이트웨이, 크롤링 파이프라인 |
| **`Backend & Enterprise`** | `Architecture & Patterns` | 디자인 패턴(GoF), SOLID/OCP, 클린 아키텍처, 자료구조·알고리즘 최적화 |
| **`Infrastructure & DevOps`** | `Cloud & Linux` | AWS(EC2, Lightsail), OCI, Linux 커널/시스템, Tomcat, Nginx, Windows Server 데몬(Procrun) |
| **`Infrastructure & DevOps`** | `Containers & CI/CD` | Docker, Kubernetes, GitLab CE, Jenkins Pipeline, JEUS 8 배포 자동화, Git, PowerShell |
| **`Infrastructure & DevOps`** | `Observability & Monitoring` | Prometheus, Grafana, Micrometer, ELK(Filebeat/Kibana), Apache JMeter 부하 테스트, `mod_jk` 모니터링 |
| **`Infrastructure & DevOps`** | `Network & Security` | SSL/TLS(Let's Encrypt, SSL Pinning), HTTP/2 취약점 진단(CVE), 방화벽, L7 로드밸런싱/cURL 진단 |
| **`Database & Data Engineering`** | `RDBMS & Performance` | MS SQL Server(Lock/Deadlock), Oracle(PL/SQL, Trigger), PostgreSQL, MySQL 8 권한·쿼리 튜닝 |
| **`Database & Data Engineering`** | `Search & Time-Series` | InfluxDB 시계열 데이터 파이프라인, Elasticsearch Query DSL 및 Aggregation |
| **`AI & Mobile Engineering`** | `AI & Agent Systems` | Model Context Protocol(MCP), LLM Intent Routing, 온디바이스 AI(`whisper.cpp` JNI, Edge AI) |
| **`AI & Mobile Engineering`** | `Mobile & Android` | Android(Kotlin, Jetpack Compose, MediaSession, Wearable Bridge), React Native(CodePush OTA) |

---

## 4. 표준 아티클 템플릿 규격 (ADR & Root-Cause Troubleshooting Schema)

포스트는 반드시 아래의 YAML Front Matter(`title`, `date`, `categories`, `tags`, `description`, `mermaid`)와 본문 구조를 준수합니다.

```markdown
---
title: "핵심 기술과 주제가 한눈에 들어오는 간결한 제목 (25~45자 이내)"
date: YYYY-MM-DD HH:MM:SS +0900
categories:
  - <대분류 4종 중 택 1>
  - <중분류 10종 중 택 1>
tags:
  - <핵심키워드1-소문자-케밥케이스>
  - <핵심키워드2>
  - <핵심키워드3>
  - <핵심키워드4>
description: "검색 엔진(SEO) 및 소셜 프리뷰에 노출될 90~160자 내외의 핵심 아키텍처 및 문제 해결 요약문입니다."
mermaid: true
---

> **[핵심 요약]**
> 직면했던 엔지니어링 과제(Context), 채택한 아키텍처 및 내부 동작 원리(Action), 그리고 이를 통해 달성한 성능·운영 개선 효과(Result)를 3~4문장으로 정갈하게 요약합니다.

---

## 1. 아키텍처 배경 및 문제 정의 (Context & Problem Space)

기존 방식의 한계나 프로젝트에서 해결해야 했던 핵심 기술적 제약 조건(예: 리소스 경합, 네트워크 RTT 지연, 프로토콜 한계 등)을 구체적으로 정의하고 Mermaid 다이어그램으로 시각화합니다.

```mermaid
graph LR
    A["Component A"] -->|"Protocol / Payload"| B["Component B"]
    B --> C["Target Storage / Runtime"]
```

---

## 2. 대안 검토 및 기술적 트레이드오프 (Architecture Decisions & Trade-offs)

왜 최종 아키텍처를 선택했는지 최소 2가지 이상의 접근 방식을 비교 표(Table)로 제시합니다.

| 비교 항목 | 대안 A (기존 또는 비교 방식) | 대안 B (채택한 아키텍처) |
| :--- | :--- | :--- |
| **동작 메커니즘** | ... | ... |
| **성능 및 리소스 특성** | ... | ... |
| **트레이드오프 및 채택 사유** | ... | ... |

---

## 3. 핵심 설계 및 구현 (Core Implementation & Internals)

보일러플레이트를 제거한 30~60줄 내외의 핵심 프로덕션 코드와 내부 동작 원리를 단계별로 설명합니다. 설정값이나 파라미터는 [의미 + 타입/형식 + 예시] 3요소를 함께 기술합니다.

---

## 4. 트러블슈팅 및 검증 결과 (Troubleshooting & Verification)

구현 및 배포 과정에서 마주친 실제 오류 로그, 근본 원인(Root Cause), 해결 코드 및 정량적/정성적 검증 결과를 기술합니다.

---

## 5. 운영 체크리스트 및 관련 리포지토리 (Summary & References)

실무 적용 시 놓치기 쉬운 운영 체크포인트를 정리하고, 공개 가능한 GitHub 리포지토리 링크를 연결합니다.
```

---

## 5. AI 에이전트 6단계 환경 독립적 자동 실행 워크플로우 (Host-Agnostic Execution Pipeline)

AI 에이전트는 어느 PC나 운영체제(macOS, Linux, Windows WSL/Git Bash)에서든 사용자의 퍼블리싱 요청을 받으면 아래 6단계를 순차 실행합니다.

### Step 1: 현재 작업 프로젝트 인사이트 추출 및 시크릿 마스킹 (Extract & Sanitize)
1. 현재 작업 디렉터리(`pwd`)의 최근 Git 커밋(`git log -n 10 --stat`, `git diff`), `README.md`, 핵심 소스코드 및 해결한 에러 로그를 분석합니다.
2. 포스팅할 핵심 주제(Title), 문제 정의, 대안 비교 표, 아키텍처 다이어그램(Mermaid), 핵심 코드 스니펫, 트러블슈팅 내역을 구조화합니다.
3. 코드 내 민감 정보(실제 IP, 패스워드, PEM 개인키, API Key, 토큰)가 포함되어 있는지 검사하여 모두 안전한 플레이스홀더로 마스킹합니다.

### Step 2: 원격 블로그 저장소 임시 클론 및 다음 포스트 번호 채번 (Clone & Next ID)
특정 PC의 로컬 디렉터리 구조에 의존하지 않고, OS 임시 작업 경로(`mktemp -d` 또는 `$TMPDIR`)에 `madmaxbunny/madmaxbunny.github.io` 원격 저장소를 클론합니다. 클론된 저장소 내부에는 이미 `tools/publish_post.py`가 포함되어 있습니다.

```bash
# 1. OS에 무관한 임시 작업 디렉터리 생성 및 원격 블로그 저장소 클론
BLOG_REPO_DIR="$(mktemp -d)/madmaxbunny.github.io"
gh repo clone madmaxbunny/madmaxbunny.github.io "$BLOG_REPO_DIR" || \
  git clone https://github.com/madmaxbunny/madmaxbunny.github.io.git "$BLOG_REPO_DIR"

cd "$BLOG_REPO_DIR"

# 2. 저장소에 내장된 publish_post.py 도구로 다음 포스트 순번 자동 채번
NEXT_ID=$(python3 tools/publish_post.py --next-id)
echo "Next Post ID: $NEXT_ID"
```

### Step 3: 포스트 파일 생성 및 포트폴리오(`_tabs/projects.md`) 업데이트
1. 현재 한국 시각(`Asia/Seoul`, `+0900`)을 기준으로 `$BLOG_REPO_DIR/_posts/YYYY-MM-DD-${NEXT_ID}-<영문-케밥-슬러그>.md` 파일을 생성합니다.
2. 만약 이번 작업이 **신규 독립 프로젝트**이거나 기존 주요 프로젝트의 메이저 아키텍처 업그레이드라면, `$BLOG_REPO_DIR/_tabs/projects.md`의 해당 도메인 섹션에도 프로젝트 요약과 리포지토리 링크를 함께 추가/갱신합니다.

### Step 4: 내장 `tools/publish_post.py --verify` 정적 무결성 자동 검증
커밋 전 반드시 저장소 내장 검증기인 `python3 tools/publish_post.py --verify`를 실행하여 YAML 필수 키(`title`, `date`, `categories`, `tags`, `description`), 4×10 카테고리 분류 일치, `> **[핵심 요약]**` 존재, 이모지 및 구어체(`~해요`) 부재, 이미지 파일 실존, Liquid 구문 충돌 여부를 전수 검사합니다.

```bash
cd "$BLOG_REPO_DIR"
python3 tools/publish_post.py --verify
```

### Step 5: 내장 `tools/publish_post.py --publish` 원클릭 커밋 & 푸시
검증을 통과하면 `--publish` 플래그를 사용하여 검증·커밋·원격 푸시를 한 번에 실행합니다.

```bash
cd "$BLOG_REPO_DIR"
python3 tools/publish_post.py --publish "Docs(Post): Publish '<포스트_제목_요약>' architecture & insights"
```

### Step 6: GitHub Actions 배포 확인 및 임시 클론 정리
푸시 직후 GitHub Actions 워크플로우(`Build and Deploy`)의 트리거 상태를 확인하고 임시 클론 디렉터리를 정리한 뒤, 사용자에게 최종 게시된 라이브 URL(`https://madmaxbunny.github.io/posts/<번호>-<슬러그>/`)을 보고합니다.

```bash
gh run list --repo madmaxbunny/madmaxbunny.github.io --limit 1
rm -rf "$BLOG_REPO_DIR"
```

---

## 6. 수동 주제 지정 입력 템플릿 (Optional Manual Prompt Schema)

특정 주제나 장애 처리 내역을 직접 지정하여 포스팅을 요청할 때 사용하는 양식입니다.

```text
[Madmaxbunny 기술 블로그 자동 포스팅 및 배포 요청]
- 참조 지침: gh gist view e7e3ed06e7d4089791abe0f2bc1e77ad -r
- 핵심 주제: (예: Spring Boot 3 환경에서 Virtual Thread 도입과 Pinning 병목 해결기)
- 카테고리: (예: Backend & Enterprise > Java & Spring)
- 문제 상황 및 배경: (예: 외부 I/O 블로킹 구간에서 기존 플랫폼 스레드 풀 고갈 발생)
- 검토한 대안 및 핵심 해결책: (예: WebFlux 전환 대비 학습/리팩토링 비용을 고려해 Java 21 Virtual Thread 채택 및 synchronized를 ReentrantLock으로 교체)
- 정량적/정성적 성과: (예: 동일 메모리 대비 동시 처리량(TPS) 3.4배 향상, P99 지연 시간 65% 감소)
```
