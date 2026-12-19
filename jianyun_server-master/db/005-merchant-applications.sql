-- Merchant registration and its append-only review history. Attachments stay in private media.
CREATE TABLE IF NOT EXISTS merchant_applications (
    id VARCHAR(96) PRIMARY KEY,
    applicant_id VARCHAR(96) NOT NULL,
    name VARCHAR(200) NOT NULL,
    registration_no VARCHAR(18) NOT NULL,
    legal_name VARCHAR(100) NOT NULL,
    phone VARCHAR(11) NOT NULL,
    city_id VARCHAR(96) NOT NULL,
    address VARCHAR(500) NOT NULL,
    license_id VARCHAR(96) NOT NULL,
    status VARCHAR(20) NOT NULL,
    version INT NOT NULL,
    merchant_id VARCHAR(96) UNIQUE,
    submit_key VARCHAR(128) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    active_registration VARCHAR(18) GENERATED ALWAYS AS (IF(status='rejected',NULL,registration_no)) STORED,
    UNIQUE KEY application_retry (applicant_id,submit_key),
    UNIQUE KEY application_registration (active_registration),
    KEY application_queue (status, updated_at, id),
    KEY application_owner (applicant_id, updated_at, id),
    CHECK(status IN ('pending','revision','approved','rejected')),
    CHECK((status='approved')=(merchant_id IS NOT NULL)),
    FOREIGN KEY (applicant_id) REFERENCES users(id),
    FOREIGN KEY (city_id) REFERENCES cities(id),
    FOREIGN KEY (license_id) REFERENCES media(id),
    FOREIGN KEY (merchant_id) REFERENCES merchants(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS merchant_application_actions (
    application_id VARCHAR(96) NOT NULL,
    version INT NOT NULL,
    actor_id VARCHAR(96) NOT NULL,
    action VARCHAR(20) NOT NULL,
    note VARCHAR(500) NOT NULL,
    snapshot JSON NOT NULL,
    created_at BIGINT NOT NULL,
    PRIMARY KEY (application_id,version),
    FOREIGN KEY (application_id) REFERENCES merchant_applications(id),
    FOREIGN KEY (actor_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;
