---
title: "2달러 이어픽을 위험 권한 없는 Kotlin 뷰어로 재구현"
date: 2026-12-01 07:40:00 +0900
categories:
  - AI & Mobile Engineering
  - Mobile & Android
tags:
  - safeearpick
  - android-kotlin
  - udp-jpeg
  - wifi-network-binding
  - least-privilege
description: "2달러 무선 이어픽의 불투명한 벤더 앱을 대체하여, 위험 권한과 네이티브 라이브러리 없이 로컬 UDP JPEG만 수신하는 순수 Kotlin 뷰어의 Wi-Fi 바인딩과 프레임 재조립을 설명합니다."
mermaid: true
---

> **[핵심 요약]**
> 2달러 안팎의 무선 비주얼 이어픽을 구매한 뒤, 동봉된 중국산 뷰어가 귀 안쪽 영상과 무관한 위험 권한과 난독화 네이티브 라이브러리를 포함하는 점을 확인하고 수신 경로만 다시 작성했습니다. **SafeEarpick**은 오프라인 Wi-Fi AP에 프로세스를 고정한 뒤, Beken 계열 두 펌웨어의 UDP JPEG를 순수 Kotlin으로 재조립합니다. G-센서 포트 `52219`를 세션 동안 열어 두어 약 1분 내 펌웨어 종료를 막고, 위험 런타임 권한 0개와 네이티브 `.so` 0개로 통신 범위를 로컬 AP 안으로 한정합니다.

---

## 1. 아키텍처 배경 및 문제 정의 (Context & Problem Space)

저가 무선 이어픽은 손잡이 끝의 카메라를 스마트폰에 직접 꽂아 쓰는 제품이 아닙니다. 기기가 인터넷 없는 Wi-Fi AP로 뜨고, 폰은 그 AP에 접속한 뒤 게이트웨이로 UDP 조각을 받아 JPEG 프레임을 조립합니다. 영상은 클라우드를 거치지 않아도 됩니다. 하지만 동봉 앱은 소스를 공개하지 않아, 영상이 실제로 기기 안에만 머무르는지 코드로 확인할 수 없었습니다.

검토에서 문제로 둔 지점은 세 가지입니다.

1. **권한 범위가 기능보다 넓습니다.** 로컬 영상 수신만으로 설명되지 않는 위치, 블루투스, 저장소, 카메라, 시스템 설정 변경 권한이 벤더 배포물의 일반적인 표면이었습니다. 귀 안쪽 화면은 그 자체로 민감하므로, 앱이 그 밖으로 권한을 가져가는 구성을 그대로 두기 어렵습니다.
2. **프로토콜이 난독화 네이티브 라이브러리 뒤에 있습니다.** 소켓 명령과 헤더 레이아웃을 정적 검토로 확정하기 어렵고, 앱이 AP 밖으로 어떤 목적지를 여는지 릴리스 바이너리만으로 감사하기 어렵습니다.
3. **Android가 오프라인 Wi-Fi를 버리려 합니다.** AP에 `NET_CAPABILITY_INTERNET`이 없으면 플랫폼은 소켓을 셀룰러로 보냅니다. 사용자는 인터넷 없음 경고를 보고, 앱은 영상을 한 프레임도 받지 못합니다.

재구현 목표는 기능을 늘리는 것이 아닙니다. 기기 AP 안에서 JPEG를 받아 화면에 올리고, 사용자가 눌렀을 때만 사진을 저장하는 범위로 구현을 자르는 것입니다.

```mermaid
flowchart LR
    Phone["SafeEarpick"] -->|"process bind"| Ap["Offline Wi-Fi AP"]
    Phone -->|"probe UDP 46526"| Ap
    Ap -->|"BekenTxin UDP 44506"| Asm["FrameReassembler"]
    Ap -->|"ViiBeken UDP 7080"| Asm
    Phone -->|"keepalive UDP 52219"| Ap
    Asm --> View["ImageView"]
    View -->|"user shutter"| Media["MediaStore"]
```

애플리케이션 ID는 `io.github.madmaxbunny.safeearpick`입니다. `minSdk 26`, `targetSdk 35`, Kotlin JVM 17이며 UI는 Material 3 다크 테마의 단일 `MainActivity`입니다.

---

## 2. 대안 검토 및 기술적 트레이드오프 (Architecture Decisions & Trade-offs)

동봉 앱을 지우고 뷰어를 다시 쓰는 비용과, 네이티브 라이브러리를 감싸 권한만 줄이는 비용을 비교했습니다. 채택 기준은 감사 가능한 수신 경로입니다.

