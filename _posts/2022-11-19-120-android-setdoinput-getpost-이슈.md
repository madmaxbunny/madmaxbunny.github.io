---
title: "Android HttpURLConnection의 setDoOutput(true) 호출 시 GET 요청이 POST로 강제 전환되는 내부 원리 분석"
date: 2022-11-19 16:09:32 +0900
categories:
  - AI & Mobile Engineering
  - Mobile & Android
tags:
  - android
  - httpurlconnection
  - okhttp
  - network
  - troubleshooting
description: "Android 런타임에서 HttpURLConnection으로 GET 요청 시 setDoOutput(true) 옵션이 HTTP 메서드를 암묵적으로 POST로 덮어쓰는 AOSP 내부 구현 차이와 해결책을 분석합니다."
---

> **[핵심 요약]**
> 동일한 `HttpURLConnection` 기반 네트워크 코드임에도 일반 데스크톱 JVM과 Android 런타임(ART/Dalvik)에서 서로 다른 HTTP 메서드(GET vs POST)로 전송되어 서버에서 `405 Method Not Allowed` 오류가 발생하는 트러블슈팅 사례를 분석합니다. `setDoOutput(true)`와 `setDoInput(true)`의 정확한 의미와 Android AOSP 내장 `HttpURLConnectionImpl`의 암묵적 메서드 전환 로직을 규명합니다.

---

## 1. 문제 재현: `setRequestMethod("GET")`의 무력화 현상

다음 코드는 명시적으로 `conn.setRequestMethod("GET")`을 선언하고 서버의 REST API를 호출하는 전형적인 `HttpURLConnection` 초기화 블록입니다.

```java
URL url = new URL(CALL_SERVER_URL);
HttpURLConnection conn = (HttpURLConnection) url.openConnection();
conn.setRequestMethod("GET");
conn.setRequestProperty("Cache-Control", "no-cache");
conn.setRequestProperty("Content-Type", "application/json");
conn.setRequestProperty("Accept", "application/json");
conn.setConnectTimeout(TIME_OUT);
conn.setReadTimeout(TIME_OUT);

// 문제 유발 구간
conn.setDoInput(true);
conn.setDoOutput(true);

int resCode = conn.getResponseCode();
```

### 플랫폼별 실행 결과 비교

1. **표준 PC JVM (OpenJDK) 환경**: `getOutputStream()`을 실제로 호출하지 않는 한 `GET` 메서드로 요청이 전송됩니다.
2. **Android (AOSP / ART) 환경**: `setRequestMethod("GET")` 설정이 무시되고 **서버에 `POST` 방식으로 요청이 전송**됩니다. 그 결과 `GET`만 허용하는 API 엔드포인트에서 `405 Method Not Allowed` 또는 파라미터 누락 장애가 발생합니다.

---

## 2. 원인 분석: `doInput`/`doOutput`의 역할과 AOSP 내부 구현

### 2.1 `setDoInput` vs `setDoOutput`의 명확한 구분

| 메서드 | 기본값(Default) | 정확한 기술적 의미 |
| :--- | :---: | :--- |
| **`setDoInput(boolean)`** | **`true`** | 서버로부터 응답 스트림(`conn.getInputStream()`)을 읽어 들일지 여부를 지정합니다. 모든 HTTP 요청은 응답(상태 코드·바디)을 수신하므로 기본값이 `true`입니다. |
| **`setDoOutput(boolean)`** | **`false`** | 클라이언트가 서버로 요청 본문(Request Body) 스트림(`conn.getOutputStream()`)을 전송할지 여부를 지정합니다. **`POST`, `PUT`, `PATCH`와 같이 Body를 전송할 때만 `true`로 설정**해야 합니다. |

### 2.2 Android AOSP `HttpURLConnectionImpl`의 강제 전환 로직

Android 4.4(KitKat) 이후 AOSP의 `HttpURLConnection` 내부 엔진은 OkHttp 기반으로 구현되어 있습니다(`com.android.okhttp.internal.huc.HttpURLConnectionImpl`).

HTTP/1.1 명세(RFC 7231)상 `GET` 요청에 Request Body를 포함하는 것은 표준 권장사항에 위배되며 수많은 프록시와 웹 서버에서 거부됩니다. 따라서 Android의 `HttpURLConnectionImpl.initHttpEngine()` 내부에는 다음과 같은 방어 코드가 존재합니다.

```java
// AOSP HttpURLConnectionImpl 내부 동작 의사 코드
if (doOutput) {
    if (method.equals("GET")) {
        // Request Body 출력을 활성화(doOutput == true)했으므로 GET을 강제로 POST로 변경
        method = "POST";
    } else if (!HttpMethod.permitsRequestBody(method)) {
        throw new ProtocolException(method + " does not support writing");
    }
}
```

즉, 개발자가 습관적으로 `conn.setDoOutput(true)`를 추가하는 순간 Android 네트워크 엔진은 이를 "요청 본문을 전송하려는 의도"로 간주하여 `GET`을 `POST`로 덮어쓰게 됩니다.

---

## 3. 해결 방안 및 베스트 프랙티스

HTTP 메서드에 따라 `setDoOutput` 플래그를 명확히 분기하여 설정해야 합니다.

```java
URL url = new URL(CALL_SERVER_URL);
HttpURLConnection conn = (HttpURLConnection) url.openConnection();
conn.setRequestMethod("GET");
conn.setRequestProperty("Accept", "application/json");
conn.setConnectTimeout(TIME_OUT);
conn.setReadTimeout(TIME_OUT);

// GET 요청: 응답 수신(DoInput)만 true(기본값), 요청 바디 출력(DoOutput)은 반드시 false(기본값) 유지
conn.setDoInput(true);
conn.setDoOutput(false);

int resCode = conn.getResponseCode();
```

- **`GET` / `DELETE` / `HEAD` 호출 시**: `setDoOutput(false)`를 유지(또는 호출 자체를 생략)하고 쿼리 파라미터는 URL Query String으로 전달합니다.
- **`POST` / `PUT` 호출 시**: `setDoOutput(true)`를 설정한 뒤 `try (OutputStream os = conn.getOutputStream())`를 통해 직렬화된 JSON/Form 바이트 배열을 전송합니다.
