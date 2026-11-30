---
layout: page
title: About
icon: fas fa-info-circle
order: 5
mermaid: true
---

> **[Engineer Profile]**
> 대규모 엔터프라이즈 백엔드 시스템, 클라우드 및 온프레미스 인프라 자동화, 데이터베이스 성능 튜닝, 그리고 온디바이스 AI 및 모바일 브릿지 아키텍처를 설계하고 구현하는 소프트웨어 엔지니어 **DEV LION (`madmaxbunny`)**입니다.

---

## 1. 엔지니어링 철학 (Engineering Philosophy)

복잡한 비즈니스 요구사항과 레거시 제약 조건 속에서도 **측정 가능한 성능 개선**, **재현 가능한 인프라 자동화**, **장애에 강한(Resilient) 시스템 아키텍처**를 구축하는 데 집중합니다.

- **Root-Cause Verification**: 표면적인 우회 조치에 그치지 않고 커널, 네트워크 패킷, JVM 바이트코드, DB 시스템 뷰(`sys.dm_tran_locks`, `sp_who2`) 수준까지 원인을 추적하여 재발을 방지합니다.
- **Zero-Friction Automation**: 반복되는 빌드·배포·모니터링 작업을 Jenkins Pipeline, Docker Compose, SSH Direct-Deploy, Procrun 데몬화 스크립트로 표준화하여 운영 비용을 최소화합니다.
- **Pragmatic Architecture**: 클라우드(AWS EC2/Lightsail)부터 폐쇄망 엔터프라이즈(JEUS, MS SQL, EWS, GitLab CE), 임베디드 엣지 디바이스(Raspberry Pi 5 + JNI C++ Whisper, Wearable Bridge)까지 환경에 최적화된 기술 스택을 선택합니다.

---

## 2. 핵심 기술 도메인 (Core Domains & Tech Stack)

```mermaid
graph LR
    A["DEV LION Architecture"] --> B["Backend & Distributed Systems"]
    A --> C["Infrastructure & DevOps"]
    A --> D["Database & Observability"]
    A --> E["AI, Edge & Mobile Systems"]

    B --> B1["Java 21 / Spring Boot 3.3"]
    B --> B2["Spring Security 6 / JWT / WebFlux"]
    B --> B3["MyBatis Batch / JPA / EWS"]

    C --> C1["AWS EC2 & Lightsail / Linux"]
    C --> C2["Docker / Nginx / Tomcat / JEUS 8"]
    C --> C3["Jenkins / GitLab CE / Let's Encrypt"]

    D --> D1["MS SQL / PostgreSQL / MySQL / Oracle"]
    D --> D2["InfluxDB / Elasticsearch (ELK)"]
    D --> D3["Prometheus / Grafana / JMeter"]

    E --> E1["Model Context Protocol (MCP)"]
    E --> E2["Whisper JNI (C++) / OpenAI LLM"]
    E --> E3["Android (Kotlin/Compose) / React Native"]
```

| 도메인 | 주요 기술 및 엔지니어링 역량 |
| :--- | :--- |
| **Backend & Enterprise** | Java (8/17/21 LTS), Spring Boot 3.x, Spring WebFlux, Spring Security 6 (JWT), Spring Data JPA, MyBatis, Apache HttpClient 커넥션 풀 최적화, Microsoft Exchange(EWS) 연동 |
| **Infrastructure & DevOps** | AWS (EC2, Lightsail), Docker & Docker Compose, Nginx Reverse Proxy, Apache Tomcat 9, TmaxSoft JEUS 8, GitLab CE Omnibus, Jenkins CI/CD, Apache Commons Daemon (Procrun) |
| **Database & Search** | MS SQL Server (Lock/Deadlock 진단 및 튜닝), Oracle (PL/SQL, Trigger), PostgreSQL 15, MySQL 8, InfluxDB 2.x (시계열 데이터 파이프라인), Elasticsearch Query DSL & Aggregations |
| **Observability & Security** | Prometheus & Micrometer, Grafana, Apache JMeter 부하 테스트, Filebeat + mod_jk(jkstatus) 파싱 모니터링, SSL/TLS Pinning, HTTP/2 Rapid Reset (CVE-2023-44487) 비침투 진단 |
| **AI & Mobile / Edge** | Model Context Protocol (MCP) Java Server, Raspberry Pi 5 온디바이스 음성 비서 (`whisper.cpp` JNI + LLM Intent Routing), Android (Jetpack Compose, MediaSession Wearable Bridge), React Native (CodePush OTA) |

---

## 3. 블로그 아카이브 구성 (Blog Architecture)

본 기술 블로그의 모든 아티클은 실무 설계, 트러블슈팅, 성능 검증을 기반으로 다음 4대 대분류 카테고리로 체계화되어 있습니다.

1. **[Backend & Enterprise](/categories/backend-enterprise/)**: Java/Spring Boot 아키텍처, HTTP 커넥션 풀링, 인증·보안, 대용량 배치 및 엔터프라이즈 연동
2. **[Infrastructure & DevOps](/categories/infrastructure-devops/)**: 클라우드 인프라 구축, 컨테이너 오케스트레이션, CI/CD 파이프라인, 모니터링 및 보안 진단
3. **[Database & Data Engineering](/categories/database-data-engineering/)**: RDBMS 락/데드락 트러블슈팅, 시계열 데이터베이스(InfluxDB), Elasticsearch 검색·집계 최적화
4. **[AI & Mobile Engineering](/categories/ai-mobile-engineering/)**: AI 에이전트 프로토콜(MCP), 온디바이스 AI 파이프라인, Android 및 React Native 네이티브 아키텍처

---

## 4. Links & Contact

- **GitHub**: [https://github.com/madmaxbunny](https://github.com/madmaxbunny)
- **Projects Portfolio**: [주요 엔지니어링 프로젝트 아키텍처 보기](/projects/)
- **RSS Feed**: [https://madmaxbunny.github.io/feed.xml](/feed.xml)
