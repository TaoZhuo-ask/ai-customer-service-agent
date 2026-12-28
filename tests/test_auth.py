import auth


def test_password_hash_and_verify():
    stored = auth.hash_password("demo1234")
    assert stored != "demo1234"
    assert stored.startswith("pbkdf2_sha256$")
    assert auth.verify_password("demo1234", stored)
    assert not auth.verify_password("wrong-password", stored)
    assert not auth.verify_password("demo1234", "garbage")


def test_register_login_me_chat_and_logout(temp_db, monkeypatch):
    import main
    from fastapi.testclient import TestClient

    captured = {}

    def fake_chat(session_id, message, user_id):
        captured["args"] = (session_id, message, user_id)
        return "fake reply"

    monkeypatch.setattr(main, "agent_chat", fake_chat)
    client = TestClient(main.app)

    # 未登录访问 /chat 应返回 401
    resp = client.post("/chat", json={"session_id": "s1", "message": "你好"})
    assert resp.status_code == 401

    # 注册并自动登录
    resp = client.post("/register", json={"username": "carol", "password": "secret1"})
    assert resp.status_code == 200
    body = resp.json()
    token = body["token"]
    headers = {"Authorization": "Bearer " + token}
    assert body["username"] == "carol"

    # 重复注册失败
    resp = client.post("/register", json={"username": "carol", "password": "secret1"})
    assert resp.status_code == 409

    # /me 能识别当前用户
    resp = client.get("/me", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["username"] == "carol"
    user_id = resp.json()["user_id"]

    # /chat 把认证后的 user_id 传给 agent
    resp = client.post(
        "/chat",
        headers=headers,
        json={"session_id": "s1", "message": "你好"},
    )
    assert resp.status_code == 200
    assert resp.json()["reply"] == "fake reply"
    assert captured["args"] == ("s1", "你好", user_id)

    # 错误密码 401，演示账号可正常登录
    assert client.post("/login", json={"username": "alice", "password": "wrongpass"}).status_code == 401
    resp = client.post("/login", json={"username": "alice", "password": "demo1234"})
    assert resp.status_code == 200
    assert resp.json()["username"] == "alice"

    # 退出后 token 失效
    resp = client.post("/logout", headers=headers)
    assert resp.status_code == 200
    assert client.get("/me", headers=headers).status_code == 401
