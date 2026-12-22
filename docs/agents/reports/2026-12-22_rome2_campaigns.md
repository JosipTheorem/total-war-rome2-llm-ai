# ROME II 0.1.1 campaign tests

Both sessions used Codex gpt-6-luna low with native construction. Human turns
were advanced by the disposable test harness. No battle automation was tested.

| Campaign | Human | Watched rival | Releases | Valid orders | Validation rejects | Regions T1 to T6 |
|---|---|---|---|---|---|---|
| Caesar in Gaul | Rome | Arverni | 5/5 | 24 | 1 | 1 to 1 |
| Imperator Augustus | Octavian | Antony | 5/5 | 66 | 3 | 22 to 21 |

Gaul used the source worker attached after a direct campaign start. The
first 95-second timeout missed a late first tick. Augustus used the extracted
Windows worker for installation and launch. Reproduce with the New campaign
choices in the save picker and the starter rivals above. The test harness
used the worker JSON Lines interface, a separate ROME2_AI_DATA_DIR and
fresh backups. No final save exported. Both backups verified by SHA-256.

Arverni doubled back near Gergovia. Antony lost Thapsacus to Parthia.
The two factions received five and 36 billed recruits respectively. A
separate Scordisci recipient probe declined 200 and accepted 1000 with
reciprocal trade. See the experiment log for checkpoint counts, observer
interventions, payment balances, test limitations and evidence paths.
