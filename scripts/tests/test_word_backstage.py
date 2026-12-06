# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""scripts/lib/word_backstage.py: what a Backstage capture records and never records, and the checks the committed
design/inventory/word/backstage.json passes (D02 T01 §6)."""
import copy
import json
from pathlib import Path
import sys
import unittest
import unittest.mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "lib"))
import word_backstage as wb  # noqa: E402  (scripts/lib is put on the path just above)
import word_states  # noqa: E402

INVENTORY = REPO / "design" / "inventory"


def base(rid, kind, label, order, node, parent, **extra):
    rec = {"id": rid, "app": "word", "kind": kind, "label": label, "order": order, **extra}
    if parent:
        rec["parent"] = parent
    return rec


def n(role, name="", aid="", cls="", kids=(), **extra):
    return {"role": role, "name": name, "automation_id": aid, "class_name": cls, "children": list(kids), **extra}


class Entries(unittest.TestCase):
    def test_navigation_entries_are_told_apart(self):
        self.assertEqual([wb.classify(x) for x in ("Back", "Home", "Save", "Close", "Options", "Save as Adobe PDF")],
                         ["back", "page", "action", "action", "action", "third-party"])

    def test_the_owners_data_is_taken_out_of_labels(self):
        self.assertEqual(wb.private("Subscription Product for someone@example.com"),
                         "Subscription Product for the signed-in account")
        self.assertEqual(wb.private("OneDrive - Contoso Ltd"), "OneDrive")
        self.assertEqual(wb.private("Sites - Contoso"), "Sites")
        self.assertEqual(wb.private("Print Preview"), "Print Preview")


class Records(unittest.TestCase):
    def page(self, *kids):
        return wb.record_tree("word.backstage.info", n("Group", "Info", kids=kids), base,
                              expand=lambda node: node.get("opens"))

    def test_groups_controls_and_an_opened_menu_are_recorded_in_order(self):
        menu = n("MenuItem", "Protect Document", opens=[n("Menu", kids=[n("Group", kids=[
            n("MenuItem", "Encrypt with Password"), n("MenuItem", "Mark as Final")])])])
        recs = self.page(n("Group", "Protect Document", "GroupPermissions", idMso="GroupPermissions",
                           kids=[menu, n("Text", "A description in Word's words.")]),
                         n("Spinner", "Copies", kids=[n("Edit", "Copies")]), n("ComboBox", "Margins",
                                                                                 opens=[n("ListItem", "Wide")]))
        self.assertEqual([(r["kind"], r["label"]) for r in recs], [
            ("group", "Protect Document"), ("control", "Protect Document"), ("menuItem", "Encrypt with Password"),
            ("menuItem", "Mark as Final"), ("control", "Copies"), ("control", "Margins"), ("menuItem", "Wide")])
        self.assertEqual(recs[0]["idMso"], "GroupPermissions")
        self.assertEqual([r.get("controlType") for r in recs if r["kind"] == "control"], ["menu", "spinner", "dropdown"])
        self.assertNotIn("description", json.dumps(recs))  # Word's prose is never copied

    def test_the_owners_lists_people_and_dates_are_never_recorded(self):
        recs = self.page(
            n("List", "Recent", kids=[n("ListItem", "Client proposal.docx", cls="NetUIListViewItem")]),
            n("Group", "Author", kids=[n("Button", "A Person, Presence unknown", cls="NetUIPersona"),
                                       n("Group", "A Person", cls="NetUIPeoplePicker",
                                         kids=[n("Edit", "A Person", cls="NetUIPeoplePickerWell")])]),
            n("Text", "Today, 03:32", cls="NetUIdatetime"),
            n("Group", "someone@example.com", kids=[n("Button", "Sign out")]),
            n("ComboBox", "", kids=[], opens=[n("ListItem", "Office printer on 10.0.0.5")]))
        text = json.dumps(recs)
        for private in ("Client proposal", "A Person", "03:32", "someone@example.com", "10.0.0.5"):
            self.assertNotIn(private, text)
        self.assertIn('"label": "Author"', text)  # the people picker is recorded under its field's name
        self.assertIn("the signed-in account", text)

    def test_a_task_list_records_word_tasks_but_not_the_accounts_places(self):
        recs = self.page(n("Group", "Open", "GroupOpenPlaces", kids=[n("Pane", kids=[n("Menu", kids=[n("Group", kids=[
            n("TabItem", "Recent"), n("TabItem", "OneDrive - Contoso"),
            n("TabItem", "Finance", kids=[n("Button", "Pin this item to the list.")]), n("TabItem", "This PC")])])])]))
        self.assertEqual([r["label"] for r in recs if r["kind"] == "control"], ["Recent", "OneDrive", "This PC"])

    def test_change_file_types_formats_are_recorded_and_other_galleries_are_not(self):
        recs = self.page(n("Group", "Change File Type", "GroupFileSave", kids=[n("Menu", kids=[
            n("Group", "Document File Types", cls="NetUIGalleryCategoryContainer", kids=[
                n("ListItem", "Document (*.docx)", cls="NetUIGalleryButton"),
                n("ListItem", "Template (*.dotx)", cls="NetUIGalleryButton")])]), n("Button", "Save As")]),
            n("Group", "Templates", kids=[n("ListItem", "Owner's template", cls="NetUIGalleryButton")]))
        self.assertEqual([r["label"] for r in recs if r["kind"] == "control"],
                         ["Document (*.docx)", "Template (*.dotx)", "Save As"])
        self.assertNotIn("Owner's template", json.dumps(recs))

    def test_scroll_bars_and_add_in_entries_are_not_recorded(self):
        recs = self.page(n("ScrollBar", kids=[n("Button", "Line up")]), n("Button", "Create Adobe PDF"),
                         n("Button", "Version History"))
        self.assertEqual([r["label"] for r in recs], ["Version History"])

    def test_a_printers_list_is_recorded_without_its_entries(self):
        recs = self.page(n("Group", "Printer", kids=[n("ComboBox", "Which Printer", opens=[n("ListItem", "PDF writer")])]),
                         n("ComboBox", "Page Size", opens=[n("ListItem", "A4")]))
        self.assertEqual([r["label"] for r in recs], ["Printer", "Which Printer", "Page Size"])

    def test_positions_are_counted_per_parent_across_containers_walked_through(self):
        recs = self.page(n("Pane", kids=[n("Button", "A"), n("Button", "B")]), n("Button", "C"),
                         n("Group", "", kids=[n("Button", "D")]))
        self.assertEqual([(r["label"], r["order"]) for r in recs], [("A", 0), ("B", 1), ("C", 2), ("D", 3)])

    def test_carrying_behaviours_keeps_only_records_the_fresh_capture_saw(self):
        existing = [{"id": "a", "behaviour": "Does a."}, {"id": "gone", "behaviour": "Was there."}]
        captured = [{"id": "a"}, {"id": "new"}]
        self.assertEqual(wb.carry_behaviours(existing, captured), [{"id": "a", "behaviour": "Does a."}, {"id": "new"}])

    def test_a_recapture_keeps_a_disposition_and_refuses_to_lose_one(self):
        # D02 T01 §28: a disposition is written by hand, as a behaviour is, and no capture produces it.
        decided = {"disposition": "excluded", "dispositionReason": "No equivalent is possible."}
        existing = [dict({"id": "a", "behaviour": "Does a."}, **decided), {"id": "b", "disposition": "build"},
                    {"id": "gone", "behaviour": "Was there."}]
        captured = [{"id": "a"}, {"id": "b"}, {"id": "new"}]
        self.assertEqual(wb.carry_behaviours(existing, captured),
                         [dict({"id": "a", "behaviour": "Does a."}, **decided), {"id": "b", "disposition": "build"},
                          {"id": "new"}])
        with self.assertRaises(wb.Invalid) as ctx:  # the capture no longer shows a record the owner decided about
            wb.carry_behaviours(existing + [dict({"id": "lost"}, **decided)], captured)
        self.assertIn("carry a disposition; reconcile them by hand first: lost", str(ctx.exception))

    def test_label_map_gives_ids_to_controls_ui_automation_shows_without_one(self):
        recs = [{"id": "word.backstage.share", "kind": "backstagePage", "idMso": "TabShare", "label": "Share"},
                {"id": "word.backstage.share.share.email", "kind": "control", "label": "Email"}]
        wb.apply_labels(recs)
        self.assertEqual(recs[1]["idMso"], "SendUsingEmail")


class Validate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = json.loads((INVENTORY / "word" / "backstage.json").read_text(encoding="utf-8"))
        cls.baseline = json.loads((INVENTORY / "word" / "baseline.json").read_text(encoding="utf-8"))
        cls.reference = (INVENTORY / "REFERENCE.md").read_text(encoding="utf-8")
        # D02 T01 §36: what the committed captures over documents in other states hold counts as captured
        cls.states = word_states.captured_ids(INVENTORY / "word")

    def refused(self, records, fragment, absent=None, reference=None, also_captured=None):
        with self.assertRaises(wb.Invalid) as ctx:
            wb.validate(records, self.baseline, wb.ABSENT if absent is None else absent,
                        self.reference if reference is None else reference,
                        also_captured=self.states if also_captured is None else also_captured)
        self.assertIn(fragment, str(ctx.exception))

    def test_the_committed_capture_passes(self):
        wb.validate(self.records, self.baseline, wb.ABSENT, self.reference, also_captured=self.states)

    def test_what_a_document_state_showed_counts_as_captured_and_is_no_longer_absent(self):
        # D02 T01 §36 and §47: seven ids a document's state shows were captured over fixtures and left the absence list
        shown = {"GroupReadOnly", "GroupFileConvert", "UpgradeDocument", "GroupProtectedView",
                 "GroupPrintProtectedView", "AllowPersonallyIdentifiableInformation", "GroupSignatures"}
        self.assertLessEqual(shown, self.states)
        self.assertFalse(shown & set(wb.ABSENT))
        self.assertNotIn("document-state", wb.ABSENT.values())
        self.assertNotIn("document-state", wb.REASON_OWNERS)
        self.assertNotIn("signed-state", wb.ABSENT.values())
        self.assertNotIn("signed-state", wb.REASON_OWNERS)
        # without the state captures those ids are neither captured nor absent; with them, an id still listed
        # absent is refused
        self.refused(self.records, "baseline group GroupReadOnly on TabInfo is neither captured nor listed absent",
                     also_captured=frozenset())
        self.refused(self.records, "baseline group GroupSignatures on TabInfo is neither captured nor listed absent",
                     also_captured=self.states - {"GroupSignatures"})
        self.refused(self.records, "listed absent but captured: GroupReadOnly",
                     absent=dict(wb.ABSENT, GroupReadOnly="host-state"))
        self.refused(self.records, "listed absent but captured: GroupSignatures",
                     absent=dict(wb.ABSENT, GroupSignatures="host-state"))

    def test_group_signatures_must_stand_under_signed_state(self):
        # D02 T01 §47: deleting GroupSignatures from backstage-states.json or moving it to another state fails validation
        state_records = json.loads((INVENTORY / "word" / word_states.FILE).read_text(encoding="utf-8"))
        sig_recs = [r for r in state_records if r.get("idMso") == "GroupSignatures"]
        self.assertTrue(sig_recs)
        self.assertTrue(all(r.get("captureState") == "signed" and "variantOf" not in r for r in sig_recs))
        # Deleting GroupSignatures fails both word_states.validate_states and wb.validate
        deleted = copy.deepcopy(state_records)
        sig_ids = {r["id"] for r in sig_recs}
        deleted = [r for r in deleted if r["id"] not in sig_ids and r.get("parent") not in sig_ids]
        signed_root = next(r for r in deleted if r["id"] == "word.backstage.states.signed")
        signed_root["itemCount"] = sum(1 for r in deleted if r.get("captureState") == "signed") - 1
        with self.assertRaises(word_states.Invalid) as ctx:
            word_states.validate_states(deleted, self.records, whole=True)
        self.assertIn("the signed state must hold GroupSignatures", str(ctx.exception))
        # Moving GroupSignatures to another state (e.g. saved) fails word_states.validate_states
        moved = copy.deepcopy(state_records)
        for r in moved:
            if r.get("idMso") == "GroupSignatures":
                r["id"] = r["id"].replace(".states.signed.", ".states.saved.")
                r["parent"] = r["parent"].replace(".states.signed.", ".states.saved.")
                r["captureState"] = "saved"
        with self.assertRaises(word_states.Invalid) as ctx:
            word_states.validate_states(moved, self.records)
        self.assertIn("GroupSignatures belongs to the signed state", str(ctx.exception))

    def test_each_reason_a_document_state_leaves_behind_names_its_owner(self):
        # plan review, gap 3: a reason is owned by a section or final, in the list and in the reference
        self.assertEqual({r: wb.REASON_OWNERS[r] for r in ("server-state", "host-state")},
                         {"server-state": None, "host-state": "D02 T01 §49"})
        for reason, owner in (("host-state", "D02 T01 §49"),):
            self.assertIn(reason, wb.ABSENT.values())
            with unittest.mock.patch.dict(wb.REASON_OWNERS):
                del wb.REASON_OWNERS[reason]
                self.refused(self.records, f"the absence reason {reason} has no owning section and is not final")
            self.refused(self.records, f"REFERENCE.md does not say {reason} is captured by {owner}",
                         reference=self.reference.replace(f"by `{owner}`", "later"))
        self.assertIn("server-state", wb.ABSENT.values())
        with unittest.mock.patch.dict(wb.REASON_OWNERS):
            del wb.REASON_OWNERS["server-state"]
            self.refused(self.records, "the absence reason server-state has no owning section and is not final")
        self.refused(self.records, "REFERENCE.md does not say server-state is final",
                     reference=self.reference.replace("- `server-state`: Final:", "- `server-state`:"))

    def test_server_state_is_final_with_exact_16_ids_and_reference_decision_49(self):
        # D02 T01 §48 (decision 49): server-state is final with all 16 original ids intact and documented.
        import re

        expected = {
            "FileCheckOutDiscard", "GroupBroadcastResumeWarning", "GroupCachedOfflineMergeable",
            "GroupCheckIn", "GroupReadOnlyCached", "GroupReadOnlyCachedMergeable",
            "GroupReadOnlyCheckOutRequired", "GroupReadOnlyOffline", "GroupReadOnlyServer",
            "GroupUpdatesAvailable", "GroupUploadErrors", "GroupWorkflows",
            "GroupWorkflowsUnavailable", "GrupPolicyWarning", "OfficePolicyTips",
            "WorkflowsUnavailable",
        }
        actual = {k for k, v in wb.ABSENT.items() if v == "server-state"}
        self.assertEqual(len(expected), 16)
        self.assertEqual(actual, expected)
        self.assertIsNone(wb.REASON_OWNERS["server-state"])
        wb.validate(self.records, self.baseline, wb.ABSENT, self.reference, also_captured=self.states)

        def check_ref(text):
            bullets = [line for line in text.splitlines() if line.startswith("- `server-state`:")]
            if len(bullets) != 1:
                return f"expected 1 server-state bullet, found {len(bullets)}"
            bullet = bullets[0]
            if "Final:" not in bullet:
                return "missing Final: marker"
            if not re.search(r"\bdecision\s+49\b", bullet, re.IGNORECASE):
                return "missing decision 49 citation"
            expected_count = sum(1 for v in wb.ABSENT.values() if v == "server-state")
            if not re.search(rf"\b{expected_count}\s+ids\b", bullet):
                return f"missing count {expected_count} ids"
            if not re.search(r"\bGroupBroadcastResumeWarning\b", bullet):
                return "missing GroupBroadcastResumeWarning"
            if "captured from a library" in bullet.lower() or "by `D02 T01 §48`" in bullet:
                return "stale capture assignment remains"
            return None

        self.assertIsNone(check_ref(self.reference))
        self.assertIsNotNone(check_ref(self.reference.replace("16 ids", "15 ids")))
        self.assertIsNotNone(check_ref(self.reference.replace("decision 49", "decision 490")))
        self.assertIsNotNone(check_ref(self.reference.replace("GroupBroadcastResumeWarning", "other id")))
        self.assertIsNotNone(
            check_ref(self.reference.replace("GroupBroadcastResumeWarning", "GroupBroadcastResumeWarningOld"))
        )
        stale_ref = "\n".join(
            (line + " Captured from a library by `D02 T01 §48`.") if line.startswith("- `server-state`:") else line
            for line in self.reference.splitlines()
        )
        self.assertIsNotNone(check_ref(stale_ref))
        self.assertIsNotNone(check_ref(self.reference + "\n- `server-state`: Final: 16 ids (decision 49).\n"))

    def test_a_missing_page_is_refused_by_name(self):
        recs = [r for r in self.records if r["id"] != "word.backstage.print" and
                not r["id"].startswith("word.backstage.print.")]
        self.refused(recs, "baseline Backstage page TabPrint is neither captured nor listed absent")

    def test_a_missing_group_is_refused_by_name(self):
        recs = [r for r in self.records if r.get("idMso") != "GroupPermissions"]
        self.refused(recs, "baseline group GroupPermissions on TabInfo is neither captured nor listed absent")

    def test_an_absence_whose_reason_is_not_documented_is_refused(self):
        absent = dict(wb.ABSENT, GroupSecurityWarning="a-new-reason")
        self.refused(self.records, "the absence reason a-new-reason is not documented", absent=absent)

    def test_an_absence_reason_without_an_owner_or_a_final_disposition_is_refused(self):
        reference = self.reference + "\n- `cloud-state`: shown only for a document in a cloud.\n"
        self.refused(self.records, "the absence reason cloud-state has no owning section and is not final",
                     absent=dict(wb.ABSENT, GroupSecurityWarning="cloud-state"), reference=reference)
        self.refused(self.records, "REFERENCE.md does not say host-state is captured by D02 T01 §49",
                     reference=self.reference.replace("by `D02 T01 §49`", "later"))
        self.refused(self.records, "REFERENCE.md does not say not-offered is final",
                     reference=self.reference.replace("- `not-offered`: Final:", "- `not-offered`:"))

    def test_replaced_by_product_covers_all_51_account_and_layout_ids_with_no_owner(self):
        # D02 T01 §37 (decision 48): all 11 account-state and 40 layout-variant ids carry replaced-by-product (final).
        expected = {
            "GroupBackstageSignIn", "GroupBackstageSignInDisabled", "GroupOfficeInsider",
            "GroupOfficeInsiderAbout", "GroupOfficeInsiderChannel", "GroupOfficeInsiderHelp",
            "GroupOfficeInsiderRegistration", "GroupOfficeStart", "GroupUpdateChannel",
            "HomePlaceRecommendedDocuments", "UpdateChannel",
            "ButtonGroupCloudServices", "ButtonGroupItemSaveCloudServices",
            "ButtonGroupItemSaveLocalServices", "ButtonGroupLocalServices",
            "ButtonGroupRecentDocuments", "ButtonGroupsSave", "ButtonTaskFixItHub", "CloudFixItHub",
            "CloudSkyDriveUpsellGroup", "FixItHub", "GroupAddLocation", "GroupAddLocationLocal",
            "GroupCloudGettingStartedOpenMRUPlacesOrNavSlab", "GroupDynamicSaveCloudServiceProvider",
            "GroupDynamicSaveLocalServiceProvider", "GroupDynamicSavePinnableCloudServiceProvider",
            "GroupDynamicServiceProvider", "GroupGettingStartedOpenMRUPlacesOrNavSlab",
            "GroupGettingStartedSaveAsMRUCloudPlacesOrNavSlab",
            "GroupGettingStartedSaveAsMRULocalPlacesOrNavSlab",
            "GroupGettingStartedSaveAsMRUPlacesOrNavSlab",
            "GroupLocalGettingStartedOpenMRUPlacesOrNavSlab", "GroupModernOpenPlaces",
            "GroupPinnableCloudSaveAsAccessibility",
            "GroupPinnableGettingStartedSaveAsMRUCloudPlacesOrNav", "GroupRecentCloudPlaces",
            "GroupRecentDocumentsNew", "GroupRecentLocalPlaces", "GroupRecentPinnableCloudPlaces",
            "GroupRecentPlaces", "GroupSharedWithMeDocuments", "GroupSharedWithMeDocumentsNew",
            "LoadingCloudServicesGroup", "LoadingServicesGroup", "ModernSaveGroup",
            "PinnableGroupCloudGettingStartedOpenMRUPlacesOrNavSlab", "SkyDriveUpsellGroup",
            "SlabCloudSaveAsAccessibility", "SlabLocalSaveAsAccessibility", "SlabSaveAsAccessibility",
        }
        actual = {k for k, v in wb.ABSENT.items() if v == "replaced-by-product"}
        self.assertEqual(len(expected), 51)
        self.assertEqual(actual, expected)
        self.assertIsNone(wb.REASON_OWNERS["replaced-by-product"])
        self.assertNotIn("account-state", wb.REASON_OWNERS)
        self.assertNotIn("layout-variant", wb.REASON_OWNERS)
        self.assertNotIn("account-state", wb.ABSENT.values())
        self.assertNotIn("layout-variant", wb.ABSENT.values())
        wb.validate(self.records, self.baseline, wb.ABSENT, self.reference, also_captured=self.states)
        self.refused(self.records, "REFERENCE.md does not say replaced-by-product is final",
                     reference=self.reference.replace("- `replaced-by-product`: Final:", "- `replaced-by-product`:"))
        # Both retired reasons are refused even if documented again in the reference fixture.
        for retired in ("account-state", "layout-variant"):
            ref_with_retired = self.reference + f"\n- `{retired}`: Final: retired reason.\n"
            self.refused(self.records, f"the absence reason {retired} has no owning section and is not final",
                         absent=dict(wb.ABSENT, GroupBackstageSignIn=retired), reference=ref_with_retired)

    def test_reference_replaces_obsolete_account_and_layout_bullets_with_decision_48_and_count(self):
        # D02 T01 §37 plan review gap 3: obsolete bullets are gone, and the new bullet cites decision 48 and count 51.
        import re

        def check_ref(text):
            lines = text.splitlines()
            if any(line.startswith("- `account-state`:") or line.startswith("- `layout-variant`:") for line in lines):
                return "obsolete account-state or layout-variant bullet remains"
            bullets = [line for line in lines if line.startswith("- `replaced-by-product`:")]
            if len(bullets) != 1:
                return f"expected 1 replaced-by-product bullet, found {len(bullets)}"
            bullet = bullets[0]
            if "Final:" not in bullet:
                return "missing Final: marker"
            if not re.search(r"\bdecision\s+48\b", bullet, re.IGNORECASE):
                return "missing decision 48 citation"
            expected_count = sum(1 for v in wb.ABSENT.values() if v == "replaced-by-product")
            if not re.search(rf"\b{expected_count}\s+ids\b", bullet):
                return f"missing count {expected_count} ids"
            return None

        self.assertIsNone(check_ref(self.reference))
        self.assertIsNotNone(check_ref(self.reference.replace("51 ids", "50 ids")))
        self.assertIsNotNone(check_ref(self.reference.replace("decision 48", "owner choice")))
        self.assertIsNotNone(check_ref(self.reference.replace("decision 48", "decision 480")))
        self.assertIsNotNone(check_ref(self.reference + "\n- `replaced-by-product`: Final: 50 ids (decision 48).\n"))
        self.assertIsNotNone(check_ref(self.reference + "\n- `account-state`: still here.\n"))

    def test_a_menu_that_lost_one_of_its_items_is_refused_naming_it(self):
        recs = [r for r in self.records if r["id"] != "word.backstage.print.print.settings.margins.custom-margins"]
        self.assertEqual(len(recs), len(self.records) - 1)
        self.refused(recs, "word.backstage.print.print.settings.margins: Margins holds 6 of the 7 items")
        recs = [dict(r) for r in self.records]
        del next(r for r in recs if r["id"] == "word.backstage.print.print.settings.margins")["itemCount"]
        self.refused(recs, "Margins has items but no itemCount")

    def test_an_absence_that_was_captured_after_all_is_refused(self):
        self.refused(self.records, "listed absent but captured: GroupPermissions",
                     absent=dict(wb.ABSENT, GroupPermissions="host-state"))

    def test_a_missing_behaviour_is_refused_naming_the_record(self):
        recs = copy.deepcopy(self.records)
        target = next(r for r in recs if r["kind"] == "menuItem")
        del target["behaviour"]
        self.refused(recs, f"menuItem {target['id']} has no behaviour")
        wb.validate(recs, self.baseline, wb.ABSENT, self.reference, require_behaviour=False,
                    also_captured=self.states)

    def test_an_action_left_out_or_an_owners_address_is_refused(self):
        self.refused([r for r in self.records if r["id"] != "word.backstage.close"],
                     "the navigation action Close is not recorded")
        recs = copy.deepcopy(self.records)
        recs[1]["label"] = "Signed in as someone@example.com"
        self.refused(recs, "an e-mail address is the owner's data")

    def test_a_behaviour_that_does_not_say_when_it_is_unavailable_is_refused(self):
        recs = copy.deepcopy(self.records)
        target = next(r for r in recs if r["id"] == "word.backstage.print.print-preview.zoom-in")
        target["behaviour"] = "Makes the preview larger."
        self.refused(recs, "word.backstage.print.print-preview.zoom-in: its behaviour does not say when it is unavailable")
        target["behaviour"] = "Makes the preview larger. Always available."
        wb.validate(recs, self.baseline, wb.ABSENT, self.reference, also_captured=self.states)
        for incidental in ("Makes the document suggest opening read only.",  # reconciliation 2: a word, no condition
                           "Prints only when asked, and needs nothing more.", "Marks it final; readers see it read only."):
            target["behaviour"] = incidental
            self.refused(recs, "its behaviour does not say when it is unavailable")
        for stated in ("Shows the size; read only.", "Prints. Needs an installed printer.",
                       "Opens it; disabled until a name is entered."):
            target["behaviour"] = stated
            wb.validate(recs, self.baseline, wb.ABSENT, self.reference, also_captured=self.states)

    def test_save_is_an_action_or_the_page_it_shows(self):
        recs = copy.deepcopy(self.records)
        save = next(r for r in recs if r["id"] == "word.backstage.save")
        save["target"] = "word.backstage.nowhere"
        self.refused(recs, "the navigation action Save is not recorded")

    def test_a_menu_recorded_without_its_items_is_refused(self):
        recs = [r for r in self.records if r.get("parent") != "word.backstage.print.print.settings.margins"]
        self.refused(recs, "word.backstage.print.print.settings.margins: Margins opens to items, and none is recorded")
        unexpanded = [r for r in self.records if r["kind"] != "menuItem" or r.get("idMso")]
        self.refused(unexpanded, "opens to items, and none is recorded")

    def test_an_environment_list_recorded_with_its_entries_is_refused(self):
        recs = copy.deepcopy(self.records) + [{"id": "word.backstage.print.print.printer.which-printer.office", "app": "word",
                                               "kind": "menuItem", "label": "Office printer", "behaviour": "x",
                                               "parent": "word.backstage.print.print.printer.which-printer"}]
        self.refused(recs, "Which Printer lists this PC's or organisation's data")

    def test_every_position_in_the_committed_capture_is_unique_under_its_parent(self):
        positions = [(r.get("parent"), r["order"]) for r in self.records]
        self.assertEqual(len(positions), len(set(positions)))

    def test_an_add_in_record_is_refused(self):
        recs = copy.deepcopy(self.records) + [{"id": "word.backstage.export.create-adobe-pdf", "app": "word",
                                               "kind": "control", "label": "Create Adobe PDF",
                                               "parent": "word.backstage.export", "behaviour": "x"}]
        self.refused(recs, "a third-party entry (Create Adobe PDF) is not Word's")


if __name__ == "__main__":
    unittest.main()
