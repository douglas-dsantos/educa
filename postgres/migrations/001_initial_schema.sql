-- EDUCA PostgreSQL foundation — migration 001
-- Apply with scripts/pg_migrate.py using a database migration/owner account.

CREATE SCHEMA IF NOT EXISTS educa;

CREATE TABLE IF NOT EXISTS educa.institutions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL CHECK (length(btrim(name)) > 0),
    slug TEXT NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9][a-z0-9-]{1,62}$'),
    institution_type TEXT NOT NULL DEFAULT 'public'
        CHECK (institution_type IN ('public', 'private', 'community', 'other')),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (id)
);

-- Identity is separated from an institution membership. A person can hold
-- distinct roles in more than one institution without duplicating identity.
CREATE TABLE IF NOT EXISTS educa.profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    auth_subject TEXT UNIQUE,
    email TEXT,
    display_name TEXT NOT NULL CHECK (length(btrim(display_name)) > 0),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS educa.memberships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    profile_id UUID NOT NULL REFERENCES educa.profiles(id) ON DELETE RESTRICT,
    role TEXT NOT NULL CHECK (role IN ('institution_admin', 'coordinator', 'teacher', 'content_reviewer')),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (institution_id, profile_id),
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.education_stages (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    sequence SMALLINT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS educa.grade_levels (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    stage_code TEXT NOT NULL REFERENCES educa.education_stages(code) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    sequence SMALLINT NOT NULL UNIQUE,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    UNIQUE (stage_code, name)
);

CREATE TABLE IF NOT EXISTS educa.academic_years (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    starts_on DATE NOT NULL,
    ends_on DATE NOT NULL,
    is_current BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (ends_on >= starts_on),
    UNIQUE (institution_id, name),
    UNIQUE (institution_id, id)
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_academic_year_current
    ON educa.academic_years (institution_id) WHERE is_current = TRUE;

CREATE TABLE IF NOT EXISTS educa.classes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    academic_year_id UUID NOT NULL,
    grade_level_id UUID NOT NULL REFERENCES educa.grade_levels(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    shift TEXT NOT NULL DEFAULT 'Não informado',
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, academic_year_id)
        REFERENCES educa.academic_years(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, academic_year_id, grade_level_id, name),
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.subjects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    knowledge_area TEXT,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (institution_id, slug),
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.grade_subjects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    grade_level_id UUID NOT NULL REFERENCES educa.grade_levels(id) ON DELETE RESTRICT,
    subject_id UUID NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    FOREIGN KEY (institution_id, subject_id)
        REFERENCES educa.subjects(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, grade_level_id, subject_id),
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.member_scopes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    membership_id UUID NOT NULL,
    grade_subject_id UUID NOT NULL,
    can_create BOOLEAN NOT NULL DEFAULT TRUE,
    can_publish BOOLEAN NOT NULL DEFAULT FALSE,
    can_review BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, membership_id)
        REFERENCES educa.memberships(institution_id, id) ON DELETE CASCADE,
    FOREIGN KEY (institution_id, grade_subject_id)
        REFERENCES educa.grade_subjects(institution_id, id) ON DELETE CASCADE,
    UNIQUE (institution_id, membership_id, grade_subject_id)
);

CREATE TABLE IF NOT EXISTS educa.class_subject_assignments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    class_id UUID NOT NULL,
    grade_subject_id UUID NOT NULL,
    teacher_membership_id UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, class_id)
        REFERENCES educa.classes(institution_id, id) ON DELETE CASCADE,
    FOREIGN KEY (institution_id, grade_subject_id)
        REFERENCES educa.grade_subjects(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, teacher_membership_id)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, class_id, grade_subject_id, teacher_membership_id)
);

-- Skills are reference data, independent from a particular school.
CREATE TABLE IF NOT EXISTS educa.skills (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    framework TEXT NOT NULL DEFAULT 'BNCC',
    code TEXT NOT NULL,
    description TEXT NOT NULL,
    source_reference TEXT,
    UNIQUE (framework, code)
);

