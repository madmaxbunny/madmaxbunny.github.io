---
title: "Java HTTP 클라이언트 아키텍처 비교: HttpURLConnection vs Apache HttpClient 커넥션 풀 및 NTLM 재사용 트러블슈팅"
date: 2022-07-09 01:18:34 +0900
categories:
  - Backend & Enterprise
  - Java & Spring
tags:
  - java
  - httpclient
  - connection-pool
  - ntlm
  - performance
  - troubleshooting
description: "HttpURLConnection과 Apache HttpClient의 TCP Keep-Alive 및 커넥션 풀 동작 차이를 분석하고, NTCredentials 인증 환경에서 커넥션이 재사용되지 않고 누수되는 현상의 해결책을 제시합니다."
mermaid: true
---

> **[핵심 요약]**
> Java 백엔드에서 외부 서버와 HTTP 통신을 수행할 때 선택하는 `HttpURLConnection`과 `Apache HttpClient`의 커넥션 관리 아키텍처를 비교합니다. 특히 해외 리전 등 RTT(왕복 지연 시간)가 큰 구간에서 TCP 3-Way Handshake 비용을 줄이기 위한 `PoolingHttpClientConnectionManager` 설계와, **`NTCredentials`(NTLM) 인증 사용 시 커넥션이 풀에서 재사용되지 않고 계속 누적되는 현상**을 `HttpClientContext`와 `CookieStore` 바인딩으로 해결한 검증 결과를 다룹니다.

---

## 1. `HttpURLConnection` vs `Apache HttpClient` 아키텍처 비교

Java 애플리케이션에서 HTTP 통신을 구현할 때 가장 흔히 범하는 실수는 **"Apache HttpClient를 쓰면 무조건 커넥션 풀이 적용되어 빠를 것"**이라고 가정하는 것입니다. 커넥션 풀의 생명주기를 올바르게 제어하지 못하면 오히려 기본 `HttpURLConnection`보다도 못한 성능이 나타납니다.

| 비교 항목 | `java.net.HttpURLConnection` | `Apache HttpClient 4.x` |
| :--- | :--- | :--- |
| **특징 및 무게** | JDK 내장 경량 API | 풍부한 프로토콜 제어, 타임아웃, 인터셉터, 커넥션 풀 지원 |
| **커넥션 재사용 구조** | JVM 시스템 프로퍼티(`http.keepAlive=true`, 기본 5개) 기반의 암묵적 소켓 캐싱 | `PoolingHttpClientConnectionManager`를 통한 명시적 라우트별(`MaxPerRoute`) 풀링 |
| **단일 URL 반복 호출** | 설정 없이도 최초 1회만 3-Way Handshake 수행 후 소켓 재사용 (경량·고속) | 매번 `HttpClients.createDefault()`를 생성하면 요청마다 3-Way Handshake 발생 (2~3배 느림) |
| **다중 호스트·고동시성** | 세밀한 풀 크기 제어 및 유휴 소켓 정리(Eviction) 불가 | 멀티스레드 고동시성 및 다중 엔드포인트 라우팅에 필수 |

### 물리적 거리(RTT)와 TCP/TLS Handshake 비용의 상관관계

국내 서버 간 통신(RTT 1~5ms)에서는 매 요청마다 TCP 연결을 새로 맺어도 지연이 수 밀리초에 불과해 문제가 잘 드러나지 않습니다. 그러나 **국내 서버 $\leftrightarrow$ 해외(미주·유럽) 서버 연동 환경(RTT 150~250ms)**에서는 TCP 3-Way Handshake(1 RTT) + TLS Handshake(1~2 RTT)만으로 실제 데이터 전송 전에 **450~750ms의 고정 지연**이 매번 추가됩니다. 따라서 글로벌 연동에서는 **HTTP Keep-Alive 기반 커넥션 재사용**이 성능을 좌우하는 절대적 요소입니다.

---

## 2. `PoolingHttpClientConnectionManager` 표준 설계

Apache HttpClient에서 커넥션 풀을 정상적으로 동작시키려면 다음 두 가지 조건이 반드시 충족되어야 합니다.

1. **싱글톤(Singleton) 수명 주기**: `PoolingHttpClientConnectionManager`와 `CloseableHttpClient` 인스턴스는 매 요청마다 생성하지 않고 애플리케이션 전역(Spring `@Bean`)에서 단 하나만 생성하여 모든 스레드가 공유해야 합니다.
2. **만료 및 유휴 커넥션 정리(Eviction)**: 서버 측에서 Keep-Alive 타임아웃으로 먼저 끊은 Half-closed 소켓(Close_Wait)을 풀에서 주기적으로 제거하는 백그라운드 스레드(또는 `evictIdleConnections`)를 구성해야 합니다.

