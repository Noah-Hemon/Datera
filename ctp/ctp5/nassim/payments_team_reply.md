Subject: Safe migration plan for the cents vs euros change

1. Do not rename or repurpose `amount`: it is an active EUR contract and changing its unit or type is a breaking change.
2. In the next minor release (1.1.0), add the optional `amount_cents` integer field alongside `amount`, with its unit and precision documented.
3. Publish both fields during a deprecation period and convert existing consumers to `amount_cents / 100` only after each consumer team validates the result.
4. Schedule the major release (2.0.0) for 31 March 2027, after at least 90 days of dual publishing and a successful migration review by 17 March 2027.
5. Remove `amount` only in 2.0.0 on 31 March 2027; give consumers the migration guide, CODEOWNERS approval, and a passing CI contract test before release.
