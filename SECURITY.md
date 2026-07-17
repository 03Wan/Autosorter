# Security Policy

## Supported releases

Only the latest published Windows release receives security fixes. macOS and Linux builds are experimental until their platform-specific recovery and packaging tests are available.

## Reporting a vulnerability

Do not include API keys, access tokens, private file contents, or other personal data in an issue. Contact the project maintainer privately and include the affected version, reproduction steps, expected impact, and a minimal sanitized proof of concept.

## Update trust policy

Automatic installation is disabled unless all of the following are configured and valid:

- the manifest and package use HTTPS and a configured trusted hostname;
- the manifest supplies the package SHA-256 digest;
- the package is below the configured size limit;
- Windows Authenticode reports a valid signature whose subject matches `update.signer_subject`.

The application must reject the package before execution if any check fails.
