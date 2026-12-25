"""合成材料和回环 HTTP 验证附件完整性。"""
import hashlib
import json
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import exam_server as es
import test_exam_server as fixtures


class TestAttachmentIntegrity(fixtures._UploadFlowTestCase):
    def setUp(self):
        self.install_tmp_dirs()
        self.addCleanup(self.restore_dirs)
        self.start_server()
        self.addCleanup(self.stop_server)
        self.httpd.cfg.update(cloud_base="http://127.0.0.1:1", p2p_enabled=False)
        self.enterContext(mock.patch.object(es._P2P, "effective_cfg", return_value=None))
        self.att = es.PENDING_DIR / "attachment_08260001.zip"
        self.write_state(stage="enrolled", session_id="s", pending_base="answer")
        (es.PENDING_DIR / "cleaned.jsonl").write_bytes(b"{}\n")
        self.meta = dict(session_id="s", student_id="08260001", session_token="test",
                         cleaned_jsonl="cleaned.jsonl", uploaded=False)
        es.save_meta("answer", self.meta)

    def multi(self):
        self.write_state(stage="enrolled", session_id="s", questions=[{}, {}],
                         slots={"0": {"base": "z"}, "1": {"base": "a"}})
        for i, base in enumerate(["z", "a"]):
            es.save_meta(base, dict(self.meta, slot_index=i))

    def fail_first_send(self):
        self._put_attachment(b"PK-first")
        with mock.patch.object(es, "upload_session", side_effect=es.CloudError("offline")):
            self.assertTrue(self._post_upload()["upload_pending"])

    def test_preview_missing_or_replaced_blocks_all_slots_then_reselect(self):
        self.multi()
        self._put_attachment(b"PK-first")
        revision = self._get_exam_state()["upload_revision"]
        self.att.rename(self.root / "moved.zip")
        with mock.patch.object(es, "upload_session") as send:
            for replacement in (None, b"PK-other"):
                if replacement:
                    self.att.write_bytes(replacement)
                status, result = self._post_upload_error({"upload_revision": revision})
                self.assertEqual(status, 409)
                self.assertIn("重新选择", result["error"])
                send.assert_not_called()
            self._put_attachment(b"PK-other")
            self.assertTrue(self._post_upload()["uploaded"])
            owners = [call.args[1] for call in send.call_args_list if call.args[1]["attachment_name"]]
            self.assertEqual(len(owners), 1)
            self.assertEqual(owners[0]["attachment_sha256"], hashlib.sha256(b"PK-other").hexdigest())

    def test_changed_before_worker_blocks_entire_batch_then_remove(self):
        self.multi()
        self.fail_first_send()
        self.att.write_bytes(b"PK-other")
        with mock.patch.object(es, "_curl_exec") as curl, mock.patch.object(
                es.urllib.request, "urlopen") as http:
            fixtures._scan_pending_uploads()
            curl.assert_not_called()
            http.assert_not_called()
        for base in ("z", "a"):
            self.assertFalse(es.load_meta(base)["upload_confirmed"])
        self.assertEqual(self._get_exam_state()["stage"], "enrolled")
        with urllib.request.urlopen(urllib.request.Request(self.url("/api/attachment"), method="DELETE")):
            pass
        with mock.patch.object(es, "upload_session") as send:
            self.assertTrue(self._post_upload()["uploaded"])
            self.assertEqual(send.call_count, 2)
            self.assertFalse(any(c.args[1]["attachment_name"] for c in send.call_args_list))

    def test_unreadable_manual_retry_keeps_draft(self):
        self.fail_first_send()
        original = Path.open

        def denied(path, *args, **kwargs):
            if path == self.att:
                raise PermissionError()
            return original(path, *args, **kwargs)

        with mock.patch.object(Path, "open", denied), self.assertRaises(urllib.error.HTTPError) as err:
            self._post_retry()
        with err.exception as response:
            self.assertEqual(response.code, 409)
            self.assertIn("重新选择", json.load(response)["error"])
        self.assertFalse(es.load_meta("answer")["uploaded"])
        self.assertEqual((es.PENDING_DIR / "cleaned.jsonl").read_bytes(), b"{}\n")

    def test_legacy_unbound_zip_cannot_send_or_fall_back(self):
        self.att.write_bytes(b"PK-data")
        meta = dict(self.meta, attachment_name="work.zip", upload_confirmed=True)
        es.save_meta("answer", meta)
        with mock.patch.object(es, "lan_http") as lan, mock.patch.object(es, "_curl_exec") as curl:
            for mode in ("cloud", "lan"):
                with self.assertRaises(es._AttachmentError):
                    es.upload_session(dict(self.httpd.cfg, upload_mode=mode), meta)
            fixtures._scan_pending_uploads()
            lan.assert_not_called()
            curl.assert_not_called()
            es._P2P.effective_cfg.assert_not_called()
        self.assertFalse(es.load_meta("answer")["upload_confirmed"])

    def test_both_transports_send_checked_bytes_even_after_replacement(self):
        original = es.build_multipart

        def replace_after_read(fields, files):
            self.att.write_bytes(b"PK-other")
            return original(fields, files)

        for method in ("curl", "urllib"):
            case = fixtures.TestUploadSession()
            case.setUp()
            try:
                self.att = es.PENDING_DIR / "attachment_08260001.zip"
                self.att.write_bytes(b"PK-first")
                case.meta.update(attachment_name="work.zip",
                                 attachment_sha256=hashlib.sha256(b"PK-first").hexdigest())
                with mock.patch.object(es, "_http_transport", return_value=method), \
                        mock.patch.object(es, "build_multipart", replace_after_read):
                    es.upload_session(case._cfg(), case.meta)
                req = case.httpd.requests[0]
                _, files = fixtures._parse_multipart(req["body"], req["content_type"])
                self.assertEqual(files["attachment"], b"PK-first")
            finally:
                case.tearDown()

    def test_project_missing_changed_and_stale_revision(self):
        self.write_state(auth_token="test")
        first = self._put_attachment(b"PK-first")
        self.att.rename(self.root / "moved.zip")
        body = dict(attachment_revision=first["attachment_revision"], repo_url="https://example.org/r")
        with mock.patch.object(es, "cloud_request") as send:
            for action in (lambda: None, lambda: self.att.write_bytes(b"PK-other"),
                           lambda: self._put_attachment(b"PK-other")):
                action()
                req = urllib.request.Request(self.url("/api/submit_project"), data=json.dumps(body).encode())
                with self.assertRaises(urllib.error.HTTPError) as err:
                    urllib.request.urlopen(req)
                with err.exception as response:
                    self.assertEqual(response.code, 409)
            send.assert_not_called()

    def test_partial_upload_allows_repair_of_unreceived_attachment_only(self):
        self.multi()
        self._put_attachment(b"PK-first")
        with mock.patch.object(es, "upload_session", side_effect=[es.CloudError("offline"), None]):
            self.assertTrue(self._post_upload()["upload_pending"])
        self.att.write_bytes(b"PK-other")
        with self.assertRaises(urllib.error.HTTPError) as err:
            self._post_retry()
        with err.exception as response:
            self.assertEqual(response.code, 409)
        self._put_attachment(b"PK-other")
        with mock.patch.object(es, "upload_session") as send:
            self.assertTrue(self._post_upload()["uploaded"])
            send.assert_called_once()
            self.assertEqual(send.call_args.args[1]["attachment_name"], "work.zip")

    def test_missing_local_attachment_after_staging_can_still_reconcile(self):
        meta = dict(self.meta, pending_sync=True, upload_confirmed=True,
                    attachment_name="work.zip", attachment_sha256=hashlib.sha256(b"PK-first").hexdigest())
        es.save_meta("answer", meta)
        row = dict(campaign_id=self.httpd.cfg["campaign_id"], session_id="s",
                   status="draft", received_slots=[])
        with mock.patch.object(es, "cloud_request", return_value=(200, row)), \
                mock.patch.object(es, "build_multipart", side_effect=AssertionError("no repost")):
            with self.assertRaises(es._PendingSync):
                es._upload_one(self.httpd.cfg, "answer", meta)
            self.assertTrue(es._may_retry_upload(es.load_meta("answer")))
            row.update(status="uploaded", received_slots=[-1])
            es._upload_one(self.httpd.cfg, "answer", meta)
        self.assertTrue(es.load_meta("answer")["uploaded"])
        self.assertNotIn("pending_sync", es.load_meta("answer"))
        es._P2P.effective_cfg.assert_not_called()

    def test_multi_question_routes_are_not_mixed(self):
        cfg = dict(self.httpd.cfg, upload_mode="cloud", p2p_enabled=True)
        receipt = json.dumps(dict(session_id="s", campaign_id=cfg["campaign_id"],
                                  status="uploaded", received_slots=[0, 1])).encode()
        with mock.patch.object(es, "_http_transport", return_value="curl"), \
                mock.patch.object(es, "_curl_exe", return_value="curl"), \
                mock.patch.object(es, "_is_cf_fronted", return_value=False), \
                mock.patch.object(es, "_curl_exec", return_value=(200, receipt)) as send, \
                mock.patch.object(es, "upload_session_lan") as lan:
            for slot in (0, 1):
                es.upload_session(cfg, dict(self.meta, slot_index=slot))
            self.assertEqual(send.call_count, 2)
            self.assertIn("X-Submission-Receipt: 1", send.call_args.args[0])
            lan.assert_not_called()
            es._P2P.effective_cfg.assert_not_called()
            cfg["upload_mode"] = "lan"
            for slot in (0, 1):
                es.upload_session(cfg, dict(self.meta, slot_index=slot))
            self.assertEqual(lan.call_count, 2)
            with mock.patch.object(es, "_check_staged_receipt", return_value=False):
                with self.assertRaises(es._PendingSync):
                    es.upload_session(cfg, dict(self.meta, pending_sync=True, slot_index=0))
            self.assertEqual(send.call_count, 2)
            self.assertEqual(lan.call_count, 2)

    def test_p2p_uses_same_bytes_on_fallback(self):
        self.att.write_bytes(b"PK-first")
        meta = dict(self.meta, attachment_name="work.zip",
                    attachment_sha256=hashlib.sha256(b"PK-first").hexdigest())
        es._P2P.effective_cfg.return_value = dict(self.httpd.cfg, lan_receiver_base="http://127.0.0.1:1")

        receipt = json.dumps(dict(session_id="s", campaign_id=self.httpd.cfg["campaign_id"],
                                  status="uploaded", received_slots=[-1])).encode()

        def fail_lan(*args, **kwargs):
            self.att.write_bytes(b"PK-other")
            raise es.CloudError("offline")

        with mock.patch.object(es, "lan_http", side_effect=fail_lan), \
                mock.patch.object(es._P2P, "mark_fallback"), mock.patch.object(es, "_log"), \
                mock.patch.object(es, "_http_transport", return_value="curl"), \
                mock.patch.object(es, "_curl_exe", return_value="curl"), \
                mock.patch.object(es, "_curl_exec", return_value=(200, receipt)) as send:
            es.upload_session(self.httpd.cfg, meta)
            payload = send.call_args.kwargs["input_data"]
            self.assertIn(b"PK-first", payload)
            self.assertNotIn(b"PK-other", payload)
