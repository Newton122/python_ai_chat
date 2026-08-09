from pydantic import BaseModel, Field
from typing import List, Optional


class ReviewAnalysis(BaseModel):
    sentiment: str = Field(..., description="One of: positive, negative, neutral")
    rating: int = Field(..., ge=1, le=5, description="Integer rating 1-5")
    pros: List[str] = Field(default_factory=list)
    cons: List[str] = Field(default_factory=list)
    recommended_action: Optional[str] = None
