# Zimmero for Home Assistant

Keep this public repository independent of private services. Use only the documented
Automation API and synthetic test data. Never include credentials, real customer
data, private documentation or server code.

* Keep one config entry per property and one coordinator per entry.
* Preserve device and entity identifiers across renames and reauthentication.
* Change translations in English and German together.
* Treat an unavailable or incomplete response as an error. Never infer vacancy.
* Keep the API contract, examples, blueprint and tests in sync.
* Follow the Home Assistant developer documentation and HACS integration rules.
* Install requirements-test.txt in a virtual environment. Run python -m pytest,
  ruff check and ruff format --check before submitting changes.
* Update CHANGELOG.md for user-visible changes. Releases require explicit approval.