CREATE TABLE IF NOT EXISTS educa.topics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    grade_subject_id UUID NOT NULL,
    parent_topic_id UUID,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'planned'
        CHECK (status IN ('planned', 'in_production', 'in_review', 'available', 'archived')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, grade_subject_id)
        REFERENCES educa.grade_subjects(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, parent_topic_id)
        REFERENCES educa.topics(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, id),
    CHECK (parent_topic_id IS NULL OR parent_topic_id <> id)
);

CREATE TABLE IF NOT EXISTS educa.topic_skills (
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    topic_id UUID NOT NULL,
    skill_id UUID NOT NULL REFERENCES educa.skills(id) ON DELETE RESTRICT,
    PRIMARY KEY (institution_id, topic_id, skill_id),
    FOREIGN KEY (institution_id, topic_id)
        REFERENCES educa.topics(institution_id, id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS educa.lessons (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    grade_subject_id UUID NOT NULL,
    topic_id UUID,
    created_by_membership UUID NOT NULL,
    current_version INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'submitted', 'under_review', 'approved', 'published', 'archived')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, grade_subject_id)
        REFERENCES educa.grade_subjects(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, topic_id)
        REFERENCES educa.topics(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, created_by_membership)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.lesson_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    lesson_id UUID NOT NULL,
    version_number INTEGER NOT NULL CHECK (version_number > 0),
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    learning_objectives JSONB NOT NULL DEFAULT '[]'::jsonb,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'submitted', 'under_review', 'approved', 'published', 'archived')),
    created_by_membership UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, lesson_id)
        REFERENCES educa.lessons(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, created_by_membership)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, lesson_id, version_number),
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.lesson_blocks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    lesson_version_id UUID NOT NULL,
    block_type TEXT NOT NULL CHECK (block_type IN ('text', 'image', 'formula', 'video', 'file', 'simulation', 'worked_example', 'question')),
    position INTEGER NOT NULL DEFAULT 0,
    block_data JSONB NOT NULL,
    FOREIGN KEY (institution_id, lesson_version_id)
        REFERENCES educa.lesson_versions(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, lesson_version_id, position)
);

CREATE TABLE IF NOT EXISTS educa.questions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    created_by_membership UUID NOT NULL,
    current_version_id UUID,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, created_by_membership)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.question_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    question_id UUID NOT NULL,
    version_number INTEGER NOT NULL CHECK (version_number > 0),
    grade_subject_id UUID NOT NULL,
    question_type TEXT NOT NULL CHECK (question_type IN ('single_choice', 'true_false', 'numeric', 'short_answer', 'matching', 'ordering')),
    difficulty TEXT NOT NULL CHECK (difficulty IN ('introductory', 'basic', 'intermediate', 'advanced', 'olympiad')),
    statement TEXT NOT NULL,
    general_explanation TEXT NOT NULL DEFAULT '',
    source_title TEXT,
    source_url TEXT,
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'submitted', 'under_review', 'changes_requested', 'approved', 'published', 'rejected', 'archived')),
    created_by_membership UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, question_id)
        REFERENCES educa.questions(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, grade_subject_id)
        REFERENCES educa.grade_subjects(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, created_by_membership)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, question_id, version_number),
    UNIQUE (institution_id, id),
    UNIQUE (institution_id, question_id, id)
);

ALTER TABLE educa.questions
    ADD CONSTRAINT fk_question_current_version
    FOREIGN KEY (institution_id, id, current_version_id)
    REFERENCES educa.question_versions(institution_id, question_id, id)
    DEFERRABLE INITIALLY DEFERRED;

CREATE TABLE IF NOT EXISTS educa.question_options (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    question_version_id UUID NOT NULL,
    label TEXT NOT NULL,
    content TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (institution_id, question_version_id)
        REFERENCES educa.question_versions(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, id),
    UNIQUE (institution_id, question_version_id, label),
    UNIQUE (institution_id, question_version_id, position)
);

