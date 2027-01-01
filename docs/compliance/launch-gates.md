# Compliance and Production Launch Gates

This repository does not authorize Wanger Exchange to provide regulated services. A global product strategy does not create permission to operate in every country.

## Jurisdiction model

- Every jurisdiction is disabled for production by default.
- Sandbox flags are for feature testing only and are not legal determinations.
- Production enablement requires a separately reviewed, auditable decision supported by local counsel and the relevant regulator-facing process.
- Product availability, marketing, onboarding, custody, fiat rails, and trading may have different legal requirements.

## Required review before any country launch

- identify legal entities and exact services offered;
- obtain jurisdiction-specific legal advice and all required registrations, authorizations, or licences;
- document AML/CFT, sanctions, KYC, transaction monitoring, reporting, and record-retention obligations;
- assess custody, safeguarding, client asset segregation, insolvency treatment, and key management;
- assess consumer disclosures, complaints, conflicts, market abuse, and financial promotions;
- complete privacy, data residency, cross-border transfer, and cybersecurity assessments;
- establish accountable compliance and operational personnel;
- approve incident response, continuity, disaster recovery, reconciliation, and independent assurance.

## Engineering enforcement

The API currently hard-codes production service availability to false. Do not replace this with a UI-only switch or a single environment variable. A future release must implement signed policy decisions, maker-checker approval, immutable audit records, and automated denied-jurisdiction tests.

## No real assets

Until every applicable gate is independently satisfied, do not accept customer deposits, hold customer assets, connect production signing keys, or execute live orders.
