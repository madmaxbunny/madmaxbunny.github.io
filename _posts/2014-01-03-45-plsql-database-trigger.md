---
title: "Oracle PL/SQL 데이터베이스 트리거(Trigger) 아키텍처: 문장·행 수준 실행 순서와 트랜잭션 주의사항"
date: 2014-01-03 09:34:32 +0900
categories:
  - Database & Data Engineering
  - RDBMS & Performance
tags:
  - oracle
  - plsql
  - trigger
  - database
  - transaction
description: "Oracle Database에서 DML 이벤트 시 자동 실행되는 문장 수준(Statement-Level) 및 행 수준(Row-Level) BEFORE/AFTER 트리거의 정확한 파이어링 순서와 실무 성능·트랜잭션 주의사항을 분석합니다."
mermaid: true
---

> **[핵심 요약]**
> Oracle Database에서 테이블의 데이터 변경(`INSERT`, `UPDATE`, `DELETE`) 이벤트에 반응하여 자동으로 실행되는 **PL/SQL Trigger(트리거)**의 내부 실행 파이프라인을 분석합니다. **문장 수준(Statement-Level) 트리거**와 **행 수준(`FOR EACH ROW`, Row-Level) 트리거**가 다건 DML에서 어떤 순서로 교차 실행되는지 실험 코드로 검증하고, 실무에서 트리거 사용 시 반드시 고려해야 할 **동일 트랜잭션 원자성, `ORA-04091` Mutating Table 오류, 대량 배치 성능 저하** 문제를 정리합니다.

---

## 1. Oracle DML 트리거의 분류와 실행 시점 (Firing Order)

Oracle PL/SQL 트리거는 실행 시점에 따라 **`BEFORE`**와 **`AFTER`**로 나뉘며, 실행 단위에 따라 **문장 트리거(Statement Trigger)**와 **행 트리거(Row Trigger, `FOR EACH ROW`)**로 구분됩니다.

하나의 테이블에 4가지 유형의 트리거가 모두 정의되어 있을 때, **2건의 로우(`ROWNUM <= 2`)를 `INSERT`하는 단일 DML 문장**이 실행되면 Oracle 엔진은 다음과 같은 엄격한 계층 순서로 트리거를 실행합니다.

```mermaid
sequenceDiagram
    participant Client as SQL Client (INSERT 2 Rows)
    participant Engine as Oracle SQL / PL/SQL Engine
    participant Table as Target Table (DEPT)

    Client->>Engine: INSERT INTO dept SELECT ... (2 Rows)
    Engine->>Engine: 1. [BEFORE STATEMENT] 문장 before trigger (최초 1회)
    loop For Each Row (Row 1, Row 2)
        Engine->>Engine: 2. [BEFORE EACH ROW] 행 before trigger (:NEW 값 검증/조작 가능)
        Engine->>Table: Apply Row Change to Data Block
        Engine->>Engine: 3. [AFTER EACH ROW] 행 after trigger (감사 로그 기록 등)
    end
    Engine->>Engine: 4. [AFTER STATEMENT] 문장 after trigger (최종 1회)
    Engine-->>Client: 2 rows created.
```

---

## 2. 4종 트리거 동작 검증 실험 코드

### 2.1 테스트 테이블 및 4가지 시점의 트리거 생성

`departments` 테이블 구조를 기반으로 테스트용 `dept` 테이블을 생성하고, 문장/행 $\times$ BEFORE/AFTER 4종 트리거를 각각 등록합니다.

```sql
-- 1. 테스트 대상 테이블 생성
CREATE TABLE dept AS
SELECT department_id, department_name, 0 AS tot_dept_sal
FROM departments
WHERE 1 = 0;

-- 2. [1순위] 문장 수준 BEFORE 트리거 (DML 시작 전 단 1회 실행)
CREATE OR REPLACE TRIGGER dept_before
BEFORE INSERT ON dept
BEGIN
    DBMS_OUTPUT.PUT_LINE('[1. BEFORE STATEMENT] 문장 before trigger가 발생했습니다.');
END;
/

-- 3. [2순위] 행 수준 BEFORE 트리거 (영향받는 각 Row가 테이블에 기록되기 직전마다 실행)
CREATE OR REPLACE TRIGGER dept_row_before
BEFORE INSERT ON dept
FOR EACH ROW
BEGIN
    DBMS_OUTPUT.PUT_LINE('  -> [2. BEFORE ROW] 행 before trigger 발생 (Dept ID: ' || :NEW.department_id || ')');
END;
/

-- 4. [3순위] 행 수준 AFTER 트리거 (영향받는 각 Row가 기록된 직후마다 실행)
CREATE OR REPLACE TRIGGER dept_row_after
AFTER INSERT ON dept
FOR EACH ROW
BEGIN
    DBMS_OUTPUT.PUT_LINE('  -> [3. AFTER ROW] 행 after trigger 발생 (Dept ID: ' || :NEW.department_id || ')');
END;
/

-- 5. [4순위] 문장 수준 AFTER 트리거 (전체 Row 처리가 끝난 후 마지막에 단 1회 실행)
CREATE OR REPLACE TRIGGER dept_after
AFTER INSERT ON dept
BEGIN
    DBMS_OUTPUT.PUT_LINE('[4. AFTER STATEMENT] 문장 After trigger가 발생했습니다.');
END;
/
```

