from fastapi import APIRouter, Depends

from app.deps import get_db

router = APIRouter(prefix="/admin")


@router.delete("/invoices/{invoice_id}")
def delete_invoice(invoice_id: int, db=Depends(get_db)):
    return {"deleted": invoice_id}
