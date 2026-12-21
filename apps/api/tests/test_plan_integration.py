"""端到端验证计划路由、当前用户数据隔离和前端任务格式。"""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import tokens
from app.db.models.business import Base, ClassMember, ClassRoom, Course, Mastery, User
from app.db.session import engine_for
from app.main import app
from app.services.integrations import handlers
from app.services.plan_integration import register_plan_handlers


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    url = "sqlite:///" + str(tmp_path / "plan.db")
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("DEMO_MODE", "0")
    monkeypatch.setenv("JWT_SECRET", "local-integration-key-for-plan-test-only")
    get_settings.cache_clear()
    saved = handlers.copy()
    register_plan_handlers()
    engine = engine_for(url)
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            teacher = User(email="teacher@example.org", password_hash="unused", role="teacher")
            student = User(email="student@example.org", password_hash="unused")
            db.add_all([teacher, student])
            db.flush()
            course = Course(owner_id=teacher.id, title="数据结构")
            db.add(course)
            db.flush()
            room = ClassRoom(course_id=course.id, teacher_id=teacher.id,
                             name="一班", join_code="T12345")
            db.add(room)
            db.flush()
            db.add(ClassMember(class_id=room.id, student_id=student.id))
            cid, uid = course.id, student.id
            headers = [{"Authorization": "Bearer " + tokens(user)["access_token"]}
                       for user in (teacher, student)]
            db.commit()
        with TestClient(app, base_url="http://testserver/api/v1/") as client:
            yield client, *headers, cid, uid, engine
    finally:
        handlers.clear()
        handlers.update(saved)
        engine.dispose()
        get_settings.cache_clear()


def _point(client, auth, cid, name):
    response = client.post(f"courses/{cid}/kps", headers=auth, json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _request(cid, days=7, minutes=45):
    return {"course_id": cid, "daily_minutes": minutes,
            "exam_date": (date.today() + timedelta(days=days)).isoformat()}


def test_student_plan_is_personal_and_persistent(workspace):
    client, teacher, student, cid, uid, engine = workspace
    endpoint = f"plans/active?course_id={cid}"
    assert client.get(endpoint, headers=student).json() is None
    base = _point(client, teacher, cid, "递归")
    child = _point(client, teacher, cid, "二叉树遍历")
    _point(client, teacher, cid, "未指定的知识点")
    assert client.post(f"kps/{child}/edges", headers=teacher, json={
        "target_id": base, "type": "depends_on",
    }).status_code == 201
    body = dict(_request(cid), focus_kp_ids=[child])
    response = client.post("plans/generate", headers=student, json=body)
    assert response.status_code == 200, response.text
    plan = response.json()
    assert [task["kp_id"] for task in plan["tasks"]] == [base, child]
    assert "尚未评估" in plan["tasks"][0]["reason"]
    assert client.get(endpoint, headers=student).json() == plan
    assert client.get(endpoint, headers=teacher).json() is None

    path = "plan-tasks/" + plan["tasks"][0]["id"]
    done = {"status": "done"}
    assert client.patch(path, headers=teacher, json=done).status_code == 404
    assert client.patch(path, headers=student, json=done).json()["status"] == "done"
    assert client.get(endpoint, headers=student).json()["progress"]["done"] == 1
    assert client.patch(path, headers=student, json={"status": "todo"}).json()["status"] == "todo"
    with Session(engine) as db:
        db.add(Mastery(user_id=uid, kp_id=base, p_mastery=0.93))
        db.commit()
    new = client.post("plans/generate", headers=student, json=body).json()
    assert new["id"] != plan["id"]
    assert [t["kp_id"] for t in new["tasks"]] == [child]
    assert client.patch(path, headers=student, json=done).status_code == 404
    assert client.delete(f"courses/{cid}", headers=teacher).status_code == 204
    path = "plan-tasks/" + new["tasks"][0]["id"]
    assert client.patch(path, headers=student, json=done).status_code == 404


def test_budget_deadline_validation_and_rollback(workspace):
    client, teacher, _, cid, *_ = workspace

    def create(body):
        return client.post("plans/generate", headers=teacher, json=body)

    assert create(_request(cid)).json()["error"]["code"] == "PLAN_NO_KPS"
    for name in ("数组", "链表", "栈", "堆", "队列"):
        _point(client, teacher, cid, name)
    short = create(_request(cid, days=1, minutes=15)).json()
    assert len(short["tasks"]) == 1 and short["total_minutes"] == 15
    assert short["tasks"][0]["due_date"] == date.today().isoformat()
    plan = create(_request(cid, days=2, minutes=40)).json()
    assert len(plan["tasks"]) == 2 and "时间紧张" in plan["message"]
    assert plan["tasks"][0]["due_date"] < plan["tasks"][1]["due_date"] < plan["exam_date"]
    assert create(_request(cid, days=0)).status_code == 422
    assert client.get(f"plans/active?course_id={cid}", headers=teacher).json() == plan
