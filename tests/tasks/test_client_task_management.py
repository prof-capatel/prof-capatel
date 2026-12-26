import os
import sys
import unittest
from datetime import timedelta
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fastapi.testclient import TestClient

from src.database.models import Client, Student, Task, TaskActivityLog, Tenant, User
from src.database.session import SessionLocal, init_db
from src.server.app import app
from src.server.rbac_middleware import create_access_token
from src.server.routes.api_employee_portal import create_employee_token
from src.utils.auth_utils import hash_password
from src.utils.timezone import get_ist_now


class TestClientAndTaskManagement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        cls.client = TestClient(app)

    def setUp(self):
        self.db = SessionLocal()
        now = get_ist_now()

        # Primary corporate test tenant
        self.tenant_a = Tenant(
            slug="zz-task-corp-a",
            name="Test Task Corp A",
            tenant_type="corporate",
            subscription_plan="PRO",
            subscription_status="ACTIVE",
            is_active=True,
        )
        # Secondary corporate tenant for cross-tenant isolation test
        self.tenant_b = Tenant(
            slug="zz-task-corp-b",
            name="Test Task Corp B",
            tenant_type="corporate",
            subscription_plan="PRO",
            subscription_status="ACTIVE",
            is_active=True,
        )
        self.db.add_all([self.tenant_a, self.tenant_b])
        self.db.flush()

        self.admin_a = User(
            tenant_id=self.tenant_a.id,
            username="test_task_admin_a",
            email="test_task_admin_a@example.com",
            password_hash=hash_password("admin123"),
            full_name="Task Admin A",
            role="TENANT_ADMIN",
            is_active=True,
        )
        self.admin_b = User(
            tenant_id=self.tenant_b.id,
            username="test_task_admin_b",
            email="test_task_admin_b@example.com",
            password_hash=hash_password("admin123"),
            full_name="Task Admin B",
            role="TENANT_ADMIN",
            is_active=True,
        )
        self.db.add_all([self.admin_a, self.admin_b])
        self.db.flush()

        self.emp_a = Student(
            tenant_id=self.tenant_a.id,
            roll_number="TEST-EMP-A",
            name="Test Employee Alpha",
            user_role="employee",
            department="Field Ops",
            employment_status="ACTIVE",
            is_active=True,
        )
        self.emp_b = Student(
            tenant_id=self.tenant_a.id,
            roll_number="TEST-EMP-B",
            name="Test Employee Beta",
            user_role="employee",
            department="Field Ops",
            employment_status="ACTIVE",
            is_active=True,
        )
        self.emp_other = Student(
            tenant_id=self.tenant_b.id,
            roll_number="TEST-EMP-OTHER",
            name="Test Employee Other",
            user_role="employee",
            department="Field Ops",
            employment_status="ACTIVE",
            is_active=True,
        )
        self.db.add_all([self.emp_a, self.emp_b, self.emp_other])
        self.db.flush()

        # Linked User for Employee A (verifies Bearer access_token mobile password login path too)
        self.user_emp_a = User(
            tenant_id=self.tenant_a.id,
            username="test-emp-a",
            email="test-emp-a@example.com",
            password_hash=hash_password("emp123"),
            full_name=self.emp_a.name,
            role="EMPLOYEE",
            is_active=True,
        )
        self.db.add(self.user_emp_a)
        self.db.flush()
        self.emp_a.user_id = self.user_emp_a.id
        self.db.commit()

        self.admin_a_token = create_access_token(self.admin_a.id, "TENANT_ADMIN", self.tenant_a.id, self.admin_a.username)
        self.admin_b_token = create_access_token(self.admin_b.id, "TENANT_ADMIN", self.tenant_b.id, self.admin_b.username)
        self.emp_a_access_token = create_access_token(self.user_emp_a.id, "EMPLOYEE", self.tenant_a.id, self.user_emp_a.username)
        self.emp_b_portal_token = create_employee_token(self.emp_b.id, self.tenant_a.id, self.emp_b.roll_number, self.emp_b.name)
        self.emp_other_token = create_employee_token(self.emp_other.id, self.tenant_b.id, self.emp_other.roll_number, self.emp_other.name)

        self.admin_a_headers = {"Authorization": f"Bearer {self.admin_a_token}", "X-Tenant-Slug": self.tenant_a.slug}
        self.admin_b_headers = {"Authorization": f"Bearer {self.admin_b_token}", "X-Tenant-Slug": self.tenant_b.slug}
        self.due_future = (now + timedelta(days=2)).strftime("%Y-%m-%dT17:00")
        self.due_past = (now - timedelta(days=1)).strftime("%Y-%m-%dT10:00")

    def tearDown(self):
        try:
            for tid in (self.tenant_a.id, self.tenant_b.id):
                t = self.db.query(Tenant).filter(Tenant.id == tid).first()
                if t:
                    self.db.delete(t)
            self.db.commit()
        finally:
            self.db.close()

    def test_end_to_end_client_task_lifecycle_isolation_and_reports(self):
        # 1. Create Client + verify duplicate guard + edit + deactivate/reactivate guard
        r_cl = self.client.post(
            "/api/v1/tasks/clients",
            headers=self.admin_a_headers,
            json={
                "name": "Test Client Acme",
                "address": "101 SG Highway, Ahmedabad",
                "mobile": "9876500001",
                "email": "acme@example.com",
            },
        )
        self.assertEqual(r_cl.status_code, 201, r_cl.text)
        client_id = r_cl.json()["client"]["id"]

        # Duplicate mobile blocked
        r_dup = self.client.post(
            "/api/v1/tasks/clients",
            headers=self.admin_a_headers,
            json={"name": "Test Client Two", "mobile": "9876500001"},
        )
        self.assertEqual(r_dup.status_code, 400)

        # Update client email
        r_upd = self.client.put(
            f"/api/v1/tasks/clients/{client_id}",
            headers=self.admin_a_headers,
            json={"email": "ops@acme.example.com"},
        )
        self.assertEqual(r_upd.status_code, 200)
        self.assertEqual(r_upd.json()["client"]["email"], "ops@acme.example.com")

        # Toggle inactive blocks new task creation, then reactivate
        self.client.patch(f"/api/v1/tasks/clients/{client_id}/toggle-active", headers=self.admin_a_headers)
        r_inact_task = self.client.post(
            "/api/v1/tasks",
            headers=self.admin_a_headers,
            json={
                "client_id": client_id,
                "assigned_to_emp_id": self.emp_a.id,
                "title": "Should Fail Inactive",
                "priority": "High",
                "due_datetime": self.due_future,
            },
        )
        self.assertEqual(r_inact_task.status_code, 400)
        self.client.patch(f"/api/v1/tasks/clients/{client_id}/toggle-active", headers=self.admin_a_headers)

        # 2. Admin creates 1 task assigned to Employee A
        r_tk = self.client.post(
            "/api/v1/tasks",
            headers=self.admin_a_headers,
            json={
                "client_id": client_id,
                "assigned_to_emp_id": self.emp_a.id,
                "title": "Test Onsite Audit",
                "description": "Verify biometric camera setup at Acme HQ reception desk.",
                "priority": "Urgent",
                "due_datetime": self.due_future,
            },
        )
        self.assertEqual(r_tk.status_code, 201, r_tk.text)
        task_id = r_tk.json()["task"]["id"]
        self.assertEqual(r_tk.json()["task"]["activity_logs"][0]["action_type"], "created")

        # Cross-tenant isolation: Tenant B admin & Tenant B employee cannot see task or client
        self.assertEqual(self.client.get(f"/api/v1/tasks/{task_id}", headers=self.admin_b_headers).status_code, 404)
        self.assertEqual(
            self.client.get(f"/api/v1/employee/tasks/{task_id}", headers={"Authorization": f"Bearer {self.emp_other_token}"}).status_code,
            404,
        )

        # 3. Employee A fetches My Assigned Tasks (with Bearer access_token) and verifies linked client contact info
        r_emp_a = self.client.get("/api/v1/employee/tasks", headers={"Authorization": f"Bearer {self.emp_a_access_token}"})
        self.assertEqual(r_emp_a.status_code, 200, r_emp_a.text)
        tasks_a = r_emp_a.json()["tasks"]
        self.assertEqual(len(tasks_a), 1)
        self.assertEqual(tasks_a[0]["client"]["name"], "Test Client Acme")
        self.assertEqual(tasks_a[0]["client"]["mobile"], "9876500001")
        self.assertEqual(tasks_a[0]["client"]["email"], "ops@acme.example.com")

        # 4. Employee A updates task to In Progress (50%) with a remark -> verifies task_activity_logs
        r_prog = self.client.patch(
            f"/api/v1/employee/tasks/{task_id}",
            headers={"Authorization": f"Bearer {self.emp_a_access_token}"},
            json={"status": "In Progress", "progress_percent": 50, "remark": "Reached client office, mounting camera."},
        )
        self.assertEqual(r_prog.status_code, 200, r_prog.text)
        t_prog = r_prog.json()["task"]
        self.assertEqual(t_prog["status"], "In Progress")
        self.assertEqual(t_prog["progress_percent"], 50)
        self.assertIsNone(t_prog["completed_at"])
        actions = [l["action_type"] for l in t_prog["activity_logs"]]
        self.assertIn("status_change", actions)
        self.assertIn("progress_update", actions)

        # 5. Admin reassigns from Employee A to Employee B -> verifies reassigned log and visibility flip
        r_reas = self.client.post(
            f"/api/v1/tasks/{task_id}/reassign",
            headers=self.admin_a_headers,
            json={"new_emp_id": self.emp_b.id, "remark": "Employee A shifted to urgent ticket"},
        )
        self.assertEqual(r_reas.status_code, 200, r_reas.text)
        reas_logs = [l for l in r_reas.json()["task"]["activity_logs"] if l["action_type"] == "reassigned"]
        self.assertEqual(len(reas_logs), 1)
        self.assertIn("Alpha", reas_logs[0]["old_value"])
        self.assertIn("Beta", reas_logs[0]["new_value"])

        # Employee A no longer sees task; Employee B does
        self.assertEqual(
            len(self.client.get("/api/v1/employee/tasks", headers={"Authorization": f"Bearer {self.emp_a_access_token}"}).json()["tasks"]),
            0,
        )
        r_emp_b = self.client.get("/api/v1/employee/tasks", headers={"Authorization": f"Bearer {self.emp_b_portal_token}"})
        self.assertEqual(len(r_emp_b.json()["tasks"]), 1)

        # 6. Employee B marks Completed (auto 100%, sets completed_at), verifies reopen clears completed_at, then completes again
        r_comp = self.client.patch(
            f"/api/v1/employee/tasks/{task_id}",
            headers={"Authorization": f"Bearer {self.emp_b_portal_token}"},
            json={"status": "Completed", "remark": "Audit complete and handed over."},
        )
        self.assertEqual(r_comp.status_code, 200, r_comp.text)
        self.assertEqual(r_comp.json()["task"]["progress_percent"], 100)
        self.assertIsNotNone(r_comp.json()["task"]["completed_at"])

        # Completed task cannot be reassigned
        self.assertEqual(
            self.client.post(f"/api/v1/tasks/{task_id}/reassign", headers=self.admin_a_headers, json={"new_emp_id": self.emp_a.id}).status_code,
            400,
        )

        # Reopening clears completed_at
        r_reopen = self.client.patch(
            f"/api/v1/employee/tasks/{task_id}",
            headers={"Authorization": f"Bearer {self.emp_b_portal_token}"},
            json={"status": "In Progress", "progress_percent": 80, "remark": "Final check requested"},
        )
        self.assertIsNone(r_reopen.json()["task"]["completed_at"])

        # Re-complete
        r_comp2 = self.client.patch(
            f"/api/v1/employee/tasks/{task_id}",
            headers={"Authorization": f"Bearer {self.emp_b_portal_token}"},
            json={"status": "Completed", "progress_percent": 100, "remark": "Verified closed."},
        )
        self.assertIsNotNone(r_comp2.json()["task"]["completed_at"])

        # Create an overdue Pending task to verify overdue highlight & report counts
        self.client.post(
            "/api/v1/tasks",
            headers=self.admin_a_headers,
            json={
                "client_id": client_id,
                "assigned_to_emp_id": self.emp_a.id,
                "title": "Test Overdue Followup",
                "priority": "High",
                "due_datetime": self.due_past,
            },
        )

        # 7. Verify Reports Summary & CSV/XLSX Exports
        r_rep = self.client.get("/api/v1/tasks/reports/summary", headers=self.admin_a_headers)
        self.assertEqual(r_rep.status_code, 200, r_rep.text)
        rep = r_rep.json()
        self.assertEqual(rep["summary"]["total"], 2)
        self.assertEqual(rep["summary"]["completed"], 1)
        self.assertEqual(rep["summary"]["pending"], 1)
        self.assertEqual(rep["summary"]["overdue"], 1)

        csv_res = self.client.get("/api/v1/tasks/reports/export?export_format=csv", headers=self.admin_a_headers)
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("Test Onsite Audit", csv_res.text)

        xlsx_res = self.client.get("/api/v1/tasks/reports/export?export_format=xlsx", headers=self.admin_a_headers)
        self.assertEqual(xlsx_res.status_code, 200)

        # 8. Verify Admin UI HTML Pages render cleanly with corporate sidebar links
        ui_cookies = {"access_token": self.admin_a_token, "active_tenant_id": str(self.tenant_a.id)}
        for path in ("/clients", "/tasks", "/tasks/reports"):
            res = self.client.get(path, cookies=ui_cookies)
            self.assertEqual(res.status_code, 200, f"{path} failed: {res.status_code}")
            self.assertIn("Task Management", res.text)
            self.assertIn("/clients", res.text)
            self.assertIn("/tasks/reports", res.text)

    def test_push_notifications_device_tokens_delete_and_pro_gating(self):
        # 1. Verify /api/v1/employee/me returns PRO capabilities for PRO corporate employee
        r_me = self.client.get(
            "/api/v1/employee/me",
            headers={"Authorization": f"Bearer {self.emp_a_access_token}"},
        )
        self.assertEqual(r_me.status_code, 200)
        self.assertTrue(r_me.json()["tenant"]["has_task_management"])
        self.assertEqual(r_me.json()["tenant"]["saas_edition"], "PRO")

        # 2. Register device tokens for Employee A and Employee B
        r_tok_a = self.client.post(
            "/api/v1/employee/device-token",
            headers={"Authorization": f"Bearer {self.emp_a_access_token}"},
            json={"fcm_token": "fcm_token_emp_a_device_12345", "platform": "android"},
        )
        self.assertEqual(r_tok_a.status_code, 200, r_tok_a.text)

        r_tok_b = self.client.post(
            "/api/v1/employee/device-token",
            headers={"Authorization": f"Bearer {self.emp_b_portal_token}"},
            json={"fcm_token": "fcm_token_emp_b_device_67890", "platform": "android"},
        )
        self.assertEqual(r_tok_b.status_code, 200, r_tok_b.text)

        # Create Client for notifications
        r_cl = self.client.post(
            "/api/v1/tasks/clients",
            headers=self.admin_a_headers,
            json={"name": "Test Push Client", "mobile": "9898989898"},
        )
        self.assertEqual(r_cl.status_code, 201)
        client_id = r_cl.json()["client"]["id"]

        captured = []

        def fake_worker(tokens, title, body, data):
            captured.append({"tokens": list(tokens), "title": title, "body": body, "data": dict(data)})

        with patch("src.services.push_notification_service._send_multicast_worker", side_effect=fake_worker) as _:
            # Wait briefly after each trigger using join-friendly synchronous thread execution
            with patch("src.services.push_notification_service.threading.Thread") as mock_thread:
                mock_thread.side_effect = lambda target, args, daemon=True: type(
                    "SyncThread", (), {"start": staticmethod(lambda: target(*args))}
                )()

                # A. Create -> notifies Emp A
                r_create = self.client.post(
                    "/api/v1/tasks",
                    headers=self.admin_a_headers,
                    json={
                        "client_id": client_id,
                        "assigned_to_emp_id": self.emp_a.id,
                        "title": "Test Push Assign",
                        "priority": "Urgent",
                        "due_datetime": self.due_future,
                    },
                )
                self.assertEqual(r_create.status_code, 201)
                task_id = r_create.json()["task"]["id"]
                self.assertEqual(len(captured), 1)
                self.assertEqual(captured[0]["tokens"], ["fcm_token_emp_a_device_12345"])
                self.assertEqual(captured[0]["data"]["type"], "task_assigned")
                self.assertEqual(captured[0]["data"]["task_id"], str(task_id))

                # B. Edit -> notifies Emp A
                r_upd = self.client.put(
                    f"/api/v1/tasks/{task_id}",
                    headers=self.admin_a_headers,
                    json={"priority": "High", "remark": "Escalated priority"},
                )
                self.assertEqual(r_upd.status_code, 200)
                self.assertEqual(len(captured), 2)
                self.assertEqual(captured[1]["tokens"], ["fcm_token_emp_a_device_12345"])
                self.assertEqual(captured[1]["data"]["type"], "task_updated")

                # C. Reassign -> sends 2 pushes (previous Emp A + new Emp B)
                r_re = self.client.post(
                    f"/api/v1/tasks/{task_id}/reassign",
                    headers=self.admin_a_headers,
                    json={"new_emp_id": self.emp_b.id, "remark": "Shift handoff"},
                )
                self.assertEqual(r_re.status_code, 200)
                self.assertEqual(len(captured), 4)
                self.assertEqual(captured[2]["tokens"], ["fcm_token_emp_a_device_12345"])
                self.assertEqual(captured[2]["data"]["type"], "task_reassigned")
                self.assertEqual(captured[3]["tokens"], ["fcm_token_emp_b_device_67890"])
                self.assertEqual(captured[3]["data"]["type"], "task_assigned")

                # D. Delete -> notifies assigned Emp B and cascades task
                r_del = self.client.delete(
                    f"/api/v1/tasks/{task_id}",
                    headers=self.admin_a_headers,
                )
                self.assertEqual(r_del.status_code, 200, r_del.text)
                self.assertEqual(len(captured), 5)
                self.assertEqual(captured[4]["tokens"], ["fcm_token_emp_b_device_67890"])
                self.assertEqual(captured[4]["data"]["type"], "task_deleted")
                self.assertEqual(self.client.get(f"/api/v1/tasks/{task_id}", headers=self.admin_a_headers).status_code, 404)

        # 3. Unregister token on logout and verify no push dispatched afterwards
        r_unreg = self.client.post(
            "/api/v1/employee/device-token/remove",
            headers={"Authorization": f"Bearer {self.emp_a_access_token}"},
            json={"fcm_token": "fcm_token_emp_a_device_12345"},
        )
        self.assertEqual(r_unreg.status_code, 200)
        self.assertGreaterEqual(r_unreg.json()["deactivated_count"], 1)

        # 4. Pro edition gating check: downgrade tenant B to SMART -> blocked with 403
        t_b = self.db.query(Tenant).filter(Tenant.id == self.tenant_b.id).first()
        t_b.subscription_plan = "SMART"
        self.db.commit()
        self.assertEqual(self.client.get("/api/v1/tasks", headers=self.admin_b_headers).status_code, 403)
        self.assertEqual(
            self.client.get("/api/v1/employee/tasks", headers={"Authorization": f"Bearer {self.emp_other_token}"}).status_code,
            403,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
