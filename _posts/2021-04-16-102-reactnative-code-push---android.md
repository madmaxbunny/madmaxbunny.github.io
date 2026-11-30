---
title: "React Native Android OTA 업데이트 아키텍처: CodePush 멀티 디플로이먼트 통합 및 빌드 충돌 해결"
date: 2021-04-16 00:49:48 +0900
categories:
  - AI & Mobile Engineering
  - Mobile & Android
tags:
  - react-native
  - codepush
  - android
  - ota
  - gradle
  - mobile
description: "React Native Android 앱에서 스토어 심사 없이 JavaScript 번들과 에셋을 실시간 배포하는 CodePush(App Center) 통합 아키텍처와 Gradle 중복 태스크 및 번들 미반영 이슈 해결법을 다룹니다."
mermaid: true
---

> **[핵심 요약]**
> Google Play 스토어 심사 대기 시간 없이 React Native 애플리케이션의 JavaScript 번들과 정적 에셋을 즉시 패치하는 **CodePush OTA(Over-The-Air) 업데이트 아키텍처**를 정리합니다. `Staging`/`Production` 멀티 배포 키 구성, Android 네이티브 호스트(`MainApplication.java`)의 `getJSBundleFile()` 오버라이딩 원리, 그리고 실무 적용 시 빈번하게 발생하는 **Gradle `bundleDebugJsAndAssets` 중복 태스크 오류**와 **업로드 후 실제 단말에 번들이 반영되지 않는(`ACTIVE: 0`) 현상**의 해결 방법을 상세히 다룹니다.

---

## 1. CodePush OTA 업데이트의 내부 동작 원리

React Native 앱은 크게 **네이티브 바이너리(`Android/Java/Kotlin`, `.so` 라이브러리)**와 **비즈니스 로직 및 UI가 담긴 JavaScript 번들(`index.android.bundle`)**로 구성됩니다.

네이티브 코드가 변경된 경우에는 반드시 스토어를 통해 새 APK/AAB를 배포해야 하지만, JS 코드나 이미지 에셋만 수정된 경우 `react-native-code-push` SDK가 앱 구동 시 원격 서버의 해시와 로컬 번들 해시를 비교하여 변경된 번들을 내부 스토리지로 다운로드하고 `ReactNativeHost`의 번들 로드 경로를 동적으로 교체합니다.

```mermaid
sequenceDiagram
    participant Dev as Developer (CLI)
    participant Server as CodePush Server (Staging / Prod)
    participant App as React Native Android App
    participant Host as MainApplication (ReactNativeHost)

    Dev->>Server: release-react (Upload JS Bundle & Assets)
    App->>Server: Check for update on ON_APP_RESUME (Deployment Key)
    Server-->>App: Diff Bundle Package Download
    App->>Host: Override getJSBundleFile() -> CodePush.getJSBundleFile()
    Host->>App: Reload React Context with New JS Bundle
```

---

## 2. 프로젝트 등록 및 Deployment Key 발급

CLI를 통해 앱을 등록하면 기본적으로 테스트용 **`Staging`**과 운영용 **`Production`** 두 개의 환경 키(Deployment Key)가 자동 생성됩니다.

```bash
# 1. App Center CLI 전역 설치 및 브라우저 토큰 로그인
npm install -g appcenter-cli
appcenter login

# 2. Android React Native 앱 등록 및 Deployment Key 조회
appcenter apps create -d MyCodePushApp -o Android -p React-Native
appcenter codepush deployment list -a <owner>/MyCodePushApp -k
```

| Deployment 환경 | 용도 및 운영 전략 |
| :--- | :--- |
| **`Staging`** | QA 및 내부 검증용 빌드 트랙. 선배포 후 동작 검증 완료 시 `promote` 명령으로 Production으로 승격합니다. |
| **`Production`** | 실제 스토어 배포 앱에 주입되는 운영 트랙. |

---

## 3. Android 네이티브 계층 및 Gradle 빌드 통합

### 3.1 SDK 패키지 설치

```bash
npm install --save react-native-code-push
npm install appcenter appcenter-analytics appcenter-crashes --save-exact
```

### 3.2 `android/settings.gradle` 모듈 매핑

```groovy
include ':app', ':react-native-code-push'
project(':react-native-code-push').projectDir = new File(rootProject.projectDir, '../node_modules/react-native-code-push/android/app')
```

### 3.3 `android/app/build.gradle` 설정 및 중복 태스크 빌드 오류 해결

`android/app/build.gradle` 하단에 `codepush.gradle` 스크립트를 적용할 때 다음과 같은 Gradle 빌드 실패가 발생하는 경우가 있습니다.

```text
FAILURE: Build failed with an exception.
* Where:
Script '.../node_modules/react-native/react.gradle' line: 132
* What went wrong:
A problem occurred configuring project ':app'.
> Cannot add task 'bundleDebugJsAndAssets' as a task with that name already exists.
```

