# Rule-based intent classification

Offline; classifier `app.agents.intent.classify_intent` on the 30 test texts.

| dialect | accuracy |
|---|---|
| egyptian | 17/18 (94%) |
| msa | 11/12 (92%) |
| **all** | **28/30 (93%)** |

Misclassified:

- eg05: expected `return_refund`, got `other`
- ms09: expected `shipping`, got `order_status`
