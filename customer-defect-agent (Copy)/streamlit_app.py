from __future__ import annotations

from dataclasses import asdict
from typing import Any

import streamlit as st

from app.ai_review_models import (
    AIFieldAssessment,
    AITaskAssessment,
)
from app.clickup.client import (
    ClickUpAPIError,
    ClickUpClient,
)
from app.config import get_settings
from app.models import ReviewedField
from app.services.codex_review_service import (
    AIReviewError,
    review_with_codex,
)
from app.services.selection_service import (
    build_entity_lookup,
    build_task_lookup,
    get_entity_id,
    get_task_custom_id,
    sort_entities,
)
from app.services.task_review_service import (
    review_task,
)


NO_FOLDER_LABEL = (
    "No Folder — Lists directly under Space"
)


st.set_page_config(
    page_title="ClickUp RCA Review Agent",
    page_icon="🔍",
    layout="wide",
)


def build_client() -> ClickUpClient:
    settings = get_settings()

    return ClickUpClient(
        api_token=settings.clickup_api_token,
        timeout=settings.request_timeout,
    )


@st.cache_data(ttl=60)
def load_workspaces() -> list[dict[str, Any]]:
    return build_client().get_workspaces()


@st.cache_data(ttl=60)
def load_spaces(
    workspace_id: str,
) -> list[dict[str, Any]]:
    return build_client().get_spaces(
        workspace_id,
        include_archived=False,
    )


@st.cache_data(ttl=60)
def load_folders(
    space_id: str,
) -> list[dict[str, Any]]:
    return build_client().get_folders(
        space_id,
        include_archived=False,
    )


@st.cache_data(ttl=60)
def load_folder_lists(
    folder_id: str,
) -> list[dict[str, Any]]:
    return build_client().get_folder_lists(
        folder_id,
        include_archived=False,
    )


@st.cache_data(ttl=60)
def load_folderless_lists(
    space_id: str,
) -> list[dict[str, Any]]:
    return build_client().get_folderless_lists(
        space_id,
        include_archived=False,
    )


@st.cache_data(ttl=60)
def load_tasks(
    list_id: str,
) -> list[dict[str, Any]]:
    return build_client().get_tasks(
        list_id,
        include_closed=True,
        include_subtasks=True,
        include_archived=True,
        include_tasks_in_multiple_lists=True,
    )


@st.cache_data(ttl=30)
def load_task(
    task_id: str,
) -> dict[str, Any]:
    return build_client().get_task(
        task_id
    )


def display_reviewed_field(
    title: str,
    field: ReviewedField,
) -> None:
    st.subheader(title)

    if field.value:
        st.write(field.value)

        source_text = (
            field.source
            or "Unknown source"
        )

        if field.source_name:
            source_text += (
                f": {field.source_name}"
            )

        st.caption(
            f"Source: {source_text}"
        )

        if (
            field.documentation_status
            == "possibly_too_brief"
        ):
            st.warning(
                "This value may need more detail."
            )

        elif (
            field.documentation_status
            == "too_vague"
        ):
            st.warning(
                "This value is too vague for "
                "a useful technical review."
            )

    else:
        st.warning("Not provided")


def display_quality_breakdown(
    title: str,
    field: ReviewedField,
) -> None:
    quality = field.quality

    if quality is None:
        return

    with st.expander(
        f"{title} score breakdown"
    ):
        st.write(
            f"**Score:** {quality.score}/"
            f"{quality.maximum_score}"
        )

        st.write(
            f"**Rating:** {quality.rating}"
        )

        for criterion in quality.criteria:
            symbol = (
                "✅"
                if criterion.passed
                else "❌"
            )

            st.write(
                f"{symbol} **{criterion.name}:** "
                f"{criterion.points_awarded}/"
                f"{criterion.maximum_points}"
            )

            st.caption(
                criterion.explanation
            )

        if quality.findings:
            st.write("**Suggestions:**")

            for finding in quality.findings:
                st.write(
                    f"- {finding}"
                )


def format_ai_rating(
    rating: str,
) -> str:
    rating_labels = {
        "excellent": (
            "Excellent Documentation"
        ),
        "good": (
            "Good Documentation"
        ),
        "needs_improvement": (
            "Documentation Needs Improvement"
        ),
        "poor": (
            "Poor Documentation"
        ),
        "missing": (
            "Documentation Missing"
        ),
    }

    return rating_labels.get(
        rating,
        rating.replace(
            "_",
            " ",
        ).title(),
    )


