---
title: "Spring Boot 3.3 & Spring Security 6 Stateless JWT 아키텍처와 Jetpack Compose(MVVM) 통합 설계"
date: 2025-04-10 13:50:00 +0900
categories:
  - Backend & Enterprise
  - Java & Spring
tags:
  - spring-boot
  - spring-security
  - jwt
  - java-21
  - kotlin
  - jetpack-compose
  - mvvm
  - retrofit2
description: "Spring Boot 3.3(Java 21)과 Spring Security 6 기반의 Stateless JWT 백엔드 API 서버 구축 및 Jetpack Compose·Coroutines·OkHttp Interceptor 기반 Android 클라이언트 연동 아키텍처입니다."
mermaid: true
---

> **[핵심 요약]**
> **Java 21과 Spring Boot 3.3, Spring Security 6, JJWT 0.12.5, PostgreSQL 15**를 기반으로 구축한 상태 비저장(Stateless) REST API 백엔드와, **Kotlin 1.9, Jetpack Compose(Material 3), MVVM + Repository, Retrofit2 `AuthInterceptor`**로 구현한 네이티브 Android 클라이언트의 풀스택 통합 아키텍처를 다룹니다. Spring Security 6의 Lambda DSL 필터 체인 설계와 모바일 클라이언트의 단방향 데이터 플로우(`StateFlow`) 및 자동 토큰 주입 메커니즘을 정리합니다.

---

## 1. 전체 시스템 아키텍처 (Full-Stack Stateless Architecture)

웹 SPA(Glassmorphism UI)와 Android 네이티브 앱(`TodoList_Android`) 두 가지 클라이언트를 동시에 수용하기 위해 서버 세션을 전혀 사용하지 않는 **`SessionCreationPolicy.STATELESS` 기반 JWT 인증 아키텍처**를 채택했습니다.

### 멀티 클라이언트 인증 아키텍처 대안 비교 (Trade-offs)

| 비교 항목 | 대안 A: Stateful Server Session (`JSESSIONID` + Redis) | 대안 B: Stateless JWT (`OncePerRequestFilter` - 채택) |
| :--- | :--- | :--- |
| **상태 저장소 의존성** | 매 요청마다 세션 스토어(메모리/Redis) I/O 조회 필수 | 서버 측 세션 저장소 불필요 (서명 검증만으로 인가 처리) |
| **모바일/웹 통합성** | 모바일 앱에서 쿠키 도메인·세션 만료 동기화 관리가 번거로움 | Web SPA와 Android(`OkHttp AuthInterceptor`) 모두 `Authorization: Bearer` 헤더로 단일화 |
| **수평 확장성 (Scale-out)** | Sticky Session 또는 별도 클러스터링 구성 필요 | 컨테이너 무상태 수평 확장 즉시 가능 |

```mermaid
sequenceDiagram
    participant Android as Android App (Jetpack Compose / ViewModel)
    participant OkHttp as OkHttp3 AuthInterceptor
    participant Filter as Spring Security 6 (JwtAuthenticationFilter)
    participant API as TodoController & TodoService
    participant DB as PostgreSQL 15 (Spring Data JPA)

    Android->>API: POST /api/auth/login (email, password)
    API->>DB: Verify User & BCrypt Password
    API-->>Android: 200 OK (JWT Access Token)
    Android->>Android: Persist Token in PreferencesManager

    Android->>OkHttp: Request GET /api/todos
    OkHttp->>Filter: Inject Header [Authorization: Bearer <JWT>]
    Filter->>Filter: Validate Signature & Set SecurityContextHolder
    Filter->>API: Forward Authenticated Request (@AuthenticationPrincipal)
    API->>DB: Query User-scoped Todos
    DB-->>API: Todo Entities
    API-->>Android: JSON Response -> StateFlow UI Recomposition
```

---

## 2. Backend: Spring Boot 3.3 & Spring Security 6 Lambda DSL 설계

Spring Security 6(Spring Boot 3.x)에서는 기존 `WebSecurityConfigurerAdapter`가 완전히 제거되고 메서드 체이닝 대신 **Lambda DSL 기반의 `SecurityFilterChain` 빈 등록**이 강제됩니다.

### 2.1 `SecurityConfig.java`: Stateless 필터 체인 및 CORS 구성

