"""The services the bot uses, built once from the encryption key and the upload folder."""

from dataclasses import dataclass

from app.config import CoreSettings
from app.crypto import Cipher
from app.services.backups import Backups
from app.services.cases import Cases
from app.services.customer_cases import CustomerCases
from app.services.documents import DocumentStore
from app.services.inputs import Inputs
from app.services.intake import Intake
from app.services.privacy import Privacy, RetentionPolicy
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
    privacy: Privacy
    backups: Backups


def retention_policy(settings: CoreSettings) -> RetentionPolicy:
    return RetentionPolicy(
        draft_days=settings.retention_draft_days,
        finished_days=settings.retention_finished_days,
        ticket_days=settings.retention_ticket_days,
    )


def build_services(
    cipher: Cipher,
    upload_storage: FileStorage,
    policy: RetentionPolicy | None = None,
    *,
    offline_password: str | None = None,
    backups: Backups | None = None,
) -> AppServices:
    documents = DocumentStore(cipher, upload_storage)
    inputs = Inputs(cipher)
    customer_cases = CustomerCases(cipher, documents, inputs)
    return AppServices(
        cipher=cipher,
        documents=documents,
        intake=Intake(cipher, documents),
        inputs=inputs,
        cases=Cases(cipher, documents),
        customer_cases=customer_cases,
        support=Support(cipher, documents, inputs),
        privacy=Privacy(
            cipher,
            documents,
            upload_storage,
            customer_cases,
            policy or RetentionPolicy(),
            offline_password=offline_password,
        ),
        backups=backups or Backups(configured=False, keep_days=None, alert_hours=26),
    )


def backup_view(settings: CoreSettings) -> Backups:
    return Backups(
        configured=settings.backup_public_key is not None,
        keep_days=settings.backup_retention_days,
        alert_hours=settings.backup_alert_hours,
    )