def display_ai_field_assessment(
    title: str,
    assessment: AIFieldAssessment,
) -> None:
    st.subheader(title)

    score_columns = st.columns(2)

    with score_columns[0]:
        st.metric(
            "Codex documentation score",
            f"{assessment.score}/100",
        )

    with score_columns[1]:
        formatted_rating = (
            format_ai_rating(
                assessment.rating
            )
        )

        st.metric(
            "Codex documentation rating",
            formatted_rating,
        )

    st.caption(
        "The score and rating describe the quality "
        "of the ClickUp documentation only. They "
        "do not confirm whether the technical "
        "explanation is correct."
    )

    st.write(
        assessment.summary
    )

    if assessment.strengths:
        st.write("**Strengths**")

        for strength in assessment.strengths:
            st.write(
                f"- {strength}"
            )

    if assessment.weaknesses:
        st.write("**Weaknesses**")

        for weakness in assessment.weaknesses:
            st.write(
                f"- {weakness}"
            )

    if assessment.missing_information:
        st.write(
            "**Missing information and "
            "investigation questions**"
        )

        for item in (
            assessment.missing_information
        ):
            st.write(
                f"- {item}"
            )

    if assessment.suggested_improvement:
        st.write(
            "**Suggested documentation "
            "improvement or template**"
        )

        st.write(
            assessment.suggested_improvement
        )

    validation_status = (
        assessment
        .technical_validation_status
        .replace(
            "_",
            " ",
        )
        .title()
    )

    st.caption(
        "Technical validation status: "
        f"{validation_status}"
    )


def display_ai_task_assessment(
    assessment: AITaskAssessment,
) -> None:
    st.divider()

    st.header(
        "Codex AI documentation review"
    )

    st.info(
        "This AI review uses only the ClickUp data "
        "provided to Codex. It does not yet inspect "
        "repository code, logs, tests, database "
        "records, or runtime evidence."
    )

    st.subheader("Task summary")

    st.write(
        assessment.task_summary
    )

    display_ai_field_assessment(
        "Codex RCA assessment",
        assessment.rca,
    )

    display_ai_field_assessment(
        "Codex Corrective Action assessment",
        assessment.corrective_action,
    )

    display_ai_field_assessment(
        "Codex Preventive Action assessment",
        assessment.preventive_action,
    )

    if (
        assessment
        .cross_field_consistency_findings
    ):
        st.subheader(
            "Cross-field consistency findings"
        )

        for finding in (
            assessment
            .cross_field_consistency_findings
        ):
            st.write(
                f"- {finding}"
            )

    if assessment.unanswered_questions:
        st.subheader(
            "Questions requiring answers"
        )

        for question in (
            assessment.unanswered_questions
        ):
            st.write(
                f"- {question}"
            )

    st.subheader(
        "Overall Codex assessment"
    )

    st.write(
        assessment
        .overall_documentation_assessment
    )

    st.write(
        "**Confidence:**",
        assessment.confidence.title(),
    )

    st.warning(
        assessment.important_limitation
    )


