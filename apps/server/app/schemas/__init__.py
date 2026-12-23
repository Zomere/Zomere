"""请求 / 响应数据模型（Pydantic）。

字段命名与前端保持一致：前端用驼峰（studentNo、classId、imageUrls），
这里对外用驼峰，内部用下划线，转换在 schema 层完成。
"""
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


def to_camel(s: str) -> str:
    parts = s.split("_")
    return parts[0] + "".join(p.capitalize() for p in parts[1:])


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


# ───────────────────────── 账号 ─────────────────────────


class RegisterIn(CamelModel):
    student_no: str = Field(min_length=1, max_length=32)
    class_id: str = Field(min_length=1, max_length=64)
    real_name: str = Field(min_length=1, max_length=64)
    nick: str | None = Field(default=None, max_length=32)
    hero_id: str | None = Field(default=None, max_length=16)
    code: str | None = Field(default=None, description="wx.login 的 code；dev 环境可为 mock")

    @field_validator("student_no", "real_name")
    @classmethod
    def strip_text(cls, v: str) -> str:
        return v.strip()


class LoginIn(CamelModel):
    code: str = Field(description="wx.login 返回的 code")
    class_id: str | None = None
    student_no: str | None = None
    real_name: str | None = Field(default=None, description="真实 code 迁移绑定时用于名册校验")


class ProfileOut(CamelModel):
    id: int
    role: str
    student_no: str | None = None
    class_id: str | None = None
    real_name: str | None = None
    nick: str | None = None
    hero_id: str | None = None
    avatar: str | None = None
    motto: str | None = None
    notify_on: bool = True
    dark_mode: bool = False


class LoginOut(CamelModel):
    token: str
    user: ProfileOut


class ProfileUpdateIn(CamelModel):
    nick: str | None = Field(default=None, max_length=32)
    avatar: str | None = None
    motto: str | None = Field(default=None, max_length=255)
    notify_on: bool | None = None
    dark_mode: bool | None = None


class GoalIn(CamelModel):
    goal_text: str | None = None
    self_eval_nodes: list[dict[str, Any]] | None = None


# ───────────────────────── 答题 ─────────────────────────


class QuestionOut(CamelModel):
    """下发题库时的题目结构。

    注意：answer / explain 仅在学生已作答或教师端才下发，
    学生首次作答前不下发答案，避免前端直接看答案。
    """

    q_id: str
    term: str | None = None
    week: int | None = None
    event_id: str | None = None
    npc_id: str | None = None
    npc_name: str | None = None
    topic: str | None = None
    question: str
    options: list[str]
    answer: int | None = None
    explain: str | None = None
    version: int = 1


class QuizBankOut(CamelModel):
    open: bool
    source: str
    version: int = 1
    questions: list[QuestionOut]


class AnswerIn(CamelModel):
    q_id: str = Field(min_length=1, max_length=64)
    picked: int = Field(ge=0, le=10, description="所选选项下标，从 0 开始")
    duration_ms: int | None = Field(default=None, ge=0)

    @field_validator("q_id")
    @classmethod
    def strip(cls, v: str) -> str:
        return v.strip()


class AnswerOut(CamelModel):
    correct: bool
    answer: int
    explain: str | None = None
    tries: int = 1
    first_solved: bool = False
    total_solved: int = 0
    bond_delta: int = 0
    score_delta: float = 0


# ───────────────────────── 名册 ─────────────────────────


class RosterRow(CamelModel):
    student_no: str
    name: str


class RosterImportResult(CamelModel):
    class_id: str
    imported: int
    replaced: bool = True


# ───────────────────────── 作业 ─────────────────────────


class AssignmentOut(CamelModel):
    a_id: str
    title: str
    desc: str | None = None
    term: str | None = None
    type: str = "text"
    status: str
    released_at: str | None = None
    deadline: str | None = None
    word_limit: int | None = None


class SubmitIn(CamelModel):
    text: str | None = None
    image_urls: list[str] | None = None


class SubmissionOut(CamelModel):
    assignment_id: str
    title: str | None = None
    text: str | None = None
    image_urls: list[str] | None = None
    status: str
    review_note: str | None = None
    submitted_at: str | None = None
    deadline: str | None = None
    overdue: bool = False


# ───────────────────────── 成绩 ─────────────────────────


class ScorePart(CamelModel):
    key: str
    label: str
    weight: float
    ratio: float
    got: float
    detail: str


class ScoreOut(CamelModel):
    total: float
    star_score: float
    story_score: float
    hw_score: float
    weights: dict[str, float]
    weight_text: str
    parts: list[ScorePart]
    rule_text: str


# ───────────────────────── 通用 ─────────────────────────


class EventIn(CamelModel):
    type: str = Field(pattern="^(story|quiz|checkin|dialogue|mindful)$")
    ref_id: str | None = None
    term: str | None = None
    week: int | None = None
    extra: dict[str, Any] | None = None


class EventOut(CamelModel):
    bond_delta: int = 0
    score_delta: float = 0