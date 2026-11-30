---
title: "Pure Java 기반 Model Context Protocol(MCP) 서버 아키텍처 설계와 Claude Desktop 연동"
date: 2025-10-18 11:30:00 +0900
categories:
  - AI & Mobile Engineering
  - AI & Agent Systems
tags:
  - mcp
  - model-context-protocol
  - java
  - llm
  - json-rpc
  - claude
  - architecture
description: "LLM 에이전트와 외부 도구·리소스를 연결하는 표준 프로토콜인 Model Context Protocol(MCP) 서버를 순수 Java와 JSON-RPC 2.0 over STDIO로 직접 설계·구현한 아키텍처 가이드입니다."
mermaid: true
---

> **[핵심 요약]**
> Anthropic이 제안한 오픈 표준인 **Model Context Protocol (MCP)**을 외부 무거운 프레임워크에 의존하지 않고 **Pure Java 17과 Jackson(`ObjectMapper`)**만으로 밑바닥부터 구현한 **`MyMcpServer`** 아키텍처를 분석합니다. JSON-RPC 2.0 기반의 핸드셰이크(`initialize`), 3대 핵심 프리미티브(`ToolRegistry`, `ResourceRegistry`, `PromptRegistry`)의 확장 가능한 `Capability<T>` 추상화, 그리고 **STDIO(`System.in`/`System.out`) 전송 계층에서 콘솔 로그 혼입으로 인한 JSON 파싱 장애를 차단하는 격리 설계**를 상세히 다룹니다.

---

## 1. Model Context Protocol (MCP) 아키텍처 개요

LLM(대규모 언어 모델)이 로컬 파일 시스템, 사내 데이터베이스, 외부 REST API와 안전하게 상호작용하려면 에이전트마다 파편화된 플러그인 규격 대신 표준화된 프로토콜이 필요합니다. **MCP(Model Context Protocol)**는 클라이언트 호스트(Claude Desktop, IDE 에이전트 등)와 로컬/원격 서버 간에 **JSON-RPC 2.0** 메시지를 교환하여 세 가지 핵심 역량(Capabilities)을 노출합니다.

1. **Tools (`tools/list`, `tools/call`)**: LLM이 능동적으로 호출하여 연산이나 외부 시스템 액션을 수행하는 실행 가능한 함수.
2. **Resources (`resources/list`, `resources/read`)**: `system://info`, `config://settings`와 같이 커스텀 URI 스킴으로 식별되는 읽기 전용 컨텍스트 데이터.
3. **Prompts (`prompts/list`, `prompts/get`)**: 코드 리뷰, 아키텍처 요약 등 정형화된 워크플로우를 재사용하기 위한 파라미터화된 프롬프트 템플릿.

### 전송 계층 및 구현 아키텍처 대안 비교 (Trade-offs)

| 비교 항목 | 대안 A: Spring Boot WebFlux (HTTP/SSE MCP) | 대안 B: Pure Java 17 + Jackson (`STDIO` MCP - 채택) |
| :--- | :--- | :--- |
| **전송 프로토콜** | HTTP POST + Server-Sent Events (SSE) | 프로세스 표준 입출력 파이프 (`System.in` / `System.out` NDJSON) |
| **기동 속도 및 메모리** | JVM + Netty/Tomcat 부트스트랩 (수 초, 150MB+ RAM) | 경량 단일 프로세스 즉시 기동 (< 0.3초, ~35MB RAM) |
| **클라이언트 연동성** | 원격 서버 배포에 유리하나 로컬 데스크톱 호스트 설정이 복잡함 | Claude Desktop 및 로컬 IDE 에이전트가 자식 프로세스로 즉시 스폰 가능 |
| **트레이드오프 및 채택 사유** | 다중 테넌트 원격 게이트웨이에는 적합하나 로컬 에이전트 도구로는 과도함 | 외부 프레임워크 의존성을 제거하고 `stdout` 스트림을 정밀 통제하기 위해 채택 |

