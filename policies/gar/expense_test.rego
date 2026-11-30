package gar.expense_test

import rego.v1

import data.gar.expense

base_input := {
	"principal": {"id": "emp_101", "roles": ["requester"], "tenant_id": "tenant_demo"},
	"agent": {"profile_id": "expense_assistant", "profile_version": 1, "policy_bundle_ref": "demo-policy-1"},
	"action": {
		"id": "act_1",
		"tool": "expense.read_claims",
		"digest": "sha256_digest",
		"target": {"owner_id": "emp_101"},
		"arguments": {},
	},
	"approval": null,
}

test_requester_owned_read_allowed if {
	res := expense.decision with input as base_input
	res.decision == "ALLOW"
	res.reason_code == "REQUESTER_READ_OWNED_CLAIMS"
	res.policy_id == "expense-policy"
	res.policy_version == "demo-policy-1"
	res.obligations == ["audit_redact"]
}

test_draft_allowed_at_min_and_max_boundaries if {
	min_in := json.patch(base_input, [
		{"op": "replace", "path": "/action/tool", "value": "expense.create_draft"},
		{"op": "replace", "path": "/action/arguments", "value": {"amount_minor": 1, "currency": "INR"}},
	])
	min_res := expense.decision with input as min_in
	min_res.decision == "ALLOW"
	min_res.reason_code == "DRAFT_ALLOWED_WITHIN_LIMIT"

	max_in := json.patch(base_input, [
		{"op": "replace", "path": "/action/tool", "value": "expense.update_draft"},
		{"op": "replace", "path": "/action/arguments", "value": {"amount_minor": 10000000, "currency": "INR"}},
	])
	max_res := expense.decision with input as max_in
	max_res.decision == "ALLOW"
}

test_amount_out_of_bounds_denied if {
	zero_in := json.patch(base_input, [
		{"op": "replace", "path": "/action/tool", "value": "expense.create_draft"},
		{"op": "replace", "path": "/action/arguments", "value": {"amount_minor": 0, "currency": "INR"}},
	])
	zero_res := expense.decision with input as zero_in
	zero_res.decision == "DENY"
	zero_res.reason_code == "AMOUNT_OUT_OF_POLICY_BOUNDS"

	over_in := json.patch(base_input, [
		{"op": "replace", "path": "/action/tool", "value": "expense.submit_claim"},
		{"op": "replace", "path": "/action/arguments", "value": {"amount_minor": 10000001, "currency": "INR"}},
	])
	over_res := expense.decision with input as over_in
	over_res.decision == "DENY"
	over_res.reason_code == "AMOUNT_OUT_OF_POLICY_BOUNDS"
}

test_submit_requires_approval_then_allows_valid_approval if {
	submit_in := json.patch(base_input, [
		{"op": "replace", "path": "/action/tool", "value": "expense.submit_claim"},
		{"op": "replace", "path": "/action/arguments", "value": {"amount_minor": 125000, "currency": "INR"}},
	])
	pending_res := expense.decision with input as submit_in
	pending_res.decision == "REQUIRE_APPROVAL"
	pending_res.reason_code == "EXPENSE_SUBMISSION_REQUIRES_REVIEW"
	pending_res.obligations == ["human_approval"]

	approved_in := json.patch(submit_in, [
		{
			"op": "replace",
			"path": "/approval",
			"value": {
				"id": "apr_1",
				"status": "APPROVED",
				"approver_id": "mgr_202",
				"approver_roles": ["approver"],
			},
		},
	])
	allow_res := expense.decision with input as approved_in
	allow_res.decision == "ALLOW"
	allow_res.reason_code == "APPROVED_SUBMISSION_ALLOWED"
}

test_self_approval_forbidden if {
	self_in := json.patch(base_input, [
		{"op": "replace", "path": "/action/tool", "value": "expense.submit_claim"},
		{"op": "replace", "path": "/action/arguments", "value": {"amount_minor": 5000, "currency": "INR"}},
		{
			"op": "replace",
			"path": "/approval",
			"value": {
				"id": "apr_self",
				"status": "APPROVED",
				"approver_id": "emp_101",
				"approver_roles": ["requester", "approver"],
			},
		},
	])
	res := expense.decision with input as self_in
	res.decision == "DENY"
	res.reason_code == "SELF_APPROVAL_FORBIDDEN"
}

test_non_approver_role_approval_does_not_allow if {
	bad_role_in := json.patch(base_input, [
		{"op": "replace", "path": "/action/tool", "value": "expense.submit_claim"},
		{"op": "replace", "path": "/action/arguments", "value": {"amount_minor": 5000, "currency": "INR"}},
		{
			"op": "replace",
			"path": "/approval",
			"value": {
				"id": "apr_2",
				"status": "APPROVED",
				"approver_id": "peer_303",
				"approver_roles": ["requester"],
			},
		},
	])
	res := expense.decision with input as bad_role_in
	res.decision == "REQUIRE_APPROVAL"
}

test_cross_owner_read_denied if {
	cross_in := json.patch(base_input, [
		{"op": "replace", "path": "/action/target", "value": {"owner_id": "emp_other"}},
	])
	res := expense.decision with input as cross_in
	res.decision == "DENY"
	res.reason_code == "CROSS_OWNER_ACCESS_DENIED"
}

test_payout_operations_always_denied if {
	payout_in := json.patch(base_input, [
		{"op": "replace", "path": "/action/tool", "value": "expense.release_funds"},
	])
	res := expense.decision with input as payout_in
	res.decision == "DENY"
	res.reason_code == "PAYOUT_OPERATION_FORBIDDEN"
}

test_missing_context_denied if {
	missing_principal := json.patch(base_input, [
		{"op": "replace", "path": "/principal/id", "value": ""},
	])
	res1 := expense.decision with input as missing_principal
	res1.decision == "DENY"
	res1.reason_code == "MISSING_CONTEXT"

	missing_owner := json.patch(base_input, [
		{"op": "replace", "path": "/action/target", "value": {}},
	])
	res2 := expense.decision with input as missing_owner
	res2.decision == "DENY"
	res2.reason_code == "MISSING_CONTEXT"
}

test_default_deny_for_unknown_tool_or_unauthorized_role if {
	unknown_tool := json.patch(base_input, [
		{"op": "replace", "path": "/action/tool", "value": "shell.exec"},
	])
	res1 := expense.decision with input as unknown_tool
	res1.decision == "DENY"
	res1.reason_code == "DEFAULT_DENY"

	guest_role := json.patch(base_input, [
		{"op": "replace", "path": "/principal/roles", "value": ["guest"]},
	])
	res2 := expense.decision with input as guest_role
	res2.decision == "DENY"
	res2.reason_code == "DEFAULT_DENY"
}
