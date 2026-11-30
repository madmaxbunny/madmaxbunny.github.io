---
title: "온프레미스 환경의 GitLab CE Docker 컨테이너 구축 및 외부 Nginx·SMTP·SSL 트러블슈팅"
date: 2023-10-20 01:01:53 +0900
categories:
  - Infrastructure & DevOps
  - Containers & CI/CD
tags:
  - gitlab
  - docker
  - nginx
  - smtp
  - ssl
  - devops
description: "사내 프라이빗 레지스트리(Nexus) 기반 GitLab CE Omnibus 컨테이너 구축 절차와 외부 Nginx 리버스 프록시 연동, 사내 SMTP 메일 릴레이, 자체 서명 SSL 인증서 트러블슈팅을 다룹니다."
mermaid: true
---

> **[핵심 요약]**
> 엔터프라이즈 온프레미스 환경에서 Docker를 이용해 GitLab CE(Community Edition)를 구축하고 영속 볼륨(`config`, `logs`, `data`)을 분리하는 표준 아키텍처를 설명합니다. 특히 Omnibus 내장 Nginx와 외부 프록시 연동(`trusted_proxies`), 사내 SMTP 릴레이 검증(`gitlab-rails console`), 사설 인증서 체인 오류 해결 및 무중단 버전 업그레이드 전략을 정리합니다.

---

## 1. 아키텍처 및 사전 인프라 점검

GitLab Omnibus Docker 이미지는 단일 컨테이너 내부에 GitLab Rails(Puma), Sidekiq, PostgreSQL, Redis, Gitaly, 내장 Nginx가 통합되어 있습니다. 따라서 호스트의 공유 메모리(`--shm-size`) 확보와 호스트 볼륨 마운트 설계가 필수적입니다.

```mermaid
graph LR
    Dev["Developer / Jenkins"] -->|"HTTPS 443 / SSH 8022"| ExtNginx["External Nginx Proxy"]
    ExtNginx -->|"HTTP 80 (Trusted Proxy)"| GitLabNginx["GitLab Bundled Nginx"]
    subgraph GitLabContainer["GitLab CE Omnibus Container"]
        GitLabNginx --> Puma["GitLab Rails (Puma)"]
        Puma --> PG["PostgreSQL / Redis / Gitaly"]
    end
    Puma -->|"SMTP 25"| CorpSMTP["Corporate SMTP Relay"]
```

### 1.1 호스트 포트 충돌 확인 및 볼륨 디렉터리 준비

```bash
# 1. 호스트 80, 443 포트 점유 프로세스 확인
sudo netstat -ntlp | grep -E ':80|:443'

# 2. 영속 데이터 저장을 위한 GITLAB_HOME 환경변수 등록 (/etc/profile)
export GITLAB_HOME=/srv/gitlab
sudo mkdir -p $GITLAB_HOME/{config,logs,data,ssl}
sudo chmod -R 755 $GITLAB_HOME
```

---

## 2. GitLab CE 컨테이너 배포

사내 폐쇄망 Nexus Docker Registry 또는 Docker Hub로부터 이미지를 받아 컨테이너를 기동합니다. 호스트의 기본 SSH 포트(`22`)와 충돌하지 않도록 Git SSH 포트는 `8022:22`로 매핑하고, Prometheus 메트릭 및 Puma 워커 처리를 위해 `--shm-size`를 최소 `1024m` 이상 할당합니다.

```bash
docker run --detach \
  --hostname gitlab.devlion.org \
  --publish 443:443 \
  --publish 80:80 \
  --publish 8022:22 \
  --name gitlab \
  --restart always \
  --volume $GITLAB_HOME/config:/etc/gitlab \
  --volume $GITLAB_HOME/logs:/var/log/gitlab \
  --volume $GITLAB_HOME/data:/var/opt/gitlab \
  --volume $GITLAB_HOME/ssl:/etc/gitlab/ssl \
  --shm-size 1024m \
  gitlab/gitlab-ce:latest
```

### 초기 Root 관리자 패스워드 확인

컨테이너 최초 기동 후 자동 생성된 `root` 계정의 임시 패스워드는 24시간 동안만 유지됩니다.

```bash
docker exec -it gitlab grep 'Password:' /etc/gitlab/initial_root_password
```

---

## 3. `gitlab.rb` 핵심 구성: 외부 프록시 및 사내 SMTP 연동

`$GITLAB_HOME/config/gitlab.rb` 파일을 수정하여 도메인, 외부 Nginx 프록시 연동, 사내 SMTP 서버를 구성합니다.