```mermaid
sequenceDiagram
    participant Host as MCP Host (Claude Desktop)
    participant Server as MyMcpServer (Java STDIO Process)
    participant Reg as Tool / Resource / Prompt Registry

    Host->>Server: {"jsonrpc":"2.0", "id":1, "method":"initialize", "params":{...}}
    Server-->>Host: {"jsonrpc":"2.0", "id":1, "result":{"protocolVersion":"2024-11-05", "capabilities":{...}}}
    Host->>Server: {"jsonrpc":"2.0", "method":"notifications/initialized"}
    Host->>Server: {"jsonrpc":"2.0", "id":2, "method":"tools/list"}
    Server->>Reg: getToolList()
    Reg-->>Server: List<Tool> (InputSchema JSON)
    Server-->>Host: {"jsonrpc":"2.0", "id":2, "result":{"tools":[...]}}
    Host->>Server: {"jsonrpc":"2.0", "id":3, "method":"tools/call", "params":{"name":"calculator", "arguments":{...}}}
    Server->>Reg: handleToolCall(id, params)
    Reg-->>Server: Execution Result Content
    Server-->>Host: {"jsonrpc":"2.0", "id":3, "result":{"content":[{"type":"text", "text":"..."}], "isError":false}}
```

---

## 2. STDIO 전송 계층 설계와 JSON-RPC 2.0 메시지 루프

로컬 MCP 서버는 호스트 애플리케이션(Claude Desktop)이 자식 프로세스(`java -jar mcp-server.jar`)로 스폰(Spawn)하며, 네트워크 소켓 대신 **표준 입력(`System.in`)과 표준 출력(`System.out`)을 통해 줄바꿈(`\n`)으로 구분된 JSON-RPC 2.0 메시지(NDJSON)**를 주고받습니다.

### 2.1 핵심 트러블슈팅: `System.out` 오염 차단과 UTF-8 비이스케이프 직렬화

STDIO 기반 MCP 서버를 Java로 구현할 때 가장 먼저 겪는 치명적인 장애는 **`System.out.println()`이나 SLF4J ConsoleAppender가 출력한 일반 로그 한 줄이 `stdout` 파이프에 섞여 들어가는 순간, 호스트 클라이언트의 JSON-RPC 파서가 즉시 연결을 끊어버리는 현상**입니다.

이를 방지하기 위해 다음과 같은 3원칙을 적용했습니다.
1. **`stdout`은 오직 JSON-RPC 응답 전용**: 모든 애플리케이션 진단 로그는 `logback.xml`을 통해 `logs/mcp-server.log` 파일 또는 `stderr`(`System.err`)로만 출력되도록 완전 격리합니다.
2. **한글 유니코드 비이스케이프(`ESCAPE_NON_ASCII = false`)**: Jackson `ObjectMapper`의 기본 설정이나 Windows JVM의 기본 캐릭터셋(`MS949`) 문제로 한글이 깨지는 것을 막기 위해 `InputStreamReader(System.in, "UTF-8")`을 명시하고 `JsonGenerator.Feature.ESCAPE_NON_ASCII`를 비활성화합니다.
3. **`notifications/initialized` 단방향 알림 처리**: JSON-RPC 명세상 `id`가 없는 Notification 메시지에 대해 서버가 응답을 반환하면 프로토콜 위반 에러가 발생하므로 `return`으로 무시해야 합니다.

