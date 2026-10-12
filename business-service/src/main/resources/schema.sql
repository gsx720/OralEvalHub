CREATE TABLE IF NOT EXISTS t_user (
    id            BIGINT PRIMARY KEY AUTO_INCREMENT,
    username      VARCHAR(64)  NOT NULL UNIQUE,
    password_hash VARCHAR(128) NOT NULL,
    display_name  VARCHAR(64)  NOT NULL,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS t_package (
    id            BIGINT PRIMARY KEY AUTO_INCREMENT,
    code          VARCHAR(32)  NOT NULL UNIQUE,
    name          VARCHAR(64)  NOT NULL,
    quota_amount  INT          NOT NULL,
    price_cent    INT          NOT NULL,
    enabled       TINYINT      NOT NULL DEFAULT 1
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS t_quota_account (
    id            BIGINT PRIMARY KEY AUTO_INCREMENT,
    user_id       BIGINT       NOT NULL UNIQUE,
    balance       INT          NOT NULL DEFAULT 0,
    version       INT          NOT NULL DEFAULT 0,
    updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS t_order (
    id              BIGINT PRIMARY KEY AUTO_INCREMENT,
    order_no        VARCHAR(64)  NOT NULL UNIQUE,
    user_id         BIGINT       NOT NULL,
    package_id      BIGINT       NOT NULL,
    quota_amount    INT          NOT NULL,
    amount_cent     INT          NOT NULL,
    status          VARCHAR(32)  NOT NULL,
    idempotent_key  VARCHAR(64)  NOT NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    paid_at         DATETIME     NULL,
    UNIQUE KEY uk_user_idempotent (user_id, idempotent_key),
    KEY idx_order_user_created (user_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 评分会话按 user_id 分表（应用层路由）：t_eval_session_{user_id % 2}
CREATE TABLE IF NOT EXISTS t_eval_session_0 (
    id              BIGINT PRIMARY KEY AUTO_INCREMENT,
    session_no      VARCHAR(64)  NOT NULL UNIQUE,
    user_id         BIGINT       NOT NULL,
    topic_title     VARCHAR(128) NOT NULL,
    status          VARCHAR(32)  NOT NULL,
    part1_text      MEDIUMTEXT   NULL,
    part2_text      MEDIUMTEXT   NULL,
    part3_text      MEDIUMTEXT   NULL,
    overall_score   INT          NULL,
    report_json     MEDIUMTEXT   NULL,
    retry_count     INT          NOT NULL DEFAULT 0,
    last_error      VARCHAR(512) NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    finished_at     DATETIME     NULL,
    KEY idx_user_created (user_id, created_at),
    KEY idx_user_status (user_id, status),
    KEY idx_status_updated (status, updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS t_eval_session_1 (
    id              BIGINT PRIMARY KEY AUTO_INCREMENT,
    session_no      VARCHAR(64)  NOT NULL UNIQUE,
    user_id         BIGINT       NOT NULL,
    topic_title     VARCHAR(128) NOT NULL,
    status          VARCHAR(32)  NOT NULL,
    part1_text      MEDIUMTEXT   NULL,
    part2_text      MEDIUMTEXT   NULL,
    part3_text      MEDIUMTEXT   NULL,
    overall_score   INT          NULL,
    report_json     MEDIUMTEXT   NULL,
    retry_count     INT          NOT NULL DEFAULT 0,
    last_error      VARCHAR(512) NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    finished_at     DATETIME     NULL,
    KEY idx_user_created (user_id, created_at),
    KEY idx_user_status (user_id, status),
    KEY idx_status_updated (status, updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 事务发件箱：与提交同事务写入，保证最终发出评分任务
CREATE TABLE IF NOT EXISTS t_eval_outbox (
    id              BIGINT PRIMARY KEY AUTO_INCREMENT,
    session_id      BIGINT       NOT NULL,
    user_id         BIGINT       NOT NULL,
    payload_json    MEDIUMTEXT   NOT NULL,
    status          VARCHAR(32)  NOT NULL,
    retry_count     INT          NOT NULL DEFAULT 0,
    next_retry_at   DATETIME     NOT NULL,
    last_error      VARCHAR(512) NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    KEY idx_outbox_pending (status, next_retry_at),
    KEY idx_outbox_session (session_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
