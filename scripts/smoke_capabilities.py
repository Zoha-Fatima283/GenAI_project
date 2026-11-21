
from securespec.capabilities import extract_capabilities

description = (
    "An endpoint that returns an invoice by its ID "
    "to the logged-in user."
)

accepted, rejected = extract_capabilities(description)

print("Accepted capabilities:", accepted)
print("Rejected capabilities:", rejected)
