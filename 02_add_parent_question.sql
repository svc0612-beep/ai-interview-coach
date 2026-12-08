-- STEP 18: follow-up questions. Adds parent_question_id to interview_questions.
-- Safe to run once. Existing questions get NULL (= main question).
USE llm_ai_lab;

ALTER TABLE interview_questions
  ADD COLUMN parent_question_id INT NULL AFTER question_text,
  ADD CONSTRAINT fk_question_parent
      FOREIGN KEY (parent_question_id) REFERENCES interview_questions(id);

SHOW COLUMNS FROM interview_questions;