```java
package org.devlion.http;

import org.apache.http.impl.client.CloseableHttpClient;
import org.apache.http.impl.client.HttpClients;
import org.apache.http.impl.conn.PoolingHttpClientConnectionManager;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import java.util.concurrent.TimeUnit;

@Configuration
public class HttpClientConfig {

    @Bean
    public PoolingHttpClientConnectionManager connectionManager() {
        PoolingHttpClientConnectionManager cm = new PoolingHttpClientConnectionManager();
        cm.setMaxTotal(100);          // 전체 커넥션 풀의 최대 소켓 수
        cm.setDefaultMaxPerRoute(20); // 단일 호스트(IP:Port)당 할당 가능한 최대 동시 소켓 수
        return cm;
    }

    @Bean
    public CloseableHttpClient closeableHttpClient(PoolingHttpClientConnectionManager cm) {
        return HttpClients.custom()
                .setConnectionManager(cm)
                .evictExpiredConnections()
                .evictIdleConnections(30, TimeUnit.SECONDS) // 유휴 커넥션 자동 회수
                .build();
    }
}
```

---

## 3. 심층 트러블슈팅: `NTCredentials`(NTLM) 사용 시 커넥션 미재사용 현상

### 3.1 현상 및 원인 (`UserTokenHandler`와 Stateful Connection)

Microsoft Exchange나 SharePoint, IIS 서버와 연동할 때 Windows 통합 인증인 **`NTCredentials` (NTLM / Kerberos)**를 적용하면, 위와 같이 `PoolingHttpClientConnectionManager`를 싱글톤으로 구성했음에도 불구하고 **커넥션이 재사용되지 않고 풀에 신규 커넥션이 계속 쌓이기만 하는 현상**(`httpclient-4.3.5` / `4.4.1` 검증)이 발생합니다.

```mermaid
flowchart TD
    A["NTLM 인증 완료된 HTTP 커넥션"] --> B["Apache HttpClient가 커넥션에 Principal(User Token) 태깅"]
    B --> C{"다음 요청의 HttpClientContext에 동일한 보안 컨텍스트가 유지되는가?"}
    C -->|"No (Context 미전달)"| D["다른 사용자의 요청으로 간주하여 기존 커넥션 재사용 거부 -> 신규 TCP 연결 생성"]
    C -->|"Yes (동일 Context + CookieStore 전달)"| E["기존 인증된 Keep-Alive 커넥션 즉시 재사용"]
```

Apache HttpClient는 보안상 NTLM이나 SSL Client Certificate처럼 **특정 사용자 인증 상태가 TCP 커넥션 자체에 귀속(Connection-based Auth)**되는 경우, 해당 커넥션에 `User Token(Principal)`을 마킹합니다. 이후 후속 요청이 들어왔을 때 **동일한 상태 컨텍스트(`HttpClientContext`)가 전달되지 않으면**, 다른 사용자의 요청이 인증된 소켓을 가로채는(Session Hijacking) 것을 막기 위해 풀에 있는 기존 커넥션을 재사용하지 않고 매번 새로운 커넥션을 생성합니다.

### 3.2 해결 코드: `HttpClientContext`와 `CookieStore` 명시적 바인딩

동일한 사용자(또는 위임 서비스 계정) 세션 내에서 `CookieStore`가 설정된 `HttpClientContext` 인스턴스를 생성하고, 이를 `httpClient.execute(request, httpContext)`의 두 번째 인자로 명시적으로 전달하면 HttpClient가 상태 토큰의 연속성을 인지하여 풀의 커넥션을 정상적으로 재사용합니다.

```java
// 1. 세션/스레드 컨텍스트에 바인딩할 CookieStore 및 HttpClientContext 생성
CookieStore cookieStore = new BasicCookieStore();
HttpClientContext httpContext = HttpClientContext.create();
httpContext.setCookieStore(cookieStore);

// 2. execute 호출 시 반드시 동일한 HttpClientContext 인스턴스를 함께 전달
try (CloseableHttpResponse response = httpClient.execute(httpPost, httpContext)) {
    int statusCode = response.getStatusLine().getStatusCode();
    EntityUtils.consume(response.getEntity()); // 스트림을 완전히 소비해야 커넥션이 풀로 정상 반납됨
}
```

> **핵심 체크포인트**: 응답 바디를 읽은 후 `EntityUtils.consume(response.getEntity())`를 호출하여 입력 스트림을 끝까지 소비(Drain)해야만 소켓이 닫히지 않고 `PoolingHttpClientConnectionManager`의 가용 풀(Available Pool)로 즉시 반납되어 다음 요청에서 Keep-Alive로 재사용됩니다.
