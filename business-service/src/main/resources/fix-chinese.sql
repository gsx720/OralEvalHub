-- 修复已乱码的种子中文（在已运行的 MySQL 上执行一次即可）
SET NAMES utf8mb4;

UPDATE t_user SET display_name = '演示学员' WHERE id = 1;
UPDATE t_package SET name = '基础体验包（3次）' WHERE id = 1;
UPDATE t_package SET name = '进阶包（10次）' WHERE id = 2;