def display_task_review(
    task: dict[str, Any],
) -> None:
    review = review_task(task)

    st.divider()
    st.header("Task review")

    st.subheader(
        review.task_name
    )

    summary_columns = st.columns(3)

    with summary_columns[0]:
        st.metric(
            "Status",
            review.status or "Unknown",
        )

    with summary_columns[1]:
        st.metric(
            "Priority",
            review.priority or "Not set",
        )

    with summary_columns[2]:
        st.metric(
            "Overall documentation score",
            (
                f"{review.overall_quality_score}"
                "/100"
            ),
        )

    st.subheader(
        "RCA, CA, and PA quality scores"
    )

    quality_columns = st.columns(3)

    with quality_columns[0]:
        st.metric(
            "RCA quality",
            (
                f"{review.rca_quality_score}"
                "/100"
            ),
        )

        if (
            review
            .root_cause_analysis
            .quality
        ):
            st.caption(
                review
                .root_cause_analysis
                .quality
                .rating
            )

    with quality_columns[1]:
        st.metric(
            "Corrective Action quality",
            (
                f"{review.corrective_action_quality_score}"
                "/100"
            ),
        )

        if review.corrective_action.quality:
            st.caption(
                review
                .corrective_action
                .quality
                .rating
            )

    with quality_columns[2]:
        st.metric(
            "Preventive Action quality",
            (
                f"{review.preventive_action_quality_score}"
                "/100"
            ),
        )

        if review.preventive_action.quality:
            st.caption(
                review
                .preventive_action
                .quality
                .rating
            )

    st.info(
        "These scores evaluate documentation quality "
        "using the information currently available "
        "in ClickUp. They do not yet confirm technical "
        "correctness. Repository-based validation "
        "will be added later."
    )

    if review.task_url:
        st.link_button(
            "Open task in ClickUp",
            review.task_url,
        )

    st.subheader(
        "Task description"
    )

    if review.description:
        st.markdown(
            review.description
        )
    else:
        st.info(
            "The selected task has no description."
        )

    display_reviewed_field(
        "Root Cause Analysis",
        review.root_cause_analysis,
    )

    display_quality_breakdown(
        "RCA",
        review.root_cause_analysis,
    )

    display_reviewed_field(
        "Corrective Action",
        review.corrective_action,
    )

    display_quality_breakdown(
        "Corrective Action",
        review.corrective_action,
    )

    display_reviewed_field(
        "Preventive Action",
        review.preventive_action,
    )

    display_quality_breakdown(
        "Preventive Action",
        review.preventive_action,
    )

    st.subheader(
        "Review findings"
    )

    if review.findings:
        for finding in review.findings:
            st.write(
                f"- {finding}"
            )
    else:
        st.info(
            "No deterministic review findings "
            "were produced."
        )

    st.info(
        "Technical correctness has not yet been "
        "validated. Repository, test, log, and "
        "runtime evidence will be required for that."
    )

    with st.expander(
        "Show decoded Custom Fields"
    ):
        if review.custom_fields:
            st.json(
                review.custom_fields
            )
        else:
            st.info(
                "No task Custom Fields were returned."
            )

    with st.expander(
        "Show structured review"
    ):
        st.json(
            asdict(review)
        )

    with st.expander(
        "Show raw ClickUp task response"
    ):
        st.json(task)


def clear_review_state() -> None:
    state_keys = [
        "current_selected_task_id",
        "reviewed_task_id",
        "ai_task_id",
        "ai_assessment",
    ]

    for key in state_keys:
        st.session_state.pop(
            key,
            None,
        )


