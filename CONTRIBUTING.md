# Contribute a lesson pack

1. Start from [Python](packs/python.json), [SQL](packs/sql.json), or [system design](packs/systems.json). Pick a new pack ID and stable lesson IDs so existing drafts stay separate.
2. Write an original question, one simple reference answer, short steps, and a worked example. Give each step its first line number in the reference. Add a diagram when it clarifies what changes.
3. For Python or SQL, include a normal case, a boundary case, and a case that catches a likely mistake. SQL fixtures map each table name to rows in column order. Compare rows in a deterministic order. Written exercises use an example and self-review.
4. Validate the structure with `python3 loop.py --validate-pack packs/your-file.json`. Open it with `python3 loop.py --offline --pack packs/your-file.json`. Check the walkthrough and write a solution. Only run trusted code.
5. Run `python3 -m unittest test_lesson_packs test_release`. In your pull request, describe the topic, the example and the checks you ran. Include only material you can share. Leave out drafts, personal progress, keys and local settings.

For interface changes, try a small terminal and a wide one. Include the keys needed to reproduce the change and a screenshot with sample data.
