-- EDUCA PostgreSQL foundation — migration 005
-- Freeze assessment item snapshots and validate grade/question compatibility.

CREATE OR REPLACE FUNCTION educa.capture_assessment_item_snapshot()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    assessment_grade_subject UUID;
    version_grade_subject UUID;
    version_status TEXT;
    version_type TEXT;
    version_difficulty TEXT;
    version_statement TEXT;
    version_explanation TEXT;
    option_data JSONB;
BEGIN
    SELECT grade_subject_id INTO assessment_grade_subject
      FROM educa.assessments
     WHERE institution_id = NEW.institution_id AND id = NEW.assessment_id;

    SELECT grade_subject_id, status, question_type, difficulty, statement, general_explanation
      INTO version_grade_subject, version_status, version_type, version_difficulty,
           version_statement, version_explanation
      FROM educa.question_versions
     WHERE institution_id = NEW.institution_id AND id = NEW.question_version_id;

    IF assessment_grade_subject IS NULL OR version_grade_subject IS NULL THEN
        RAISE EXCEPTION 'Avaliação ou versão de questão inexistente.' USING ERRCODE = '23503';
    END IF;
    IF assessment_grade_subject <> version_grade_subject THEN
        RAISE EXCEPTION 'A questão não pertence à disciplina/série da avaliação.' USING ERRCODE = '23514';
    END IF;
    IF version_status <> 'published' THEN
        RAISE EXCEPTION 'Somente versões publicadas podem entrar em uma avaliação.' USING ERRCODE = '23514';
    END IF;

    SELECT COALESCE(
        jsonb_agg(
            jsonb_build_object('id', o.id, 'label', o.label, 'content', o.content, 'position', o.position)
            ORDER BY o.position
        ), '[]'::jsonb
    ) INTO option_data
      FROM educa.question_options o
     WHERE o.institution_id = NEW.institution_id
       AND o.question_version_id = NEW.question_version_id;

    NEW.question_snapshot := jsonb_build_object(
        'statement', version_statement,
        'question_type', version_type,
        'difficulty', version_difficulty,
        'explanation', version_explanation,
        'options', option_data
    );
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_capture_assessment_item_snapshot ON educa.assessment_items;
CREATE TRIGGER trg_capture_assessment_item_snapshot
    BEFORE INSERT OR UPDATE OF question_version_id, assessment_id ON educa.assessment_items
    FOR EACH ROW EXECUTE FUNCTION educa.capture_assessment_item_snapshot();

CREATE OR REPLACE FUNCTION educa.validate_assessment_application_grade()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    assessment_grade UUID;
    class_grade UUID;
    has_non_objective BOOLEAN;
BEGIN
    SELECT gs.grade_level_id INTO assessment_grade
      FROM educa.assessments a
      JOIN educa.grade_subjects gs
        ON gs.institution_id = a.institution_id AND gs.id = a.grade_subject_id
     WHERE a.institution_id = NEW.institution_id AND a.id = NEW.assessment_id;

    SELECT grade_level_id INTO class_grade
      FROM educa.classes
     WHERE institution_id = NEW.institution_id AND id = NEW.class_id;

    IF assessment_grade IS NULL OR class_grade IS NULL OR assessment_grade <> class_grade THEN
        RAISE EXCEPTION 'A série da avaliação precisa corresponder à série da turma.' USING ERRCODE = '23514';
    END IF;

    IF NEW.result_entry_mode = 'alternative_distribution' THEN
        SELECT EXISTS (
            SELECT 1
              FROM educa.assessment_items ai
              JOIN educa.question_versions qv
                ON qv.institution_id = ai.institution_id AND qv.id = ai.question_version_id
             WHERE ai.institution_id = NEW.institution_id
               AND ai.assessment_id = NEW.assessment_id
               AND qv.question_type NOT IN ('single_choice', 'true_false')
        ) INTO has_non_objective;
        IF has_non_objective THEN
            RAISE EXCEPTION 'Distribuição por alternativa exige avaliação somente com questões objetivas.' USING ERRCODE = '23514';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validate_assessment_application_grade ON educa.assessment_applications;
CREATE TRIGGER trg_validate_assessment_application_grade
    BEFORE INSERT OR UPDATE OF assessment_id, class_id, result_entry_mode ON educa.assessment_applications
    FOR EACH ROW EXECUTE FUNCTION educa.validate_assessment_application_grade();

-- The application layer must still revalidate these conditions before saving.
-- These triggers provide a second integrity boundary inside PostgreSQL.
