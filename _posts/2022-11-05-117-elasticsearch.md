---
title: "Elasticsearch 실무 쿼리 DSL 및 집계(Aggregation) 아키텍처: Filter Context와 다중 필드 분석"
date: 2022-11-05 23:04:36 +0900
categories:
  - Database & Data Engineering
  - Search & Time-Series
tags:
  - elasticsearch
  - elk
  - query-dsl
  - aggregation
  - docker
  - log-analysis
description: "Elasticsearch 환경에서 대규모 게이트웨이 로그를 고속 검색·집계하기 위한 Bool Filter Context, Timezone Range 쿼리, Multi-terms Aggregation 및 성능 최적화 기법을 다룹니다."
---

> **[핵심 요약]**
> 대용량 게이트웨이 액세스 로그(`gw-http-accesslog`)와 헬스체크(`gw-heartbeat`) 데이터를 분석하기 위한 **Elasticsearch Query DSL 및 Aggregation(집계)** 실무 가이드입니다. 유사도 스코어 연산을 생략하여 비트셋 캐싱(Bitset Caching)을 극대화하는 `Bool Filter Context` 설계, `time_zone` 파라미터 적용 시 ISO-8601 `Z` 접미사 충돌 이슈, 그리고 `terms` / `multi_terms` / `avg` 집계 및 `track_total_hits` 튜닝 노하우를 정리합니다.

---

## 1. Docker 기반 단일 노드 테스트베드 구축 및 클러스터 헬스체크

로컬 또는 개발 서버에서 Elasticsearch 7.x/8.x 단일 노드를 즉시 기동하려면 `discovery.type=single-node` 환경 변수를 지정하여 부트스트랩 체크(Bootstrap Checks)를 통과시킵니다.

```bash
# 1. Elasticsearch 공식 이미지 다운로드 및 단일 노드 기동
docker pull docker.elastic.co/elasticsearch/elasticsearch:7.10.0
docker run -d --name elasticsearch \
  -p 9200:9200 -p 9300:9300 \
  -e "discovery.type=single-node" \
  -e "ES_JAVA_OPTS=-Xms1g -Xmx1g" \
  docker.elastic.co/elasticsearch/elasticsearch:7.10.0
```

### 클러스터 및 인덱스 상태 진단 (`_cat` API)

```http
# 클러스터 버전 및 루트 메타데이터 확인
GET /

# 클러스터 상태(green / yellow / red) 및 노드·샤드 수 확인
GET /_cat/health?v

# 전체 인덱스 목록, 도큐먼트 건수, 스토리지 용량 조회
GET /_cat/indices?v&s=store.size:desc
```

---

## 2. 도큐먼트 CRUD 및 `_delete_by_query` 메커니즘

Elasticsearch의 REST 엔드포인트는 `/<Index>/_doc/<Document_ID>` 규격을 따릅니다.

```http
# 1. 도큐먼트 색인 (Indexing / Upsert)
PUT /movie/_doc/1
{
  "msg": "Hello Elasticsearch!"
}

# 2. 단건 조회 및 조건 검색
GET /movie/_doc/1
GET /movie/_search?q=hello OR hi

# 3. 조건 일치 도큐먼트 일괄 삭제 (_delete_by_query)
POST /movie/_delete_by_query
{
  "query": {
    "match": {
      "msg": "hello"
    }
  }
}

# 4. 단건 도큐먼트 삭제 및 인덱스 전체 삭제
DELETE /movie/_doc/1
DELETE /movie
```

> **내부 원리 주의사항**: 루씬(Lucene) 세그먼트는 불변(Immutable) 구조이므로 `DELETE`나 `_delete_by_query`를 수행해도 디스크 공간이 즉시 회수되지 않고 `.del` 비트맵에 삭제 마킹만 기록됩니다. 실제 물리적 공간 회수는 이후 백그라운드 **Segment Merge** 시점에 이루어집니다.

---

## 3. 고성능 로그 검색을 위한 Bool Query와 Filter Context 설계

Elasticsearch에서 검색 조건은 크게 **Query Context (`must`, `should`)**와 **Filter Context (`filter`, `must_not`)**로 나뉩니다.
시계열 로그나 메트릭 데이터는 BM25 기반의 유사도 점수(`_score`) 계산이 전혀 필요 없으므로, 반드시 **`bool.filter` 내부에 조건을 배치**해야 루씬의 **Node Query Cache(Bitset Cache)**를 활용하여 검색 성능을 수 배 이상 끌어올릴 수 있습니다.

### 3.1 다중 AND 조건 + Timezone 범위 필터 + 응답 시간 평균(`avg`) 집계

