from app.repositories.institution_repository import get_institution_by_id
from app.schemas.eligibility import EligibilityRuleResult, EligibilityStatus


def _normalize(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip().lower()


def evaluate_eligibility(student: dict, scholarship: dict) -> dict:
    """
    Evaluate a student profile against a scholarship's eligibility criteria.
    Avoids auto-rejecting when required profile fields are missing.
    """
    rule_results: list[dict] = []
    matched_rules: list[str] = []
    failed_rules: list[str] = []
    missing_fields: list[str] = []

    criteria = scholarship.get("eligibility_criteria") or {}

    # 1. Exact/case-insensitive string match rules
    string_rules = [
        ("state", scholarship.get("state") or criteria.get("state"), "state"),
        ("district", criteria.get("district"), "district"),
        ("gender", criteria.get("gender"), "gender"),
        ("category", scholarship.get("category") or criteria.get("category"), "category"),
        (
            "education_level",
            scholarship.get("education_level") or criteria.get("education_level"),
            "education_level",
        ),
        ("course", criteria.get("course"), "course"),
    ]

    for rule_name, expected, student_field in string_rules:
        if not expected or _normalize(expected) in ("all", "any"):
            continue
        actual = student.get(student_field)
        if actual is None or str(actual).strip() == "":
            missing_fields.append(student_field)
            rule_results.append(
                EligibilityRuleResult(
                    rule_name=rule_name,
                    status=EligibilityStatus.MISSING,
                    expected_value=str(expected),
                    actual_value=None,
                    explanation=f"Student profile is missing '{student_field}'.",
                ).model_dump()
            )
        elif _normalize(str(actual)) == _normalize(str(expected)):
            matched_rules.append(rule_name)
            rule_results.append(
                EligibilityRuleResult(
                    rule_name=rule_name,
                    status=EligibilityStatus.MATCHED,
                    expected_value=str(expected),
                    actual_value=str(actual),
                    explanation=f"'{student_field}' matches required '{expected}'.",
                ).model_dump()
            )
        else:
            failed_rules.append(rule_name)
            rule_results.append(
                EligibilityRuleResult(
                    rule_name=rule_name,
                    status=EligibilityStatus.UNMATCHED,
                    expected_value=str(expected),
                    actual_value=str(actual),
                    explanation=f"'{student_field}' is '{actual}', but '{expected}' is required.",
                ).model_dump()
            )

    # 2. Maximum annual family income
    max_income = criteria.get("max_family_income")
    if max_income is not None:
        actual_income = student.get("annual_family_income")
        if actual_income is None:
            missing_fields.append("annual_family_income")
            rule_results.append(
                EligibilityRuleResult(
                    rule_name="max_family_income",
                    status=EligibilityStatus.MISSING,
                    expected_value=f"<= {max_income}",
                    actual_value=None,
                    explanation="Student profile is missing 'annual_family_income'.",
                ).model_dump()
            )
        elif float(actual_income) <= float(max_income):
            matched_rules.append("max_family_income")
            rule_results.append(
                EligibilityRuleResult(
                    rule_name="max_family_income",
                    status=EligibilityStatus.MATCHED,
                    expected_value=f"<= {max_income}",
                    actual_value=str(actual_income),
                    explanation=f"Annual family income {actual_income} is within limit {max_income}.",
                ).model_dump()
            )
        else:
            failed_rules.append("max_family_income")
            rule_results.append(
                EligibilityRuleResult(
                    rule_name="max_family_income",
                    status=EligibilityStatus.UNMATCHED,
                    expected_value=f"<= {max_income}",
                    actual_value=str(actual_income),
                    explanation=f"Annual family income {actual_income} exceeds limit {max_income}.",
                ).model_dump()
            )

    # 3. Minimum academic percentage
    min_percentage = criteria.get("min_percentage")
    if min_percentage is not None:
        actual_pct = student.get("academic_percentage")
        if actual_pct is None:
            missing_fields.append("academic_percentage")
            rule_results.append(
                EligibilityRuleResult(
                    rule_name="min_percentage",
                    status=EligibilityStatus.MISSING,
                    expected_value=f">= {min_percentage}%",
                    actual_value=None,
                    explanation="Student profile is missing 'academic_percentage'.",
                ).model_dump()
            )
        elif float(actual_pct) >= float(min_percentage):
            matched_rules.append("min_percentage")
            rule_results.append(
                EligibilityRuleResult(
                    rule_name="min_percentage",
                    status=EligibilityStatus.MATCHED,
                    expected_value=f">= {min_percentage}%",
                    actual_value=f"{actual_pct}%",
                    explanation=f"Academic percentage {actual_pct}% meets minimum {min_percentage}%.",
                ).model_dump()
            )
        else:
            failed_rules.append("min_percentage")
            rule_results.append(
                EligibilityRuleResult(
                    rule_name="min_percentage",
                    status=EligibilityStatus.UNMATCHED,
                    expected_value=f">= {min_percentage}%",
                    actual_value=f"{actual_pct}%",
                    explanation=f"Academic percentage {actual_pct}% is below minimum {min_percentage}%.",
                ).model_dump()
            )

    # 4. Academic year
    required_year = criteria.get("academic_year")
    if required_year is not None:
        actual_year = student.get("current_year")
        if actual_year is None:
            missing_fields.append("current_year")
            rule_results.append(
                EligibilityRuleResult(
                    rule_name="academic_year",
                    status=EligibilityStatus.MISSING,
                    expected_value=str(required_year),
                    actual_value=None,
                    explanation="Student profile is missing 'current_year'.",
                ).model_dump()
            )
        elif int(actual_year) == int(required_year):
            matched_rules.append("academic_year")
            rule_results.append(
                EligibilityRuleResult(
                    rule_name="academic_year",
                    status=EligibilityStatus.MATCHED,
                    expected_value=str(required_year),
                    actual_value=str(actual_year),
                    explanation=f"Current academic year {actual_year} matches required year {required_year}.",
                ).model_dump()
            )
        else:
            failed_rules.append("academic_year")
            rule_results.append(
                EligibilityRuleResult(
                    rule_name="academic_year",
                    status=EligibilityStatus.UNMATCHED,
                    expected_value=str(required_year),
                    actual_value=str(actual_year),
                    explanation=f"Current academic year {actual_year} does not match required year {required_year}.",
                ).model_dump()
            )

    # 5. Institution type (requires lookup in institutions collection)
    required_inst_type = criteria.get("institution_type")
    if required_inst_type and _normalize(required_inst_type) not in ("all", "any"):
        institution_id = student.get("institution_id")
        institution = get_institution_by_id(institution_id) if institution_id else None
        actual_inst_type = institution.get("institution_type") if institution else None

        if not institution_id or not institution or not actual_inst_type:
            missing_fields.append("institution_type")
            rule_results.append(
                EligibilityRuleResult(
                    rule_name="institution_type",
                    status=EligibilityStatus.MISSING,
                    expected_value=str(required_inst_type),
                    actual_value=None,
                    explanation="Student's institution or institution type is missing.",
                ).model_dump()
            )
        elif _normalize(str(actual_inst_type)) == _normalize(str(required_inst_type)):
            matched_rules.append("institution_type")
            rule_results.append(
                EligibilityRuleResult(
                    rule_name="institution_type",
                    status=EligibilityStatus.MATCHED,
                    expected_value=str(required_inst_type),
                    actual_value=str(actual_inst_type),
                    explanation=f"Institution type '{actual_inst_type}' matches required '{required_inst_type}'.",
                ).model_dump()
            )
        else:
            failed_rules.append("institution_type")
            rule_results.append(
                EligibilityRuleResult(
                    rule_name="institution_type",
                    status=EligibilityStatus.UNMATCHED,
                    expected_value=str(required_inst_type),
                    actual_value=str(actual_inst_type),
                    explanation=f"Institution type is '{actual_inst_type}', but '{required_inst_type}' is required.",
                ).model_dump()
            )

    # Determine overall status
    if failed_rules:
        overall_status = EligibilityStatus.UNMATCHED
        eligible = False
        explanation = f"Student is ineligible because {len(failed_rules)} rule(s) failed: {', '.join(failed_rules)}."
    elif missing_fields:
        overall_status = EligibilityStatus.INCOMPLETE
        eligible = None
        explanation = (
            f"Profile is incomplete. Please provide: {', '.join(missing_fields)}."
        )
    else:
        overall_status = EligibilityStatus.MATCHED
        eligible = True
        explanation = "Student meets all evaluated scholarship eligibility criteria."

    return {
        "scholarship_id": str(scholarship["_id"]),
        "student_id": str(student["_id"]),
        "status": overall_status.value,
        "eligible": eligible,
        "matched_rules": matched_rules,
        "failed_rules": failed_rules,
        "missing_fields": missing_fields,
        "rule_results": rule_results,
        "explanation": explanation,
    }
