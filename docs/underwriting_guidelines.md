# StormShield Demonstration Underwriting Guidelines



Status: Synthetic demo guidance

Source: Student-created for this assignment

Not company policy: No insurer underwriting guidelines were provided or used.



## Purpose



This document defines the fictional rules used by the StormShield demonstration to prepare renewal evidence for senior human review. These rules exist only to demonstrate retrieval and workflow behavior. They do not authorize the AI to accept, decline, price, or change the terms of insurance.



## Hazard score interpretation



The hazard score is a relative comparison of counties within the same peril, based on historical NOAA storm-event frequency for 2016–2025. It is not a probability of loss or a prediction of future damage. Do not compare scores across different perils as if they measured the same risk.



For demonstration triage only, a score of 70 or higher is labelled a “high demo review signal.” This threshold is invented for this assignment and is not an approved underwriting threshold.



## Demo referral rules



| Rule ID | Condition | Demo action | Reason | Senior approval required? |

|---|---|---|---|---|

| DEMO-01 | Any renewal processed by this demo | Prepare an evidence summary and keep the renewal pending for senior human review. | No approved company underwriting rules were supplied. | Yes |

| DEMO-02 | Any available county-peril hazard score is 70 or higher | Flag the peril as a high demo review signal and refer it to a senior reviewer. Do not change premium or deductible. | The threshold is fictional and used only to demonstrate review routing. | Yes |

| DEMO-03 | Hazard data, property details, or renewal details are missing or inconsistent | Identify the missing information and refer the case for human review. Do not infer missing facts. | The available data may not support a complete review. | Yes |

| DEMO-04 | A property is explicitly identified as coastal in a verified property record | Refer it for senior review and request the relevant policy and location information. | This demo does not contain an approved coastal underwriting rule. | Yes |

| DEMO-05 | A construction value is outside Frame, Masonry, Steel, or Concrete | Refer the record for data verification. Do not treat an unfamiliar construction value as an automatic exclusion. | The synthetic portfolio generator contains only those four construction types. | Yes |



## Hail and deductible questions



The project does not contain approved hail deductible amounts or rules for changing deductibles. A hail score of 70 or higher triggers only the fictional DEMO-02 referral signal. The reviewer must consult the applicable policy terms; the AI must not invent or recommend a deductible amount.



## Coastal property questions



The project data does not include a coastal-exposure field or a verified coastal classification. The AI must not infer that a county or property is coastal from its name or hazard score. If a reliable property record explicitly identifies coastal exposure, DEMO-04 applies. Otherwise, the correct response is that coastal status is unavailable and must be verified by a human.



## Construction questions



The synthetic portfolio contains Frame, Masonry, Steel, and Concrete construction values. This is a limit of the demo data, not a list of company-approved eligible or excluded construction types. For any other value, apply DEMO-05 and request verification rather than automatically rejecting the property.



## Senior approval



- Every renewal review remains pending until a senior reviewer records a decision.

- The reviewer should see renewal facts, insured value, construction type, county hazard scores, NOAA period, relevant guideline sections, and the AI tool trace.

- The AI may summarize evidence and identify missing information. It must not make the final underwriting decision or change a premium or deductible.

- Only an authorized senior reviewer may approve, decline, or refer a saved review.

- Every recorded decision must include a human-written note and an audit record.



## Limitations



- Portfolio and renewal records are synthetic demo data.

- Hazard scores summarize historical NOAA storm events and do not predict future losses.

- The score threshold in DEMO-02 and every rule in this document are fictional demonstration rules, not company policy.

- The data has no approved policy terms, deductible schedule, coastal classification, pricing model, or construction eligibility rules.

- These guidelines must not be used to make real insurance decisions.

- Recommendations should cite the relevant section and rule ID.

- A senior human reviewer makes the final decision.



## Revision history



| Version | Date | Change |

|---|---|---|

| 0.2 | 2026-12-31 | Expanded synthetic demo rules for grounded RAG examples |

