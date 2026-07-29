from pydantic import BaseModel


class CollaboraSessionOut(BaseModel):
    iframe_src: str
