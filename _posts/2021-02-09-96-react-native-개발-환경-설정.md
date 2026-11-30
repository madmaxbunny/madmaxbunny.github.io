---
title: "멀티 OS(macOS·Windows·Ubuntu) 기반 React Native 크로스플랫폼 빌드 환경 구축 및 트러블슈팅"
date: 2021-02-09 23:51:53 +0900
categories:
  - AI & Mobile Engineering
  - Mobile & Android
tags:
  - react-native
  - android
  - ios
  - nvm
  - cocoapods
  - gradle
  - troubleshooting
description: "macOS, Windows 10, Ubuntu 20.04 환경에서 NVM·JDK·Android SDK·CocoaPods 기반의 React Native 빌드 파이프라인을 구성하고 12가지 핵심 빌드 오류를 해결한 엔지니어링 노트입니다."
---

> **[핵심 요약]**
> React Native 크로스플랫폼 프로젝트는 Node.js(Metro Bundler), JDK, Android SDK(Gradle), Xcode(CocoaPods)가 동시에 맞물려 동작하므로 OS별 환경 변수와 버전 호환성 관리가 매우 까다롭습니다. 본 아티클에서는 **macOS, Windows, Ubuntu Linux** 3대 운영체제에서의 표준 개발 환경 구축 절차와 함께, 실무에서 겪은 **`gradlew` 권한 오류, `tools.jar` 누락, CocoaPods `OpenSSL-Universal` 버전 충돌, NVM 세션 격리, 오프라인 JS 번들 패키징, PowerShell 실행 정책(`RemoteSigned`), SDK 라이선스 승인** 등 10여 가지 트러블슈팅 케이스를 체계적으로 정리합니다.

---

## 1. macOS 환경 구축 (Android & iOS 동시 빌드)

iOS(`xcodebuild`)와 Android(`gradlew`) 양쪽 네이티브 빌드를 모두 수행할 수 있는 macOS 환경의 표준 구성입니다.

### 1.1 NVM 기반 Node.js 버전 격리 및 필수 툴체인 설치

프로젝트별로 요구하는 Node.js 버전이 다르므로 시스템 전역 설치 대신 **NVM(Node Version Manager)**을 사용해 런타임을 격리합니다.

```bash
# 1. NVM 설치 및 LTS Node.js 버전 활성화
curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.39.7/install.sh | bash
nvm install 14.16.1
nvm use 14.16.1
nvm alias default 14.16.1 # VS Code 내장 터미널 등 신규 쉘 세션에서도 기본 버전 고정

# 2. iOS 네이티브 의존성 관리자 CocoaPods 및 React Native CLI 설치
sudo gem install cocoapods
pod --version
npm install -g react-native-cli
```

### 1.2 `~/.zshrc` 환경 변수 구성 (`ANDROID_HOME`, `JAVA_HOME`, `NVM_DIR`)

Android Studio SDK Manager에서 Android SDK Platform과 Command-line Tools를 설치한 후 `~/.zshrc`에 경로를 명시합니다.

![macOS Android SDK 설정](/assets/img/posts/img_96_01.png)

```bash
# ~/.zshrc
export ANDROID_HOME=$HOME/Library/Android/sdk
export PATH=$PATH:$ANDROID_HOME/emulator
export PATH=$PATH:$ANDROID_HOME/tools
export PATH=$PATH:$ANDROID_HOME/tools/bin
export PATH=$PATH:$ANDROID_HOME/platform-tools

export JAVA_HOME=/Library/Java/JavaVirtualMachines/jdk1.8.0_221.jdk/Contents/Home
export PATH=$PATH:$JAVA_HOME/bin

export VSCODE_HOME="/Applications/Visual Studio Code.app/Contents/Resources/app/bin"
export PATH=$PATH:"$VSCODE_HOME"

export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && \. "$NVM_DIR/nvm.sh"
```

---

## 2. macOS 빌드 트러블슈팅 6선

### Case 1: `./gradlew app:installDebug` 실행 권한 거부 오류
- **증상**: `Error: Command failed: ./gradlew app:installDebug -PreactNativeDevServerPort=8081`
- **원인 및 해결**: Git 체크아웃 과정에서 `android/gradlew` 래퍼 스크립트의 실행 비트(`+x`)가 유실된 경우입니다.
  ```bash
  cd android && chmod +x gradlew && cd ..
  ```

### Case 2: `:app:compileDebugJavaWithJavac` — `Could not find tools.jar`
- **증상**: `Execution failed for task ':app:compileDebugJavaWithJavac'. > Could not find tools.jar.`
- **원인 및 해결**: JDK 대신 JRE만 참조하고 있거나 `JAVA_HOME` 환경 변수가 누락된 상태입니다. `~/.zshrc`에 정확한 JDK 홈 경로(`.../Contents/Home`)를 `JAVA_HOME`으로 등록하고 `source ~/.zshrc`를 적용합니다.

