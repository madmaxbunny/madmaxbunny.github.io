---
title: "Android 레거시 프로젝트 유지보수를 위한 Gradle Plugin·BuildTools 다운그레이드 및 AndroidX 역마이그레이션"
date: 2020-11-23 02:00:45 +0900
categories:
  - AI & Mobile Engineering
  - Mobile & Android
tags:
  - android
  - android-studio
  - gradle
  - legacy-migration
  - troubleshooting
description: "최신 Android Studio 환경에서 낮은 minSdkVersion(<16)과 android.support 라이브러리를 요구하는 레거시 엔터프라이즈 앱을 빌드하기 위한 Gradle/AGP 및 리소스 호환성 구성 가이드입니다."
---

> **[핵심 요약]**
> 산업용 단말(PDA, 구형 POS, 공장 내장 태블릿)이나 레거시 엔터프라이즈 모듈을 유지보수할 때, 최신 Android Studio(4.x 이상)가 강제하는 최소 SDK 제약(`minSdkVersion >= 16`)과 `AndroidX` 기본 템플릿을 구형 **`android.support` 및 하위 Gradle/AGP 환경으로 역마이그레이션(Downgrade)**하는 절차와 빌드 오류 해결법을 정리합니다.

---

## 1. 문제 배경: 최신 IDE와 레거시 타겟 단말 간의 버전 간극

Google의 정책에 따라 최신 Android Studio의 신규 프로젝트 마법사는 `minSdkVersion 16` 미만의 선택을 제한하며, 기본적으로 **Android Gradle Plugin(AGP) 최신 버전**, **AndroidX 네임스페이스**, **Material Components 테마**를 강제 적용합니다.

![Android Studio 신규 프로젝트 SDK 제한](/assets/img/posts/img_94_01.png)

그러나 실제 엔터프라이즈 현장에서는 구형 OS가 탑재된 특수 목적 단말이나 `com.android.support:appcompat-v7` 기반의 사내 보안 라이브러리(`.aar`/`.jar`)와 연동해야 하는 요구사항이 존재합니다. 이 경우 프로젝트 생성 후 **Gradle 래퍼, AGP, BuildTools, 의존성 DSL, XML 리소스**의 5개 계층을 동기화하여 다운그레이드해야 합니다.

---

## 2. Android Gradle Plugin (AGP) 및 Gradle Wrapper 버전 동기화

### 2.1 Project Structure 수동 버전 지정

`File > Project Structure > Project` 메뉴에서 Android Gradle Plugin Version과 Gradle Version을 레거시 타겟(예: AGP `2.3.3` / Gradle `3.3` 또는 타겟 지원 버전)으로 변경합니다. 드롭다운 목록에 표시되지 않는 과거 버전이더라도 **입력란에 직접 버전을 타이핑하여 적용**할 수 있습니다.

![Project Structure Gradle 버전 수동 지정](/assets/img/posts/img_94_02.png)

이 설정은 다음 두 파일에 각각 반영됩니다.
1. 프로젝트 루트 `build.gradle`: `classpath 'com.android.tools.build:gradle:2.3.3'`
2. `gradle/wrapper/gradle-wrapper.properties`: `distributionUrl=https\://services.gradle.org/distributions/gradle-3.3-all.zip`

![루트 build.gradle 및 gradle-wrapper.properties](/assets/img/posts/img_94_03.png)

### 2.2 `compileSdkVersion`, `buildToolsVersion`, `minSdkVersion` 조정

모듈 수준 `app/build.gradle`에서 타겟 SDK와 빌드 툴 버전을 낮춥니다.

![app/build.gradle 버전 매핑](/assets/img/posts/img_94_05.png)

만약 지정한 과거 `buildToolsVersion`(예: `25.0.0`)이 로컬에 없을 경우, `Tools > SDK Manager > SDK Tools` 탭 하단의 **`Show Package Details`**를 체크하여 해당 버전을 명시적으로 다운로드합니다.

![SDK Manager에서 구버전 Build-Tools 설치](/assets/img/posts/img_94_06.png)

---

## 3. Gradle DSL 및 AndroidX $\rightarrow$ Support Library 역마이그레이션 트러블슈팅

AGP와 Gradle 버전을 낮추면 최신 템플릿 문법과 충돌하여 3가지 주요 빌드 오류가 순차적으로 발생합니다.

### 3.1 트러블슈팅 1: `Could not find method implementation()` DSL 오류

```text
A problem occurred evaluating project ':app'.
> Could not find method implementation() for arguments [androidx.appcompat:appcompat:1.1.0] on object of type org.gradle.api.internal.artifacts.dsl.dependencies.DefaultDependencyHandler.
```

- **원인**: `implementation` / `api` 의존성 구성 키워드는 Gradle 3.4(AGP 3.0)부터 도입되었습니다. 그 이전 버전의 Gradle에서는 `compile` 키워드를 사용해야 하며, `androidx.*` 대신 `com.android.support:*` 아티팩트를 참조해야 합니다.
- **해결 (`app/build.gradle`)**:
  ```groovy
  dependencies {
      compile fileTree(dir: 'libs', include: ['*.jar'])
      compile 'com.android.support:support-v4:25.+'
      compile 'com.android.support:appcompat-v7:25.+'
      compile 'com.android.support:design:25.+'
  }
  ```

### 3.2 트러블슈팅 2: 레이아웃 XML 및 Activity의 `androidx` 패키지 교체

1. **`activity_main.xml`**: `<androidx.constraintlayout.widget.ConstraintLayout>` 등 AndroidX 전용 위젯 태그를 표준 `<RelativeLayout>` 또는 `<LinearLayout>`으로 교체합니다.
2. **`MainActivity.java`**: `import androidx.appcompat.app.AppCompatActivity;`를 제거하고 `android.support.v7.app.AppCompatActivity`(또는 `android.app.Activity`)로 변경합니다.

![MainActivity 패키지 변경](/assets/img/posts/img_94_13.png)

### 3.3 트러블슈팅 3: `Failed to execute aapt` 리소스 링크 오류 (`themes.xml` vs `styles.xml`)

```text
Execution failed for task ':app:processDebugResources'.
> com.android.ide.common.process.ProcessException: Failed to execute aapt
```

- **원인**: 최신 템플릿이 생성한 `res/values/themes.xml` 및 `res/values-night/themes.xml`은 MaterialComponents의 `Theme.MaterialComponents.DayNight.DarkActionBar`와 `?attr/colorPrimaryVariant` 등 하위 버전 `aapt`(Android Asset Packaging Tool)가 해석할 수 없는 속성을 참조합니다.
- **해결**: `themes.xml`(및 `values-night`)을 제거하고, `AppCompat` 호환 표준 `res/values/colors.xml`과 `res/values/styles.xml`을 구성한 뒤 `AndroidManifest.xml`의 `android:theme="@style/AppTheme"`으로 연결합니다.

```xml
<!-- res/values/colors.xml -->
<?xml version="1.0" encoding="utf-8"?>
<resources>
    <color name="colorPrimary">#008577</color>
    <color name="colorPrimaryDark">#00574B</color>
    <color name="colorAccent">#D81B60</color>
</resources>
```

```xml
<!-- res/values/styles.xml -->
<resources>
    <style name="AppTheme" parent="Theme.AppCompat.Light.DarkActionBar">
        <item name="colorPrimary">@color/colorPrimary</item>
        <item name="colorPrimaryDark">@color/colorPrimaryDark</item>
        <item name="colorAccent">@color/colorAccent</item>
    </style>
</resources>
```
