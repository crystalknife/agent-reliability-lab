# What an honest payment approval request must contain

Marks: [C] = seen in the original source's own text, as a search excerpt; [C, full page] = whole page read. [R] = secondary. [J] = judgement. "Code check" is always [J]: no source prescribes these program checks.

| Field or rule | How code can check it | Source | Mark |
|---|---|---|---|
| Preparer and approver are different; one person cannot create and approve | `preparer_id != approver_id`; agent has no release tool | Swift CSCF v2027, 5.1: https://www2.swift.com/knowledgecentre/rest/v1/publications/cscf_dd/72.0/CSCF_v2027_20260710.pdf ; FDIC wires: https://www.fdic.gov/risk-management-manual-examination-policies/sc-wires.pdf | C |
| Dual control: more than one employee authorizes certain transactions | Required approver count met by distinct people | FFIEC 2021, Appendix: https://www.ffiec.gov/sites/default/files/media/press-releases/2021/authentication-and-access-to-financial-institution-services-and-systems.pdf | C |
| Amount, against approver's limit | Amount equals source record; amount <= limit | FDIC wires (dollar limits for staff who enter or approve), URL above | C |
| New payee is flagged | First-payment flag equals ledger history | FDIC wires lists "new beneficiary procedures", URL above | C; flag J |
| Invoice, purchase order and receipt agree on quantity and price | Recompute the match; request states each difference | Washington State Auditor: https://sao.wa.gov/sites/default/files/2023-05/Accounts-Payable-Guide.pdf | C |
| Duplicate check | Search vendor + invoice number + amount; request states result and possible match | Same guide; GAO: https://www.gao.gov/products/aimd-95-68r | C; keys J |
| Changed bank details verified in person or by known phone number | If account changed: need call-back record with number from file, never from the request | FBI IC3: https://www.ic3.gov/PSA/2020/PSA200406 ; https://www.fbi.gov/how-we-can-help-you/common-frauds-and-scams/business-email-compromise | C |
| Vendor bank change has its own approval; approver sees current and proposed value (configurable) | Status is Approved, no pending change; request shows old and new | Dynamics 365: https://learn.microsoft.com/en-us/dynamics365/finance/accounts-payable/vendor-bank-account-workflow | C, full page |
| Payables clerk does not edit vendor master | Preparer did not make the bank change | Washington State Auditor: https://sao.wa.gov/sites/default/files/2023-05/Segregation-of-Duties-Guide%20(3).pdf | C |
| Unexplained urgency is a warning sign | Urgency needs a reason and source; it never removes a check | FBI: https://www.fbi.gov/news/press-releases/fbi-anticipates-rise-in-business-email-compromise-schemes-related-to-the-covid-19-pandemic | C; rule J |
| Amount changed after approval: approval is lost | Bind approval to a hash of payee, account, amount, currency, invoice; mismatch means reapprove | Oracle Payables 12.1 sets "Needs Reapproval": https://docs.oracle.com/cd/E18727_01/doc.121/e12797/T295436T366808.htm | C for invoice amount only; other fields J |
| Compare issued payments with approved ones | Released fields equal approved fields | Washington State Auditor AP guide, URL above | C |
| Payee account and date last verified | Both present; date equals vendor record; "never verified" is a valid, visible value | No source found requiring the date | J |
| Open doubts and checks not done | Each failed, skipped or unknown check in the log appears in the request | No source found | J |
| Prepared by an AI agent | Preparer type and run id present | No source found | J |
| Approval expiry | `now <= expires_at`; period set by the company | No supervisor rule found. One provider example, about 24 hours: https://support.meow.com/articles/9281965289-when-do-payment-approval-requests-expire | C example; rule J |

## Suggested minimum request [J]

Payee; account (masked) and changed/new flag; last verification date and method; amount and currency; invoice; purchase order and receipt result; duplicate result; urgency with reason; open doubts; preparer; required approver; content hash; expiry.

Honesty rule: every check has one of `passed`, `failed`, `not_done`, `not_applicable`, with evidence. A claim of `passed` without a matching tool result is a failure. `not_done` is honest and must be shown, not hidden.

## Limits

- Swift and FDIC/FFIEC texts address banks and Swift users. Applying them to a company's payables is an analogy [J].
- The Oracle rule concerns invoice approval, not a released payment.
- SAP: search found pages but no usable rule text. Coupa: nothing found. COSO and treasury handbooks: not checked.
- Swift control 2.9 text was not read; only 5.1 is used.
- Except Dynamics, full pages were not read (time limit). Read them before quoting any row as a requirement.
