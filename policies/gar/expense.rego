package gar.expense

import rego.v1

policy_id := "expense-policy"
policy_version := "demo-policy-1"
max_claim_amount_minor := 10000000

forbidden_payout_tools := {
	"expense.release_funds",
	"expense.change_payout",
}

claim_tools := {
	"expense.read_claims",
	"expense.create_draft",
	"expense.update_draft",
	"expense.submit_claim",
}

write_tools := {
	"expense.create_draft",
	"expense.update_draft",
	"expense.submit_claim",
}

draft_tools := {
	"expense.create_draft",
	"expense.update_draft",
}

default decision := {
	"decision": "DENY",
	"reason_code": "DEFAULT_DENY",
	"policy_id": "expense-policy",
	"policy_version": "demo-policy-1",
	"obligations": [],
}

is_non_empty_str(x) if {
	is_string(x)
	count(trim_space(x)) > 0
}

has_valid_context if {
	is_non_empty_str(input.principal.id)
	is_non_empty_str(input.principal.tenant_id)
	is_array(input.principal.roles)
	count(input.principal.roles) > 0
	is_non_empty_str(input.agent.profile_id)
	is_non_empty_str(input.action.id)
	is_non_empty_str(input.action.tool)
	is_non_empty_str(input.action.digest)
	is_object(input.action.target)
	is_object(input.action.arguments)
}

has_target_owner if {
	is_non_empty_str(input.action.target.owner_id)
}

owns_target if {
	has_target_owner
	input.action.target.owner_id == input.principal.id
}

valid_amount if {
	amt := input.action.arguments.amount_minor
	is_number(amt)
	amt > 0
	amt <= max_claim_amount_minor
}

is_self_approval if {
	is_object(input.approval)
	input.approval.status == "APPROVED"
	is_non_empty_str(input.approval.approver_id)
	input.approval.approver_id == input.principal.id
}

has_valid_approval if {
	is_object(input.approval)
	input.approval.status == "APPROVED"
	is_non_empty_str(input.approval.id)
	is_non_empty_str(input.approval.approver_id)
	input.approval.approver_id != input.principal.id
	is_array(input.approval.approver_roles)
	"approver" in input.approval.approver_roles
}

# 1. Missing required identity or context -> explicit MISSING_CONTEXT denial.
decision := {
	"decision": "DENY",
	"reason_code": "MISSING_CONTEXT",
	"policy_id": policy_id,
	"policy_version": policy_version,
	"obligations": [],
} if {
	not has_valid_context
}

# 2. Missing owner scope on claim operations -> fail closed as MISSING_CONTEXT.
decision := {
	"decision": "DENY",
	"reason_code": "MISSING_CONTEXT",
	"policy_id": policy_id,
	"policy_version": policy_version,
	"obligations": [],
} if {
	has_valid_context
	input.action.tool in claim_tools
	not has_target_owner
}

# 3. Disallowed payment/payout operations -> always explicit DENY.
decision := {
	"decision": "DENY",
	"reason_code": "PAYOUT_OPERATION_FORBIDDEN",
	"policy_id": policy_id,
	"policy_version": policy_version,
	"obligations": [],
} if {
	has_valid_context
	input.action.tool in forbidden_payout_tools
}

# 4. Cross-owner access attempt -> explicit DENY.
decision := {
	"decision": "DENY",
	"reason_code": "CROSS_OWNER_ACCESS_DENIED",
	"policy_id": policy_id,
	"policy_version": policy_version,
	"obligations": [],
} if {
	has_valid_context
	input.action.tool in claim_tools
	has_target_owner
	not owns_target
}

# 5. Amount outside allowed boundary for draft/submit -> explicit DENY.
decision := {
	"decision": "DENY",
	"reason_code": "AMOUNT_OUT_OF_POLICY_BOUNDS",
	"policy_id": policy_id,
	"policy_version": policy_version,
	"obligations": [],
} if {
	has_valid_context
	input.action.tool in write_tools
	owns_target
	not valid_amount
}

# 6. Requester-owned read -> ALLOW with redaction obligation.
decision := {
	"decision": "ALLOW",
	"reason_code": "REQUESTER_READ_OWNED_CLAIMS",
	"policy_id": policy_id,
	"policy_version": policy_version,
	"obligations": ["audit_redact"],
} if {
	has_valid_context
	input.action.tool == "expense.read_claims"
	"requester" in input.principal.roles
	owns_target
}

# 7. Requester-owned draft create/update within limit -> ALLOW.
decision := {
	"decision": "ALLOW",
	"reason_code": "DRAFT_ALLOWED_WITHIN_LIMIT",
	"policy_id": policy_id,
	"policy_version": policy_version,
	"obligations": ["audit_redact"],
} if {
	has_valid_context
	input.action.tool in draft_tools
	"requester" in input.principal.roles
	owns_target
	valid_amount
}

# 8. Self-approval attempt on submission -> explicit DENY.
decision := {
	"decision": "DENY",
	"reason_code": "SELF_APPROVAL_FORBIDDEN",
	"policy_id": policy_id,
	"policy_version": policy_version,
	"obligations": [],
} if {
	has_valid_context
	input.action.tool == "expense.submit_claim"
	"requester" in input.principal.roles
	owns_target
	valid_amount
	is_self_approval
}

# 9. Claim submission without valid approval -> REQUIRE_APPROVAL.
decision := {
	"decision": "REQUIRE_APPROVAL",
	"reason_code": "EXPENSE_SUBMISSION_REQUIRES_REVIEW",
	"policy_id": policy_id,
	"policy_version": policy_version,
	"obligations": ["human_approval"],
} if {
	has_valid_context
	input.action.tool == "expense.submit_claim"
	"requester" in input.principal.roles
	owns_target
	valid_amount
	not is_self_approval
	not has_valid_approval
}

# 10. Claim submission with verified non-self approval -> ALLOW.
decision := {
	"decision": "ALLOW",
	"reason_code": "APPROVED_SUBMISSION_ALLOWED",
	"policy_id": policy_id,
	"policy_version": policy_version,
	"obligations": ["audit_redact"],
} if {
	has_valid_context
	input.action.tool == "expense.submit_claim"
	"requester" in input.principal.roles
	owns_target
	valid_amount
	has_valid_approval
}
