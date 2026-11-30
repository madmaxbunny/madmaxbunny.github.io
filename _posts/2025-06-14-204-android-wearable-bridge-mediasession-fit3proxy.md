---
title: "Galaxy Fit3 웨어러블 브릿지(Fit3Proxy) 아키텍처: MediaSession과 VolumeProvider를 활용한 2D 매트릭스 원격 제어"
date: 2025-06-14 15:10:00 +0900
categories:
  - AI & Mobile Engineering
  - Mobile & Android
tags:
  - android
  - kotlin
  - wearable
  - mediasession
  - notification
  - fcm
  - architecture
description: "서드파티 앱 설치를 지원하지 않는 Galaxy Fit3 스마트밴드의 기본 음악 컨트롤러(MediaSession)와 알림 액션을 역발상으로 활용하여 다중 IoT 슬롯을 제어하는 Android 브릿지 아키텍처입니다."
mermaid: true
---

> **[핵심 요약]**
> 전용 서드파티 앱(Watch App) 설치가 불가능한 경량 스마트밴드 **Galaxy Fit3**의 하드웨어적 한계를 극복하기 위해, Android의 표준 **`MediaSessionCompat`**과 **`VolumeProviderCompat`**, 그리고 **`Notification.Action` / `RemoteInput`**을 브릿지로 활용한 **`Fit3Proxy`** 아키텍처를 공유합니다. 스마트밴드의 음악 재생·트랙 이동·볼륨 버튼을 **2D 제어 매트릭스 `(slotIndex, levelIndex)`**로 리매핑하고, 곡 제목·아티스트 메타데이터 영역을 실시간 상태 전광판으로 전환한 설계 원리와 스마트폰 하드웨어 볼륨키 간섭 분리 기법을 상세히 다룹니다.

---

## 1. 문제 정의와 아키텍처적 역발상 (MediaSession Hijacking as IoT Bridge)

Galaxy Watch(Wear OS)와 달리 **Galaxy Fit3(RTOS 기반 피트니스 밴드)**는 서드파티 개발자가 커스텀 워치 앱을 빌드하여 설치할 수 있는 SDK를 제공하지 않습니다. 그러나 손목 위에서 스마트홈 조명이나 긴급 원격 액션을 양방향으로 제어하고 상태를 확인해야 하는 요구사항을 해결하기 위해, Fit3가 스마트폰과 기본 통신하는 **표준 블루투스 미디어 컨트롤러(AVRCP / MediaSession)** 프로토콜에 주목했습니다.

- **입력 채널 (Fit3 $\rightarrow$ Phone)**: Fit3의 음악 컨트롤러 화면이 전송하는 `Play/Pause`, `Next/Previous`, `FastForward/Rewind`, `Volume Up/Down` 이벤트를 Android `MediaSessionCompat.Callback`과 `VolumeProviderCompat`이 가로채어 2D 매트릭스 제어 명령으로 변환합니다.
- **출력 전광판 (Phone $\rightarrow$ Fit3)**: 명령 실행 직후 변경된 슬롯 이름, ON/OFF 상태, 밝기 및 레벨 수치를 `MediaMetadataCompat`의 **`METADATA_KEY_TITLE` / `ARTIST` / `ALBUM`**에 즉시 발행하면, Fit3 화면의 곡 정보 영역이 실시간 IoT 상태 디스플레이로 작동합니다.

```mermaid
sequenceDiagram
    participant Fit3 as Galaxy Fit3 (Music Controller UI)
    participant Session as Fit3MediaSessionManager (MediaSessionCompat)
    participant Matrix as ControlMatrix & SlotRepository (2D State)
    participant FGS as ForegroundService & AlertNotifier

    Fit3->>Session: Press [Next / Prev] Button
    Session->>Matrix: Axis A (Row) Move -> Switch Active Slot (1..4)
    Matrix-->>Session: Restore Selected Slot's Saved isOn & Level
    Session-->>Fit3: Update PlaybackState (PLAYING/PAUSED Icon) & Metadata Display

    Fit3->>Session: Press [Volume Up / Down] on Wrist
    Session->>Matrix: Axis B (Col) Adjust -> Current Slot Level ±10% (0..100)
    Session-->>Fit3: Publish Updated Metadata (Title / Artist / Album)

    Fit3->>Session: Press [Play / Pause]
    Session->>Matrix: Toggle Current Slot isOn (True <-> False)
    Session-->>Fit3: Sync Fit3 Play/Pause Icon with Slot isOn State
```

---

## 2. 2D 제어 매트릭스 `(Axis A × Axis B)` 및 슬롯별 상태 동기화

단순한 1차원 제어를 넘어 4개의 디바이스 슬롯과 각 슬롯의 독립적인 출력 레벨(0~100%)을 제어하기 위해 2차원 상태 공간 **`ControlMatrix`**를 설계했습니다.

