package com.oraleval.hub;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableScheduling;

/**
 * Java 业务中台启动类
 *
 * IDEA 本地（无 Docker）运行：
 * Run Configuration → Active profiles = local
 */
@SpringBootApplication
@EnableScheduling
public class OralEvalHubApplication {

    public static void main(String[] args) {
        SpringApplication.run(OralEvalHubApplication.class, args);
    }
}
