---
title: "AI 스피커 애드온 #2: 블루투스 스피커 환경 실시간 지연 보정 및 AI 에코 제거 (GCC-PHAT + DTLN-AEC)"
date: 2026-12-19 10:45:00 +0900
categories:
  - AI & Mobile Engineering
  - AI & Agent Systems
tags:
  - raspberry-pi
  - bluetooth
  - pipewire
  - aec
  - dtln-aec
  - onnx
  - ai-speaker
  - addon
description: "블루투스 스피커로 출력할 때 음악 소리에 묻히는 호출어 인식 문제를 XVF3800 듀얼 채널 하이브리드 전환, GCC-PHAT 실시간 지연 보정, DTLN-AEC-128 ONNX로 해결한 과정을 간결하게 정리합니다."
mermaid: true
---

> **[핵심 요약]**
> AI 스피커 출력을 유선 AUX 대신 **블루투스 스피커**로 옮기면 약 180ms의 무선 지연과 비선형 왜곡 때문에 음악 재생 중 `"헤이 버니"` 인식률이 크게 떨어집니다. 이를 해결하기 위해 **① XVF3800 듀얼 채널 하이브리드 전환(`FL` 선형 마이크 / `FR` 4-마이크 빔포밍)**, **② GCC-PHAT 실시간 블루투스 지연 자동 보정**, **③ 초경량 AI 에코 제거 모델(`DTLN-AEC-128` ONNX)**을 결합해 Pi 5 전체 CPU 약 5%만으로 음악 속 호출어 인식률을 대폭 끌어올렸습니다.
>
> - 기본 설계 문서: [Raspberry Pi 5와 Gemini Live API 기반 AI 스피커 기본 설계 및 연동 구조](/posts/208-raspberry-pi5-gemini-live-ai-speaker-architecture/)
> - 이전 애드온: [AI 스피커 애드온 #1: Spotify Soloist와 공식 Web API 음악 재생 연동](/posts/209-ai-speaker-addon-spotify-soloist-integration/)
> - 소스코드: [github.com/madmaxbunny/AiSpeaker2](https://github.com/madmaxbunny/AiSpeaker2)

---

## 1. 문제 배경: 블루투스에서는 왜 호출어가 안 들릴까? (Context & Problem)

XVF3800 마이크 어레이 안에는 훌륭한 하드웨어 에코 캔슬링(HW AEC)이 들어 있지만, 이는 **유선 AUX 단자로 소리가 나갈 때만** 재생 기준 신호를 알 수 있습니다. 출력을 블루투스 스피커로 바꾸면 다음 3가지 문제가 겹칩니다.

| 문제 원인 | 유선 AUX 연결 | 블루투스 스피커 연결 |
| :--- | :--- | :--- |
| **재생 → 마이크 지연** | 10~20ms (고정) | **~180ms (패킷 지터 + 클록 드리프트)** |
| **XVF3800 빔포밍 방향** | 음악 제거 후 사람 방향 추적 | **블루투스 스피커를 사람으로 착각해 고정 (사용자 음성 억압)** |
| **음원 왜곡 특성** | 선형 (하드웨어 AEC로 -35dB 제거) | SBC 압축 + 소형 스피커 리미터 **비선형 왜곡** (선형 AEC 한계) |

---

## 2. 해결 구조: 듀얼 채널 + 실시간 지연 보정 + AI AEC (Architecture)

핵심 아이디어는 단순합니다. **"마이크가 어차피 음악을 듣고 있으니, 내부 재생 신호와 마이크 신호의 시차를 실시간으로 계산해 맞춘 뒤 AI로 잔여 에코를 지우자"**입니다.

```mermaid
flowchart LR
    BT["블루투스 출력 모니터 (PipeWire)"] -->|"16kHz 기준 신호"| GCC["GCC-PHAT 실시간 지연 추정 (~180ms)"]
    MicL["XVF3800 FL (3,0) 선형 마이크"] -->|"음악 재생 중 IDLE"| PWAEC["PipeWire WebRTC AEC3 (1차 선형 제거)"]
    GCC -->|"샘플 단위 정렬된 기준 신호"| DTLN["DTLN-AEC-128 ONNX (2차 AI 비선형 제거)"]
    PWAEC --> DTLN
    DTLN -->|"음악 제거된 음성"| KWS["Silero VAD + SenseVoice 호출어 감지"]
    MicR["XVF3800 FR (7,3) 4-마이크 빔포밍"] -->|"평소 / Gemini 대화 중"| Live["Gemini Live API (ko-KR)"]
```

---

## 3. 대안 비교 및 실측 결과 (Design Decisions & Benchmarks)

| 단계 | 에코 제거율 (실측) | CPU 부하 (Pi 5) | 특징 |
| :--- | :--- | :--- | :--- |
| **PipeWire WebRTC AEC3 단독 (`FR` 빔포밍)** | ~10.7 dB | 매우 낮음 (~1%) | XVF3800 빔이 블루투스 스피커에 고정되어 호출어 앞 음절 유실 |
| **PipeWire WebRTC AEC3 (`FL` 선형 마이크 전환)** | ~15.4 dB (+4.7 dB) | 매우 낮음 (~1%) | 360° 수신으로 앞 음절 보존, 지연 41ms 단축 / 노래 보컬 일부 잔존 |
| **GCC-PHAT 지연 보정 + `DTLN-AEC-128` ONNX (채택)** | **추가 +27.7 dB** | **~5% (RTF 0.21)** | 블루투스 지연·드리프트 자동 보정 + 비선형 보컬 제거 + 동시 발화 보존 |

### 핵심 구현 포인트 4가지
1. **XVF3800 듀얼 채널 하이브리드 자동 전환**
   - **음악 재생 중(IDLE)**: XVF3800의 `FL` 채널을 선형 원시 증폭 마이크(`AUDIO_MGR_OP_L = (3, 0)`)로 라우팅해 3배 증폭 사용 → 블루투스 스피커 방향 쏠림을 없애고 WebRTC AEC3 효율을 높입니다.
   - **조용할 때 / 대화 중**: 호출어가 감지되어 Audio Focus로 음악이 멈추는 즉시 `FR(7, 3)` 4-마이크 ASR 빔포밍 채널로 복귀해 원거리 대화 품질을 그대로 유지합니다.
2. **GCC-PHAT 실시간 블루투스 오차(지연·드리프트) 자동 추적**
   - `pw-cat -P stream.capture.sink=true`로 현재 기본 출력 싱크를 16kHz 모노로 실시간 캡처합니다.
   - 0.5초마다 GCC-PHAT 교차상관으로 정확한 시차를 계산하고, 피크 신뢰도(`PSR >= 6.5`)가 확보될 때만 부드럽게(EMA) 갱신해 사람이 동시에 말할 때도 지연값이 흔들리지 않습니다.
3. **초경량 `DTLN-AEC-128` ONNX 실시간 스트리밍**
   - MIT 라이선스 `breizhn/DTLN-aec-128` ONNX 모델(총 7MB)을 `onnxruntime` 단일 스레드로 실행합니다.
   - **음악 재생 중 IDLE 상태에서만** 활성화되므로 평상시나 Gemini Live 대화 중에는 CPU 0%로 완전 우회됩니다.
4. **호출어 디코딩 및 한국어 대화 품질 보강**
   - SenseVoice 입력 전 안전 피크 정규화와 1.4초 테일 윈도우 추가 디코딩을 적용해 노래 가사에 묻힌 호출어를 분리합니다.
   - Gemini Live 언어 우선순위를 `1순위 한국어(ko-KR) / 2순위 영어(en-US)`로 고정하고, 미설정(예시 토큰) Philips Hue 도구는 자동 제외해 오호출을 원천 차단했습니다.

---

## 4. 설치 및 적용 방법 (Quick Setup)

```bash
# 1. DTLN-AEC-128 ONNX 포함 로컬 모델 일괄 다운로드
cd /home/khlim/AI/ai-speaker
.venv/bin/python ops/download_models.py

# 2. PipeWire WebRTC AEC3 설정 적용 (최초 1회)
mkdir -p ~/.config/pipewire/pipewire.conf.d
cp deploy/60-echo-cancel.conf ~/.config/pipewire/pipewire.conf.d/
systemctl --user restart pipewire wireplumber

# 3. 서비스 재시작 및 로그 확인
systemctl --user restart ai-speaker.service
journalctl _SYSTEMD_USER_UNIT=ai-speaker.service -n 30 --no-pager
```

### 정상 동작 확인 포인트
- 기동 로그: `XVF3800 dual-channel configured (FL=linear_mic0(3,0) [True], ...)` 및 `BluetoothNeuralAEC ready (DTLN-AEC-128 ONNX, initial_delay=180.0ms).`
- 음악 재생 시: `AudioCapture active channel switched: ch=0, gain=3.00x` → `BluetoothNeuralAEC delay locked/updated`
- 호출어 감지 직후: `AudioCapture active channel switched: ch=1, gain=1.00x` (4-마이크 빔포밍 자동 복귀)
