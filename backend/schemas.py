from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Name = Annotated[str, Field(min_length=1, max_length=100)]
Area = Annotated[float, Field(gt=0, le=1_000_000)]
Season = Literal["Kharif", "Rabi", "Zaid"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Overrides(Input):
    temperature: float | None = Field(None, ge=-30, le=60)
    humidity: float | None = Field(None, ge=0, le=100)
    rainfall: float | None = Field(None, ge=0, le=20_000)
    annual_rainfall: float | None = Field(None, ge=0, le=20_000)
    n: float | None = Field(None, ge=0, le=2000)
    p: float | None = Field(None, ge=0, le=1000)
    k: float | None = Field(None, ge=0, le=3000)
    ph: float | None = Field(None, ge=0, le=14)
    irrigation: float | None = Field(None, ge=0, le=1)
    soil_type: Literal["Sandy", "Loamy", "Silty", "Clayey"] | None = None


class RecommendationRequest(Input):
    state: Name
    district: Name
    area: Area | None = None
    season: Season | None = None
    overrides: Overrides = Field(default_factory=Overrides)


class YieldRequest(RecommendationRequest):
    area: Area
    crop: Annotated[str, Field(max_length=80)] | None = None


class LocationRequest(Input):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
