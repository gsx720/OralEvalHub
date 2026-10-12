INSERT IGNORE INTO t_package (id, code, name, quota_amount, price_cent, enabled)
VALUES (1, 'BASIC3', '基础体验包（3次）', 3, 990, 1),
       (2, 'PRO10',  '进阶包（10次）', 10, 2990, 1);

-- password: demo123  (SHA-256 hex for demo only)
INSERT IGNORE INTO t_user (id, username, password_hash, display_name)
VALUES (1, 'demo', 'd3ad9315b7be5dd53b31a273b3b3aba5defe700808305aa16a3062b76658a791', '演示学员');

INSERT IGNORE INTO t_quota_account (id, user_id, balance, version)
VALUES (1, 1, 3, 0);