-- Deliberately separated from question_options. The web client must never
-- receive this table directly; the trusted backend evaluates answers.
CREATE TABLE IF NOT EXISTS educa.answer_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    question_version_id UUID NOT NULL,
    answer_data JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, question_version_id)
        REFERENCES educa.question_versions(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, question_version_id)
);

CREATE TABLE IF NOT EXISTS educa.option_feedback (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    question_option_id UUID NOT NULL,
    explanation TEXT NOT NULL,
    FOREIGN KEY (institution_id, question_option_id)
        REFERENCES educa.question_options(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, question_option_id)
);

CREATE TABLE IF NOT EXISTS educa.question_hints (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    question_version_id UUID NOT NULL,
    hint_level SMALLINT NOT NULL CHECK (hint_level BETWEEN 1 AND 5),
    content TEXT NOT NULL,
    FOREIGN KEY (institution_id, question_version_id)
        REFERENCES educa.question_versions(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, question_version_id, hint_level)
);

CREATE TABLE IF NOT EXISTS educa.question_topics (
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    question_version_id UUID NOT NULL,
    topic_id UUID NOT NULL,
    PRIMARY KEY (institution_id, question_version_id, topic_id),
    FOREIGN KEY (institution_id, question_version_id)
        REFERENCES educa.question_versions(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, topic_id)
        REFERENCES educa.topics(institution_id, id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS educa.question_reviews (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    question_version_id UUID NOT NULL,
    reviewer_membership_id UUID NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('approved', 'changes_requested', 'rejected')),
    comment TEXT NOT NULL DEFAULT '',
    reviewed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, question_version_id)
        REFERENCES educa.question_versions(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, reviewer_membership_id)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS educa.assessments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    grade_subject_id UUID NOT NULL,
    title TEXT NOT NULL,
    instructions TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'ready', 'archived')),
    created_by_membership UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, grade_subject_id)
        REFERENCES educa.grade_subjects(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, created_by_membership)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.assessment_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    assessment_id UUID NOT NULL,
    question_version_id UUID NOT NULL,
    position INTEGER NOT NULL CHECK (position > 0),
    points NUMERIC(8,2) NOT NULL DEFAULT 1 CHECK (points >= 0),
    question_snapshot JSONB NOT NULL,
    FOREIGN KEY (institution_id, assessment_id)
        REFERENCES educa.assessments(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, question_version_id)
        REFERENCES educa.question_versions(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, assessment_id, position),
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.assessment_applications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    assessment_id UUID NOT NULL,
    class_id UUID NOT NULL,
    result_entry_mode TEXT NOT NULL CHECK (result_entry_mode IN ('aggregate', 'alternative_distribution', 'individual')),
    status TEXT NOT NULL DEFAULT 'planned' CHECK (status IN ('planned', 'applied', 'closed', 'cancelled')),
    administered_at TIMESTAMPTZ,
    participants_count INTEGER CHECK (participants_count IS NULL OR participants_count >= 0),
    created_by_membership UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, assessment_id)
        REFERENCES educa.assessments(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, class_id)
        REFERENCES educa.classes(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, created_by_membership)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.assessment_files (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    assessment_id UUID NOT NULL,
    application_id UUID,
    file_type TEXT NOT NULL CHECK (file_type IN ('student_exam', 'answer_key', 'answer_card', 'report', 'other')),
    storage_path TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, assessment_id)
        REFERENCES educa.assessments(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, application_id)
        REFERENCES educa.assessment_applications(institution_id, id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS educa.aggregate_item_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    application_id UUID NOT NULL,
    assessment_item_id UUID NOT NULL,
    participants_count INTEGER NOT NULL CHECK (participants_count >= 0),
    answered_count INTEGER NOT NULL CHECK (answered_count >= 0),
    blank_count INTEGER NOT NULL CHECK (blank_count >= 0),
    correct_count INTEGER NOT NULL CHECK (correct_count >= 0),
    incorrect_count INTEGER NOT NULL CHECK (incorrect_count >= 0),
    entered_by_membership UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, application_id)
        REFERENCES educa.assessment_applications(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, assessment_item_id)
        REFERENCES educa.assessment_items(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, entered_by_membership)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT,
    CHECK (participants_count = answered_count + blank_count),
    CHECK (answered_count = correct_count + incorrect_count),
    UNIQUE (institution_id, application_id, assessment_item_id)
);

