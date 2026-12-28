# Blackwins QA runner
Follow Blackwins_QA_Runner_Guide.pdf in the parent folder. Work from this qa folder.
The n8n example is inactive. Assign a Header Auth credential before execution.
For optional offline checks in a Python 3.12 virtual environment run
`python -m pip install -r requirements.txt httpx==0.28.1` then `python verify.py`.
These use mocked outcomes and do not verify the live web app.
For Docker use setup.py once and the Compose commands in the guide.
Never share .env or commit evidence. No automatic evidence deletion is configured.
Use the PoC only on the fixed demo site and a trusted private network.
