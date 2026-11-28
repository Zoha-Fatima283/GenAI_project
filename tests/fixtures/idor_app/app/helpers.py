def is_owner(invoice, user) -> bool:
    return invoice is not None and invoice.owner_id == user.id
