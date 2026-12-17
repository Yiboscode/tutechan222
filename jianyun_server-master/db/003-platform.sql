-- Application-owned tables. Flowable manages ACT_* and FLW_* within the same isolated database.
CREATE TABLE IF NOT EXISTS ly_flow_rule (
    kind VARCHAR(20) PRIMARY KEY,
    extra_roles JSON NOT NULL,
    revision BIGINT NOT NULL,
    changed_by VARCHAR(96) NOT NULL,
    changed_at BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS ly_flow_template (
    route_key VARCHAR(96) PRIMARY KEY
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS ly_flow_binding (
    application_id VARCHAR(96) PRIMARY KEY,
    process_id VARCHAR(96) NOT NULL UNIQUE,
    rule_revision BIGINT NOT NULL,
    extra_roles JSON NOT NULL,
    updated_at BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS ly_event (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    topic VARCHAR(40) NOT NULL,
    order_id VARCHAR(96) NOT NULL,
    state VARCHAR(16) NOT NULL DEFAULT 'waiting',
    attempts INT NOT NULL DEFAULT 0,
    next_at BIGINT NOT NULL,
    created_at BIGINT NOT NULL,
    received_at BIGINT NULL,
    last_error VARCHAR(90) NULL,
    UNIQUE KEY uk_ly_event (topic,order_id),
    KEY ix_ly_poll (state,next_at,id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS ly_order_message (
    event_id BIGINT PRIMARY KEY,
    user_id VARCHAR(96) NOT NULL,
    order_id VARCHAR(96) NOT NULL,
    event_type VARCHAR(40) NOT NULL,
    message VARCHAR(160) NOT NULL,
    created_at BIGINT NOT NULL,
    KEY ix_ly_inbox(user_id,event_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS ly_catalog_epoch (
    id INT PRIMARY KEY,
    revision BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

INSERT INTO ly_catalog_epoch (id,revision) VALUES(1,1) ON DUPLICATE KEY UPDATE id=1;

CREATE TABLE IF NOT EXISTS ly_catalog_change (
    revision BIGINT PRIMARY KEY,
    entity VARCHAR(96) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;
