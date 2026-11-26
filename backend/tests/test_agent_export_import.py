"""Tests for versioned agent configuration export/import and CallKaro packaging (FR-21, FR-22)."""

from helpers import IsolatedTestCase


class TestAgentExportImport(IsolatedTestCase):
    def test_versions_preserved_and_export_import_round_trip(self) -> None:
        versions_resp = self.client.get("/api/v1/agent/versions")
        self.assertEqual(versions_resp.status_code, 200)
        version_ids = [v["agent_version"] for v in versions_resp.json()]
        self.assertEqual(version_ids, ["v1.0", "v1.1", "v1.2"])

        export_resp = self.client.get("/api/v1/agent/export?version=v1.2")
        self.assertEqual(export_resp.status_code, 200)
        exported = export_resp.json()

        # Re-import as v1.3-test and verify exact round-trip fidelity
        exported["agent_version"] = "v1.3-test"
        exported["changelog"] = "Round-trip import verification"
        import_resp = self.client.post("/api/v1/agent/import", json=exported)
        self.assertEqual(import_resp.status_code, 201)

        reexported = self.client.get("/api/v1/agent/export?version=v1.3-test")
        self.assertEqual(reexported.status_code, 200)
        self.assertEqual(reexported.json()["changelog"], "Round-trip import verification")
        self.assertEqual(len(reexported.json()["tools"]), len(exported["tools"]))

    def test_callkaro_package_export_contains_placeholders_tools_and_webhook(self) -> None:
        resp = self.client.get(
            "/api/v1/agent/export/callkaro?version=v1.2&webhook_base_url=https://bluepoint.example.com"
        )
        self.assertEqual(resp.status_code, 200)
        pkg = resp.json()
        self.assertIn("{{property_name}}", pkg["system_prompt_template"])
        self.assertIn("{{customer_name}}", pkg["initial_greeting_template"])
        self.assertEqual(pkg["webhook_endpoint_path"], "/api/v1/webhooks/callkaro")
        fn_urls = {f["name"]: f["webhook_url"] for f in pkg["custom_functions"]}
        self.assertEqual(
            fn_urls["request_site_visit"],
            "https://bluepoint.example.com/api/v1/tools/callkaro/request_site_visit",
        )
        self.assertEqual(pkg["ck_cli_commands"]["check_auth"], "ck whoami")
        self.assertIn("--test", pkg["ck_cli_commands"]["make_test_call"])
        self.assertIn("--var property_id=", pkg["ck_cli_commands"]["make_test_call"])
        self.assertIn("--var approved_price_range_display=", pkg["ck_cli_commands"]["make_test_call"])
        self.assertIn("--var authorized_offers_summary=", pkg["ck_cli_commands"]["make_test_call"])
        self.assertIn("ck agents export", pkg["ck_cli_commands"]["final_export"])

        # Verify synced bundled v1.2 uses updated privacy-first disclosure
        exported = self.client.get("/api/v1/agent/export?version=v1.2").json()
        self.assertIn("First confirm you are speaking with {{customer_name}}", exported["prompt"]["identity_and_disclosure"])

        # Verify OpenAPI schema is exposed under /api/v1/openapi.json for Vite frontend proxy
        openapi = self.client.get("/api/v1/openapi.json")
        self.assertEqual(openapi.status_code, 200)
        self.assertIn("/api/v1/calls", openapi.json()["paths"])
