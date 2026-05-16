from datetime import datetime

from pydantic import BaseModel


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    retry_count: int
    error_message: str | None = None
    error_type: str | None = None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