def main() -> None:
    st.title(
        "ClickUp RCA Review Agent"
    )

    st.write(
        "Browse the ClickUp hierarchy and select "
        "a task to review its RCA, Corrective Action, "
        "and Preventive Action."
    )

    if st.button(
        "Refresh ClickUp data"
    ):
        st.cache_data.clear()
        clear_review_state()
        st.rerun()

    try:
        workspaces = sort_entities(
            load_workspaces()
        )

    except (
        ClickUpAPIError,
        RuntimeError,
        ValueError,
    ) as exc:
        st.error(
            str(exc)
        )
        st.stop()

    if not workspaces:
        st.warning(
            "No accessible Workspaces were found."
        )
        st.stop()

    workspace_lookup = (
        build_entity_lookup(
            workspaces
        )
    )

    selected_workspace_label = (
        st.selectbox(
            "1. Select Workspace",
            options=list(
                workspace_lookup.keys()
            ),
            index=None,
            placeholder=(
                "Choose a Workspace"
            ),
        )
    )

    if selected_workspace_label is None:
        st.stop()

    selected_workspace = (
        workspace_lookup[
            selected_workspace_label
        ]
    )

    workspace_id = get_entity_id(
        selected_workspace
    )

    try:
        spaces = sort_entities(
            load_spaces(
                workspace_id
            )
        )

    except ClickUpAPIError as exc:
        st.error(
            str(exc)
        )
        st.stop()

    if not spaces:
        st.warning(
            "The selected Workspace has no "
            "accessible Spaces."
        )
        st.stop()

    space_lookup = build_entity_lookup(
        spaces
    )

    selected_space_label = (
        st.selectbox(
            "2. Select Space",
            options=list(
                space_lookup.keys()
            ),
            index=None,
            placeholder=(
                "Choose a Space"
            ),
        )
    )

    if selected_space_label is None:
        st.stop()

    selected_space = (
        space_lookup[
            selected_space_label
        ]
    )

    space_id = get_entity_id(
        selected_space
    )

    try:
        folders = sort_entities(
            load_folders(
                space_id
            )
        )

        folderless_lists = (
            sort_entities(
                load_folderless_lists(
                    space_id
                )
            )
        )

    except ClickUpAPIError as exc:
        st.error(
            str(exc)
        )
        st.stop()

    folder_lookup = build_entity_lookup(
        folders
    )

    folder_options = list(
        folder_lookup.keys()
    )

    if folderless_lists:
        folder_options.append(
            NO_FOLDER_LABEL
        )

    if not folder_options:
        st.warning(
            "The selected Space has no Folders "
            "and no folderless Lists."
        )
        st.stop()

    selected_folder_label = (
        st.selectbox(
            "3. Select Folder",
            options=folder_options,
            index=None,
            placeholder=(
                "Choose a Folder"
            ),
        )
    )

    if selected_folder_label is None:
        st.stop()

    if (
        selected_folder_label
        == NO_FOLDER_LABEL
    ):
        lists = folderless_lists

    else:
        selected_folder = (
            folder_lookup[
                selected_folder_label
            ]
        )

        folder_id = get_entity_id(
            selected_folder
        )

        try:
            lists = sort_entities(
                load_folder_lists(
                    folder_id
                )
            )

        except ClickUpAPIError as exc:
            st.error(
                str(exc)
            )
            st.stop()

    if not lists:
        st.warning(
            "No Lists exist in the selected location."
        )
        st.stop()

    list_lookup = build_entity_lookup(
        lists
    )

    selected_list_label = (
        st.selectbox(
            "4. Select List",
            options=list(
                list_lookup.keys()
            ),
            index=None,
            placeholder=(
                "Choose a List"
            ),
        )
    )

    if selected_list_label is None:
        st.stop()

    selected_list = (
        list_lookup[
            selected_list_label
        ]
    )

    list_id = get_entity_id(
        selected_list
    )

    try:
        tasks = sort_entities(
            load_tasks(
                list_id
            )
        )

    except ClickUpAPIError as exc:
        st.error(
            str(exc)
        )
        st.stop()

    st.info(
        "Tasks fetched from ClickUp: "
        f"{len(tasks)}"
    )

    if not tasks:
        st.warning(
            "No Tasks exist in the selected List."
        )
        st.stop()

    task_lookup = build_task_lookup(
        tasks
    )

    selected_task_label = (
        st.selectbox(
            "5. Select Task",
            options=list(
                task_lookup.keys()
            ),
            index=None,
            placeholder=(
                "Choose a Task"
            ),
        )
    )

    if selected_task_label is None:
        st.stop()

    selected_task_summary = (
        task_lookup[
            selected_task_label
        ]
    )

    task_id = get_entity_id(
        selected_task_summary
    )

    custom_task_id = (
        get_task_custom_id(
            selected_task_summary
        )
    )

    task_identifier_columns = (
        st.columns(2)
    )

    with task_identifier_columns[0]:
        st.caption(
            "Internal ClickUp ID: "
            f"{task_id}"
        )

    with task_identifier_columns[1]:
        st.caption(
            "Custom task ID: "
            f"{custom_task_id or 'Not available'}"
        )

    selected_task_changed = (
        st.session_state.get(
            "current_selected_task_id"
        )
        != task_id
    )

    if selected_task_changed:
        st.session_state[
            "current_selected_task_id"
        ] = task_id

        st.session_state.pop(
            "reviewed_task_id",
            None,
        )

        st.session_state.pop(
            "ai_task_id",
            None,
        )

        st.session_state.pop(
            "ai_assessment",
            None,
        )

    if st.button(
        "Review selected task",
        type="primary",
    ):
        st.session_state[
            "reviewed_task_id"
        ] = task_id

    task_is_selected_for_review = (
        st.session_state.get(
            "reviewed_task_id"
        )
        == task_id
    )

    if task_is_selected_for_review:
        try:
            full_task = load_task(
                task_id
            )

        except ClickUpAPIError as exc:
            st.error(
                str(exc)
            )
            st.stop()

        deterministic_review = (
            review_task(
                full_task
            )
        )

        display_task_review(
            full_task
        )

        st.divider()

        if st.button(
            "Run Codex AI review",
            type="secondary",
            key=(
                f"codex_review_{task_id}"
            ),
        ):
            try:
                settings = get_settings()

                with st.spinner(
                    "Codex is reviewing "
                    "the ClickUp documentation..."
                ):
                    ai_assessment = (
                        review_with_codex(
                            deterministic_review,
                            settings,
                        )
                    )

            except (
                AIReviewError,
                RuntimeError,
            ) as exc:
                st.error(
                    str(exc)
                )

            else:
                st.session_state[
                    "ai_task_id"
                ] = task_id

                st.session_state[
                    "ai_assessment"
                ] = ai_assessment

                st.success(
                    "Codex AI review completed."
                )

        ai_result_is_available = (
            st.session_state.get(
                "ai_task_id"
            )
            == task_id
            and st.session_state.get(
                "ai_assessment"
            )
            is not None
        )

        if ai_result_is_available:
            display_ai_task_assessment(
                st.session_state[
                    "ai_assessment"
                ]
            )


if __name__ == "__main__":
    main()