```json
GET gw-http-accesslog/_search
{
  "size": 0,
  "track_total_hits": true,
  "query": {
    "bool": {
      "filter": [
        { "match": { "tags": "GRHQ" } },
        { "match": { "tags": "MO" } },
        {
          "range": {
            "@timestamp": {
              "gte": "2023-05-01T00:00:00.000",
              "lte": "2023-05-25T00:00:00.000",
              "time_zone": "Asia/Seoul"
            }
          }
        }
      ]
    }
  },
  "aggs": {
    "avg_response_time": {
      "avg": {
        "field": "time_taken"
      }
    }
  }
}
```

### 3.2 Filter Context 내부에서의 논리 OR (`bool.should`) 중첩

`filter` 배열 내부에 중첩된 `bool.should` 블록을 배치하면 스코어 연산 없이도 `(tags == "GRHQ" OR tags == "MO") AND @timestamp` 조건을 고속으로 평가할 수 있습니다.

```json
GET gw-http-accesslog/_count
{
  "query": {
    "bool": {
      "filter": [
        {
          "bool": {
            "should": [
              { "match": { "tags": "GRHQ" } },
              { "match": { "tags": "MO" } }
            ],
            "minimum_should_match": 1
          }
        },
        {
          "range": {
            "@timestamp": {
              "gte": "2023-05-24T20:00:00.000",
              "lte": "2023-05-24T20:00:00.001",
              "time_zone": "Asia/Seoul"
            }
          }
        }
      ]
    }
  }
}
```

---

## 4. Bucket Aggregation: 단일 및 다중 필드 Group By

SQL의 `GROUP BY`에 해당하는 버킷 집계는 `terms`(단일 필드)와 `multi_terms`(2개 이상 복합 필드)로 구현합니다. 집계 결과만 필요할 때는 반드시 최상단에 **`"size": 0`**을 명시하여 개별 도큐먼트(`hits.hits`) 직렬화 및 네트워크 전송 오버헤드를 제거합니다.

### 4.1 단일 필드 Group By (`terms`)

```json
GET gw-heartbeat/_search
{
  "size": 0,
  "query": {
    "bool": {
      "filter": [
        {
          "range": {
            "@timestamp": {
              "gt": "2023-01-19T00:00:00.000Z",
              "lt": "2023-01-20T00:00:00.000Z"
            }
          }
        }
      ]
    }
  },
  "aggs": {
    "domain_counts": {
      "terms": {
        "field": "url.domain",
        "size": 1000
      }
    }
  }
}
```

### 4.2 다중 필드 복합 Group By (`multi_terms`)

도메인(`url.domain`)과 모니터링 대상 IP(`monitor.ip`) 두 필드의 조합별로 건수를 집계합니다.

```json
GET gw-heartbeat/_search
{
  "size": 0,
  "query": {
    "bool": {
      "filter": [
        {
          "range": {
            "@timestamp": {
              "gt": "2023-01-19T00:00:00.000Z",
              "lt": "2023-01-20T00:00:00.000Z"
            }
          }
        }
      ]
    }
  },
  "aggs": {
    "domain_ip_group": {
      "multi_terms": {
        "terms": [
          { "field": "url.domain" },
          { "field": "monitor.ip" }
        ],
        "size": 1000
      }
    }
  }
}
```

---

## 5. 실무 운영 트러블슈팅 및 최적화 요약

1. **`track_total_hits: true` 설정**: Elasticsearch 7.0 이상부터는 검색 성능 최적화를 위해 매칭된 도큐먼트가 10,000건을 초과하면 `hits.total.value`를 `10000`(`"relation": "gte"`)까지만 계산하고 중단합니다. 정확한 전체 건수가 필요할 때는 `"track_total_hits": true`를 명시하거나 전용 엔드포인트인 `/_count` API를 호출해야 합니다.
2. **`time_zone` 옵션과 `Z` 접미사 충돌**: `range` 쿼리에서 `"time_zone": "Asia/Seoul"`을 지정할 때, 날짜 문자열 끝에 UTC를 의미하는 **`Z`(예: `2023-05-21T00:00:00.000Z`)를 함께 붙이면 `time_zone` 오프셋 변환이 무시되거나 파싱 예외가 발생**합니다. `time_zone` 파라미터를 사용할 때는 반드시 `Z`를 제거한 로컬 시각 포맷을 입력해야 합니다.
3. **불필요한 페이로드 차단**: 집계(`aggs`) 쿼리 수행 시 `"size": 0`을 누락하면 기본 10개의 원본 로그 도큐먼트가 함께 조회·전송되어 코디네이팅 노드의 부하가 증가합니다.
