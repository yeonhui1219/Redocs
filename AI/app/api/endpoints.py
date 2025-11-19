from fastapi import APIRouter

router = APIRouter()

@router.get("/fastapi")
async def read_fastapi():
    return {"message": "Hello from FastAPI!"}