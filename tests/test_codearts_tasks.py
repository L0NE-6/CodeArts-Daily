import json
import tempfile
import unittest
from unittest import mock

import codearts_daily as daily


def campaign(over=None):
    item = {
        "id": 1,
        "key": "1",
        "type": "USER_LOGIN",
        "title": "每日签到领1000积分",
        "claimable": True,
        "status": "ELIGIBLE",
        "benefitId": "",
        "amount": 1000,
        "unit": "CREDIT",
        "triggerMode": "MANUAL_CLAIM",
        "triggerEvent": "user.login",
    }
    if over:
        item.update(over)
    return item


def credential():
    return {
        "access_key_id": "AK",
        "secret_access_key": "SK",
        "security_token": "STS",
        "refresh_token": "RT",
        "code_verifier": "v",
        "dpop_jwk": {"d": "x"},
        "expiration": "2099-01-01T00:00:00Z",
        "domain_id": "D1",
        "user_name": "u1",
        "note": "主号",
    }


class CodeArtsTaskCenterTests(unittest.TestCase):
    def test_is_auto_claimable_only_manual_claim_campaigns(self):
        self.assertTrue(daily.is_auto_claimable(campaign()))
        self.assertTrue(daily.is_auto_claimable(campaign({"type": "NEW_USER_REGISTER", "id": 2, "key": "2"})))
        self.assertFalse(daily.is_auto_claimable(campaign({"type": "STUDENT_CERTIFIED", "id": 3, "key": "3"})))
        self.assertFalse(daily.is_auto_claimable(campaign({"type": "INVITE_USER", "id": 4, "key": "4"})))
        self.assertFalse(daily.is_auto_claimable(campaign({"triggerMode": "EVENT_DRIVEN"})))
        self.assertFalse(daily.is_auto_claimable(campaign({"claimable": False})))

    def test_generate_invite_finds_invite_campaign_and_posts(self):
        calls = []

        def fake_welfare(cred, method, path, body=None, extra_headers=None):
            calls.append((method, path, body))
            return {
                "inviteCode": "INV-123",
                "inviteUrl": "https://devcloud.example/invite/INV-123",
                "status": "ACTIVE",
                "valid": True,
                "activationCount": 2,
                "maxActivations": 50,
            }

        with mock.patch.object(daily, "ensure_fresh", side_effect=lambda c: c), \
                mock.patch.object(daily, "fetch_deliveries", return_value=[
                    campaign({"type": "INVITE_USER", "id": 3, "key": "3", "title": "推荐码上有礼"}),
                ]), \
                mock.patch.object(daily, "welfare_request", side_effect=fake_welfare):
            data = daily.generate_invite(credential())

        self.assertEqual("INV-123", data["inviteCode"])
        self.assertEqual("https://devcloud.example/invite/INV-123", data["inviteUrl"])
        self.assertEqual(("POST", daily.INVITE_GENERATE_PATH, {"campaignId": 3}), calls[0])

    def test_generate_invite_without_invite_campaign_raises(self):
        with mock.patch.object(daily, "ensure_fresh", side_effect=lambda c: c), \
                mock.patch.object(daily, "fetch_deliveries", return_value=[campaign()]):
            with self.assertRaisesRegex(RuntimeError, "INVITE_USER"):
                daily.generate_invite(credential())

    def test_do_checkin_claims_all_auto_claimable_and_skips_manual(self):
        claimed = []
        confirmed = []

        def fake_claim(cred, item, key):
            claimed.append(item["type"])
            return "ub-%s" % item["id"]

        def fake_confirm(cred, benefit_id):
            confirmed.append(benefit_id)
            return {}

        campaigns_before = [
            campaign(),
            campaign({"id": 2, "key": "2", "type": "STUDENT_CERTIFIED", "title": "学生认证领4000积分", "amount": 4000}),
            campaign({"id": 3, "key": "3", "type": "INVITE_USER", "title": "推荐码上有礼", "amount": 1000}),
            campaign({"id": 4, "key": "4", "type": "DAILY_CLAIM", "title": "其他可领福利", "amount": 50}),
        ]
        campaigns_after = [
            campaign({"claimable": False, "status": "CONFIRMED"}),
            campaign({"id": 2, "key": "2", "type": "STUDENT_CERTIFIED", "title": "学生认证领4000积分",
                      "claimable": False, "status": "ENTRY", "amount": 4000}),
            campaign({"id": 3, "key": "3", "type": "INVITE_USER", "title": "推荐码上有礼",
                      "claimable": False, "status": "CLAIMED", "amount": 1000}),
            campaign({"id": 4, "key": "4", "type": "DAILY_CLAIM", "title": "其他可领福利",
                      "claimable": False, "status": "CONFIRMED", "amount": 50}),
        ]
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(daily, "LEDGER_FILE", tmp + "/ledger.json"), \
                mock.patch.object(daily, "ensure_fresh", side_effect=lambda c: c), \
                mock.patch.object(daily, "fetch_deliveries", side_effect=[campaigns_before, campaigns_after]), \
                mock.patch.object(daily, "claim_one", side_effect=fake_claim), \
                mock.patch.object(daily, "confirm_one", side_effect=fake_confirm), \
                mock.patch.object(daily.time, "sleep", return_value=None):
            ok, message, _ = daily.do_checkin(credential())

        self.assertTrue(ok)
        self.assertEqual(["USER_LOGIN", "DAILY_CLAIM"], claimed)
        self.assertEqual(["ub-1", "ub-4"], confirmed)
        self.assertIn("每日福利 1000", message)
        self.assertIn("其他福利 50", message)
        self.assertIn("学生认证需人工", message)
        self.assertIn("邀请好友需人工", message)

    def test_do_checkin_does_not_claim_manual_only_even_when_claimable(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(daily, "LEDGER_FILE", tmp + "/ledger.json"), \
                mock.patch.object(daily, "ensure_fresh", side_effect=lambda c: c), \
                mock.patch.object(daily, "fetch_deliveries", return_value=[
                    campaign({"id": 2, "key": "2", "type": "STUDENT_CERTIFIED", "title": "学生认证领4000积分"}),
                    campaign({"id": 3, "key": "3", "type": "INVITE_USER", "title": "推荐码上有礼"}),
                ]), \
                mock.patch.object(daily, "claim_one", side_effect=AssertionError("must not claim manual task")), \
                mock.patch.object(daily, "confirm_one", side_effect=AssertionError("must not confirm manual task")):
            ok, message, _ = daily.do_checkin(credential())
        self.assertFalse(ok)
        self.assertIn("学生认证需人工", message)
        self.assertIn("邀请好友需人工", message)

    def test_confirm_invite_posts_invite_code_in_query(self):
        calls = []

        def fake_welfare(cred, method, path, body=None, extra_headers=None):
            calls.append((method, path, body, extra_headers))
            return {"ok": True}

        with mock.patch.object(daily, "welfare_request", side_effect=fake_welfare):
            data = daily.confirm_invite(credential(), "INV 123")
        self.assertEqual({"ok": True}, data)
        method, path, body, extra_headers = calls[0]
        self.assertEqual("POST", method)
        self.assertEqual("/v1/ops/invite/confirm-by-code?inviteCode=INV%20123", path)
        self.assertIsNone(body)
        self.assertIn("x-snap-traceid", extra_headers)

    def test_confirm_invite_rejects_empty_code(self):
        with self.assertRaisesRegex(RuntimeError, "邀请码"):
            daily.confirm_invite(credential(), "   ")


if __name__ == "__main__":
    unittest.main()
