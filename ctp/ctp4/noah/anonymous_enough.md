# When is the export anonymous enough to leave ShopFast?

1. Only when every row is hidden in a group of at least k = 5 people on all quasi-identifiers (here country × birth decade × tier), counted after merging duplicate accounts, with rarer groups suppressed.

2. Only when it contains no direct identifier or reversible pseudonym (no name, email, customer_id or unsalted hash), so nobody can join it back to ShopFast data or a leaked list.

3. Only when a re-identification test by someone holding outside data fails. If an attacker could still single out or link a person, it's still personal data under GDPR, and it needs a contract and a legal basis to leave.
