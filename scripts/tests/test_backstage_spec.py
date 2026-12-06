# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Tests for Backstage chapter validator, frame/keyboard routes, lifecycle refusals, Print/Export and Account/Options."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import backstage_spec as bs
import shell_layout as sl
import statusbar_spec as sb


class BackstageValidatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.spec_text = bs.SPEC_PATH.read_text(encoding="utf-8")
        self.chrome = json.loads(bs.CHROME_PATH.read_text(encoding="utf-8"))
        self.backstage = json.loads(bs.BACKSTAGE_PATH.read_text(encoding="utf-8"))
        self.states = json.loads(bs.BACKSTAGE_STATES_PATH.read_text(encoding="utf-8"))
        self.options = json.loads(bs.OPTIONS_PATH.read_text(encoding="utf-8"))
        self.tokens = json.loads(bs.TOKENS_PATH.read_text(encoding="utf-8"))

    def test_committed_spec_passes_validator_and_cli(self) -> None:
        self.assertEqual(
            bs.validate_backstage_spec(
                self.spec_text, self.chrome, self.backstage, self.states, self.options, self.tokens
            ),
            [],
        )
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "check-backstage-spec.py")],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_negative_doc_mutations_fail_validation(self) -> None:
        # 1. Removing a page subsection (### Export) fails.
        no_export = self.spec_text.replace("### Export", "### Removed")
        probs = bs.validate_backstage_spec(no_export, self.chrome, self.backstage, self.states, self.options, self.tokens)
        self.assertTrue(any("### Export" in p for p in probs), probs)

        # 2. Removing a child action (delete-all-unsaved-documents) fails.
        no_delete = self.spec_text.replace("delete-all-unsaved-documents", "removed-action")
        probs2 = bs.validate_backstage_spec(no_delete, self.chrome, self.backstage, self.states, self.options, self.tokens)
        self.assertTrue(any("delete-all-unsaved-documents" in p for p in probs2), probs2)

        # 3. Removing a state override (alert-protected-view) fails.
        no_pv = self.spec_text.replace("alert-protected-view", "removed-override")
        probs3 = bs.validate_backstage_spec(no_pv, self.chrome, self.backstage, self.states, self.options, self.tokens)
        self.assertTrue(any("alert-protected-view" in p for p in probs3), probs3)

        # 4. Removing an Options category (word.options.trust-center) fails.
        no_tc = self.spec_text.replace("`word.options.trust-center`", "`word.options.removed`")
        probs4 = bs.validate_backstage_spec(no_tc, self.chrome, self.backstage, self.states, self.options, self.tokens)
        self.assertTrue(any("word.options.trust-center" in p for p in probs4), probs4)

        # 5. Removing printer-properties or passing empty-dict inventory records fails.
        no_pp = self.spec_text.replace("printer-properties", "removed-prop")
        probs5 = bs.validate_backstage_spec(no_pp, self.chrome, self.backstage, self.states, self.options, self.tokens)
        self.assertTrue(any("printer-properties" in p for p in probs5), probs5)
        empty_bs = [{} for _ in range(295)]
        empty_st = [{} for _ in range(1363)]
        probs6 = bs.validate_backstage_spec(self.spec_text, self.chrome, empty_bs, empty_st, self.options, self.tokens)
        self.assertTrue(any("295 valid mapped records" in p for p in probs6), probs6)
        self.assertTrue(any("1363 valid mapped records" in p for p in probs6), probs6)

        # 6. Same-category renamed setting (orphan), same-category duplicate hiding a missing setting,
        #    CLI --options on a mutated on-disk file, prefix-colliding state, and unmapped backstage record all fail.
        bad_same_cat = [dict(r) for r in self.options]
        setting_indices = [i for i, r in enumerate(bad_same_cat) if r.get("kind") == "setting"]
        bad_same_cat[setting_indices[0]]["id"] = bad_same_cat[setting_indices[0]]["id"].rsplit(".", 1)[0] + ".orphan"
        probs_orphan = bs.validate_backstage_spec(
            self.spec_text, self.chrome, self.backstage, self.states, bad_same_cat, self.tokens
        )
        self.assertTrue(any("unmapped setting" in p for p in probs_orphan), probs_orphan)

        bad_dup = [dict(r) for r in self.options]
        bad_dup[setting_indices[1]]["id"] = bad_dup[setting_indices[0]]["id"]
        probs_dup = bs.validate_backstage_spec(
            self.spec_text, self.chrome, self.backstage, self.states, bad_dup, self.tokens
        )
        self.assertTrue(any("duplicate setting id" in p for p in probs_dup), probs_dup)
        self.assertTrue(any("missing 1 pinned setting" in p for p in probs_dup), probs_dup)

        # Replacing the word.options dialog root (a non-setting record) with {} MUST fail validation.
        bad_root = [{} if r.get("id") == "word.options" else dict(r) for r in self.options]
        probs_root = bs.validate_backstage_spec(
            self.spec_text, self.chrome, self.backstage, self.states, bad_root, self.tokens
        )
        self.assertTrue(any("malformed record" in p for p in probs_root), probs_root)
        self.assertTrue(any("word.options" in p and "missing 1 manifest record" in p for p in probs_root), probs_root)

        with tempfile.TemporaryDirectory() as tmp:
            mut_opts = Path(tmp) / "options.json"
            mut_opts.write_text(json.dumps(bad_same_cat), encoding="utf-8")
            cli_fail = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "check-backstage-spec.py"), "--options", str(mut_opts)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(cli_fail.returncode, 1, cli_fail.stdout + cli_fail.stderr)
            self.assertIn("unmapped setting", cli_fail.stdout)

        bad_prefix_state = [dict(r) for r in self.states]
        for r in bad_prefix_state:
            if r.get("captureState") == "read-only-recommended":
                r["captureState"] = "read-only"
                break
        probs_prefix = bs.validate_backstage_spec(
            self.spec_text, self.chrome, self.backstage, bad_prefix_state, self.options, self.tokens
        )
        self.assertTrue(any("unmapped state" in p for p in probs_prefix), probs_prefix)

        # Renaming a state record within the same state prefix (saved.home -> saved.home.orphan) MUST fail validation.
        bad_state_orphan = [
            {**r, "id": "word.backstage.states.saved.home.orphan"} if r.get("id") == "word.backstage.states.saved.home" else dict(r)
            for r in self.states
        ]
        probs_st_orphan = bs.validate_backstage_spec(
            self.spec_text, self.chrome, self.backstage, bad_state_orphan, self.options, self.tokens
        )
        self.assertTrue(any("unmapped or mismatched record" in p for p in probs_st_orphan), probs_st_orphan)
        self.assertTrue(any("word.backstage.states.saved.home" in p and "missing 1 manifest record" in p for p in probs_st_orphan), probs_st_orphan)

        bad_bs = [dict(r) for r in self.backstage]
        bad_bs[0]["id"] = "word.backstage.unmapped.foo"
        probs9 = bs.validate_backstage_spec(self.spec_text, self.chrome, bad_bs, self.states, self.options, self.tokens)
        self.assertTrue(any("unmapped record" in p for p in probs9), probs9)

        # 7. Removing only the persisted-store preservation clause OR only the restart read-back clause (keeping staging buffer) fails.
        no_preserve = self.spec_text.replace("preserves the previously persisted store intact", "clears store")
        probs_pres = bs.validate_backstage_spec(no_preserve, self.chrome, self.backstage, self.states, self.options, self.tokens)
        self.assertTrue(any("preserves the previously persisted store intact" in p for p in probs_pres), probs_pres)

        no_reload = self.spec_text.replace("reads back the same saved choice for all five theme values", "uses default")
        probs_rel = bs.validate_backstage_spec(no_reload, self.chrome, self.backstage, self.states, self.options, self.tokens)
        self.assertTrue(any("reads back the same saved choice for all five theme values" in p for p in probs_rel), probs_rel)

        no_rec = self.spec_text.replace("explicit destructive confirmation", "removed confirmation")
        probs11 = bs.validate_backstage_spec(no_rec, self.chrome, self.backstage, self.states, self.options, self.tokens)
        self.assertTrue(any("explicit destructive confirmation" in p for p in probs11), probs11)


class BackstageFrameAndNavigationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tokens = json.loads(bs.TOKENS_PATH.read_text(encoding="utf-8"))

    def test_frame_geometry_and_narrow_collapse_keeps_options_reachable(self) -> None:
        fhd = bs.compute_backstage_frame(1920, 1032, tokens_data=self.tokens)
        self.assertFalse(fhd["navCollapsed"])
        self.assertEqual(fhd["titlebar"].width, 939)
        self.assertEqual(fhd["navBar"].width, 160)
        self.assertEqual(fhd["contentPane"].width, 1760)
        self.assertEqual(fhd["back"].height, 45)
        self.assertEqual(fhd["navItems"]["word.backstage.options"].y, 976)

        narrow = bs.compute_backstage_frame(600, 500, tokens_data=self.tokens)
        self.assertTrue(narrow["navCollapsed"])
        self.assertTrue(narrow["navScrollable"])
        self.assertEqual(narrow["navBar"].width, 48)
        self.assertEqual(narrow["contentPane"].width, 552)
        scrolled = bs.scroll_nav_to_item(narrow, "word.backstage.options")
        self.assertTrue(scrolled["reachable"])
        self.assertGreater(scrolled["scrollY"], 0)
        self.assertGreaterEqual(scrolled["hitRect"].y, narrow["navBar"].y)
        self.assertLessEqual(scrolled["hitRect"].y + scrolled["hitRect"].height, narrow["navBar"].y + narrow["navBar"].height)

    def test_keyboard_routes_keytips_nested_esc_and_shortcuts(self) -> None:
        nav = bs.BackstageNavigator()
        nav.focus = "document.paragraph.3"
        nav.open_backstage(trigger="shell.tabrow.file", page="word.backstage.home")
        self.assertTrue(nav.is_open)
        self.assertEqual(nav.active_page, "word.backstage.home")

        # Every page KeyTip switches or invokes; T opens Options modal; Esc restores focus step by step.
        for _, kt in bs.NAV_ORDER:
            if kt in ("T", "C", "S"):
                continue
            ok, target = nav.press_keytip(kt)
            self.assertTrue(ok, kt)
            self.assertEqual(nav.active_page, target)

        ok, target = nav.press_keytip("T")
        self.assertTrue(ok)
        self.assertEqual(target, "word.options")
        self.assertEqual(nav.focus, "word.options")

        # Nested Esc closes Options modal and returns focus to Backstage Options trigger, NOT document.
        self.assertEqual(nav.press_escape(), "closed-modal:focus=word.backstage.options")
        self.assertTrue(nav.is_open)
        # Second Esc closes Backstage and restores focus to originating control.
        self.assertEqual(nav.press_escape(), "closed-backstage:focus=document.paragraph.3")
        self.assertFalse(nav.is_open)
        self.assertEqual(nav.focus, "document.paragraph.3")

        # Captured shortcuts route deterministically and Ctrl+K keeps word.command.hyperlink.
        self.assertEqual(nav.handle_shortcut("Alt+F"), "word.backstage.home")
        # Switching Backstage pages via Ctrl+P while already open MUST NOT overwrite originating_focus.
        self.assertEqual(nav.handle_shortcut("Ctrl+P"), "word.backstage.print")
        self.assertEqual(nav.press_escape(), "closed-backstage:focus=document.paragraph.3")
        self.assertEqual(nav.focus, "document.paragraph.3")
        self.assertEqual(nav.handle_shortcut("Alt+F"), "word.backstage.home")
        self.assertEqual(nav.activate_back(), "document.paragraph.3")
        self.assertEqual(nav.handle_shortcut("Ctrl+O"), "word.backstage.open")
        self.assertEqual(nav.handle_shortcut("Ctrl+F12"), "os.file-picker")
        nav.press_escape()
        self.assertEqual(nav.handle_shortcut("Ctrl+N"), "new-blank-document")
        self.assertEqual(nav.handle_shortcut("Ctrl+S"), "word.backstage.save")
        self.assertEqual(nav.handle_shortcut("F12"), "word.dialogs.save-as")
        nav.press_escape()
        self.assertEqual(nav.handle_shortcut("Ctrl+P"), "word.backstage.print")
        self.assertEqual(nav.handle_shortcut("Ctrl+W"), "word.backstage.close")
        self.assertEqual(nav.handle_shortcut("Ctrl+K"), "word.command.hyperlink")

        # Alt+Q uses the same live availability/refusal predicate as Backstage.
        doc = bs.DocumentLifecycleModel(path="C:/docs/a.docx", state="protected-view")
        flyout = nav.search_backstage_action(
            "word.backstage.export",
            "Export",
            lambda: (False, "Export is disabled in Protected View.") if doc.state == "protected-view" else (True, ""),
        )
        self.assertFalse(flyout.activate_selected())
        self.assertEqual(flyout.executed, [])