| 비교 항목 | 벤더 앱 유지 | 네이티브 라이브러리 래핑 | 순수 Kotlin UDP (채택) |
| :--- | :--- | :--- | :--- |
| **동작 메커니즘** | 난독화 패키지가 세션과 영상을 모두 소유 | JNI로 `.so`를 호출하고 권한만 축소 | `DatagramSocket`으로 프로브, 시작 명령, JPEG 조각 조립 |
| **감사 및 권한** | 위치·저장소·카메라 등 위험 권한과 불투명 바이너리가 남음 | 소켓 구현이 `.so`에 남아 외부 통신을 소스에서 부정하기 어려움 | 일반 권한 3개. `INTERNET`, `ACCESS_NETWORK_STATE`, `CHANGE_NETWORK_STATE` |
| **호환 범위** | 제조사가 넣은 펌웨어 변형을 그대로 지원 | 동봉 라이브러리가 아는 SoC만 지원 | `BekenTxin`, `ViiBeken` 두 종과 자동 판별. 다른 칩은 명시적으로 미지원 |
| **채택 사유** | 2달러 기기의 편의보다 권한 표면이 큼 | 공격 표면의 핵심이 네이티브에 남음 | 수신 경로를 로컬 UDP JPEG로 한정할 수 있음 |

의존성도 같은 기준으로 잘랐습니다. `androidx.core:core-ktx:1.13.1`, `androidx.appcompat:appcompat:1.7.0`, `com.google.android.material:material:1.12.0` 세 가지 외의 HTTP 클라이언트는 두지 않았습니다. `android:allowBackup="false"`로 앱 데이터가 클라우드 백업과 ADB 백업에 들어가지 않게 했습니다.

---

## 3. 핵심 설계 및 구현 (Core Implementation & Internals)

구현은 세 모듈입니다. `WifiNetworkBinder`가 오프라인 AP에 프로세스를 묶고 게이트웨이 주소를 뽑습니다. `EarpickStreamClient`가 펌웨어를 가른 뒤 JPEG를 조립합니다. `MainActivity`는 프리뷰, 제스처, 명시적 저장만 담당합니다.

### 3.1 오프라인 AP에 프로세스를 고정

`NetworkRequest`에서 인터넷 capability를 제거해야 인터넷이 없는 이어픽 AP가 후보가 됩니다. 콜백의 `bindProcessToNetwork`가 이후 `DatagramSocket`의 기본 경로를 그 네트워크로 고정합니다. 게이트웨이는 기본 라우트의 IPv4, 그다음 임의 IPv4 게이트웨이, 마지막으로 로컬 주소의 마지막 옥텟을 `1`로 바꾼 값 순서로 구합니다. 본문의 주소는 사설 AP 대역을 RFC 5737 문서용 주소로 바꾼 표기입니다.

```kotlin
val request = NetworkRequest.Builder()
    .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
    .removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
    .build()

connectivityManager.requestNetwork(request, object : ConnectivityManager.NetworkCallback() {
    override fun onAvailable(network: Network) {
        connectivityManager.bindProcessToNetwork(network)
        val gateway = extractGatewayIp(connectivityManager.getLinkProperties(network))
        onStateChanged(true, gateway)
    }

    override fun onLost(network: Network) {
        connectivityManager.bindProcessToNetwork(null)
        onStateChanged(false, null)
    }
})
```

연결 버튼은 탐색된 게이트웨이로 `EarpickStreamClient`를 시작합니다. 탐색 전 폴백은 AP 게이트웨이이며, 글에서는 `192.0.2.1`로 표기합니다. 프리뷰는 `keepScreenOn`으로 유지하고, 완료된 JPEG마다 1초 창의 프레임 수를 HUD에 표시합니다.

### 3.2 두 펌웨어의 헤더를 한 재조립기로

자동 모드는 서브넷 브로드캐스트 `192.0.2.255:46526`으로 프로브 `[0x66, 0x30, 0x01, 0x01]`을 두 번 보냅니다. 소켓 타임아웃은 `1500ms`입니다. 응답이 있으면 `BekenTxin`, 타임아웃이면 `ViiBeken`입니다. 프로브를 한 번만 보내면 유실 한 번에 반대 펌웨어로 오판합니다.

