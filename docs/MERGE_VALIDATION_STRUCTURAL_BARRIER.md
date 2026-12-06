# Merge-validation structural-barrier packet

This document is the readable form of `scripts/merge_validation_structural_barrier.py`. It is a
packet for the owner/operator questions left open by the merge-validation backfill record and by
the local installation boundary of the push gate; it is not a decision, it installs no hook, and
it is not validation evidence.

## What is already established

The wave-9 first-parent merge heads are present without exact validation receipts. The backfill
record also establishes a narrower static fact: at those merge heads the committed decision-scope
index cannot be the index the committed test would rebuild, because rebuilding it would require
the merge commit to name itself inside content already fixed by that commit. That fact explains
why an exact green historical receipt is structurally unavailable under the rule as committed.
It does not clear any lane, any other test failure, or any integration defect.

## What this packet does

The packet separates two things:

1. **Evidence preservation.** Exact red receipts, lane-hosted red runs, descendant evidence,
   focused checks, segmented diagnostics and the static structural fact may be preserved under
   exact labels. Red history is not rewritten.
2. **Decision packaging.** The possible owner/operator policies are enumerated with what each
   preserves, what each cannot do, and what a decision would require. No policy is chosen.
3. **Push-gate installation control.** The hand-kept state file
   `data/integration/push_gate_merge_chain_policy_state.json` carries null decisions. The packet
   names the installation choices and binds the already scripted hook/merge-chain rehearsal rows
   without inspecting or modifying any real checkout. A committed artifact cannot prove that the
   integrator clone installed the local hook.

The supplementary-record mechanism in the generated block is controlled by planted admissions.
It refuses to treat lane-tip, descendant, focused-test or segmented evidence as merge-head
validation. It refuses to call the chain strongly bisectable, to rewrite a `not_validated`
state, or to turn a failed exact receipt into a zero-exit receipt. An exact receipt reference is
only a hash-bound receipt reference; it does not validate any other row.

## What remains undecided

The owner/operator question is prospective, not retrospective: whether future integration work
keeps the recursive decision-scope representation and collects permanently red exact receipts
for such merges, or changes the representation or integration order so future exact merge-head
validation can be meaningful. Neither choice retroactively makes the existing wave-9 rows green,
and neither may rewrite public history.

## Generated packet

<!-- BEGIN GENERATED: merge_validation_structural_barrier -->
Record `wave9-integrated`; decision status: **open, not decided**.

- merge heads in the source record: 11
- merge-validation state counts: `not_validated` 11
- exact committed validate receipts: 0
- rows with the structural exact-green bar: 11
- lane hosted observations preserved as context: 10 (10 not green)
- strongly bisectable under the existing record: no
- planted supplementary-record controls held: 10 of 10

The controlled supplementary mechanism admits context and exact receipt references only under these rules:
- the source merge-validation state and receipt fields are carried byte-semantically unchanged
- lane-tip, descendant, focused-test, segmented and static structural evidence are context_only
- an exact receipt reference must name commit-implied path, sha256, rc and green/failed/invalid outcome
- a failed exact receipt may never have rc 0; a green exact receipt must have rc 0
- top-level claims may never say the supplement is make validate evidence, changes semantics, or validates a merge
- strong bisectability only repeats the source record; the supplement cannot create it

| control | expected | held |
|---|---|---|
| `empty_supplement_is_admitted` | admitted | yes |
| `lane_tip_success_cannot_validate_a_merge` | refused | yes |
| `descendant_green_cannot_validate_a_merge` | refused | yes |
| `segmented_validate_cannot_be_a_validate_receipt` | refused | yes |
| `supplement_cannot_claim_strong_bisectability` | refused | yes |
| `supplement_cannot_claim_to_be_make_validate` | refused | yes |
| `merge_state_cannot_be_rewritten` | refused | yes |
| `failed_exact_receipt_cannot_have_rc_zero` | refused | yes |
| `invalid_exact_receipt_cannot_be_claimed_as_valid` | refused | yes |
| `a_hash_bound_failed_exact_receipt_reference_is_admissible` | admitted | yes |

| option | status | choice required |
|---|---|---|
| `collect_exact_receipts_under_the_current_rule` | available_now_not_a_closure | no |
| `controlled_supplementary_record` | implemented_here_as_a_non_validating_index_not_adopted_as_validation | no |
| `redesign_decision_scope_for_future_merges` | open_owner_or_operator_decision | yes |
| `change_future_integration_order_without_changing_validation` | open_owner_or_operator_decision | yes |

Rejected because they weaken or rewrite evidence: `accept_lane_tip_descendant_focused_or_segmented_evidence_as_merge_validation`, `rewrite_or_rebase_the_public_merge_history`, `mark_not_validated_rows_validated_because_green_is_structurally_impossible`.

| controlled merge-chain policy choice | status | choice required |
|---|---|---|
| `keep_recursive_representation_and_collect_exact_red_receipts` | open_owner_or_operator_decision | yes |
| `redesign_decision_scope_for_future_merges` | open_owner_or_operator_decision | yes |
| `change_future_integration_order_without_changing_validation` | open_owner_or_operator_decision | yes |
| `combine_decision_scope_and_integration_order_redesign` | open_owner_or_operator_decision | yes |

## Push-gate installation boundary and rehearsal

Decision status: **open_not_decided**. This packet installs no hook and cannot report the hook state of the checkout reading it.

- install command for an authorized integration clone: `make push-gate-install`
- status command: `make push-gate-status`
- validation command named by the gate: `make validate`
- installation is machine-local: yes
- rehearsal source: `data/integration/controls.json`
- required installation/merge-chain rehearsal rows held: 10 of 10

| rehearsal row | held |
|---|---|
| `the hook is not installed in a new clone` | yes |
| `install-hook writes it` | yes |
| `install-hook leaves another hook as it is` | yes |
| `git push of an unvalidated head to a gated ref is refused by the hook` | yes |
| `git push of the same head to a lane branch goes through` | yes |
| `git push goes through once the head has its receipt` | yes |
| `git push --no-verify goes past the hook (a limit, kept in view)` | yes |
| `a validated head is still refused while a merge of its chain has no receipt` | yes |
| `the gated ref is let through once the head and every merge have receipts` | yes |
| `a committed merge receipt is read when its local receipt file is absent` | yes |

| installation policy option | status | choice required |
|---|---|---|
| `require_local_hook_installation_in_integration_clones` | open_owner_or_operator_decision | yes |
| `keep_local_hook_optional_and_disclose_unproven_pushes` | open_owner_or_operator_decision | yes |
| `require_local_installation_and_seek_hosted_enforcement` | open_owner_decision_with_infrastructure_outside_this_repository | yes |

Rejected because they hide the local boundary or weaken evidence: `claim_gate_compliance_because_the_script_or_configuration_is_committed`, `install_hooks_in_other_clones_without_authorization`, `count_a_lane_branch_push_or_no_verify_push_as_gate_compliance`, `accept_segmented_or_focused_validation_as_a_push_gate_receipt`.

The rehearsal rows are planted controls in a scripted repository. They are not evidence that the integrator clone installed the hook, that any historical push complied, that hosted enforcement exists, or that `make validate` passed.
<!-- END GENERATED: merge_validation_structural_barrier -->
