-- Additive extension. Existing orders, sessions and user roles stay intact.
CREATE TABLE IF NOT EXISTS work_staff (
    user_id VARCHAR(96) PRIMARY KEY,
    city_id VARCHAR(96) NOT NULL,
    department VARCHAR(80) NOT NULL,
    duties JSON NOT NULL,
    updated_at BIGINT NOT NULL,
    KEY staff_by_area (city_id, department),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (city_id) REFERENCES cities(id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS work_budgets (
    city_id VARCHAR(96) NOT NULL,
    department VARCHAR(80) NOT NULL,
    period CHAR(7) NOT NULL,
    limit_cents BIGINT NOT NULL,
    held_cents BIGINT NOT NULL DEFAULT 0,
    used_cents BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (city_id, department, period),
    CHECK(held_cents >= 0 AND used_cents >= 0 AND held_cents + used_cents <= limit_cents),
    FOREIGN KEY (city_id) REFERENCES cities(id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS work_applications (
    id VARCHAR(96) PRIMARY KEY,
    applicant_id VARCHAR(96) NOT NULL,
    city_id VARCHAR(96) NOT NULL,
    department VARCHAR(80) NOT NULL,
    kind VARCHAR(32) NOT NULL,
    title VARCHAR(100) NOT NULL,
    form JSON NOT NULL,
    route JSON NOT NULL,
    stage VARCHAR(32) NOT NULL,
    step INT NOT NULL,
    status INT NOT NULL,
    version INT NOT NULL,
    amount_cents BIGINT NOT NULL,
    budget_period CHAR(7),
    held_cents BIGINT NOT NULL DEFAULT 0,
    submit_key VARCHAR(128) NOT NULL,
    request_hash CHAR(64) NOT NULL,
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    UNIQUE KEY work_submission (applicant_id,submit_key),
    KEY work_inbox (city_id,stage,status,department,updated_at),
    KEY work_mine (applicant_id,updated_at),
    FOREIGN KEY (applicant_id) REFERENCES users(id),
    FOREIGN KEY (city_id) REFERENCES cities(id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS work_actions (
    application_id VARCHAR(96) NOT NULL,
    version INT NOT NULL,
    actor_id VARCHAR(96) NOT NULL,
    action VARCHAR(24) NOT NULL,
    task_status INT NOT NULL,
    stage VARCHAR(32) NOT NULL,
    note VARCHAR(500) NOT NULL,
    snapshot JSON,
    created_at BIGINT NOT NULL,
    PRIMARY KEY(application_id,version),
    KEY work_history (actor_id, created_at),
    FOREIGN KEY (application_id) REFERENCES work_applications(id),
    FOREIGN KEY (actor_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS work_payment_drafts (
    application_id VARCHAR(96) PRIMARY KEY,
    amount_cents BIGINT NOT NULL,
    payee VARCHAR(100) NOT NULL,
    created_at BIGINT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES work_applications(id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS delivery_proofs (
    order_id VARCHAR(96) PRIMARY KEY,
    rider_id VARCHAR(96) NOT NULL,
    phase VARCHAR(32) NOT NULL,
    version INT NOT NULL DEFAULT 0,
    loaded_units INT,
    departed_at BIGINT,
    checked_at BIGINT,
    latitude DOUBLE,
    longitude DOUBLE,
    coord_system VARCHAR(8),
    distance_m INT,
    receipt VARCHAR(120),
    returned_buckets INT,
    exception_note VARCHAR(300),
    updated_at BIGINT NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(id),
    FOREIGN KEY (rider_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

-- File content stays under MALL_MEDIA_ROOT/office-files. No client path is stored.
CREATE TABLE IF NOT EXISTS work_files (
    id VARCHAR(40) PRIMARY KEY,
    owner_id VARCHAR(96) NOT NULL,
    filename VARCHAR(160) NOT NULL,
    file_size BIGINT NOT NULL,
    sha256 CHAR(64) NOT NULL,
    created_at BIGINT NOT NULL,
    UNIQUE KEY office_file_content (owner_id,sha256),
    KEY office_file_owner (owner_id,created_at),
    FOREIGN KEY (owner_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

-- File bytes stay in the existing media store. One upload can belong to only one document.
CREATE TABLE IF NOT EXISTS work_attachments (
    media_id VARCHAR(96) PRIMARY KEY,
    application_id VARCHAR(96),
    order_id VARCHAR(96),
    purpose VARCHAR(24) NOT NULL,
    active TINYINT NOT NULL DEFAULT 1,
    created_at BIGINT NOT NULL,
    UNIQUE KEY delivery_attachment (order_id, purpose),
    KEY current_materials (application_id, active),
    CHECK ((application_id IS NOT NULL AND order_id IS NULL AND purpose='work_form')
        OR (application_id IS NULL AND order_id IS NOT NULL AND purpose IN ('work_photo', 'work_signature'))),
    FOREIGN KEY (media_id) REFERENCES media(id),
    FOREIGN KEY (application_id) REFERENCES work_applications(id),
    FOREIGN KEY (order_id) REFERENCES orders(id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;
