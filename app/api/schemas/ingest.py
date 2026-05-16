from pydantic import BaseModel


class IngestResponse(BaseModel):
    job_id: str
    status: str
    duplicate: bool = False
    message: str = ""
