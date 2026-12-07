from pydantic import BaseModel, Field

class AutomationBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    threshold_watts: int = Field(gt=0, le=100000)
    target_appliance_id: int
    is_active: bool = True

class AutomationCreate(AutomationBase):
    pass

class AutomationResponse(AutomationBase):
    id: int
    user_id: int

    class Config:
        from_attributes = True
