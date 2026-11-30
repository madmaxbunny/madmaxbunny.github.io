---
title: "Apache JMeter 기반 대용량 트래픽 부하 테스트 설계: Thread Group·CSV 파라미터화·성능 지표 분석"
date: 2022-11-08 23:50:03 +0900
categories:
  - Infrastructure & DevOps
  - Observability & Monitoring
tags:
  - jmeter
  - load-testing
  - performance
  - benchmark
  - QA
description: "Apache JMeter 5.x를 활용하여 실제 운영 트래픽 패턴을 모사하는 Thread Group, Ramp-up Period, CSV Data Set 동적 파라미터, 세션 쿠키 유지 및 TPS/Latency 분석 기법을 정리합니다."
---

> **[핵심 요약]**
> 프로덕션 배포 전 시스템의 임계 처리량(TPS)과 병목 구간을 검증하기 위한 **Apache JMeter** 부하 테스트 시나리오 설계 가이드입니다. 가상 사용자 유입 속도를 제어하는 `Thread Group(Ramp-up Period)` 산정 방식부터 캐시 히트 왜곡을 방지하는 `CSV Data Set Config` 멀티 파라미터 주입, 인증 세션을 유지하는 `HTTP Cookie Manager`, 그리고 리스너 리포트 분석법을 다룹니다.

---

## 1. 부하 테스트 시나리오 설계의 핵심: Thread Group

JMeter에서 부하의 형태를 결정하는 가장 기본 단위는 **Thread Group**입니다. 단순히 동시 접속자 수만 높이는 것이 아니라 트래픽 유입 기울기(`Ramp-up period`)를 정교하게 설정해야 실제 서비스의 트래픽 스파이크와 지속 부하를 정확히 재현할 수 있습니다.

![JMeter Thread Group 설정](/assets/img/posts/img_118_01.png)

### 주요 파라미터 및 부하량 산정 공식

1. **Number of Threads (users)**: 동시에 생성할 가상 사용자(스레드) 수입니다.
2. **Ramp-up period (seconds)**: 전체 가상 사용자가 모두 활성화되기까지 걸리는 유입 시간입니다.
   - 예: `Threads = 6`, `Ramp-up = 60` $\rightarrow$ 60초 동안 6명의 유저가 순차 진입하므로 **평균 10초마다 1명의 신규 세션**이 추가됩니다.
   - 예: `Threads = 100`, `Ramp-up = 10`, `Loop Count = 5` $\rightarrow$ **0.1초마다 1명씩 10초 동안 100명이 진입**하며, 각 스레드가 5회 요청을 반복하여 총 500건의 트랜잭션을 발생시킵니다.
3. **Ramp-up 설정 시 주의점**: `Ramp-up`을 `0` 또는 지나치게 짧게 설정하면 테스트 시작 직후 Cold-start 상태의 WAS 커넥션 풀과 스레드가 동시에 초기화되면서 실제 목표 RPS보다 과도한 순간 충격(Spike)이 가해집니다. 단계적으로 부하를 올리는 점진적 Ramp-up을 권장합니다.

---

## 2. HTTP Request Sampler와 동적 변수 바인딩

`Add > Sampler > HTTP Request`를 추가하여 대상 서버의 프로토콜(`https`), 도메인/IP, 포트, 엔드포인트 경로(`Path`)를 정의합니다.

![JMeter HTTP Request Sampler 설정](/assets/img/posts/img_118_02.png)

동일한 정적 파라미터(예: 동일한 사번 `emp_id=1001`)로만 수만 번 요청을 보내면 **DB 버퍼 캐시(Buffer Cache)나 애플리케이션 로컬 캐시에 100% 히트(Cache Hit)**되어 실제 운영 환경보다 성능이 과대평가됩니다. 이를 방지하기 위해 요청 파라미터에 `${emp_id}`와 같은 JMeter 변수 표현식을 바인딩합니다.

