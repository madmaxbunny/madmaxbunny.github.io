---
title: "Raspberry Pi 5 기반 온디바이스 AI 음성 비서(AiSpeaker4) 아키텍처: Whisper.cpp JNI 추론과 SSH Direct-Deploy 파이프라인"
date: 2025-11-15 14:20:00 +0900
categories:
  - AI & Mobile Engineering
  - AI & Agent Systems
tags:
  - java-21
  - whisper-cpp
  - jni
  - raspberry-pi
  - porcupine
  - openai
  - edge-ai
  - systemd
description: "Raspberry Pi 5 환경에서 Java 21, Picovoice Porcupine 웨이크워드, 로컬 whisper.cpp JNI 음성 인식, OpenAI Intent Routing을 결합한 저지연 온디바이스 AI 스피커 아키텍처입니다."
mermaid: true
---

> **[핵심 요약]**
> 클라우드 STT API의 네트워크 지연과 상시 오디오 스트리밍 비용을 해결하기 위해 **Raspberry Pi 5 (ARM Cortex-A76, 8GB RAM)** 환경에서 구동되는 **Java 21 기반 온디바이스 AI 음성 비서(`AiSpeaker4`)**를 설계·구현한 아키텍처를 공유합니다. 단일 USB 마이크 캡처 자원을 웨이크워드 엔진(`Picovoice Porcupine`)과 음성 녹음기(`AutoRecorder`) 간에 충돌 없이 스위칭하는 오디오 파이프라인, C++ `whisper.cpp` 네이티브 엔진의 JNI 싱글톤 바인딩, 그리고 무거운 CI/CD 에이전트 없이 15초 내에 배포·검증을 마치는 **SSH Direct-Deploy 및 하드웨어 온도 스로틀링 감시 체계**를 다룹니다.

---

## 1. 아키텍처 개요 및 파이프라인 설계

엣지 디바이스(Raspberry Pi 5)에서 음성 비서를 구축할 때 가장 큰 기술적 과제는 **1) 마이크 하드웨어 라인(`TargetDataLine`)의 독점 점유 충돌 방지**, **2) 로컬 STT 모델의 메모리 로딩 오버헤드 제거**, **3) LLM 응답을 스마트홈 제어(Philips Hue)와 자연어 음성 합성(TTS)으로 분기하는 Intent Routing**입니다.

```mermaid
flowchart TD
    Mic["USB Microphone (ALSA Card 2)"] --> Porcupine["1. Wake Word Detection (Picovoice Porcupine)"]
    Porcupine -->|"감지 성공 시 TargetDataLine 해제 및 전환"| Recorder["2. AutoRecorder (동적 노이즈 캘리브레이션 & VAD)"]
    Recorder --> Preproc["3. AudioPreprocessor & Resampler (16kHz Mono PCM)"]
    Preproc --> Whisper["4. WhisperJniSttService (whisper.cpp JNI Local STT)"]
    Whisper --> Router["5. ChatGptService (LLM Prompt Intent Routing)"]
    Router -->|"SmartHome Action"| Hue["PhilipsHueService (REST Bridge On/Off)"]
    Router -->|"Dialogue Response"| TTS["6. GoogleTTSService & AsyncWavPlayer"]
    TTS --> Speaker["USB Speaker (ALSA Card 3)"]
```

### 타겟 하드웨어 및 런타임 명세 (`hardware_spec.yaml`)

단일 선언적 명세 파일(`hardware_spec.yaml`)을 통해 타겟 보드의 ALSA 사운드 카드 인덱스와 서멀 스로틀링(Thermal Throttling) 임계값을 코드와 분리하여 관리합니다.

