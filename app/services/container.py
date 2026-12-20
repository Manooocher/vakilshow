"""The services the bot uses, built once from the encryption key and the upload folder."""

from dataclasses import dataclass

from app.crypto import Cipher
from app.services.cases import Cases
from app.services.customer_cases import CustomerCases
from app.services.documents import DocumentStore
from app.services.inputs import Inputs
from app.services.intake import Intake
from app.services.support import Support
from app.storage import FileStorage


@dataclass(frozen=True)
class AppServices:
    cipher: Cipher
    documents: DocumentStore
    intake: Intake
    inputs: Inputs
    cases: Cases
    customer_cases: CustomerCases
    support: Support


def build_services(cipher: Cipher, upload_storage: FileStorage) -> AppServices:
    documents = DocumentStore(cipher, upload_storage)
    inputs = Inputs(cipher)
    return AppServices(
        cipher=cipher,
        documents=documents,
        intake=Intake(cipher, documents),
        inputs=inputs,
        cases=Cases(cipher, documents),
        customer_cases=CustomerCases(cipher, documents, inputs),
        support=Support(cipher, documents, inputs),
    )
