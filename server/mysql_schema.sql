-- All business tables preserve the SQLite column names and integer cents. Explicit initialization seeds settings.
-- The binary, no-pad collation preserves exact comparisons for identifiers and customer text.
-- Login separately uses SQLite-compatible ASCII case folding.

CREATE TABLE IF NOT EXISTS settings (
    `key` VARCHAR(128) PRIMARY KEY,
    value LONGTEXT NOT NULL
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS cities (
    id VARCHAR(96) PRIMARY KEY,
    name VARCHAR(200) NOT NULL UNIQUE,
    active TINYINT NOT NULL DEFAULT 1
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS communities (
    id VARCHAR(96) PRIMARY KEY,
    city_id VARCHAR(96) NOT NULL,
    name VARCHAR(200) NOT NULL,
    latitude DOUBLE,
    longitude DOUBLE,
    active TINYINT NOT NULL DEFAULT 1,
    UNIQUE(city_id, name),
    FOREIGN KEY (city_id) REFERENCES cities (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS merchants (
    id VARCHAR(96) PRIMARY KEY,
    name LONGTEXT NOT NULL,
    city_id VARCHAR(96) NOT NULL,
    source LONGTEXT NOT NULL DEFAULT (''),
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    profile LONGTEXT NOT NULL DEFAULT ('{}'),
    FOREIGN KEY (city_id) REFERENCES cities (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS stores (
    id VARCHAR(96) PRIMARY KEY,
    name LONGTEXT NOT NULL,
    city_id VARCHAR(96) NOT NULL,
    community_id VARCHAR(96) UNIQUE,
    active TINYINT NOT NULL DEFAULT 1,
    profile LONGTEXT NOT NULL DEFAULT ('{}'),
    latitude DOUBLE,
    longitude DOUBLE,
    coord_system LONGTEXT,
    buyout_status LONGTEXT NOT NULL DEFAULT ('unregistered'),
    ticket_code VARCHAR(64),
    UNIQUE KEY stores_ticket_code (ticket_code),
    FOREIGN KEY (city_id) REFERENCES cities (id),
    FOREIGN KEY (community_id) REFERENCES communities (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(96) PRIMARY KEY,
    username VARCHAR(64) NOT NULL,
    password_hash VARCHAR(256) NOT NULL,
    name LONGTEXT NOT NULL,
    phone LONGTEXT NOT NULL DEFAULT (''),
    role LONGTEXT NOT NULL CHECK(role IN ('admin','merchant','user','store','rider')),
    city_id VARCHAR(96),
    merchant_id VARCHAR(96),
    store_id VARCHAR(96),
    tier BIGINT CHECK(tier BETWEEN 0 AND 5),
    referrer_id VARCHAR(96),
    referral_code VARCHAR(64) NOT NULL UNIQUE,
    active TINYINT NOT NULL DEFAULT 1,
    created_at BIGINT NOT NULL,
    must_change_password TINYINT NOT NULL DEFAULT 0,
    sales_user_id VARCHAR(96),
    sales_bound_at BIGINT,
    username_fold VARCHAR(64) GENERATED ALWAYS AS (REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(REPLACE(username, 'A', 'a'), 'B', 'b'), 'C', 'c'), 'D', 'd'), 'E', 'e'), 'F', 'f'), 'G', 'g'), 'H', 'h'), 'I', 'i'), 'J', 'j'), 'K', 'k'), 'L', 'l'), 'M', 'm'), 'N', 'n'), 'O', 'o'), 'P', 'p'), 'Q', 'q'), 'R', 'r'), 'S', 's'), 'T', 't'), 'U', 'u'), 'V', 'v'), 'W', 'w'), 'X', 'x'), 'Y', 'y'), 'Z', 'z')) STORED,
    UNIQUE KEY users_username_fold (username_fold),
    KEY users_sales_user (sales_user_id),
    FOREIGN KEY (city_id) REFERENCES cities (id),
    FOREIGN KEY (merchant_id) REFERENCES merchants (id),
    FOREIGN KEY (store_id) REFERENCES stores (id),
    FOREIGN KEY (referrer_id) REFERENCES users (id),
    FOREIGN KEY (sales_user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS sessions (
    token_hash VARCHAR(64) PRIMARY KEY,
    user_id VARCHAR(96) NOT NULL,
    csrf_token VARCHAR(128) NOT NULL,
    expires_at BIGINT NOT NULL,
    created_at BIGINT NOT NULL,
    KEY sessions_user (user_id),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS login_attempts (
    ip VARCHAR(64) NOT NULL,
    username VARCHAR(160) NOT NULL,
    created_at BIGINT NOT NULL,
    KEY login_attempts_date (created_at),
    KEY login_attempts_ip (ip, created_at),
    KEY login_attempts_user (username, created_at)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS media (
    id VARCHAR(96) PRIMARY KEY,
    user_id VARCHAR(96) NOT NULL,
    kind LONGTEXT NOT NULL,
    mime LONGTEXT NOT NULL,
    path LONGTEXT NOT NULL,
    size_bytes BIGINT NOT NULL,
    duration_seconds DOUBLE,
    created_at BIGINT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS products (
    id VARCHAR(96) PRIMARY KEY,
    name LONGTEXT NOT NULL,
    category LONGTEXT NOT NULL,
    city_id VARCHAR(96) NOT NULL,
    merchant_id VARCHAR(96) NOT NULL,
    kind LONGTEXT NOT NULL DEFAULT ('goods'),
    price_cents BIGINT NOT NULL CHECK(price_cents>0),
    stock BIGINT NOT NULL CHECK(stock>=0),
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    description LONGTEXT NOT NULL DEFAULT (''),
    images LONGTEXT NOT NULL DEFAULT ('[]'),
    video_id VARCHAR(96),
    sales_count BIGINT NOT NULL DEFAULT 0 CHECK(sales_count>=0),
    created_at BIGINT NOT NULL,
    updated_at BIGINT NOT NULL,
    review_note LONGTEXT NOT NULL DEFAULT (''),
    KEY products_catalog (status, city_id, merchant_id),
    KEY products_merchant_date (merchant_id, created_at),
    FOREIGN KEY (city_id) REFERENCES cities (id),
    FOREIGN KEY (merchant_id) REFERENCES merchants (id),
    FOREIGN KEY (video_id) REFERENCES media (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS inventory (
    id VARCHAR(96) PRIMARY KEY,
    product_id VARCHAR(96) NOT NULL,
    delta BIGINT NOT NULL,
    before_quantity BIGINT NOT NULL,
    after_quantity BIGINT NOT NULL,
    reason LONGTEXT NOT NULL,
    actor_id VARCHAR(96) NOT NULL,
    order_id VARCHAR(96),
    created_at BIGINT NOT NULL,
    KEY inventory_product (product_id),
    FOREIGN KEY (product_id) REFERENCES products (id),
    FOREIGN KEY (actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS addresses (
    id VARCHAR(96) PRIMARY KEY,
    user_id VARCHAR(96) NOT NULL,
    name LONGTEXT NOT NULL,
    phone LONGTEXT NOT NULL,
    city_id VARCHAR(96) NOT NULL,
    community_id VARCHAR(96) NOT NULL,
    detail LONGTEXT NOT NULL,
    latitude DOUBLE,
    longitude DOUBLE,
    coord_system LONGTEXT,
    is_default TINYINT NOT NULL DEFAULT 0,
    active TINYINT NOT NULL DEFAULT 1,
    FOREIGN KEY (user_id) REFERENCES users (id),
    FOREIGN KEY (city_id) REFERENCES cities (id),
    FOREIGN KEY (community_id) REFERENCES communities (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS cart (
    user_id VARCHAR(96) NOT NULL,
    product_id VARCHAR(96) NOT NULL,
    quantity BIGINT NOT NULL CHECK(quantity>0),
    PRIMARY KEY(user_id, product_id),
    FOREIGN KEY (user_id) REFERENCES users (id),
    FOREIGN KEY (product_id) REFERENCES products (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS orders (
    id VARCHAR(96) PRIMARY KEY,
    number VARCHAR(128) NOT NULL UNIQUE,
    checkout_id VARCHAR(96) NOT NULL,
    kind LONGTEXT NOT NULL,
    user_id VARCHAR(96) NOT NULL,
    merchant_id VARCHAR(96) NOT NULL,
    store_id VARCHAR(96),
    city_id VARCHAR(96) NOT NULL,
    referral_user_id VARCHAR(96),
    address LONGTEXT NOT NULL,
    items LONGTEXT NOT NULL,
    total_cents BIGINT NOT NULL CHECK(total_cents>=0),
    paid_cents BIGINT NOT NULL DEFAULT 0,
    status VARCHAR(32) NOT NULL DEFAULT 'pending_payment',
    tracking_no LONGTEXT,
    carrier_code LONGTEXT,
    rider_id VARCHAR(96),
    created_at BIGINT NOT NULL,
    expires_at BIGINT,
    paid_at BIGINT,
    settled_at BIGINT,
    payment_provider LONGTEXT,
    paid_reference LONGTEXT,
    received_at BIGINT,
    review LONGTEXT,
    original_status LONGTEXT,
    refund_id VARCHAR(96),
    completed_at BIGINT,
    KEY orders_owner (user_id, merchant_id, store_id, status),
    KEY orders_merchant_date (merchant_id, created_at),
    KEY orders_store_date (store_id, created_at),
    KEY orders_rider (rider_id),
    KEY orders_status_expires (status, expires_at),
    KEY orders_created (created_at),
    KEY orders_status_created (status, created_at),
    KEY orders_report_cover (created_at, status, paid_at, paid_cents),
    KEY orders_city_report_cover (city_id, created_at, status, paid_at, paid_cents),
    KEY orders_user_created (user_id, created_at),
    KEY orders_referral_user (referral_user_id, created_at),
    KEY orders_paid (paid_at),
    FOREIGN KEY (user_id) REFERENCES users (id),
    FOREIGN KEY (merchant_id) REFERENCES merchants (id),
    FOREIGN KEY (city_id) REFERENCES cities (id),
    FOREIGN KEY (store_id) REFERENCES stores (id),
    FOREIGN KEY (referral_user_id) REFERENCES users (id),
    FOREIGN KEY (rider_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS order_rules (
    order_id VARCHAR(96) PRIMARY KEY,
    rules LONGTEXT NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS settlements (
    order_id VARCHAR(96) PRIMARY KEY,
    allocations LONGTEXT NOT NULL,
    total_cents BIGINT NOT NULL,
    reversed TINYINT NOT NULL DEFAULT 0,
    created_at BIGINT NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS ledgers (
    id VARCHAR(96) PRIMARY KEY,
    event_key VARCHAR(191) NOT NULL,
    order_id VARCHAR(96),
    owner_type VARCHAR(32) NOT NULL,
    owner_id VARCHAR(96) NOT NULL,
    amount_cents BIGINT NOT NULL,
    kind LONGTEXT NOT NULL,
    note LONGTEXT NOT NULL DEFAULT (''),
    created_at BIGINT NOT NULL,
    UNIQUE(event_key, owner_type, owner_id),
    KEY ledgers_owner (owner_type, owner_id),
    KEY ledgers_order (order_id),
    FOREIGN KEY (order_id) REFERENCES orders (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS refunds (
    id VARCHAR(96) PRIMARY KEY,
    order_id VARCHAR(96) NOT NULL UNIQUE,
    reason LONGTEXT NOT NULL,
    type LONGTEXT NOT NULL,
    evidence_media_ids LONGTEXT NOT NULL DEFAULT ('[]'),
    status VARCHAR(32) NOT NULL DEFAULT 'requested',
    original_status LONGTEXT NOT NULL,
    original_total_cents BIGINT NOT NULL,
    approved_compensation_cents BIGINT NOT NULL DEFAULT 0,
    note LONGTEXT NOT NULL DEFAULT (''),
    created_at BIGINT NOT NULL,
    decided_at BIGINT,
    provider_reference LONGTEXT,
    FOREIGN KEY (order_id) REFERENCES orders (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS compensations (
    id VARCHAR(96) PRIMARY KEY,
    refund_id VARCHAR(96) UNIQUE NOT NULL,
    amount_cents BIGINT NOT NULL CHECK(amount_cents>=0),
    status VARCHAR(32) NOT NULL DEFAULT 'pending_payment',
    created_at BIGINT NOT NULL,
    FOREIGN KEY (refund_id) REFERENCES refunds (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS withdrawals (
    id VARCHAR(96) PRIMARY KEY,
    user_id VARCHAR(96) NOT NULL,
    owner_type VARCHAR(32) NOT NULL,
    owner_id VARCHAR(96) NOT NULL,
    amount_cents BIGINT NOT NULL CHECK(amount_cents>0),
    status VARCHAR(32) NOT NULL DEFAULT 'requested',
    note LONGTEXT NOT NULL DEFAULT (''),
    created_at BIGINT NOT NULL,
    decided_at BIGINT,
    paid_reference LONGTEXT,
    KEY withdrawals_owner (owner_type, owner_id, status),
    FOREIGN KEY (user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS gift_claims (
    order_id VARCHAR(96) PRIMARY KEY,
    user_id VARCHAR(96) NOT NULL,
    quantity BIGINT NOT NULL DEFAULT 1,
    status VARCHAR(32) NOT NULL DEFAULT 'reserved',
    FOREIGN KEY (order_id) REFERENCES orders (id),
    FOREIGN KEY (user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS delivery_events (
    id VARCHAR(96) PRIMARY KEY,
    order_id VARCHAR(96) NOT NULL,
    actor_id VARCHAR(96) NOT NULL,
    event LONGTEXT NOT NULL,
    note LONGTEXT NOT NULL DEFAULT (''),
    created_at BIGINT NOT NULL,
    KEY delivery_events_order (order_id),
    FOREIGN KEY (order_id) REFERENCES orders (id),
    FOREIGN KEY (actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS followups (
    id VARCHAR(96) PRIMARY KEY,
    order_id VARCHAR(96) NOT NULL,
    actor_id VARCHAR(96) NOT NULL,
    note LONGTEXT NOT NULL,
    created_at BIGINT NOT NULL,
    KEY followups_order (order_id),
    FOREIGN KEY (order_id) REFERENCES orders (id),
    FOREIGN KEY (actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS licenses (
    id VARCHAR(96) PRIMARY KEY,
    user_id VARCHAR(96) NOT NULL,
    kind LONGTEXT NOT NULL,
    media_id VARCHAR(96) NOT NULL,
    number VARCHAR(128) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    note LONGTEXT NOT NULL DEFAULT (''),
    created_at BIGINT NOT NULL,
    reviewed_at BIGINT,
    FOREIGN KEY (user_id) REFERENCES users (id),
    FOREIGN KEY (media_id) REFERENCES media (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS buyouts (
    id VARCHAR(96) PRIMARY KEY,
    store_id VARCHAR(96) NOT NULL UNIQUE,
    amount_cents BIGINT,
    status VARCHAR(32) NOT NULL DEFAULT 'registered',
    proof_media_id VARCHAR(96),
    note LONGTEXT NOT NULL DEFAULT (''),
    created_at BIGINT NOT NULL,
    FOREIGN KEY (store_id) REFERENCES stores (id),
    FOREIGN KEY (proof_media_id) REFERENCES media (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS audit (
    id VARCHAR(96) PRIMARY KEY,
    actor_id VARCHAR(96),
    action LONGTEXT NOT NULL,
    entity_type LONGTEXT NOT NULL,
    entity_id VARCHAR(96),
    details LONGTEXT NOT NULL DEFAULT ('{}'),
    created_at BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS idempotency (
    scope VARCHAR(32) NOT NULL,
    user_id VARCHAR(96) NOT NULL,
    `key` VARCHAR(128) NOT NULL,
    payload_hash VARCHAR(64) NOT NULL,
    response LONGTEXT NOT NULL,
    created_at BIGINT NOT NULL,
    PRIMARY KEY(scope, user_id, `key`)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS outbox (
    id VARCHAR(96) PRIMARY KEY,
    operation VARCHAR(64) NOT NULL,
    entity_id VARCHAR(96) NOT NULL,
    payload LONGTEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    created_at BIGINT NOT NULL,
    UNIQUE(operation, entity_id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS manual_payments (
    id VARCHAR(96) PRIMARY KEY,
    kind VARCHAR(32) NOT NULL,
    entity_id VARCHAR(96) NOT NULL,
    reference VARCHAR(128) NOT NULL UNIQUE,
    proof_media_id VARCHAR(96) NOT NULL,
    amount_cents BIGINT NOT NULL,
    note LONGTEXT NOT NULL,
    actor_id VARCHAR(96) NOT NULL,
    created_at BIGINT NOT NULL,
    UNIQUE(kind, entity_id),
    FOREIGN KEY (proof_media_id) REFERENCES media (id),
    FOREIGN KEY (actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS profitsharing_receivers (
    owner_type VARCHAR(32) NOT NULL,
    owner_id VARCHAR(96) NOT NULL,
    receiver_type LONGTEXT NOT NULL,
    account LONGTEXT NOT NULL,
    name LONGTEXT NOT NULL,
    relation_type LONGTEXT NOT NULL,
    consent_reference LONGTEXT NOT NULL,
    status VARCHAR(32) NOT NULL,
    updated_at BIGINT NOT NULL,
    PRIMARY KEY(owner_type, owner_id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS profitsharing_orders (
    order_id VARCHAR(96) PRIMARY KEY,
    mode LONGTEXT NOT NULL,
    mchid LONGTEXT NOT NULL,
    max_bps BIGINT NOT NULL,
    approval_reference LONGTEXT NOT NULL,
    snapshot LONGTEXT NOT NULL,
    out_order_no VARCHAR(64) NOT NULL UNIQUE,
    status VARCHAR(32) NOT NULL,
    provider_order_id VARCHAR(96),
    response LONGTEXT NOT NULL DEFAULT ('{}'),
    last_error LONGTEXT NOT NULL DEFAULT (''),
    lease_until BIGINT NOT NULL DEFAULT 0,
    updated_at BIGINT NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS profitsharing_lines (
    order_id VARCHAR(96) NOT NULL,
    owner_type VARCHAR(32) NOT NULL,
    owner_id VARCHAR(96) NOT NULL,
    receiver_type LONGTEXT NOT NULL,
    account LONGTEXT NOT NULL,
    amount_cents BIGINT NOT NULL,
    status VARCHAR(32) NOT NULL,
    return_status LONGTEXT NOT NULL DEFAULT (''),
    return_reference LONGTEXT,
    PRIMARY KEY(order_id, owner_type, owner_id),
    KEY profitsharing_owner (owner_type, owner_id, status),
    FOREIGN KEY (order_id) REFERENCES orders (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS ticket_redemptions (
    id VARCHAR(96) PRIMARY KEY,
    batch_id VARCHAR(96) NOT NULL,
    order_id VARCHAR(96) NOT NULL,
    user_id VARCHAR(96) NOT NULL,
    store_id VARCHAR(96) NOT NULL,
    quantity BIGINT NOT NULL CHECK(quantity>0),
    created_at BIGINT NOT NULL,
    KEY ticket_redemptions_order (order_id),
    KEY ticket_redemptions_store (store_id, created_at),
    KEY ticket_redemptions_user (user_id, created_at),
    KEY ticket_redemptions_created (created_at),
    FOREIGN KEY (order_id) REFERENCES orders (id),
    FOREIGN KEY (user_id) REFERENCES users (id),
    FOREIGN KEY (store_id) REFERENCES stores (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS qrcode_cache (
    cache_key VARCHAR(768) PRIMARY KEY,
    mime LONGTEXT NOT NULL,
    data LONGBLOB NOT NULL,
    source LONGTEXT NOT NULL,
    created_at BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS wechat_tokens (
    app_id VARCHAR(64) PRIMARY KEY,
    token LONGTEXT NOT NULL,
    expires_at BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS paper_ticket_batches (
    id VARCHAR(96) PRIMARY KEY,
    store_id VARCHAR(96) NOT NULL,
    product_id VARCHAR(96) NOT NULL,
    store_name LONGTEXT NOT NULL,
    product_name LONGTEXT NOT NULL,
    quantity BIGINT NOT NULL CHECK(quantity>0),
    first_seq BIGINT NOT NULL,
    hotline LONGTEXT NOT NULL DEFAULT (''),
    terms LONGTEXT NOT NULL DEFAULT (''),
    note LONGTEXT NOT NULL DEFAULT (''),
    created_by VARCHAR(96) NOT NULL,
    created_at BIGINT NOT NULL,
    FOREIGN KEY (store_id) REFERENCES stores (id),
    FOREIGN KEY (product_id) REFERENCES products (id),
    FOREIGN KEY (created_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS paper_tickets (
    id VARCHAR(96) PRIMARY KEY,
    batch_id VARCHAR(96) NOT NULL,
    seq BIGINT NOT NULL UNIQUE,
    code VARCHAR(64) NOT NULL UNIQUE,
    store_id VARCHAR(96) NOT NULL,
    product_id VARCHAR(96) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'issued' CHECK(status IN ('issued','redeemed','void')),
    redeemed_at BIGINT,
    redeemed_by VARCHAR(96),
    redeem_note LONGTEXT NOT NULL DEFAULT (''),
    voided_at BIGINT,
    voided_by VARCHAR(96),
    void_reason LONGTEXT NOT NULL DEFAULT (''),
    created_at BIGINT NOT NULL,
    KEY paper_tickets_batch (batch_id, seq),
    KEY paper_tickets_store (store_id, status),
    KEY paper_tickets_redeemer (redeemed_by, redeemed_at),
    FOREIGN KEY (batch_id) REFERENCES paper_ticket_batches (id),
    FOREIGN KEY (store_id) REFERENCES stores (id),
    FOREIGN KEY (product_id) REFERENCES products (id),
    FOREIGN KEY (redeemed_by) REFERENCES users (id),
    FOREIGN KEY (voided_by) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS integration_attempts (
    kind VARCHAR(32) NOT NULL,
    entity_id VARCHAR(96) NOT NULL,
    external_no VARCHAR(64) NOT NULL UNIQUE,
    provider_reference LONGTEXT,
    response LONGTEXT NOT NULL DEFAULT ('{}'),
    updated_at BIGINT NOT NULL,
    PRIMARY KEY(kind, entity_id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS integration_events (
    event_id VARCHAR(128) PRIMARY KEY,
    kind LONGTEXT NOT NULL,
    body_hash VARCHAR(64) NOT NULL,
    entity_id VARCHAR(96),
    status VARCHAR(32) NOT NULL,
    created_at BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS integration_bindings (
    user_id VARCHAR(96) NOT NULL,
    app_id VARCHAR(64) NOT NULL,
    openid VARCHAR(128) NOT NULL,
    created_at BIGINT NOT NULL,
    PRIMARY KEY(user_id, app_id),
    UNIQUE(app_id, openid),
    FOREIGN KEY (user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS tracking_cache (
    order_id VARCHAR(96) PRIMARY KEY,
    carrier_code LONGTEXT NOT NULL,
    tracking_no LONGTEXT NOT NULL,
    response LONGTEXT NOT NULL,
    fetched_at BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS integration_jobs (
    outbox_id VARCHAR(96) PRIMARY KEY,
    lease_until BIGINT NOT NULL DEFAULT 0,
    attempts BIGINT NOT NULL DEFAULT 0,
    last_error LONGTEXT NOT NULL DEFAULT (''),
    updated_at BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

-- 2026-11-27: WeChat login, staff ticket redemption, ticket refunds, Alipay and bank cards.

CREATE TABLE IF NOT EXISTS wechat_login_tickets (
    token_hash VARCHAR(64) PRIMARY KEY, app_id VARCHAR(64) NOT NULL, openid VARCHAR(128) NOT NULL,
    expires_at BIGINT NOT NULL, created_at BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS ticket_holder_codes (
    code VARCHAR(64) PRIMARY KEY, user_id VARCHAR(96) NOT NULL, expires_at BIGINT NOT NULL, created_at BIGINT NOT NULL,
    INDEX ticket_holder_codes_user (user_id, expires_at), FOREIGN KEY (user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS ticket_redemption_staff (
    batch_id VARCHAR(96) PRIMARY KEY, actor_id VARCHAR(96) NOT NULL, actor_role VARCHAR(16) NOT NULL, created_at BIGINT NOT NULL,
    FOREIGN KEY (actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS ticket_voids (
    order_id VARCHAR(96) PRIMARY KEY, refund_id VARCHAR(96) NOT NULL, voided_quantity BIGINT NOT NULL,
    redeemed_quantity BIGINT NOT NULL, refund_cents BIGINT NOT NULL, consumed_cents BIGINT NOT NULL, created_at BIGINT NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS bank_cards (
    id VARCHAR(96) PRIMARY KEY, user_id VARCHAR(96) NOT NULL, bank_name VARCHAR(64) NOT NULL, card_type VARCHAR(16) NOT NULL,
    card_last4 VARCHAR(4) NOT NULL, holder_masked VARCHAR(64) NOT NULL, phone_masked VARCHAR(32) NOT NULL,
    provider VARCHAR(32) NOT NULL, provider_token VARCHAR(128) NOT NULL, status VARCHAR(16) NOT NULL,
    created_at BIGINT NOT NULL, verified_at BIGINT, removed_at BIGINT,
    INDEX bank_cards_user (user_id, status), FOREIGN KEY (user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS payment_challenges (
    id VARCHAR(96) PRIMARY KEY, purpose VARCHAR(16) NOT NULL, user_id VARCHAR(96) NOT NULL, entity_id VARCHAR(96) NOT NULL,
    code_hash VARCHAR(64) NOT NULL, attempts BIGINT NOT NULL DEFAULT 0, expires_at BIGINT NOT NULL, consumed_at BIGINT,
    created_at BIGINT NOT NULL, INDEX payment_challenges_user (user_id, created_at), FOREIGN KEY (user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE IF NOT EXISTS payment_trades (
    id VARCHAR(96) PRIMARY KEY, order_id VARCHAR(96) NOT NULL, provider VARCHAR(32) NOT NULL, out_trade_no VARCHAR(64) NOT NULL UNIQUE,
    amount_cents BIGINT NOT NULL, status VARCHAR(16) NOT NULL, card_id VARCHAR(96), provider_reference VARCHAR(128),
    response LONGTEXT NOT NULL, created_at BIGINT NOT NULL, updated_at BIGINT NOT NULL,
    INDEX payment_trades_order (order_id, provider, status), FOREIGN KEY (order_id) REFERENCES orders (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin;

-- SQLite's partial orders_reviewed index is covered by orders_created in MySQL.

CREATE TABLE IF NOT EXISTS mall_locks (
    bucket SMALLINT UNSIGNED PRIMARY KEY
) ENGINE=InnoDB;
