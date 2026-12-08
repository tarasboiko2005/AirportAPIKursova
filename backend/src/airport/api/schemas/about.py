from pydantic import BaseModel


class AboutOut(BaseModel):
    name: str
    group: str