```java
package com.example.todolist.config;

import com.example.todolist.security.JwtAuthenticationFilter;
import com.example.todolist.security.JwtTokenProvider;
import lombok.RequiredArgsConstructor;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;
import org.springframework.security.web.util.matcher.AntPathRequestMatcher;

@Configuration
@EnableWebSecurity
@RequiredArgsConstructor
public class SecurityConfig {

    private final JwtTokenProvider jwtTokenProvider;

    @Bean
    public PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder();
    }

    @Bean
    public SecurityFilterChain filterChain(HttpSecurity http) throws Exception {
        http
            .csrf(csrf -> csrf.disable())
            .sessionManagement(session -> session
                .sessionCreationPolicy(SessionCreationPolicy.STATELESS)
            )
            .authorizeHttpRequests(auth -> auth
                .requestMatchers(
                    new AntPathRequestMatcher("/"),
                    new AntPathRequestMatcher("/index.html"),
                    new AntPathRequestMatcher("/css/**"),
                    new AntPathRequestMatcher("/js/**"),
                    new AntPathRequestMatcher("/api/auth/**"),
                    new AntPathRequestMatcher("/swagger-ui/**"),
                    new AntPathRequestMatcher("/v3/api-docs/**")
                ).permitAll()
                .anyRequest().authenticated()
            )
            // UsernamePasswordAuthenticationFilter 실행 전 커스텀 JWT 검증 필터 배치
            .addFilterBefore(
                new JwtAuthenticationFilter(jwtTokenProvider),
                UsernamePasswordAuthenticationFilter.class
            );

        return http.build();
    }
}
```

### 2.2 `OncePerRequestFilter` 기반 `JwtAuthenticationFilter` 구현

서블릿 포워딩이나 에러 디스패치 과정에서 필터가 중복 실행되는 것을 방지하기 위해 `OncePerRequestFilter`를 상속받아 구현합니다. HTTP 요청의 `Authorization` 헤더에서 `Bearer ` 접두사를 분리하고, 토큰 서명과 만료 시각이 유효할 경우 `SecurityContextHolder`에 `Authentication` 객체를 바인딩합니다.

```java
package com.example.todolist.security;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.util.StringUtils;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;

@RequiredArgsConstructor
public class JwtAuthenticationFilter extends OncePerRequestFilter {

    private final JwtTokenProvider jwtTokenProvider;

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain filterChain)
            throws ServletException, IOException {

        String token = resolveToken(request);
        if (token != null && jwtTokenProvider.validateToken(token)) {
            Authentication auth = jwtTokenProvider.getAuthentication(token);
            SecurityContextHolder.getContext().setAuthentication(auth);
        }
        filterChain.doFilter(request, response);
    }

    private String resolveToken(HttpServletRequest request) {
        String bearerToken = request.getHeader("Authorization");
        if (StringUtils.hasText(bearerToken) && bearerToken.startsWith("Bearer ")) {
            return bearerToken.substring(7);
        }
        return null;
    }
}
```

---

## 3. Android Client: Jetpack Compose + MVVM + OkHttp `AuthInterceptor`

모바일 클라이언트(`TodoList_Android`)는 매 API 호출마다 토큰 헤더를 수동으로 전달하는 보일러플레이트를 제거하기 위해 OkHttp 파이프라인에 **`AuthInterceptor`**를 삽입했습니다.

```kotlin
package com.example.devliontodo.network

import com.example.devliontodo.utils.PreferencesManager
import okhttp3.Interceptor
import okhttp3.Response

class AuthInterceptor(private val preferencesManager: PreferencesManager) : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val originalRequest = chain.request()
        val token = preferencesManager.getToken()

        val requestBuilder = originalRequest.newBuilder()
        if (!token.isNullOrBlank()) {
            requestBuilder.addHeader("Authorization", "Bearer $token")
        }
        return chain.proceed(requestBuilder.build())
    }
}
```

### 단방향 데이터 플로우(UDF)와 필터 상태 영속화
- `TodoViewModel`은 Kotlin Coroutines와 `StateFlow`를 통해 서버의 할 일 목록과 현재 활성화된 필터(`전체` / `미완료` / `완료`)를 조합하여 Jetpack Compose UI(`TodoScreen`)로 방출합니다.
- 사용자가 마지막으로 선택한 필터 탭 상태를 `PreferencesManager`(`SharedPreferences`)에 영속화하여 앱 프로세스가 재기동된 후에도 이전 작업 컨텍스트를 즉시 복원하도록 UX 완성도를 높였습니다.

---

## 4. 관련 리포지토리

- **Backend & Web SPA Repository**: [https://github.com/madmaxbunny/TodoList](https://github.com/madmaxbunny/TodoList)
- **Android Jetpack Compose Repository**: [https://github.com/madmaxbunny/TodoList_Android](https://github.com/madmaxbunny/TodoList_Android)
