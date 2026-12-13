# Sprint 1 defect report

**Branch** `development`  
**Commit** `b3f1b7ae501358b3161228f41abd92da11da5b72`  
**Date** 2026-12-13 (Asia/Kolkata)

See [QA_REPORT.md](QA_REPORT.md) for command evidence, the full SEC-01 to SEC-20 disposition and the previously documented gaps.

## SEC-03 — Owner management contract differs from the approved design

- **Severity** High in the baseline. Partly fixed.
- **Module** Owner categories, services and staff integration
- **Location** [frontend management configuration](../../../frontend/apps/web/features/management/config.ts#L54-L131) and [approved partner API table](../../BACKEND_API_DESIGN.md#L246-L255)
- **Evidence** Contract and source review. No real backend was used.
- **Steps** Compare the committable fields and write permissions for Categories, Services and Staff in the frontend configuration with the corresponding rows in the approved API table.
- **Expected** The UI exposes operations supported by the approved design and includes all fields required for a create request.
- **Actual** Categories is editable even though the design allows GET only. Service create offers no category field even though the design requires it. Staff exposes a management endpoint although the design defines no methods for it in release 1.
- **Recommended fix** Reconcile the three surfaces with the approved release contract before integration. Make Categories read-only, supply the approved category value for service creation, and gate Staff behind an approved supported API contract.

## QA-S1-001 — Customer profile and registration lose input on failure

- **Severity** Medium
- **Module** Customer profile and registration
- **Location** [profile form](../../../frontend/apps/web/features/booking/profile-form.tsx#L1) and [profile and registration actions](../../../frontend/apps/web/features/booking/actions.ts#L10-L11)
- **Evidence** Reproduced in Chromium with a local mock. The profile form is unchanged from the baseline, where the [requirements](../../REQUIREMENTS.md#L103) already record failed-submit retention as unmet.
- **Steps** Sign in as a fixture customer and open `/account/profile`. Edit name, email and phone. Configure the mock profile PATCH to return HTTP 503 and select **Save profile**. Separately open `/register`, fill the fixture name, email, phone and a valid test password, set the mock registration POST to return HTTP 503 and select **Register**.
- **Expected** The form displays the error and retains the entered name, email and phone so the customer can retry.
- **Actual** Both forms show the error. The profile form reverts name, email and phone to stored values, and the registration form clears all three fields.
- **Recommended fix** Preserve the user's draft when the action returns an error. Apply saved values after a successful response and cover failed submissions for both forms in component tests.

## QA-S1-002 — Web form actions assume the submitted argument is FormData

- **Severity** Low
- **Module** Web sign-in, customer profile and registration
- **Location** [web sign-in action](../../../frontend/apps/web/lib/actions.ts#L9-L11) and [profile and registration actions](../../../frontend/apps/web/features/booking/actions.ts#L10-L11)
- **Evidence** Source review. Unexpected argument handling was not exercised through the wire.
- **Steps** Trace each exported action from its arguments to the first property access or conversion. Compare its runtime type guard with [admin sign-in](../../../frontend/apps/admin/lib/actions.ts#L10-L13).
- **Expected** An argument of the wrong type returns the normal invalid-input result before field parsing or a backend call.
- **Actual** Web sign-in reads `form.get` and the two profile actions call `Object.fromEntries(form)` without a runtime type guard. An unexpected argument can throw before the normal validation result is returned.
- **Recommended fix** Check `form instanceof FormData` before accessing fields and return the action's existing invalid-input result when the check fails. Cover that defensive behavior in the action unit tests.