| 항목 | BekenTxin | ViiBeken |
| :--- | :--- | :--- |
| **영상 소켓** | 로컬 바인드 `UDP 44506`, 시작 `[0x20, 0x36]`, 중지 `[0x20, 0x37]` | 로컬 바인드 `UDP 7080`, 시작·중지 명령 동일 |
| **세션 유지** | `UDP 52219`에 `[0x86, 0x06, 0x01]`을 보내고 세션 동안 드레인 | 별도 채널 없음 |
| **헤더** | 4바이트. `[0]` 프레임 ID, `[1]` EOF, `[2]` 시퀀스 | 12바이트. `[2]` 패킷 수, `[3]` 시퀀스, 페이로드는 오프셋 12 |
| **시퀀스 의미** | EOF 패킷의 시퀀스 값이 곧 조각 개수 | `[2]`가 선언된 조각 개수 |

시퀀스는 1부터 시작합니다. 조각 인덱스는 `seq - 1`입니다. 0-based로 읽으면 모든 조각이 한 칸 밀리고 JPEG SOI가 깨집니다.

`BekenTxin`에서 `52219`를 먼저 닫으면 펌웨어가 ICMP Port Unreachable을 받고 약 1분 안에 스스로 종료합니다. 그래서 영상 소켓과 별도 스레드가 G-센서 소켓을 세션 끝까지 비웁니다. 데이터 소켓 타임아웃은 `3000ms`이며, 타임아웃마다 G-센서 명령과 시작 명령을 다시 보냅니다.

```kotlin
val gSocket = DatagramSocket(null).apply {
    reuseAddress = true
    bind(InetSocketAddress(52219))
    soTimeout = 3000
}
gSocket.send(DatagramPacket(GSENSOR_CMD, GSENSOR_CMD.size, gateway, 52219))

val video = DatagramSocket(null).apply {
    reuseAddress = true
    bind(InetSocketAddress(44506))
    soTimeout = 3000
}
video.send(DatagramPacket(START_IMG, START_IMG.size, gateway, 44506))

val frameId = buf[0].toInt() and 0xFF
val isEof = buf[1].toInt() == 1
val seq = buf[2].toInt() and 0xFF
val jpeg = reassembler.addPacket(
    frameId = frameId,
    pkgIndex = seq - 1,
    isEof = isEof,
    declaredPkgCount = seq,
    payloadLen = packet.length - 4
)
```

`FrameReassembler`는 슬롯 5개의 링입니다. 키는 `frameId % 5`입니다. 인덱스가 `0..63` 밖이거나 페이로드 길이가 `1..1472` 밖이면 패킷을 버립니다. `1472`는 이더넷 MTU `1500`에서 IPv4와 UDP 헤더를 뺀 실용 상한입니다. EOF에서 선언된 개수와 수신 개수가 같고 중간에 길이가 0인 구멍이 없을 때만 `ByteArray`를 콜백합니다.

화면 조작은 프로토콜과 분리했습니다. 핀치 줌은 `1.0`배에서 `4.0`배, 확대 중에만 팬하고, 더블 탭은 `1.0`배로 되돌립니다. 90도 회전과 좌우 반전은 `ImageView`의 `rotation`과 `scaleX` 부호입니다. 사진은 셔터 버튼을 눌렀을 때만 `MediaStore`에 `Pictures/SafeEarpick/earpick_yyyyMMdd_HHmmss.jpg`로 넣고, JPEG 품질은 `95`입니다. Android 10 이상은 `RELATIVE_PATH`를 쓰므로 `WRITE_EXTERNAL_STORAGE`가 필요 없습니다.

---

## 4. 트러블슈팅 및 검증 결과 (Troubleshooting & Verification)

### 4.1 소켓은 열리는데 프레임이 0장

**증상.** AP에 붙고 `연결 시작`을 눌러도 HUD가 수신 중으로 바뀌지 않습니다.

**원인.** Wi-Fi에 인터넷 capability가 없으면 Android가 프로세스의 UDP를 셀룰러 기본 네트워크로 보냅니다. 프로브와 시작 명령이 이어픽 게이트웨이에 닿지 않습니다.

**조치.** 인터넷 capability를 제거한 요청으로 AP를 잡고 `bindProcessToNetwork`를 호출합니다. `onLost`에서는 `null`로 풀어 셀룰러 고정이 남지 않게 합니다.

### 4.2 영상이 나온 뒤 약 1분 만에 기기가 꺼짐

**증상.** `BekenTxin`으로 프리뷰가 시작된 뒤 기기가 대기 상태로 돌아갑니다.

