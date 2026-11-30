---
title: "Spring Boot 3 & Micrometer 기반 Prometheus·Grafana 관측성(Observability) 파이프라인 구축"
date: 2024-06-07 23:52:56 +0900
categories:
  - Infrastructure & DevOps
  - Observability & Monitoring
tags:
  - prometheus
  - grafana
  - spring-boot
  - micrometer
  - actuator
  - observability
description: "Spring Boot Actuator와 Micrometer를 통해 JVM 및 커스텀 비즈니스 메트릭을 노출하고, Prometheus Pull 스크래핑과 Grafana 대시보드로 실시간 모니터링 체계를 구축하는 아키텍처 가이드입니다."
mermaid: true
---

> **[핵심 요약]**
> 분산 백엔드 환경에서 애플리케이션의 상태와 성능 병목을 실시간으로 가시화하기 위해 Spring Boot Actuator + Micrometer, Prometheus(시계열 수집), Grafana(시각화 및 알림)를 연동하는 아키텍처를 정리합니다. 특히 커스텀 메트릭 설계와 Swagger(Springfox/Springdoc) 공존 시 발생하는 엔드포인트 충돌 트러블슈팅을 함께 다룹니다.

---

## 1. 아키텍처 개요: Pull 기반 메트릭 파이프라인

전통적인 에이전트 Push 방식과 달리 **Prometheus**는 대상 타겟의 HTTP 엔드포인트(`/actuator/prometheus`)를 주기적으로 폴링(Pull)하여 시계열 메트릭을 수집합니다. 이 구조는 모니터링 서버 장애가 애플리케이션 스레드 블로킹으로 전파되지 않으며, 서비스 디스커버리와 결합해 유연하게 확장됩니다.

```mermaid
graph LR
    subgraph SpringBoot["Spring Boot Application"]
        App["Business Logic"] --> Micrometer["Micrometer Registry"]
        JVM["JVM / HikariCP / Tomcat"] --> Micrometer
        Micrometer --> Actuator["/actuator/prometheus"]
    end

    Prometheus["Prometheus Server (TSDB)"] -->|"HTTP Pull (15s interval)"| Actuator
    Grafana["Grafana Dashboard"] -->|"PromQL Query"| Prometheus
```

---

## 2. Spring Boot Actuator & Micrometer 설정

### 2.1 의존성 구성 (`build.gradle`)

Spring Boot에서 Prometheus 포맷(OpenMetrics)으로 메트릭을 노출하려면 `spring-boot-starter-actuator`와 함께 브릿지 모듈인 `micrometer-registry-prometheus`가 필요합니다.

```groovy
dependencies {
    implementation 'org.springframework.boot:spring-boot-starter-actuator'
    runtimeOnly 'io.micrometer:micrometer-registry-prometheus'
}
```

### 2.2 `application.yml` 메트릭 노출 및 공통 태그 설정

운영 환경에서는 보안상 모든 Actuator 엔드포인트를 열지 않고 `health`, `info`, `prometheus`만 제한적으로 노출하며, 다중 인스턴스 구분을 위해 `application` 공통 태그를 부여합니다.

```yaml
management:
  server:
    port: 9091 # 운영 API 포트(8080)와 내부 관리용 포트를 분리하여 외부 노출 차단
  endpoints:
    web:
      exposure:
        include: health, info, prometheus
  metrics:
    tags:
      application: ${spring.application.name:devlion-api}
    distribution:
      percentiles-histogram:
        http.server.requests: true # P95, P99 응답 시간 히스토그램 버킷 활성화
```

---

## 3. 커스텀 비즈니스 메트릭 계측 (`MeterRegistry`)

JVM 힙 메모리, GC 일시 정지 시간, HikariCP 커넥션 풀 상태(`hikaricp_connections_active`), Tomcat 스레드 사용량은 기본 제공됩니다. 여기에 주문 처리량, 외부 API 호출 실패율 등 도메인 핵심 지표를 추가하려면 `MeterRegistry` 또는 `@Timed`, `@Counted` 어노테이션을 활용합니다.

