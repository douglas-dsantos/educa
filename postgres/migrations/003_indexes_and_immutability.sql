-- EDUCA PostgreSQL foundation — migration 003

CREATE INDEX IF NOT EXISTS ix_memberships_profile_active
    ON educa.memberships (profile_id, active);
CREATE INDEX IF NOT EXISTS ix_classes_institution_grade
    ON educa.classes (institution_id, grade_level_id, active);
CREATE INDEX IF NOT EXISTS ix_topics_subject_parent
    ON educa.topics (institution_id, grade_subject_id, parent_topic_id, position);
CREATE INDEX IF NOT EXISTS ix_questions_created_by
    ON educa.questions (institution_id, created_by_membership, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_question_versions_status
    ON educa.question_versions (institution_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_question_versions_subject_difficulty
    ON educa.question_versions (institution_id, grade_subject_id, difficulty);
CREATE INDEX IF NOT EXISTS ix_assessments_subject_created
    ON educa.assessments (institution_id, grade_subject_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_applications_class_date
    ON educa.assessment_applications (institution_id, class_id, administered_at DESC);
CREATE INDEX IF NOT EXISTS ix_interventions_class_status
    ON educa.pedagogical_interventions (institution_id, class_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_audit_logs_institution_time
    ON educa.audit_logs (institution_id, occurred_at DESC);

CREATE OR REPLACE FUNCTION educa.prevent_published_question_version_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    old_version UUID;
    new_version UUID;
    old_option UUID;
    new_option UUID;
BEGIN
    IF TG_TABLE_NAME = 'question_versions' THEN
        IF TG_OP <> 'INSERT' AND OLD.status = 'published' THEN
            RAISE EXCEPTION 'Versões publicadas de questões são imutáveis; crie uma nova versão.'
                USING ERRCODE = '55000';
        END IF;
    ELSE
        IF TG_TABLE_NAME = 'option_feedback' THEN
            IF TG_OP <> 'INSERT' THEN old_option := OLD.question_option_id; END IF;
            IF TG_OP <> 'DELETE' THEN new_option := NEW.question_option_id; END IF;
            IF old_option IS NOT NULL THEN
                SELECT question_version_id INTO old_version FROM educa.question_options WHERE id = old_option;
            END IF;
            IF new_option IS NOT NULL THEN
                SELECT question_version_id INTO new_version FROM educa.question_options WHERE id = new_option;
            END IF;
        ELSE
            IF TG_OP <> 'INSERT' THEN old_version := OLD.question_version_id; END IF;
            IF TG_OP <> 'DELETE' THEN new_version := NEW.question_version_id; END IF;
        END IF;

        IF EXISTS (
            SELECT 1 FROM educa.question_versions qv
             WHERE qv.status = 'published'
               AND qv.id IN (old_version, new_version)
        ) THEN
            RAISE EXCEPTION 'O conteúdo de uma questão publicada é imutável; crie uma nova versão.'
                USING ERRCODE = '55000';
        END IF;
    END IF;

    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_question_version_immutable ON educa.question_versions;
CREATE TRIGGER trg_question_version_immutable
    BEFORE UPDATE OR DELETE ON educa.question_versions
    FOR EACH ROW EXECUTE FUNCTION educa.prevent_published_question_version_mutation();

DO $$
DECLARE
    table_name TEXT;
    child_tables TEXT[] := ARRAY[
        'question_options', 'answer_keys', 'option_feedback', 'question_hints', 'question_topics'
    ];
BEGIN
    FOREACH table_name IN ARRAY child_tables LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS trg_%I_immutable ON educa.%I', table_name, table_name);
        EXECUTE format(
            'CREATE TRIGGER trg_%I_immutable BEFORE INSERT OR UPDATE OR DELETE ON educa.%I FOR EACH ROW EXECUTE FUNCTION educa.prevent_published_question_version_mutation()',
            table_name, table_name
        );
    END LOOP;
END;
$$;

CREATE OR REPLACE FUNCTION educa.prevent_assessment_item_change_after_application()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    target_assessment UUID;
    target_institution UUID;
BEGIN
    IF TG_OP = 'DELETE' THEN
        target_assessment := OLD.assessment_id;
        target_institution := OLD.institution_id;
    ELSE
        target_assessment := NEW.assessment_id;
        target_institution := NEW.institution_id;
    END IF;

    IF EXISTS (
        SELECT 1 FROM educa.assessment_applications a
         WHERE a.institution_id = target_institution
           AND a.assessment_id = target_assessment
    ) THEN
        RAISE EXCEPTION 'Itens de avaliação aplicada são imutáveis.'
            USING ERRCODE = '55000';
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_assessment_items_immutable ON educa.assessment_items;
CREATE TRIGGER trg_assessment_items_immutable
    BEFORE INSERT OR UPDATE OR DELETE ON educa.assessment_items
    FOR EACH ROW EXECUTE FUNCTION educa.prevent_assessment_item_change_after_application();

-- Basic views are intentionally based on submitted records; they do not decide
-- pedagogical mastery or compare non-equivalent assessments automatically.
CREATE OR REPLACE VIEW educa.vw_aggregate_question_performance AS
SELECT
    r.institution_id,
    r.application_id,
    r.assessment_item_id,
    r.participants_count,
    r.answered_count,
    r.blank_count,
    r.correct_count,
    r.incorrect_count,
    CASE WHEN r.answered_count > 0
         THEN ROUND((r.correct_count::NUMERIC / r.answered_count) * 100, 2)
         ELSE NULL END AS correct_percentage,
    r.created_at
FROM educa.aggregate_item_results r;

CREATE OR REPLACE VIEW educa.vw_distribution_response_totals AS
SELECT
    d.institution_id,
    d.application_id,
    d.assessment_item_id,
    d.participants_count,
    d.answered_count,
    d.blank_count,
    COALESCE(SUM(o.response_count), 0) AS counted_alternatives
FROM educa.distribution_item_results d
LEFT JOIN educa.option_counts o
       ON o.institution_id = d.institution_id
      AND o.distribution_result_id = d.id
GROUP BY d.institution_id, d.application_id, d.assessment_item_id,
         d.participants_count, d.answered_count, d.blank_count;