---

## 3. CSV Data Set Config를 활용한 멀티 파라미터 주입

스레드마다, 그리고 루프 회차마다 서로 다른 사용자 계정이나 조회 키를 주입하기 위해 `Add > Config Element > CSV Data Set Config`를 구성합니다.

![CSV Data Set Config 설정](/assets/img/posts/img_118_03.png)

![파라미터 데이터 텍스트 파일 구성 예시](/assets/img/posts/img_118_04.png)

### 핵심 설정 항목
- **Filename**: 테스트 데이터 파일 경로 (`.csv` 또는 개행으로 구분된 `.txt` 파일 모두 지원).
- **Variable Names**: 파일의 각 컬럼 값을 매핑할 변수명(예: `emp_id` 또는 `user_id,user_pw`). HTTP Request Sampler에서 `${emp_id}`로 참조합니다.
- **Delimiter**: 한 줄에 여러 컬럼이 존재할 때의 구분자(기본값 `,`).
- **Recycle on EOF / Stop thread on EOF**: 파일 끝에 도달했을 때 처음부터 다시 순환(`True`)할지, 해당 스레드를 종료할지 결정합니다.
- **Sharing mode**: `All threads`로 설정하면 모든 가상 사용자 스레드가 파일의 라인을 순차적으로 나누어 소비하므로 중복 없는 고유 요청을 재현할 수 있습니다.

---

## 4. 상태 유지(Stateful) 세션을 위한 HTTP Cookie Manager

로그인(`POST /login`) 후 발급된 `JSESSIONID`나 인증 쿠키를 후속 비즈니스 API 호출에서도 유지해야 하는 시나리오에서는 `Add > Config Element > HTTP Cookie Manager`를 Thread Group 하위에 추가합니다.

![HTTP Cookie Manager 추가](/assets/img/posts/img_118_05.png)

- 별도의 헤더 추출 정규식을 작성하지 않아도, **각 Thread(가상 유저)별로 독립된 쿠키 저장소(Cookie Store)가 자동 할당**되어 서버의 `Set-Cookie` 응답을 후속 요청에 자동으로 포함합니다.

---

## 5. Listener를 통한 성능 지표(TPS, Latency, Error Rate) 분석

테스트 실행 결과와 병목 지점을 분석하기 위해 목적에 맞는 Listener를 조합합니다.

![View Results Tree 및 리스너 구성](/assets/img/posts/img_118_06.png)

| Listener 유형 | 주요 확인 지표 및 활용 목적 |
| :--- | :--- |
| **Summary Report** | 전체 요청 수(`# Samples`), 평균/최소/최대 응답 시간(ms), 표준편차(`Std. Dev.`), **오류율(`Error %`)**, **초당 처리량(`Throughput` / TPS)**을 한눈에 집계합니다. |
| **Response Time Graph** | 시간 축에 따른 응답 지연 시간(Latency) 추이를 시각화하여 특정 시점(GC 발생, DB 락 대기 등)의 응답 시간 튀는 현상(Spike)을 포착합니다. |
| **View Results in Table** | 개별 샘플 요청의 발생 시각, 응답 시간, 바이트 크기, 성공 여부를 테이블 형태로 정밀 추적합니다. |
| **View Results Tree** | 실패한 요청의 실제 Request Header/Body와 서버의 Response Body(에러 스택트레이스)를 디버깅할 때 사용합니다. |

> **대규모 부하 발생 시 주의사항**: `View Results Tree`나 그래프 리스너는 모든 응답 전문을 JMeter JVM 힙 메모리에 적재하므로, 수천 TPS 이상의 고부하 테스트를 실행할 때는 리스너 UI를 비활성화하고 **CLI Non-GUI 모드(`jmeter -n -t test.jmx -l result.jtl -e -o ./report`)**로 실행해야 JMeter 자체의 OOM 및 클라이언트 병목을 방지할 수 있습니다.