- **원인 및 해결**: `react.gradle`이 두 번 평가되거나 버전 간 번들링 태스크 등록이 충돌할 때 발생합니다. 중복 호출되는 `apply from: "../../node_modules/react-native/react.gradle"` 구문을 정리하고 `codepush.gradle`이 올바르게 연결되도록 구성합니다.

```groovy
// android/app/build.gradle
apply from: "../../node_modules/react-native-code-push/android/codepush.gradle"
```

### 3.4 `MainApplication.java` 번들 로더 오버라이딩

Android 앱이 기본 `assets://index.android.bundle` 대신 CodePush가 다운로드한 최신 번들 경로를 우선 참조하도록 `getJSBundleFile()`을 오버라이딩합니다.

```java
package com.codepushapp;

import android.app.Application;
import com.facebook.react.ReactApplication;
import com.facebook.react.ReactNativeHost;
import com.microsoft.codepush.react.CodePush;

public class MainApplication extends Application implements ReactApplication {

    private final ReactNativeHost mReactNativeHost = new ReactNativeHost(this) {
        @Override
        public boolean getUseDeveloperSupport() {
            return BuildConfig.DEBUG;
        }

        @Override
        protected String getJSBundleFile() {
            // CodePush SDK가 관리하는 최신 OTA 번들 파일 경로를 반환
            return CodePush.getJSBundleFile();
        }
        // ... 패키지 등록 생략
    };
}
```

### 3.5 `strings.xml` 및 `appcenter-config.json` 키 주입

- `android/app/src/main/assets/appcenter-config.json`:
  ```json
  {
    "app_secret": "YOUR_APP_SECRET_VALUE"
  }
  ```
- `android/app/src/main/res/values/strings.xml`:
  ```xml
  <resources>
      <string name="app_name">CodePushApp</string>
      <string moduleConfig="true" name="CodePushDeploymentKey">YOUR_DEPLOYMENT_KEY</string>
      <string name="appCenterCrashes_whenToSendCrashes" moduleConfig="true" translatable="false">DO_NOT_ASK_JAVASCRIPT</string>
      <string name="appCenterAnalytics_whenToEnableAnalytics" moduleConfig="true" translatable="false">ALWAYS_SEND</string>
  </resources>
  ```

---

## 4. 트러블슈팅: 배포 후 앱에 변화가 없는 현상 (`ACTIVE: 0`)

### 4.1 증상
CLI에서 `appcenter codepush release-react`로 번들을 정상 업로드했고 대시보드에도 새 릴리스(v1, v2)가 생성되었으나, 실제 앱을 재실행해도 화면이 바뀌지 않고 대시보드의 **`ACTIVE` 지표가 `0% (0 of 0)`**에 머무르는 현상입니다.

![CodePush 대시보드 ACTIVE 상태 확인](/assets/img/posts/img_102_01.png)

### 4.2 원인 및 해결: JavaScript 루트 컴포넌트의 `codePush()` HOC 래핑 누락

네이티브 설정(`MainApplication.java`)만 완료하고 정작 JavaScript 진입점(`App.js`)을 `codePush` 고차 컴포넌트(HOC, Higher-Order Component)로 감싸지 않으면, 앱이 포그라운드로 진입할 때 서버와 동기화(Sync) 및 설치 완료 보고(NotifyApplicationReady)를 수행하지 못합니다.

```javascript
import React from 'react';
import { View, Text } from 'react-native';
import codePush from 'react-native-code-push';

const codePushOptions = {
  // 앱이 백그라운드에서 포그라운드로 복귀할 때마다 업데이트 확인
  checkFrequency: codePush.CheckFrequency.ON_APP_RESUME,
  // 다음 앱 재시작 시점 또는 즉시 반영 정책 설정
  installMode: codePush.InstallMode.ON_NEXT_RESTART,
};

function App() {
  return (
    <View>
      <Text>CodePush OTA Updated Version</Text>
    </View>
  );
}

// 반드시 루트 컴포넌트를 codePush HOC로 래핑하여 export 해야 함
export default codePush(codePushOptions)(App);
```

---

## 5. 번들 릴리스 명령 및 운영 예외 케이스 정리

```bash
# Staging 환경으로 OTA 번들 빌드 및 배포
appcenter codepush release-react -a <owner>/MyCodePushApp -d Staging

# 검증 완료 후 Production 환경으로 배포
appcenter codepush release-react -a <owner>/MyCodePushApp -d Production
```

### 자주 발생하는 CLI 예외 2가지
1. **`The uploaded package was not released because it is identical to the contents of the specified deployment's current release.`**:
   현재 배포된 최신 릴리스와 로컬 JS/에셋의 해시가 100% 동일할 때 중복 릴리스를 방지하기 위해 발생하는 정상 방어 메시지입니다.
2. **`Error: {"message":"Failed to initialize file upload process."}`**:
   Metro 번들러나 로컬 네트워크 세션이 끊겼거나 `appcenter login` 인증 토큰이 만료된 경우 발생합니다. Metro 서버 및 인증 세션을 재시작한 후 다시 실행합니다.
