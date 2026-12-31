# Cross-version concurrent replay diagnosis

During local execution, the eight-client synchronized same-key replay case passed on Python 3.15.3. On Python 3.14.11 it produced two reproducible loopback transport errors (TCP_NODELAY invalid argument, then broken pipe); both runs were BLOCKED and the other 23 cases passed. This was a fixture/server backlog issue, not an assertion waived as a pass.

Inspection showed socketserver.TCPServer.request_queue_size defaults to 5 on 3.14 and 128 on 3.15 in the installed runtimes. The shared OrderFlow server now declares an explicit backlog = 128, plus deterministic DB connection cleanup. The final fresh-database reruns both passed all 24 cases, including exact one-write/eight-participant idempotency and read-only SQLite reconciliation.

- Pre-fix replication: [BLOCKED 3.14 report](pre-fix-python314.json).
- Post-fix Python 3.14.11: [PASS 24/24 JSON](report-python314.json) and [JUnit](junit-python314.xml).
- Post-fix Python 3.15.3: [PASS 24/24 JSON](report.json) and [JUnit](junit.xml).

This is a local synthetic test-fixture reproducibility improvement, not a production throughput statement.
