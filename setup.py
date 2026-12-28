import secrets, os
from pathlib import Path
file=Path('.env')
with file.open('x') as f:
    os.chmod(file,0o600)
    f.write(f'RUNNER_KEY={secrets.token_hex(32)}\nDEMO_PASSWORD=secret_sauce\n')
print('Created .env. Store RUNNER_KEY privately in n8n Header Auth.')
