# Presidio precision note (20 findings checked per entity, random sample, seed 42)

1. **DATE_TIME: 2/20 real PII → precision 10%.** Only the 2 birth dates in agent_notes were right; the rest were order numbers (10), IBAN fragments (4), phone fragments (3) and a house number (1).
2. **PERSON: 16/20 real PII → precision 80%.** Account holders and signatures; the 4 errors were town and street names, still part of an address, so redacting them is harmless.
3. **Fix (TODO 4):** DATE_TIME removed from `message`, kept only for `agent_notes` (now 62/62 real birth dates). The score threshold could not help: right and wrong findings all scored 0.85.