```java
package org.devlion.monitoring;

import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import io.micrometer.core.instrument.Timer;
import org.springframework.stereotype.Component;

import java.util.concurrent.TimeUnit;

@Component
public class ExternalApiMetrics {

    private final Counter failureCounter;
    private final Timer executionTimer;

    public ExternalApiMetrics(MeterRegistry registry) {
        this.failureCounter = Counter.builder("external.api.failures")
                .description("외부 게이트웨이 API 호출 실패 누적 건수")
                .tag("provider", "kis-open-api")
                .register(registry);

        this.executionTimer = Timer.builder("external.api.latency")
                .description("외부 게이트웨이 API 응답 소요 시간")
                .publishPercentileHistogram()
                .register(registry);
    }

    public void recordFailure() {
        failureCounter.increment();
    }

    public void recordLatency(long durationMs) {
        executionTimer.record(durationMs, TimeUnit.MILLISECONDS);
    }
}
```

---

## 4. Prometheus 서버 구성 및 기동

### 4.1 `prometheus.yml` 스크래핑 정의

```yaml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: 'spring-boot-actuator'
    metrics_path: '/actuator/prometheus'
    scrape_interval: 10s
    static_configs:
      - targets: ['10.0.1.15:9091', '10.0.1.16:9091']
        labels:
          env: 'production'
```

### 4.2 서버 실행 (Windows / Linux / Docker)

```bash
# Windows 바이너리 직접 기동 시
prometheus.exe --config.file=prometheus.yml --web.listen-address=:9090

# Docker 컨테이너 기동 시
docker run -d --name prometheus \
  -p 9090:9090 \
  -v $(pwd)/prometheus.yml:/etc/prometheus/prometheus.yml:ro \
  prom/prometheus:latest
```

---

## 5. Grafana 대시보드 연동 및 핵심 PromQL 쿼리

Grafana(기본 포트 `3000`)에서 Prometheus 데이터 소스를 등록한 뒤, 검증된 커뮤니티 대시보드인 **JVM (Micrometer) Dashboard (ID: `4701`)** 또는 **Spring Boot 2.1/3.x System Monitor (ID: `11378`)**를 임포트하면 즉시 시각화가 완료됩니다.

실무 알림(Alerting) 설정에 자주 사용하는 핵심 PromQL은 다음과 같습니다.

```promql
# 1. 최근 5분간 초당 HTTP 요청 처리량 (RPS)
sum(rate(http_server_requests_seconds_count{application="devlion-api"}[5m])) by (uri, status)

# 2. HTTP 5xx 서버 에러 비율 (%)
sum(rate(http_server_requests_seconds_count{status=~"5.."}[5m]))
/
sum(rate(http_server_requests_seconds_count[5m])) * 100

# 3. API 응답 지연 시간 P99 (99번째 백분위수)
histogram_quantile(0.99, sum(rate(http_server_requests_seconds_bucket{application="devlion-api"}[5m])) by (le, uri))

# 4. HikariCP 활성 DB 커넥션 고갈 감지 (사용률 85% 초과)
hikaricp_connections_active / hikaricp_connections_max > 0.85
```

---

## 6. 트러블슈팅: Spring Boot 2.6+ 및 Springfox Swagger 경로 매칭 충돌

Spring Boot 2.6 이상에서 기본 경로 매칭 전략이 `AntPathMatcher`에서 `PathPatternParser`로 변경되면서, 레거시 `Springfox Swagger`와 `Actuator`를 함께 사용할 때 `NullPointerException`(WebMvcPatternsRequestConditionWrapper)이 발생하는 이슈가 있습니다.

### 해결 방안
1. **근본 해결 (권장)**: 유지보수가 중단된 `Springfox`를 제거하고 Spring Boot 3 및 `PathPatternParser`를 완벽 지원하는 **`springdoc-openapi`**(`org.springdoc:springdoc-openapi-starter-webmvc-ui`)로 마이그레이션합니다.
2. **레거시 환경 임시 조치**: Spring Boot 2.6~2.7 환경에서 즉시 교체가 불가능한 경우 `application.yml`에 매칭 전략을 명시적으로 복원합니다.

```yaml
spring:
  mvc:
    pathmatch:
      matching-strategy: ant_path_matcher
```
