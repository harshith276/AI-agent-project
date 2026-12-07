from pydantic import BaseModel, Field


class ApplianceBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    watts: int = Field(gt=0, le=100000)
    is_active: bool = False


class ApplianceCreate(ApplianceBase):
    pass


class ApplianceResponse(ApplianceBase):
    id: int
    user_id: int

    class Config:
        from_attributes = True