CREATE TABLE IF NOT EXISTS educa.distribution_item_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    application_id UUID NOT NULL,
    assessment_item_id UUID NOT NULL,
    participants_count INTEGER NOT NULL CHECK (participants_count >= 0),
    answered_count INTEGER NOT NULL CHECK (answered_count >= 0),
    blank_count INTEGER NOT NULL CHECK (blank_count >= 0),
    entered_by_membership UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, application_id)
        REFERENCES educa.assessment_applications(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, assessment_item_id)
        REFERENCES educa.assessment_items(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, entered_by_membership)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT,
    CHECK (participants_count = answered_count + blank_count),
    UNIQUE (institution_id, application_id, assessment_item_id),
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.option_counts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    distribution_result_id UUID NOT NULL,
    question_option_id UUID NOT NULL,
    response_count INTEGER NOT NULL CHECK (response_count >= 0),
    FOREIGN KEY (institution_id, distribution_result_id)
        REFERENCES educa.distribution_item_results(institution_id, id) ON DELETE CASCADE,
    FOREIGN KEY (institution_id, question_option_id)
        REFERENCES educa.question_options(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, distribution_result_id, question_option_id)
);

-- Pseudonymous roster: keep any identity-to-code mapping under school control.
CREATE TABLE IF NOT EXISTS educa.student_roster (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    class_id UUID NOT NULL,
    pseudonymous_code TEXT NOT NULL,
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, class_id)
        REFERENCES educa.classes(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, class_id, pseudonymous_code),
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.individual_assessment_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    application_id UUID NOT NULL,
    student_roster_id UUID NOT NULL,
    total_points NUMERIC(8,2) NOT NULL DEFAULT 0 CHECK (total_points >= 0),
    earned_points NUMERIC(8,2) NOT NULL DEFAULT 0 CHECK (earned_points >= 0),
    submitted_at TIMESTAMPTZ,
    entered_by_membership UUID NOT NULL,
    FOREIGN KEY (institution_id, application_id)
        REFERENCES educa.assessment_applications(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, student_roster_id)
        REFERENCES educa.student_roster(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, entered_by_membership)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT,
    CHECK (earned_points <= total_points),
    UNIQUE (institution_id, application_id, student_roster_id),
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.individual_answers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    individual_result_id UUID NOT NULL,
    assessment_item_id UUID NOT NULL,
    selected_option_id UUID,
    numeric_answer NUMERIC(16,6),
    short_answer TEXT,
    is_blank BOOLEAN NOT NULL DEFAULT FALSE,
    awarded_points NUMERIC(8,2) NOT NULL DEFAULT 0 CHECK (awarded_points >= 0),
    FOREIGN KEY (institution_id, individual_result_id)
        REFERENCES educa.individual_assessment_results(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, assessment_item_id)
        REFERENCES educa.assessment_items(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, selected_option_id)
        REFERENCES educa.question_options(institution_id, id) ON DELETE RESTRICT,
    CHECK (
        (is_blank AND selected_option_id IS NULL AND numeric_answer IS NULL AND short_answer IS NULL)
        OR
        (NOT is_blank AND num_nonnulls(selected_option_id, numeric_answer, short_answer) = 1)
    ),
    UNIQUE (institution_id, individual_result_id, assessment_item_id)
);

