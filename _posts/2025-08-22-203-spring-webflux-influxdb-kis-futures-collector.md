---
title: "Spring WebFlux와 InfluxDB 2.x 기반 한국투자증권(KIS) 선물 시세 실시간 수집 파이프라인(AutoStock) 설계"
date: 2025-08-22 16:40:00 +0900
categories:
  - Database & Data Engineering
  - Search & Time-Series
tags:
  - spring-boot
  - webflux
  - influxdb
  - time-series
  - kis-api
  - financial-engineering
  - aws-lightsail
description: "한국투자증권(KIS) Open API의 OAuth2 토큰 수명주기 관리와 Spring WebFlux WebClient를 통한 1초 주기 선물 시세 수집, InfluxDB 시계열 데이터 모델링 및 멀티 프로파일 아키텍처를 다룹니다."
mermaid: true
---

> **[핵심 요약]**
> 초당 수십 건 이상의 금융 파생상품(지수 선물) 틱/시세 데이터를 지연 없이 수집·적재하기 위해 구축한 **`AutoStock`** 시스템의 데이터 엔지니어링 아키텍처를 소개합니다. 한국투자증권(KIS) REST API의 OAuth2 접근 토큰 자동 갱신 메커니즘, `Spring WebFlux(WebClient)` 기반의 1초 주기 스케줄링 수집기, 일반 RDBMS 대신 시계열 데이터베이스인 **InfluxDB 2.x (Measurement / Tag / Field)**를 채택한 스키마 설계, 그리고 로컬·개발·테스트·운영(`AWS Lightsail`) 환경별 프로파일 격리 전략을 다룹니다.

---

## 1. 아키텍처 개요: 왜 RDBMS가 아닌 시계열 DB(InfluxDB)인가?

선물(Futures) 및 지수 시세 데이터는 매초(또는 밀리초 단위로) 끊임없이 발생하는 전형적인 **Append-only 시계열(Time-Series) 데이터**입니다. 이를 일반 RDBMS(MySQL, PostgreSQL)의 B-Tree 인덱스 테이블에 초당 지속 `INSERT`하면 인덱스 페이지 분할과 디스크 I/O 증가로 쓰기 성능이 급격히 저하되며, 시간 윈도우별 집계(5분봉, 이동평균선, 변동률) 쿼리 비용이 기하급수적으로 커집니다.

반면 **InfluxDB 2.x**는 TSM(Time-Structured Merge Tree) 스토리지 엔진을 사용하여 고압축 시계열 쓰기 처리량과 밀리초 단위의 시간 범위 조회를 보장합니다.

```mermaid
graph LR
    Scheduler["FuturesPriceCollector (@Scheduled 1s)"] --> KisService["KisApiService (WebFlux WebClient)"]
    KisService -->|"OAuth2 Bearer Token & tr_id"| KIS["한국투자증권 Open API (9443/29443)"]
    KIS -->|"Output1 / Output2 / Output3 JSON"| KisService
    Scheduler --> InfluxService["InfluxDBService (WriteApiBlocking)"]
    InfluxService -->|"Batch WritePoints (MS Precision)"| InfluxDB["InfluxDB 2.x (Bucket: futures_prod)"]
```

---

## 2. InfluxDB 시계열 데이터 모델링: Tag vs Field 분리 설계

InfluxDB 스키마 설계에서 가장 중요한 결정은 어떤 속성을 **Tag(인덱싱되는 메타데이터)**로 두고 어떤 속성을 **Field(인덱싱되지 않는 실제 측정 수치)**로 둘지 구분하는 것입니다.

- **Tags (`addTag`)**: 메모리에 역색인(Inverted Index)으로 유지되므로 `WHERE` 절 필터링이나 `GROUP BY`의 기준이 되는 **카디널리티(Cardinality, 고유값의 수)가 낮고 유한한 문자열 식별자**만 지정해야 합니다(예: 종목 코드 `future_code`, 시장 구분 `market_code`, API 응답 코드 `rt_cd`). 만약 시시각각 변하는 현재가나 타임스탬프를 Tag로 지정하면 **High Cardinality로 인한 메모리 폭발(Series Cardinality Explosion)**이 발생합니다.
- **Fields (`addField`)**: 시간에 따라 계속 변하는 실제 측정 수치 데이터(선물 현재가 `current_price`, 전일 대비 등락폭 `previous_day_diff`, 등락률 `previous_day_diff_rate`)를 배치합니다.

### 배치 포인트(`writePoints`) 원자적 적재 구현 (`InfluxDBService.java`)

한국투자증권 선물 지수 API가 한 번의 응답으로 반환하는 API 상태 메타데이터와 `output1`(선물 종목 시세), `output2`(종합 지수), `output3`(KOSPI 200 지수)를 동일한 수집 타임스탬프(`Instant.now()`, `WritePrecision.MS`)로 묶어 단일 네트워크 왕복(`writePoints`)으로 일괄 적재합니다.

