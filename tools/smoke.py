from fastapi.testclient import TestClient
from app.main import app
import json

with TestClient(app) as c:
    print(json.dumps(c.get("/api/crm/tag-groups").json(), ensure_ascii=False)[:300])
    print("companies total", c.get("/api/crm/companies").json()["total"])