| Fit3 미디어 컨트롤 입력 | 매핑된 2D 매트릭스 제어 축 | 상태 동기화 및 UI 피드백 동작 |
| :--- | :--- | :--- |
| **Next / Previous** | **Axis A (행 이동: 슬롯 1~4 순환)** | 다른 행의 ON/OFF 상태를 리셋하지 않고, 새로 선택된 슬롯의 저장된 `isOn` 상태로 Fit3의 재생/일시정지 아이콘(`STATE_PLAYING` / `STATE_PAUSED`)을 즉시 동기화합니다. |
| **Fit3 Volume Up / Down** | **Axis B (열 이동: 현재 슬롯 레벨 ±10)** | `VolumeProviderCompat.VOLUME_CONTROL_ABSOLUTE`를 통해 현재 선택된 행(슬롯)의 고유 레벨만 0~100 범위에서 증감하고 기억합니다. |
| **Play / Pause** | **현재 슬롯의 ON/OFF 토글** | 현재 활성 슬롯의 `isOn`만 반전시키고 `PlaybackState`를 즉시 갱신합니다. |
| **Fast Forward / Rewind** | **보조 제어 (조명 밝기 ±10%)** | 밝기 제어를 지원하는 슬롯에 한해 매트릭스 레벨과 독립적으로 밝기를 조절합니다. |

### 메타데이터 전광판 포맷팅 (`publishMetadata`)

```kotlin
// Fit3 화면의 음악 정보 영역을 실시간 제어 대시보드 전광판으로 변환
val metadata = MediaMetadataCompat.Builder()
    .putString(MediaMetadataCompat.METADATA_KEY_TITLE, "[조명 제어] 거실 전등")
    .putString(
        MediaMetadataCompat.METADATA_KEY_ARTIST,
        "상태: ON | 밝기: 75% | 레벨: 50% | Menu [1/4 × L50]"
    )
    .putString(MediaMetadataCompat.METADATA_KEY_ALBUM, "Matrix [1/4 × 50%]")
    .build()
mediaSession?.setMetadata(metadata)
```

---

## 3. 핵심 엔지니어링 디테일: 스마트폰 물리 볼륨키 간섭 분리와 Soft AudioFocus

1. **원격 볼륨(`VolumeProviderCompat`)과 스마트폰 물리 볼륨키의 분리**:
   `MediaSessionCompat.setPlaybackToRemote(volumeProvider)`를 활성화하면 Fit3에서 누른 볼륨 이벤트가 `onAdjustVolume(direction)`으로 라우팅되어 Axis B(레벨)를 제어합니다. 이때 사용자가 스마트폰 본체의 물리 볼륨 버튼을 눌렀을 때 매트릭스 레벨이 잘못 바뀌지 않도록, 앱 포그라운드(`MainActivity.onKeyDown`)에서 하드웨어 `KEYCODE_VOLUME_UP`/`DOWN`을 인터셉트하여 로컬 `AudioManager.STREAM_MUSIC` 시스템 볼륨(`FLAG_SHOW_UI`)만 조절하도록 분리했습니다.
2. **Soft AudioFocus와 무음 알림 채널**:
   - 대시보드 스위치가 활성화된 동안에만 오디오 포커스를 획득하고 세션 종료 시 즉시 반환(`abandonAudioFocusRequest`)하여 Spotify나 YouTube 등 실제 미디어 앱과의 포커스 충돌을 방지합니다.
   - Foreground Service 상시 알림 채널은 `IMPORTANCE_LOW` 및 `setOnlyAlertOnce(true)`로 설정하여 매 버튼 클릭마다 메타데이터가 갱신될 때 Fit3에 불필요한 알림 진동이 울리지 않도록 억제하고, 긴급 알림 테스트 시에만 별도의 `HIGH` 중요도 채널과 커스텀 진동 패턴으로 손목 햅틱을 트리거합니다.

---

## 4. GitHub Releases API 연동 자체 인앱 업데이트 파이프라인

Google Play 스토어를 거치지 않고 사내 테스트 단말들에 최신 빌드를 즉시 배포하기 위해 **GitHub Releases API(`releases/latest`)와 `PackageInstaller`를 연동한 자체 인앱 업데이터(`AppUpdateChecker`, `ApkDownloader`, `ApkInstaller`)**를 내장했습니다.

1. 앱 실행 시 GitHub 최신 릴리스에 첨부된 `version.json`의 `versionCode`와 현재 앱의 `BuildConfig.VERSION_CODE`를 비교합니다.
2. 상위 버전이 감지되면 백그라운드에서 APK를 앱 캐시 영역으로 스트리밍 다운로드(진행률 UI 표시)한 뒤, Android `PackageInstaller`(또는 `FileProvider`) 세션을 호출하여 원탭 업데이트를 수행합니다.

---

## 5. 관련 리포지토리

- **Fit3Proxy 전체 Kotlin 소스 및 아키텍처 문서**: [https://github.com/madmaxbunny/Fit3Proxy](https://github.com/madmaxbunny/Fit3Proxy)