| 구분 | 프로덕션 타겟 스펙 |
| :--- | :--- |
| **Target Board / SoC** | Raspberry Pi 5 Model B Rev 1.0 / Broadcom BCM2712 (4-Core ARM Cortex-A76 @ 2.4GHz) |
| **Memory / OS** | 8GB LPDDR4X / Debian GNU/Linux 12 (bookworm, 64-bit aarch64) |
| **Runtime Environment** | Eclipse Temurin JDK 21 LTS (`/opt/jdk-21`), Apache Maven 3.8.7, Python 3.11 |
| **Audio Capture / Playback** | ALSA Capture: `Card 2, Device 0 (UsbMic)` / Playback: `Card 3, Device 0 (USB PnP Audio)` |

---

## 2. 단일 마이크 하드웨어 자원 스위칭과 오디오 전처리

리눅스 ALSA 오디오 서브시스템에서는 하나의 프로세스가 `TargetDataLine`을 열어 마이크를 점유하고 있는 동안 다른 모듈이 동일 하드웨어 라인을 열려고 하면 `LineUnavailableException`이 발생합니다.

`AiSpeaker4`에서는 상시 대기하는 **Porcupine 웨이크워드 루프**와 발화 구간만 녹음하는 **`AutoRecorder`**가 마이크 자원을 안전하게 주고받도록 상태 머신을 설계했습니다.

1. **부트스트랩 시점의 `WhisperContext` 선로딩(Eager Singleton) & `AutoRecorder` 지연 초기화(Lazy Init)**:
   수백 MB 크기의 GGML 모델(`ggml-small.bin`)을 매 발화 시점마다 디스크에서 읽으면 수 초의 지연이 발생합니다. 따라서 `WhisperJniSttService`는 애플리케이션 시작 시 단 한 번만 네이티브 메모리에 모델을 적재하고, 마이크 라인을 여는 `AutoRecorder`는 웨이크워드가 감지되어 Porcupine이 마이크 라인을 잠시 해제한 직후에만 Lazy하게 초기화합니다.

```java
package org.devlion.aispeaker4.service;

import io.github.givimad.whisperjni.WhisperContext;
import io.github.givimad.whisperjni.WhisperJNI;
import org.devlion.aispeaker4.config.ConfigReader;
import org.devlion.aispeaker4.utils.AutoRecorder;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;

public class WhisperJniSttService {

    private static WhisperJniSttService instance;
    private static final int PREFERRED_SAMPLE_RATE = 16000;

    private AutoRecorder autoRecorder;
    private WhisperJNI whisper;
    private WhisperContext context;

    public static synchronized WhisperJniSttService getInstance() {
        if (instance == null) {
            instance = new WhisperJniSttService();
            try {
                WhisperJNI.loadLibrary();
                WhisperJNI.setLibraryLogger(line -> { /* 네이티브 C++ 표준 출력 억제 */ });
                instance.initializeModel();
            } catch (IOException e) {
                throw new RuntimeException("Whisper JNI 네이티브 초기화 실패", e);
            }
        }
        return instance;
    }

    private void initializeModel() throws IOException {
        long startTime = System.currentTimeMillis();
        whisper = new WhisperJNI();

        String configModelPath = ConfigReader.getWhisperModelPath();
        Path modelPath = (configModelPath != null && !configModelPath.isBlank())
                ? Paths.get(configModelPath)
                : extractModelFromJar("models/stt/ggml-small.bin");

        // GGML 모델 가중치를 네이티브 힙(C++ WhisperContext)에 상주 적재
        context = whisper.init(modelPath);
        System.out.printf("Whisper 모델 초기화 완료 (%dms)%n", System.currentTimeMillis() - startTime);
    }

    // Porcupine이 마이크 점유를 해제한 후 실제 STT 녹음 시점에만 AutoRecorder 활성화
    private void ensureAutoRecorderInitialized() {
        if (autoRecorder == null) {
            autoRecorder = new AutoRecorder(PREFERRED_SAMPLE_RATE);
        }
    }
}
```