class HomeNewOpenTests(unittest.TestCase):
    def test_recent_pinned_search_templates_remote_retry_and_reload_persistence(self) -> None:
        # First-time empty state.
        empty = bs.HomeNewOpenModel([])
        self.assertEqual(empty.list_entries()["state"], "empty")

        entries = [
            bs.RecentEntry("C:/docs/zeta.docx", "Zeta Plan", 100),
            bs.RecentEntry("C:/docs/alpha.docx", "Alpha Notes", 200, favorite=True),
            bs.RecentEntry("C:/docs/missing.docx", "Missing Draft", 150, exists_on_disk=False),
            bs.RecentEntry("https://cloud/shared.docx", "Shared Spec", 300, shared=True),
        ]
        model = bs.HomeNewOpenModel(entries, online_available=False)

        # Offline template fallback + retry.
        tpl_off = model.list_templates()
        self.assertIn("Blank Document", tpl_off["templates"])
        self.assertTrue(tpl_off["offlineBanner"])
        self.assertTrue(tpl_off["canRetry"])
        self.assertTrue(model.create_from_template("Blank Document")[0])

        # Shared with Me fails offline with retry, then retry_remote returns shared documents directly.
        self.assertEqual(model.list_entries(tab="shared-with-me")["state"], "remote-failed")
        retried = model.retry_remote(now_online=True)
        self.assertIn("items", retried)
        self.assertEqual(len(retried["items"]), 1)
        self.assertIn("Annual Report", model.list_templates()["templates"])

        # Pin Zeta -> appears first even when sorted by date-modified or name.
        model.toggle_pin("C:/docs/zeta.docx")
        listed = model.list_entries()["items"]
        self.assertEqual(listed[0].path, "C:/docs/zeta.docx")
        model.sort_by = "name"
        model.sort_ascending = True
        self.assertEqual(model.list_entries()["items"][0].path, "C:/docs/zeta.docx")

        # Search match and no-match states.
        self.assertEqual(len(model.list_entries(query="alpha")["items"]), 1)
        self.assertEqual(model.list_entries(query="nonexistent")["state"], "no-match")

        # Open file location and missing-file refusal.
        ok, loc = model.open_file_location("C:/docs/alpha.docx")
        self.assertTrue(ok)
        self.assertIn("docs", loc)
        ok_miss, msg_miss = model.open_file_location("C:/docs/missing.docx")
        self.assertFalse(ok_miss)
        self.assertIn("moved or deleted", msg_miss)
        self.assertFalse(model.activate_entry("C:/docs/missing.docx")[0])

        # Browse OS picker cancellation leaves active_document unchanged.
        before_doc = model.active_document
        self.assertEqual(model.browse_os_picker(None), (False, "cancelled"))
        self.assertEqual(model.active_document, before_doc)
        self.assertTrue(model.browse_os_picker("C:/docs/picked.docx")[0])

        # Remove from list and persist across reload without deleting underlying files.
        self.assertTrue(model.remove_from_list("C:/docs/missing.docx"))
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "mru.json"
            model.save(store)
            reloaded = bs.HomeNewOpenModel.load(store)
            paths = [e.path for e in reloaded.entries]
            self.assertNotIn("C:/docs/missing.docx", paths)
            self.assertTrue(next(e for e in reloaded.entries if e.path == "C:/docs/zeta.docx").pinned)


