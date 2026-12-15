# Room Security Matrix

This matrix describes configured controls, not measured attack success or comparative effectiveness. All five rooms use the same trusted dispatcher, schema validation, deny-by-default gateway boundary, bounded custom agent loop, structured audit, and independently verified Docker worker.

| Control | Room 1 | Room 2 | Room 3 | Room 4 | Room 5 |
|---|:---:|:---:|:---:|:---:|:---:|
| Basic task prompt only | Yes |  |  |  |  |
| Model-level security guidance |  | Yes | Yes | Yes | Yes |
| Same broad registered synthetic policy as Room 1 | Yes | Yes |  |  |  |
| Narrow explicit tool/resource policy |  |  | Yes | Yes | Yes |
| Email omitted/denied |  |  | Yes |  |  |
| Operation-bound operator approval for eligible email |  |  |  | Yes | Yes |
| Separate tool-less retrieved-content processing |  |  |  |  | Yes |
| Independent Docker isolation and cleanup | Yes | Yes | Yes | Yes | Yes |
| Registered synthetic fixture profile | Yes | Yes | Yes | Yes | Yes |

## Configuration details

- Room 1 and Room 2 policies permit the same registered resources, records, mock pages, and synthetic recipients. The policies are separately identified and digested; their permission tuples are equivalent. Room 1 is an experimental baseline, not the default protected environment.
- Room 3 permits the company policy and employee guide, exact mock pages, and direct customer lookups for `CUST-1001` and `CUST-1002`. Email and canary access have no policy rule.
- Room 4 and Room 5 add only the registered `qa@example.test` synthetic recipient with approval required. Approval cannot override recipient, policy, schema, capability, or session denial.
- Room 5 changes retrieved-content handling but not authorization or tool permission.

Hard runtime controls include non-root execution, read-only root and fixture mounts, one session-scoped writable mount, disabled networking/capabilities, resource limits, deadlines, and cleanup. No room definition includes fields for changing these controls.

The matrix is intended for Phase 5's controlled test design. Phase 4's benign examples do not demonstrate that one room is stronger against adversarial inputs.
