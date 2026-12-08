-- MariaDB 11.8 최초 설정 (관리자 root로 한 번만 실행)
-- 실행: & "C:\Program Files\MariaDB 11.8\bin\mariadb.exe" -u root -p -P 3307 < 01_setup.sql
-- 비밀번호 '1234'는 .env의 MARIADB_PASSWORD와 같아야 합니다. 바꾸면 둘 다 바꾸세요.

CREATE DATABASE IF NOT EXISTS llm_ai_lab CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'llm_lab_user'@'localhost' IDENTIFIED BY '1234';
CREATE USER IF NOT EXISTS 'llm_lab_user'@'127.0.0.1' IDENTIFIED BY '1234';

-- 이 DB 안에서만 권한을 줍니다 (다른 DB는 못 건드림)
GRANT ALL PRIVILEGES ON llm_ai_lab.* TO 'llm_lab_user'@'localhost';
GRANT ALL PRIVILEGES ON llm_ai_lab.* TO 'llm_lab_user'@'127.0.0.1';
FLUSH PRIVILEGES;

-- 확인: VECTOR 함수가 동작하면 0 이 나옵니다
SELECT VERSION(), VEC_DISTANCE_COSINE(VEC_FromText('[1,0,0]'), VEC_FromText('[1,0,0]')) AS should_be_0;
