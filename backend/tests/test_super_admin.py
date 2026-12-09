from fastapi.testclient import TestClient

from app.main import app


def _login(client: TestClient, email: str, password: str) -> dict:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_super_admin_make_revoke_delete_permissions():
    with TestClient(app) as client:
        super_login = client.post(
            "/api/auth/login",
            json={"email": "finco@superadmin.in", "password": "SuperAdmin123"},
        )
        assert super_login.status_code == 200
        super_data = super_login.json()
        assert super_data["user"]["role"] == "super_admin"
        super_headers = {"Authorization": f"Bearer {super_data['access_token']}"}

        # Super Admin can perform all standard admin work
        assert client.get("/api/admin/overview", headers=super_headers).status_code == 200
        assert client.get("/api/admin/ml/status", headers=super_headers).status_code == 200
        assert client.get("/api/admin/inquiries", headers=super_headers).status_code == 200
        assert client.get("/api/admin/goal-payments", headers=super_headers).status_code == 200

        # Regular admin cannot make, revoke, or delete admins or users
        admin_headers = _login(client, "admin@finai.local", "admin123")
        user_headers = _login(client, "user@finai.local", "user123")
        users_list = client.get("/api/admin/overview", headers=admin_headers).json()["users"]
        demo_user = next(u for u in users_list if u["email"] == "user@finai.local")

        assert (
            client.post(
                "/api/admin/users",
                headers=admin_headers,
                json={
                    "full_name": "Blocked Admin",
                    "email": "blocked.admin@finco.in",
                    "password": "password123",
                    "role": "admin",
                },
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/admin/users/{demo_user['id']}/role",
                headers=admin_headers,
                json={"role": "admin"},
            ).status_code
            == 403
        )
        assert (
            client.delete(
                f"/api/admin/users/{demo_user['id']}",
                headers=admin_headers,
            ).status_code
            == 403
        )

        # Standard user also gets 403 on admin & super-admin endpoints
        assert client.get("/api/admin/overview", headers=user_headers).status_code == 403

        # Super Admin makes a new Admin and a new User
        mk_admin = client.post(
            "/api/admin/users",
            headers=super_headers,
            json={
                "full_name": "Sub Admin One",
                "email": "subadmin.one@finco.in",
                "password": "Password123",
                "role": "admin",
            },
        )
        assert mk_admin.status_code == 201
        sub_admin_id = mk_admin.json()["user"]["id"]
        assert mk_admin.json()["user"]["role"] == "admin"

        sub_admin_headers = _login(client, "subadmin.one@finco.in", "Password123")
        assert client.get("/api/admin/overview", headers=sub_admin_headers).status_code == 200

        mk_user = client.post(
            "/api/admin/users",
            headers=super_headers,
            json={
                "full_name": "Temp User",
                "email": "temp.user@finco.in",
                "password": "Password123",
                "role": "user",
            },
        )
        assert mk_user.status_code == 201
        temp_user_id = mk_user.json()["user"]["id"]
        assert mk_user.json()["user"]["role"] == "user"

        # Super Admin promotes Temp User -> Admin, then revokes Sub Admin -> User
        prom = client.patch(
            f"/api/admin/users/{temp_user_id}/role",
            headers=super_headers,
            json={"role": "admin"},
        )
        assert prom.status_code == 200
        assert prom.json()["role"] == "admin"

        rev = client.patch(
            f"/api/admin/users/{sub_admin_id}/role",
            headers=super_headers,
            json={"role": "user"},
        )
        assert rev.status_code == 200
        assert rev.json()["role"] == "user"

        # Old sub_admin session is revoked immediately after role change; new login sees admin overview forbidden
        assert client.get("/api/admin/overview", headers=sub_admin_headers).status_code == 401
        revoked_headers = _login(client, "subadmin.one@finco.in", "Password123")
        assert client.get("/api/admin/overview", headers=revoked_headers).status_code == 403

        # Super Admin cannot modify or delete itself
        super_id = super_data["user"]["id"]
        assert (
            client.patch(
                f"/api/admin/users/{super_id}/role",
                headers=super_headers,
                json={"role": "user"},
            ).status_code
            == 400
        )
        assert (
            client.delete(
                f"/api/admin/users/{super_id}",
                headers=super_headers,
            ).status_code
            == 400
        )

        # Super Admin deletes both an Admin (temp_user_id) and a User (sub_admin_id)
        del_admin = client.delete(f"/api/admin/users/{temp_user_id}", headers=super_headers)
        assert del_admin.status_code == 200
        assert del_admin.json()["deleted"] is True

        del_user = client.delete(f"/api/admin/users/{sub_admin_id}", headers=super_headers)
        assert del_user.status_code == 200
        assert del_user.json()["deleted"] is True

        # Deleted accounts can no longer log in
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "temp.user@finco.in", "password": "Password123"},
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "subadmin.one@finco.in", "password": "Password123"},
            ).status_code
            == 401
        )

        # Platform backup export is exclusive to Super Admin
        assert (
            client.get("/api/admin/backup/platform-export", headers=admin_headers).status_code
            == 403
        )
        exp_res = client.get("/api/admin/backup/platform-export", headers=super_headers)
        assert exp_res.status_code == 200
        exp_json = exp_res.json()
        assert exp_json["exported_by"] == "finco@superadmin.in"
        assert "users" in exp_json and "categories" in exp_json