**원인.** 펌웨어는 `UDP 52219` 세션이 살아 있는지로 폰의 시청 여부를 판단합니다. 앱이 포트를 닫으면 ICMP Port Unreachable이 돌아가고 펌웨어가 종료합니다. 영상 포트 `44506`만 유지하는 것으로는 부족합니다.

**조치.** `52219`를 `SO_REUSEADDR`로 묶고 타임아웃을 삼킨 드레인 스레드를 세션 동안 유지합니다. `44506`이 `3000ms` 동안 잠잠하면 G-센서 명령과 `[0x20, 0x36]`을 다시 보냅니다. 사용자가 끊을 때만 `[0x20, 0x37]`을 보냅니다.

### 4.3 프레임은 오는데 JPEG가 깨짐

**증상.** 비트맵 디코드가 `null`이거나 화면이 깨집니다.

**원인.** 두 펌웨어는 시작 명령이 같고 헤더 길이가 다릅니다. 4바이트 헤더를 12바이트로 읽으면 페이로드 앞부분이 잘리고, 시퀀스를 0-based로 보면 조각 순서가 한 칸 어긋납니다. 프로브가 한 번뿐이면 타임아웃이 `ViiBeken`으로 떨어져 반대 레이아웃을 적용합니다.

**조치.** `46526` 응답 유무로 `headerSize`를 4 또는 12에 고정하고, 인덱스는 `seq - 1`로 계산합니다. 프로브는 간격 없이 두 번 전송합니다.

### 4.4 슬롯 재사용 시 길이 테이블

성공한 프레임은 사용 구간의 `chunkSizes`를 0으로 되돌립니다. 프레임 ID가 바뀌는 `reset()`은 수신 카운터만 지우고 길이 배열은 그대로 둡니다. 손실 직후 같은 슬롯을 다시 쓰면 이전 길이가 남아 수신 카운트가 늘지 않고 조립이 멈출 수 있습니다. 식별자가 바뀌는 순간 길이 테이블도 함께 폐기하는 편이 안전합니다. 현재 공개 소스는 성공 경로와 경계 검사에 의존합니다.

### 4.5 검증으로 확인한 범위

병합 매니페스트 기준으로 위험 런타임 권한은 0개입니다. 위치, 블루투스, 저장소, 카메라, `WRITE_SETTINGS`는 없습니다. 네이티브 `.so`는 0개이고, 직접 의존성은 AndroidX 3종입니다. HTTP 클라이언트와 외부 도메인 상수는 없습니다. 사진 쓰기는 셔터 콜백 한 곳입니다. 정량 지표로 남긴 값은 권한 개수, 라이브러리 개수, 줌 상한 `4.0`, 저장 품질 `95`, 프로브 타임아웃 `1500ms`, 수신 타임아웃 `3000ms`입니다. 처리량 배율을 별도 부하 시험으로 주장하지는 않습니다. 다른 칩의 펌웨어는 이 UDP 두 종으로 영상이 나오지 않으면 미지원입니다.

---

## 5. 운영 체크리스트 및 관련 리포지토리 (Summary & References)

실사용 전에 아래를 확인합니다.

- 폰 설정에서 이어픽 AP에 연결한 뒤, 인터넷 없음 경고가 나와도 그 네트워크를 유지합니다. 검증된 네트워크로 바꾸면 프로세스 바인딩이 풀립니다.
- 첫 연결은 `자동 감지`로 둡니다. 프로브 응답이 없는 기기만 `ViiBeken`을 수동 선택합니다.
- `BekenTxin` 세션에서 `52219`를 먼저 닫지 않습니다. 종료는 앱의 연결 해제 한 경로로 모읍니다.
- 저장소 권한을 추가해 상시 녹화하지 않습니다. 저장은 사용자가 셔터를 누른 프레임만 `MediaStore`에 넣습니다.
- 릴리스 빌드의 R8은 꺼져 있습니다. 배포 정책을 바꿀 때는 프로토콜 상수가 난독화 대상이 아닌지만 확인하면 됩니다. 소켓 명령은 문자열이 아니라 바이트 상수입니다.
- 게이트웨이가 잡히지 않으면 AP의 IPv4를 확인하고, 문서 예시의 `192.0.2.1`이 아니라 실제 AP 게이트웨이로 바인딩됐는지 HUD의 준비 주소를 봅니다.

공개 저장소는 [SafeEarpick](https://github.com/madmaxbunny/SafeEarpick)입니다. 디버그 패키지는 `./gradlew assembleDebug`로 만들고, 실행 컴포넌트는 `io.github.madmaxbunny.safeearpick/.MainActivity`입니다.
