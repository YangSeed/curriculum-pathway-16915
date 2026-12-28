-- Online-education curriculum pathway schema (fixed; do not alter).
CREATE TABLE courses (
  course_id TEXT PRIMARY KEY,
  current_version INTEGER NOT NULL,
  required_credits INTEGER NOT NULL
);

CREATE TABLE lessons (
  course_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  lesson_id TEXT NOT NULL,
  seq INTEGER NOT NULL,
  credits INTEGER NOT NULL,
  required INTEGER NOT NULL,
  PRIMARY KEY (course_id, version, lesson_id)
);

CREATE TABLE enrollments (
  enrollment_id TEXT PRIMARY KEY,
  course_id TEXT NOT NULL,
  student_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  status TEXT NOT NULL,
  enrolled_ts INTEGER NOT NULL
);

CREATE TABLE progress (
  enrollment_id TEXT NOT NULL,
  lesson_id TEXT NOT NULL,
  state TEXT NOT NULL,
  credits_awarded INTEGER NOT NULL,
  updated_ts INTEGER NOT NULL,
  PRIMARY KEY (enrollment_id, lesson_id)
);

CREATE TABLE certificates (
  cert_id TEXT PRIMARY KEY,
  enrollment_id TEXT NOT NULL,
  course_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  issued_ts INTEGER NOT NULL
);

CREATE TABLE outbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  topic TEXT NOT NULL,
  course_id TEXT NOT NULL,
  enrollment_id TEXT,
  payload TEXT NOT NULL,
  created_ts INTEGER NOT NULL,
  delivered INTEGER NOT NULL DEFAULT 0
);
