from fastapi import Depends, FastAPI

from app.deps import require_admin
from app.middleware import AuditMiddleware
from app.routers import admin, invoices, public

app = FastAPI()
app.add_middleware(AuditMiddleware)
app.include_router(invoices.router)
app.include_router(admin.router, dependencies=[Depends(require_admin)])
app.include_router(public.router)