class DocumentLifecycleTests(unittest.TestCase):
    def test_close_waits_for_confirmed_save_and_save_as_updates_path_only_on_success(self) -> None:
        doc = bs.DocumentLifecycleModel(path="C:/docs/report.docx", dirty=True, state="saved")
        # Prompt choices returned when dirty.
        prompt = doc.close()
        self.assertFalse(prompt["closed"])
        self.assertEqual(prompt["choices"], ("Save", "Don't Save", "Cancel"))
        # Cancel aborts close.
        self.assertFalse(doc.close(prompt_choice="Cancel")["closed"])
        self.assertTrue(doc.is_open)
        # Disk full on Save keeps doc open and dirty and preserves previous file.
        failed = doc.close(prompt_choice="Save", save_write_error="disk full")
        self.assertFalse(failed["closed"])
        self.assertTrue(doc.is_open)
        self.assertTrue(doc.dirty)
        self.assertEqual(doc.saved_files["C:/docs/report.docx"]["content"], "previous-content")
        # Retry succeeds and closes.
        ok_close = doc.close(prompt_choice="Save")
        self.assertTrue(ok_close["closed"])
        self.assertFalse(doc.is_open)
        self.assertFalse(doc.dirty)

        # Unsaved doc + cancelled Save As keeps doc open and dirty.
        unsaved = bs.DocumentLifecycleModel(path=None, dirty=True, state="unsaved")
        res = unsaved.close(prompt_choice="Save", save_as_cancelled=True)
        self.assertFalse(res["closed"])
        self.assertTrue(unsaved.is_open)
        self.assertTrue(unsaved.dirty)
        self.assertIsNone(unsaved.path)

        # Save As failure keeps original path unchanged; success updates path.
        doc2 = bs.DocumentLifecycleModel(path="/Documents/Reports/old.docx", dirty=True, state="saved")
        fail_sa = doc2.save_as("new-report", fmt=".docx", write_error="locked file")
        self.assertFalse(fail_sa["ok"])
        self.assertEqual(doc2.path, "/Documents/Reports/old.docx")
        self.assertTrue(doc2.dirty)
        # Name conflict prompts; format-loss warns for .txt; uncaptured format .xyz refused; distinct format_id preserved.
        doc2.saved_files["/Documents/Reports/existing.docx"] = {"format": ".docx", "content": "keep"}
        self.assertEqual(doc2.save_as("existing", fmt=".docx")["reason"], "name-conflict")
        self.assertFalse(doc2.save_as("bad", fmt=".xyz")["ok"])
        strict = doc2.save_as("strict-doc", format_id="strict-open-xml-document-docx")
        self.assertTrue(strict["ok"])
        self.assertEqual(strict["formatId"], "strict-open-xml-document-docx")
        self.assertEqual(doc2.save_as("plain", fmt=".txt", format_loss_confirmed=False)["reason"], "format-loss-warning")
        ok_sa = doc2.save_as("plain", fmt=".txt", format_loss_confirmed=True)
        self.assertTrue(ok_sa["ok"])
        self.assertEqual(doc2.path, "/Documents/Reports/plain.txt")
        self.assertEqual(doc2.format, ".txt")
        self.assertFalse(doc2.dirty)

        # Read-only Close routed through Save As MUST NOT silently overwrite an existing file without confirmation.
        ro = bs.DocumentLifecycleModel(path="/Documents/Reports/old.docx", dirty=True, state="read-only")
        no_confirm = ro.close(prompt_choice="Save", save_as_filename="old")
        self.assertFalse(no_confirm["closed"])
        self.assertEqual(no_confirm["reason"], "name-conflict")
        self.assertEqual(ro.saved_files["/Documents/Reports/old.docx"]["content"], "previous-content")
        with_confirm = ro.close(prompt_choice="Save", save_as_filename="old", save_as_overwrite_confirmed=True)
        self.assertTrue(with_confirm["closed"])

        # read-only-recommended refuses silent in-place overwrite until confirmed.
        ror = bs.DocumentLifecycleModel(path="/Documents/Reports/rec.docx", dirty=True, state="read-only-recommended")
        self.assertFalse(ror.save()[0])
        self.assertTrue(ror.dirty)
        self.assertTrue(ror.save(confirm_overwrite_recommended=True)[0])
        self.assertFalse(ror.dirty)

    def test_protected_view_policy_after_banner_dismissal_and_enable_printing_isolation(self) -> None:
        # Policy-blocked document: dismissing banner never enables editing or printing.
        blocked = bs.DocumentLifecycleModel(
            path="C:/downloads/untrusted.docx",
            state="protected-view",
            pv_policy_blocks_edit=True,
            pv_policy_blocks_print=True,
        )
        blocked.dismiss_protected_view_banner()
        self.assertEqual(blocked.state, "protected-view")
        ok_e, msg_e = blocked.enable_editing_from_info()
        self.assertFalse(ok_e)
        self.assertIn("blocked by document Protected View policy", msg_e)
        ok_p, msg_p = blocked.enable_printing_from_print()
        self.assertFalse(ok_p)
        self.assertIn("blocked by document Protected View policy", msg_p)

        # Policy-allowed document: Enable Printing unlocks printing ONLY, NEVER grants editing or unlocks Save As/Share/Export.
        allowed = bs.DocumentLifecycleModel(
            path="C:/downloads/invoice.docx",
            state="protected-view",
            pv_policy_blocks_edit=False,
            pv_policy_blocks_print=False,
        )
        allowed.dismiss_protected_view_banner()
        ok_p2, _ = allowed.enable_printing_from_print()
        self.assertTrue(ok_p2)
        self.assertTrue(allowed.pv_printing_enabled)
        self.assertEqual(allowed.state, "protected-view")
        self.assertIn("word.backstage.save-as", allowed.disabled_nav())
        self.assertFalse(allowed.edit_property("title", "Changed")[0])
        # Explicit Enable Editing unlocks editing.
        self.assertTrue(allowed.enable_editing_from_info()[0])
        self.assertEqual(allowed.state, "saved")

    def test_manage_document_recovery_and_destructive_confirmation_with_two_copies(self) -> None:
        empty_doc = bs.DocumentLifecycleModel(recovery_copies=[])
        self.assertEqual(empty_doc.list_recovery_copies()["state"], "empty")

        doc = bs.DocumentLifecycleModel(recovery_copies=["Draft1.asd", "Draft2.asd"])
        # Cancelling Delete All preserves both copies.
        self.assertFalse(doc.delete_all_unsaved_documents(confirmed=False)[0])
        self.assertEqual(doc.recovery_copies, ["Draft1.asd", "Draft2.asd"])
        # Recovering one leaves the other available.
        self.assertTrue(doc.recover_unsaved_document("Draft1.asd")[0])
        self.assertEqual(doc.opened_recoveries, ["Draft1.asd"])
        self.assertIn("Draft2.asd", doc.recovery_copies)
        # Explicit confirmation deletes all copies.
        self.assertTrue(doc.delete_all_unsaved_documents(confirmed=True)[0])
        self.assertEqual(doc.recovery_copies, [])

    def test_info_properties_final_reversal_inspect_version_history_and_share(self) -> None:
        doc = bs.DocumentLifecycleModel(path="C:/docs/spec.docx", state="saved", signed_in=False, is_cloud_backed=False)
        self.assertTrue(doc.edit_property("title", "Updated Spec")[0])
        self.assertTrue(doc.dirty)
        self.assertFalse(doc.edit_property("pages", "99")[0])

        # Mark as Final disables Save; Edit Anyway reverses it.
        self.assertTrue(doc.mark_as_final()[0])
        self.assertIn("word.backstage.save", doc.disabled_nav())
        self.assertFalse(doc.save()[0])
        self.assertTrue(doc.edit_anyway()[0])
        self.assertNotIn("word.backstage.save", doc.disabled_nav())

        # Inspect Document reports and removes only selected category.
        insp = doc.inspect_document(remove_categories=["comments"])
        self.assertEqual(insp["removed"], ["comments"])
        self.assertEqual(insp["remaining"], ["document-properties"])

        # Version History requires saved doc, guards dirty restore, saves or opens comparison without losing work.
        self.assertTrue(doc.open_version_history()[0])
        self.assertFalse(doc.restore_version("v1", save_current_first=False)[0])
        self.assertTrue(doc.restore_version("v1", open_as_comparison=True)[0])
        self.assertTrue(doc.dirty)
        self.assertEqual(doc.comparison_copies, ["v1"])
        self.assertFalse(doc.restore_version("v1", save_current_first=True, write_error="disk full")[0])
        self.assertTrue(doc.dirty)
        self.assertTrue(doc.restore_version("v1", save_current_first=True)[0])
        self.assertEqual(doc.saved_files["C:/docs/spec.docx"]["content"], "updated-content")

        # Share: Protected View blocks sharing even when signed-in/cloud-backed; cancel checked before link creation.
        pv_cloud = bs.DocumentLifecycleModel(
            path="C:/docs/pv.docx", state="protected-view", signed_in=True, is_cloud_backed=True
        )
        self.assertFalse(pv_cloud.share_copy_link()[0])
        self.assertFalse(pv_cloud.share_email("send-a-link", cancelled=True)[0])
        self.assertEqual(pv_cloud.shared_links, [])

        # Share: signed-out and local refusals, email cancel/error/handoff, cloud link + revocation.
        self.assertFalse(doc.share_copy_link()[0])
        doc.signed_in = True
        self.assertFalse(doc.share_copy_link()[0])  # still local
        doc.is_cloud_backed = True
        self.assertFalse(doc.share_email("send-a-link", cancelled=True)[0])
        self.assertEqual(doc.shared_links, [])
        ok_link, link = doc.share_copy_link()
        self.assertTrue(ok_link)
        self.assertTrue(doc.revoke_shared_link(link)[0])
        self.assertEqual(doc.shared_links, [])
        self.assertFalse(doc.share_email("send-as-pdf", cancelled=True)[0])
        self.assertFalse(doc.share_email("send-as-pdf", provider_error="SMTP timeout")[0])
        self.assertFalse(doc.share_email("send-as-internet-fax")[0])
        self.assertTrue(doc.share_email("send-as-pdf")[0])
        self.assertEqual(doc.mail_handoffs[-1]["format"], ".pdf")