CREATE TABLE IF NOT EXISTS educa.learning_resources (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    grade_subject_id UUID NOT NULL,
    topic_id UUID,
    title TEXT NOT NULL,
    resource_type TEXT NOT NULL CHECK (resource_type IN ('pdf', 'image', 'video', 'link', 'simulation', 'text', 'other')),
    storage_path TEXT,
    external_url TEXT,
    description TEXT NOT NULL DEFAULT '',
    created_by_membership UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, grade_subject_id)
        REFERENCES educa.grade_subjects(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, topic_id)
        REFERENCES educa.topics(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, created_by_membership)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS educa.pedagogical_interventions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    class_id UUID NOT NULL,
    topic_id UUID NOT NULL,
    responsible_membership_id UUID NOT NULL,
    diagnosis TEXT NOT NULL,
    action_plan TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'planned'
        CHECK (status IN ('planned', 'in_progress', 'completed', 'cancelled')),
    started_at DATE,
    completed_at DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, class_id)
        REFERENCES educa.classes(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, topic_id)
        REFERENCES educa.topics(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, responsible_membership_id)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT,
    CHECK (completed_at IS NULL OR started_at IS NULL OR completed_at >= started_at),
    UNIQUE (institution_id, id)
);

CREATE TABLE IF NOT EXISTS educa.intervention_assessments (
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    intervention_id UUID NOT NULL,
    application_id UUID NOT NULL,
    assessment_stage TEXT NOT NULL CHECK (assessment_stage IN ('baseline', 'follow_up')),
    PRIMARY KEY (institution_id, intervention_id, application_id),
    FOREIGN KEY (institution_id, intervention_id)
        REFERENCES educa.pedagogical_interventions(institution_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (institution_id, application_id)
        REFERENCES educa.assessment_applications(institution_id, id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS educa.stored_files (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    storage_path TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    size_bytes BIGINT NOT NULL CHECK (size_bytes >= 0),
    uploaded_by_membership UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, uploaded_by_membership)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, storage_path)
);

CREATE TABLE IF NOT EXISTS educa.app_settings (
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    setting_key TEXT NOT NULL,
    setting_value JSONB NOT NULL,
    updated_by_membership UUID,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (institution_id, setting_key),
    FOREIGN KEY (institution_id, updated_by_membership)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT
);

-- Store only a secret-manager reference here, never provider API key material.
CREATE TABLE IF NOT EXISTS educa.ai_provider_configs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    provider TEXT NOT NULL CHECK (provider IN ('gemini', 'openai_compat', 'ollama')),
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    secret_reference TEXT,
    public_config JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_by_membership UUID,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, updated_by_membership)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT,
    UNIQUE (institution_id, provider)
);

CREATE TABLE IF NOT EXISTS educa.audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES educa.institutions(id) ON DELETE RESTRICT,
    actor_membership_id UUID,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id UUID,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY (institution_id, actor_membership_id)
        REFERENCES educa.memberships(institution_id, id) ON DELETE RESTRICT
);

-- Seed the grade reference catalog (not institution-specific).
INSERT INTO educa.education_stages (code, name, sequence) VALUES
    ('fundamental_i', 'Ensino Fundamental — Anos Iniciais', 1),
    ('fundamental_ii', 'Ensino Fundamental — Anos Finais', 2),
    ('high_school', 'Ensino Médio', 3)
ON CONFLICT (code) DO NOTHING;

INSERT INTO educa.grade_levels (stage_code, name, sequence) VALUES
    ('fundamental_i', '1º Ano', 1),
    ('fundamental_i', '2º Ano', 2),
    ('fundamental_i', '3º Ano', 3),
    ('fundamental_i', '4º Ano', 4),
    ('fundamental_i', '5º Ano', 5),
    ('fundamental_ii', '6º Ano', 6),
    ('fundamental_ii', '7º Ano', 7),
    ('fundamental_ii', '8º Ano', 8),
    ('fundamental_ii', '9º Ano', 9),
    ('high_school', '1ª Série', 10),
    ('high_school', '2ª Série', 11),
    ('high_school', '3ª Série', 12)
ON CONFLICT (sequence) DO NOTHING;