### Case 3: iOS 빌드 실패 (`xcodebuild exited with error code 65` & `Podfile.lock` 누락)
- **증상**: `error Could not find "Podfile.lock"... OpenSSL-Universal requires CocoaPods version >= 1.9, which is not satisfied by your current version, 1.8.4.`
- **원인 및 해결**: 써드파티 Podspec(`DoubleConversion`, `RCT-Folly`, `OpenSSL-Universal`)이 상위 버전의 CocoaPods을 요구하여 네이티브 의존성 링크가 깨진 경우입니다.
  ```bash
  sudo gem install cocoapods
  cd ios
  pod repo update
  pod install
  cd ..
  npx react-native run-ios
  ```

### Case 4: Node.js 구버전 참조로 인한 `async function` 구문 오류 (`SyntaxError`)
- **증상**: `npm start` 실행 시 `@react-native-community/cli/build/index.js`에서 `SyntaxError: missing ) after argument list` (Node v6.x로 실행됨).
- **원인 및 해결**: NVM으로 상위 노드를 설치했더라도 VS Code 내장 터미널 등 새 프로세스에서는 `default` 별칭이 가리키는 구버전 노드가 로드됩니다. 반드시 **`nvm alias default 14.16.1`**로 기본 버전을 고정하고, 새 노드 버전에는 글로벌 패키지(`react-native-cli`)를 재설치해야 합니다(NVM은 노드 버전별로 글로벌 `node_modules` 영역을 완전히 격리합니다).

### Case 5: Metro 미연결 또는 `index.android.bundle` 패키징 오류
- **증상**: `Make sure you're either running Metro or that your bundle 'index.android.bundle' is packaged correctly for release.`
- **해결 절차**: 오프라인 에셋 번들을 명시적으로 생성하고 Gradle 클린 빌드를 수행합니다.
  ```bash
  mkdir -p android/app/src/main/assets
  npx react-native bundle \
    --platform android \
    --dev false \
    --entry-file index.js \
    --bundle-output android/app/src/main/assets/index.android.bundle \
    --assets-dest android/app/src/main/res
  cd android && ./gradlew clean && cd ..
  npx react-native run-android
  ```

---

## 3. Windows 10 환경 구축 및 AMD/PowerShell 트러블슈팅

### 3.1 `nvm-windows` 및 AMD Ryzen 에뮬레이터 하이퍼바이저 구성

Windows 환경에서는 `nvm-windows`(`nvm-setup.zip`)를 설치하고 `nvm install <version>` 후 반드시 `nvm use <version>`으로 심볼릭 링크를 활성화해야 합니다.
또한 AMD Ryzen 프로세서 환경에서는 Android Studio SDK Tools에서 **`Android Emulator Hypervisor Driver for AMD Processors`**를 설치하여 하드웨어 가속을 활성화합니다.

![Windows Android SDK Tools 설정](/assets/img/posts/img_96_02.png)

### 3.2 Windows 트러블슈팅: PowerShell `PSSecurityException` (`UnauthorizedAccess`)

- **증상**: VS Code 터미널(PowerShell)에서 `react-native` 명령 실행 시 `이 시스템에서 스크립트를 실행할 수 없으므로 ...\react-native.ps1 파일을 로드할 수 없습니다.` 보안 오류 발생.
- **원인 및 해결**: Windows PowerShell의 기본 실행 정책(`ExecutionPolicy`)이 모든 스크립트 실행을 차단하는 `Restricted`로 되어 있기 때문입니다. 관리자 권한 PowerShell에서 서명된 원격 스크립트 및 로컬 스크립트 실행을 허용하는 **`RemoteSigned`**로 변경합니다.

![PowerShell Set-ExecutionPolicy 설정](/assets/img/posts/img_96_03.png)

```powershell
# 관리자 권한 PowerShell에서 실행 정책 변경
Set-ExecutionPolicy RemoteSigned -Scope CurrentUser
```

---

## 4. Ubuntu 20.04 Linux 환경 구축 및 SDK 라이선스·ADB 트러블슈팅

VirtualBox 등 가상 머신 위의 Ubuntu 환경에서는 중첩 가상화(Nested Virtualization) 제약으로 Android 에뮬레이터 구동이 제한될 수 있으므로 실제 Android 단말을 USB 브릿지로 연결하여 빌드·검증합니다.

### Case 1: Android SDK 라이선스 미승인 오류
- **증상**: `Failed to install the app. Please accept all necessary Android SDK licenses using Android SDK Manager: "$ANDROID_HOME/tools/bin/sdkmanager --licenses".`
- **해결**: CLI에서 일괄 라이선스 동의 명령을 실행하거나 SDK Tools에서 `Google Play Licensing Library`를 추가 설치합니다.
  ```bash
  yes | $ANDROID_HOME/tools/bin/sdkmanager --licenses
  ```

### Case 2: 연결된 물리 디바이스 미인식
- **증상**: `Make sure you have an Android emulator running or a device connected.`
- **해결**: `ANDROID_HOME/platform-tools`가 `PATH`에 등록되어 있는지 확인하고 ADB 데몬의 디바이스 연결 상태를 재점검합니다.
  ```bash
  adb kill-server
  adb start-server
  adb devices
  ```