```java
package org.devlion.autostock.service;

import com.influxdb.client.InfluxDBClient;
import com.influxdb.client.WriteApiBlocking;
import com.influxdb.client.domain.WritePrecision;
import com.influxdb.client.write.Point;
import org.devlion.autostock.dto.FuturesIndexResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;

@Service
public class InfluxDBService {

    private static final Logger log = LoggerFactory.getLogger(InfluxDBService.class);
    private final InfluxDBClient influxDBClient;

    @Value("${influxdb.bucket}")
    private String bucket;

    @Value("${influxdb.org}")
    private String org;

    public InfluxDBService(InfluxDBClient influxDBClient) {
        this.influxDBClient = influxDBClient;
    }

    public void saveFuturesPrice(FuturesIndexResponse response) {
        if (response == null) return;

        try {
            WriteApiBlocking writeApi = influxDBClient.getWriteApiBlocking();
            List<Point> points = new ArrayList<>();
            Instant timestamp = Instant.now();

            // 1. API 호출 상태 및 응답 코드 메트릭 포인트
            Point statusPoint = Point.measurement("futures_api_status")
                    .addTag("rt_cd", response.getRtCd())
                    .addTag("msg_cd", response.getMsgCd())
                    .addField("msg", response.getMsg1() != null ? response.getMsg1() : "")
                    .time(timestamp, WritePrecision.MS);
            points.add(statusPoint);

            // 2. 선물 종목 시세(output1), 종합 지수(output2), KOSPI200(output3) 포인트 구성
            if (response.getOutput1() != null && response.getOutput1().getHtsKorIsnm() != null) {
                points.add(createIndexPoint1(response.getOutput1(), "output1", timestamp));
            }
            if (response.getOutput2() != null && response.getOutput2().getBstpClsCode() != null) {
                points.add(createIndexPoint2(response.getOutput2(), "output2", timestamp));
            }
            if (response.getOutput3() != null && response.getOutput3().getBstpClsCode() != null) {
                points.add(createIndexPoint2(response.getOutput3(), "output3", timestamp));
            }

            // 3. 단일 배치 요청으로 InfluxDB 버킷에 일괄 기록
            writeApi.writePoints(bucket, org, points);
        } catch (Exception e) {
            log.error("Error saving FuturesIndexResponse to InfluxDB", e);
        }
    }
}
```

---

## 3. 1초 주기 시세 수집 스케줄러 및 가용성 모니터링 (`FuturesPriceCollector`)

수집 스케줄러는 `@ConditionalOnProperty(name = "scheduler.enabled", havingValue = "true")`를 통해 통합 테스트나 배치 모드에서 스케줄러 자동 기동 여부를 외부 프로퍼티로 제어할 수 있도록 설계했습니다. 또한 수집 성공·실패 건수와 성공률(%)을 자체 집계하여 1분 및 10분 주기로 운영 헬스 로그를 출력합니다.

```java
@Component
@ConditionalOnProperty(name = "scheduler.enabled", havingValue = "true", matchIfMissing = true)
public class FuturesPriceCollector {

    private final KisApiService kisApiService;
    private final InfluxDBService influxDBService;
    private long successCount = 0;
    private long failureCount = 0;

    @Scheduled(fixedRateString = "${scheduler.fixed-rate:1000}")
    public void collectFuturesPrice() {
        try {
            FuturesIndexResponse response = kisApiService.getFuturesPrice();
            if (response != null && response.getOutput2() != null) {
                influxDBService.saveFuturesPrice(response);
                successCount++;
            } else {
                failureCount++;
            }
        } catch (Exception e) {
            failureCount++;
        }
    }
}
```

---

## 4. 환경별 멀티 프로파일(`local` / `dev` / `test` / `prod`) 격리 및 AWS Lightsail 배포

시계열 데이터가 오염되는 것을 막기 위해 Spring Profile에 따라 InfluxDB 접속 URL과 타겟 버킷(`futures_local`, `futures_dev`, `futures_test`, `futures_prod`), 그리고 한국투자증권 실전투자(`:9443`)와 모의투자(`:29443`) 엔드포인트를 엄격히 분리했습니다.

- **운영 환경 (`application-prod.yml`)**: 기본값(Fallback)을 두지 않고 `${INFLUXDB_PROD_TOKEN}`, `${KIS_APP_KEY}`, `${KIS_APP_SECRET}` 등 모든 민감 시크릿이 OS 환경 변수로 주입되지 않으면 애플리케이션 부팅 단계에서 즉시 Fail-fast 되도록 강제했습니다.
- **테스트 코드 격리 (`@ActiveProfiles("test")`)**: 단위 및 통합 테스트에서 `ReflectionTestUtils.setField()`로 하드코딩 주입하던 안티패턴을 제거하고 `application-test.yml`의 `@Value` 바인딩으로 일원화했습니다.

---

## 5. 관련 리포지토리

- **AutoStock 전체 소스 및 배포 가이드**: [https://github.com/madmaxbunny/AutoStock](https://github.com/madmaxbunny/AutoStock)
