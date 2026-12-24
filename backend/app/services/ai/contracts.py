from enum import Enum
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator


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
    assigned_scorer_matches = "assigned_scorer_matches"


class AIContextSelection(BaseModel):
    """Which ArenaHub data goes with a question. The server decides what the caller may see."""

    model_config = ConfigDict(extra="forbid")

    categories: list[AIContextCategory] = Field(default_factory=list, max_length=len(AIContextCategory))
    # One tournament in depth: rules, teams, table, results and upcoming matches.
    tournament_id: StrictInt | None = Field(default=None, ge=1)

    @field_validator("categories")
    @classmethod
    def _unique(cls, value: list[AIContextCategory]) -> list[AIContextCategory]:
        if len(set(value)) != len(value):
            raise ValueError("Context categories must be unique")
        return value

    def is_empty(self) -> bool:
        return not self.categories and self.tournament_id is None


class AIProvider(Protocol):
    async def chat(self, request: ChatRequest) -> ChatResponse: ...
