"""Refresh the API contract from the integrated routes without a DB migration."""
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'apps' / 'api'))
from app.main import app

(root / 'docs' / 'openapi.json').write_text(
    json.dumps(app.openapi(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
)
