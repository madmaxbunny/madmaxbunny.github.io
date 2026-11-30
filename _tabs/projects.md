---
layout: page
title: Projects
icon: fas fa-layer-group
order: 4
mermaid: true
---

> **[Engineering Portfolio]**
> 백엔드 시스템, 시계열 금융 데이터 파이프라인, AI 에이전트(MCP) 및 온디바이스 음성 비서, 웨어러블 브릿지, 인프라 관측성 도구 등 직접 설계하고 구현한 주요 엔지니어링 프로젝트 포트폴리오입니다.

---

## 1. AI & Edge Computing Systems

### 1.1 AiSpeaker4 — Raspberry Pi 5 온디바이스 STT & LLM 스마트홈 음성 비서
- **Repository**: [github.com/madmaxbunny/AiSpeaker](https://github.com/madmaxbunny/AiSpeaker)
- **Tech Stack**: `Java 21`, `JNI (whisper.cpp)`, `Picovoice Porcupine`, `OpenAI ChatGPT API`, `Google Cloud TTS`, `Philips Hue API`, `Raspberry Pi 5 (Debian 12)`, `systemd`, `Python 3`
- **핵심 아키텍처 및 성과**:
  - **저지연 오디오 파이프라인**: USB 마이크 단일 캡처 자원을 웨이크워드 엔진(Porcupine)과 녹음기(`AutoRecorder`) 간에 충돌 없이 스위칭하고, 동적 노이즈 캘리브레이션·프리엠파시스(`AudioPreprocessor`) 전처리를 거쳐 로컬 C++ `whisper.cpp` JNI 바인딩으로 50~60ms 내 추론을 수행합니다.
  - **Intent Routing & 비동기 재생**: LLM 프롬프트 기반 의도 분류를 통해 스마트홈 조명(Philips Hue) 제어와 자연어 응답 합성을 분기하며, `AsyncWavPlayer`로 비동기 오디오 출력을 처리합니다.
  - **SSH Direct-Deploy & Hardware Spec Governance**: 무거운 CI/CD 에이전트 없이 `rsync` + 원격 Maven 빌드 + `systemd` 재시작을 15~30초 내에 완료하는 `deploy.sh`와 `hardware_spec.yaml` 기반 실시간 CPU 온도·메모리 스로틀링 감시 체계를 구축했습니다.

### 1.2 MyMcpServer & McpBase — Java 기반 Model Context Protocol (MCP) 서버 프레임워크
- **Repository**: [github.com/madmaxbunny/MyMcpServer](https://github.com/madmaxbunny/MyMcpServer) / [github.com/madmaxbunny/McpBase](https://github.com/madmaxbunny/McpBase)
- **Tech Stack**: `Java 17`, `Maven / Gradle`, `JSON-RPC 2.0`, `Jackson`, `SLF4J / Logback`
- **핵심 아키텍처 및 성과**:
  - LLM 에이전트(Claude Desktop 등)와 로컬/엔터프라이즈 도구를 연결하는 **Model Context Protocol (MCP)** 표준의 JSON-RPC 2.0 메시지 계층을 순수 Java로 구현했습니다.
  - `ToolRegistry`, `ResourceRegistry`, `PromptRegistry`를 분리하여 도구 실행(`tools/call`), 시스템 리소스 노출(`resources/read`), 구조화된 프롬프트 템플릿(`prompts/get`)을 확장성 있게 등록·관리합니다.
  - Standard I/O(`stdio`) 통신 스트림에서 로그 오염으로 인한 JSON-RPC 파싱 오류를 방지하기 위해 전용 `logback.xml`과 비동기 이벤트 로깅 파이프라인을 설계했습니다.

---

## 2. Backend & Financial Data Engineering

### 2.1 AutoStock — 한국투자증권(KIS) 선물 시세 실시간 수집 및 InfluxDB 시계열 파이프라인
- **Repository**: [github.com/madmaxbunny/AutoStock](https://github.com/madmaxbunny/AutoStock)
- **Tech Stack**: `Java 17`, `Spring Boot`, `Spring WebFlux (WebClient)`, `InfluxDB 2.x`, `Docker Compose`, `AWS Lightsail`
- **핵심 아키텍처 및 성과**:
  - **논블로킹 시세 수집기**: 한국투자증권 Open API의 OAuth2 접근 토큰을 자동 발급·갱신하고, `WebClient`를 통해 1초 주기로 선물 호가 및 체결 시세를 수집합니다.
  - **시계열 데이터 모델링**: 수집된 틱 데이터를 InfluxDB Measurement/Tag/Field 스키마로 매핑하여 실시간 차트 조회 및 백테스팅 쿼리 성능을 극대화했습니다.
  - **멀티 프로파일 & 클라우드 배포**: `local`, `dev`, `test`, `prod` 환경별 프로파일 격리와 AWS Lightsail 컨테이너 배포 자동화를 구현했습니다.

### 2.2 Premium Todo Platform (Full-Stack REST API & Jetpack Compose Android App)
- **Repository**: [github.com/madmaxbunny/TodoList](https://github.com/madmaxbunny/TodoList) / [github.com/madmaxbunny/TodoList_Android](https://github.com/madmaxbunny/TodoList_Android)
- **Tech Stack**: `Java 21`, `Spring Boot 3.3`, `Spring Security 6`, `JJWT 0.12.5`, `PostgreSQL 15`, `Docker Multi-stage Build`, `Kotlin 1.9`, `Jetpack Compose (Material 3)`, `Retrofit2 / OkHttp3`, `Coroutines & StateFlow`
- **핵심 아키텍처 및 성과**:
  - **Stateless JWT 백엔드**: Spring Security 6 필터 체인(`JwtAuthenticationFilter`)과 BCrypt 암호화를 기반으로 상태 비저장 인증 아키텍처 및 Swagger OpenAPI 3.0 명세를 구축했습니다.
  - **모던 안드로이드 클라이언트**: Jetpack Compose와 MVVM + Repository 패턴, `StateFlow` 기반 단방향 데이터 플로우(UDF), OkHttp `AuthInterceptor`를 통한 자동 토큰 주입 및 로컬 필터 상태 영속화를 구현했습니다.

### 2.3 Crawling — Chrome DevTools 디버깅 세션 연동형 Java Selenium 크롤러
- **Repository**: [github.com/madmaxbunny/Crawling](https://github.com/madmaxbunny/Crawling)
- **Tech Stack**: `Java 21`, `Selenium WebDriver 4`, `Chrome DevTools Protocol (Port 9222)`, `Maven`
- **핵심 아키텍처 및 성과**:
  - 2FA 및 복잡한 인증이 걸린 웹 서비스의 기존 브라우저 로그인 세션(`--remote-debugging-port=9222`)에 Java WebDriver를 직접 어태치하여 인증 우회 없이 안전하게 데이터를 수집합니다.
  - Rate Limiting, 동적 DOM 대기(`Explicit Wait`), 무한 스크롤 제어, CSRF 토큰 및 쿠키 동기화 모듈을 캡슐화했습니다.

---

## 3. Infrastructure, Observability & Security

### 3.1 JkstatusMonitoring — Apache mod_jk (jkstatus) 파싱 및 ELK Filebeat 연동 에이전트
- **Repository**: [github.com/madmaxbunny/JkstatusMonitoring](https://github.com/madmaxbunny/JkstatusMonitoring)
- **Tech Stack**: `Java`, `Spring Boot`, `Apache mod_jk`, `Filebeat`, `Elasticsearch / Kibana`
- **핵심 아키텍처 및 성과**:
  - 엔터프라이즈 WEB(Apache) - WAS(Tomcat/JEUS) 연동 환경에서 `jkstatus` XML/상태 페이지를 주기적으로 수집·파싱하여 워커 노드의 활성화 상태, 에러 카운트, 커넥션 풀 부하를 구조화된 로그로 변환하고 Elastic Stack(Filebeat)으로 전송합니다.

### 3.2 CVE-2023-44487 — HTTP/2 Rapid Reset 취약점 비침투 진단 도구
- **Repository**: [github.com/madmaxbunny/CVE-2023-44487](https://github.com/madmaxbunny/CVE-2023-44487)
- **Tech Stack**: `Python 3`, `HTTP/2 (h2 / httpx)`, `Docker`
- **핵심 아키텍처 및 성과**:
  - 대상 웹 서버의 운영 가용성에 영향을 주지 않고(Non-invasive) HTTP/2 다운그레이드 여부와 단일 스트림 생성 후 `RST_STREAM` 프레임 처리 동작만을 검증하여 CVE-2023-44487 DDoS 취약점 노출 여부를 CSV 리포트로 출력합니다.

---

## 4. Mobile & Wearable Systems

### 4.1 Fit3Proxy — Galaxy Fit3 웨어러블 2D 매트릭스 제어 브릿지
- **Repository**: [github.com/madmaxbunny/Fit3Proxy](https://github.com/madmaxbunny/Fit3Proxy)
- **Tech Stack**: `Kotlin`, `Android Foreground Service`, `MediaSession`, `Notification Channel / RemoteInput`, `FCM Push API`, `GitHub Releases In-App Updater`
- **핵심 아키텍처 및 성과**:
  - 서드파티 앱 설치가 제한된 Galaxy Fit3 스마트밴드의 기본 **미디어 컨트롤러(`MediaSession`)**와 **알림 액션(`Notification.Action`)**을 역발상으로 활용하여, 손목에서 Play/Pause/Next/Prev/Volume 버튼만으로 다중 IoT 슬롯의 2D 매트릭스 `(slotIndex, levelIndex)`를 제어하고 메타데이터 전광판으로 실시간 상태를 피드백하는 브릿지 아키텍처를 구현했습니다.
  - GitHub Releases API와 `PackageInstaller`를 연동한 자체 인앱 업데이트 파이프라인 및 FCM 토큰 등록 모듈을 내장했습니다.

### 4.2 SafeEarpick — 위험 권한 없는 순수 Kotlin 무선 이어픽 뷰어
- **Repository**: [github.com/madmaxbunny/SafeEarpick](https://github.com/madmaxbunny/SafeEarpick)
- **Tech Stack**: `Kotlin`, `Android SDK 35` (`minSdk 26`), `UDP DatagramSocket`, `ConnectivityManager`, `MediaStore`, `Material 3`
- **핵심 아키텍처 및 성과**:
  - 2달러대 무선 비주얼 이어픽의 불투명한 중국산 벤더 앱을 대체하기 위해, 로컬 AP 안의 UDP JPEG 수신만 남긴 순수 Kotlin 뷰어로 재구현했습니다.
  - 인터넷 capability를 제거한 Wi-Fi 요청으로 프로세스를 오프라인 AP에 고정하고, `BekenTxin`과 `ViiBeken` 헤더를 자동 판별합니다. G-센서 포트 `52219`를 세션 동안 유지해 약 1분 내 펌웨어 종료를 막습니다.
  - 위험 런타임 권한 0개, 네이티브 `.so` 0개, AndroidX 직접 의존성 3종으로 통신 범위를 기기 AP 안으로 한정했습니다. 사진 저장은 사용자가 셔터를 누를 때만 `MediaStore`로 수행합니다.
