from enum import Enum
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator


class ChatMessage(BaseModel):
    role: Literal["system", "user"]
    content: str = Field(min_length=1)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)


class ChatResponse(BaseModel):
    model: str
    content: str


class AIContextCategory(str, Enum):
    public_tournaments = "public_tournaments"
    owned_tournaments = "owned_tournaments"
    registration_management = "registration_management"
    assigned_scorer_matches = "assigned_scorer_matches"
    organization_profiles = "organization_profiles"


class AIContextSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    categories: list[AIContextCategory] = Field(default_factory=list, max_length=5)
    public_tournament_ids: list[StrictInt] = Field(default_factory=list, max_length=4)
    owned_tournament_ids: list[StrictInt] = Field(default_factory=list, max_length=4)
    registration_tournament_ids: list[StrictInt] = Field(default_factory=list, max_length=4)
    assigned_match_ids: list[StrictInt] = Field(default_factory=list, max_length=4)
    organization_ids: list[StrictInt] = Field(default_factory=list, max_length=4)

    @model_validator(mode="after")
    def validate_selection(self):
        if len(set(self.categories)) != len(self.categories):
            raise ValueError("Context categories must be unique")

        id_categories = {
            "public_tournament_ids": AIContextCategory.public_tournaments,
            "owned_tournament_ids": AIContextCategory.owned_tournaments,
            "registration_tournament_ids": AIContextCategory.registration_management,
            "assigned_match_ids": AIContextCategory.assigned_scorer_matches,
            "organization_ids": AIContextCategory.organization_profiles,
        }
        selected = set(self.categories)
        total_ids = 0
        for field_name, category in id_categories.items():
            resource_ids = getattr(self, field_name)
            if any(resource_id < 1 for resource_id in resource_ids):
                raise ValueError("Context resource IDs must be positive")
            if len(set(resource_ids)) != len(resource_ids):
                raise ValueError("Context resource IDs must be unique")
            if resource_ids and category not in selected:
                raise ValueError("Resource IDs require their matching context category")
            total_ids += len(resource_ids)
        if total_ids > 20:
            raise ValueError("Too many context resource IDs")
        return self


class TournamentContext(BaseModel):
    name: str
    sport: str
    format: Literal["knockout", "league"]
    status: Literal[
        "draft",
        "registration_open",
        "registration_closed",
        "in_progress",
        "completed",
    ]
    start_date: str | None
    end_date: str | None
    approved_count: int = Field(ge=0)


class RegistrationContext(TournamentContext):
    pending_count: int | None = Field(default=None, ge=0)


class AssignedMatchContext(BaseModel):
    tournament_name: str
    round: int = Field(ge=1)
    round_name: str
    home_team: str | None
    away_team: str | None
    scheduled_at: str | None
    status: Literal["scheduled", "completed"]
    home_score: int | None
    away_score: int | None


class OrganizationProfileContext(BaseModel):
    name: str
    slug: str
    access_role: Literal["owner", "admin", "manager", "staff"] | None = None


class AIContextBundle(BaseModel):
    public_tournaments: list[TournamentContext] = Field(default_factory=list)
    owned_tournaments: list[TournamentContext] = Field(default_factory=list)
    registration_management: list[RegistrationContext] = Field(default_factory=list)
    assigned_scorer_matches: list[AssignedMatchContext] = Field(default_factory=list)
    organization_profiles: list[OrganizationProfileContext] = Field(default_factory=list)

    def is_empty(self) -> bool:
        return not any(
            (
                self.public_tournaments,
                self.owned_tournaments,
                self.registration_management,
                self.assigned_scorer_matches,
                self.organization_profiles,
            )
        )


class AIProvider(Protocol):
    async def chat(self, request: ChatRequest) -> ChatResponse: ...