```java
package org.devlion.mcp.server;

import com.fasterxml.jackson.core.JsonGenerator;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.devlion.mcp.server.prompt.PromptRegistry;
import org.devlion.mcp.server.resource.ResourceRegistry;
import org.devlion.mcp.server.schema.McpError;
import org.devlion.mcp.server.schema.McpMessage;
import org.devlion.mcp.server.tool.ToolRegistry;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.*;
import java.nio.charset.StandardCharsets;

public class McpServerMain {
    private static final Logger logger = LoggerFactory.getLogger(McpServerMain.class);
    private static final ObjectMapper objectMapper = new ObjectMapper();

    static {
        objectMapper.configure(JsonGenerator.Feature.ESCAPE_NON_ASCII, false);
    }

    private final ToolRegistry toolRegistry = new ToolRegistry();
    private final ResourceRegistry resourceRegistry = new ResourceRegistry();
    private final PromptRegistry promptRegistry = new PromptRegistry();

    public void start() throws IOException {
        logger.info("MCP Server started. Waiting for JSON-RPC messages over STDIO...");

        BufferedReader reader = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        PrintWriter writer = new PrintWriter(new OutputStreamWriter(System.out, StandardCharsets.UTF_8), true);

        String line;
        while ((line = reader.readLine()) != null) {
            line = line.trim();
            if (line.isEmpty()) continue;

            try {
                McpMessage request = objectMapper.readValue(line, McpMessage.class);
                handleRequest(request, writer);
            } catch (Exception e) {
                logger.error("JSON-RPC Parse Error on input: {}", line, e);
                sendResponse(McpMessage.error(null, McpError.parseError()), writer);
            }
        }
    }

    private void handleRequest(McpMessage request, PrintWriter writer) {
        String method = request.getMethod();
        Object id = request.getId();

        McpMessage response;
        switch (method) {
            case "initialize":
                response = handleInitialize(id, request.getParams());
                break;
            case "notifications/initialized":
                // Notification에는 응답을 보내지 않음
                return;
            case "tools/list":
                response = handleListTools(id);
                break;
            case "tools/call":
                response = toolRegistry.handleToolCall(id, request.getParams());
                break;
            case "resources/list":
                response = handleListResources(id);
                break;
            case "resources/read":
                response = resourceRegistry.handleResourceRead(id, request.getParams());
                break;
            case "prompts/list":
                response = handleListPrompts(id);
                break;
            case "prompts/get":
                response = promptRegistry.handleGetPrompt(id, request.getParams());
                break;
            default:
                response = McpMessage.error(id, McpError.methodNotFound(method));
        }
        sendResponse(response, writer);
    }

    private void sendResponse(McpMessage response, PrintWriter writer) {
        try {
            String json = objectMapper.writeValueAsString(response);
            writer.println(json); // 단일 라인 JSON 출력 및 자동 flush
        } catch (Exception e) {
            logger.error("Failed to serialize JSON-RPC response", e);
        }
    }
}
```

---

## 3. `Capability<T>` 인터페이스와 `ToolRegistry` 확장 설계

새로운 도구가 추가될 때마다 `switch` 분기를 늘리지 않기 위해 모든 도구가 자신의 **JSON Schema 정의(`definition()`)**와 **실행 로직(`execute()`)**을 스스로 캡슐화하는 `Capability<Tool>` 제네릭 인터페이스를 설계했습니다.

```java
package org.devlion.mcp.server.common.processor;

import org.devlion.mcp.server.schema.McpMessage;
import java.util.Map;

public interface Capability<T> {
    String getName();
    T definition();
    McpMessage execute(Object id, Map<String, Object> arguments);
}
```

`ToolRegistry`는 등록된 `Capability<Tool>` 구현체들의 스트림을 순회하며 `tools/list` 요청 시에는 JSON Schema 메타데이터 목록을 추출해 반환하고, `tools/call` 요청 시에는 `toolName`이 일치하는 구현체의 `execute(id, arguments)`로 디스패치합니다.

---

## 4. Claude Desktop 클라이언트 통합 구성 (`claude_desktop_config.json`)

빌드된 Fat JAR(`mvn clean package`)를 Claude Desktop과 연동하려면 OS별 설정 파일(`claude_desktop_config.json`)의 `mcpServers` 블록에 Java 실행 명령과 UTF-8 인코딩 옵션을 등록합니다.

```json
{
  "mcpServers": {
    "devlion-java-mcp": {
      "command": "java",
      "args": [
        "-Dfile.encoding=UTF-8",
        "-Dstdout.encoding=UTF-8",
        "-Dstderr.encoding=UTF-8",
        "-jar",
        "/Users/yorsild/AI/Orca/migGithub/MyMcpServer/target/mcp-server-example-1.0.0.jar"
      ]
    }
  }
}
```

---

## 5. 관련 리포지토리

- **MyMcpServer (Pure Java MCP Server)**: [https://github.com/madmaxbunny/MyMcpServer](https://github.com/madmaxbunny/MyMcpServer)
- **McpBase (Spring Boot MCP Base)**: [https://github.com/madmaxbunny/McpBase](https://github.com/madmaxbunny/McpBase)
