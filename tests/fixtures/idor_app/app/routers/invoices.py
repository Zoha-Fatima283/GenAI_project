from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.deps import CurrentUser, get_db
from app.helpers import is_owner
from app.models import Invoice

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.get("/{invoice_id}")
def read_invoice(invoice_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    invoice = db.query(Invoice).filter(Invoice.id == invoice_id).first()
    if invoice is None:
        raise HTTPException(status_code=404)
    return invoice


@router.get("/mine/{invoice_id}")
def read_my_invoice(invoice_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    invoice = db.get(Invoice, invoice_id)
    if not is_owner(invoice, user):
        raise HTTPException(status_code=403)
    return invoice
