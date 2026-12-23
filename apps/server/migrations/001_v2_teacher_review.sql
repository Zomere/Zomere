-- 栖光镇后端 · 数据库增量迁移
--
-- 用途：`init_db` 用的 SQLAlchemy `create_all` **只建新表，不会给已有表加列**。
--      所以每次给老表加字段，都必须单独执行本文件。
--
-- 用法（服务器上）：
--     mysql -u root -p qiguangzhen < apps/server/migrations/001_v2_teacher_review.sql
--
-- 幂等：MySQL 8.0 不支持 `ADD COLUMN IF NOT EXISTS`，因此本脚本用
--      存储过程判断列是否存在后再加，重复执行不会报错。

DELIMITER $$

DROP PROCEDURE IF EXISTS qgz_add_column $$
CREATE PROCEDURE qgz_add_column(
    IN tbl VARCHAR(64), IN col VARCHAR(64), IN ddl TEXT
)
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = DATABASE() AND table_name = tbl AND column_name = col
    ) THEN
        SET @s = CONCAT('ALTER TABLE `', tbl, '` ADD COLUMN ', ddl);
        PREPARE stmt FROM @s;
        EXECUTE stmt;
        DEALLOCATE PREPARE stmt;
    END IF;
END $$

DELIMITER ;

-- ── users：教师管理所需（需求单 N2 / N5 / N10）──
CALL qgz_add_column('users', 'employee_no',
    '`employee_no` VARCHAR(32) NULL COMMENT ''工号（N2）'' AFTER `active`');
CALL qgz_add_column('users', 'phone',
    '`phone` VARCHAR(32) NULL COMMENT ''联系方式（N2）'' AFTER `employee_no`');
CALL qgz_add_column('users', 'email',
    '`email` VARCHAR(128) NULL AFTER `phone`');
CALL qgz_add_column('users', 'password_hash',
    '`password_hash` VARCHAR(128) NULL COMMENT ''账号密码登录模式用'' AFTER `email`');
CALL qgz_add_column('users', 'last_login_at',
    '`last_login_at` DATETIME NULL COMMENT ''最近登录（N10）'' AFTER `password_hash`');

-- 工号索引：先查再建（索引不能用上面的存储过程，单独判断）
SET @idx_exists = (
    SELECT COUNT(*) FROM information_schema.statistics
    WHERE table_schema = DATABASE() AND table_name = 'users' AND index_name = 'ix_users_employee_no'
);
SET @s = IF(@idx_exists = 0,
    'ALTER TABLE `users` ADD INDEX `ix_users_employee_no` (`employee_no`)',
    'DO 0');
PREPARE stmt FROM @s; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- ── submissions：批改评分（需求单 M14 / M16 / M19）──
CALL qgz_add_column('submissions', 'score',
    '`score` INT NULL COMMENT ''百分制分数（M14）'' AFTER `submitted_at`');
CALL qgz_add_column('submissions', 'grade',
    '`grade` VARCHAR(16) NULL COMMENT ''excellent/good/pass/fail（M14）'' AFTER `score`');
CALL qgz_add_column('submissions', 'revise_count',
    '`revise_count` INT NOT NULL DEFAULT 0 COMMENT ''退回重交次数（M16）'' AFTER `grade`');
CALL qgz_add_column('submissions', 'review_history',
    '`review_history` JSON NULL COMMENT ''批改留痕（M19）'' AFTER `revise_count`');

-- ── echo_posts：感悟展示范围（需求单 G9）──
CALL qgz_add_column('echo_posts', 'scope',
    '`scope` VARCHAR(16) NOT NULL DEFAULT ''class'' COMMENT ''展示范围 class/school（G9）'' AFTER `reviewed_at`');

DROP PROCEDURE IF EXISTS qgz_add_column;

-- ── 校验 ──
SELECT 'users' AS tbl,
       COUNT(*) AS added
FROM information_schema.columns
WHERE table_schema = DATABASE() AND table_name = 'users'
  AND column_name IN ('employee_no','phone','email','password_hash','last_login_at')
UNION ALL
SELECT 'submissions', COUNT(*) FROM information_schema.columns
WHERE table_schema = DATABASE() AND table_name = 'submissions'
  AND column_name IN ('score','grade','revise_count','review_history')
UNION ALL
SELECT 'echo_posts', COUNT(*) FROM information_schema.columns
WHERE table_schema = DATABASE() AND table_name = 'echo_posts'
  AND column_name = 'scope';
-- 预期输出：users 5 / submissions 4 / echo_posts 1