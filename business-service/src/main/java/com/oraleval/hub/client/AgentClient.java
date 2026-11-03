package com.oraleval.hub.client;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.oraleval.hub.common.AgentInvokeException;
import com.oraleval.hub.config.AppProperties;
import com.oraleval.hub.support.AgentCircuitBreaker;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientResponseException;

import java.net.http.HttpTimeoutException;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.TimeoutException;

@Slf4j
@Component
@RequiredArgsConstructor
public class AgentClient {

    private final RestClient agentRestClient;
    private final AppProperties appProperties;
    private final AgentCircuitBreaker agentCircuitBreaker;
    private final ObjectMapper objectMapper;

    public JsonNode evaluate(String part1, String part2, String part3, String topicTitle) {
        return evaluate(part1, part2, part3, topicTitle, null);
    }

    public JsonNode evaluate(String part1, String part2, String part3, String topicTitle, String requestId) {
        if (agentCircuitBreaker.isOpen()) {
            throw new AgentInvokeException("评分引擎熔断中，稍后再试", true);
        }
        String rid = (requestId == null || requestId.isBlank()) ? UUID.randomUUID().toString().substring(0, 12) : requestId;
        int maxAttempts = Math.max(1, appProperties.getAgentHttpMaxAttempts());
        AgentInvokeException last = null;
        Map<String, Object> body = new HashMap<>();
        body.put("topic_title", topicTitle == null ? "" : topicTitle);
        body.put("part1", part1 == null ? "" : part1);
        body.put("part2", part2 == null ? "" : part2);
        body.put("part3", part3 == null ? "" : part3);
        body.put("level", "bsl");
        body.put("lang", "zh");

        for (int attempt = 1; attempt <= maxAttempts; attempt++) {
            try {
                JsonNode resp = agentRestClient.post()
                        .uri("/api/v1/evaluate")
                        .contentType(MediaType.APPLICATION_JSON)
                        .header("X-Request-Id", rid)
                        .body(body)
                        .retrieve()
                        .body(JsonNode.class);
                if (resp == null || (!resp.has("overall_score") && !resp.has("A"))) {
                    throw new AgentInvokeException("评分结果结构不完整", true);
                }
                agentCircuitBreaker.recordSuccess();
                return resp;
            } catch (RestClientResponseException e) {
                boolean retriable = resolveRetriable(e);
                last = new AgentInvokeException(
                        "Agent HTTP " + e.getStatusCode().value() + ": " + truncate(e.getResponseBodyAsString()),
                        retriable, e);
                log.warn("agent invoke rid={} attempt {}/{} retriable={} msg={}",
                        rid, attempt, maxAttempts, retriable, last.getMessage());
                if (!retriable) {
                    agentCircuitBreaker.recordFailure();
                    throw last;
                }
            } catch (AgentInvokeException e) {
                last = e;
                log.warn("agent invoke rid={} attempt {}/{} retriable={} msg={}",
                        rid, attempt, maxAttempts, e.isRetriable(), e.getMessage());
                if (!e.isRetriable()) {
                    agentCircuitBreaker.recordFailure();
                    throw e;
                }
            } catch (Exception e) {
                boolean retriable = isRetriable(e);
                last = new AgentInvokeException("调用评分引擎失败: " + e.getMessage(), retriable, e);
                log.warn("agent invoke rid={} attempt {}/{} retriable={} msg={}",
                        rid, attempt, maxAttempts, retriable, last.getMessage());
                if (!retriable) {
                    agentCircuitBreaker.recordFailure();
                    throw last;
                }
            }
            sleepBackoff(attempt);
        }
        agentCircuitBreaker.recordFailure();
        throw last != null ? last : new AgentInvokeException("调用评分引擎失败", true);
    }

    private boolean resolveRetriable(RestClientResponseException e) {
        String raw = e.getResponseBodyAsString();
        if (raw != null && !raw.isBlank()) {
            try {
                JsonNode node = objectMapper.readTree(raw);
                if (node.has("retriable") && node.get("retriable").isBoolean()) {
                    return node.get("retriable").asBoolean();
                }
            } catch (Exception ignored) {
                // fall through
            }
        }
        return e.getStatusCode().is5xxServerError();
    }

    private static boolean isRetriable(Throwable e) {
        Throwable cur = e;
        while (cur != null) {
            if (cur instanceof TimeoutException
                    || cur instanceof HttpTimeoutException
                    || cur instanceof java.io.IOException) {
                return true;
            }
            String name = cur.getClass().getName();
            if (name.contains("Timeout") || name.contains("Connect")) {
                return true;
            }
            cur = cur.getCause();
        }
        return false;
    }

    private static void sleepBackoff(int attempt) {
        try {
            Thread.sleep(200L * attempt);
        } catch (InterruptedException ie) {
            Thread.currentThread().interrupt();
        }
    }

    private static String truncate(String s) {
        if (s == null) {
            return "";
        }
        return s.length() > 300 ? s.substring(0, 300) : s;
    }
}
