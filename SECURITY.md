# Security Policy

This is a public, pre-launch software foundation. Never commit credentials, private keys, customer data, production endpoints, or operational security runbooks.

Do not disclose exploitable vulnerabilities in public issues or pull requests. A private security contact has not yet been configured; until one is published, do not submit sensitive technical details through public GitHub channels.

Minimum controls:
- Keep secrets in a managed secret store or CI secret variables.
- Rotate any accidentally committed credential; deleting a commit is insufficient.
- Require MFA for repository and cloud administrators.
- Protect the default branch and require reviewed pull requests before production use.
- Run dependency, secret, and static analysis scans before release.
- Treat exchange, custody, ledger, and compliance code as security-critical.

No production service is authorized by this repository. Do not test against systems without written authorization.