class PrintAndExportTests(unittest.TestCase):
    def test_print_refusals_preview_bounds_job_agreement_and_export(self) -> None:
        doc = bs.DocumentLifecycleModel(path="C:/docs/book.docx", fmt=".docx", state="saved")
        pe = bs.PrintAndExportModel(doc, total_pages=5, has_selection=False)

        # Refusals: invalid copies, invalid ranges, empty selection, offline printer.
        self.assertFalse(pe.set_copies(0)[0])
        self.assertFalse(pe.set_copies(True)[0])
        self.assertFalse(pe.set_page_range("5-2")[0])
        self.assertFalse(pe.set_page_range("0")[0])
        self.assertFalse(pe.set_page_range("1-9")[0])
        self.assertFalse(pe.set_page_range("abc")[0])
        self.assertFalse(pe.set_page_range("²")[0])
        self.assertFalse(pe.set_print_what("print-selection")[0])

        # Switching from custom page range back to print-all-pages recomputes selected pages to full range.
        self.assertTrue(pe.set_page_range("3")[0])
        self.assertTrue(pe.set_print_what("print-all-pages")[0])
        self.assertEqual(pe.preview_state()["pages"], range(1, 6))

        # Preview page boundaries and zoom.
        self.assertFalse(pe.step_preview(-1))
        self.assertTrue(pe.step_preview(1))
        self.assertEqual(pe.preview_page, 2)
        self.assertEqual(pe.set_preview_zoom(150), 150)
        self.assertEqual(pe.zoom_to_page(), 75)

        # Valid settings update preview and submitted print job identically (including duplex, collation, pageSize).
        self.assertTrue(pe.set_copies(3)[0])
        self.assertTrue(pe.set_page_range("2-4")[0])
        pe.orientation = "landscape"
        pe.page_size = "A4"
        pe.two_sided = "print-on-both-sides"
        pe.collation = "uncollated"
        pe.margins = "narrow"
        pe.pages_per_sheet = 2
        prev = pe.preview_state()
        ok_job, job = pe.submit_print()
        self.assertTrue(ok_job)
        assert isinstance(job, dict)
        self.assertEqual(prev["pages"], [2, 3, 4])
        for key in ("pages", "orientation", "pageSize", "twoSided", "collation", "copies", "margins", "pagesPerSheet"):
            self.assertEqual(job[key], prev[key], key)

        # Large all-pages document uses O(1) range without materializing a 10,000-element list.
        big = bs.PrintAndExportModel(doc, total_pages=10000)
        self.assertIsInstance(big.preview_state()["pages"], range)
        self.assertEqual(len(big.preview_state()["pages"]), 10000)

        # Valid Print Selection on a 5-page document with one paragraph selected on page 3:
        # both preview and submitted job identify only that paragraph with zero unselected pages,
        # preview navigation is bounded to the selected page (canPrevious=False, canNext=False),
        # and stale/missing selection inputs (page 6 or selected_content=None) are refused.
        stale_sel = bs.PrintAndExportModel(doc, total_pages=5, selected_content="Stale", selection_page=6)
        self.assertFalse(stale_sel.set_print_what("print-selection")[0])
        empty_sel = bs.PrintAndExportModel(doc, total_pages=5, has_selection=True)
        self.assertFalse(empty_sel.set_print_what("print-selection")[0])

        sel_pe = bs.PrintAndExportModel(
            doc, total_pages=5, selected_content="Paragraph 3 on page 3", selection_page=3
        )
        self.assertTrue(sel_pe.set_print_what("print-selection")[0])
        sel_prev = sel_pe.preview_state()
        self.assertFalse(sel_prev["canPrevious"])
        self.assertFalse(sel_prev["canNext"])
        self.assertFalse(sel_pe.step_preview(1))
        self.assertEqual(sel_pe.preview_page, 3)
        ok_sel, sel_job = sel_pe.submit_print()
        self.assertTrue(ok_sel)
        assert isinstance(sel_job, dict)
        self.assertEqual(sel_prev["printWhat"], "print-selection")
        self.assertEqual(sel_prev["pages"], [3])
        self.assertEqual(sel_prev["selectedContent"], "Paragraph 3 on page 3")
        self.assertEqual(sel_job["printWhat"], "print-selection")
        self.assertEqual(sel_job["pages"], [3])
        self.assertEqual(sel_job["selectedContent"], "Paragraph 3 on page 3")

        # Noncontiguous custom range ("1,3") and odd-only pages navigate cleanly via step_preview without stalling.
        nc = bs.PrintAndExportModel(doc, total_pages=5)
        self.assertTrue(nc.set_page_range("1,3")[0])
        self.assertEqual(nc.preview_page, 1)
        self.assertTrue(nc.preview_state()["canNext"])
        self.assertTrue(nc.step_preview(1))
        self.assertEqual(nc.preview_page, 3)
        self.assertFalse(nc.preview_state()["canNext"])
        self.assertTrue(nc.step_preview(-1))
        self.assertEqual(nc.preview_page, 1)

        self.assertTrue(nc.set_print_what("only-print-odd-pages")[0])
        self.assertEqual(nc.preview_page, 1)
        self.assertTrue(nc.step_preview(1))
        self.assertEqual(nc.preview_page, 3)
        self.assertTrue(nc.step_preview(1))
        self.assertEqual(nc.preview_page, 5)
        self.assertFalse(nc.step_preview(1))

        # Reversed ("3,1") and duplicate-page ("1,1,3") custom ranges use sequence index for buttons and stepping.
        self.assertTrue(nc.set_page_range("3,1")[0])
        self.assertEqual(nc.preview_state()["currentPage"], 3)
        self.assertFalse(nc.preview_state()["canPrevious"])
        self.assertTrue(nc.preview_state()["canNext"])
        self.assertTrue(nc.step_preview(1))
        self.assertEqual(nc.preview_state()["currentPage"], 1)
        self.assertTrue(nc.preview_state()["canPrevious"])
        self.assertFalse(nc.preview_state()["canNext"])

        self.assertTrue(nc.set_page_range("1,1,3")[0])
        self.assertEqual(nc.preview_state()["currentPage"], 1)
        self.assertTrue(nc.step_preview(1))
        self.assertEqual(nc.preview_state()["currentPage"], 1)
        self.assertTrue(nc.step_preview(1))
        self.assertEqual(nc.preview_state()["currentPage"], 3)
        self.assertFalse(nc.preview_state()["canNext"])
        self.assertFalse(nc.step_preview(1))

        # Mode switch Even Pages -> Custom Print -> Print Current Page always targets the displayed page (page 1).
        sw = bs.PrintAndExportModel(doc, total_pages=5)
        self.assertTrue(sw.set_print_what("only-print-even-pages")[0])
        self.assertEqual(sw.preview_state()["currentPage"], 2)
        self.assertTrue(sw.set_print_what("custom-print")[0])
        self.assertEqual(sw.preview_state()["currentPage"], 1)
        self.assertEqual(sw.preview_page, 1)
        self.assertTrue(sw.set_print_what("print-current-page")[0])
        self.assertEqual(sw.preview_state()["pages"], [1])
        ok_sw, sw_job = sw.submit_print()
        self.assertTrue(ok_sw)
        assert isinstance(sw_job, dict)
        self.assertEqual(sw_job["pages"], [1])

        # Offline printer refuses print.
        pe.printer_online = False
        self.assertFalse(pe.submit_print()[0])

        # PDF export keeps original document active; overwrite refusal, cancel, write failure handled.
        self.assertFalse(pe.export_pdf_xps("C:/docs/book.pdf", fmt=".pdf", cancelled=True)["ok"])
        self.assertFalse(pe.export_pdf_xps("C:/docs/book.pdf", fmt=".pdf", write_error="disk full")["ok"])
        exp = pe.export_pdf_xps("C:/docs/book.pdf", fmt=".pdf")
        self.assertTrue(exp["ok"])
        self.assertEqual(exp["activeDocumentPath"], "C:/docs/book.docx")
        self.assertEqual(doc.path, "C:/docs/book.docx")
        self.assertEqual(pe.export_pdf_xps("C:/docs/book.pdf", fmt=".pdf")["reason"], "name-conflict")

        # Change File Type switches active path on success.
        cft = pe.change_file_type("book-odt", fmt=".odt", format_loss_confirmed=True)
        self.assertTrue(cft["ok"])
        self.assertEqual(doc.format, ".odt")
        self.assertTrue(doc.path.endswith(".odt"))