### 2.2 다건(`INSERT ... SELECT`) 실행 및 출력 결과 분석

```sql
SET SERVEROUTPUT ON;

INSERT INTO dept
SELECT department_id, department_name, 0
FROM departments
WHERE ROWNUM <= 2;
```

**실행 출력 로그**:
```text
[1. BEFORE STATEMENT] 문장 before trigger가 발생했습니다.
  -> [2. BEFORE ROW] 행 before trigger 발생 (Dept ID: 10)
  -> [3. AFTER ROW] 행 after trigger 발생 (Dept ID: 10)
  -> [2. BEFORE ROW] 행 before trigger 발생 (Dept ID: 20)
  -> [3. AFTER ROW] 행 after trigger 발생 (Dept ID: 20)
[4. AFTER STATEMENT] 문장 After trigger가 발생했습니다.

2개 행이 이(가) 삽입되었습니다.
```

---

## 3. 시니어 DBA / 백엔드 엔지니어 관점의 트리거 설계 원칙

트리거는 애플리케이션 코드를 수정하지 않고도 DB 수준에서 데이터 무결성이나 변경 이력(Audit Log)을 강제할 수 있다는 장점이 있지만, 무분별하게 사용할 경우 **숨겨진 사이드 이펙트(Hidden Side-effect)**와 심각한 성능 장애를 유발합니다.

| 핵심 항목 | 기술적 원리 및 실무 설계 가이드 |
| :--- | :--- |
| **1. `:OLD`와 `:NEW` 의사 레코드 제어** | `FOR EACH ROW` 행 트리거에서만 `:OLD`(변경 전 값)와 `:NEW`(변경 후 값)에 접근할 수 있습니다. 특히 **`BEFORE EACH ROW` 트리거에서는 `:NEW.column := 값` 형태로 삽입·수정될 컬럼 값을 직접 변조(기본값 보정 등)**할 수 있으나, `AFTER EACH ROW`에서는 이미 행이 블록에 기록된 이후이므로 `:NEW` 값을 수정할 수 없습니다(`ORA-04084`). |
| **2. 트랜잭션 원자성과 `COMMIT` 금지** | 트리거는 이를 유발한 원본 DML 문장과 **동일한 단일 트랜잭션 컨텍스트** 안에서 실행됩니다. 따라서 트리거 내부에서 예외가 발생하면 원본 `INSERT`/`UPDATE`도 함께 롤백되며, 트리거 본문 내부에는 `COMMIT`이나 `ROLLBACK`을 직접 기술할 수 없습니다(원본 트랜잭션과 무관하게 무조건 에러 로그를 남겨야 할 때만 `PRAGMA AUTONOMOUS_TRANSACTION`을 제한적으로 사용합니다). |
| **3. 대량 배치(Bulk DML) 성능 저하** | `FOR EACH ROW` 트리거가 걸린 테이블에 100만 건의 배치 `UPDATE`를 수행하면 SQL 엔진과 PL/SQL 엔진 사이의 컨텍스트 스위칭이 100만 번 발생하여 처리 시간이 수십 배 급증합니다. 대량 데이터 정합성 집계는 트리거 대신 애플리케이션 계층이나 배치 프로시저로 분리해야 합니다. |
| **4. `ORA-04091` Mutating Table 오류** | `FOR EACH ROW` 행 트리거 내부에서 **현재 변경 중인 자기 자신 테이블(`dept`)을 다시 `SELECT`하거나 변경**하려 하면 읽기 일관성을 보장할 수 없어 `ORA-04091: table is mutating, trigger/function may not see it` 예외가 발생합니다. 이 경우 `COMPOUND TRIGGER`(Oracle 11g+)를 사용하여 행 단계에서는 배열에 키만 수집하고 `AFTER STATEMENT` 블록에서 일괄 조회·처리하도록 설계해야 합니다. |