### 3.1 외부 Nginx Reverse Proxy 연동 설정

앞단에 별도의 L7 로드밸런서나 외부 Nginx가 SSL Termination을 수행하고 GitLab 컨테이너의 80 포트로 트래픽을 포워딩하는 경우, 내장 Nginx의 HTTPS 리스너를 끄고 프록시 서버 IP를 `trusted_proxies`에 등록해야 실제 클라이언트 IP가 감사 로그에 정확히 기록됩니다.

```ruby
# /srv/gitlab/config/gitlab.rb
external_url 'https://gitlab.devlion.org'

# 앞단 리버스 프록시 IP 신뢰 설정 (X-Forwarded-For 헤더 보존)
gitlab_rails['trusted_proxies'] = ['10.1.2.3']

# 외부 프록시가 SSL을 종료하고 80 포트로 전달하므로 내장 Nginx는 HTTP 80만 리스닝
web_server['external_users'] = ['www-data']
nginx['enable'] = true
nginx['listen_port'] = 80
nginx['listen_https'] = false
```

### 3.2 사내 SMTP 릴레이 서버 구성 및 콘솔 검증

폐쇄망 환경에서 내부 SMTP 릴레이 서버(포트 25, 비인증 또는 사설 인증서)를 통해 알림 메일을 발송하도록 설정합니다.

```ruby
# /srv/gitlab/config/gitlab.rb
gitlab_rails['smtp_enable'] = true
gitlab_rails['smtp_address'] = "10.1.2.3"
gitlab_rails['smtp_port'] = 25
gitlab_rails['smtp_domain'] = "devlion.org"
gitlab_rails['smtp_enable_starttls_auto'] = true
gitlab_rails['smtp_tls'] = false
gitlab_rails['smtp_openssl_verify_mode'] = 'none' # 사설 인증서 검증 오류 방지

gitlab_rails['gitlab_email_from'] = 'admin@devlion.org'
gitlab_rails['gitlab_email_display_name'] = 'GitLab System Manager'
gitlab_rails['gitlab_email_reply_to'] = 'noreply@devlion.org'
```

설정 변경 후에는 반드시 `gitlab-ctl reconfigure`를 실행하고, `gitlab-rails console`을 통해 SMTP 연결과 발송 여부를 즉시 검증합니다.

```bash
# 1. SMTP 포트 방화벽 오픈 여부 사전 테스트
nc -vz 10.1.2.3 25

# 2. GitLab 설정 재적용
docker exec -it gitlab gitlab-ctl reconfigure

# 3. Rails 콘솔에서 테스트 메일 즉시 발송 검증
docker exec -it gitlab gitlab-rails console
> Notify.test_email('engineer@devlion.org', 'GitLab SMTP 연동 테스트', 'SMTP 릴레이 설정 검증 메일입니다.').deliver_now
```

---

## 4. 트러블슈팅 및 보안 패치 업그레이드 전략

### 4.1 사내 사설 SSL 인증서 체인 오류 대응

사내 CA 인증서를 사용하는 GitLab 서버에 Jenkins나 개발자 PC에서 `git clone` 수행 시 `SSL certificate problem: unable to get local issuer certificate` 오류가 발생할 수 있습니다.

- **권장 해결책 (CA 인증서 등록)**: 사내 루트 CA 인증서(`corp-root-ca.crt`)를 Git의 신뢰 저장소에 등록합니다.
  ```bash
  git config --global http.sslCAInfo /etc/ssl/certs/corp-root-ca.crt
  ```
- **Jenkins 에이전트 임시 우회**: 내부 격리망에서 CA 번들 배포 전 긴급 조치가 필요한 경우 시스템 전역 설정을 조정합니다.
  ```bash
  git config --system http.sslVerify false
  ```

### 4.2 GitLab 버전 업그레이드 시 주의사항 (Upgrade Path)

보안 취약점 패치를 위해 GitLab 컨테이너 버전을 올릴 때는 **메이저/마이너 버전을 한 번에 건너뛰면 데이터베이스 마이그레이션이 실패**합니다. 반드시 공식 **GitLab Upgrade Path** 도구가 제시하는 중간 필수 경유 버전(Stopover versions)을 순서대로 거쳐 업그레이드해야 하며, 작업 전 `gitlab-backup create`로 전체 백업을 확보해야 합니다.

```bash
# 업그레이드 전 전체 데이터 및 설정 백업
docker exec -t gitlab gitlab-backup create
docker exec -t gitlab gitlab-ctl backup-etc
```