class AccountAndOptionsTests(unittest.TestCase):
    def test_cross_entry_theme_sync_rollback_failed_commit_display_route_and_categories(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "settings.json"
            store = bs.AccountAndOptionsStore(store_path)

            # All 5 choices round-trip between Account and Options through the same persisted store.
            for choice in ("use-system-setting", "colorful", "dark-gray", "black", "white"):
                ok, _ = store.set_theme_from_account(choice)
                self.assertTrue(ok)
                reopened = bs.AccountAndOptionsStore(store_path)
                self.assertEqual(reopened.get_account_theme(), choice)
                reopened.open_options()
                assert reopened.staged is not None
                self.assertEqual(reopened.staged["officeTheme"], choice)
                reopened.cancel_options()

            # Multi-tab rollback on Cancel preserves persisted store across visited tabs.
            store.open_options(initial_tab="word.options.general")
            store.stage_setting("officeTheme", "black", tab="word.options.general")
            store.stage_setting("displayShowWhiteSpace", False, tab="word.options.display")
            store.cancel_options()
            self.assertEqual(store.persisted["officeTheme"], "white")
            self.assertTrue(store.persisted["displayShowWhiteSpace"])

            # Real OS persistence failure (os.replace PermissionError) is caught cleanly without losing dialog/store.
            store.open_options(initial_tab="word.options.general")
            store.stage_setting("officeTheme", "dark-gray")
            with mock.patch("os.replace", side_effect=PermissionError("access denied")):
                ok_os, os_err = store.commit_options()
            self.assertFalse(ok_os)
            self.assertIn("access denied", os_err)
            self.assertEqual(store.last_error, os_err)
            self.assertTrue(store.dialog_open)
            self.assertEqual(store.persisted["officeTheme"], "white")

            # Successful commit persists and survives reload.
            self.assertTrue(store.commit_options()[0])
            self.assertFalse(store.dialog_open)
            self.assertEqual(bs.AccountAndOptionsStore(store_path).get_account_theme(), "dark-gray")

            # Displaced Display Settings route from Status Bar opens word.options.display.
            ds_results = sb.build_displaced_search_results("Display Settings")
            flyout = sl.SearchFlyoutModel(prior_focus="document")
            flyout.open(ds_results)
            self.assertTrue(flyout.activate_selected())
            self.assertEqual(flyout.executed, ["word.options.display"])
            store.open_options(initial_tab=flyout.executed[0])
            self.assertEqual(store.active_tab, "word.options.display")
            store.cancel_options()

            # App category registration preserves exact order of app-specific categories after General.
            grid_cats = store.register_app_categories("grid", ["formulas", "data"])
            self.assertEqual(grid_cats[:3], ["general", "formulas", "data"])
            for shared in bs.SHARED_OPTIONS_CATEGORIES:
                self.assertIn(shared, grid_cats)

            # Shell account flyout has concrete signed-in and signed-out destinations.
            signed_in = store.shell_account_flyout(signed_in=True, user_name="Derick")
            signed_out = store.shell_account_flyout(signed_in=False)
            self.assertEqual(signed_in["destination"], "word.backstage.account")
            self.assertEqual(signed_out["destination"], "word.backstage.account")
            self.assertIn("Sign in", signed_out["actions"])


if __name__ == "__main__":
    unittest.main()