2. **동적 노이즈 캘리브레이션 및 16kHz 리샘플링**:
   - **`AutoRecorder`**: 녹음 시작 직후 주변 배경 소음(Ambient Noise Floor)의 RMS 에너지를 측정하여 동적 임계값을 설정하고, 사용자의 발화가 끝난 뒤 무음 구간이 일정 시간 지속되면 자동으로 녹음을 종료합니다.
   - **`AudioPreprocessor` & `AudioResampler`**: 노이즈 게이트(Noise Gate)와 고주파 대역을 보강하는 프리엠파시스(Pre-emphasis) 필터를 적용한 뒤, Whisper 모델의 표준 입력 규격인 **16kHz, 16-bit Mono float 배열**로 변환하여 추론 정확도를 극대화합니다.

---

## 3. LLM 프롬프트 기반 Intent Routing 및 스마트홈(Philips Hue) 제어

STT를 통해 변환된 텍스트는 `ChatGptService`로 전달됩니다. 별도의 무거운 분류 모델을 추가로 띄우지 않고, 시스템 프롬프트에 **제어 명령 키워드 프로토콜**을 정의하여 LLM이 일반 대화 응답과 스마트홈 하드웨어 제어를 동시에 판별하도록 구성했습니다.

- 사용자가 *"거실 불 켜줘"* 또는 *"조명 어둡게 해줘"*라고 발화하면 LLM이 의도를 파악해 정형화된 액션 토큰을 반환하고, `PhilipsHueService`가 로컬 네트워크의 Hue Bridge REST API를 즉시 호출하여 조명을 제어합니다.
- 응답 텍스트는 `GoogleTTSService`를 거쳐 WAV 오디오로 합성되며, `AsyncWavPlayer`가 별도 스레드에서 비동기 재생을 수행하고 완료 즉시 다시 Porcupine 웨이크워드 대기 루프로 복귀합니다.

---

## 4. SSH Direct-Deploy 파이프라인 및 하드웨어 리소스 감시

라즈베리파이와 같은 ARM 엣지 장비에 무거운 Jenkins 에이전트나 컨테이너 레지스트리를 구동하면 정작 AI 추론에 필요한 CPU와 RAM이 고갈됩니다. 이를 해결하기 위해 개발 머신에서 단 한 줄의 `./deploy.sh` 실행만으로 **15~30초 내에 동기화·빌드·데몬 재시작·헬스체크**를 끝내는 **SSH Direct-Deploy** 파이프라인을 구축했습니다.

```bash
#!/bin/bash
set -e

TARGET="yorsild@192.168.0.239"
REMOTE_DIR="/home/yorsild/AiSpeaker4"

# 1. 대용량 GGML AI 모델 바이너리(models/)와 로컬 시크릿(config.properties)은 보존하면서 변경된 Java 소스만 고속 증분 동기화
rsync -avz --delete \
  --exclude '.git' \
  --exclude 'target/' \
  --exclude 'models/' \
  --exclude 'config.properties' \
  ./ ${TARGET}:${REMOTE_DIR}/

# 2. 타겟 보드(ARM64)에서 네이티브 증분 빌드 및 systemd 데몬 재시작
ssh ${TARGET} << 'EOF'
  cd /home/yorsild/AiSpeaker4
  mvn compile package -DskipTests
  sudo systemctl restart aispeaker.service
  sudo systemctl status aispeaker.service --no-pager
EOF
```

또한 Zero-Dependency Python 3 스크립트(`monitor.py`)를 통해 라즈베리파이 5의 CPU 코어 온도(`/sys/class/thermal/thermal_zone0/temp`), 메모리 점유율, ALSA 사운드 카드 연결 상태를 실시간 계측하여 80°C 이상의 서멀 스로틀링 징후를 사전에 감지합니다.

---

## 5. 관련 리포지토리

- **전체 소스 코드 및 배포 스크립트**: [https://github.com/madmaxbunny/AiSpeaker](https://github.com/madmaxbunny/AiSpeaker)
